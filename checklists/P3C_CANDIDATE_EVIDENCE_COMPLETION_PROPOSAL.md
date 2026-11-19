# P3-C Candidate Evidence Completion — Proposal (for owner approval; NOT implemented)

Status: **C1–C4 LOCALLY VALIDATED on macOS (`f522460`, owner-approved 2026-10-31); C5 NOT AUTHORISED — owner-reviewed plan in §10.** Results, storage contract and corrections are in §9. Prepared after P3-B FINAL PASS (owner decision 2026-10-31; `P3B_FINAL_EXPLANATION_REVIEW_20261030.md` §13).

Nothing in this document has been built or run:

- no hosted queries;
- no profile, fact or history changes;
- no migration;
- no persisted evaluations;
- no models, job fetching or Matching Engine.

Every hosted write described below is an **owner action in the existing app**, each under its own authorisation.

## 1. Goal and principle

**Goal.** Help the owner complete the candidate-side evidence that P3-B gates G1–G4 need: E1/E2 (work authorisation), E3/E4 (university internship eligibility and the academic duration rule), E5 (availability) and E8 (graduation timing). For every step, show which gate it can resolve and which it cannot.

**Owner-led.** The system lists what is missing, explains why, records what the owner states and the evidence type the owner selects, and re-explains the gates. It **never**:

- verifies a document;
- interprets immigration or university rules;
- infers a status from enrolment, nationality, location or history;
- contacts MOM, university or employers;
- upgrades an item on its own.

An attestation stays *owner-attested*. Only `document` or `official_source` evidence makes a checklist item *confirmed*, which is P3-B's existing tier rule.

## 2. Current state (from the P3-B re-review, profile version 4)

| Gate | Needs (P3-B rule) | Current input | Side |
|---|---|---|---|
| G1 Work authorisation | `work_auth_status = owner_confirmed` (with attestation) **and** E1 and E2 confirmed by document or official source; any posting statement on residency or sponsorship then needs a job-specific owner check | status `unknown`; E1/E2 `needs_review/none` | candidate |
| G2 School internship eligibility | `school_eligibility_status = owner_confirmed` **and** E3/E4 confirmed by document or official source **and** an allowed duration rule recorded on E4 **and** the posting's stated duration inside it | status `unknown`; E3/E4 `needs_review/none`; E4 rule not recorded; posting duration not stated in all 4 jobs | candidate + job |
| G3 Enrolment / graduation timing | E8 `owner_confirmed` (attestation suffices) **and** the posting's stated end month before graduation | E8 attested, July 2027 *anticipated*; posting end not stated in all 4 jobs | job |
| G4 Availability window | `availability_start/end` set **and** the posting's stated window inside it | dates not set; E5 `needs_review`; posting window not stated in all 4 jobs | candidate + job |
| G9 Posting-specific requirements | owner check of each stated requirement (degree field, cohort, …) | unknown on all 4 (degree field ×3, graduation cohort ×1) | job (owner check) |

**Expected effect, stated honestly (corrected 2026-10-31, §9.1).** Completing E1/E2 is **necessary, not sufficient**. G1 can pass only when **all** of the following hold: the work-authorisation hard status is owner_confirmed with attestation; E1 **and** E2 are owner-confirmed with a **referenced** document or official source (an attestation, an unreferenced document/source claim, or a reference the owner has not confirmed never counts); and the posting states no work-authorisation restriction (otherwise a job-specific owner check is needed). The system never checks that the source supports the claim — the owner's confirmation is the act. Completing E3/E4 (with an official academic rule) and the availability dates moves G2/G4 from candidate-side "unknown" to job-side "not specified by the posting". For the four reviewed jobs eligibility would **still be `needs_review`**, because their postings state no duration, window or end date and because G9 needs a per-job owner check. For postings that do state these, G2/G3/G4 could pass. P3-C makes the remaining gaps *job-side and specific*; it does not promise `eligible`.

## 3. Evidence actions and the gates each can resolve

| # | Action (owner) | Evidence type that counts | Gate effect | What it cannot do |
|---|---|---|---|---|
| A1 | **E1:** record the residency / pass basis for working in Singapore (pass or exemption *type only*) | document (pass or letter, kept off-platform or uploaded at the owner's choice) or official source (a MOM page reference) | G1: one of three conditions | Interpret whether the pass allows this internship — that is E2/E3 |
| A2 | **E2:** record pass validity end date and whether it allows a full-time internship over the target window | document or official source | G1: second condition. Also exposes a validity end before the internship ends | Decide legality; the owner records what the source says |
| A3 | **Hard status:** set `work_auth_status = owner_confirmed` with the attestation text (existing `set_profile_eligibility` path) | attestation (required by the existing RPC) | G1: third condition. Only with A1 **and** A2 owner-confirmed with referenced documents / official sources can G1 pass — and only for a posting without a work-authorisation restriction | Confirm E1/E2 (the status is an attestation); satisfy a posting-specific restriction (stays a G1/G9 owner check) |
| A4 | **E3:** record whether a full-time 6-month internship is permitted (MOM/university basis) | official source (university policy page, MOM page) or document (programme office letter) | G2: one condition | — |
| A5 | **E4:** record university approval / credit-bearing registration **and the allowed internship duration (min/max weeks) and window** | official source or document; the rule must come from that source, not from career-brief preferences | G2: two conditions (E4 confirmed + duration rule) | **Gap:** the current checklist form cannot store the duration rule (see §5 C2) |
| A6 | **Hard status:** set `school_eligibility_status = owner_confirmed` with attestation | attestation | G2: final candidate condition → G2 then depends only on the posting's stated duration | Make an unstated posting duration known |
| A7 | **E5 + availability:** set `availability_start/end` (and hours per week in E5) | attestation suffices for the dates (they are the owner's own plan); E5 status recorded alongside | G4: candidate condition → G4 then depends only on the posting's window. Also feeds the preference sub-score when a posting states a start | Make an unstated posting window known |
| A8 *(optional)* | **E8:** upgrade from attestation to the enrolment letter or transcript (document) and record the expected graduation month in a structured field | document | G3 is already candidate-complete. The upgrade changes G9 cohort comparisons from "anticipated — not university-confirmed" to "documented" | Turn a cohort condition into a pass (G9 cohort checks always stay owner decisions) |

Each action's "what this unlocks" text would be shown next to the checklist item (§5 C3), generated from the same gate rules as the evaluation so the two cannot drift.

## 4. Workflow (owner-led)

1. **Plan (read-only, local).** A report lists, per gate, the missing items, the evidence type each needs and the expected effect (§3). It runs on a profile snapshot. Hosted use would be a separately authorised read-only run; a local fixture demo comes first.
2. **Gather (off-platform, owner).** The owner identifies the official sources (MOM, university) and documents. P3-C gives a checklist of *what to look for* (validity date, full-time permission, credit-bearing rule, allowed duration and window). It **does not** state what the rules are.
3. **Record (owner, in the existing app).** One save per item group (E1/E2+status; E3/E4+status; E5+dates; E8). Each save creates a new profile version with an audit event (the existing merged path; `career_brief` keys preserved). Privacy: status, evidence type, source reference, date and an optional ≤ 300-char note. **No document numbers.** Uploading documents is optional and the owner's choice.
4. **Re-explain (local / authorised read-only).** Re-evaluate the same reviewed jobs to show how each gate moved (candidate → job side, or pass). Nothing is persisted.
5. **Review.** The owner accepts or corrects. Any item can be returned to `needs_review`. Nothing is auto-confirmed or auto-expired; a validity date in the past is flagged, not acted on.

## 5. Proposed implementation scope (each part needs approval)

| Part | Change | Hosted impact |
|---|---|---|
| C1 Evidence plan | Pure engine function `evidence_plan(profile)` plus a local CLI: per gate the missing conditions, the item that closes each, the evidence type that counts, and the "cannot resolve" notes. Deterministic, tested, no claim text or notes in output | none |
| C2 Structured E4/E8 fields | Web checklist schema and form: E4 `allowed_min_weeks` / `allowed_max_weeks` (and optional window months); E8 `expected_graduation` (YYYY-MM). The engine already reads these (`ChecklistItem`). Validation: a rule is only accepted with `document` / `official_source` evidence on E4 | none at build time. Values stored in `career_brief.eligibility_checklist` (jsonb) via the existing merged save — **no migration expected** (to be confirmed in design review) |
| C3 "What this unlocks" hints | Read-only text per checklist item from C1, in the Profile ▸ E1–E11 panel | none |
| C4 Regression safety | Tests that a checklist save keeps every other `career_brief` key (Observation E / overwrite path) and that statuses never auto-upgrade; vitest for the form; engine tests for each gate transition | none |
| C5 Owner saves | Owner records evidence in the app (§4 step 3) | **owner hosted writes**, separately authorised, one item group at a time, with before/after inspection |

**Out of scope for P3-C:**

- document OCR or verification;
- model calls;
- contacting MOM, university or employers;
- profile recovery (still deferred);
- G9 per-job owner checks (a natural P3-D: recording "owner checked requirement X of job Y" needs a per-job store, i.e. a design decision and probably a migration);
- R-1/R-2 (P3-B backlog);
- hosted deployment.

## 6. Acceptance criteria (proposed)

- **Engine gate transitions (synthetic fixtures):**
  - A1+A2+A3 → G1 pass when the posting has no restriction, and unknown with a job-specific action when it has one.
  - A4–A6 with a rule → G2 pass / fail / unknown exactly by the stated-duration rules.
  - A7 → G4 pass / fail / partial.
  - Attestation alone never confirms E1–E4.
- **Evidence plan:** C1 output matches the gate rules (one source of truth); no private text; deterministic.
- **Form validation:** C2 rejects a duration rule without document or official-source evidence; existing checklist data loads unchanged.
- **No silent loss:** C4 shows no `career_brief` key loss across saves.
- **Validation runs:** full suite plus vitest locally, then on macOS.
- **Before any owner save:** inspection commands and before/after evidence (profile version +1, one audit event per save, nothing else changed).

## 7. Decisions needed from the owner

1. Approve P3-C scope C1–C4 (local build), with C5 left to later per-save authorisations?
2. Documents: record evidence type and source only (recommended for privacy), or also upload documents to the existing document store?
3. E4 rule format: weeks (engine's current unit) or months converted to weeks?
4. Availability: hours per week in E5 note only, or a structured field?
5. Should G9 per-job owner checks be planned next as P3-D?

## 8. Unchanged

- **Safeguards:** `SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `DAILY_APPLICATION_LIMIT=0`, `MODEL_CALLS_ENABLED=false`, `ENABLE_REAL_JOB_FETCH=false`.
- **Open items:** Deviation A open; Deviation D owner intent pending; profile recovery deferred; Flow 6b blocked; P3-B backlog R-1/R-2 and disclosed limitations.

## 9. Implementation results — C1–C4 (local only, 2026-10-31)

### 9.1 Correction and trust boundaries (owner's consistency requirement)
- **G1 statement corrected** (§2, §3 A3): completing or attesting E1/E2 never makes G1 pass. All P3-B conditions are still required.
- **Tightened, never loosened** (`tiers.item_tier`): an item counts as *confirmed* only when it is `owner_confirmed` **and** carries a **reference**, meaning a linked upload or a recorded source for a document, or a recorded source for an official source.
  - An unreferenced document or official-source claim is now *owner-attested*. Before, it was confirmed.
  - A reference on an item the owner has not confirmed is *documented*, and counts for nothing.
  - Owner attestation stays owner-attested.
  - Hosted data is unaffected: no hosted item uses document or official-source evidence today, and the app already required a source for official-source evidence.
- **E8 provenance** (`gates._anticipated`): the graduation month stays **anticipated** unless all three hold: provenance is recorded as `university_confirmed`, the item is confirmed with a referenced document or source, and no note says anticipated or "subject to".
- **E4 rule:** used only on a confirmed E4. An invalid rule (min > max, a value ≤ 0, more than 104 weeks, unknown unit) is ignored entirely.
- **Imported context** (`reported_context`) never satisfies a gate, is never shown in plan text, and is covered by a test.
- **Job-specific restrictions** stay independent: a G1 posting restriction remains *unknown*, even with complete candidate evidence.

### 9.2 Storage contract (C2): no migration
- **Where the data lives:** `candidate_profiles.career_brief` is `jsonb not null default '{}'`.
- **Database checks:** `create_profile_version()` only checks that the value is a JSON object of at most 64 KB. No migration (001–006) constrains `eligibility_checklist` keys.
- **New optional keys** live in `career_brief.eligibility_checklist.<E…>`:
  - **E4:** `rule_source_unit` (weeks | months), `rule_source_min`, `rule_source_max`, `rule_wording` (≤ 200; stored, never read by the engine or printed), and `allowed_min_weeks` / `allowed_max_weeks` (normalised from the source values; months use 52/12 weeks, the same as the posting parser).
  - **E5:** `hours_per_week` (optional integer 1–60, owner-reported, context only).
  - **E8:** `expected_graduation` (YYYY-MM) and `graduation_provenance` (anticipated | university_confirmed).
- **Compatibility:**
  - Versions saved earlier load unchanged; the new keys are absent.
  - A legacy E4 rule in weeks is pre-filled in the form, so a re-save keeps it.
  - Unused new keys are not written, so existing shapes stay identical.
  - Profile versions stay immutable: each save still creates a new version through the existing merged path, keeping every other `career_brief` key.
  - Item-specific keys are rejected on other items.
- **Single mapping:** stored JSON → `ChecklistItem` now goes through `internpilot/eligibility/checklist.py` for the dry-run CLI, the read-only adapter and the plan. Notes are still kept only for E8, and rule wording is never loaded.

### 9.3 What was built
| Part | Files |
|---|---|
| C1 evidence plan (`evidence_plan-1.0`) | `agents/src/internpilot/eligibility/evidence_plan.py`, `scripts/p3c_evidence_plan.py` (local fixture JSON only; `--summary`, `--guidance`) |
| C2 structured fields | `agents/src/internpilot/eligibility/{checklist,types,tiers,gates}.py`; `apps/web/src/lib/validation/profile.ts`; `apps/web/src/lib/profile/evidence.ts`; `apps/web/src/app/(app)/profile/actions.ts` (uses the pure `buildChecklistFromForm`) |
| C3 guidance | `apps/web/src/lib/profile/evidence-guidance.json`, generated by the engine (`--guidance`) and checked byte-for-byte by a Python test; shown in `eligibility-checklist-form.tsx` as the evidence state, "could help clarify" and "cannot establish", plus the disclaimer. Option labels: "owner_confirmed (reviewed by you)", "document (linked upload or reference)" |
| C4 tests | `agents/tests/eligibility/test_p3c_evidence.py` (31), `apps/web/tests/p3c.test.ts` (12; an earlier note said 14 — the run shows 12) |
| Version | engine `p3b-0.5.0` (provenance and reference rules); evaluation contract **1.3 unchanged** (no new fields or enums; G4 gains an input line "hours per week (E5, owner-reported, context only)") |

**C1 behaviour:**

- **Candidate-side conditions** are listed for G1–G4 with a met/unmet flag and a state (missing, documented, owner-attested, confirmed, not_applicable, or owner-reported for dates and month).
- **Job-side conditions** are listed separately as `job_specific_unknown`, plus per-job job-side gaps when evaluations are supplied.
- **Ranked actions** come first if they would complete a gate's candidate side, then by the number of open (job, gate) conditions they address, then by fewest remaining conditions.
- **Every action** says "necessary, not sufficient … never a guaranteed pass".
- **Safety:** deterministic with a SHA-256 digest, and no notes, source text, rule wording or claim text.
- **Exhaustive check:** for 164 synthetic profiles, "candidate side complete" holds exactly when the P3-B gate passes for a posting that states everything and restricts nothing.

### 9.4 Local validation — cloud workspace, then authoritative macOS (§9.6)
- **Python:** 482 collected → 479 passed, 3 known cloud-only failures (test_adapters ×2, network guard). That is +31 tests. Ruff is clean on all touched files; `mypy --strict` is clean (12 engine files).
- **Web:** vitest 76 passed across 10 files (including `p3c.test.ts`); `tsc --noEmit` exit 0; eslint exit 0; `next build` succeeded.

**Synthetic current-state demo:** the four-job fixtures mirror the hosted profile's structure; no real data is used.

- **G3:** candidate side complete (E8 attested, 2027-07 anticipated).
- **G1, G2 and G4:** candidate side incomplete.
- **Ranked actions:**
  1. availability dates (would complete G4's candidate side);
  2. E1;
  3. E2;
  4. work-authorisation status;
  5. E3;
  6. E4;
  7. E4 rule;
  8. school-eligibility status.
- **Job-side:** 8 job-side unknowns across the four jobs.

### 9.5 Limitations
- **Owner judgement:** the system cannot tell whether a referenced source actually supports the owner's claim; the owner's confirmation is the act.
- **E4 rule format:** a single min/max range. Window months, and rules with several conditions, can only go in the wording field and are not evaluated.
- **E5 hours** are not compared with a posting's weekly commitment (G9 family `duration_or_commitment`; this is P3-D).
- **Mirrored logic:** TypeScript `itemState` and `weeksFrom` mirror the engine. The state vectors are tested against the engine. The unit conversion is tested with the same values on both sides, but there is no shared executable.
- **C5 not executed:** no real profile was saved and no hosted adapter or plan was run.

### 9.6 Authoritative macOS validation (owner-run, 2026-10-31)
Evidence: `evidence/p3c_macos_20261031.txt` (96 lines, commit `f522460`; working tree clean apart from the evidence file and known scratch files).

| Check | Captured result |
|---|---|
| Ruff (touched files) | `All checks passed!` — RUFF_EXIT=0 |
| mypy `--strict` (engine) | `Success: no issues found in 12 source files` — MYPY_EXIT=0 |
| pytest (full `agents/tests`) | 482 progress dots, 0 F/E/s. The run prints no summary line, so the count comes from the dots: 451 + 31 new. PYTEST_EXIT=0 |
| vitest | 10 files, **76 passed**; `p3c.test.ts` = 12. VITEST_EXIT=0 |
| TypeScript `tsc --noEmit` | TSC_EXIT=0 |
| ESLint | LINT_EXIT=0 |
| `next build` | compiled successfully, 20 static pages generated. BUILD_EXIT=0 |
| Pipeline | PIPELINE_EXIT=0 |
| Sanitisation | 0 URLs, 0 unmasked home paths, 0 key/secret/token/password strings |

**C1–C4: LOCALLY VALIDATED.**

**Compatibility and migrations.**

- **No migration.** `career_brief` is jsonb; `create_profile_version()` checks only that it is an object of ≤ 64 KB; no migration constrains checklist keys.
- **Existing versions 1–4 still load.** They contain only pre-P3-C keys: E8 is attested with a note and the other items are needs_review. They load unchanged through the shared mapping (`checklist_from_stored`, tested on a legacy shape) and through the web schema, where the new keys are optional.
- **Evaluation outcome unchanged.** No hosted item uses document or official-source evidence, so the tightened reference rule changes nothing for them. E8 is anticipated under both the old and new rules.

## 10. C5 — owner-reviewed save plan (PROPOSAL; NOT AUTHORISED)

### 10.1 Write contract, reconciled with Flow 5
One press of **"Save checklist and statuses"** (`saveEligibilityChecklist`) does the following, in order:

0. **Validates everything first, with no writes.** The whole E1–E11 checklist (strict schema, item-specific keys, rule bounds, provenance rules) and the hard statuses (attestation required whenever either status is `owner_confirmed`). Any validation error means **zero writes**.
1. **W1 `create_profile_version(merged career_brief)`.**
   - INSERTs version N+1.
   - Its `career_brief` is the previous brief, with every other key kept, plus the **whole** checklist rebuilt from the form.
   - Its hard statuses and availability are **copied** from version N.
   - Audit event 1: `profile_version_created {profile_version}`.
2. **W2 `set_profile_eligibility(statuses, availability, attestation)`.**
   - UPDATEs the hard statuses, availability and `reviewed_at` **on version N+1** (the latest row).
   - Audit event 2: `profile_eligibility_set`. Its payload includes the attestation text when attested.

**Net effect per save: +1 `candidate_profiles` row, +2 `audit_events`, nothing else.** This matches Flow 5 (Deviation D): two E8 submissions produced versions 3 and 4 and audit events #97–#100, with profiles 2 → 4 and audit 59 → 63. One save is therefore **one version and two audit events, not one**. The earlier P3-C wording "one audit event per save" is superseded.

**Precise immutability.**

- A version's `career_brief` never changes after insert, and earlier versions are never touched.
- The newly created row's hard-status and availability columns are set by W2 straight after W1. That is the only in-place update, and it only ever targets the latest row.

**Not atomic.** W1 and W2 are separate calls. If W1 succeeds and W2 fails (expired session, network or server error), the result is **+1 version, +1 audit event**. The new version then carries the new checklist but the **previous** statuses and availability.

**No rollback exists.** There is no delete or revert path (direct writes are revoked). Recovery is always a **forward correction**: one new save, under a new owner approval, restoring the intended values (+1 version, +2 audits). Rows and audit events are never deleted or edited.

**Every save resubmits everything.**

- It rewrites the whole checklist and resubmits both hard statuses and availability from the form's current values.
- Once any hard status is `owner_confirmed`, **every later save needs the attestation again**, and it is logged again in the audit payload.
- Attestation text, notes and source references must contain **no personal identifiers** (no pass, FIN, student or document numbers).

**Single submit.** Press Save once and wait for the result message (lesson from Deviation D).

### 10.2 Prerequisite C5-0 — read-only inspector update — **IMPLEMENTED AND VALIDATED LOCALLY (owner GO 2026-10-31; see §10.5)**
`scripts/p3_profile_history.py` was written before D7. It prints the E8 note in full and prints audit metadata as-is, which would include attestation text.

The proposed local change, with tests and no hosted runs:

- **Read-only session:** set and assert `default_transaction_read_only`.
- **Shared mapping:** print states through `checklist_from_stored` / `item_state`, including the E4 rule (weeks, unit), E5 hours and E8 month and provenance.
- **Presence only** for notes, sources and the rule wording.
- **Redaction:** `attestation_text` is redacted in audit metadata.
- **Version diff:** latest vs previous, covering non-free-text checklist fields, hard columns and the top-level `career_brief` key list.
- **Counts:** owner-scoped counts for `candidate_profiles` and `audit_events`.

Each group below needs C5-0 for its before/after checks.

### 10.3 Common procedure for every save group
**Before** (read-only, owner-run):

- `p2_hosted_validate.py --phase preflight-006`: expect 24 passed and the 3 known failures. Record `candidate_profiles` (currently 4), `audit_events` (currently 63), review rows (23) and both digest prefixes.
- The updated inspector: record latest version N, item states, hard statuses and availability.

**Save:** one press, in the signed-in app, with only that group's fields changed.

**After** (read-only):

- **Preflight:** identical to before except `candidate_profiles +1` and `audit_events +2`. Review rows, facts, opportunities, jobs, digests and every other count are unchanged.
- **Inspector:**
  - the latest version is N+1;
  - the diff against N shows only the intended items and fields, plus the expected hard columns;
  - every other `career_brief` key is present and unchanged;
  - the two newest audit events are `profile_version_created` and `profile_eligibility_set` for N+1, with no other event types.

**Stop rules:**

| Observed | Meaning | Response |
|---|---|---|
| An error message and the counts unchanged | Validation refusal, no write | Fix the inputs; resubmit only under the same approval |
| +1 version, +1 audit | W1-only partial write | **Stop**, don't resubmit, report; a corrective save needs a new approval |
| Any other delta, or a diff outside the intended fields | Unexpected change | **Stop** and report; nothing is retried |

**Re-explanation:** gate effects on real jobs are shown only through a separately authorised read-only re-review. Otherwise they are demonstrated locally on synthetic copies.

### 10.4 Save groups, in the owner's priority order (each needs its own GO; one save per GO)
| | G-1 E5 availability | G-2 E3/E4 university eligibility | G-3 E1/E2 work authorisation | G-4 E8 graduation (optional) |
|---|---|---|---|---|
| **Prerequisites (owner, off-platform)** | Your own availability start and end dates; optional hours per week | The official university (and MOM if relevant) source reference(s) for E3 (full-time permission, length) and for E4 (registration / credit-bearing, plus the allowed duration as stated, with its unit) | Pass or exemption **type** only; the validity end date; official source reference(s) or an owner-held document described without numbers | A university document stating the expected graduation (enrolment letter, transcript or registrar confirmation) |
| **Fields changed** | Hard section: availability start/end. E5: status `owner_confirmed`, evidence `owner_attestation`, confirmed_on, hours_per_week (optional) | E3 and E4: status, evidence (`official_source` or `document` **with reference**), confirmed_on, source; E4 rule unit/min/max (optional wording). Optionally `school_eligibility_status = owner_confirmed` with attestation (or a separate later save) | E1 and E2: status, evidence **with reference**, confirmed_on, source. Optionally `work_auth_status = owner_confirmed` with attestation | E8: evidence `document` **with reference**, expected_graduation `YYYY-MM`, provenance `university_confirmed` only if the document states it; note wording updated so it doesn't say "anticipated" if no longer true |
| **Attestation needed** | No (statuses stay unknown) | Only if the school status is set to `owner_confirmed` | Yes if the work status is confirmed. **Re-enter it if the school status is already confirmed** | Yes if either hard status is already confirmed |
| **Expected writes** | +1 version, +2 audits; checklist diff in E5 only; availability set; statuses unchanged | +1 version, +2 audits; diff in E3/E4 (E4 `allowed_*_weeks` = converted rule, e.g. 6 months → 26.0); school status as chosen | +1 version, +2 audits; diff in E1/E2; work status as chosen; other statuses resubmitted unchanged | +1 version, +2 audits; diff in E8 only |
| **Specific after-checks** | Availability equals the intended dates; E5 owner-attested; hours as entered; statuses still `unknown` | E3/E4 *confirmed* only if owner_confirmed **and** referenced; rule weeks and unit correct; school status as chosen; availability unchanged | E1/E2 *confirmed* only if referenced; work status as chosen; no identifiers in notes or sources (owner check) | Provenance `university_confirmed` only with document + reference; otherwise anticipated |
| **Expected gate effect (never a guaranteed pass)** | G4 candidate side complete. For the four reviewed jobs G4 becomes "posting window not stated" (job-side) | G2 candidate side complete only with all four conditions. Then G2 depends on the posting's stated duration (not stated for the four jobs) | G1 candidate side complete only with all three. G1 can then pass only for postings without a work-authorisation restriction; G9 and the other gates still apply | G3 unchanged (already complete). G9 cohort basis becomes university-confirmed; Palantir may still appear OUTSIDE "late 2027 or 2028" |
| **Owner checkpoint** | GO-G1 → evidence review → accept | GO-G2 → review → accept | GO-G3 → review → accept | GO-G4 (optional) → review → accept |

**Unchanged rules.**

- All P3-B eligibility confirmations and the P3-C evidence and provenance rules stay as they are.
- Nothing is verified or interpreted automatically.
- No uploads in P3-C.
- Imported context never counts.

### 10.5 C5-0 implementation (local only, 2026-10-31)
`scripts/p3_profile_history.py` was rewritten; the CLI stays backward-compatible (`[N]` still prints the history). Tests are in `agents/tests/db/test_p3_profile_history_inspector.py` (8). Evidence: `evidence/p3c_c50_local_20261031.md`.

| Mode | What it does |
|---|---|
| `[N]` (history) | Every profile version shows its hard statuses, availability, `career_brief` **key names** and, per checklist item: status, evidence type, confirmed_on, P3-C state (via the shared `checklist_from_stored`/`item_state`), the structured E4/E5/E8 values, and *present/absent* for source, document, note and rule wording. Newest N audit events show only allow-listed metadata (`profile_version`, statuses, dates, `attested`); `attestation_text` → present/absent; other keys are named only. Version 1 (no checklist) and pre-P3-C items load |
| `--snapshot OUT.json` | A deterministic snapshot: owner-scoped counts (profiles, audit, facts, opportunities, applications, job_evaluations, jobs), `audit_max_id`, every version's safe summary, SHA-256 digests of each free-text field and each non-checklist `career_brief` key (to detect change without showing content), and the newest 25 audit events (safe metadata; entity shown as version number, never an id). **Keep snapshots in `private/` (git-ignored); never commit them** |
| `--compare BEFORE AFTER [--expect-items …] [--expect-hard …]` | **Offline** (no database). Classifies one save attempt and lists only field-level changes needed to verify it (free text as "changed (content not shown)"). Exit 0 only for `COMPLETE` / `NO_WRITE`, otherwise 2 |

**Outcome classes:**

| Outcome | Condition | Printed action |
|---|---|---|
| `NO_WRITE` | profiles +0, audit +0, every version identical | no write occurred; **any further attempt needs a renewed explicit owner GO** (one GO = one Save attempt) |
| `PARTIAL_W1` | profiles +1, audit +1, the only new event is `profile_version_created` for N+1 (statuses/dates copied from N) | **STOP**: no retry, no corrective save, report to the owner |
| `COMPLETE` | profiles +1, audit +2, new events exactly `profile_version_created`, then `profile_eligibility_set`, both for N+1; earlier versions identical; only the expected items and hard fields changed; no other `career_brief` key added, removed or changed | owner reviews and accepts |
| `COMPLETE_WITH_UNEXPECTED_FIELDS` | the expected pair of writes, but a change outside the expected items or hard fields, or an unrelated `career_brief` key lost or changed (the Observation E class) | **STOP** |
| `UNEXPECTED` / `UNCERTAIN` | any other delta: an unrelated count changed, an earlier version changed, an event without a version, the wrong event types, the audit window not accounting for every new event, or an unknown snapshot | **STOP** |

**Read-only and privacy:**

- The session is set to `default_transaction_read_only = on`, and that is asserted.
- The script has only SELECT statements (tested).
- Byte-identical profile and audit rows before and after each test run.
- No E8 note, attestation text, source or wording contents, career-brief free text, document uuid or owner uuid in stdout, snapshots or comparison output (tested).

### 10.6 G-1 (E5 availability) safety protocol — for a future, separate GO (NOT AUTHORISED)
**Before the save, the owner confirms, and records in evidence:**

1. **Hosted baseline:** `p2_hosted_validate.py --phase preflight-006` shows 24 passed + the 3 known failures. The counts are confirmed as observed on that day (last known: candidate_profiles 4, audit_events 63, review rows 23; digest prefixes `e9e66266…` / `a869a5f8…`).
2. **Snapshot:** `p3_profile_history.py --snapshot private/c5_g1_before.json`. The latest version is confirmed (last known **v4**).
3. **Intended form payload, written down beforehand:**
   - `availability_start` / `availability_end` (your own dates);
   - E5 status `owner_confirmed`, evidence `owner_attestation`, `confirmed_on` (the save date);
   - optional `hours_per_week` (1–60) or blank.
   - **Nothing else.** Hard statuses stay `unknown`, so no attestation.
4. **Preserved, unchanged:** E1–E4 and E6–E11 exactly as in v4; E8 including its note (verified as "unchanged" by digest); every other `career_brief` key; both hard statuses.

**The save:** one press of "Save checklist and statuses". Wait for the message and **never press it twice** (Deviation D). If the page shows no result (timeout, closed tab), **do not press Save again**; go straight to the after-checks.

**After the save:**

1. `p3_profile_history.py --snapshot private/c5_g1_after.json`
2. `p3_profile_history.py --compare private/c5_g1_before.json private/c5_g1_after.json --expect-items E5 --expect-hard availability_start,availability_end`
3. The preflight again: identical except candidate_profiles **+1** and audit_events **+2**.
4. Only the comparison and preflight outputs go into committed evidence; the snapshots stay in `private/`.

**Decision rules:**

- `COMPLETE` → owner review and acceptance.
- `NO_WRITE` → the GO is used up: **one owner GO permits exactly one Save attempt** (owner rule, 2026-10-31). A second attempt for any reason, including after `NO_WRITE`, needs a renewed explicit owner GO.
- `PARTIAL_W1`, `COMPLETE_WITH_UNEXPECTED_FIELDS`, `UNEXPECTED` or `UNCERTAIN` (including any check that cannot be run) → **STOP**. No automatic retry and no corrective save; report to the owner. Any further save needs a new explicit owner approval.

The G-1 commands will be issued only after that GO.

### 10.7 C5-0 validated on macOS; G-1 readiness package (2026-10-31)
- **macOS evidence** (`evidence/p3c_c50_macos_20261031.txt`, `6f978d4`): RUFF_EXIT=0; MYPY_EXIT=0 (engine 12 files, plus the history script); PYTEST_EXIT=0 with 489 tests and 0 F/E/s (counted from the progress dots; there is no summary line); PIPELINE_EXIT=0; no URLs or unmasked paths. **C5-0 LOCALLY VALIDATED.**
- **`private/` is git-ignored** (`.gitignore` line 71; `git check-ignore` confirms `private/c5_g1_before.json`), and no file under `private/` is tracked.
- **Owner rule:** one GO = one Save attempt, even after `NO_WRITE`.
- **G-1 readiness package** (preflight, before-snapshot and baseline gate, intended E5 payload, single-attempt save, post-save comparison, decision table): `P3C_G1_READINESS.md`. **G-1 NOT AUTHORISED.**
