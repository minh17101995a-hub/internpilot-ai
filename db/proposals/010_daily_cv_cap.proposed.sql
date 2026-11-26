-- 010_daily_cv_cap.proposed.sql — PROPOSED, NOT APPLIED. Owner approval required (docs/v2/55, section 31).
-- The daily CV cap in the database: at most 10 CV versions a day for the owner, counted by the local date in
-- Asia/Singapore, across every path that makes CVs (report 55, section 25.4; plan 43, item 9). Today the cap is
-- cumulative per day in a run's state file only; with this table a second machine, a second state file or a re-run
-- cannot exceed it.
--   cv_daily_counts   one row per (owner, local date): how many CV versions were reserved that day (0 to 10)
--   cv_daily_ledger   one row per reserved CV version (owner, job key, version): makes a repeated reservation free
--   reserve_cv_slot(job_key, cv_version)  the worker reserves before it makes a CV; the 11th of a day is refused;
--                                          the same version reserved again returns "already" and takes no slot
--   cv_cap_today()                         the day's local date, the slots used and the cap, for planning
-- The cap (10) and the time zone are fixed here: raising either needs a new migration, not a worker setting.
-- ADDITIVE: two new tables and two functions; no existing table, column, policy or function is changed. Needs 007
-- (pipeline_actor) and the app_owner table. Not used by any web page. RE-RUNNABLE. Compensating script:
-- 010_rollback.proposed.sql.

create table if not exists public.cv_daily_counts (
  owner_id    uuid    not null,
  local_date  date    not null,
  used        integer not null check (used between 0 and 10),
  updated_at  timestamptz not null default now(),
  primary key (owner_id, local_date)
);

create table if not exists public.cv_daily_ledger (
  owner_id    uuid    not null,
  job_key     text    not null check (length(job_key) between 1 and 300),
  cv_version  integer not null check (cv_version between 1 and 1000),
  local_date  date    not null,
  reserved_at timestamptz not null default now(),
  primary key (owner_id, job_key, cv_version)
);
create index if not exists cv_daily_ledger_owner_date on public.cv_daily_ledger (owner_id, local_date);

-- The day's allowance, for the worker's planning: the local date, slots used, the cap.
create or replace function public.cv_cap_today() returns jsonb
language plpgsql stable security definer set search_path = public, pg_temp as $$
declare v_owner uuid; v_actor text; v_date date := (now() at time zone 'Asia/Singapore')::date; v_used integer;
begin
  select p_owner, p_actor into v_owner, v_actor from public.pipeline_actor();
  select used into v_used from public.cv_daily_counts where owner_id = v_owner and local_date = v_date;
  return jsonb_build_object('local_date', v_date, 'used', coalesce(v_used, 0), 'cap', 10);
end $$;

-- Reserve one slot for one CV version before it is made. Atomic: the day's row is locked by the upsert, so two
-- concurrent runs cannot both take the 10th slot; a concurrent reservation of the same version waits on the ledger's
-- key and then returns "already".
create or replace function public.reserve_cv_slot(p_job_key text, p_cv_version integer) returns jsonb
language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_owner uuid; v_actor text; v_cap constant integer := 10;
  v_date date := (now() at time zone 'Asia/Singapore')::date;
  v_new date; v_prev date; v_used integer;
begin
  select p_owner, p_actor into v_owner, v_actor from public.pipeline_actor();
  if p_job_key is null or length(p_job_key) not between 1 and 300 or p_cv_version is null or p_cv_version not between 1 and 1000 then
    raise exception 'VALIDATION: job key or CV version' using errcode = '22023';
  end if;
  insert into public.cv_daily_ledger(owner_id, job_key, cv_version, local_date)
  values (v_owner, p_job_key, p_cv_version, v_date)
  on conflict (owner_id, job_key, cv_version) do nothing
  returning local_date into v_new;
  if v_new is null then          -- reserved before (perhaps on another day): no second slot
    select local_date into v_prev from public.cv_daily_ledger
     where owner_id = v_owner and job_key = p_job_key and cv_version = p_cv_version;
    return jsonb_build_object('reserved', true, 'already', true, 'local_date', v_prev, 'cap', v_cap);
  end if;
  insert into public.cv_daily_counts as c (owner_id, local_date, used) values (v_owner, v_date, 1)
  on conflict (owner_id, local_date) do update set used = c.used + 1, updated_at = now() where c.used < v_cap
  returning used into v_used;
  if v_used is null then         -- the day's cap is reached: undo this call's ledger row and refuse
    delete from public.cv_daily_ledger where owner_id = v_owner and job_key = p_job_key and cv_version = p_cv_version;
    return jsonb_build_object('reserved', false, 'reason', 'DAILY_CAP_REACHED', 'local_date', v_date, 'used', v_cap,
                              'cap', v_cap);
  end if;
  return jsonb_build_object('reserved', true, 'already', false, 'local_date', v_date, 'used', v_used, 'cap', v_cap);
end $$;

-- Row-level security on, and no table privilege for any API role: the two functions are the only way in.
alter table public.cv_daily_counts enable row level security;
alter table public.cv_daily_ledger enable row level security;
revoke all on table public.cv_daily_counts, public.cv_daily_ledger from public, anon, authenticated, service_role;
revoke all on function public.cv_cap_today(), public.reserve_cv_slot(text, integer)
  from public, anon, authenticated, service_role;
grant execute on function public.cv_cap_today(), public.reserve_cv_slot(text, integer) to service_role;

-- Self-check of the effective privileges and a post-check of the shape; any difference rolls the whole file back
do $$
declare r text; t text; p text; bad text[] := '{}';
  tprivs text[] := array['SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER'];
begin
  if current_setting('server_version_num')::int >= 170000 then tprivs := tprivs || 'MAINTAIN'::text; end if;
  foreach r in array array['public', 'anon', 'authenticated', 'service_role'] loop
    foreach t in array array['cv_daily_counts', 'cv_daily_ledger'] loop
      foreach p in array tprivs loop
        if has_table_privilege(r, 'public.' || t, p) then bad := bad || format('%s %s on %s', r, p, t); end if;
      end loop;
    end loop;
    foreach p in array array['public.cv_cap_today()', 'public.reserve_cv_slot(text,integer)'] loop
      if has_function_privilege(r, p, 'execute') <> (r = 'service_role') then
        bad := bad || format('%s execute %s', r, p);
      end if;
    end loop;
  end loop;
  if array_length(bad, 1) > 0 then
    raise exception '010 PRIVILEGE CHECK: %', array_to_string(bad, '; ') using errcode = 'P0001';
  end if;
  if (select count(*) from pg_class where oid in ('public.cv_daily_counts'::regclass, 'public.cv_daily_ledger'::regclass)
        and relrowsecurity) <> 2 then
    raise exception '010 POST-CHECK: row-level security is not on for both tables' using errcode = 'P0001';
  end if;
  if (select count(*) from pg_proc where oid in ('public.cv_cap_today()'::regprocedure,
                                                  'public.reserve_cv_slot(text,integer)'::regprocedure)
        and prosecdef and proconfig @> array['search_path=public, pg_temp']) <> 2 then
    raise exception '010 POST-CHECK: the functions are not SECURITY DEFINER with a fixed search_path' using errcode = 'P0001';
  end if;
end $$;
