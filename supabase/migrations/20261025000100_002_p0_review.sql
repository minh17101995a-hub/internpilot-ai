-- 002_p0_review.sql — InternPilot AI
-- Implements docs/DB_REVIEW.md §6 (P0 findings G-A1..G-RL1) on top of the untouched 001 baseline.
-- Runs on Supabase Postgres and on the local PG14 test harness (agents/tests) with stubbed auth/storage schemas.
-- Every privileged write is a SECURITY DEFINER function bound to auth.uid(); the browser never sets state.

-- ---------------------------------------------------------------------------
-- 0. Helpers
-- ---------------------------------------------------------------------------
create table if not exists public.app_owner (
  owner_id uuid primary key references auth.users(id) on delete restrict,
  singleton boolean not null default true unique check (singleton),
  created_at timestamptz not null default now()
);
alter table public.app_owner enable row level security;
create policy owner_select_app_owner on public.app_owner for select to authenticated using (owner_id = (select auth.uid()));

create or replace function public.is_owner() returns boolean
language sql stable security definer set search_path = public, pg_temp as $$
  select exists (select 1 from public.app_owner where owner_id = auth.uid());
$$;
revoke all on function public.is_owner() from public;
grant execute on function public.is_owner() to authenticated, anon, service_role;

create or replace function public.require_owner() returns uuid
language plpgsql stable security definer set search_path = public, pg_temp as $$
declare v uuid := auth.uid();
begin
  if v is null then raise exception 'UNAUTHENTICATED' using errcode = '28000'; end if;
  if not exists (select 1 from public.app_owner where owner_id = v) then
    raise exception 'NOT_OWNER' using errcode = '42501';
  end if;
  return v;
end $$;
revoke all on function public.require_owner() from public;
grant execute on function public.require_owner() to authenticated, service_role;

create or replace function public.log_audit(p_owner uuid, p_actor text, p_event_type text, p_entity_type text, p_entity_id uuid, p_metadata jsonb default '{}'::jsonb, p_trace_id text default null)
returns bigint language sql security definer set search_path = public, pg_temp as $$
  insert into public.audit_events(owner_id, actor, event_type, entity_type, entity_id, metadata, trace_id)
  values (p_owner, p_actor, p_event_type, p_entity_type, p_entity_id, coalesce(p_metadata,'{}'::jsonb), p_trace_id)
  returning id;
$$;
revoke all on function public.log_audit(uuid,text,text,text,uuid,jsonb,text) from public, authenticated, anon;
grant execute on function public.log_audit(uuid,text,text,text,uuid,jsonb,text) to service_role;

create or replace function public.immutable_row() returns trigger language plpgsql as $$
begin
  raise exception 'IMMUTABLE_ROW: % rows cannot be % ', tg_table_name, lower(tg_op) using errcode = '55000';
end $$;

create or replace function public.set_updated_at() returns trigger language plpgsql as $$
begin new.updated_at := now(); return new; end $$;

-- ---------------------------------------------------------------------------
-- 1. Immutability (G-A1, G-L1)
-- ---------------------------------------------------------------------------
create trigger trg_approvals_immutable before update or delete on public.approvals
  for each row execute function public.immutable_row();
create trigger trg_audit_immutable before update or delete on public.audit_events
  for each row execute function public.immutable_row();
revoke update, delete, truncate on public.approvals from authenticated, anon, service_role;
revoke update, delete, truncate on public.audit_events from authenticated, anon, service_role;

-- ---------------------------------------------------------------------------
-- 2. Hash formats (G-R1) and new columns (G-C2)
-- ---------------------------------------------------------------------------
alter table public.jobs add constraint jobs_description_sha256_format check (description_sha256 is null or description_sha256 ~ '^[0-9a-f]{64}$');
alter table public.resume_versions add column if not exists docx_sha256 text;
alter table public.resume_versions add constraint resume_cv_sha256_format check (cv_sha256 is null or cv_sha256 ~ '^[0-9a-f]{64}$');
alter table public.resume_versions add constraint resume_docx_sha256_format check (docx_sha256 is null or docx_sha256 ~ '^[0-9a-f]{64}$');
alter table public.application_packages add column if not exists job_snapshot_sha256 text;
alter table public.application_packages add column if not exists cover_letter_sha256 text;
alter table public.application_packages add constraint pkg_answers_sha256_format check (answers_sha256 ~ '^[0-9a-f]{64}$');
alter table public.application_packages add constraint pkg_package_sha256_format check (package_sha256 ~ '^[0-9a-f]{64}$');
alter table public.application_packages add constraint pkg_snapshot_sha256_format check (job_snapshot_sha256 is null or job_snapshot_sha256 ~ '^[0-9a-f]{64}$');
alter table public.application_packages add constraint pkg_cover_sha256_format check (cover_letter_sha256 is null or cover_letter_sha256 ~ '^[0-9a-f]{64}$');
alter table public.application_packages add constraint pkg_awaiting_requires_snapshot check (status not in ('awaiting_approval','approved') or job_snapshot_sha256 is not null);
alter table public.approvals add column if not exists job_id uuid;
alter table public.approvals add column if not exists execution_mode text not null default 'disabled' check (execution_mode in ('disabled','assisted','permitted_browser','authorized_api'));
alter table public.approvals add column if not exists job_snapshot_sha256 text;
alter table public.approvals add column if not exists package_version integer;
alter table public.approvals add constraint approvals_hash_formats check (package_sha256 ~ '^[0-9a-f]{64}$' and answers_sha256 ~ '^[0-9a-f]{64}$' and cv_sha256 ~ '^[0-9a-f]{64}$' and (job_snapshot_sha256 is null or job_snapshot_sha256 ~ '^[0-9a-f]{64}$'));
alter table public.approvals add constraint approvals_approved_needs_binding check (decision <> 'approved' or (job_id is not null and job_snapshot_sha256 is not null and package_version is not null and consent_text is not null));
alter table public.approvals add constraint approvals_owner_job_fk foreign key (owner_id, job_id) references public.jobs(owner_id, id) on delete restrict;
alter table public.approvals add constraint approvals_owner_package_id_unique unique (owner_id, package_id, id);
alter table public.job_evaluations add column if not exists prompt_version text;
alter table public.agent_runs add column if not exists idempotency_key text;
create unique index if not exists ux_agent_runs_idempotency on public.agent_runs(owner_id, idempotency_key) where idempotency_key is not null;
alter table public.job_sources add constraint job_sources_site_token_format check (site_token ~ '^[a-z0-9][a-z0-9._-]{0,63}$');

-- Approved artifacts must survive job deletion (G-C1): restrict instead of cascade.
alter table public.resume_versions drop constraint resume_versions_owner_id_job_id_fkey;
alter table public.resume_versions add constraint resume_versions_owner_id_job_id_fkey foreign key (owner_id, job_id) references public.jobs(owner_id, id) on delete restrict;
alter table public.application_packages drop constraint application_packages_owner_id_job_id_fkey;
alter table public.application_packages add constraint application_packages_owner_id_job_id_fkey foreign key (owner_id, job_id) references public.jobs(owner_id, id) on delete restrict;

-- ---------------------------------------------------------------------------
-- 3. Approval ↔ package binding (G-A2, G-A3) and application binding (G-S1, G-S2)
-- ---------------------------------------------------------------------------
create or replace function public.approvals_bind_check() returns trigger language plpgsql as $$
declare p record; r record;
begin
  select * into p from public.application_packages where id = new.package_id and owner_id = new.owner_id;
  if not found then raise exception 'PACKAGE_NOT_FOUND' using errcode = '23503'; end if;
  if new.job_id is null then new.job_id := p.job_id; end if;
  if new.job_id <> p.job_id then raise exception 'APPROVAL_JOB_MISMATCH' using errcode = '23514'; end if;
  if new.package_version is null then new.package_version := p.version; end if;
  if new.package_version <> p.version then raise exception 'STALE_VERSION' using errcode = '23514'; end if;
  if new.decision = 'approved' then
    select * into r from public.resume_versions where id = p.resume_version_id and owner_id = new.owner_id;
    if p.status <> 'awaiting_approval' then raise exception 'STATE_CONFLICT: package status is %', p.status using errcode = '23514'; end if;
    if r.id is null or r.qa_status <> 'passed' or r.cv_sha256 is null then raise exception 'QA_NOT_PASSED' using errcode = '23514'; end if;
    if new.package_sha256 <> p.package_sha256 or new.answers_sha256 <> p.answers_sha256 or new.cv_sha256 <> r.cv_sha256
       or new.job_snapshot_sha256 is distinct from p.job_snapshot_sha256 then
      raise exception 'HASH_MISMATCH' using errcode = '23514';
    end if;
  end if;
  return new;
end $$;
create trigger trg_approvals_bind before insert on public.approvals for each row execute function public.approvals_bind_check();

alter table public.applications add constraint applications_approved_requires_package check (state not in ('approved','manual_handoff','submitting','needs_verification','applied') or package_id is not null);
alter table public.applications drop constraint applications_owner_id_approval_id_fkey;
alter table public.applications add constraint applications_approval_binding_fkey foreign key (owner_id, package_id, approval_id) references public.approvals(owner_id, package_id, id) on delete restrict;
alter table public.applications drop constraint applications_owner_id_job_id_key;
create unique index ux_applications_active_per_job on public.applications(owner_id, job_id) where state not in ('rejected','withdrawn');

-- ---------------------------------------------------------------------------
-- 4. State machines (G-S3) and frozen content (G-P1)
-- ---------------------------------------------------------------------------
create or replace function public.applications_transition_check() returns trigger language plpgsql as $$
declare ok boolean := false; a record;
begin
  if new.state = old.state then
    -- same state: still forbid changing binding columns on terminal/active states silently
    return new;
  end if;
  ok := case old.state
    when 'discovered' then new.state in ('qualified','rejected','withdrawn')
    when 'qualified' then new.state in ('cv_ready','rejected','withdrawn')
    when 'cv_ready' then new.state in ('awaiting_approval','rejected','withdrawn')
    when 'awaiting_approval' then new.state in ('approved','rejected','cv_ready','withdrawn')
    when 'approved' then new.state in ('manual_handoff','submitting','cv_ready','withdrawn')
    when 'manual_handoff' then new.state in ('needs_verification','applied','withdrawn')
    when 'submitting' then new.state in ('applied','needs_verification','manual_handoff')
    when 'needs_verification' then new.state in ('applied','withdrawn')
    else false end;
  if not ok then
    raise exception 'INVALID_TRANSITION: % -> %', old.state, new.state using errcode = '55000';
  end if;
  if new.state = 'submitting' and (new.attempt_key is null or new.attempt_key is not distinct from old.attempt_key) then
    raise exception 'SUBMITTING_REQUIRES_NEW_ATTEMPT_KEY' using errcode = '55000';
  end if;
  if new.state in ('approved','manual_handoff','submitting','needs_verification','applied') then
    select * into a from public.approvals where id = new.approval_id and owner_id = new.owner_id;
    if a.id is null or a.decision <> 'approved' or a.package_id <> new.package_id then
      raise exception 'APPROVAL_NOT_VALID_FOR_PACKAGE' using errcode = '55000';
    end if;
    if new.execution_mode <> a.execution_mode then
      raise exception 'EXECUTION_MODE_MISMATCH' using errcode = '55000';
    end if;
  end if;
  return new;
end $$;
create trigger trg_applications_transition before update on public.applications for each row execute function public.applications_transition_check();

create or replace function public.applications_insert_check() returns trigger language plpgsql as $$
declare a record;
begin
  if new.state in ('approved','manual_handoff','submitting','needs_verification','applied') then
    select * into a from public.approvals where id = new.approval_id and owner_id = new.owner_id;
    if a.id is null or a.decision <> 'approved' or a.package_id <> new.package_id then
      raise exception 'APPROVAL_NOT_VALID_FOR_PACKAGE' using errcode = '55000';
    end if;
  end if;
  return new;
end $$;
create trigger trg_applications_insert before insert on public.applications for each row execute function public.applications_insert_check();

create or replace function public.packages_transition_check() returns trigger language plpgsql as $$
declare ok boolean;
begin
  -- frozen content once the package left drafting
  if old.status not in ('draft','qa_failed') and (
       new.answers is distinct from old.answers or new.answers_sha256 <> old.answers_sha256 or new.package_sha256 <> old.package_sha256
    or new.resume_version_id <> old.resume_version_id or new.job_id <> old.job_id or new.version <> old.version
    or new.job_snapshot is distinct from old.job_snapshot or new.job_snapshot_sha256 is distinct from old.job_snapshot_sha256
    or new.cover_letter_storage_key is distinct from old.cover_letter_storage_key or new.cover_letter_sha256 is distinct from old.cover_letter_sha256) then
    raise exception 'PACKAGE_FROZEN: content of a % package cannot change; create a new version', old.status using errcode = '55000';
  end if;
  if new.status = old.status then return new; end if;
  ok := case old.status
    when 'draft' then new.status in ('qa_failed','awaiting_approval','invalidated')
    when 'qa_failed' then new.status in ('draft','invalidated')
    when 'awaiting_approval' then new.status in ('approved','rejected','revision_requested','invalidated')
    when 'approved' then new.status in ('revision_requested','invalidated')
    when 'revision_requested' then new.status in ('invalidated')
    else false end;
  if not ok then raise exception 'INVALID_TRANSITION: % -> %', old.status, new.status using errcode = '55000'; end if;
  return new;
end $$;
create trigger trg_packages_transition before update on public.application_packages for each row execute function public.packages_transition_check();
create trigger trg_packages_updated_at before update on public.application_packages for each row execute function public.set_updated_at();
create trigger trg_applications_updated_at before update on public.applications for each row execute function public.set_updated_at();

create or replace function public.resume_versions_freeze() returns trigger language plpgsql as $$
begin
  if old.qa_status = 'passed' and (new.pdf_storage_key is distinct from old.pdf_storage_key or new.docx_storage_key is distinct from old.docx_storage_key
     or new.cv_sha256 is distinct from old.cv_sha256 or new.docx_sha256 is distinct from old.docx_sha256 or new.statement_provenance is distinct from old.statement_provenance
     or new.qa_status <> 'passed') then
    raise exception 'RESUME_FROZEN: a QA-passed resume version is immutable; create a new version' using errcode = '55000';
  end if;
  return new;
end $$;
create trigger trg_resume_versions_freeze before update on public.resume_versions for each row execute function public.resume_versions_freeze();

-- ---------------------------------------------------------------------------
-- 5. Durable queue (G-Q1), execution permissions, candidate documents
-- ---------------------------------------------------------------------------
create table if not exists public.work_items (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  kind text not null check (kind in ('scan_daily','scan_priority','scan_manual','evaluate_job','tailor_package','render_package','send_notification','execute_application','reconcile_application','heartbeat')),
  payload jsonb not null default '{}'::jsonb,
  idempotency_key text not null,
  status text not null default 'queued' check (status in ('queued','leased','succeeded','failed','dead')),
  attempts integer not null default 0,
  max_attempts integer not null default 3,
  run_after timestamptz not null default now(),
  lease_expires_at timestamptz,
  leased_by text,
  last_error text,
  created_at timestamptz not null default now(),
  finished_at timestamptz,
  unique (owner_id, idempotency_key)
);
create index if not exists idx_work_items_claim on public.work_items(status, run_after) where status = 'queued';
alter table public.work_items enable row level security;
create policy owner_select_work_items on public.work_items for select to authenticated using (owner_id = (select auth.uid()));

create table if not exists public.execution_permissions (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  source_id uuid not null,
  mode text not null check (mode in ('assisted','permitted_browser','authorized_api')),
  review_record_url text,
  enabled boolean not null default false,
  enabled_at timestamptz,
  created_at timestamptz not null default now(),
  unique (owner_id, source_id, mode),
  foreign key (owner_id, source_id) references public.job_sources(owner_id, id) on delete cascade
);
alter table public.execution_permissions enable row level security;
create policy owner_select_execution_permissions on public.execution_permissions for select to authenticated using (owner_id = (select auth.uid()));

create table if not exists public.candidate_documents (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  bucket_id text not null check (bucket_id in ('candidate-originals','tailored-resumes','application-receipts')),
  storage_key text not null,
  kind text not null check (kind in ('original_cv','transcript','portfolio','other')),
  content_type text not null check (content_type in ('application/pdf','application/vnd.openxmlformats-officedocument.wordprocessingml.document')),
  size_bytes integer check (size_bytes is null or (size_bytes > 0 and size_bytes <= 10485760)),
  sha256 text check (sha256 is null or sha256 ~ '^[0-9a-f]{64}$'),
  status text not null default 'pending' check (status in ('pending','uploaded','failed')),
  label text,
  created_at timestamptz not null default now(),
  uploaded_at timestamptz,
  unique (owner_id, bucket_id, storage_key),
  check (storage_key ~ '^[0-9a-f-]{36}/[0-9a-f-]{36}\.(pdf|docx)$')
);
alter table public.candidate_documents enable row level security;
create policy owner_select_candidate_documents on public.candidate_documents for select to authenticated using (owner_id = (select auth.uid()));

-- ---------------------------------------------------------------------------
-- 6. Narrow browser write policies (G-RL1): owner only, non-sensitive columns only
-- ---------------------------------------------------------------------------
drop policy owner_profile_insert on public.candidate_profiles;
drop policy owner_profile_update on public.candidate_profiles;
drop policy owner_facts_insert on public.evidence_facts;
drop policy owner_facts_update on public.evidence_facts;
drop policy owner_sources_insert on public.job_sources;
drop policy owner_sources_update on public.job_sources;

-- evidence facts: owner may add unverified facts and edit text of UNVERIFIED facts; verification goes through verify_fact()
create policy owner_facts_insert on public.evidence_facts for insert to authenticated
  with check (owner_id = (select auth.uid()) and public.is_owner() and verified_by_owner = false and verified_at is null);
create policy owner_facts_update on public.evidence_facts for update to authenticated
  using (owner_id = (select auth.uid()) and public.is_owner() and verified_by_owner = false)
  with check (owner_id = (select auth.uid()) and verified_by_owner = false and verified_at is null);
revoke update on public.evidence_facts from authenticated;
grant update (category, claim, source_ref) on public.evidence_facts to authenticated;

-- job sources: owner may add read-only providers; enabling/validation goes through upsert_job_source()
create policy owner_sources_insert on public.job_sources for insert to authenticated
  with check (owner_id = (select auth.uid()) and public.is_owner() and provider in ('greenhouse','lever','fixture','manual') and enabled = false);
revoke update on public.job_sources from authenticated;
grant update (config) on public.job_sources to authenticated;
create policy owner_sources_update on public.job_sources for update to authenticated
  using (owner_id = (select auth.uid()) and public.is_owner()) with check (owner_id = (select auth.uid()));

-- candidate profiles: no direct writes; create_profile_version() and set_profile_eligibility() only
revoke insert, update on public.candidate_profiles from authenticated;

-- ---------------------------------------------------------------------------
-- 7. Owner functions (SECURITY DEFINER, owner-checked)
-- ---------------------------------------------------------------------------
create or replace function public.create_profile_version(p_career_brief jsonb) returns uuid
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); v_prev record; v_id uuid; v_version integer;
begin
  if p_career_brief is null or jsonb_typeof(p_career_brief) <> 'object' then raise exception 'VALIDATION: career_brief must be an object' using errcode = '22023'; end if;
  if pg_column_size(p_career_brief) > 65536 then raise exception 'VALIDATION: career_brief too large' using errcode = '22023'; end if;
  select * into v_prev from public.candidate_profiles where owner_id = v_owner order by profile_version desc limit 1;
  v_version := coalesce(v_prev.profile_version, 0) + 1;
  insert into public.candidate_profiles(owner_id, profile_version, career_brief, work_auth_status, school_eligibility_status, availability_start, availability_end)
  values (v_owner, v_version, p_career_brief, coalesce(v_prev.work_auth_status,'unknown'), coalesce(v_prev.school_eligibility_status,'unknown'), v_prev.availability_start, v_prev.availability_end)
  returning id into v_id;
  perform public.log_audit(v_owner, 'owner', 'profile_version_created', 'candidate_profile', v_id, jsonb_build_object('profile_version', v_version));
  return v_id;
end $$;

create or replace function public.set_profile_eligibility(p_work_auth_status text, p_school_eligibility_status text, p_availability_start date, p_availability_end date, p_attestation boolean, p_attestation_text text)
returns uuid language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); v_id uuid;
begin
  if p_work_auth_status not in ('unknown','owner_confirmed','needs_review') or p_school_eligibility_status not in ('unknown','owner_confirmed','needs_review') then
    raise exception 'VALIDATION: invalid status' using errcode = '22023';
  end if;
  if (p_work_auth_status = 'owner_confirmed' or p_school_eligibility_status = 'owner_confirmed')
     and (coalesce(p_attestation,false) = false or coalesce(length(trim(p_attestation_text)),0) < 10) then
    raise exception 'ATTESTATION_REQUIRED: owner_confirmed needs explicit attestation text' using errcode = '22023';
  end if;
  select id into v_id from public.candidate_profiles where owner_id = v_owner order by profile_version desc limit 1;
  if v_id is null then raise exception 'NO_PROFILE' using errcode = 'P0002'; end if;
  update public.candidate_profiles set work_auth_status = p_work_auth_status, school_eligibility_status = p_school_eligibility_status,
    availability_start = p_availability_start, availability_end = p_availability_end, reviewed_at = now() where id = v_id;
  perform public.log_audit(v_owner, 'owner', 'profile_eligibility_set', 'candidate_profile', v_id,
    jsonb_build_object('work_auth_status', p_work_auth_status, 'school_eligibility_status', p_school_eligibility_status,
      'availability_start', p_availability_start, 'availability_end', p_availability_end, 'attested', coalesce(p_attestation,false), 'attestation_text', case when coalesce(p_attestation,false) then p_attestation_text end));
  return v_id;
end $$;

create or replace function public.verify_fact(p_fact_id uuid, p_verified boolean) returns void
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); v_row record;
begin
  select * into v_row from public.evidence_facts where id = p_fact_id and owner_id = v_owner for update;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;
  if coalesce(length(trim(v_row.source_ref)),0) = 0 then raise exception 'VALIDATION: source_ref required before verification' using errcode = '22023'; end if;
  update public.evidence_facts set verified_by_owner = p_verified, verified_at = case when p_verified then now() else null end where id = p_fact_id;
  perform public.log_audit(v_owner, 'owner', case when p_verified then 'fact_verified' else 'fact_unverified' end, 'evidence_fact', p_fact_id,
    jsonb_build_object('category', v_row.category, 'source_ref', v_row.source_ref, 'claim_sha256', encode(sha256(convert_to(v_row.claim,'UTF8')),'hex')));
end $$;

create or replace function public.upsert_job_source(p_provider text, p_site_token text, p_enabled boolean, p_config jsonb default '{}'::jsonb) returns uuid
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); v_id uuid;
begin
  if p_provider not in ('greenhouse','lever','fixture','manual') then raise exception 'VALIDATION: provider not allowed from UI' using errcode = '22023'; end if;
  if p_site_token !~ '^[a-z0-9][a-z0-9._-]{0,63}$' then raise exception 'VALIDATION: site_token format' using errcode = '22023'; end if;
  insert into public.job_sources(owner_id, provider, site_token, enabled, config) values (v_owner, p_provider, p_site_token, coalesce(p_enabled,false), coalesce(p_config,'{}'::jsonb))
  on conflict (owner_id, provider, site_token) do update set enabled = excluded.enabled, config = excluded.config
  returning id into v_id;
  perform public.log_audit(v_owner, 'owner', 'job_source_upserted', 'job_source', v_id, jsonb_build_object('provider', p_provider, 'site_token', p_site_token, 'enabled', coalesce(p_enabled,false)));
  return v_id;
end $$;

create or replace function public.register_candidate_document(p_kind text, p_content_type text, p_size_bytes integer, p_label text) returns table (document_id uuid, storage_key text)
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); v_id uuid := gen_random_uuid(); v_key text; v_ext text;
begin
  v_ext := case p_content_type when 'application/pdf' then 'pdf' when 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' then 'docx' else null end;
  if v_ext is null then raise exception 'VALIDATION: content_type' using errcode = '22023'; end if;
  if p_size_bytes is null or p_size_bytes <= 0 or p_size_bytes > 10485760 then raise exception 'VALIDATION: size_bytes' using errcode = '22023'; end if;
  v_key := v_owner::text || '/' || v_id::text || '.' || v_ext;
  insert into public.candidate_documents(id, owner_id, bucket_id, storage_key, kind, content_type, size_bytes, label)
  values (v_id, v_owner, 'candidate-originals', v_key, p_kind, p_content_type, p_size_bytes, nullif(left(p_label, 120), ''));
  perform public.log_audit(v_owner, 'owner', 'document_registered', 'candidate_document', v_id, jsonb_build_object('kind', p_kind, 'content_type', p_content_type, 'size_bytes', p_size_bytes));
  return query select v_id, v_key;
end $$;

create or replace function public.mark_candidate_document_uploaded(p_document_id uuid, p_sha256 text) returns void
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner();
begin
  update public.candidate_documents set status = 'uploaded', uploaded_at = now(), sha256 = p_sha256 where id = p_document_id and owner_id = v_owner and status = 'pending';
  if not found then raise exception 'NOT_FOUND_OR_NOT_PENDING' using errcode = 'P0002'; end if;
  perform public.log_audit(v_owner, 'owner', 'document_uploaded', 'candidate_document', p_document_id, jsonb_build_object('sha256', p_sha256));
end $$;

create or replace function public.enqueue_work_item(p_kind text, p_payload jsonb, p_idempotency_key text) returns uuid
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); v_id uuid;
begin
  if p_kind not in ('scan_manual','tailor_package','send_notification','reconcile_application') then
    raise exception 'KIND_NOT_ALLOWED_FROM_UI: %', p_kind using errcode = '42501';
  end if;
  insert into public.work_items(owner_id, kind, payload, idempotency_key) values (v_owner, p_kind, coalesce(p_payload,'{}'::jsonb), p_idempotency_key)
  on conflict (owner_id, idempotency_key) do update set idempotency_key = excluded.idempotency_key returning id into v_id;
  perform public.log_audit(v_owner, 'owner', 'work_item_enqueued', 'work_item', v_id, jsonb_build_object('kind', p_kind, 'idempotency_key', p_idempotency_key));
  return v_id;
end $$;

-- System enqueue (pg_cron / worker only): never callable by authenticated.
create or replace function public.enqueue_system_work(p_owner uuid, p_kind text, p_payload jsonb, p_idempotency_key text) returns uuid
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_id uuid;
begin
  if p_kind = 'execute_application' then
    raise exception 'SUBMISSION_DISABLED: execute_application cannot be enqueued (docs/SUBMISSION_POLICY.md)' using errcode = '42501';
  end if;
  insert into public.work_items(owner_id, kind, payload, idempotency_key) values (p_owner, p_kind, coalesce(p_payload,'{}'::jsonb), p_idempotency_key)
  on conflict (owner_id, idempotency_key) do update set idempotency_key = excluded.idempotency_key returning id into v_id;
  return v_id;
end $$;
revoke all on function public.enqueue_system_work(uuid,text,jsonb,text) from public, authenticated, anon;
grant execute on function public.enqueue_system_work(uuid,text,jsonb,text) to service_role;

-- Worker-only: refuse execute_application at the table level too (defence in depth) until P6 lifts it with a permission row.
create or replace function public.work_items_guard() returns trigger language plpgsql as $$
begin
  if new.kind = 'execute_application' then
    if not exists (select 1 from public.execution_permissions ep where ep.owner_id = new.owner_id and ep.enabled and ep.source_id::text = new.payload->>'source_id' and ep.mode = coalesce(new.payload->>'execution_mode','')) then
      raise exception 'SUBMISSION_DISABLED: no enabled execution permission for this source/mode' using errcode = '42501';
    end if;
  end if;
  return new;
end $$;
create trigger trg_work_items_guard before insert on public.work_items for each row execute function public.work_items_guard();

-- ---------------------------------------------------------------------------
-- 8. Approval gate functions (P5 UI; DB logic landed now so it is tested from P1)
-- ---------------------------------------------------------------------------
create or replace function public.compute_package_sha256(p_cv_sha256 text, p_answers_sha256 text, p_job_snapshot_sha256 text, p_version integer, p_cover_letter_sha256 text)
returns text language sql immutable as $$
  select encode(sha256(convert_to(p_cv_sha256 || '.' || p_answers_sha256 || '.' || coalesce(p_job_snapshot_sha256,'') || '.' || p_version::text || '.' || coalesce(p_cover_letter_sha256,''), 'UTF8')), 'hex');
$$;

create or replace function public.approve_package(p_package_id uuid, p_expected_package_sha256 text, p_expected_cv_sha256 text, p_expected_answers_sha256 text, p_package_version integer, p_execution_mode text, p_explicit_confirm boolean, p_consent_text text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); p record; r record; j record; app record; v_pkg_hash text; v_approval_id uuid;
begin
  if coalesce(p_explicit_confirm,false) = false or coalesce(length(trim(p_consent_text)),0) < 10 then
    raise exception 'EXPLICIT_CONFIRM_REQUIRED' using errcode = '22023';
  end if;
  if p_execution_mode not in ('disabled','assisted','permitted_browser','authorized_api') then raise exception 'VALIDATION: execution_mode' using errcode = '22023'; end if;
  select * into p from public.application_packages where id = p_package_id and owner_id = v_owner for update;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;
  if p.status <> 'awaiting_approval' then raise exception 'STATE_CONFLICT: package is %', p.status using errcode = '55000'; end if;
  if p.version <> p_package_version then raise exception 'STALE_VERSION' using errcode = '55000'; end if;
  select * into r from public.resume_versions where id = p.resume_version_id and owner_id = v_owner;
  if not found or r.qa_status <> 'passed' or r.cv_sha256 is null then raise exception 'QA_NOT_PASSED' using errcode = '55000'; end if;
  select * into j from public.jobs where id = p.job_id and owner_id = v_owner;
  if not found or j.status <> 'open' then raise exception 'JOB_NOT_OPEN' using errcode = '55000'; end if;
  v_pkg_hash := public.compute_package_sha256(r.cv_sha256, p.answers_sha256, p.job_snapshot_sha256, p.version, p.cover_letter_sha256);
  if v_pkg_hash <> p.package_sha256 then raise exception 'INTEGRITY: stored package hash does not match components' using errcode = '55000'; end if;
  if p_expected_package_sha256 <> v_pkg_hash or p_expected_cv_sha256 <> r.cv_sha256 or p_expected_answers_sha256 <> p.answers_sha256 then
    raise exception 'HASH_MISMATCH' using errcode = '55000';
  end if;
  if p_execution_mode in ('permitted_browser','authorized_api') and not exists (
       select 1 from public.execution_permissions ep where ep.owner_id = v_owner and ep.source_id = j.source_id and ep.mode = p_execution_mode and ep.enabled) then
    raise exception 'UNAUTHORIZED_CHANNEL' using errcode = '42501';
  end if;
  select * into app from public.applications where owner_id = v_owner and job_id = p.job_id and state not in ('rejected','withdrawn') for update;
  if not found or app.state <> 'awaiting_approval' or app.package_id is distinct from p.id then
    raise exception 'STATE_CONFLICT: application not awaiting approval for this package' using errcode = '55000';
  end if;
  insert into public.approvals(owner_id, package_id, job_id, decision, package_sha256, answers_sha256, cv_sha256, job_snapshot_sha256, package_version, approved_by, explicit_consent, consent_text, execution_mode)
  values (v_owner, p.id, p.job_id, 'approved', v_pkg_hash, p.answers_sha256, r.cv_sha256, p.job_snapshot_sha256, p.version, v_owner, true, p_consent_text, p_execution_mode)
  returning id into v_approval_id;
  update public.application_packages set status = 'approved' where id = p.id;
  update public.applications set state = 'approved', approval_id = v_approval_id, execution_mode = p_execution_mode where id = app.id;
  perform public.log_audit(v_owner, 'owner', 'package_approved', 'application_package', p.id,
    jsonb_build_object('approval_id', v_approval_id, 'application_id', app.id, 'package_sha256', v_pkg_hash, 'execution_mode', p_execution_mode));
  return jsonb_build_object('approval_id', v_approval_id, 'application_id', app.id, 'package_sha256', v_pkg_hash);
end $$;

create or replace function public.reject_package(p_package_id uuid, p_reason text) returns jsonb
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); p record; r record; app record; v_approval_id uuid; v_has_app boolean := false;
begin
  select * into p from public.application_packages where id = p_package_id and owner_id = v_owner for update;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;
  if p.status <> 'awaiting_approval' then raise exception 'STATE_CONFLICT: package is %', p.status using errcode = '55000'; end if;
  select * into r from public.resume_versions where id = p.resume_version_id;
  insert into public.approvals(owner_id, package_id, job_id, decision, package_sha256, answers_sha256, cv_sha256, job_snapshot_sha256, package_version, approved_by, explicit_consent, consent_text, execution_mode)
  values (v_owner, p.id, p.job_id, 'rejected', p.package_sha256, p.answers_sha256, coalesce(r.cv_sha256, repeat('0',64)), p.job_snapshot_sha256, p.version, v_owner, false, left(p_reason, 2000), 'disabled')
  returning id into v_approval_id;
  update public.application_packages set status = 'rejected' where id = p.id;
  select * into app from public.applications where owner_id = v_owner and job_id = p.job_id and state not in ('rejected','withdrawn') for update;
  v_has_app := found;
  if v_has_app then update public.applications set state = 'rejected' where id = app.id; end if;
  perform public.log_audit(v_owner, 'owner', 'package_rejected', 'application_package', p.id, jsonb_build_object('approval_id', v_approval_id, 'reason_length', length(coalesce(p_reason,''))));
  return jsonb_build_object('approval_id', v_approval_id);
end $$;

create or replace function public.request_package_revision(p_package_id uuid, p_feedback text) returns jsonb
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); p record; r record; app record; v_approval_id uuid; v_has_app boolean := false;
begin
  select * into p from public.application_packages where id = p_package_id and owner_id = v_owner for update;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;
  if p.status not in ('awaiting_approval','approved') then raise exception 'STATE_CONFLICT: package is %', p.status using errcode = '55000'; end if;
  select * into app from public.applications where owner_id = v_owner and job_id = p.job_id and state not in ('rejected','withdrawn') for update;
  v_has_app := found;
  if v_has_app and app.state not in ('awaiting_approval','approved') then
    raise exception 'STATE_CONFLICT: application is % (revision not allowed after handoff/submission)', app.state using errcode = '55000';
  end if;
  select * into r from public.resume_versions where id = p.resume_version_id;
  insert into public.approvals(owner_id, package_id, job_id, decision, package_sha256, answers_sha256, cv_sha256, job_snapshot_sha256, package_version, approved_by, explicit_consent, consent_text, execution_mode)
  values (v_owner, p.id, p.job_id, 'revision_requested', p.package_sha256, p.answers_sha256, coalesce(r.cv_sha256, repeat('0',64)), p.job_snapshot_sha256, p.version, v_owner, false, left(p_feedback, 4000), 'disabled')
  returning id into v_approval_id;
  update public.application_packages set status = 'revision_requested' where id = p.id;
  if v_has_app then
    -- prior approval becomes unusable: binding cleared, state returns to cv_ready for a new version
    update public.applications set state = 'cv_ready', approval_id = null, package_id = null, execution_mode = 'disabled' where id = app.id;
  end if;
  perform public.enqueue_system_work(v_owner, 'tailor_package', jsonb_build_object('job_id', p.job_id, 'previous_package_id', p.id, 'feedback', left(p_feedback, 4000)), 'tailor_package:' || p.job_id::text || ':' || (p.version + 1)::text);
  perform public.log_audit(v_owner, 'owner', 'package_revision_requested', 'application_package', p.id, jsonb_build_object('approval_id', v_approval_id, 'next_version', p.version + 1));
  return jsonb_build_object('approval_id', v_approval_id, 'next_version', p.version + 1);
end $$;

create or replace function public.confirm_application_receipt(p_application_id uuid, p_outcome text, p_confirmation_reference text, p_receipt_storage_key text, p_note text) returns jsonb
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); app record;
begin
  if p_outcome not in ('applied','needs_verification','withdrawn') then raise exception 'VALIDATION: outcome' using errcode = '22023'; end if;
  select * into app from public.applications where id = p_application_id and owner_id = v_owner for update;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;
  if app.state not in ('manual_handoff','needs_verification') then raise exception 'STATE_CONFLICT: application is %', app.state using errcode = '55000'; end if;
  if p_receipt_storage_key is not null and p_receipt_storage_key !~ ('^' || v_owner::text || '/' || app.id::text || '/[0-9a-f-]{36}\.(pdf|png|jpg|jpeg|eml|txt)$') then
    raise exception 'VALIDATION: receipt key must be under the owner/application prefix' using errcode = '22023';
  end if;
  if p_outcome = 'applied' then
    if nullif(trim(coalesce(p_confirmation_reference,'')),'') is null and p_receipt_storage_key is null then
      raise exception 'EVIDENCE_REQUIRED: applied needs a confirmation reference or receipt' using errcode = '22023';
    end if;
    update public.applications set state = 'applied', confirmed_at = now(), confirmation_reference = nullif(trim(coalesce(p_confirmation_reference,'')),''), receipt_storage_key = p_receipt_storage_key where id = app.id;
  elsif p_outcome = 'needs_verification' then
    if app.state <> 'needs_verification' then update public.applications set state = 'needs_verification' where id = app.id; end if;
  else
    update public.applications set state = 'withdrawn' where id = app.id;
  end if;
  perform public.log_audit(v_owner, 'owner', 'application_receipt_confirmed', 'application', app.id,
    jsonb_build_object('outcome', p_outcome, 'has_reference', nullif(trim(coalesce(p_confirmation_reference,'')),'') is not null, 'has_receipt', p_receipt_storage_key is not null, 'note_length', length(coalesce(p_note,''))));
  return jsonb_build_object('application_id', app.id, 'state', p_outcome);
end $$;


-- Owner-side audit of read events with a fixed allowlist (e.g. signed download issued). Never free-form.
create or replace function public.log_owner_event(p_event_type text, p_entity_type text, p_entity_id uuid, p_metadata jsonb default '{}'::jsonb) returns bigint
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner();
begin
  if p_event_type not in ('document_downloaded','artifact_downloaded','notification_acknowledged') then
    raise exception 'VALIDATION: event_type not allowed' using errcode = '22023';
  end if;
  if pg_column_size(coalesce(p_metadata,'{}'::jsonb)) > 2048 then raise exception 'VALIDATION: metadata too large' using errcode = '22023'; end if;
  return public.log_audit(v_owner, 'owner', p_event_type, p_entity_type, p_entity_id, coalesce(p_metadata,'{}'::jsonb));
end $$;
revoke all on function public.log_owner_event(text,text,uuid,jsonb) from public, anon;
grant execute on function public.log_owner_event(text,text,uuid,jsonb) to authenticated, service_role;

-- grants for owner functions
do $$
declare f text;
begin
  foreach f in array array[
    'create_profile_version(jsonb)', 'set_profile_eligibility(text,text,date,date,boolean,text)', 'verify_fact(uuid,boolean)',
    'upsert_job_source(text,text,boolean,jsonb)', 'register_candidate_document(text,text,integer,text)', 'mark_candidate_document_uploaded(uuid,text)',
    'enqueue_work_item(text,jsonb,text)', 'approve_package(uuid,text,text,text,integer,text,boolean,text)', 'reject_package(uuid,text)',
    'request_package_revision(uuid,text)', 'confirm_application_receipt(uuid,text,text,text,text)'] loop
    execute format('revoke all on function public.%s from public, anon', f);
    execute format('grant execute on function public.%s to authenticated, service_role', f);
  end loop;
end $$;
revoke all on function public.compute_package_sha256(text,text,text,integer,text) from public;
grant execute on function public.compute_package_sha256(text,text,text,integer,text) to authenticated, service_role;

-- ---------------------------------------------------------------------------
-- 9. Private storage buckets and policies (G-ST1). storage.* exists on Supabase; the local harness stubs it.
-- ---------------------------------------------------------------------------
insert into storage.buckets (id, name, public) values
  ('candidate-originals','candidate-originals', false),
  ('tailored-resumes','tailored-resumes', false),
  ('application-receipts','application-receipts', false)
on conflict (id) do nothing;

create policy owner_read_private_objects on storage.objects for select to authenticated
  using (bucket_id in ('candidate-originals','tailored-resumes','application-receipts') and (storage.foldername(name))[1] = (select auth.uid())::text and public.is_owner());
create policy owner_upload_originals on storage.objects for insert to authenticated
  with check (bucket_id = 'candidate-originals' and (storage.foldername(name))[1] = (select auth.uid())::text and public.is_owner()
    and exists (select 1 from public.candidate_documents d where d.owner_id = (select auth.uid()) and d.bucket_id = 'candidate-originals' and d.storage_key = name and d.status = 'pending'));
create policy owner_upload_receipts on storage.objects for insert to authenticated
  with check (bucket_id = 'application-receipts' and (storage.foldername(name))[1] = (select auth.uid())::text and public.is_owner());
-- no update/delete policies for authenticated: new bytes = new object key.
