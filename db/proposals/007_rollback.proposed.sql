-- 007_rollback.proposed.sql — compensating script for 007_internpilot2_pipeline (PROPOSED, NOT APPLIED).
-- Removes only the objects 007 created. It refuses to run while an owner-confirmed submission is recorded in the
-- pipeline, so that an owner's statement is never dropped silently; export or re-home those rows first.
-- Dropping the tables removes the pipeline history (events, snapshots, attempts, profile versions): export it first.
do $$
begin
  if to_regclass('public.opportunity_pipeline') is not null
     and exists (select 1 from public.opportunity_pipeline where state = 'SUBMITTED_USER_CONFIRMED') then
    raise exception 'ROLLBACK_REFUSED: owner-confirmed submissions are recorded in opportunity_pipeline' using errcode = '55000';
  end if;
end $$;
drop function if exists public.save_screening_profile(jsonb, text);
drop function if exists public.pipeline_event(uuid, text, jsonb, text);
drop function if exists public.pipeline_transition(uuid, text, jsonb, text);
drop function if exists public.pipeline_register(uuid);
drop function if exists public.pipeline_actor();
drop table if exists public.candidate_screening_profiles;
drop table if exists public.notification_attempts;
drop function if exists public.notification_attempt_owner_check();
drop table if exists public.job_snapshots;
drop table if exists public.opportunity_events;
drop table if exists public.opportunity_pipeline;
drop function if exists public.opportunity_pipeline_guard();
drop table if exists public.pipeline_transitions;
