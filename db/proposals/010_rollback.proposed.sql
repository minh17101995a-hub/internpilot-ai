-- 010_rollback.proposed.sql — PROPOSED, NOT APPLIED. Compensating script for 010_daily_cv_cap.proposed.sql.
-- Removes the two functions and the two tables. The ledger is operational data (which CV versions were counted on
-- which day); export it first if the history is wanted (the owner-run steps in docs/v2/55, section 31, show how).
-- After this, the cap is again enforced only by the runs' state files. RE-RUNNABLE.

drop function if exists public.reserve_cv_slot(text, integer);
drop function if exists public.cv_cap_today();
drop table if exists public.cv_daily_ledger;
drop table if exists public.cv_daily_counts;

do $$
begin
  if to_regclass('public.cv_daily_counts') is not null or to_regclass('public.cv_daily_ledger') is not null
     or to_regprocedure('public.reserve_cv_slot(text,integer)') is not null or to_regprocedure('public.cv_cap_today()') is not null then
    raise exception '010 ROLLBACK POST-CHECK: an object of 010 remains' using errcode = 'P0001';
  end if;
end $$;
