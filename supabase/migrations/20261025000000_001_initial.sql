-- VERBATIM COPY of db/migrations/001_initial.sql (kit reviewed baseline). Do not edit here; tests assert identity.
-- InternPilot AI baseline schema | PostgreSQL / Supabase
-- REVIEW FIRST IN DISPOSABLE PROJECT. Not a production-ready consent framework.
-- All user-owned rows are scoped by owner_id, with RLS; worker uses server secret only.
create extension if not exists pgcrypto;

create table if not exists public.candidate_profiles (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  profile_version integer not null check (profile_version > 0),
  career_brief jsonb not null default '{}'::jsonb,
  work_auth_status text not null default 'unknown' check (work_auth_status in ('unknown','owner_confirmed','needs_review')),
  school_eligibility_status text not null default 'unknown' check (school_eligibility_status in ('unknown','owner_confirmed','needs_review')),
  availability_start date,
  availability_end date,
  reviewed_at timestamptz,
  created_at timestamptz not null default now(),
  unique(owner_id,id), unique(owner_id,profile_version),
  check(availability_end is null or availability_start is null or availability_end >= availability_start)
);

create table if not exists public.evidence_facts (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  profile_id uuid not null,
  category text not null,
  claim text not null,
  source_ref text not null,
  verified_by_owner boolean not null default false,
  verified_at timestamptz,
  created_at timestamptz not null default now(),
  unique(owner_id,id),
  foreign key(owner_id,profile_id) references public.candidate_profiles(owner_id,id) on delete cascade,
  check(verified_by_owner = false or verified_at is not null)
);

create table if not exists public.job_sources (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  provider text not null check (provider in ('greenhouse','lever','gmail_alert','career_page','manual','fixture')),
  site_token text not null,
  config jsonb not null default '{}'::jsonb,
  enabled boolean not null default false,
  last_checked_at timestamptz,
  last_status text not null default 'never' check(last_status in ('never','ok','partial','blocked','failed')),
  created_at timestamptz not null default now(),
  unique(owner_id,id), unique(owner_id,provider,site_token)
);

create table if not exists public.jobs (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  source_id uuid not null,
  external_job_id text not null,
  canonical_key text not null,
  employer text not null,
  title text not null,
  location text,
  original_url text not null,
  description_text text,
  description_sha256 text,
  status text not null default 'unverified' check(status in ('open','unverified','stale','closed')),
  internship_type text not null default 'unknown' check(internship_type in ('internship','non_internship','unknown')),
  first_seen_at timestamptz not null default now(),
  last_seen_at timestamptz not null default now(),
  last_verified_at timestamptz,
  raw_metadata jsonb not null default '{}'::jsonb,
  unique(owner_id,id),
  unique(owner_id,source_id,external_job_id),
  unique(owner_id,canonical_key),
  foreign key(owner_id,source_id) references public.job_sources(owner_id,id) on delete cascade,
  check (original_url ~ '^https://')
);
create index if not exists idx_jobs_owner_first_seen on public.jobs(owner_id,first_seen_at desc);

create table if not exists public.job_evaluations (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  job_id uuid not null,
  profile_id uuid not null,
  eligibility text not null check(eligibility in ('eligible','ineligible','needs_review')),
  eligibility_reasons jsonb not null default '[]'::jsonb,
  score numeric(5,2) check(score between 0 and 100),
  score_breakdown jsonb not null default '{}'::jsonb,
  fit_rationale text,
  evidence_fact_ids uuid[] not null default '{}'::uuid[],
  evidence_gaps jsonb not null default '[]'::jsonb,
  contract_version text not null default '1.0',
  model_version text,
  created_at timestamptz not null default now(),
  unique(owner_id,id),
  foreign key(owner_id,job_id) references public.jobs(owner_id,id) on delete cascade,
  foreign key(owner_id,profile_id) references public.candidate_profiles(owner_id,id) on delete restrict
);
create index if not exists idx_evaluations_by_job on public.job_evaluations(owner_id,job_id,created_at desc);

create table if not exists public.resume_versions (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  job_id uuid not null,
  profile_id uuid not null,
  version integer not null check(version > 0),
  template_id text not null,
  pdf_storage_key text,
  docx_storage_key text,
  cv_sha256 text,
  statement_provenance jsonb not null default '[]'::jsonb,
  qa_status text not null default 'pending' check(qa_status in ('pending','passed','failed')),
  qa_report jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  unique(owner_id,id), unique(owner_id,job_id,version),
  foreign key(owner_id,job_id) references public.jobs(owner_id,id) on delete cascade,
  foreign key(owner_id,profile_id) references public.candidate_profiles(owner_id,id) on delete restrict,
  check(qa_status <> 'passed' or (pdf_storage_key is not null and cv_sha256 is not null))
);

create table if not exists public.application_packages (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  job_id uuid not null,
  resume_version_id uuid not null,
  cover_letter_storage_key text,
  answers jsonb not null default '{}'::jsonb,
  answers_sha256 text not null,
  package_sha256 text not null,
  status text not null default 'draft' check(status in ('draft','qa_failed','awaiting_approval','approved','revision_requested','rejected','invalidated')),
  job_snapshot jsonb not null default '{}'::jsonb,
  version integer not null check(version > 0),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique(owner_id,id), unique(owner_id,job_id,version),
  foreign key(owner_id,job_id) references public.jobs(owner_id,id) on delete cascade,
  foreign key(owner_id,resume_version_id) references public.resume_versions(owner_id,id) on delete restrict
);

create table if not exists public.approvals (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  package_id uuid not null,
  decision text not null check(decision in ('approved','rejected','revision_requested')),
  package_sha256 text not null,
  answers_sha256 text not null,
  cv_sha256 text not null,
  approved_by uuid not null references auth.users(id),
  explicit_consent boolean not null default false,
  decided_at timestamptz not null default now(),
  consent_text text,
  unique(owner_id,id),
  foreign key(owner_id,package_id) references public.application_packages(owner_id,id) on delete cascade,
  check(decision <> 'approved' or explicit_consent = true),
  check(approved_by = owner_id)
);
create index if not exists idx_approvals_package on public.approvals(owner_id,package_id,decided_at desc);

create table if not exists public.applications (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  job_id uuid not null,
  package_id uuid,
  approval_id uuid,
  state text not null default 'discovered' check(state in ('discovered','qualified','cv_ready','awaiting_approval','approved','manual_handoff','submitting','needs_verification','applied','rejected','withdrawn')),
  execution_mode text not null default 'disabled' check(execution_mode in ('disabled','assisted','permitted_browser','authorized_api')),
  attempt_key text,
  confirmation_reference text,
  receipt_storage_key text,
  confirmed_at timestamptz,
  last_attempt_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique(owner_id,id), unique(owner_id,job_id),
  foreign key(owner_id,job_id) references public.jobs(owner_id,id) on delete cascade,
  foreign key(owner_id,package_id) references public.application_packages(owner_id,id) on delete restrict,
  foreign key(owner_id,approval_id) references public.approvals(owner_id,id) on delete restrict,
  check(state not in ('approved','manual_handoff','submitting','needs_verification','applied') or approval_id is not null),
  check(state <> 'applied' or (confirmed_at is not null and (confirmation_reference is not null or receipt_storage_key is not null)))
);
create unique index if not exists ux_application_submit_attempt on public.applications(owner_id,attempt_key) where attempt_key is not null;

create table if not exists public.agent_runs (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  run_type text not null,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  status text not null default 'running' check(status in ('running','success','partial','failed')),
  source_summary jsonb not null default '{}'::jsonb,
  result_summary jsonb not null default '{}'::jsonb,
  errors jsonb not null default '[]'::jsonb,
  usage_cost_usd numeric(12,5),
  unique(owner_id,id)
);

create table if not exists public.audit_events (
  id bigint generated always as identity primary key,
  owner_id uuid not null references auth.users(id) on delete cascade,
  occurred_at timestamptz not null default now(),
  actor text not null check(actor in ('owner','agent','worker','system')),
  event_type text not null,
  entity_type text not null,
  entity_id uuid,
  trace_id text,
  metadata jsonb not null default '{}'::jsonb
);
create index if not exists idx_audit_owner_time on public.audit_events(owner_id,occurred_at desc);

create table if not exists public.notifications (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  dedupe_key text not null,
  channel text not null check(channel in ('email','telegram','in_app')),
  kind text not null,
  status text not null default 'pending' check(status in ('pending','sent','skipped','failed')),
  provider_message_id text,
  created_at timestamptz not null default now(),
  sent_at timestamptz,
  unique(owner_id,dedupe_key)
);

-- RLS: user can read owned rows; only owner-managed profile/fact/source edits are allowed from authenticated browser.
-- All security-sensitive writes (evaluations, documents, approval, applications, audit) are server-side.
do $$
declare tab text;
begin
  foreach tab in array array['candidate_profiles','evidence_facts','job_sources','jobs',
    'job_evaluations','resume_versions','application_packages','approvals','applications',
    'agent_runs','audit_events','notifications'] loop
    execute format('alter table public.%I enable row level security',tab);
    execute format('create policy %I on public.%I for select to authenticated using (owner_id = (select auth.uid()))', 'owner_select_'||tab,tab);
  end loop;
end $$;

create policy owner_profile_insert on public.candidate_profiles for insert to authenticated
 with check(owner_id = (select auth.uid()));
create policy owner_profile_update on public.candidate_profiles for update to authenticated
 using(owner_id = (select auth.uid())) with check(owner_id = (select auth.uid()));
create policy owner_facts_insert on public.evidence_facts for insert to authenticated
 with check(owner_id = (select auth.uid()));
create policy owner_facts_update on public.evidence_facts for update to authenticated
 using(owner_id = (select auth.uid())) with check(owner_id = (select auth.uid()));
create policy owner_sources_insert on public.job_sources for insert to authenticated
 with check(owner_id = (select auth.uid()));
create policy owner_sources_update on public.job_sources for update to authenticated
 using(owner_id = (select auth.uid())) with check(owner_id = (select auth.uid()));

-- NOTE: This initial version is not safely replayable as a single SQL batch because policies are not IF NOT EXISTS.
-- Run once via migration tooling; subsequent schema changes in new migrations.
-- Verify RLS with two actual authenticated test users before production.
