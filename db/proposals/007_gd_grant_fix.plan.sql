-- 007 G-D grant fix — PLAN. NOT APPLIED ANYWHERE (P4.4 G-C3; docs/v2/16_P44_GATE_C3_009_SECURITY_REVIEW.md, section 8).
--
-- STATUS: a plan for the G-D revision of db/proposals/007_internpilot2_pipeline.proposed.sql. Not a migration, not in
-- supabase/migrations, applied by no tool. At G-D, with the owner's approval, these statements replace 007's grant
-- block (its section 8, from "revoke all on public.pipeline_transitions" to the function grants). Until then 007 is
-- unchanged, and agents/tests/db/test_p44_007_grant_fix_plan.py applies 007 followed by this file inside a rolled-back
-- transaction to show the result on every profile.
--
-- The issue. 007 grants service_role UPDATE on the 11 evaluation columns of opportunity_pipeline, but an
-- "UPDATE ... WHERE job_id = ..." also needs SELECT on the columns it reads. 007 takes that SELECT from the legacy
-- default privileges (ALL for anon, authenticated and service_role on every new table). On a 2026-default project
-- (the staging project) and after proposal 009 those defaults do not exist, so the worker-role path fails with
-- "permission denied for table opportunity_pipeline". The test test_the_worker_role_writes_evaluation_fields_only
-- records it as a strict expected failure.
-- The same dependence works the other way: whatever the defaults give, 007 partly keeps. On the 2026 defaults
-- service_role keeps TRUNCATE on pipeline_transitions and REFERENCES, TRIGGER and MAINTAIN on all six tables. On the
-- legacy defaults it keeps SELECT, INSERT, REFERENCES, TRIGGER and MAINTAIN on the append-only tables, the identity
-- sequence of opportunity_events stays usable by the API roles, and the trigger functions stay executable by
-- service_role.
--
-- The fix makes 007's privileges independent of the project's defaults, as 009 does for 001-006:
--   1. revoke everything from PUBLIC, anon, authenticated and service_role on the six tables and their sequences;
--   2. grant exactly:
--        authenticated  SELECT on the six tables (row-level security: owner rows only; pipeline_transitions is
--                       reference data readable by any signed-in user, as 007 defines);
--        service_role   SELECT (owner_id, job_id), the columns an evaluation update reads, and UPDATE on the
--                       11 evaluation columns of opportunity_pipeline; nothing else on any table;
--        anon, PUBLIC   nothing;
--   3. functions: the five pipeline functions EXECUTE for authenticated and service_role only (as 007 grants); the
--      two trigger functions for nobody (007 revokes PUBLIC, anon and authenticated but not service_role).
-- Rows are still created by pipeline_register(), states change only through pipeline_transition() and history stays
-- append-only: all enforced by 007's functions and triggers, which this plan does not touch. The worker keeps
-- connecting as the table owner (postgres), which no grant binds (the P4.1 residual risk; a dedicated worker role is a
-- separate, later step).
-- Order: correct before or after 009 (009 only changes the defaults for objects created later). Re-runnable.

revoke all on table
  public.pipeline_transitions, public.opportunity_pipeline, public.opportunity_events, public.job_snapshots,
  public.notification_attempts, public.candidate_screening_profiles
  from public, anon, authenticated, service_role;
do $seq$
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
end $seq$;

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
do $post$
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
end $post$;
