-- 006_rollback.proposed.sql — compensating script for 006_origin_trust (PROPOSED, NOT APPLIED).
-- Restores the 004 verify_fact body verbatim and removes the 006 objects and column. It deliberately does NOT undo the
-- two data corrections (evidence_class T3→T2 for T2-candidate provenance; unverified trust repaired to origin), because
-- reversing them would re-introduce the defect; reverse them only on a separate, explicit instruction.
drop trigger if exists trg_evidence_facts_origin_guard on public.evidence_facts;
drop trigger if exists trg_evidence_facts_origin_default on public.evidence_facts;
drop function if exists public.evidence_facts_origin_guard();
drop function if exists public.evidence_facts_origin_default();
drop function if exists public.fact_origin_trust(uuid);
drop function if exists public.origin_trust_for_provenance(text);
drop table if exists public.evidence_fact_origin_exceptions;
alter table public.evidence_facts drop column if exists origin_trust;
create or replace function public.verify_fact(p_fact_id uuid, p_verified boolean) returns void
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); v_row record; v_trust text;
begin
  select * into v_row from public.evidence_facts where id = p_fact_id and owner_id = v_owner for update;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;
  if coalesce(length(trim(v_row.source_ref)),0) = 0 then raise exception 'VALIDATION: source_ref required before verification' using errcode = '22023'; end if;
  if p_verified then
    v_trust := case when v_row.evidence_document_id is not null then 'document_backed' else 'owner_attested' end;
    update public.evidence_facts set verified_by_owner = true, verified_at = now(), trust = v_trust where id = p_fact_id;
  else
    -- un-verify: fall back to the origin class so the row never looks stronger than its source
    v_trust := case v_row.evidence_class when 'T1' then 'cv_reported' when 'T2' then 'owner_reported' when 'T3' then 'cv_reported' when 'T4' then 'unverified' else 'unverified' end;
    update public.evidence_facts set verified_by_owner = false, verified_at = null, trust = v_trust where id = p_fact_id;
  end if;
  perform public.log_audit(v_owner, 'owner', case when p_verified then 'fact_verified' else 'fact_unverified' end, 'evidence_fact', p_fact_id,
    jsonb_build_object('category', v_row.category, 'source_ref', v_row.source_ref, 'trust', v_trust, 'claim_sha256', encode(sha256(convert_to(v_row.claim,'UTF8')),'hex')));
end $$;
