-- 008_rollback.proposed.sql — compensating script for 008_upload_verification (PROPOSED, NOT APPLIED).
-- Removes the function and the delete policy and clears the bucket limits (back to 002's buckets). Rows already marked
-- 'failed' stay 'failed' (a valid 002 status; they were never uploaded documents) and their audit events stay.
drop policy if exists owner_delete_unverified_objects on storage.objects;
drop function if exists public.reject_candidate_document(uuid, text);
update storage.buckets set file_size_limit = null, allowed_mime_types = null
 where id in ('candidate-originals', 'tailored-resumes', 'application-receipts');
