# Migration 005 — Evidence Fact Review Audit Trail — **MIGRATION 005 COMPLETE** (applied 2026-10-26 22:00 SGT)

Status: **MIGRATION 005 COMPLETE.** Applied by the owner from the Mac on 2026-10-26 at 22:00:40 SGT through `scripts/p2_hosted_validate.py --phase migrate-005 --apply` (`supabase db push --yes`, exit 0), after the final macOS evidence (`checklists/evidence/p3a_macos_final_20261026.txt`: pytest 265 passed on Homebrew PostgreSQL 16.15, typecheck, lint, vitest 56 passed, build — all five `_EXIT=0`, no skips) and a 27/27 read-only preflight. Verified independently from `checklists/evidence/p2_hosted_20261026.md` (sections at 21:58:52, 21:59:15, 22:00:40, 22:01:25, 22:01:48). Staged file `supabase/migrations/20261028000000_005_fact_review_audit.sql` SHA-256 `d10039040336ce91ca0e6cb613fc629fd4fd41f2ee32acd3f05775c99c1fcd41` — byte-identical to the approved proposal (validator check PASS; re-hashed on the Mac after apply).

## 0. Closure record
| Item | Value (from the hosted evidence file) |
|---|---|
| Hosted migration history after apply | `001_initial`, `002_p0_review`, `003_p2_scout`, `004_p3_candidate_history`, `005_fact_review_audit` — exactly 001–005 (validate-005 and breakdown sections) |
| Push | `migrate-005 --apply`: preflight 27/27 (staged file byte-identical, dry run listed exactly `20261028000000_005_fact_review_audit.sql`), target project confirmed (app_owner == OWNER_USER_ID `357b8ddf…`, 001–002 recorded), `supabase db push --yes` exit 0, second dry run pending=[]; run summary **55 passed, 0 failed** |
| Post-validation | in-run 26/26 and standalone `validate-005` at 22:01:25 **35 passed, 0 failed** (incl. connect checks) |
| P2 regression | `breakdown --expect-real 2607 --post-cleanup` at 22:01:48 **27 passed, 0 failed**: real 2607, synthetic 12, applications / packages / approvals 0, benchmark source disabled with 0 rows |
| Before (preflight 22:00:40) | jobs 2619, job_sources 6, evidence_facts 45, candidate_profiles 1, candidate_documents 0, work_items 8, agent_runs 9, audit_events 40, applications 0, application_packages 0, approvals 0, job_evaluations 0, resume_versions 0, prior_opportunities 46, prior_opportunity_events 46, import_batches 1; facts verified 0, document_backed 0, markers 0; digests claims `5c248161ea7fcec8…`, provenance_base `a1ad0e39407f7694…`, prior_opportunities `a869a5f8e31e4efe…` |
| After (post-validation) | "row counts unchanged across all 16 baseline tables — identical"; all three digests unchanged; verified/document_backed unchanged (0/0); no marker left; `marker_migrated` rows 0 == 0; no other review rows; **no fact independently corroborated**; document-backed rows needing re-review 0 |
| Confirmed prior applications | 0 (prior_opportunities digest covers submission_state; all 46 remain `unknown`) |
| Safeguards during every phase | `SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `ENABLE_REAL_JOB_FETCH=false`, `MODEL_CALLS_ENABLED=false`, `DAILY_APPLICATION_LIMIT=0` — PASS in each section |
| Transient events | two read-only attempts at 21:55:19 (preflight) and 21:57:45 (migrate dry run) failed at the pooler TCP/TLS connect step (`'NoneType' object has no attribute 'connect'`) before any check ran; the immediately following retries passed; nothing was written by them |
| Objects now on hosted | table `evidence_fact_reviews` (RLS, owner SELECT only, immutable); functions `review_fact(6 args)`, `document_compatibility`, `excerpt_states_claim` (IMMUTABLE), `evidence_facts_review_log`, `evidence_facts_review_normalise`, replaced `link_fact_document`, `rollback_candidate_import`; columns `evidence_facts.review_state / corroboration / last_reviewed_at`; `third_party_letter` in the kind CHECK |

## 1. Why
P3-A (commit `69b1152`) records Edit / Reject / Leave-unverified decisions as a ` || review:<decision>@<date>[:note]` suffix on `evidence_facts.source_ref`. The owner does not want provenance overloaded with review state, and wants every review action — including changes to claim text and verification status — recorded with previous values, actor, timestamp and fact link.

## 2. Proposed schema (additive only; no rewrites, no deletions)

### 2.1 `evidence_facts` — three defaulted columns, one normalising trigger, two CHECKs
| Column | Type | Rule |
|---|---|---|
| `review_state` | text, default `pending` | `pending \| accepted \| edited \| rejected \| left_unverified`; CHECK `(review_state='accepted') = verified_by_owner` |
| `corroboration` | text, default `none` | `none \| cv_match \| supporting_document \| independent`; CHECK `trust='document_backed' or corroboration='none'` |
| `last_reviewed_at` | timestamptz | set by `review_fact()` |

`trg_evidence_facts_review_normalise` (BEFORE UPDATE) keeps the derived columns coherent when the P1/004 functions (`verify_fact`, `link_fact_document`) update a row: verified ⇒ `accepted`, unverified ⇒ never `accepted`, non-document-backed ⇒ `corroboration='none'`. Existing rows are unaffected (defaults); rows already accepted through P3-A get `corroboration` derived from the linked document's kind before the CHECK is added. The browser role's column grants are unchanged (category / claim / source_ref only), so none of the new columns is writable from the client.

### 2.2 `evidence_fact_reviews` — append-only change log
One row per change of claim / source_ref / verification / trust / linked document / review state / corroboration, whatever the path:

`id, owner_id, fact_id, decision (accept|edit|reject|leave_unverified|unverify|direct_update|marker_migrated), actor (owner|service), prev_claim, new_claim, prev_source_ref, new_source_ref, prev_verified, new_verified, prev_trust, new_trust, prev_review_state, new_review_state, prev_corroboration, new_corroboration, prev_document_id, new_document_id, note (≤500), decided_on, created_at`

Composite FK `(owner_id, fact_id) → evidence_facts(owner_id, id)` so a row can never point at another owner's fact. `immutable_row()` trigger on UPDATE/DELETE (the cascade from a fact delete is refused too). RLS enabled; `owner_select_fact_reviews` (`owner_id = auth.uid()`); `authenticated` has SELECT only, `anon` nothing, no INSERT/UPDATE/DELETE for browser roles, sequence revoked. Rows are written only by the SECURITY DEFINER trigger `evidence_facts_review_log()` (AFTER UPDATE on `evidence_facts`, `search_path = public, pg_temp`, no EXECUTE for browser roles), which labels the row with the decision carried in a transaction-local setting by `review_fact()`; any other path is `direct_update`.

### 2.3 Two questions, two functions (rev 3)
**(a) Compatibility ceiling — `document_compatibility(category, claim, document_kind) → text` (pure, IMMUTABLE).** Says only what a document *kind* could at most establish for a claim category/scope; NULL = that kind is irrelevant and the pairing is refused.

| Document kind | Claim categories | Ceiling |
|---|---|---|
| `original_cv` (master CV) | any | `cv_match` |
| `portfolio` (owner-produced) | skill, project, achievement | `supporting_document` |
| `transcript` (university-issued) | education, certification, `[ACADEMIC]`-scoped skill/project | `independent` |
| `eligibility_document` (official) | education | `independent` |
| `third_party_letter` (employer / referee letter — new kind, PDF/DOCX, private bucket, never a receipt) | experience, achievement, project, skill | `independent` |
| anything else (transcript × achievement, portfolio × education, letter × education, tailored CV, receipt) | — | NULL → refused |

**(b) Reviewed corroboration — `review_fact(fact, 'accept', document, null, note, p_evidence jsonb)`.** With any document the owner must supply `p_evidence = {excerpt (20–2000 chars, required), location (optional), value_confirmed, period_confirmed, scope_confirmed}`. Recorded corroboration:

| Ceiling | Owner review | Deterministic checks (`excerpt_states_claim`) | Recorded |
|---|---|---|---|
| `cv_match` | excerpt | — | `cv_match` (never more, whatever is ticked) |
| `supporting_document` | excerpt | — | `supporting_document` |
| `independent` | excerpt + any of value/period/scope **not** confirmed | — | `partial` — warning retained |
| `independent` | excerpt + all three confirmed | excerpt lacks the claim's figure → **refused**; excerpt names a different year than the claim → **refused** | `independent` only when both checks pass |
| no document | — | — | `owner_attested`, corroboration `none` (an earlier document link is not re-promoted) |

`excerpt_states_claim(claim, excerpt)` (pure, IMMUTABLE): extracts the claim's figures (`$€£`-prefixed numbers, decimals, `%`; thousands separators ignored; 4-digit years treated separately) — at least one figure must appear in the excerpt; when the claim names a year and the excerpt names any year, the excerpt must contain the claim's year. A claim without figures passes the value check (the owner's confirmations and the kind rule still apply). The excerpt, location, the three confirmations and the check result are stored on the review row; the excerpt's SHA-256 goes to `audit_events`.

**Lifecycle guard.** The BEFORE UPDATE trigger on `evidence_facts` refuses any change of `corroboration` away from `none` unless the transaction-local decision set by `review_fact()` is `accept` — a superuser or service session cannot mark a claim corroborated by a direct UPDATE (`REVIEW_REQUIRED`); the browser role has no column grant at all, so forging the setting does not help it either.

**Backfill of pre-005 acceptances** (document linked via `link_fact_document`/`verify_fact`, no reviewed excerpt): `cv_match` for the master CV, `partial` for any other compatible kind, `none` for incompatible pairings — never `independent`. Post-validation lists every `partial`/`none` document-backed row for owner re-review.

### 2.4 `review_fact()` decisions
| Decision | Precondition | Effect |
|---|---|---|
| `accept` | not verified; no excluded exercise; document (if any) is the owner's uploaded evidence kind with a non-NULL ceiling; excerpt rules above | `link_fact_document` (if document) → `verify_fact(true)` → `review_state='accepted'`, `corroboration` per the table |
| `edit` | not verified; claim non-empty ≤1000 | `claim` replaced, `review_state='edited'`; **source_ref untouched** |
| `reject` / `leave_unverified` | not verified | `review_state` only |
| `unverify` | verified | `verify_fact(false)`, `review_state='pending'`, `corroboration='none'`; document link kept as history |

Every call writes `audit_events` (`fact_reviewed`: decision, review id, document id, corroboration, excerpt and claim hashes) and returns the id of the review row.

### 2.5 `rollback_candidate_import()` — one extra refusal
The 004 body verbatim plus: a batch whose facts have any `evidence_fact_reviews` row is refused (`STATE_CONFLICT: batch has reviewed facts`). Review evidence can never be deleted by a rollback.

### 2.6 One-off marker normalisation
Rows whose `source_ref` matches ` || review:(rejected|left_unverified|edited)@YYYY-MM-DD[:note]` get the suffix removed (original provenance restored), `review_state` set from the marker, and one `marker_migrated` review row (actor `service`, `decided_on` = marker date, note preserved). Idempotent; an unrecognised marker shape is left untouched and surfaced by post-validation.

## 3. Trust rules (owner requirements, rev 3)
| Level | `trust` | `corroboration` | Meaning |
|---|---|---|---|
| CV-reported claim | `cv_reported` / `self_reported` | `none` | found in a CV or the research package; nothing checked |
| Owner-attested claim | `owner_attested` | `none` | owner accepted without a document (T2) |
| Document-backed, CV match | `document_backed` | `cv_match` | the owner quoted the CV excerpt — proves the CV says so, **not** that it happened |
| Document-backed, supporting | `document_backed` | `supporting_document` | owner-produced portfolio excerpt |
| Document-backed, partial | `document_backed` | `partial` | compatible third-party document attached, but the reviewed excerpt does not confirm value/period/scope (or pre-005 acceptance) — **warning retained** |
| Independently corroborated | `document_backed` | `independent` | compatible third-party document + owner-reviewed excerpt confirming value, period and scope + deterministic figure/year checks passed |
| Document-backed, unresolved | `document_backed` | `none` | pre-005 acceptance with an incompatible document — listed for re-review |

The seven quantified achievements keep the "stronger (third-party) evidence recommended" flag unless `corroboration='independent'`: an employment-dates letter, a letter citing a different figure or period, a transcript or a CV never clears it. The web app mirrors the same decision table (`documentCompatibility`, `excerptStatesClaim`, `expectedCorroboration`) and previews the outcome before submit; until 005 is applied the action records only `cv_match` / owner attestation and refuses to approximate third-party corroboration.

## 4. Local security and integrity tests (isolated PostgreSQL 16 harness in the cloud: 20/20 pass; with the 004 proposal tests 40/40; full agents suite 261 passed + 3 cloud-environment-only; macOS run pending)
`agents/tests/db/test_p3_fact_review_audit_proposal.py` — 20 tests. Owner condition 2 is covered explicitly in `test_negative_evidence_integrity_cases`, `test_unauthorized_attempts_to_mark_corroborated_are_refused` and `test_correct_claim_specific_evidence_with_explicit_owner_review_is_independent`:

| Required case | Test outcome |
|---|---|
| Irrelevant third-party letter (employment dates only, owner ticks every box) | refused: excerpt does not contain the claim's figure |
| Wrong metric / numeric value (15% vs 25%) | refused |
| Wrong reporting period (FY2024 vs 2025) | refused |
| Employment confirmation used for a business achievement (owner does not confirm value) | recorded `partial`, warning retained |
| Letter with the right figure but different scope (owner does not confirm scope) | `partial` |
| Unrelated transcript used for a professional achievement | refused by compatibility |
| Master CV with the exact sentence, all boxes ticked | `cv_match` only |
| Excerpt missing or < 20 chars | refused |
| Unauthorized: browser role direct UPDATE, stranger via `review_fact`, anon, superuser direct UPDATE, forged transaction setting | all refused (`permission denied` / `NOT_OWNER` / `REVIEW_REQUIRED`) |
| Correct claim-specific evidence with explicit owner review (letter stating 25% in 2025, three confirmations) | `independent`; review row holds excerpt, location, confirmations, check result; audit event carries excerpt hash |

Also: additive migration, defaults, idempotent re-run with 004/P2 row counts and the facts digest unchanged; markers migrated out of `source_ref` exactly (provenance restored; decision, date, note preserved); accept/edit/reject/leave-unverified/unverify all audited; direct paths captured as `direct_update`; review rows immutable; cross-owner reads/writes denied; SECURITY DEFINER hygiene (both pure functions IMMUTABLE, no `anon` execute, single `review_fact` overload); rollback of reviewed batches refused; 005 compensating script round-trips the catalogue and refuses when rows or letters exist; `excerpt_states_claim` unit cases (separators, no-figure claims, multiple years).

Also fixed in commit `368dfbf` (regressions in the agents suite caused by 004 becoming a migration after the last authoritative run — they would fail on the Mac today): 004 proposal tests and the import-runner fixture now skip re-applying the proposal when 004 is migrated; `test_rls_isolation` expects `permission denied` for a client INSERT that names `verified_*` columns (004 column grants); `JOB_REFERENCING_TABLES` in `scripts/p2_hosted_validate.py` gains `prior_opportunities` (the FK-discovery guard had started refusing `cleanup-bench`, correctly); `phase_migrate` accepts the 004 file in the migrations directory.

## 5. Final validation record (2026-10-26, rev 3 final review)

### 5.1 Reviewed proposal identity
| File | SHA-256 |
|---|---|
| `db/proposals/005_fact_review_audit.proposed.sql` (rev 3, final) | `d10039040336ce91ca0e6cb613fc629fd4fd41f2ee32acd3f05775c99c1fcd41` |
| `db/proposals/005_rollback.proposed.sql` | `330bfac6d917f5f8fcd7ca85a326f18cf10da1ffae54fbacb72dacb2c925ba3a` |
At EXECUTE time the staged file `supabase/migrations/20261028000000_005_fact_review_audit.sql` must hash to the first value (the validator checks it).

### 5.2 Test results actually verified
| Check | Cloud Linux (PostgreSQL 16.15 harness) | macOS (authoritative, owner-run 21:30 SGT; logs inspected verbatim; summary in `checklists/evidence/p3a_macos_20261026.txt`) |
|---|---|---|
| agents `pytest` | 262 passed, 3 cloud-environment-only failures, 0 skipped | **265 passed in 20.22s**, Homebrew PostgreSQL 16.15 harness, 0 failed, 0 errors, 0 skipped — matches expectation |
| 005 proposal tests | 21/21 | included in the 265 |
| `tsc --noEmit` (web + contracts workspaces) | clean | **clean** (no diagnostics) |
| `eslint` | clean | **clean** |
| `vitest run` | 56 passed | **9 files, 56 passed**, none skipped (`p3a.test.ts` 26) |
| `next build` | compiled | **compiled successfully**, 20/20 pages, `/history`, `/profile/review` routes present |
| process exit codes | 0 | **not captured by the logs** — requested from the owner (one-liner in the evidence file); not assumed |

### 5.3 Isolated migration rehearsal (cloud harness, `test_isolated_rehearsal_preserves_p2_and_004_data_and_validator_phases_pass`)
Synthetic P2 + 004 state: 1 fixture source, 5 jobs, 46 prior opportunities + 46 `imported` events in one batch, 4 facts (two carrying legacy ` || review:` markers), 4 documents, audit rows. Every P2/004 table digested (full row text; `evidence_facts` with markers stripped), then: `preflight-005` run (0 failed checks; digests unchanged — it is read-only) → 005 applied → `post_validate_005` run (0 failed of 26 checks) → all digests identical to pre-005; the two marker rows restored to `pkg:row2` / `pkg:row4`; exactly 2 `marker_migrated` review rows; second application idempotent (no new rows, digests unchanged). The 004 harness test file (20 tests) also still passes with 005 applied.

### 5.4 Conservativeness review of every path that can set `corroboration`
| Path | What it can set | Verdict |
|---|---|---|
| backfill (migration, once) | `cv_match` / `partial` / `none` — never `independent` | conservative |
| `evidence_facts_review_normalise` (BEFORE UPDATE) | only lowers to `none`; refuses any other change not inside `review_fact()` accept (`REVIEW_REQUIRED`) | conservative |
| `review_fact('accept')` with document | per decision table: ceiling caps the result; `independent` needs excerpt + 3 confirmations + figure/year checks; `partial` otherwise; irrelevant kind refused | conservative |
| `review_fact('accept')` without document | `none` (owner_attested); an earlier link is not re-promoted | conservative |
| `review_fact('unverify')` | `none` | conservative |
| browser role | no column grant; forged setting ineffective | blocked |
| web action before 005 | records only `cv_match` / owner attestation; refuses to approximate third-party corroboration | conservative |
Compatibility (`document_compatibility`) is strictly a ceiling and never writes anything.

### 5.5 Semantic limitation (stated explicitly)
A matching excerpt and the owner's three confirmations support an **evidence-review decision**; they do not independently establish the **truth** of a business claim. The deterministic figure and year matching only prevents obviously mismatched evidence from being recorded as corroboration; it cannot verify units (25% of what), scope (which team, product or market), attribution (the candidate's own contribution versus the team's), or the authenticity and authority of the document itself. `corroboration = 'independent'` therefore means "the owner reviewed a relevant third-party document whose quoted excerpt is consistent with the claim's figure, period and scope", nothing stronger, and downstream uses (P3 matching, P4 tailored CVs) must present it that way.

### 5.6 Hosted read-only preflight (owner-run 2026-10-26 21:21 SGT, `checklists/evidence/p2_hosted_20261026.md`)
**25 passed, 0 failed, nothing changed.** Verified from the evidence file: Session Pooler DSN and project ref match `SUPABASE_URL`; `SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `ENABLE_REAL_JOB_FETCH=false`, `MODEL_CALLS_ENABLED=false`, `DAILY_APPLICATION_LIMIT=0`; hosted PostgreSQL 17.11; exactly one `app_owner` row equal to `OWNER_USER_ID` (`357b8ddf…`) and a real auth user; migration history exactly 001–004; no 005 objects; proposal SHA-256 `d10039040336ce91ca0e6cb613fc629fd4fd41f2ee32acd3f05775c99c1fcd41` (identical to §5.1); 005 additive; migrations dir 001–004 only (005 not staged); all tables RLS; every SECURITY DEFINER function pins `search_path`; no RLS policy admits `anon`; `authenticated` UPDATE limited to category/claim/source_ref; no queued/leased work, no worker session, no live source. Note: no linked `supabase/.temp/project-ref` file exists, so the DSN ref is the only project identity — compare its 8-char prefix with the dashboard before EXECUTE.

Baseline (owner-scoped): jobs 2619, job_sources 6, evidence_facts 45, candidate_profiles 1, candidate_documents 0, work_items 8, agent_runs 9, audit_events 40, applications/packages/approvals/evaluations/resume_versions 0, prior_opportunities 46, prior_opportunity_events 46, import_batches 1. Facts: 45, verified 0, document_backed 0, **markers 0**. Digests: claims `5c248161ea7fcec8…`, provenance_base `a1ad0e39407f7694…`, prior_opportunities `a869a5f8e31e4efe…`. Because no fact has been reviewed yet, every data-side step of 005 is a no-op on hosted today: the migration will add columns with defaults, replace functions and widen one CHECK, and write **zero** review rows.

### 5.7 What must stay unchanged vs. what 005 is permitted to change
| Invariant (post-validation check) | Hosted expectation |
|---|---|
| 16 owner-scoped row counts, incl. `audit_events` (005 writes no audit rows) | identical to the preflight line |
| digest `claims` = id, claim, verified, trust, evidence_document_id of every fact | identical |
| digest `provenance_base` = id + `source_ref` with any ` \|\| review:` marker stripped | identical (markers=0 → `source_ref` byte-identical) |
| digest `prior_opportunities` = id + three states + canonical key | identical |
| verified / document_backed counts | 0 / 0 |
| facts with `corroboration='independent'` | 0 |
| markers left in `source_ref` | 0 |
| Permitted transformation | Captured by |
| new columns `review_state='pending'`, `corroboration='none'`, `last_reviewed_at=null` on all 45 facts | column-existence check; digest excludes them |
| `source_ref` marker → review row + restored provenance | `marker_migrated` rows == preflight markers (0) and provenance digest |
| `review_state='accepted'` / corroboration backfill for already-verified rows | verified/document_backed counts unchanged (0) and `independent`=0 |
| `evidence_fact_reviews` rows | only `marker_migrated` (expected 0), no other decision |
| `candidate_documents` kind CHECK gains `third_party_letter` | constraint-definition check |
| functions replaced (`link_fact_document`, `rollback_candidate_import`) and added | object/overload/IMMUTABLE/search_path/privilege checks |
Not digested (counts only): row contents of jobs, documents, audit events — 005 contains no statement that touches them, and the additivity check proves no DDL deletes or rewrites outside function bodies.

## 6. Deployment procedure (only after "EXECUTE MIGRATION 005")
All commands run by the owner on the Mac in `~/code/internpilot-ai`, Terminal, with the hosted pooler DSN in the environment exactly as for Migration 004. Every phase appends to `checklists/evidence/p2_hosted_<date>.md` with secrets masked.
```
# 0. preconditions (nothing hosted touched)
git status --short            # clean except .p3_sync.tgz (delete it)
git log --oneline -1          # the rev 3 final commit
cd agents && pytest 2>&1 | tee ../checklists/evidence/p3a_macos_$(date +%Y%m%d).txt; echo "PYTEST_EXIT=${PIPESTATUS[0]}"   # expect 265 passed, exit 0
cd ../apps/web && { npx tsc --noEmit && echo TSC_OK; npx eslint . && echo ESLINT_OK; npx vitest run; npm run build; } 2>&1 | tee -a ../../checklists/evidence/p3a_macos_$(date +%Y%m%d).txt
cd ../..

# 1. read-only hosted preflight (no writes): target project, history 001-004, owner identity, privileges, 16-table counts, facts breakdown, digests
python3 scripts/p2_hosted_validate.py --phase preflight-005
#    expect: every check PASS; "no 005 objects present yet"; marker count printed; "preflight complete: READ-ONLY, nothing changed."

# 2. stage the migration file byte-identical to the reviewed proposal
cp db/proposals/005_fact_review_audit.proposed.sql supabase/migrations/20261028000000_005_fact_review_audit.sql
shasum -a 256 supabase/migrations/20261028000000_005_fact_review_audit.sql   # must print d10039040336ce91ca0e6cb613fc629fd4fd41f2ee32acd3f05775c99c1fcd41
python3 scripts/p2_hosted_validate.py --phase migrate-005             # DRY RUN: re-runs preflight, `supabase db push --dry-run` must list exactly the 005 file
git add supabase/migrations/20261028000000_005_fact_review_audit.sql && git commit -m "Migration 005: stage reviewed proposal verbatim (sha d1003904…)"

# 3. apply (the one write) — only after you have typed EXECUTE MIGRATION 005 in the chat
python3 scripts/p2_hosted_validate.py --phase migrate-005 --apply
#    does: preflight → confirm target project (app_owner == OWNER_USER_ID, 001-002 recorded, project ref) → `supabase db push --yes`
#          → second dry run (nothing pending) → post-validation (below) in one run

# 4. post-validation (re-runnable, read-only; compares against the preflight snapshot in today's evidence file)
python3 scripts/p2_hosted_validate.py --phase validate-005
```
Post-validation asserts (26 checks): 005 recorded; `evidence_fact_reviews` + the 7 functions exist; `review_fact` has exactly one 6-argument overload and the rev-2 names are absent; new `evidence_facts` columns and the evidence columns on the review table; both rule functions IMMUTABLE; all tables RLS; every SECURITY DEFINER function pins `search_path`; `anon` has nothing and `authenticated` SELECT-only on the review table; `authenticated` UPDATE still limited to category/claim/source_ref; trigger functions not executable by browser roles; `third_party_letter` in the kind CHECK; **zero markers left in `source_ref`**; **zero facts `independent`**; only `marker_migrated` review rows, equal in number to the preflight marker count; **16-table owner-scoped counts identical**; digests of claims/verification/trust/documents, of provenance (markers stripped) and of `prior_opportunities` identical; verified / document_backed counts unchanged. It also prints how many document-backed rows now need owner re-review through `review_fact()`.

Failure handling: a failed preflight or dry-run check → do not apply, report. A failed push → run `--phase validate-005`; if 005 is not recorded nothing changed; if partially applied (Supabase runs the file in one transaction, so this is not expected), stop and report before any rollback. Rollback (`db/proposals/005_rollback.proposed.sql`) refuses while review rows or letters exist; it is a last resort applied only on a separate instruction.

## 7. After apply (separate commit, separate approval)
Web switch-over: `reviewFact` → `rpc('review_fact', …, p_evidence)`; review history from `evidence_fact_reviews`; corroboration from the column; `third_party_letter` upload kind; markers retired. Then the owner re-reviews any `partial`/`none` document-backed rows listed by post-validation.

## 8. Readiness decision (2026-10-26, final)
**READY FOR EXECUTE MIGRATION 005.** Authoritative macOS results inspected: pytest 265 passed on the Homebrew PostgreSQL 16.15 harness with no failures or skips; typecheck and lint clean; vitest 56/56; production build compiled with all routes — every value equals the expected one. Hosted read-only preflight 25/25 with the baseline recorded (§5.6); proposal SHA-256 unchanged (§5.1); migration history, owner identity, security invariants and safeguards verified; rehearsal proves P2/004 data byte-identical (§5.3); every permitted transformation has a post-validation check (§5.7). One formality remains open and is not assumed: the five process exit codes were not captured by the logs — the owner is asked to append the one-liner's output (`PYTEST_EXIT`, `TSC_EXIT`, `LINT_EXIT`, `VITEST_EXIT`, `BUILD_EXIT`, all expected 0) to the evidence file; a non-zero value reverts this status. Nothing is staged or applied until the owner's explicit "EXECUTE MIGRATION 005"; the procedure is §6.
