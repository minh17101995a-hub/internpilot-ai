-- 004_rollback.proposed.sql — EMERGENCY COMPENSATING SCRIPT for migration 004. NOT a migration; never auto-applied.
-- Use only if the owner explicitly orders a rollback of 004 before any import batch has been applied.
-- Reverses every object 004 created and restores the three widened CHECK constraints and the receipts policy to their
-- 002 definitions. Refuses to run if 004 objects already hold data (an applied import must be rolled back first with
-- rollback_candidate_import(), otherwise history would be destroyed silently).
do $$
begin
  if to_regclass('public.prior_opportunities') is not null and exists (select 1 from public.prior_opportunities) then
    raise exception 'REFUSED: prior_opportunities holds rows; roll back import batches first';
  end if;
  if to_regclass('public.import_batches') is not null and exists (select 1 from public.import_batches where status = 'applied') then
    raise exception 'REFUSED: an import batch is still applied';
  end if;
  if exists (select 1 from information_schema.columns where table_schema='public' and table_name='evidence_facts' and column_name='import_batch_id')
     and exists (select 1 from public.evidence_facts where import_batch_id is not null or evidence_document_id is not null) then
    raise exception 'REFUSED: evidence_facts rows reference 004 objects';
  end if;
  if exists (select 1 from public.candidate_documents where kind in ('prior_tailored_cv','application_receipt','eligibility_document') or content_type in ('image/png','image/jpeg')) then
    raise exception 'REFUSED: documents of 004-only kinds exist';
  end if;
end $$;

drop view if exists public.confirmed_prior_applications;
drop function if exists public.rollback_candidate_import(uuid);
drop function if exists public.prior_application_match(uuid, text, text, text, text);
drop function if exists public.is_service_context();
drop function if exists public.link_prior_opportunity(uuid, text, text, text, uuid, uuid);
drop function if exists public.set_prior_not_submitted(uuid, text);
drop function if exists public.set_prior_progress(uuid, text, date, text);
drop function if exists public.record_prior_submission(uuid, date, uuid, text);
drop function if exists public.link_fact_document(uuid, uuid);
drop table if exists public.prior_opportunity_events;
drop function if exists public.prior_opportunity_events_guard();
drop table if exists public.prior_opportunities;
drop function if exists public.prior_opportunities_guard();

alter table public.evidence_facts drop constraint if exists evidence_facts_verified_trust;
alter table public.evidence_facts drop constraint if exists evidence_facts_document_fk;
alter table public.evidence_facts drop constraint if exists evidence_facts_batch_fk;
drop index if exists public.ux_evidence_facts_source_row;
alter table public.evidence_facts drop column if exists source_row_sha256;
alter table public.evidence_facts drop column if exists import_batch_id;
alter table public.evidence_facts drop column if exists evidence_document_id;
alter table public.evidence_facts drop column if exists evidence_class;
alter table public.evidence_facts drop column if exists trust;
revoke insert on public.evidence_facts from authenticated;
grant insert on public.evidence_facts to authenticated;   -- 002 state: table-level insert, RLS policy limits verified columns

drop table if exists public.import_batches;

alter table public.candidate_documents drop constraint if exists candidate_documents_bucket_kind;
alter table public.candidate_documents drop constraint if exists candidate_documents_kind_check;
alter table public.candidate_documents add constraint candidate_documents_kind_check check (kind in ('original_cv','transcript','portfolio','other'));
alter table public.candidate_documents drop constraint if exists candidate_documents_content_type_check;
alter table public.candidate_documents add constraint candidate_documents_content_type_check check (content_type in ('application/pdf','application/vnd.openxmlformats-officedocument.wordprocessingml.document'));
alter table public.candidate_documents drop constraint if exists candidate_documents_storage_key_check;
alter table public.candidate_documents add constraint candidate_documents_storage_key_check check (storage_key ~ '^[0-9a-f-]{36}/[0-9a-f-]{36}\.(pdf|docx)$');
alter table public.candidate_documents drop constraint if exists candidate_documents_owner_id_id_key;

-- restore 002 definitions of the two replaced functions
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

drop policy if exists owner_upload_receipts on storage.objects;
create policy owner_upload_receipts on storage.objects for insert to authenticated
  with check (bucket_id = 'application-receipts' and (storage.foldername(name))[1] = (select auth.uid())::text and public.is_owner());

-- schema_migrations bookkeeping is done by the Supabase CLI (`supabase migration repair --status reverted 20261027000000`) — not here.
