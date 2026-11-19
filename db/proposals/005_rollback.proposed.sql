-- 005_rollback.proposed.sql — compensating script for 005_fact_review_audit (PROPOSED, NOT APPLIED).
-- Refuses when evidence_fact_reviews holds any row (including migrated markers): review evidence is never dropped silently.
-- Restores the 004 rollback_candidate_import body verbatim and removes the 005 objects/columns.
do $$
begin
  if exists (select 1 from public.evidence_fact_reviews) then
    raise exception 'REFUSED: evidence_fact_reviews holds review rows; export them before rolling back 005';
  end if;
end $$;
drop trigger if exists trg_evidence_facts_review_log on public.evidence_facts;
drop trigger if exists trg_evidence_facts_review_normalise on public.evidence_facts;
drop function if exists public.evidence_facts_review_log();
drop function if exists public.evidence_facts_review_normalise();
drop function if exists public.review_fact(uuid, text, uuid, text, text);
drop function if exists public.review_fact(uuid, text, uuid, text, text, jsonb);
drop function if exists public.excerpt_states_claim(text, text);
do $$
begin
  if exists (select 1 from public.candidate_documents where kind = 'third_party_letter') then
    raise exception 'REFUSED: third_party_letter documents exist; re-kind or remove them before rolling back 005';
  end if;
end $$;
alter table public.candidate_documents drop constraint if exists candidate_documents_kind_check;
alter table public.candidate_documents add constraint candidate_documents_kind_check
  check (kind in ('original_cv','transcript','portfolio','other','prior_tailored_cv','application_receipt','eligibility_document'));
drop function if exists public.fact_corroboration(text, text, text);
drop function if exists public.document_compatibility(text, text, text);
drop trigger if exists trg_fact_reviews_immutable on public.evidence_fact_reviews;
-- the table is empty (checked above)
drop table if exists public.evidence_fact_reviews;
alter table public.evidence_facts drop constraint if exists evidence_facts_review_state_consistent;
alter table public.evidence_facts drop constraint if exists evidence_facts_corroboration_consistent;
alter table public.evidence_facts drop column if exists review_state;
alter table public.evidence_facts drop column if exists corroboration;
alter table public.evidence_facts drop column if exists last_reviewed_at;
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
