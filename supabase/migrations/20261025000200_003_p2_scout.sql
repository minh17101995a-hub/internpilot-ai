-- 003_p2_scout.sql — discovery bookkeeping (P2). Additive only; no data rewrites.
alter table public.jobs add column if not exists consecutive_misses integer not null default 0 check (consecutive_misses >= 0);
alter table public.job_sources add column if not exists last_error text;
alter table public.job_sources add column if not exists last_run_id uuid;
create index if not exists idx_jobs_owner_status_seen on public.jobs(owner_id, status, last_seen_at desc);
create index if not exists idx_jobs_owner_source_ext on public.jobs(owner_id, source_id, external_job_id);
comment on column public.jobs.consecutive_misses is 'Successful scans of the source in which this posting was absent; status becomes stale at 3 (worker scan.py). Never incremented by failed/blocked scans.';
