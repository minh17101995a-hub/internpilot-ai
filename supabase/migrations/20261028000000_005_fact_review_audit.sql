-- 005_fact_review_audit.proposed.sql — PROPOSED, NOT APPLIED. Owner approval required.
-- On approval this file is copied verbatim to supabase/migrations/20261028000000_005_fact_review_audit.sql and applied
-- with the P2 validator pattern (dry run → exact pending list → `supabase db push --yes`), then the web app switches
-- from source_ref review markers to review_fact() in a separate commit.
--
-- Purpose: an additive, immutable audit trail for evidence-fact review (Accept / Edit / Reject / Leave unverified /
-- Unverify) so that `evidence_facts.source_ref` holds provenance ONLY. Every change to a fact's claim, verification,
-- trust, linked document or review state is recorded with its previous and new values, the owner and a timestamp —
-- whichever path changed it (review_fact(), the P1 verify_fact()/link_fact_document() functions, or the owner's own
-- policy-permitted edit of an unverified claim).
--
-- Trust vocabulary (unchanged `evidence_facts.trust`; new `corroboration`) — rev 3: COMPATIBILITY ≠ CORROBORATION
--   cv_reported        claim found in / imported from the owner's CV; nothing checked
--   owner_attested     owner accepted the claim without a document (T2)
--   document_backed    owner accepted and linked an uploaded document; `corroboration` says what the owner's REVIEW of
--                      that document's CONTENTS established for THIS claim:
--     cv_match             master CV: the owner identified the excerpt that states the claim — proves the CV says it
--     partial              a compatible document is attached (right kind for the claim category) but its reviewed
--                          excerpt does not confirm the claim's value, period and scope — warning retained
--     independent          a compatible third-party document AND an owner-reviewed excerpt that states this exact claim:
--                          excerpt ≥ 20 chars, owner confirmed value, period and scope, and (deterministic checks) the
--                          excerpt contains the claim's figure and, when the claim names a year, that year
-- Two separate questions, two separate functions:
--   public.document_compatibility(category, claim, kind)  → the CEILING a document KIND can ever reach for a claim
--                                                             (cv_match | independent | supporting_document | NULL = refused)
--   public.review_fact(... p_evidence jsonb)                → what the owner's review of the CONTENTS actually established
-- Nothing is promoted because a document was uploaded or attached. Only review_fact() can set corroboration away
-- from 'none' (lifecycle guard trigger); quantified achievements keep the stronger-evidence recommendation unless
-- corroboration = 'independent'.
--
-- Scope: no table rewrites, no data deletion. The only data change is a one-off normalisation of rows whose
-- source_ref carries a P3-A review marker (` || review:<decision>@<date>[:note]`): the marker is moved into
-- evidence_fact_reviews and the original source_ref is restored. Rollback: db/proposals/005_rollback.proposed.sql.

-- ---------------------------------------------------------------------------------------------------------------
-- 0. Claim-specific corroboration rule (pure, immutable) and the third_party_letter document kind
-- ---------------------------------------------------------------------------------------------------------------
-- COMPATIBILITY CEILING ONLY. Returns the best level a document KIND can reach for a claim category/scope, or NULL when
-- the kind is irrelevant (refused). It never says the document's contents support the claim — review_fact() does.
create or replace function public.document_compatibility(p_category text, p_claim text, p_doc_kind text) returns text
language sql immutable parallel safe set search_path = public, pg_temp as $$
  select case
    when p_doc_kind = 'original_cv' then 'cv_match'
    when p_doc_kind = 'portfolio' and p_category in ('skill','project','achievement') then 'supporting_document'
    when p_doc_kind = 'transcript' and (p_category in ('education','certification') or (p_category in ('skill','project') and p_claim ~* '^\s*\[academic\]')) then 'independent'
    when p_doc_kind = 'eligibility_document' and p_category = 'education' then 'independent'
    when p_doc_kind = 'third_party_letter' and p_category in ('experience','achievement','project','skill') then 'independent'
    else null end
$$;
revoke all on function public.document_compatibility(text, text, text) from public, anon;
grant execute on function public.document_compatibility(text, text, text) to authenticated, service_role;
drop function if exists public.fact_corroboration(text, text, text);  -- rev 2 name (never deployed)

-- Deterministic content checks used by review_fact() for 'independent' (pure; the owner's confirmations come on top):
--   value:  every numeric figure in the claim? No — at least ONE figure of the claim (digits with , . % $ — years excluded
--           when other figures exist) must appear in the excerpt; a claim without figures passes.
--   period: when the claim names a year (19xx/20xx) and the excerpt names any year, the excerpt must name the claim's year.
create or replace function public.excerpt_states_claim(p_claim text, p_excerpt text) returns jsonb
language plpgsql immutable parallel safe set search_path = public, pg_temp as $$
declare figs text[]; nonyear text[]; years text[]; ex text := regexp_replace(coalesce(p_excerpt,''), ',', '', 'g'); f text;
        v_value boolean := true; v_period boolean := true;
begin
  select coalesce(array_agg(m[1]), '{}') into figs from regexp_matches(regexp_replace(coalesce(p_claim,''), ',', '', 'g'), '([$€£]?\d+(?:\.\d+)?%?)', 'g') m;
  select coalesce(array_agg(x), '{}') into nonyear from unnest(figs) x where x !~ '^(19|20)\d\d$';
  select coalesce(array_agg(x), '{}') into years from unnest(figs) x where x ~ '^(19|20)\d\d$';
  if cardinality(nonyear) > 0 then
    v_value := false;
    foreach f in array nonyear loop
      if position(f in ex) > 0 then v_value := true; exit; end if;
    end loop;
  end if;
  if cardinality(years) > 0 and ex ~ '(19|20)\d\d' then
    v_period := false;
    foreach f in array years loop
      if position(f in ex) > 0 then v_period := true; exit; end if;
    end loop;
  end if;
  return jsonb_build_object('value', v_value, 'period', v_period, 'figures', to_jsonb(nonyear), 'years', to_jsonb(years));
end $$;
revoke all on function public.excerpt_states_claim(text, text) from public, anon;
grant execute on function public.excerpt_states_claim(text, text) to authenticated, service_role;

-- third_party_letter: an employer / referee letter (PDF or DOCX, private candidate-originals bucket). Without it a
-- business achievement could never reach 'independent'. Images stay receipts-only (register_candidate_document rule).
alter table public.candidate_documents drop constraint if exists candidate_documents_kind_check;
alter table public.candidate_documents add constraint candidate_documents_kind_check
  check (kind in ('original_cv','transcript','portfolio','other','prior_tailored_cv','application_receipt','eligibility_document','third_party_letter'));

-- link_fact_document: 004 body verbatim with third_party_letter added to the evidence kinds
create or replace function public.link_fact_document(p_fact_id uuid, p_document_id uuid) returns void
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); v_row record;
begin
  select * into v_row from public.evidence_facts where id = p_fact_id and owner_id = v_owner for update;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;
  if p_document_id is not null and not exists (select 1 from public.candidate_documents d where d.id = p_document_id and d.owner_id = v_owner
      and d.status = 'uploaded' and d.kind in ('original_cv','transcript','portfolio','eligibility_document','third_party_letter')) then
    raise exception 'VALIDATION: document must be an uploaded original_cv/transcript/portfolio/eligibility_document/third_party_letter of the owner' using errcode = '22023';
  end if;
  update public.evidence_facts set evidence_document_id = p_document_id,
    trust = case when verified_by_owner and p_document_id is not null then 'document_backed' when verified_by_owner then 'owner_attested' else trust end
    where id = p_fact_id;
  perform public.log_audit(v_owner, 'owner', 'fact_document_linked', 'evidence_fact', p_fact_id, jsonb_build_object('document_id', p_document_id));
end $$;

-- ---------------------------------------------------------------------------------------------------------------
-- 1. evidence_facts: review state and corroboration (defaulted → existing rows unaffected)
-- ---------------------------------------------------------------------------------------------------------------
alter table public.evidence_facts add column if not exists review_state text not null default 'pending'
  check (review_state in ('pending','accepted','edited','rejected','left_unverified'));
alter table public.evidence_facts add column if not exists corroboration text not null default 'none'
  check (corroboration in ('none','cv_match','supporting_document','partial','independent'));
alter table public.evidence_facts add column if not exists last_reviewed_at timestamptz;
-- facts already accepted through P3-A before this migration (document linked by link_fact_document/verify_fact, no
-- reviewed excerpt): the CEILING is known but the CONTENTS were never reviewed against the claim, so the backfill sets
-- cv_match for the master CV and 'partial' for any other compatible kind — NEVER 'independent'. Incompatible pairings
-- stay 'none'. Post-validation lists every document_backed/partial row for owner re-review through review_fact().
update public.evidence_facts f set corroboration = case coalesce(public.document_compatibility(f.category, f.claim, d.kind), 'none')
    when 'cv_match' then 'cv_match' when 'none' then 'none' else 'partial' end
  from public.candidate_documents d where d.id = f.evidence_document_id and d.owner_id = f.owner_id and f.trust = 'document_backed' and f.corroboration = 'none';
update public.evidence_facts set review_state = 'accepted' where verified_by_owner and review_state <> 'accepted';
-- (after the backfill so already-verified rows satisfy it) a rejected / left-unverified / edited fact is by definition not verified; accepted ⇔ verified
alter table public.evidence_facts drop constraint if exists evidence_facts_review_state_consistent;
alter table public.evidence_facts add constraint evidence_facts_review_state_consistent
  check ((review_state = 'accepted') = verified_by_owner);
-- corroboration can exist only for document-backed facts
alter table public.evidence_facts drop constraint if exists evidence_facts_corroboration_consistent;
alter table public.evidence_facts add constraint evidence_facts_corroboration_consistent
  check (trust = 'document_backed' or corroboration = 'none');  -- a direct verify_fact() path may leave document_backed/none

-- Lifecycle guard (BEFORE UPDATE): keeps review_state coherent whichever function updates the row, and refuses ANY
-- change of corroboration away from 'none' that does not come from review_fact() (transaction-local decision = accept).
-- A superuser or service session cannot mark a claim corroborated by a direct UPDATE; the browser role has no column
-- grant at all. Created after the backfill so the backfill itself is not a "review".
create or replace function public.evidence_facts_review_normalise() returns trigger language plpgsql as $$
begin
  if new.verified_by_owner and new.review_state <> 'accepted' then new.review_state := 'accepted'; end if;
  if not new.verified_by_owner and new.review_state = 'accepted' then new.review_state := 'pending'; end if;
  if new.trust <> 'document_backed' then new.corroboration := 'none'; end if;
  if new.corroboration is distinct from old.corroboration and new.corroboration <> 'none'
     and coalesce(current_setting('internpilot.fact_review_decision', true), '') <> 'accept' then
    raise exception 'REVIEW_REQUIRED: corroboration can only be set by review_fact()' using errcode = '55000';
  end if;
  return new;
end $$;
drop trigger if exists trg_evidence_facts_review_normalise on public.evidence_facts;
create trigger trg_evidence_facts_review_normalise before update on public.evidence_facts for each row
  execute function public.evidence_facts_review_normalise();

-- the browser role keeps its P0 right to edit category/claim/source_ref of UNVERIFIED facts (policy owner_facts_update);
-- it never gets review_state / corroboration / last_reviewed_at (column grants are explicit, so nothing to revoke)

-- ---------------------------------------------------------------------------------------------------------------
-- 2. evidence_fact_reviews: append-only change log (one row per change, previous + new values)
-- ---------------------------------------------------------------------------------------------------------------
create table if not exists public.evidence_fact_reviews (
  id bigserial primary key,
  owner_id uuid not null references auth.users(id) on delete cascade,
  fact_id uuid not null,
  decision text not null check (decision in ('accept','edit','reject','leave_unverified','unverify','direct_update','marker_migrated')),
  actor text not null default 'owner' check (actor in ('owner','service')),
  prev_claim text not null,
  new_claim text not null,
  prev_source_ref text not null,
  new_source_ref text not null,
  prev_verified boolean not null,
  new_verified boolean not null,
  prev_trust text not null,
  new_trust text not null,
  prev_review_state text not null,
  new_review_state text not null,
  prev_corroboration text not null,
  new_corroboration text not null,
  prev_document_id uuid,
  new_document_id uuid,
  note text check (note is null or length(note) <= 500),
  -- owner-reviewed claim ↔ document relationship (accept with a document): what was read, where, and what it confirms
  evidence_excerpt text check (evidence_excerpt is null or length(evidence_excerpt) between 20 and 2000),
  evidence_location text check (evidence_location is null or length(evidence_location) <= 120),
  value_confirmed boolean,
  period_confirmed boolean,
  scope_confirmed boolean,
  content_checks jsonb,                 -- excerpt_states_claim() result at review time
  decided_on date,                      -- for marker_migrated rows: the date carried in the old marker
  created_at timestamptz not null default now(),
  foreign key (owner_id, fact_id) references public.evidence_facts(owner_id, id) on delete cascade
);
create index if not exists idx_fact_reviews_fact on public.evidence_fact_reviews(owner_id, fact_id, created_at desc);

-- append-only: no update, no delete, for every role (the cascade from a fact delete is also refused — facts of a
-- reviewed batch cannot be rolled back; see rollback_candidate_import below)
drop trigger if exists trg_fact_reviews_immutable on public.evidence_fact_reviews;
create trigger trg_fact_reviews_immutable before update or delete on public.evidence_fact_reviews
  for each row execute function public.immutable_row();

alter table public.evidence_fact_reviews enable row level security;
drop policy if exists owner_select_fact_reviews on public.evidence_fact_reviews;
create policy owner_select_fact_reviews on public.evidence_fact_reviews for select to authenticated
  using (owner_id = (select auth.uid()));
revoke all on public.evidence_fact_reviews from public, anon, authenticated;
grant select on public.evidence_fact_reviews to authenticated;
grant select on public.evidence_fact_reviews to service_role;
revoke all on sequence public.evidence_fact_reviews_id_seq from public, anon, authenticated;

-- ---------------------------------------------------------------------------------------------------------------
-- 3. Change capture: every qualifying update of evidence_facts writes one review row, whatever the path.
--    review_fact() labels the row with the owner's decision through a transaction-local setting; any other path
--    (verify_fact/link_fact_document called directly, the owner's policy-permitted claim edit) is 'direct_update'.
-- ---------------------------------------------------------------------------------------------------------------
create or replace function public.evidence_facts_review_log() returns trigger
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_decision text := nullif(current_setting('internpilot.fact_review_decision', true), '');
        v_note text := nullif(current_setting('internpilot.fact_review_note', true), '');
        v_ev jsonb := coalesce(nullif(current_setting('internpilot.fact_review_evidence', true), '')::jsonb, '{}'::jsonb);
begin
  if v_decision is null or v_decision not in ('accept','edit','reject','leave_unverified','unverify','marker_migrated') then
    v_decision := 'direct_update';
  end if;
  insert into public.evidence_fact_reviews(owner_id, fact_id, decision, actor,
    prev_claim, new_claim, prev_source_ref, new_source_ref, prev_verified, new_verified, prev_trust, new_trust,
    prev_review_state, new_review_state, prev_corroboration, new_corroboration, prev_document_id, new_document_id, note,
    evidence_excerpt, evidence_location, value_confirmed, period_confirmed, scope_confirmed, content_checks, decided_on)
  values (new.owner_id, new.id, v_decision, case when auth.uid() is null then 'service' else 'owner' end,
    old.claim, new.claim, old.source_ref, new.source_ref, old.verified_by_owner, new.verified_by_owner, old.trust, new.trust,
    old.review_state, new.review_state, old.corroboration, new.corroboration, old.evidence_document_id, new.evidence_document_id,
    left(v_note, 500),
    v_ev->>'excerpt', v_ev->>'location', (v_ev->>'value_confirmed')::boolean, (v_ev->>'period_confirmed')::boolean,
    (v_ev->>'scope_confirmed')::boolean, v_ev->'content_checks',
    case when v_decision = 'marker_migrated' then nullif(current_setting('internpilot.fact_review_decided_on', true), '')::date end);
  return new;
end $$;
revoke all on function public.evidence_facts_review_log() from public, anon, authenticated;

drop trigger if exists trg_evidence_facts_review_log on public.evidence_facts;
create trigger trg_evidence_facts_review_log after update on public.evidence_facts for each row
  when (old.claim is distinct from new.claim or old.source_ref is distinct from new.source_ref
        or old.verified_by_owner is distinct from new.verified_by_owner or old.trust is distinct from new.trust
        or old.evidence_document_id is distinct from new.evidence_document_id
        or old.review_state is distinct from new.review_state or old.corroboration is distinct from new.corroboration)
  execute function public.evidence_facts_review_log();

-- ---------------------------------------------------------------------------------------------------------------
-- 4. review_fact(): the single owner entry point for review decisions
-- ---------------------------------------------------------------------------------------------------------------
-- p_decision: accept | edit | reject | leave_unverified | unverify
-- p_evidence (accept with a document; jsonb): {"excerpt": text ≥20 chars (required), "location": "p.2 ¶3" (optional),
--             "value_confirmed": bool, "period_confirmed": bool, "scope_confirmed": bool}
-- accept:  not verified; claim does not name an excluded exercise; document (if given) is the owner's uploaded evidence
--          kind AND document_compatibility(...) is not null (else refused); an excerpt is REQUIRED with any document.
--          Corroboration recorded:
--            ceiling cv_match             → 'cv_match'
--            ceiling supporting_document  → 'supporting_document'
--            ceiling independent          → 'independent' only if value_confirmed AND period_confirmed AND scope_confirmed
--                                           are all true AND excerpt_states_claim() passes value and period; if a
--                                           confirmation is false/missing → 'partial'; if the owner confirms but the
--                                           deterministic checks fail → REFUSED (the excerpt does not state this claim)
--          then verify_fact(true). No document → owner_attested, corroboration 'none'.
-- edit:    p_claim required; only for unverified facts; claim changes, source_ref does NOT
-- reject / leave_unverified: only for unverified facts; records the decision, nothing else changes
-- unverify: only for verified facts; verify_fact(false) → trust falls back to the origin class
-- Returns the id of the review row written for this call.
drop function if exists public.review_fact(uuid, text, uuid, text, text);
create or replace function public.review_fact(p_fact_id uuid, p_decision text, p_document_id uuid default null,
                                              p_claim text default null, p_note text default null, p_evidence jsonb default null) returns bigint
language plpgsql security definer set search_path = public, pg_temp as $$
declare v_owner uuid := public.require_owner(); v_row record; v_kind text; v_ceiling text; v_corr text; v_review_id bigint;
        v_claim text := nullif(trim(coalesce(p_claim, '')), ''); v_ev jsonb := coalesce(p_evidence, '{}'::jsonb);
        v_excerpt text := nullif(trim(coalesce(v_ev->>'excerpt', '')), ''); v_checks jsonb;
        v_val boolean := coalesce((v_ev->>'value_confirmed')::boolean, false);
        v_per boolean := coalesce((v_ev->>'period_confirmed')::boolean, false);
        v_sco boolean := coalesce((v_ev->>'scope_confirmed')::boolean, false);
begin
  if p_decision is null or p_decision not in ('accept','edit','reject','leave_unverified','unverify') then
    raise exception 'VALIDATION: unknown decision' using errcode = '22023';
  end if;
  select * into v_row from public.evidence_facts where id = p_fact_id and owner_id = v_owner for update;
  if not found then raise exception 'NOT_FOUND' using errcode = 'P0002'; end if;

  perform set_config('internpilot.fact_review_decision', p_decision, true);
  perform set_config('internpilot.fact_review_note', coalesce(left(p_note, 500), ''), true);
  perform set_config('internpilot.fact_review_evidence', '', true);

  if p_decision = 'accept' then
    if v_row.verified_by_owner then raise exception 'STATE_CONFLICT: fact is already verified' using errcode = '55000'; end if;
    if v_row.claim ~* '\m(betterrate|rewear|refash)\M' then
      raise exception 'VALIDATION: excluded exercise (BetterRate/REWEAR/REFASH) cannot be verified' using errcode = '22023';
    end if;
    if p_document_id is not null then
      select d.kind into v_kind from public.candidate_documents d where d.id = p_document_id and d.owner_id = v_owner and d.status = 'uploaded';
      if v_kind is null or v_kind not in ('original_cv','transcript','portfolio','eligibility_document','third_party_letter') then
        raise exception 'VALIDATION: document must be an uploaded original_cv/transcript/portfolio/eligibility_document/third_party_letter of the owner' using errcode = '22023';
      end if;
      v_ceiling := public.document_compatibility(v_row.category, v_row.claim, v_kind);
      if v_ceiling is null then
        raise exception 'VALIDATION: a % cannot corroborate a % claim; choose relevant evidence or accept with owner attestation', v_kind, v_row.category using errcode = '22023';
      end if;
      if v_excerpt is null or length(v_excerpt) < 20 or length(v_excerpt) > 2000 then
        raise exception 'VALIDATION: an excerpt (20-2000 characters) from the document that states the claim is required' using errcode = '22023';
      end if;
      v_checks := public.excerpt_states_claim(v_row.claim, v_excerpt);
      if v_ceiling = 'independent' then
        if v_val and v_per and v_sco then
          if not (v_checks->>'value')::boolean then
            raise exception 'VALIDATION: the excerpt does not contain the claim''s figure (%) — it cannot independently corroborate this claim', v_checks->>'figures' using errcode = '22023';
          end if;
          if not (v_checks->>'period')::boolean then
            raise exception 'VALIDATION: the excerpt names a different period than the claim (%) — it cannot independently corroborate this claim', v_checks->>'years' using errcode = '22023';
          end if;
          v_corr := 'independent';
        else
          v_corr := 'partial';  -- compatible document attached, contents not confirmed for value/period/scope: warning retained
        end if;
      else
        v_corr := v_ceiling;  -- cv_match / supporting_document: never independent, whatever the owner ticks
      end if;
      perform set_config('internpilot.fact_review_evidence', jsonb_build_object('excerpt', v_excerpt, 'location', left(v_ev->>'location', 120),
        'value_confirmed', v_val, 'period_confirmed', v_per, 'scope_confirmed', v_sco, 'content_checks', v_checks)::text, true);
      perform public.link_fact_document(p_fact_id, p_document_id);
    else
      v_corr := 'none';  -- owner attestation only; an earlier document link is not re-promoted without a reviewed excerpt
    end if;
    perform public.verify_fact(p_fact_id, true);
    update public.evidence_facts set review_state = 'accepted', corroboration = v_corr, last_reviewed_at = now() where id = p_fact_id;

  elsif p_decision = 'unverify' then
    if not v_row.verified_by_owner then raise exception 'STATE_CONFLICT: fact is not verified' using errcode = '55000'; end if;
    perform public.verify_fact(p_fact_id, false);
    update public.evidence_facts set review_state = 'pending', corroboration = 'none', last_reviewed_at = now() where id = p_fact_id;

  else
    if v_row.verified_by_owner then raise exception 'STATE_CONFLICT: unverify the fact before editing or rejecting it' using errcode = '55000'; end if;
    if p_decision = 'edit' then
      if v_claim is null then raise exception 'VALIDATION: claim required for edit' using errcode = '22023'; end if;
      if length(v_claim) > 1000 then raise exception 'VALIDATION: claim too long' using errcode = '22023'; end if;
      update public.evidence_facts set claim = v_claim, review_state = 'edited', last_reviewed_at = now() where id = p_fact_id;
    else
      update public.evidence_facts set review_state = case p_decision when 'reject' then 'rejected' else 'left_unverified' end,
        last_reviewed_at = now() where id = p_fact_id;
    end if;
  end if;

  select max(id) into v_review_id from public.evidence_fact_reviews where owner_id = v_owner and fact_id = p_fact_id;
  perform set_config('internpilot.fact_review_decision', '', true);
  perform set_config('internpilot.fact_review_note', '', true);
  perform set_config('internpilot.fact_review_evidence', '', true);
  perform public.log_audit(v_owner, 'owner', 'fact_reviewed', 'evidence_fact', p_fact_id,
    jsonb_build_object('decision', p_decision, 'review_id', v_review_id, 'document_id', p_document_id, 'corroboration', v_corr,
                       'excerpt_sha256', case when v_excerpt is null then null else encode(sha256(convert_to(v_excerpt, 'UTF8')), 'hex') end,
                       'claim_sha256', encode(sha256(convert_to(coalesce(v_claim, v_row.claim), 'UTF8')), 'hex')));
  return v_review_id;
end $$;
revoke all on function public.review_fact(uuid, text, uuid, text, text, jsonb) from public, anon;
grant execute on function public.review_fact(uuid, text, uuid, text, text, jsonb) to authenticated, service_role;

-- ---------------------------------------------------------------------------------------------------------------
-- 5. rollback_candidate_import(): a batch whose facts carry review rows is not rollback-able (evidence would be lost)
--    Only the refusal list grows (one `if exists` block); everything else is the 004 body verbatim.
-- ---------------------------------------------------------------------------------------------------------------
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
  if exists (select 1 from public.evidence_fact_reviews r join public.evidence_facts f on f.id = r.fact_id where f.import_batch_id = p_batch_id) then
    raise exception 'STATE_CONFLICT: batch has reviewed facts (evidence_fact_reviews); rollback refused' using errcode = '55000';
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

-- ---------------------------------------------------------------------------------------------------------------
-- 6. One-off normalisation of P3-A review markers (` || review:<decision>@<date>[:note]`) → review rows + clean source_ref
--    Idempotent: a second run finds no marker. Runs as the migration role (no JWT) → actor 'service'.
-- ---------------------------------------------------------------------------------------------------------------
do $$
declare r record; m text[]; v_state text;
begin
  for r in select id, owner_id, source_ref from public.evidence_facts where source_ref like '% || review:%' loop
    m := regexp_match(r.source_ref, '^(.*) \|\| review:(rejected|left_unverified|edited)@(\d{4}-\d{2}-\d{2})(?::(.*))?$');
    if m is null then continue; end if;  -- unrecognised marker shape: leave untouched, surfaced by the post-validation
    v_state := m[2];
    perform set_config('internpilot.fact_review_decision', 'marker_migrated', true);
    perform set_config('internpilot.fact_review_note', coalesce(m[4], ''), true);
    perform set_config('internpilot.fact_review_decided_on', m[3], true);
    update public.evidence_facts set source_ref = m[1], review_state = v_state, last_reviewed_at = (m[3])::date where id = r.id;
  end loop;
  perform set_config('internpilot.fact_review_decision', '', true);
  perform set_config('internpilot.fact_review_note', '', true);
  perform set_config('internpilot.fact_review_decided_on', '', true);
  perform set_config('internpilot.fact_review_evidence', '', true);
end $$;
