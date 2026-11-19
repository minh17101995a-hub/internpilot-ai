-- 004_p3_candidate_history.proposed.sql — PROPOSED, NOT APPLIED. Owner approval required.
-- On approval this file is copied verbatim to supabase/migrations/20261027000000_004_p3_candidate_history.sql
-- and applied with the P2 validator pattern (dry run → exact pending list → `supabase db push --yes`).
--
-- Purpose (P3 pre-work): hold the owner's historical opportunity records and imported candidate facts with explicit
-- evidence/trust state, without ever presenting an unresolved submission as an application.
-- Additive only: new tables, nullable columns, widened CHECKs, one replaced owner function (verify_fact) that keeps
-- its signature. No data rewrites. RLS: owner-only SELECT; all writes go through SECURITY DEFINER owner functions.

-- ---------------------------------------------------------------------------------------------------------------
-- 1. Import batches (idempotency + rollback unit)
-- ---------------------------------------------------------------------------------------------------------------
create table if not exists public.import_batches (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  kind text not null check (kind in ('candidate_package')),
  package_sha256 text not null check (package_sha256 ~ '^[0-9a-f]{64}$'),
  status text not null default 'staged' check (status in ('staged','applied','rolled_back')),
  counts jsonb not null default '{}'::jsonb,            -- counts only, never claim text or contact data
  created_at timestamptz not null default now(),
  applied_at timestamptz,
  rolled_back_at timestamptz,
  unique (owner_id, id),
  unique (owner_id, package_sha256)                      -- the same package can be imported once
);
alter table public.import_batches enable row level security;
create policy owner_select_import_batches on public.import_batches for select to authenticated using (owner_id = (select auth.uid()));

-- ---------------------------------------------------------------------------------------------------------------
-- 2. evidence_facts: explicit trust / evidence class / provenance (all nullable or defaulted → existing rows unaffected)
-- ---------------------------------------------------------------------------------------------------------------
-- composite key so owner-scoped foreign keys can reference documents (same convention as the other tables)
alter table public.candidate_documents add constraint candidate_documents_owner_id_id_key unique (owner_id, id);

alter table public.evidence_facts add column if not exists trust text not null default 'unverified'
  check (trust in ('unverified','cv_reported','self_reported','owner_reported','owner_attested','document_backed'));
alter table public.evidence_facts add column if not exists evidence_class text check (evidence_class in ('T1','T2','T3','T4'));
alter table public.evidence_facts add column if not exists evidence_document_id uuid;
alter table public.evidence_facts add column if not exists import_batch_id uuid;
alter table public.evidence_facts add column if not exists source_row_sha256 text check (source_row_sha256 is null or source_row_sha256 ~ '^[0-9a-f]{64}$');
alter table public.evidence_facts add constraint evidence_facts_document_fk foreign key (owner_id, evidence_document_id) references public.candidate_documents(owner_id, id) on delete set null;
alter table public.evidence_facts add constraint evidence_facts_batch_fk foreign key (owner_id, import_batch_id) references public.import_batches(owner_id, id) on delete restrict;
create unique index if not exists ux_evidence_facts_source_row on public.evidence_facts(owner_id, source_row_sha256) where source_row_sha256 is not null;
-- a verified fact must carry a verification-grade trust (set by verify_fact below)
alter table public.evidence_facts add constraint evidence_facts_verified_trust
  check (verified_by_owner = false or trust in ('owner_attested','document_backed'));
-- browser inserts (Profile → add fact) may set only the provenance columns; trust/evidence_class/document/batch stay server-controlled
revoke insert on public.evidence_facts from authenticated;
grant insert (owner_id, profile_id, category, claim, source_ref) on public.evidence_facts to authenticated;
comment on column public.evidence_facts.trust is 'cv_reported/self_reported/owner_reported = unverified claims by origin; owner_attested/document_backed are set only by verify_fact().';

-- verify_fact(): same signature; verification now records how the fact was verified. Browser cannot set trust directly
-- (UPDATE grant is limited to category, claim, source_ref — unchanged).
create or replace function public.verify_fact(p_fact_id uuid, p_verified boolean) returns void
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); v_row record; v_trust text;
begin
  select * into v_row from public.evidence_facts where id = p_fact_id and owner_id = v_owner for update;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;
  if coalesce(length(trim(v_row.source_ref)),0) = 0 then raise exception 'VALIDATION: source_ref required before verification' using errcode = '22023'; end if;
  if p_verified then
    v_trust := case when v_row.evidence_document_id is not null then 'document_backed' else 'owner_attested' end;
    update public.evidence_facts set verified_by_owner = true, verified_at = now(), trust = v_trust where id = p_fact_id;
  else
    -- un-verify: fall back to the origin class so the row never looks stronger than its source
    v_trust := case v_row.evidence_class when 'T1' then 'cv_reported' when 'T2' then 'owner_reported' when 'T3' then 'cv_reported' when 'T4' then 'unverified' else 'unverified' end;
    update public.evidence_facts set verified_by_owner = false, verified_at = null, trust = v_trust where id = p_fact_id;
  end if;
  perform public.log_audit(v_owner, 'owner', case when p_verified then 'fact_verified' else 'fact_unverified' end, 'evidence_fact', p_fact_id,
    jsonb_build_object('category', v_row.category, 'source_ref', v_row.source_ref, 'trust', v_trust, 'claim_sha256', encode(sha256(convert_to(v_row.claim,'UTF8')),'hex')));
end $$;

-- Link a fact to an uploaded document of the owner (master CV, transcript, portfolio, eligibility document).
-- The FK already forbids cross-owner ids; this adds kind/status checks and an audit row. Verification stays separate.
create or replace function public.link_fact_document(p_fact_id uuid, p_document_id uuid) returns void
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); v_row record;
begin
  select * into v_row from public.evidence_facts where id = p_fact_id and owner_id = v_owner for update;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;
  if p_document_id is not null and not exists (select 1 from public.candidate_documents d where d.id = p_document_id and d.owner_id = v_owner
      and d.status = 'uploaded' and d.kind in ('original_cv','transcript','portfolio','eligibility_document')) then
    raise exception 'VALIDATION: document must be an uploaded original_cv/transcript/portfolio/eligibility_document of the owner' using errcode = '22023';
  end if;
  update public.evidence_facts set evidence_document_id = p_document_id,
    trust = case when verified_by_owner and p_document_id is not null then 'document_backed' when verified_by_owner then 'owner_attested' else trust end
    where id = p_fact_id;
  perform public.log_audit(v_owner, 'owner', 'fact_document_linked', 'evidence_fact', p_fact_id, jsonb_build_object('document_id', p_document_id));
end $$;

-- ---------------------------------------------------------------------------------------------------------------
-- 3. candidate_documents: prior tailored CVs and submission receipts (widened CHECKs, no rewrites)
-- ---------------------------------------------------------------------------------------------------------------
alter table public.candidate_documents drop constraint if exists candidate_documents_kind_check;
alter table public.candidate_documents add constraint candidate_documents_kind_check
  check (kind in ('original_cv','transcript','portfolio','other','prior_tailored_cv','application_receipt','eligibility_document'));
alter table public.candidate_documents drop constraint if exists candidate_documents_content_type_check;
alter table public.candidate_documents add constraint candidate_documents_content_type_check
  check (content_type in ('application/pdf','application/vnd.openxmlformats-officedocument.wordprocessingml.document','image/png','image/jpeg'));
alter table public.candidate_documents drop constraint if exists candidate_documents_storage_key_check;
alter table public.candidate_documents add constraint candidate_documents_storage_key_check
  check (storage_key ~ '^[0-9a-f-]{36}/[0-9a-f-]{36}\.(pdf|docx|png|jpg)$');
-- receipts and eligibility documents live in the application-receipts bucket (private; upload policy already exists)
alter table public.candidate_documents add constraint candidate_documents_bucket_kind
  check ((kind in ('application_receipt') and bucket_id = 'application-receipts') or (kind not in ('application_receipt') and bucket_id = 'candidate-originals'));

create or replace function public.register_candidate_document(p_kind text, p_content_type text, p_size_bytes integer, p_label text) returns table (document_id uuid, storage_key text)
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); v_id uuid := gen_random_uuid(); v_key text; v_ext text; v_bucket text;
begin
  v_ext := case p_content_type when 'application/pdf' then 'pdf' when 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' then 'docx'
                               when 'image/png' then 'png' when 'image/jpeg' then 'jpg' else null end;
  if v_ext is null then raise exception 'VALIDATION: content_type' using errcode = '22023'; end if;
  if v_ext in ('png','jpg') and p_kind <> 'application_receipt' then raise exception 'VALIDATION: images are accepted only as application receipts' using errcode = '22023'; end if;
  if p_size_bytes is null or p_size_bytes <= 0 or p_size_bytes > 10485760 then raise exception 'VALIDATION: size_bytes' using errcode = '22023'; end if;
  v_bucket := case when p_kind = 'application_receipt' then 'application-receipts' else 'candidate-originals' end;
  v_key := v_owner::text || '/' || v_id::text || '.' || v_ext;
  insert into public.candidate_documents(id, owner_id, bucket_id, storage_key, kind, content_type, size_bytes, label)
  values (v_id, v_owner, v_bucket, v_key, p_kind, p_content_type, p_size_bytes, nullif(left(p_label, 120), ''));
  perform public.log_audit(v_owner, 'owner', 'document_registered', 'candidate_document', v_id, jsonb_build_object('kind', p_kind, 'content_type', p_content_type, 'size_bytes', p_size_bytes, 'bucket', v_bucket));
  return query select v_id, v_key;
end $$;
-- the originals upload policy requires a pending candidate_documents row; extend the receipts policy the same way
drop policy if exists owner_upload_receipts on storage.objects;
create policy owner_upload_receipts on storage.objects for insert to authenticated
  with check (bucket_id = 'application-receipts' and (storage.foldername(name))[1] = (select auth.uid())::text and public.is_owner()
    and exists (select 1 from public.candidate_documents d where d.owner_id = (select auth.uid()) and d.bucket_id = 'application-receipts' and d.storage_key = name and d.status = 'pending'));

-- ---------------------------------------------------------------------------------------------------------------
-- 4. prior_opportunities: every historical opportunity, with THREE orthogonal states
--    research_stage   researched | cv_drafted                      (what the owner did before any submission)
--    submission_state unknown | not_submitted | submitted           (only 'submitted' is an application)
--    progress_state   none | acknowledged | assessment | interview | offer | rejected | withdrawn | closed
-- ---------------------------------------------------------------------------------------------------------------
create table if not exists public.prior_opportunities (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  import_batch_id uuid,
  source_ref text,                                         -- e.g. APP-017 (package row id), opaque
  employer text not null,
  employer_normalized text not null,
  role_title text not null,
  title_normalized text not null,
  location_claimed text,
  location_verified boolean not null default false,
  posting_url text check (posting_url is null or posting_url ~ '^https://'),
  posting_url_normalized text,
  ats_requisition_id text,
  canonical_key text check (canonical_key is null or canonical_key ~ '^[a-z]+:[^:]+:.+$'),
  job_id uuid,
  research_stage text not null check (research_stage in ('researched','cv_drafted')),
  submission_state text not null default 'unknown' check (submission_state in ('unknown','not_submitted','submitted')),
  progress_state text not null default 'none' check (progress_state in ('none','acknowledged','assessment','interview','offer','rejected','withdrawn','closed')),
  submitted_on date,
  evidence_class text check (evidence_class in ('T1','T2')),
  evidence_document_id uuid,
  attestation_text text,
  attested_at timestamptz,
  cv_version_ref text,                                      -- package CV id (CV-004 …), opaque
  cv_document_id uuid,
  live_status text not null default 'unknown' check (live_status in ('unknown','open','closed')),
  live_checked_at timestamptz,
  source_snapshot_date date,
  source_row_sha256 text not null check (source_row_sha256 ~ '^[0-9a-f]{64}$'),
  notes text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (owner_id, id),
  unique (owner_id, source_row_sha256),                     -- batch idempotency: re-import inserts 0
  foreign key (owner_id, import_batch_id) references public.import_batches(owner_id, id) on delete restrict,
  foreign key (owner_id, job_id) references public.jobs(owner_id, id) on delete set null,
  foreign key (owner_id, evidence_document_id) references public.candidate_documents(owner_id, id) on delete restrict,
  foreign key (owner_id, cv_document_id) references public.candidate_documents(owner_id, id) on delete restrict,
  -- progression exists only after a confirmed submission
  check (submission_state = 'submitted' or progress_state = 'none'),
  -- a confirmed submission needs a date and evidence: a receipt document (T1) or a dated attestation (T2)
  check (submission_state <> 'submitted' or (
    submitted_on is not null and evidence_class is not null and
    ((evidence_class = 'T1' and evidence_document_id is not null) or
     (evidence_class = 'T2' and attested_at is not null and coalesce(length(trim(attestation_text)),0) >= 10)))),
  check (live_status = 'unknown' or live_checked_at is not null)
);
create unique index if not exists ux_prior_opportunities_canonical on public.prior_opportunities(owner_id, canonical_key) where canonical_key is not null;
create index if not exists idx_prior_opportunities_match on public.prior_opportunities(owner_id, employer_normalized, title_normalized);
create index if not exists idx_prior_opportunities_job on public.prior_opportunities(owner_id, job_id) where job_id is not null;
create trigger trg_prior_opportunities_updated_at before update on public.prior_opportunities for each row execute function public.set_updated_at();
create or replace function public.prior_opportunities_guard() returns trigger language plpgsql as $$
begin
  if old.submission_state = 'submitted' then
    if new.submission_state <> 'submitted' then raise exception 'IMMUTABLE_SUBMISSION: a recorded submission cannot be downgraded' using errcode = '55000'; end if;
    if new.submitted_on is distinct from old.submitted_on or new.evidence_class is distinct from old.evidence_class
       or new.evidence_document_id is distinct from old.evidence_document_id or new.attested_at is distinct from old.attested_at
       or new.attestation_text is distinct from old.attestation_text then
      raise exception 'IMMUTABLE_SUBMISSION: submission evidence cannot be altered' using errcode = '55000';
    end if;
  end if;
  if old.import_batch_id is distinct from new.import_batch_id or old.source_row_sha256 is distinct from new.source_row_sha256 then
    raise exception 'IMMUTABLE_PROVENANCE: import provenance cannot be altered' using errcode = '55000';
  end if;
  return new;
end $$;
create trigger trg_prior_opportunities_guard before update on public.prior_opportunities for each row execute function public.prior_opportunities_guard();
alter table public.prior_opportunities enable row level security;
create policy owner_select_prior_opportunities on public.prior_opportunities for select to authenticated using (owner_id = (select auth.uid()));
-- no INSERT/UPDATE/DELETE policies for authenticated, and the default table grants are revoked explicitly (Supabase grants
-- authenticated ALL on new public tables by default): writes only via the SECURITY DEFINER functions below or the owner-run import.

-- Append-only event log (immutable, like audit_events)
create table if not exists public.prior_opportunity_events (
  id bigserial primary key,
  owner_id uuid not null references auth.users(id) on delete cascade,
  opportunity_id uuid not null,
  event_type text not null check (event_type in ('imported','submission_recorded','submission_denied','marked_not_submitted','progress_set','identity_linked','job_linked','live_status_set','note')),
  from_state text,
  to_state text,
  evidence_class text check (evidence_class in ('T1','T2')),
  evidence_document_id uuid,
  occurred_on date,
  note text,
  created_at timestamptz not null default now(),
  foreign key (owner_id, opportunity_id) references public.prior_opportunities(owner_id, id) on delete cascade
);
create or replace function public.prior_opportunity_events_guard() returns trigger language plpgsql as $$
begin
  -- DELETE is allowed only inside rollback_candidate_import(): the flag must equal the batch id, the batch must be in
  -- 'applied' state, and the event's own opportunity must belong to that batch. A session that merely sets the flag
  -- cannot delete other events, and deleting still needs DELETE privilege (revoked from browser roles).
  if tg_op = 'DELETE' and coalesce(current_setting('internpilot.batch_rollback', true), '') ~ '^[0-9a-f-]{36}$'
     and exists (select 1 from public.prior_opportunities o join public.import_batches b on b.id = o.import_batch_id
                 where o.id = old.opportunity_id and b.id::text = current_setting('internpilot.batch_rollback', true) and b.status = 'applied') then
    return old;
  end if;
  raise exception 'IMMUTABLE_ROW: % rows cannot be % ', tg_table_name, lower(tg_op) using errcode = '55000';
end $$;
create trigger trg_prior_opportunity_events_immutable before update or delete on public.prior_opportunity_events for each row execute function public.prior_opportunity_events_guard();
alter table public.prior_opportunity_events enable row level security;
create policy owner_select_prior_opportunity_events on public.prior_opportunity_events for select to authenticated using (owner_id = (select auth.uid()));

-- The ONLY surface the dashboard, reporting and deduplication may call "applications" from history:
create or replace view public.confirmed_prior_applications with (security_invoker = true) as
  select * from public.prior_opportunities where submission_state = 'submitted';
comment on view public.confirmed_prior_applications is 'Historical applications with submission evidence. Rows with submission_state unknown/not_submitted are NOT applications and must not be counted as such.';

-- ---------------------------------------------------------------------------------------------------------------
-- 5. Owner functions (SECURITY DEFINER, owner-checked, audited)
-- ---------------------------------------------------------------------------------------------------------------
create or replace function public.record_prior_submission(p_id uuid, p_submitted_on date, p_evidence_document_id uuid, p_attestation_text text) returns void
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); r record; v_class text;
begin
  select * into r from public.prior_opportunities where id = p_id and owner_id = v_owner for update;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;
  if p_submitted_on is null then raise exception 'VALIDATION: submitted_on required' using errcode = '22023'; end if;
  if p_evidence_document_id is not null then
    if not exists (select 1 from public.candidate_documents d where d.id = p_evidence_document_id and d.owner_id = v_owner and d.kind = 'application_receipt' and d.status = 'uploaded') then
      raise exception 'VALIDATION: evidence document must be an uploaded application_receipt' using errcode = '22023';
    end if;
    v_class := 'T1';
  elsif coalesce(length(trim(p_attestation_text)),0) >= 10 then
    v_class := 'T2';
  else
    perform public.log_audit(v_owner, 'owner', 'prior_submission_denied', 'prior_opportunity', p_id, jsonb_build_object('reason','no evidence'));
    raise exception 'EVIDENCE_REQUIRED: a receipt document or an explicit attestation (>=10 chars) is required to record a submission' using errcode = '22023';
  end if;
  update public.prior_opportunities set submission_state = 'submitted', submitted_on = p_submitted_on, evidence_class = v_class,
    evidence_document_id = p_evidence_document_id, attestation_text = case when v_class = 'T2' then p_attestation_text end,
    attested_at = case when v_class = 'T2' then now() end where id = p_id;
  insert into public.prior_opportunity_events(owner_id, opportunity_id, event_type, from_state, to_state, evidence_class, evidence_document_id, occurred_on)
  values (v_owner, p_id, 'submission_recorded', r.submission_state, 'submitted', v_class, p_evidence_document_id, p_submitted_on);
  perform public.log_audit(v_owner, 'owner', 'prior_submission_recorded', 'prior_opportunity', p_id, jsonb_build_object('evidence_class', v_class, 'submitted_on', p_submitted_on));
end $$;

create or replace function public.set_prior_progress(p_id uuid, p_state text, p_occurred_on date, p_note text) returns void
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); r record;
begin
  select * into r from public.prior_opportunities where id = p_id and owner_id = v_owner for update;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;
  if r.submission_state <> 'submitted' then raise exception 'STATE_CONFLICT: progress requires a confirmed submission' using errcode = '55000'; end if;
  if p_state not in ('acknowledged','assessment','interview','offer','rejected','withdrawn','closed') then raise exception 'VALIDATION: state' using errcode = '22023'; end if;
  update public.prior_opportunities set progress_state = p_state where id = p_id;
  insert into public.prior_opportunity_events(owner_id, opportunity_id, event_type, from_state, to_state, occurred_on, note)
  values (v_owner, p_id, 'progress_set', r.progress_state, p_state, p_occurred_on, left(p_note, 500));
  perform public.log_audit(v_owner, 'owner', 'prior_progress_set', 'prior_opportunity', p_id, jsonb_build_object('from', r.progress_state, 'to', p_state));
end $$;

create or replace function public.set_prior_not_submitted(p_id uuid, p_note text) returns void
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); r record;
begin
  select * into r from public.prior_opportunities where id = p_id and owner_id = v_owner for update;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;
  if r.submission_state = 'submitted' then raise exception 'STATE_CONFLICT: a recorded submission cannot be reverted here' using errcode = '55000'; end if;
  update public.prior_opportunities set submission_state = 'not_submitted' where id = p_id;
  insert into public.prior_opportunity_events(owner_id, opportunity_id, event_type, from_state, to_state, note) values (v_owner, p_id, 'marked_not_submitted', r.submission_state, 'not_submitted', left(p_note, 500));
  perform public.log_audit(v_owner, 'owner', 'prior_marked_not_submitted', 'prior_opportunity', p_id, '{}'::jsonb);
end $$;

create or replace function public.link_prior_opportunity(p_id uuid, p_posting_url text, p_ats_requisition_id text, p_canonical_key text, p_job_id uuid, p_cv_document_id uuid default null) returns void
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); r record; v_url_norm text;
begin
  select * into r from public.prior_opportunities where id = p_id and owner_id = v_owner for update;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;
  if p_cv_document_id is not null and not exists (select 1 from public.candidate_documents d where d.id = p_cv_document_id and d.owner_id = v_owner
      and d.status = 'uploaded' and d.kind in ('original_cv','prior_tailored_cv')) then
    raise exception 'VALIDATION: cv document must be an uploaded original_cv/prior_tailored_cv of the owner' using errcode = '22023';
  end if;
  if p_posting_url is not null and p_posting_url !~ '^https://' then raise exception 'VALIDATION: posting_url must be https' using errcode = '22023'; end if;
  if p_job_id is not null and not exists (select 1 from public.jobs j where j.id = p_job_id and j.owner_id = v_owner) then raise exception 'NOT_FOUND: job' using errcode = 'P0002'; end if;
  v_url_norm := case when p_posting_url is null then null else lower(regexp_replace(regexp_replace(p_posting_url, '[?#].*$', ''), '/+$', '')) end;
  update public.prior_opportunities set posting_url = coalesce(p_posting_url, posting_url), posting_url_normalized = coalesce(v_url_norm, posting_url_normalized),
    ats_requisition_id = coalesce(p_ats_requisition_id, ats_requisition_id), canonical_key = coalesce(p_canonical_key, canonical_key), job_id = coalesce(p_job_id, job_id),
    cv_document_id = coalesce(p_cv_document_id, cv_document_id) where id = p_id;
  insert into public.prior_opportunity_events(owner_id, opportunity_id, event_type, to_state, note) values (v_owner, p_id, case when p_job_id is null then 'identity_linked' else 'job_linked' end, null, 'identity linked');
  perform public.log_audit(v_owner, 'owner', 'prior_opportunity_linked', 'prior_opportunity', p_id, jsonb_build_object('has_url', p_posting_url is not null, 'has_key', p_canonical_key is not null, 'job_id', p_job_id));
end $$;

-- Service context = a database role that bypasses RLS (Supabase `postgres` worker connection, `service_role`) with no end-user JWT.
-- A null auth.uid() on its own is NOT trusted: an `authenticated`/`anon` session without a subject is rejected.
-- PostgREST sets request.jwt.claim.role for every API request ('anon' | 'authenticated' | 'service_role'); a direct database
-- connection (worker, validator) has no claim and is identified by its session role. current_user is NOT used: inside a
-- SECURITY DEFINER function it is always the function owner.
create or replace function public.is_service_context() returns boolean
language sql stable security definer set search_path = public, pg_temp as $$
  select auth.uid() is null
     and case coalesce(current_setting('request.jwt.claim.role', true), '')
           when 'service_role' then true
           when '' then exists (select 1 from pg_roles r where r.rolname = session_user and (r.rolsuper or r.rolbypassrls))
           else false end;
$$;
revoke all on function public.is_service_context() from public;
grant execute on function public.is_service_context() to authenticated, service_role;

-- Deduplication / "already applied" lookup used by P3 (worker) and the Jobs UI. Pure read; never mutates.
create or replace function public.prior_application_match(p_owner uuid, p_canonical_key text, p_posting_url_normalized text, p_employer_normalized text, p_title_normalized text)
returns table (opportunity_id uuid, match_level text, submission_state text, progress_state text, research_stage text)
language plpgsql stable security definer set search_path = public, pg_temp as $$
begin
  -- browser session: only its own history, and only if it is the configured owner; otherwise an explicit service context is required
  if auth.uid() is not null then
    if auth.uid() <> p_owner then raise exception 'NOT_OWNER' using errcode = '42501'; end if;
    perform public.require_owner();
  elsif not public.is_service_context() then
    raise exception 'UNAUTHENTICATED: no user identity and not a service context' using errcode = '28000';
  end if;
  return query
  with ranked as (
    select o.id, o.submission_state, o.progress_state, o.research_stage,
      case
        when p_canonical_key is not null and o.canonical_key = p_canonical_key then 'exact_key'
        when p_posting_url_normalized is not null and o.posting_url_normalized = p_posting_url_normalized then 'exact_url'
        when o.employer_normalized = p_employer_normalized and o.title_normalized = p_title_normalized then 'probable'
        else null end as level
    from public.prior_opportunities o where o.owner_id = p_owner)
  select ranked.id, ranked.level, ranked.submission_state, ranked.progress_state, ranked.research_stage from ranked where ranked.level is not null
  order by case ranked.level when 'exact_key' then 1 when 'exact_url' then 2 else 3 end;
end $$;
revoke all on function public.prior_application_match(uuid, text, text, text, text) from public;
grant execute on function public.prior_application_match(uuid, text, text, text, text) to authenticated, service_role;

-- Rollback of one import batch: removes only rows of that batch that are still unverified and unreferenced.
create or replace function public.rollback_candidate_import(p_batch_id uuid) returns jsonb
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); b record; n_facts int; n_opps int;
begin
  select * into b from public.import_batches where id = p_batch_id and owner_id = v_owner for update;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;
  if b.status <> 'applied' then raise exception 'STATE_CONFLICT: batch is %', b.status using errcode = '55000'; end if;
  if exists (select 1 from public.evidence_facts f where f.import_batch_id = p_batch_id and (f.verified_by_owner or f.evidence_document_id is not null)) then
    raise exception 'STATE_CONFLICT: batch has owner-verified or document-backed facts; rollback refused' using errcode = '55000';
  end if;
  if exists (select 1 from public.prior_opportunities o where o.import_batch_id = p_batch_id and (o.submission_state = 'submitted' or o.job_id is not null or o.cv_document_id is not null)) then
    raise exception 'STATE_CONFLICT: batch has confirmed submissions or links; rollback refused' using errcode = '55000';
  end if;
  if exists (select 1 from public.job_evaluations e join public.evidence_facts f on f.id = any(e.evidence_fact_ids) where f.import_batch_id = p_batch_id) then
    raise exception 'STATE_CONFLICT: facts of this batch are cited by evaluations; rollback refused' using errcode = '55000';
  end if;
  perform set_config('internpilot.batch_rollback', p_batch_id::text, true);  -- transaction-local, bound to this batch
  delete from public.prior_opportunity_events e where e.owner_id = v_owner
    and e.opportunity_id in (select o.id from public.prior_opportunities o where o.import_batch_id = p_batch_id);  -- while parents are still visible
  delete from public.prior_opportunities where import_batch_id = p_batch_id and owner_id = v_owner; get diagnostics n_opps = row_count;
  delete from public.evidence_facts where import_batch_id = p_batch_id and owner_id = v_owner; get diagnostics n_facts = row_count;
  perform set_config('internpilot.batch_rollback', 'off', true);  -- closed again before the function returns
  update public.import_batches set status = 'rolled_back', rolled_back_at = now() where id = p_batch_id;
  perform public.log_audit(v_owner, 'owner', 'candidate_import_rolled_back', 'import_batch', p_batch_id, jsonb_build_object('facts', n_facts, 'opportunities', n_opps));
  return jsonb_build_object('facts', n_facts, 'opportunities', n_opps);
end $$;

-- Function grants follow the project convention: revoke from public, grant to authenticated (owner-checked inside) and service_role.
do $$ declare f text; begin
  foreach f in array array[
    'public.record_prior_submission(uuid,date,uuid,text)', 'public.set_prior_progress(uuid,text,date,text)', 'public.set_prior_not_submitted(uuid,text)',
    'public.link_prior_opportunity(uuid,text,text,text,uuid,uuid)', 'public.rollback_candidate_import(uuid)', 'public.link_fact_document(uuid,uuid)'] loop
    execute format('revoke all on function %s from public', f);
    execute format('grant execute on function %s to authenticated, service_role', f);
  end loop; end $$;

-- ---------------------------------------------------------------------------------------------------------------
-- 6. Privilege hygiene: Supabase's default privileges grant anon/authenticated ALL on new public relations. Replace them
--    with exactly what the browser needs (SELECT, still filtered by RLS). anon gets nothing. service_role keeps its
--    defaults (worker / import identity). Trigger functions are not callable by API roles.
-- ---------------------------------------------------------------------------------------------------------------
revoke all on public.prior_opportunities, public.prior_opportunity_events, public.import_batches, public.confirmed_prior_applications from anon, authenticated;
grant select on public.prior_opportunities, public.prior_opportunity_events, public.import_batches, public.confirmed_prior_applications to authenticated;
grant select on public.confirmed_prior_applications to service_role;
revoke all on function public.prior_opportunities_guard() from public, anon, authenticated;
revoke all on function public.prior_opportunity_events_guard() from public, anon, authenticated;
revoke all on public.import_batches from authenticated;   -- browser never needs batch rows; the import report lives in the audit log
grant select on public.import_batches to authenticated;   -- …except read access for the Profile "imports" panel (RLS owner-only)

comment on table public.prior_opportunities is 'Owner''s historical opportunities (research leads, drafted CVs, confirmed applications). Only submission_state=submitted is an application; see view confirmed_prior_applications. Never feeds the submission engine; never an approval.';
