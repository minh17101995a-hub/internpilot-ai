-- 006_origin_trust.proposed.sql — PROPOSED rev 2 (OPTION B), NOT APPLIED. Owner approval required.
-- On approval this file is copied verbatim to supabase/migrations/20261029000000_006_origin_trust.sql and applied with
-- the validator pattern (preflight-006 → migrate-006 dry run → --apply → validate-006), like 004 and 005.
--
-- Defect fixed (P3-A UAT Flow 3, Deviation B, 2026-10-26): verify_fact(false) (Migration 004) restores a fact's trust
-- from evidence_class, and the candidate import stored evidence_class='T3' on every fact (the 'T2-candidate' provenance
-- prefix is not a class value and was mapped to T3). Unverifying a self-reported fact therefore relabels it cv_reported.
-- Hosted evidence: "Prompt Engineering [ACADEMIC]" self_reported → accept → owner_attested → unverify → cv_reported.
-- Root data issue (owner decision OPTION B): the import also assigned cv_reported to 12 professional-scoped skills whose
-- provenance is 'T2-candidate' (owner statements marked VERIFIED in the package without any document). A VERIFIED marker
-- is not documentary verification; those facts are self-reported.
--
-- Fix (additive):
--   1. evidence_facts.origin_trust — the fact's underlying, pre-review trust, set once, immutable afterwards.
--      Derived by a DETERMINISTIC PROVENANCE RULE (not from history, not from the current trust):
--        source_ref prefix 'T1:' / 'T3:'      → cv_reported   (text taken from the owner's CV)
--        'T2-candidate:' / 'T2:'               → self_reported (owner statement)
--        'T4:'                                 → unverified    (research-derived)
--        no prefix (owner-added via Profile)   → the earliest trust ever recorded for it in the append-only review history,
--                                                else its current trust (must be a base trust)
--        a row in evidence_fact_origin_exceptions → that explicit, documented value (may lower, never raise above the rule)
--      Unknown prefix, non-base value, or an exception that would raise a non-CV fact to cv_reported → FAIL CLOSED.
--   2. evidence_class corrected to 'T2' where the provenance prefix is 'T2-candidate' (owner statement, not CV text).
--   3. verify_fact(false) restores origin_trust (004 body otherwise verbatim): any number of accept → unverify cycles,
--      with or without a linked document, return to the same base; the document link stays as history; nothing is
--      promoted to verified, document_backed or independent by this migration or by unverify.
--   4. Current-trust reconciliation through the normal lifecycle (each row logged by the 005 trigger as
--      decision=direct_update, actor=service): unverified facts whose trust ≠ origin_trust are set to origin_trust.
--      Hosted expectation: 13 rows — 12 professional-scoped T2-candidate skills + Prompt Engineering, all
--      cv_reported → self_reported. Verified facts are never touched.
-- Scope: no table rewrites, no deletions, no review/audit row touched, no claim or source_ref changed, eligibility and
-- application history untouched. Idempotent: a second run derives identical values and reconciles nothing.
-- Rollback: db/proposals/006_rollback.proposed.sql (restores the 004 verify_fact, drops the 006 objects; the data
-- corrections are owner data decisions and are deliberately not reversed by it).

-- ---------------------------------------------------------------------------------------------------------------
-- 1. origin_trust: provenance-derived underlying trust
-- ---------------------------------------------------------------------------------------------------------------
alter table public.evidence_facts add column if not exists origin_trust text
  check (origin_trust in ('cv_reported','self_reported','owner_reported','unverified'));

-- Explicit, documented exceptions (owner-approved, one row per fact). Empty on hosted at this migration; exists so a
-- future documented exception is data, not code. Owner-scoped; browser role may only read its own rows.
create table if not exists public.evidence_fact_origin_exceptions (
  owner_id uuid not null references auth.users(id) on delete cascade,
  fact_id uuid not null,
  origin_trust text not null check (origin_trust in ('cv_reported','self_reported','owner_reported','unverified')),
  reason text not null check (length(reason) between 10 and 500),
  approved_on date not null,
  created_at timestamptz not null default now(),
  primary key (owner_id, fact_id),
  foreign key (owner_id, fact_id) references public.evidence_facts(owner_id, id) on delete cascade
);
alter table public.evidence_fact_origin_exceptions enable row level security;
drop policy if exists owner_select_origin_exceptions on public.evidence_fact_origin_exceptions;
create policy owner_select_origin_exceptions on public.evidence_fact_origin_exceptions for select to authenticated
  using (owner_id = (select auth.uid()));
revoke all on public.evidence_fact_origin_exceptions from public, anon, authenticated;
grant select on public.evidence_fact_origin_exceptions to authenticated, service_role;

-- The provenance rule (pure). NULL = cannot be derived from the prefix.
create or replace function public.origin_trust_for_provenance(p_source_ref text) returns text
language sql immutable parallel safe set search_path = public, pg_temp as $$
  select case split_part(coalesce(p_source_ref, ''), ':', 1)
    when 'T1' then 'cv_reported'
    when 'T3' then 'cv_reported'
    when 'T2-candidate' then 'self_reported'
    when 'T2' then 'self_reported'
    when 'T4' then 'unverified'
    else null end
$$;
revoke all on function public.origin_trust_for_provenance(text) from public, anon;
grant execute on function public.origin_trust_for_provenance(text) to authenticated, service_role;

-- Full derivation for one fact: documented exception → provenance rule → (owner-added, no ':' prefix) earliest
-- recorded trust in the append-only history, else current trust. Any other case yields NULL → refused below.
create or replace function public.fact_origin_trust(p_fact_id uuid) returns text
language sql stable set search_path = public, pg_temp as $$
  select coalesce(
    (select e.origin_trust from public.evidence_fact_origin_exceptions e where e.fact_id = p_fact_id),
    (select public.origin_trust_for_provenance(f.source_ref) from public.evidence_facts f where f.id = p_fact_id),
    (select case when position(':' in f.source_ref) = 0 then coalesce(
        (select r.prev_trust from public.evidence_fact_reviews r where r.fact_id = f.id and r.prev_trust is distinct from r.new_trust order by r.id limit 1),
        f.trust) end
     from public.evidence_facts f where f.id = p_fact_id))
$$;
revoke all on function public.fact_origin_trust(uuid) from public, anon;
grant execute on function public.fact_origin_trust(uuid) to authenticated, service_role;

-- Derive for every fact, then verify before anything else runs (fail closed; the file applies as one transaction).
update public.evidence_facts f set origin_trust = public.fact_origin_trust(f.id) where f.origin_trust is null;
do $$
declare bad int; nul int; v_list text;
begin
  select count(*), string_agg(left(id::text, 8) || ' prefix=' || split_part(source_ref, ':', 1), ', ') into nul, v_list
    from public.evidence_facts where origin_trust is null;
  if nul > 0 then raise exception 'REFUSED: % facts whose origin_trust cannot be derived (unknown provenance): %', nul, v_list; end if;
  select count(*) into bad from public.evidence_facts where origin_trust not in ('cv_reported','self_reported','owner_reported','unverified');
  if bad > 0 then raise exception 'REFUSED: % facts whose origin_trust is not a base trust', bad; end if;
  select count(*) into bad from public.evidence_fact_origin_exceptions e join public.evidence_facts f on f.id = e.fact_id
    where e.origin_trust = 'cv_reported' and split_part(f.source_ref, ':', 1) not in ('T1','T3');
  if bad > 0 then raise exception 'REFUSED: % exceptions would raise a non-CV fact to cv_reported', bad; end if;
  select count(*) into bad from public.evidence_facts where verified_by_owner = false and trust in ('owner_attested','document_backed');
  if bad > 0 then raise exception 'REFUSED: % unverified facts carry a verified trust', bad; end if;
end $$;
alter table public.evidence_facts alter column origin_trust set not null;
alter table public.evidence_facts alter column origin_trust set default 'unverified';
-- new facts (owner-added via the P0 policy, future imports) start with origin_trust = trust
create or replace function public.evidence_facts_origin_default() returns trigger language plpgsql as $$
begin
  new.origin_trust := coalesce(new.trust, 'unverified');
  return new;
end $$;
drop trigger if exists trg_evidence_facts_origin_default on public.evidence_facts;
create trigger trg_evidence_facts_origin_default before insert on public.evidence_facts for each row
  execute function public.evidence_facts_origin_default();

-- origin_trust is immutable after insert (no path may rewrite the base; the browser role has no column grant anyway)
create or replace function public.evidence_facts_origin_guard() returns trigger language plpgsql as $$
begin
  if new.origin_trust is distinct from old.origin_trust then
    raise exception 'IMMUTABLE_ORIGIN: origin_trust cannot change' using errcode = '55000';
  end if;
  return new;
end $$;
drop trigger if exists trg_evidence_facts_origin_guard on public.evidence_facts;
create trigger trg_evidence_facts_origin_guard before update on public.evidence_facts for each row
  execute function public.evidence_facts_origin_guard();

-- ---------------------------------------------------------------------------------------------------------------
-- 2. evidence_class correction: 'T2-candidate' provenance is an owner statement → class T2 (not CV text T3)
-- ---------------------------------------------------------------------------------------------------------------
update public.evidence_facts set evidence_class = 'T2'
  where split_part(source_ref, ':', 1) = 'T2-candidate' and evidence_class is distinct from 'T2';

-- ---------------------------------------------------------------------------------------------------------------
-- 3. verify_fact: unverify restores origin_trust (004 body otherwise verbatim)
-- ---------------------------------------------------------------------------------------------------------------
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
    -- un-verify (006): return to the fact's own underlying trust, never to a class-derived guess
    v_trust := v_row.origin_trust;
    update public.evidence_facts set verified_by_owner = false, verified_at = null, trust = v_trust where id = p_fact_id;
  end if;
  perform public.log_audit(v_owner, 'owner', case when p_verified then 'fact_verified' else 'fact_unverified' end, 'evidence_fact', p_fact_id,
    jsonb_build_object('category', v_row.category, 'source_ref', v_row.source_ref, 'trust', v_trust, 'claim_sha256', encode(sha256(convert_to(v_row.claim,'UTF8')),'hex')));
end $$;

-- ---------------------------------------------------------------------------------------------------------------
-- 4. Current-trust reconciliation (OPTION B): unverified facts whose trust ≠ origin_trust go to origin_trust.
--    Through the normal lifecycle: the 005 trigger writes one review row per fact (decision direct_update, actor
--    service). Hosted expectation: 13 rows (12 professional-scoped T2-candidate skills + Prompt Engineering).
-- ---------------------------------------------------------------------------------------------------------------
update public.evidence_facts set trust = origin_trust
  where verified_by_owner = false and trust <> origin_trust;

-- Post-conditions (fail closed): every unverified fact now carries its origin trust; nothing verified or corroborated
-- by this migration; T2-candidate facts are class T2.
do $$
declare bad int;
begin
  select count(*) into bad from public.evidence_facts where verified_by_owner = false and trust <> origin_trust;
  if bad > 0 then raise exception 'REFUSED: % unverified facts still differ from origin_trust', bad; end if;
  select count(*) into bad from public.evidence_facts where verified_by_owner = false and trust in ('owner_attested','document_backed');
  if bad > 0 then raise exception 'REFUSED: % unverified facts carry a verified trust', bad; end if;
  select count(*) into bad from public.evidence_facts where split_part(source_ref, ':', 1) = 'T2-candidate' and evidence_class <> 'T2';
  if bad > 0 then raise exception 'REFUSED: % T2-candidate facts not reclassified', bad; end if;
end $$;
