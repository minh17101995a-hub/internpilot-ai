-- 008_upload_verification.proposed.sql — PROPOSED, NOT APPLIED. Owner approval required (P4.4 G-A).
-- Database support for the server-side upload check (apps/web/src/lib/uploads/inspect.ts, verifyAndMarkUploaded):
--   1. reject_candidate_document(): the owner's app marks a pending upload that failed the check as 'failed' (the status
--      already exists in 002; nothing could set it until now), with the reason in the audit log;
--   2. storage policy owner_delete_unverified_objects: the owner may delete an object only while its document row is
--      pending or failed, so a rejected upload does not stay in storage; an uploaded document can never be deleted this way;
--   3. bucket limits: storage itself refuses objects over 10 MB or of a type the app does not accept (today only the
--      declared size and type are checked, when the upload is registered).
-- ADDITIVE: no table, column, constraint or existing policy is changed or dropped; no candidate or application row is
-- touched. The three bucket rows receive limits. Independent of 007 (either order after 006). RE-RUNNABLE.
-- Compensating script: 008_rollback.proposed.sql.

create or replace function public.reject_candidate_document(p_document_id uuid, p_reason text) returns void
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner();
begin
  if p_reason is null or p_reason not in ('empty','too_large','size_mismatch','type_not_allowed','bad_signature','malformed',
                                          'macro_enabled','encrypted','hash_mismatch') then
    raise exception 'VALIDATION: reason' using errcode = '22023';
  end if;
  update public.candidate_documents set status = 'failed'
   where id = p_document_id and owner_id = v_owner and status = 'pending';
  if not found then raise exception 'NOT_FOUND_OR_NOT_PENDING' using errcode = 'P0002'; end if;
  perform public.log_audit(v_owner, 'owner', 'document_rejected', 'candidate_document', p_document_id,
                           jsonb_build_object('reason', p_reason));
end $$;
-- explicit, whatever the project's default privileges give (G-C3 revision, 21 Nov 2026): the owner's app only
revoke all on function public.reject_candidate_document(uuid, text) from public, anon, authenticated, service_role;
grant execute on function public.reject_candidate_document(uuid, text) to authenticated;

do $$
begin
  if not exists (select 1 from pg_policies where schemaname = 'storage' and tablename = 'objects'
                 and policyname = 'owner_delete_unverified_objects') then
    create policy owner_delete_unverified_objects on storage.objects for delete to authenticated
      using (bucket_id in ('candidate-originals', 'application-receipts')
             and (storage.foldername(name))[1] = (select auth.uid())::text
             and public.is_owner()
             and exists (select 1 from public.candidate_documents d
                          where d.owner_id = (select auth.uid()) and d.bucket_id = storage.objects.bucket_id
                            and d.storage_key = storage.objects.name and d.status in ('pending', 'failed')));
  end if;
end $$;

update storage.buckets set file_size_limit = 10485760,
       allowed_mime_types = array['application/pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document']
 where id in ('candidate-originals', 'tailored-resumes');
update storage.buckets set file_size_limit = 10485760,
       allowed_mime_types = array['application/pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                                  'image/png', 'image/jpeg']
 where id = 'application-receipts';

-- post-check: refuse a database where the result has another shape
do $$
begin
  if (select count(*) from storage.buckets where id in ('candidate-originals', 'tailored-resumes', 'application-receipts')
        and file_size_limit = 10485760 and not public) <> 3 then
    raise exception '008 POST-CHECK: bucket limits not in place' using errcode = 'P0001';
  end if;
  if to_regprocedure('public.reject_candidate_document(uuid,text)') is null then
    raise exception '008 POST-CHECK: reject_candidate_document missing' using errcode = 'P0001';
  end if;
end $$;
