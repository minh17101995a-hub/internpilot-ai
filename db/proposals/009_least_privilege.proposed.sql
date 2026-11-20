-- Proposal 009 — explicit least-privilege grants for the 001-006 schema (P4.4 G-C0, docs/v2/13 section 5).
--
-- STATUS: PROPOSAL. NOT APPLIED ANYWHERE. Not in supabase/migrations and not part of the G-C2 baseline (001-006).
-- Applying it to the staging project or to production needs the owner's separate approval; it is never added to a
-- migration sequence automatically. Migrations 001-006 are unchanged.
--
-- Why. 001-006 never granted the Data API roles their table privileges explicitly: the project's default privileges
-- did. The live project (legacy defaults) gives anon, authenticated and service_role ALL on every new table and
-- sequence; a project created in 2026 with "Automatically expose new tables and functions" off (the staging project)
-- gives them only TRUNCATE, REFERENCES, TRIGGER and MAINTAIN. The same six files therefore end in two different
-- privilege sets, neither of them intended: on the live project the browser role can TRUNCATE application tables
-- (row-level security never filters TRUNCATE), on the staging project the web app cannot read its own data.
--
-- What. Privileges only: no table, column, row, policy or function body is created, changed or removed. For PUBLIC,
-- anon, authenticated and service_role on the 22 relations, 3 sequences and 44 functions of 001-006:
--   1. revoke everything, whatever the defaults gave (REVOKE ALL on a table also removes its column grants);
--   2. grant exactly the matrix of docs/v2/13 section 5 (internpilot.privileges.TARGET_009):
--      authenticated  SELECT on the tables the web app reads plus the SELECT grants 004-006 already made; column
--                     INSERT/UPDATE on evidence_facts and UPDATE (config) on job_sources, as 002/004 granted them;
--                     EXECUTE on the 28 functions 002-006 granted it explicitly;
--      service_role   SELECT on the three relations 004-006 granted it explicitly; EXECUTE on its 30 functions;
--      anon           EXECUTE on is_owner() only (explicit grant in 002, kept as a reviewed exception);
--      PUBLIC         nothing (trigger functions lose PostgreSQL's default EXECUTE for PUBLIC);
--      nobody         table-level INSERT/UPDATE/DELETE, TRUNCATE, REFERENCES, TRIGGER, MAINTAIN, sequence privileges;
--   3. new tables, sequences and functions that postgres creates in public no longer give the API roles anything by
--      default (later migrations, such as 007, grant what they need explicitly). The schema-wide PostgreSQL default
--      (EXECUTE for PUBLIC on new functions) cannot be changed per schema: every migration keeps revoking it.
-- Untouched: the auth, storage, realtime, extensions, graphql and vault schemas; schema USAGE; Supabase-managed roles;
-- the worker's own connection (postgres, owner of the objects).
--
-- Safety. Refuses to run unless every listed object exists. Ends with a self-check of the effective privileges
-- (has_*_privilege) and raises, rolling the whole file back, on any difference. Re-runnable: a second run changes
-- nothing. Rollback: db/proposals/009_rollback.proposed.sql restores the exact grants of a 2026-default project
-- (staging); for any other project the rollback is generated from that project's own pre-change grants
-- (internpilot.privileges.acl_restore_sql) and recorded as evidence before 009 is applied.

-- 0. Precondition: the 001-006 objects, exactly as named here
do $pre$
declare missing text[];
begin
  select array_agg(x) into missing from unnest(array[
      'agent_runs', 'app_owner', 'application_packages', 'applications', 'approvals', 'audit_events',
      'candidate_documents', 'candidate_profiles', 'confirmed_prior_applications',
      'evidence_fact_origin_exceptions', 'evidence_fact_reviews', 'evidence_facts', 'execution_permissions',
      'import_batches', 'job_evaluations', 'job_sources', 'jobs', 'notifications', 'prior_opportunities',
      'prior_opportunity_events', 'resume_versions', 'work_items']::text[]) x
   where to_regclass('public.' || x) is null;
  if missing is not null then
    raise exception 'PRECONDITION: relations missing: %', missing using errcode = '55000';
  end if;
  select array_agg(x) into missing from unnest(array[
      'audit_events_id_seq', 'evidence_fact_reviews_id_seq', 'prior_opportunity_events_id_seq']::text[]) x
   where to_regclass('public.' || x) is null;
  if missing is not null then
    raise exception 'PRECONDITION: sequences missing: %', missing using errcode = '55000';
  end if;
  select array_agg(x) into missing from unnest(array[
      'public.applications_insert_check()', 'public.applications_transition_check()',
      'public.approvals_bind_check()',
      'public.approve_package(uuid, text, text, text, integer, text, boolean, text)',
      'public.compute_package_sha256(text, text, text, integer, text)',
      'public.confirm_application_receipt(uuid, text, text, text, text)', 'public.create_profile_version(jsonb)',
      'public.document_compatibility(text, text, text)', 'public.enqueue_system_work(uuid, text, jsonb, text)',
      'public.enqueue_work_item(text, jsonb, text)', 'public.evidence_facts_origin_default()',
      'public.evidence_facts_origin_guard()', 'public.evidence_facts_review_log()',
      'public.evidence_facts_review_normalise()', 'public.excerpt_states_claim(text, text)',
      'public.fact_origin_trust(uuid)', 'public.immutable_row()', 'public.is_owner()',
      'public.is_service_context()', 'public.link_fact_document(uuid, uuid)',
      'public.link_prior_opportunity(uuid, text, text, text, uuid, uuid)',
      'public.log_audit(uuid, text, text, text, uuid, jsonb, text)',
      'public.log_owner_event(text, text, uuid, jsonb)', 'public.mark_candidate_document_uploaded(uuid, text)',
      'public.origin_trust_for_provenance(text)', 'public.packages_transition_check()',
      'public.prior_application_match(uuid, text, text, text, text)', 'public.prior_opportunities_guard()',
      'public.prior_opportunity_events_guard()', 'public.record_prior_submission(uuid, date, uuid, text)',
      'public.register_candidate_document(text, text, integer, text)', 'public.reject_package(uuid, text)',
      'public.request_package_revision(uuid, text)', 'public.require_owner()', 'public.resume_versions_freeze()',
      'public.review_fact(uuid, text, uuid, text, text, jsonb)', 'public.rollback_candidate_import(uuid)',
      'public.set_prior_not_submitted(uuid, text)', 'public.set_prior_progress(uuid, text, date, text)',
      'public.set_profile_eligibility(text, text, date, date, boolean, text)', 'public.set_updated_at()',
      'public.upsert_job_source(text, text, boolean, jsonb)', 'public.verify_fact(uuid, boolean)',
      'public.work_items_guard()']::text[]) x
   where to_regprocedure(x) is null;
  if missing is not null then
    raise exception 'PRECONDITION: functions missing: %', missing using errcode = '55000';
  end if;
end $pre$;

-- 1. Remove every privilege the API roles and PUBLIC hold, whatever the project's default privileges gave
revoke all on table
  public.agent_runs, public.app_owner, public.application_packages, public.applications, public.approvals,
  public.audit_events, public.candidate_documents, public.candidate_profiles,
  public.confirmed_prior_applications, public.evidence_fact_origin_exceptions, public.evidence_fact_reviews,
  public.evidence_facts, public.execution_permissions, public.import_batches, public.job_evaluations,
  public.job_sources, public.jobs, public.notifications, public.prior_opportunities,
  public.prior_opportunity_events, public.resume_versions, public.work_items
  from public, anon, authenticated, service_role;
revoke all on sequence
  public.audit_events_id_seq, public.evidence_fact_reviews_id_seq, public.prior_opportunity_events_id_seq
  from public, anon, authenticated, service_role;
revoke all on function
  public.applications_insert_check(), public.applications_transition_check(), public.approvals_bind_check(),
  public.approve_package(uuid, text, text, text, integer, text, boolean, text),
  public.compute_package_sha256(text, text, text, integer, text),
  public.confirm_application_receipt(uuid, text, text, text, text), public.create_profile_version(jsonb),
  public.document_compatibility(text, text, text), public.enqueue_system_work(uuid, text, jsonb, text),
  public.enqueue_work_item(text, jsonb, text), public.evidence_facts_origin_default(),
  public.evidence_facts_origin_guard(), public.evidence_facts_review_log(),
  public.evidence_facts_review_normalise(), public.excerpt_states_claim(text, text),
  public.fact_origin_trust(uuid), public.immutable_row(), public.is_owner(), public.is_service_context(),
  public.link_fact_document(uuid, uuid), public.link_prior_opportunity(uuid, text, text, text, uuid, uuid),
  public.log_audit(uuid, text, text, text, uuid, jsonb, text), public.log_owner_event(text, text, uuid, jsonb),
  public.mark_candidate_document_uploaded(uuid, text), public.origin_trust_for_provenance(text),
  public.packages_transition_check(), public.prior_application_match(uuid, text, text, text, text),
  public.prior_opportunities_guard(), public.prior_opportunity_events_guard(),
  public.record_prior_submission(uuid, date, uuid, text),
  public.register_candidate_document(text, text, integer, text), public.reject_package(uuid, text),
  public.request_package_revision(uuid, text), public.require_owner(), public.resume_versions_freeze(),
  public.review_fact(uuid, text, uuid, text, text, jsonb), public.rollback_candidate_import(uuid),
  public.set_prior_not_submitted(uuid, text), public.set_prior_progress(uuid, text, date, text),
  public.set_profile_eligibility(text, text, date, date, boolean, text), public.set_updated_at(),
  public.upsert_job_source(text, text, boolean, jsonb), public.verify_fact(uuid, boolean),
  public.work_items_guard()
  from public, anon, authenticated, service_role;

-- 2. The explicit matrix
grant select on table
  public.agent_runs, public.app_owner, public.audit_events, public.candidate_documents,
  public.candidate_profiles, public.confirmed_prior_applications, public.evidence_fact_origin_exceptions,
  public.evidence_fact_reviews, public.evidence_facts, public.import_batches, public.job_sources, public.jobs,
  public.prior_opportunities, public.prior_opportunity_events, public.work_items
  to authenticated;
grant insert (owner_id, profile_id, category, claim, source_ref) on table public.evidence_facts to authenticated;
grant update (category, claim, source_ref) on table public.evidence_facts to authenticated;
grant update (config) on table public.job_sources to authenticated;
grant select on table
  public.confirmed_prior_applications, public.evidence_fact_origin_exceptions, public.evidence_fact_reviews
  to service_role;
grant execute on function public.is_owner() to anon;
grant execute on function
  public.approve_package(uuid, text, text, text, integer, text, boolean, text),
  public.compute_package_sha256(text, text, text, integer, text),
  public.confirm_application_receipt(uuid, text, text, text, text), public.create_profile_version(jsonb),
  public.document_compatibility(text, text, text), public.enqueue_work_item(text, jsonb, text),
  public.excerpt_states_claim(text, text), public.fact_origin_trust(uuid), public.is_owner(),
  public.is_service_context(), public.link_fact_document(uuid, uuid),
  public.link_prior_opportunity(uuid, text, text, text, uuid, uuid),
  public.log_owner_event(text, text, uuid, jsonb), public.mark_candidate_document_uploaded(uuid, text),
  public.origin_trust_for_provenance(text), public.prior_application_match(uuid, text, text, text, text),
  public.record_prior_submission(uuid, date, uuid, text),
  public.register_candidate_document(text, text, integer, text), public.reject_package(uuid, text),
  public.request_package_revision(uuid, text), public.require_owner(),
  public.review_fact(uuid, text, uuid, text, text, jsonb), public.rollback_candidate_import(uuid),
  public.set_prior_not_submitted(uuid, text), public.set_prior_progress(uuid, text, date, text),
  public.set_profile_eligibility(text, text, date, date, boolean, text),
  public.upsert_job_source(text, text, boolean, jsonb), public.verify_fact(uuid, boolean)
  to authenticated, service_role;
grant execute on function
  public.enqueue_system_work(uuid, text, jsonb, text),
  public.log_audit(uuid, text, text, text, uuid, jsonb, text)
  to service_role;

-- 3. Future objects created by postgres in public start with no API-role privileges
alter default privileges for role postgres in schema public
  revoke all on tables from anon, authenticated, service_role;
alter default privileges for role postgres in schema public
  revoke all on sequences from anon, authenticated, service_role;
alter default privileges for role postgres in schema public
  revoke all on functions from anon, authenticated, service_role;

-- 4. Self-check of the effective privileges; any difference rolls the whole file back
do $post$
declare
  r text; t text; p text; f text; want boolean; got boolean; bad text[] := '{}';
  roles constant text[] := array['public', 'anon', 'authenticated', 'service_role'];
  tprivs text[] := array['SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER'];
  auth_select constant text[] := array[
      'agent_runs', 'app_owner', 'audit_events', 'candidate_documents', 'candidate_profiles',
      'confirmed_prior_applications', 'evidence_fact_origin_exceptions', 'evidence_fact_reviews', 'evidence_facts',
      'import_batches', 'job_sources', 'jobs', 'prior_opportunities', 'prior_opportunity_events', 'work_items'];
  svc_select constant text[] := array[
      'confirmed_prior_applications', 'evidence_fact_origin_exceptions', 'evidence_fact_reviews'];
  auth_funcs constant text[] := array[
      'public.approve_package(uuid, text, text, text, integer, text, boolean, text)',
      'public.compute_package_sha256(text, text, text, integer, text)',
      'public.confirm_application_receipt(uuid, text, text, text, text)', 'public.create_profile_version(jsonb)',
      'public.document_compatibility(text, text, text)', 'public.enqueue_work_item(text, jsonb, text)',
      'public.excerpt_states_claim(text, text)', 'public.fact_origin_trust(uuid)', 'public.is_owner()',
      'public.is_service_context()', 'public.link_fact_document(uuid, uuid)',
      'public.link_prior_opportunity(uuid, text, text, text, uuid, uuid)',
      'public.log_owner_event(text, text, uuid, jsonb)', 'public.mark_candidate_document_uploaded(uuid, text)',
      'public.origin_trust_for_provenance(text)', 'public.prior_application_match(uuid, text, text, text, text)',
      'public.record_prior_submission(uuid, date, uuid, text)',
      'public.register_candidate_document(text, text, integer, text)', 'public.reject_package(uuid, text)',
      'public.request_package_revision(uuid, text)', 'public.require_owner()',
      'public.review_fact(uuid, text, uuid, text, text, jsonb)', 'public.rollback_candidate_import(uuid)',
      'public.set_prior_not_submitted(uuid, text)', 'public.set_prior_progress(uuid, text, date, text)',
      'public.set_profile_eligibility(text, text, date, date, boolean, text)',
      'public.upsert_job_source(text, text, boolean, jsonb)', 'public.verify_fact(uuid, boolean)'];
  svc_funcs constant text[] := array[
      'public.enqueue_system_work(uuid, text, jsonb, text)',
      'public.log_audit(uuid, text, text, text, uuid, jsonb, text)'];
begin
  if current_setting('server_version_num')::int >= 170000 then tprivs := tprivs || 'MAINTAIN'::text; end if;
  foreach r in array roles loop
    foreach t in array array[
      'agent_runs', 'app_owner', 'application_packages', 'applications', 'approvals', 'audit_events',
      'candidate_documents', 'candidate_profiles', 'confirmed_prior_applications',
      'evidence_fact_origin_exceptions', 'evidence_fact_reviews', 'evidence_facts', 'execution_permissions',
      'import_batches', 'job_evaluations', 'job_sources', 'jobs', 'notifications', 'prior_opportunities',
      'prior_opportunity_events', 'resume_versions', 'work_items']::text[] loop
      foreach p in array tprivs loop
        want := p = 'SELECT' and ((r = 'authenticated' and t = any(auth_select))
                               or (r = 'service_role' and t = any(svc_select)));
        got := has_table_privilege(r, 'public.' || t, p);
        if want <> got then
          bad := bad || format('%s %s on %s: %s', r, p, t, case when got then 'granted' else 'missing' end);
        end if;
      end loop;
      if r <> 'authenticated' and has_any_column_privilege(r, 'public.' || t, 'INSERT, UPDATE, REFERENCES') then
        bad := bad || format('%s holds column privileges on %s', r, t);
      end if;
    end loop;
    foreach t in array array['audit_events_id_seq', 'evidence_fact_reviews_id_seq',
                             'prior_opportunity_events_id_seq']::text[] loop
      if has_sequence_privilege(r, 'public.' || t, 'USAGE, SELECT, UPDATE') then
        bad := bad || format('%s on sequence %s', r, t);
      end if;
    end loop;
    foreach f in array array[
      'public.applications_insert_check()', 'public.applications_transition_check()',
      'public.approvals_bind_check()',
      'public.approve_package(uuid, text, text, text, integer, text, boolean, text)',
      'public.compute_package_sha256(text, text, text, integer, text)',
      'public.confirm_application_receipt(uuid, text, text, text, text)', 'public.create_profile_version(jsonb)',
      'public.document_compatibility(text, text, text)', 'public.enqueue_system_work(uuid, text, jsonb, text)',
      'public.enqueue_work_item(text, jsonb, text)', 'public.evidence_facts_origin_default()',
      'public.evidence_facts_origin_guard()', 'public.evidence_facts_review_log()',
      'public.evidence_facts_review_normalise()', 'public.excerpt_states_claim(text, text)',
      'public.fact_origin_trust(uuid)', 'public.immutable_row()', 'public.is_owner()',
      'public.is_service_context()', 'public.link_fact_document(uuid, uuid)',
      'public.link_prior_opportunity(uuid, text, text, text, uuid, uuid)',
      'public.log_audit(uuid, text, text, text, uuid, jsonb, text)',
      'public.log_owner_event(text, text, uuid, jsonb)', 'public.mark_candidate_document_uploaded(uuid, text)',
      'public.origin_trust_for_provenance(text)', 'public.packages_transition_check()',
      'public.prior_application_match(uuid, text, text, text, text)', 'public.prior_opportunities_guard()',
      'public.prior_opportunity_events_guard()', 'public.record_prior_submission(uuid, date, uuid, text)',
      'public.register_candidate_document(text, text, integer, text)', 'public.reject_package(uuid, text)',
      'public.request_package_revision(uuid, text)', 'public.require_owner()', 'public.resume_versions_freeze()',
      'public.review_fact(uuid, text, uuid, text, text, jsonb)', 'public.rollback_candidate_import(uuid)',
      'public.set_prior_not_submitted(uuid, text)', 'public.set_prior_progress(uuid, text, date, text)',
      'public.set_profile_eligibility(text, text, date, date, boolean, text)', 'public.set_updated_at()',
      'public.upsert_job_source(text, text, boolean, jsonb)', 'public.verify_fact(uuid, boolean)',
      'public.work_items_guard()']::text[] loop
      want := (r = 'anon' and f = 'public.is_owner()')
           or (r in ('authenticated', 'service_role') and f = any(auth_funcs))
           or (r = 'service_role' and f = any(svc_funcs));
      got := has_function_privilege(r, f, 'EXECUTE');
      if want <> got then
        bad := bad || format('%s EXECUTE on %s: %s', r, f, case when got then 'granted' else 'missing' end);
      end if;
    end loop;
  end loop;
  if (select count(*) from information_schema.column_privileges
       where table_schema = 'public' and grantee = 'authenticated' and privilege_type in ('INSERT', 'UPDATE')
         and table_name in ('evidence_facts', 'job_sources')) <> 9 then
    bad := bad || 'authenticated column grants on evidence_facts/job_sources are not exactly the nine expected'::text;
  end if;
  if cardinality(bad) > 0 then
    raise exception 'POSTCHECK: % difference(s) from the 009 matrix: %', cardinality(bad),
      array_to_string(bad[1:10], '; ')
      using errcode = '55000';
  end if;
end $post$;
