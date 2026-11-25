-- 007_internpilot2_pipeline.proposed.sql — PROPOSED, NOT APPLIED. Owner approval required.
-- InternPilot 2.0 pipeline storage (docs/v2/03_DATA_MODEL_AND_MIGRATION_PLAN.md). On approval this file is copied
-- verbatim to supabase/migrations/<timestamp>_007_internpilot2_pipeline.sql and applied with the validator pattern
-- used for 004-006 (preflight, dry run, --apply only on the owner's explicit instruction, post-validation).
--
-- ADDITIVE ONLY. New tables, triggers, policies and functions. No existing table, column, constraint, policy, function
-- or row is changed or dropped; `applications`, `approvals`, `resume_versions`, `notifications`, `jobs`,
-- `prior_opportunities` and `evidence_facts` are untouched. Compensating script: 007_rollback.proposed.sql.
-- RE-RUNNABLE: every statement is guarded (if not exists / or replace / on conflict / catalogue checks), so applying the
-- file a second time changes nothing; a post-check at the end refuses a database where an object has another shape.
-- P4.1 review (18 Nov 2026): event order by a sequence, history rows are never removed by a cascade (RESTRICT), the
-- worker role cannot set `state` or re-point a row, owner-only moves are re-checked in the trigger, an idempotency key
-- cannot be reused for a different change, and a delivery attempt must belong to its notification's owner.
-- G-C3 revision (21 Nov 2026, P4.4): section 8 grants explicitly instead of relying on the project's default
-- privileges, so 007 gives the same privileges on a legacy project, on a 2026-default project and after proposal
-- 009; service_role's evaluation update gets the SELECT it needs on the row keys (docs/v2/17, section 2).
--
-- What it adds
--   pipeline_transitions          the allowed state changes (generated from agents/src/internpilot/pipeline/state.py;
--                                 a test compares the two, so they cannot drift apart silently)
--   opportunity_pipeline          current 2.0 state, score and open conditions of one discovered job
--   opportunity_events            append-only log of every state change and of non-transition events
--   job_snapshots                 append-only, timestamped observations of a posting (new / changed / reopened / closed)
--   notification_attempts         append-only delivery attempts for a row of `notifications` (attempted / sent / failed)
--   candidate_screening_profiles  versioned owner-provided screening constraints (languages, availability, skills)
--   pipeline_register(), pipeline_transition(), pipeline_event(), save_screening_profile()
--
-- Rules enforced in the database, not only in the worker
--   * a state changes only through pipeline_transition(); a direct UPDATE of `state` is refused
--   * OWNER_REVIEWED, REJECTED_BY_OWNER, SUBMITTED_USER_CONFIRMED and every override need the signed-in owner
--   * SUBMITTED_USER_CONFIRMED needs the owner's own statement; it can never follow from opening a link, downloading
--     a CV or any inferred signal, and it is final
--   * a mandatory eligibility conflict (hard_conflict) can never be moved to SHORTLISTED
--   * nothing here submits, enqueues or permits an application: `execute_application` stays refused (002)

-- ---------------------------------------------------------------------------------------------------------------
-- 1. Allowed transitions (reference data)
-- ---------------------------------------------------------------------------------------------------------------
create table if not exists public.pipeline_transitions (
  from_state text not null,
  to_state text not null,
  owner_only boolean not null default false,   -- the target is an owner decision
  is_override boolean not null default false,  -- owner override of an automatic outcome: needs a written reason
  primary key (from_state, to_state)
);
insert into public.pipeline_transitions(from_state, to_state, owner_only, is_override) values
  ('DISCOVERED','JD_VERIFIED',false,false),
  ('DISCOVERED','SOURCE_LIMITED',false,false),
  ('DISCOVERED','CLOSED',false,false),
  ('DISCOVERED','DUPLICATE',false,false),
  ('JD_VERIFIED','EVALUATED',false,false),
  ('JD_VERIFIED','SOURCE_LIMITED',false,false),
  ('JD_VERIFIED','CLOSED',false,false),
  ('JD_VERIFIED','DUPLICATE',false,false),
  ('EVALUATED','SHORTLISTED',false,false),
  ('EVALUATED','INELIGIBLE',false,false),
  ('EVALUATED','NEEDS_CONFIRMATION',false,false),
  ('EVALUATED','ARCHIVED',false,false),
  ('EVALUATED','CLOSED',false,false),
  ('EVALUATED','DUPLICATE',false,false),
  ('SHORTLISTED','EVALUATED',false,false),
  ('SHORTLISTED','CV_DRAFTED',false,false),
  ('SHORTLISTED','NEEDS_CONFIRMATION',false,false),
  ('SHORTLISTED','REJECTED_BY_OWNER',true,false),
  ('SHORTLISTED','CLOSED',false,false),
  ('CV_DRAFTED','QA_PASSED',false,false),
  ('CV_DRAFTED','QA_FAILED',false,false),
  ('CV_DRAFTED','CLOSED',false,false),
  ('QA_PASSED','READY_FOR_OWNER_REVIEW',false,false),
  ('QA_PASSED','CLOSED',false,false),
  ('READY_FOR_OWNER_REVIEW','CV_DRAFTED',false,true),
  ('READY_FOR_OWNER_REVIEW','OWNER_REVIEWED',true,false),
  ('READY_FOR_OWNER_REVIEW','REJECTED_BY_OWNER',true,false),
  ('READY_FOR_OWNER_REVIEW','CLOSED',false,false),
  ('OWNER_REVIEWED','CV_DRAFTED',false,true),
  ('OWNER_REVIEWED','SUBMITTED_USER_CONFIRMED',true,false),
  ('OWNER_REVIEWED','REJECTED_BY_OWNER',true,false),
  ('OWNER_REVIEWED','CLOSED',false,false),
  ('INELIGIBLE','EVALUATED',false,false),
  ('INELIGIBLE','CLOSED',false,false),
  ('NEEDS_CONFIRMATION','EVALUATED',false,false),
  ('NEEDS_CONFIRMATION','SHORTLISTED',false,true),
  ('NEEDS_CONFIRMATION','REJECTED_BY_OWNER',true,false),
  ('NEEDS_CONFIRMATION','CLOSED',false,false),
  ('SOURCE_LIMITED','JD_VERIFIED',false,false),
  ('SOURCE_LIMITED','REJECTED_BY_OWNER',true,false),
  ('SOURCE_LIMITED','CLOSED',false,false),
  ('SOURCE_LIMITED','DUPLICATE',false,false),
  ('ARCHIVED','EVALUATED',false,false),
  ('ARCHIVED','SHORTLISTED',false,true),
  ('ARCHIVED','CLOSED',false,false),
  ('QA_FAILED','CV_DRAFTED',false,false),
  ('QA_FAILED','REJECTED_BY_OWNER',true,false),
  ('QA_FAILED','CLOSED',false,false),
  ('REJECTED_BY_OWNER','EVALUATED',false,true),
  ('CLOSED','DISCOVERED',false,false),
  ('DUPLICATE','EVALUATED',false,true)
on conflict (from_state, to_state) do nothing;

-- ---------------------------------------------------------------------------------------------------------------
-- 2. Current pipeline state per discovered job
-- ---------------------------------------------------------------------------------------------------------------
create table if not exists public.opportunity_pipeline (
  owner_id uuid not null references auth.users(id) on delete restrict,
  job_id uuid not null,
  state text not null default 'DISCOVERED' check (state in ('DISCOVERED', 'JD_VERIFIED', 'EVALUATED', 'SHORTLISTED', 'CV_DRAFTED', 'QA_PASSED', 'READY_FOR_OWNER_REVIEW', 'OWNER_REVIEWED', 'SUBMITTED_USER_CONFIRMED', 'INELIGIBLE', 'NEEDS_CONFIRMATION', 'SOURCE_LIMITED', 'ARCHIVED', 'QA_FAILED', 'REJECTED_BY_OWNER', 'CLOSED', 'DUPLICATE')),
  score numeric(5,1) check (score is null or (score >= 0 and score <= 100)),
  eligibility text check (eligibility is null or eligibility in ('clear','needs_confirmation','ineligible','source_limited')),
  hard_conflict boolean not null default false,
  evaluation_sha256 text check (evaluation_sha256 is null or evaluation_sha256 ~ '^[0-9a-f]{64}$'),
  inputs_sha256 text check (inputs_sha256 is null or inputs_sha256 ~ '^[0-9a-f]{64}$'),
  conditions jsonb not null default '[]'::jsonb,
  reasons jsonb not null default '[]'::jsonb,
  history_ref text,
  jd_read_attempts integer not null default 0 check (jd_read_attempts >= 0),
  document_attempts integer not null default 0 check (document_attempts >= 0),
  jd_changed_since_cv boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  primary key (owner_id, job_id),
  foreign key (owner_id, job_id) references public.jobs(owner_id, id) on delete restrict
);
create index if not exists idx_opportunity_pipeline_state on public.opportunity_pipeline(owner_id, state, score desc);

create or replace function public.opportunity_pipeline_guard() returns trigger language plpgsql as $$
declare v_tr public.pipeline_transitions;
begin
  if tg_op = 'INSERT' then
    if new.state <> 'DISCOVERED' then
      raise exception 'PIPELINE_INITIAL_STATE: a new opportunity starts at DISCOVERED' using errcode = '22023';
    end if;
    return new;
  end if;
  if new.owner_id is distinct from old.owner_id or new.job_id is distinct from old.job_id then
    raise exception 'PIPELINE_KEY_CHANGE: an opportunity cannot be moved to another owner or job' using errcode = '42501';
  end if;
  if new.state is distinct from old.state then
    if coalesce(current_setting('internpilot.transition_key', true), '') = '' then
      raise exception 'PIPELINE_DIRECT_UPDATE: change the state through pipeline_transition()' using errcode = '42501';
    end if;
    select * into v_tr from public.pipeline_transitions t where t.from_state = old.state and t.to_state = new.state;
    if not found then
      raise exception 'INVALID_TRANSITION: % -> %', old.state, new.state using errcode = '22023';
    end if;
    if (v_tr.owner_only or v_tr.is_override) and auth.uid() is distinct from new.owner_id then
      raise exception 'OWNER_REQUIRED: only the owner can move an opportunity to %', new.state using errcode = '42501';
    end if;
  end if;
  new.updated_at := now();
  return new;
end $$;
create or replace trigger trg_opportunity_pipeline_guard before insert or update on public.opportunity_pipeline
  for each row execute function public.opportunity_pipeline_guard();

-- ---------------------------------------------------------------------------------------------------------------
-- 3. Append-only events (state changes and non-transition events)
-- ---------------------------------------------------------------------------------------------------------------
create table if not exists public.opportunity_events (
  id uuid primary key default gen_random_uuid(),
  seq bigint generated always as identity unique,   -- the order in which the database recorded the events
  owner_id uuid not null references auth.users(id) on delete restrict,
  job_id uuid not null,
  event_type text not null check (event_type in ('discovered','state_changed','apply_link_opened', 'cv_downloaded', 'cv_previewed', 'jd_rechecked', 'notification_sent')),
  from_state text,
  to_state text,
  actor text not null check (actor in ('system','owner')),
  occurred_at timestamptz not null default now(),
  idempotency_key text not null check (length(idempotency_key) between 16 and 128),
  payload jsonb not null default '{}'::jsonb,
  unique (owner_id, idempotency_key),
  foreign key (owner_id, job_id) references public.jobs(owner_id, id) on delete restrict
);
create index if not exists idx_opportunity_events_job_seq on public.opportunity_events(owner_id, job_id, seq);
create or replace trigger trg_opportunity_events_immutable before update or delete on public.opportunity_events
  for each row execute function public.immutable_row();

-- ---------------------------------------------------------------------------------------------------------------
-- 4. Posting snapshots (append-only)
-- ---------------------------------------------------------------------------------------------------------------
create table if not exists public.job_snapshots (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete restrict,
  job_id uuid not null,
  observed_at timestamptz not null,
  listed boolean not null,
  change_kind text not null check (change_kind in ('new','changed','reopened','closed')),
  changed_fields text[] not null default '{}',
  title text not null default '',
  location text not null default '',
  description_sha256 text check (description_sha256 is null or description_sha256 ~ '^[0-9a-f]{64}$'),
  content_sha256 text not null check (content_sha256 ~ '^[0-9a-f]{64}$'),
  source_url text not null check (source_url ~ '^https://'),
  source_updated_at timestamptz,
  created_at timestamptz not null default now(),
  unique (owner_id, job_id, observed_at),
  foreign key (owner_id, job_id) references public.jobs(owner_id, id) on delete restrict
);
create index if not exists idx_job_snapshots_job on public.job_snapshots(owner_id, job_id, observed_at desc);
create or replace trigger trg_job_snapshots_immutable before update or delete on public.job_snapshots
  for each row execute function public.immutable_row();

-- ---------------------------------------------------------------------------------------------------------------
-- 5. Notification delivery attempts (append-only; `notifications` itself is unchanged)
-- ---------------------------------------------------------------------------------------------------------------
create table if not exists public.notification_attempts (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete restrict,
  notification_id uuid not null references public.notifications(id) on delete restrict,
  attempt integer not null check (attempt between 1 and 10),
  outcome text not null check (outcome in ('attempted','sent','failed')),
  delivery_mode text not null check (delivery_mode in ('dry_run','live')),
  error_code text,
  provider_message_id text,
  payload_sha256 text check (payload_sha256 is null or payload_sha256 ~ '^[0-9a-f]{64}$'),
  occurred_at timestamptz not null default now(),
  unique (notification_id, attempt, outcome)
);
create or replace trigger trg_notification_attempts_immutable before update or delete on public.notification_attempts
  for each row execute function public.immutable_row();
-- an attempt belongs to the owner of its notification (notifications has no (owner_id, id) key to reference)
create or replace function public.notification_attempt_owner_check() returns trigger
language plpgsql security definer set search_path = public, pg_temp as $$
begin
  if not exists (select 1 from public.notifications n where n.id = new.notification_id and n.owner_id = new.owner_id) then
    raise exception 'OWNER_MISMATCH: a delivery attempt must belong to the owner of its notification' using errcode = '23514';
  end if;
  return new;
end $$;
create or replace trigger trg_notification_attempts_owner before insert on public.notification_attempts
  for each row execute function public.notification_attempt_owner_check();

-- ---------------------------------------------------------------------------------------------------------------
-- 6. Screening profile versions (owner-provided; a change is a new version, never an edit)
-- ---------------------------------------------------------------------------------------------------------------
create table if not exists public.candidate_screening_profiles (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete restrict,
  version integer not null check (version >= 1),
  profile jsonb not null check (jsonb_typeof(profile) = 'object' and profile ? 'schema_version' and profile ? 'availability_start'
    and profile ? 'availability_end' and jsonb_typeof(profile->'verified_languages') = 'array' and jsonb_array_length(profile->'verified_languages') >= 1),
  profile_sha256 text not null check (profile_sha256 ~ '^[0-9a-f]{64}$'),
  recorded_at timestamptz not null default now(),
  unique (owner_id, version),
  unique (owner_id, profile_sha256)
);
create or replace trigger trg_candidate_screening_profiles_immutable before update or delete on public.candidate_screening_profiles
  for each row execute function public.immutable_row();

-- ---------------------------------------------------------------------------------------------------------------
-- 7. Functions
-- ---------------------------------------------------------------------------------------------------------------
-- who is calling: the signed-in owner, or the worker in a service context (never an anonymous or foreign session)
create or replace function public.pipeline_actor(out p_owner uuid, out p_actor text)
language plpgsql stable security definer set search_path = public, pg_temp as $$
begin
  if auth.uid() is not null then
    p_owner := public.require_owner(); p_actor := 'owner';
  elsif public.is_service_context() then
    select owner_id into p_owner from public.app_owner limit 1; p_actor := 'system';
    if p_owner is null then raise exception 'NOT_OWNER: app_owner is empty' using errcode = '42501'; end if;
  else
    raise exception 'UNAUTHENTICATED: no user identity and not a service context' using errcode = '28000';
  end if;
end $$;

create or replace function public.pipeline_register(p_job_id uuid) returns boolean
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid; v_actor text; v_new boolean;
begin
  select p_owner, p_actor into v_owner, v_actor from public.pipeline_actor();
  insert into public.opportunity_pipeline(owner_id, job_id) values (v_owner, p_job_id) on conflict (owner_id, job_id) do nothing;
  v_new := found;
  if v_new then
    insert into public.opportunity_events(owner_id, job_id, event_type, from_state, to_state, actor, idempotency_key, payload)
    values (v_owner, p_job_id, 'discovered', null, 'DISCOVERED', v_actor, encode(sha256(convert_to('discovered:' || p_job_id::text, 'UTF8')), 'hex'), '{}'::jsonb);
  end if;
  return v_new;
end $$;

create or replace function public.pipeline_transition(p_job_id uuid, p_to_state text, p_payload jsonb, p_idempotency_key text) returns jsonb
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid; v_actor text; v_row public.opportunity_pipeline; v_tr public.pipeline_transitions;
        v_payload jsonb := coalesce(p_payload, '{}'::jsonb); v_req text[]; k text; v_reason text; v_prev public.opportunity_events;
begin
  select p_owner, p_actor into v_owner, v_actor from public.pipeline_actor();
  select * into v_row from public.opportunity_pipeline where owner_id = v_owner and job_id = p_job_id for update;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;
  -- checked after the row lock, so two concurrent retries of one change cannot both pass
  select * into v_prev from public.opportunity_events where owner_id = v_owner and idempotency_key = p_idempotency_key;
  if found then
    if v_prev.job_id <> p_job_id or v_prev.event_type <> 'state_changed' or v_prev.to_state is distinct from p_to_state then
      raise exception 'IDEMPOTENCY_KEY_REUSED: this key was used for a different change' using errcode = '22023';
    end if;
    return jsonb_build_object('applied', false, 'reason', 'already applied');   -- idempotent retry
  end if;
  if v_row.state = 'SUBMITTED_USER_CONFIRMED' then raise exception 'TERMINAL_STATE: SUBMITTED_USER_CONFIRMED is final' using errcode = '55000'; end if;
  select * into v_tr from public.pipeline_transitions where from_state = v_row.state and to_state = p_to_state;
  if not found then raise exception 'INVALID_TRANSITION: % -> %', v_row.state, p_to_state using errcode = '22023'; end if;
  if (v_tr.owner_only or v_tr.is_override) and v_actor <> 'owner' then
    raise exception 'OWNER_REQUIRED: only the owner can move an opportunity to %', p_to_state using errcode = '42501';
  end if;
  v_reason := btrim(coalesce(v_payload->>'reason', ''));
  if v_tr.is_override and length(v_reason) < 10 then
    raise exception 'REASON_REQUIRED: an override needs a written reason of 10+ characters' using errcode = '22023';
  end if;
  if p_to_state = 'SHORTLISTED' and v_row.hard_conflict then
    raise exception 'HARD_ELIGIBILITY_CONFLICT: a mandatory eligibility conflict cannot be overridden' using errcode = '42501';
  end if;
  v_req := case p_to_state
    when 'JD_VERIFIED' then array['source_url', 'snapshot_sha256', 'verified_at']
    when 'EVALUATED' then array['evaluation_sha256']
    when 'SHORTLISTED' then array['evaluation_sha256']
    when 'INELIGIBLE' then array['evaluation_sha256', 'reason']
    when 'NEEDS_CONFIRMATION' then array['reason']
    when 'SOURCE_LIMITED' then array['reason']
    when 'ARCHIVED' then array['evaluation_sha256']
    when 'CV_DRAFTED' then array['resume_version']
    when 'QA_PASSED' then array['resume_version', 'cv_sha256', 'qa_report_sha256']
    when 'QA_FAILED' then array['resume_version', 'reason']
    when 'READY_FOR_OWNER_REVIEW' then array['resume_version', 'cv_sha256']
    when 'OWNER_REVIEWED' then array['resume_version', 'cv_sha256']
    when 'REJECTED_BY_OWNER' then array['reason']
    when 'SUBMITTED_USER_CONFIRMED' then array['owner_statement', 'confirmed_at']
    when 'CLOSED' then array['reason']
    when 'DUPLICATE' then array['duplicate_of']
    else array[]::text[] end;
  foreach k in array v_req loop
    if coalesce(v_payload->>k, '') = '' then raise exception 'EVIDENCE_REQUIRED: % needs %', p_to_state, k using errcode = '22023'; end if;
  end loop;
  if p_to_state in ('INELIGIBLE', 'NEEDS_CONFIRMATION', 'SOURCE_LIMITED', 'QA_FAILED', 'REJECTED_BY_OWNER', 'CLOSED') and length(v_reason) < 10 then
    raise exception 'REASON_REQUIRED: % needs a written reason of 10+ characters', p_to_state using errcode = '22023';
  end if;
  if p_to_state = 'SUBMITTED_USER_CONFIRMED' then
    if (v_payload->>'trigger') in ('apply_link_opened', 'cv_downloaded', 'cv_previewed', 'jd_rechecked', 'notification_sent') or (v_payload->>'inferred') = 'true'
       or length(btrim(coalesce(v_payload->>'owner_statement', ''))) < 10 then
      raise exception 'SUBMISSION_NOT_CONFIRMED: a submission is recorded only on the owner''s explicit statement' using errcode = '42501';
    end if;
  end if;
  perform set_config('internpilot.transition_key', p_idempotency_key, true);
  update public.opportunity_pipeline set state = p_to_state where owner_id = v_owner and job_id = p_job_id;
  perform set_config('internpilot.transition_key', '', true);
  insert into public.opportunity_events(owner_id, job_id, event_type, from_state, to_state, actor, idempotency_key, payload)
  values (v_owner, p_job_id, 'state_changed', v_row.state, p_to_state, v_actor, p_idempotency_key, v_payload);
  return jsonb_build_object('applied', true, 'from', v_row.state, 'to', p_to_state, 'actor', v_actor);
end $$;

-- things that happen to an opportunity without changing its state (opening the employer's page is one of them)
create or replace function public.pipeline_event(p_job_id uuid, p_event_type text, p_payload jsonb, p_idempotency_key text) returns boolean
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid; v_actor text; v_state text; v_prev public.opportunity_events;
begin
  select p_owner, p_actor into v_owner, v_actor from public.pipeline_actor();
  if p_event_type not in ('apply_link_opened', 'cv_downloaded', 'cv_previewed', 'jd_rechecked', 'notification_sent') then raise exception 'UNKNOWN_EVENT: %', p_event_type using errcode = '22023'; end if;
  select state into v_state from public.opportunity_pipeline where owner_id = v_owner and job_id = p_job_id;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;
  insert into public.opportunity_events(owner_id, job_id, event_type, from_state, to_state, actor, idempotency_key, payload)
  values (v_owner, p_job_id, p_event_type, v_state, v_state, v_actor, p_idempotency_key, coalesce(p_payload, '{}'::jsonb))
  on conflict (owner_id, idempotency_key) do nothing;
  if found then return true; end if;
  select * into v_prev from public.opportunity_events where owner_id = v_owner and idempotency_key = p_idempotency_key;
  if v_prev.job_id <> p_job_id or v_prev.event_type <> p_event_type then
    raise exception 'IDEMPOTENCY_KEY_REUSED: this key was used for a different event' using errcode = '22023';
  end if;
  return false;
end $$;

create or replace function public.save_screening_profile(p_profile jsonb, p_profile_sha256 text) returns integer
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); v_version integer;
begin
  select version into v_version from public.candidate_screening_profiles where owner_id = v_owner and profile_sha256 = p_profile_sha256;
  if found then return v_version; end if;                                   -- the same profile saved twice is one version
  select coalesce(max(version), 0) + 1 into v_version from public.candidate_screening_profiles where owner_id = v_owner;
  insert into public.candidate_screening_profiles(owner_id, version, profile, profile_sha256) values (v_owner, v_version, p_profile, p_profile_sha256);
  return v_version;
end $$;

-- ---------------------------------------------------------------------------------------------------------------
-- 8. Row-level security and privileges (project convention: revoke the Supabase defaults, grant what is needed)
-- ---------------------------------------------------------------------------------------------------------------
alter table public.pipeline_transitions enable row level security;
do $$
declare t text;
begin
  if not exists (select 1 from pg_policies where schemaname = 'public' and tablename = 'pipeline_transitions' and policyname = 'read_pipeline_transitions') then
    create policy read_pipeline_transitions on public.pipeline_transitions for select to authenticated using (true);
  end if;
  foreach t in array array['opportunity_pipeline','opportunity_events','job_snapshots','notification_attempts','candidate_screening_profiles'] loop
    execute format('alter table public.%I enable row level security', t);
    if not exists (select 1 from pg_policies where schemaname = 'public' and tablename = t and policyname = 'owner_select_' || t) then
      execute format('create policy owner_select_%s on public.%I for select to authenticated using (owner_id = (select auth.uid()))', t, t);
    end if;
  end loop;
end $$;
-- Privileges are explicit and independent of the project's default privileges (G-C3 revision, 21 Nov 2026): revoke
-- everything the defaults gave PUBLIC and the API roles (the legacy defaults give ALL, the 2026 defaults TRUNCATE,
-- REFERENCES, TRIGGER and MAINTAIN, proposal 009 nothing), then grant exactly what is needed:
--   authenticated  SELECT on the six tables (row-level security: owner rows; transitions are reference data)
--   service_role   SELECT (owner_id, job_id), the keys an evaluation update reads, and UPDATE on the 11 evaluation
--                  columns of opportunity_pipeline; nothing else
--   functions      the five pipeline functions for authenticated and service_role; the trigger functions for nobody
revoke all on table
  public.pipeline_transitions, public.opportunity_pipeline, public.opportunity_events, public.job_snapshots,
  public.notification_attempts, public.candidate_screening_profiles
  from public, anon, authenticated, service_role;
do $$
declare s regclass;
begin
  for s in select d.objid::regclass from pg_depend d join pg_class c on c.oid = d.objid and c.relkind = 'S'
            where d.classid = 'pg_class'::regclass and d.deptype in ('a', 'i')
              and d.refobjid = any(array['public.pipeline_transitions', 'public.opportunity_pipeline',
                                         'public.opportunity_events', 'public.job_snapshots',
                                         'public.notification_attempts', 'public.candidate_screening_profiles']::regclass[])
  loop
    execute format('revoke all on sequence %s from public, anon, authenticated, service_role', s);
  end loop;
end $$;

grant select on table
  public.pipeline_transitions, public.opportunity_pipeline, public.opportunity_events, public.job_snapshots,
  public.notification_attempts, public.candidate_screening_profiles
  to authenticated;
grant select (owner_id, job_id) on table public.opportunity_pipeline to service_role;
grant update (score, eligibility, hard_conflict, evaluation_sha256, inputs_sha256, conditions, reasons, history_ref,
              jd_read_attempts, document_attempts, jd_changed_since_cv) on table public.opportunity_pipeline to service_role;

revoke all on function public.opportunity_pipeline_guard(), public.notification_attempt_owner_check()
  from public, anon, authenticated, service_role;
revoke all on function
  public.pipeline_actor(), public.pipeline_register(uuid), public.pipeline_transition(uuid, text, jsonb, text),
  public.pipeline_event(uuid, text, jsonb, text), public.save_screening_profile(jsonb, text)
  from public, anon, authenticated, service_role;
grant execute on function
  public.pipeline_actor(), public.pipeline_register(uuid), public.pipeline_transition(uuid, text, jsonb, text),
  public.pipeline_event(uuid, text, jsonb, text), public.save_screening_profile(jsonb, text)
  to authenticated, service_role;

-- Self-check of the effective privileges; any difference rolls the whole file back
do $$
declare r text; t text; p text; bad text[] := '{}';
  tprivs text[] := array['SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER'];
begin
  if current_setting('server_version_num')::int >= 170000 then tprivs := tprivs || 'MAINTAIN'::text; end if;
  foreach r in array array['public', 'anon', 'authenticated', 'service_role'] loop
    foreach t in array array['pipeline_transitions', 'opportunity_pipeline', 'opportunity_events', 'job_snapshots',
                             'notification_attempts', 'candidate_screening_profiles'] loop
      foreach p in array tprivs loop
        if has_table_privilege(r, 'public.' || t, p) <> (r = 'authenticated' and p = 'SELECT') then
          bad := bad || format('%s %s on %s', r, p, t);
        end if;
      end loop;
    end loop;
    if r <> 'service_role' and has_any_column_privilege(r, 'public.opportunity_pipeline', 'INSERT, UPDATE, REFERENCES') then
      bad := bad || format('%s holds column privileges on opportunity_pipeline', r);
    end if;
    if has_function_privilege(r, 'public.opportunity_pipeline_guard()', 'EXECUTE')
       or has_function_privilege(r, 'public.notification_attempt_owner_check()', 'EXECUTE') then
      bad := bad || format('%s can execute a 007 trigger function', r);
    end if;
    if has_function_privilege(r, 'public.pipeline_transition(uuid, text, jsonb, text)', 'EXECUTE')
       <> (r in ('authenticated', 'service_role')) then
      bad := bad || format('%s EXECUTE on pipeline_transition', r);
    end if;
  end loop;
  if (select array_agg(column_name::text order by column_name) from information_schema.column_privileges
       where table_schema = 'public' and table_name = 'opportunity_pipeline' and grantee = 'service_role'
         and privilege_type = 'SELECT')
     is distinct from array['job_id', 'owner_id'] then
    bad := bad || 'service_role SELECT on opportunity_pipeline is not exactly (job_id, owner_id)'::text;
  end if;
  if (select count(*) from information_schema.column_privileges
       where table_schema = 'public' and table_name = 'opportunity_pipeline' and grantee = 'service_role'
         and privilege_type = 'UPDATE') <> 11 then
    bad := bad || 'service_role UPDATE on opportunity_pipeline is not exactly the 11 evaluation columns'::text;
  end if;
  if cardinality(bad) > 0 then
    raise exception 'POSTCHECK_007_GRANTS: % difference(s): %', cardinality(bad), array_to_string(bad[1:10], '; ')
      using errcode = '55000';
  end if;
end $$;

-- ---------------------------------------------------------------------------------------------------------------
-- 9. Post-check: a re-run on a database where an object has another shape stops here instead of passing silently
-- ---------------------------------------------------------------------------------------------------------------
do $$
declare t text;
begin
  foreach t in array array['pipeline_transitions','opportunity_pipeline','opportunity_events','job_snapshots','notification_attempts','candidate_screening_profiles'] loop
    if not exists (select 1 from pg_class where oid = to_regclass('public.' || t) and relrowsecurity) then
      raise exception 'POSTCHECK_007: % is missing or has row-level security off', t using errcode = '55000';
    end if;
  end loop;
  if not exists (select 1 from information_schema.columns where table_schema = 'public' and table_name = 'opportunity_events'
                 and column_name = 'seq' and is_identity = 'YES') then
    raise exception 'POSTCHECK_007: opportunity_events.seq (identity) is missing' using errcode = '55000';
  end if;
  if exists (select 1 from pg_constraint where conrelid = to_regclass('public.opportunity_events') and contype = 'f' and confdeltype <> 'r') then
    raise exception 'POSTCHECK_007: opportunity_events must not lose rows through a cascade' using errcode = '55000';
  end if;
  if (select count(*) from public.pipeline_transitions) = 0 then
    raise exception 'POSTCHECK_007: pipeline_transitions is empty' using errcode = '55000';
  end if;
end $$;
