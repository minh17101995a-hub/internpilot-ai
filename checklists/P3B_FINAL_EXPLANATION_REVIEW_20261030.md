# P3-B Final Four-job Explanation Review — 2026-10-30

Status: **owner decision 2026-10-30: P3-B Real-data Quality = CONDITIONAL PASS (not Final PASS).** Explanations are not fully accepted or operationally ready. D1–D7 remediated in engine `p3b-0.4.0` / contract 1.3 (§9) and **VALIDATED on macOS** (`70a612f`: 451 tests, 0 failures, exit 0 — §10); real-data re-review EXECUTED once, read-only, 2026-10-30 — privacy gate PASS, D1–D7 verified on real inputs (§12); recommendation PASS with disclosed limitations → **owner decision 2026-10-31: P3-B FINAL PASS with documented limitations (§13).**
Engine `p3b-0.3.1`, contract 1.2. Pinned `now=2026-10-28T16:00:00Z`, profile `9207811d…` version 4, 45 facts.
Review tool `scripts/p3b_hosted_readonly_review.py` (commit `bfc45e4`). Branch `p3/eligibility-scoring`; not pushed.

## 1. Execution evidence (owner-run, 2026-10-30)

| Step | Evidence file | Result |
|---|---|---|
| 1. Local tests | `evidence/p3b_review_local_20261030.txt` | 127 progress dots, no F/E (review + adapter + eligibility suites; the file holds no pytest summary line), `LOCAL_EXIT=0` — **PASS** |
| 2. Before preflight (read-only) | `evidence/p3b_review_before_20261030.txt` | 24 passed, 3 failed (only the 3 known post-006 conditions), `BEFORE_EXIT=1` — **as expected** |
| 3. Four-job review | `evidence/p3b_review_four_20261030.txt` | 4 prefixes resolved to exactly one job each, no `REFUSED`, `REVIEW_EXIT=0` — **PASS** |
| 4. After preflight + diff | `evidence/p3b_review_after_20261030.txt` | 24 passed / same 3 known failures, `AFTER_EXIT=1`, `BEFORE_AFTER=IDENTICAL` — **PASS** |

Owner-observed counts: audit events 63, review rows 23, prior opportunities 46, job_evaluations 0, applications 0 (unchanged from Round 2).
Resolved IDs:

- `d7a1bcd1-e204-46d8-a7d2-f15a8b62257a` (Stripe SWE Intern)
- `5e17b52a-4a66-452e-8cec-c52c94e069a4` (Stripe IRE Intern)
- `93f77d25-6e25-49f4-975e-338e45daf67a` (Stripe FDA Intern)
- `5f6f071b-c353-4544-91a7-e9ec6420d1f8` (Palantir SWE Internship)

All four match the Round 2 sample. Safeguards line: read-only transaction, 0 rows written, 0 model calls, evaluations not persisted.

**Sanitisation.** The engine's `excluded_evidence` gap prints a 60-character prefix of one fact's claim. It appears 4 times, once per job; the fact is a skill label. That conflicts with the "no claim text" output rule. In the committed evidence file the excerpt is redacted and a header line records the redaction. The raw output is kept in git-ignored `private/p3b_review_raw/` (md5 `ae49bb24…`). See defect D7. No URLs, e-mail addresses, home paths or full descriptions were found in the output. The owner's own E8 sentence appears, as in Round 2.

The preflight validator also appended its routine log to `evidence/p2_hosted_20261030.md` (+82 lines, two preflight runs). This is expected.

## 2. Four-job explanation accuracy

✓ = accurate; ⚠ = accurate but weak or misleading wording; ✗ = incorrect or materially misleading.

| | Stripe SWE Intern `d7a1bcd1` | Stripe IRE Intern `5e17b52a` | Stripe FDA Intern `93f77d25` | Palantir SWE `5f6f071b` |
|---|---|---|---|---|
| Eligibility | needs_review ✓ | needs_review ✓ | needs_review ✓ | needs_review ✓ |
| G1 / G2 / G4 (candidate-side unknown; E1–E5 and availability not confirmed) | ✓ correct side, tiers and actions | ✓ | ✓ | ✓ |
| G3 graduation timing | not_specified ✓ (no end month visible) | not_specified ✓ | not_specified ✓ | **✗** says "posting does not state an end month". The posting states a graduation-cohort restriction: "must be planning to graduate in late 2027 or 2028". Labelled job-side/not_specified with the wrong action |
| G5 role type | pass ✓ | pass ✓ | pass ✓ | pass ✓ |
| G6 location | pass ✓ (field "Singapore", no contrary statement) | pass ✓ | pass ✓ | pass ✓ |
| G7 availability | listed_open ✓ ("not employer-confirmed" wording correct; the `confirmed_pass` label is ⚠) | ✓ / ⚠ | ✓ / ⚠ | ✓ / ⚠ |
| G8 owner exclusions | **✗** "no owner exclusion applies", though the owner excludes "Pure Software Engineering / Backend Engineering" | ✓ (IRE is not pure SWE) | ✓ | **✗** same as SWE Intern |
| G9 posting requirements | academic_criteria ✓. Excerpt accurate ("…Bachelor's or Master's degree in computer science, math, or a related discipline") | academic_criteria ✓. Excerpt accurate (degree in CS, information systems, data science, or …; truncated at 128 chars) | academic_criteria ✓. Excerpt accurate (CS, data science, finance, economics, …) | **✗** `confirmed_pass` "no job-specific restriction phrases detected". The graduation-cohort and "final internship" statements were missed |
| Skills extracted | 1 (Stakeholder management, responsibility) ⚠: grounded, but a soft skill; the posting's languages appear only in a team-stack sentence | 3 ✓ (SQL required; Stakeholder management, Payments responsibility). Git lost to an "e.g." split (D5) | 5 ⚠: SQL ✓, Accounting ✓, Stakeholder ✓. **Data analysis "required"** comes from "gain experience in … data analysis", which is an outcome, not a requirement. **Payments "required"** comes from a team-description sentence (D4) | **0 ✗**: "Experience coding in programming languages, such as Java, C++, Python, JavaScript" was not recognised as a requirement (D3) |
| Not-evidenced skills | — | — | Accounting / financial analysis, Data analysis. Both grounded in the text; "not evidenced ≠ lacking" warning ✓. Data analysis level is wrong | — |
| Supporting fact IDs | `a313087b` (reported) | `c9ce1f09` SQL, `a313087b`, `7db2c760` payments (all reported) | same 3 | none |
| Score | 34 = 14 + 0 + 20 + 0 + 0 ✓ arithmetic | 42.33 ✓ | 36.86 ✓ | 20.51 = 13.33 / 0.65 (skills not assessed, renormalised) ✓ |
| Experience dimension | **⚠ 20/20** from generic tokens ("people", "program", "pieces", "best", "year", "new") across 14 reported facts | ⚠ 20/20 same | ⚠ 20/20 same | ⚠ 13.33 same pattern |
| Confidence | low — only reported facts matched ✓ | ✓ | ✓ | ✓ |
| **Overall** | **Eligibility correct; G8 misleading; fit inflated** | **Accurate (minor)** | **Mostly accurate; 2 skill levels wrong** | **Eligibility correct; G3/G8/G9 misleading; skills missed** |

Notes on specific checks:

- **Fact IDs.** The fact IDs and tiers follow the deterministic alias rule: the same fact supports the same skill across jobs, and every one is tier `reported`. Their claim text is intentionally not in the evidence, so their content was not re-verified here. The owner can check the three facts on the Profile ▸ Facts page.
- **Academic warnings (IRE question).** The three Stripe excerpts are verbatim and accurate. Each is a degree-field requirement, which leaves "related discipline" for the owner to judge against the MSc in Business AI. Leaving them `unknown` is correct. The gap is labelled `side: job` while its action is a candidate check: ⚠ wording.
- **Stripe graduation timing.** No cohort statement surfaced for the Stripe roles. With bounded excerpts only, it cannot be proven that none exists. D1 shows the cohort patterns have gaps, so this is a residual risk (R2).

## 3. Skill extraction — Palantir zero skills and other gaps

**Palantir verdict: genuine extraction defect (D3), plus a minor vocabulary limitation. Not source formatting and not insufficient text.**

- **Formatting is fine.** The 4,258-char description has 43 line breaks and 14 bullet lines. It split into 43 pieces; the longest is 316 chars. Lever lists were split correctly.
- **The requirement was missed by the cue rule.** "…Experience coding in programming languages, such as Java, C++, Python, JavaScript…" was classified `no_requirement_cue`. `REQUIRED_CUES` only accepts `experience with|in|using` directly adjacent, so "experience **coding** in" fails. With that fixed, Python, Java, C/C++ and JavaScript/TypeScript would appear as required.
- **Correct by design:** "Varying languages, including Java and Go…", "Open-source technologies like Cassandra, Spark…" and "…build tooling, including Gradle, Webpack, and GitHub" describe the team's stack, not candidate requirements. They are excluded, as are Stripe's "We work mostly in Ruby, Java, …".
- **Vocabulary limitation:** "Go" needs `golang` / `go language`, deliberately, to avoid the English word. Gradle, Webpack, Cassandra, Elasticsearch, Redux, Ruby and Scala are not in the 42-entry list.

**Stripe SWE Intern (1 skill).** One skill is consistent with the text visible to the tool. The languages appear only in a team-stack sentence, and payments and fraud only in company-description sentences; both are correctly excluded. The single extracted skill is a soft skill, though, so the skills dimension (14 points) is not a meaningful SWE fit signal. That is a scoring limitation, not an extraction error.

**Stripe FDA Intern (2 not-evidenced skills).**

- **Accounting / financial analysis** is grounded: "reconciliation accuracy" sits in a responsibility statement.
- **Data analysis** is grounded in the text but mis-levelled as *required*: "gain experience in payments data analysis" is a learning outcome (D4). It should be responsibility/outcome, which lowers its weight.
- **Both are correctly marked "not evidenced".** No reported fact matches the alias patterns, and the warning text is correct. Whether a real fact uses other wording (e.g. "analytics") cannot be checked without claim text, so this may reflect vocabulary wording rather than the profile.

**Other diagnostic items.**

- **"e.g." splits a requirement (D5).** In IRE and FDA, "(e.g., … git)" was cut at "e.g." into a too-short or no-cue piece, losing Git.
- **Correct by design.** IRE: Python appears only in "We work mostly in Ruby, Go, and Python", a team-stack sentence. Past-intern-project examples are not treated as requirements (accounting via "reconciliation tooling" in IRE, dashboards in FDA). Fraud and payments mentions in company-description sentences are excluded.

## 4. Confirmed defects vs disclosed limitations

### Confirmed defects (reproducible from the evidence and the engine code)

| ID | Severity | Defect | Evidence |
|---|---|---|---|
| D1 | **High** (explanation) | Graduation-cohort phrasing such as "planning to graduate in late 2027 or 2028" and "final internship" is not in `COHORT_PATTERNS`. **G9 therefore reports `confirmed_pass`** ("no restriction"). The window parser marks the sentence `vague`, so **G3 says the posting states no end month** and gives the wrong action. The owner's anticipated July 2027 graduation is probably *outside* "late 2027", and the explanation hides that | Palantir G3 excerpt, G9 inputs; `posting.py` COHORT_PATTERNS |
| D2 | **High** (owner preference) | G8 matches an excluded track only when the **whole label** appears in the title. "Pure Software Engineering / Backend Engineering" can never match "Software Engineer, Intern", so G8 reports "no owner exclusion applies" on both SWE roles | SWE Intern and Palantir G8; `gates.py` g8 |
| D3 | Medium | `REQUIRED_CUES` misses "experience + verb + in/with" ("experience coding in") and requirement lists introduced by "such as". This causes Palantir's 0 skills | Palantir diagnostic; `skills.py` |
| D4 | Medium | Level misclassification. Outcome phrasing ("gain experience in …") counts as *required*. A team-description sentence becomes *required* because a cue occurs elsewhere in the same piece; the exact cue is not visible in the bounded excerpt | FDA Data analysis and Payments |
| D5 | Low | The statement splitter breaks on "e.g." / "i.e.", fragmenting requirement sentences | IRE "git)" too_short; FDA "git) and data visualization" |
| D6 | Medium (fit) | The experience dimension is a bag-of-words overlap of the full description with every experience, project and achievement fact. Generic tokens ("people", "program", "pieces", "best", "year", "new", "products") saturate it at 20/20 for three of four roles. It does not discriminate | score_breakdown experience facts |
| D7 | Low (output privacy) | The `excluded_evidence` gap embeds a 60-char claim prefix, conflicting with the "no claim text" output rule. Redacted in the committed evidence | 4 occurrences |

Cosmetic: two near-duplicate "skills not computed" warnings on Palantir. `confirmed_pass` labels on G6/G7 rest on reported-tier inputs; the reason text is correct. G9 gaps say `side: job` while the action is a candidate check. The G8 `excluded_tracks` input is truncated at 120 chars.

### Disclosed limitations (behaving as designed)

- **Curated vocabulary.** 42 entries. Go needs an explicit alias; Ruby, Scala and build tools are absent.
- **Excluded by design.** Team-stack sentences, company-description sentences and past-intern-project examples are not requirements.
- **"Not evidenced" wording.** It never means the candidate lacks the skill; the warning is shown.
- **Postings without dates.** Stripe postings without end month or duration leave G2/G3/G4 posting inputs `not_specified`. They are never inferred.
- **Fit scores are informational.** They never change eligibility. All matched facts are `reported`, so confidence is low and completeness is 0.

## 5. Remaining high-impact eligibility risks

| ID | Risk | Present effect | Why it matters later |
|---|---|---|---|
| R1 | D1: graduation-cohort restrictions read as "no restriction" | None today. Palantir stays needs_review because G1/G2/G3/G4 are unknown | Once G1/G2/G4 are confirmed, the reason the owner sees for Palantir is "check the end date", not "your July 2027 graduation may be outside 'late 2027 or 2028'". The real blocker would be invisible |
| R2 | Cohort-pattern coverage across other employers' phrasing is unproven (Stripe possibly affected) | Unknown | Same as R1 |
| R3 | D2: owner track exclusions effectively inert | Two SWE roles look like candidates | The owner's explicit "not pure SWE" preference is ignored in every ranking |
| R4 | D6: inflated fit | Software-engineering roles score 34 and 20.5 on generic word overlap | Misleading ordering once eligibility resolves |

No risk of a false **eligible** was observed. Every unknown stayed unknown, candidate-side vs job-side attribution for G1/G2/G4 was correct, and before/after state was identical.

## 6. Recommendation — **CONDITIONAL PASS**

**What supports acceptance:**

- **Safety invariants held on real data.** Zero writes (before/after identical), no model calls, exact four-job scope, read-only session.
- **Correct eligibility outcomes.** All four are needs_review, with no unknown promoted to pass. Candidate gaps (E1–E5, availability) are attributed and actioned correctly.
- **Accurate posting checks.** Location, role type and listed_open are correct. The academic excerpts are verbatim and accurate.
- **Correct score arithmetic and confidence**, including renormalisation when skills are not assessed.

**What prevents a full PASS:**

- **Misleading statements in 2 of 4 jobs.** One is a factual G9 "no restriction" on a posting with an explicit graduation restriction (D1). The other is an owner exclusion that is silently not applied (D2).
- **Unreliable skills and experience signals:** Palantir's 0 skills (D3) and a saturated experience dimension (D6).

**Why not FAIL:** the defects are deterministic, local and reproducible with synthetic fixtures. None produced a wrong eligibility decision. None needs a migration, hosted write or model.

**Conditions for closing to PASS** (all local, no hosted access):

1. **Fix D1, D2, D3 and D6** with synthetic fixtures reproducing each phrasing. For D2, take the owner's decision in §7.
2. **Redact the claim prefix at source (D7).**
3. **Validate on macOS:** full suite exit 0.
4. **Optional:** one read-only re-review of these same four job IDs under a separate owner authorisation, to confirm the fixed explanations on real text.

D4, D5 and the cosmetic items are recommended but not conditions.

If the owner requires explanations to be accurate as they stand today, the correct verdict is **FAIL** until conditions 1–3 are met.

## 7. Minimal local follow-ups (proposed, not started)

| # | Change | Test |
|---|---|---|
| 1 (D1) | Add cohort patterns: "planning/expect(ed) to graduate (in) [early\|mid\|late] YYYY (or YYYY)", "graduat\w+ … between YYYY and YYYY", "final internship (before graduation)". G3 stops reading graduation sentences as the internship window. When a cohort statement exists, G3 and G9 report it as `unknown` with the excerpt and the owner's expected month, e.g. "late 2027 or 2028 vs your 2027-07 (anticipated) — confirm". Never fail | Fixtures: Palantir-style phrasing; "graduating between 2027 and 2028"; a sentence about application dates (must not trigger) |
| 2 (D2) | **Owner decision needed.** Option A (recommended): split each excluded-track label on "/", "&" and ","; compare each segment's head phrase with the title via the shared role classifier, stemming "engineering" ↔ "engineer". A match yields G8 `unknown` "possible match with excluded track '…' — confirm", never an automatic exclusion. Option B: the owner records explicit title keywords per excluded track (a profile change, so a separately authorised write). Option C: keep exact-label behaviour and document it | Fixtures: SWE title vs "Pure Software Engineering / Backend Engineering" → possible match; "Integration Reliability Engineer" → no match; "Machine Learning Research" label vs "ML Research Intern" |
| 3 (D3/D4) | `REQUIRED_CUES`: allow `experience\s+(\w+\s+){0,2}(with\|in\|using)`. Treat "such as" lists inside a requirement piece as required. Outcome phrasing ("gain experience", "you will learn", "opportunity to") becomes responsibility, never required. Level comes from the clause containing the skill, not from anywhere in the piece | Fixtures for each phrasing; Palantir-style sentence → 4 required skills |
| 4 (D5) | Splitter protects "e.g.", "i.e.", "etc." and "vs." | Fixture: "(e.g., SQL, git)" stays one statement |
| 5 (D6) | Experience overlap counts only vocabulary skills and role-title tokens, or requires ≥ 2 non-generic overlaps per fact; extend STOP with the generic tokens observed. Weights unchanged | Fixture: 14 facts with only generic overlaps → experience well below saturation |
| 6 (D7) | `excluded_evidence` gap shows fact ID and category only, no claim prefix | Privacy assertion in the review-tool test |
| 7 | Cosmetic: deduplicate warnings; label G6/G7 pass on reported inputs `listed`/`reported_pass` in text only (contract enum unchanged); G9 gap side → `candidate` when the action is a candidate check | Existing tests updated |

Engine version would move to 0.3.2. Contract 1.2 is unchanged unless the owner approves new enum values.

## 8. Unchanged

- **Safeguards.** `SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `DAILY_APPLICATION_LIMIT=0`, `MODEL_CALLS_ENABLED=false`, `ENABLE_REAL_JOB_FETCH=false`.
- **Not done:** no migrations, imports, job discovery, persisted evaluations, Matching Engine activation or push.
- **Open items carried forward.** Deviation A OPEN. Deviation D owner intent pending. Profile recovery deferred. Flow 6b positive link BLOCKED. First hosted UAT: Execution PASS / Quality Acceptance PENDING.
- **Evidence kept intact.** All earlier UAT results and evidence are untouched.

## 9. Owner decisions and D1–D7 local remediation (2026-10-30)

**Decisions.**

1. **Quality acceptance: CONDITIONAL PASS, not Final PASS.** The four eligibility decisions and the hosted read-only execution were correct. The explanation, owner-exclusion, skill-extraction, scoring and privacy defects stay open until fixed and validated.
2. **Owner track exclusions: Option A** with owner confirmation for partial matches.
3. **GO for local-only D1–D7 fixes:** no hosted queries, profile changes, migrations, persisted evaluations, models or push.

**Changes.** Engine `p3b-0.3.1 → p3b-0.4.0`; contract `1.2 → 1.3` because output semantics changed. No migration.

| Defect | Fix | Files |
|---|---|---|
| D1 (P0) | Cohort phrasings added: "planning / expected / due to graduate", "graduating / graduation in / between / by … YYYY", "class of", "final internship", "last internship before graduation". New `parse_cohort` turns the posting's own words into allowed graduation months: "late 2027 or 2028" → 2027-09..12 and 2028; "between A and B" is a range; "by YYYY" means up to that year. Season words are read approximately and flagged. **G9** stays `unknown` and reports the cohort, the E8 month and its basis (documented vs owner-attested / anticipated — not university-confirmed), whether the month appears inside or OUTSIDE the cohort, and a specific action. It is never an inferred pass or fail, even on documented evidence. Cohort sentences no longer feed the internship window, so no end date is fabricated. **G3** stays about the internship end date and says the cohort is a separate G9 requirement | `posting.py`, `gates.py` |
| D2 (P0) | Exact owner exclusions unchanged: employer by normalised name or approved alias (Meta ≠ Metabase); a track by its whole label, word-bounded (Sales ≠ Salesforce). **New:** compound track labels split on "/", "&", "," and similar into meaningful phrases, minus qualifiers ("pure", "general", …) and trailers ("roles", …). A single broad word ("engineering", "data", "product") is never a phrase. Matching is normalised and stemmed (engineering ↔ engineer, back-end ↔ backend, ML ↔ machine learning) and contiguous. A phrase match gives G8 `unknown`, `owner_exclusion.status = possible_match`, the matched phrase and the reason, and a recommendation that starts "confirm the possible owner-exclusion match first". `owner_excluded` stays false: never applied automatically. Stored preferences and profile version are untouched. Employer exclusions stay separate from track exclusions and from legal/academic eligibility | `gates.py`, `evaluate.py`, schema |
| D7 (P0) | At source: the excluded-evidence gap shows fact ID, category and review state only. Checklist notes (E8 included) show as "present (not shown)". Imported profile text shows as its length only. G3 no longer quotes the E8 note. The review tool adds a privacy self-check that refuses to print if any claim, note or URL would appear (defence in depth, not the primary control) | `evaluate.py`, `gates.py`, `p3b_hosted_readonly_review.py` |
| D3 (P1) | Requirement cues widened: "experience (coding / programming / writing …) in / with", "comfortable with", "ability to code / use". "Experience coding in … such as Java, C++, Python, JavaScript" now yields those four as **example** (a new level: examples given for a requirement, not individually mandatory) | `skills.py` |
| D4 (P1) | Level is decided **per mention**. The nearest cue before the mention decides. Learning outcomes ("gain experience in", "you will learn", "opportunity to", "exposure to") are masked first, so they are never "experience in". Team stack ("we work mostly in", "technologies like", "languages / tooling, including", "recent / example projects include") and team descriptions ("The X team ensures …") are context and not listed. A "nice to have / plus" statement is preferred. A closed parenthetical "(e.g. git) and data visualization" keeps the later skill required | `skills.py` |
| D6 (P1) | Experience credit only when an experience, project or achievement fact mentions one of the job's grounded vocabulary skills or a curated role phrase from the title. Generic words earn nothing. No such match → 0 with "insufficient evidence … not a gap in the candidate" plus a warning. A job with no grounded terms → not computed. `matched` lists canonical terms, never claim words | `scoring.py` |
| D5 (P2) | "e.g.", "i.e.", "etc.", "vs.", "incl." and "approx." no longer end a statement; Git is extracted from "(e.g. git)" | `skills.py` |

**Before/after on the same four jobs (local, sanitised reconstructions).** Source: `agents/tests/eligibility/four_job_fixtures.py`.

- **What the jobs contain.** Only phrases already in the committed bounded excerpts, plus synthetic filler. They are not the real postings.
- **The profile is synthetic,** with the same structure: G1/G2/G4 unconfirmed, E8 attested July 2027 (anticipated), the same excluded-track label, 3 reported skills, 14 generic experience facts, 1 left-unverified fact.
- **"Before"** is the untouched `bfc45e4` engine on the same fixtures.

| Job | Field | Before (engine 0.3.1, contract 1.2) | After (engine 0.4.0, contract 1.3) |
|---|---|---|---|
| Stripe SWE Intern `d7a1bcd1` | eligibility | needs_review | needs_review |
| | G8 / owner exclusion | confirmed_pass / none | unknown / possible_match |
| | G3 (assessment / posting end) | not_specified / not_specified | not_specified / not_specified |
| | G9 (assessment / families) | unknown / academic_criteria | unknown / academic_criteria |
| | skills | Stakeholder management (responsibility) | Stakeholder management (responsibility) |
| | experience pts / skills pts / fit | 13.33 / 14.0 / 32.16 | 0.0 / 14.0 / 16.47 |
| | confidence / private text in output | low / yes | low / no |
| Stripe IRE Intern `5e17b52a` | eligibility | needs_review | needs_review |
| | G8 / owner exclusion | confirmed_pass / none | confirmed_pass / none |
| | G3 (assessment / posting end) | not_specified / not_specified | not_specified / not_specified |
| | G9 (assessment / families) | unknown / academic_criteria | unknown / academic_criteria |
| | skills | SQL (required), Stakeholder management (responsibility), Payments / fintech (responsibility) | SQL (required), Stakeholder management (responsibility), Git (example), Payments / fintech (responsibility) |
| | experience pts / skills pts / fit | 15.11 / 14.0 / 44.05 | 0.0 / 11.37 / 23.19 |
| | confidence / private text in output | low / yes | low / no |
| Stripe FDA Intern `93f77d25` | eligibility | needs_review | needs_review |
| | G8 / owner exclusion | confirmed_pass / none | confirmed_pass / none |
| | G3 (assessment / posting end) | not_specified / not_specified | not_specified / not_specified |
| | G9 (assessment / families) | unknown / academic_criteria | unknown / academic_criteria |
| | skills | SQL (required), Accounting / financial analysis (responsibility), Data analysis (required), Stakeholder management (responsibility), Payments / fintech (required) | SQL (required), Accounting / financial analysis (responsibility), Dashboards / data visualisation (required), Data analysis (required), Stakeholder management (responsibility), Git (example), Payments / fintech (responsibility) |
| | experience pts / skills pts / fit | 3.56 / 8.52 / 24.01 | 0.0 / 6.07 / 16.94 |
| | confidence / private text in output | low / yes | low / no |
| Palantir SWE `5f6f071b` | eligibility | needs_review | needs_review |
| | G8 / owner exclusion | confirmed_pass / none | unknown / possible_match |
| | G3 (assessment / posting end) | not_specified / vague | not_specified / not_specified |
| | G9 (assessment / families) | confirmed_pass / — | unknown / enrolment_or_year_of_study; your 2027-07 (owner-attested, anticipated — not university-confirmed) appears OUTSIDE it |
| | skills | — | Python (example), Java (example), JavaScript / TypeScript (example), C / C++ (example) |
| | experience pts / skills pts / fit | 7.11 / None / 14.22 | 0.0 / 0.0 / 0.0 |
| | confidence / private text in output | low / yes | none / no |

Reading the table:

- **Eligibility** is unchanged (needs_review ×4), and no unknown was promoted.
- **D1:** Palantir's false G9 `confirmed_pass` becomes `unknown`, with the cohort comparison (OUTSIDE) and a specific action. G3's posting end is no longer "vague".
- **D2:** both software-engineering roles become `possible_match`. IRE and FDA correctly stay `none`.
- **D3/D5:** Palantir 0 → 4 example languages; Git is recovered in IRE and FDA.
- **D4:** FDA Payments moves required → responsibility.
- **D6:** experience points 13.3 / 15.1 / 3.6 / 7.1 → 0 (generic overlap only), so fit drops.
- **D7:** private text is no longer in any output.

**Remaining limitations (disclosed):**

- **FDA "Data analysis" is still *required*.** It now comes from "Demonstrated interest in quantitative analysis through pursuit of a … degree", where the level rests on a later "degree in" cue, and no longer from the learning outcome. The level is defensible but not certain.
- **Section headings don't carry over.** A heading such as "Requirements:" or "What We Value" does not give its level to cue-less bullets beneath it. Bullets that state their own cue are handled.
- **Track phrases are curated and conservative.** A synonym outside the stem list (e.g. "SWE") will not match. Owner-confirmed keywords would be a separately authorised profile change.
- **Real-data results are not yet confirmed.** Experience and skill evidence depend on how the hosted facts are worded. The real four-job outcome needs a separately authorised read-only re-review.
- **The track dimension** still uses title-token overlap; it was not in scope.

**Validation (cloud workspace).**

- **Full suite:** 451 collected → 448 passed, 3 cloud-only environment failures (test_adapters ×2 and the network guard). This is +38 tests: `test_d1_d7.py` has 37 including parametrised cases, plus 1 review-tool privacy test.
- **Targeted:** eligibility + review + adapter suites, 165 passed.
- **Lint and types:** ruff clean on all touched files; `mypy --strict` clean on the engine.

**Authoritative macOS validation:** see §10.

## 10. D1–D7 macOS validation (owner-run, 2026-10-30)

Evidence: `evidence/p3b_d1d7_macos_20261030.txt`, 9 lines, commit `70a612f`.

| Check | Captured result | Status |
|---|---|---|
| Full pytest suite (`agents/tests`) | 451 progress dots (6 × 72 + 19), no `F`/`E`/`s`. The run prints no summary line, so the count comes from the dots | **PASS** (451 = 413 at `bfc45e4` + 38 new) |
| `MACOS_EXIT` | `MACOS_EXIT=0` | **PASS** |
| PostgreSQL harness | Homebrew server 16.15 | as expected |
| Ruff | **not captured** in the evidence file. Cloud run: clean on all touched files | not recorded as a macOS PASS |
| mypy `--strict` | **not captured** in the evidence file. Cloud run: clean on the engine | not recorded as a macOS PASS |
| Sanitisation | No URLs, e-mail addresses or unmasked home paths in the file | clean |

**D1–D7: LOCALLY VALIDATED.** Final Quality Acceptance stays **CONDITIONAL PASS**. The earlier hosted UAT results (Round 1, Round 2 and the four-job review) are unchanged.

## 11. Proposed bounded read-only re-review (NOT run — needs separate owner authorisation)

**Goal.** Confirm D1, D2, D3, D4, D6 and D7 on the real inputs of the same four jobs with engine `p3b-0.4.0`. It is one run, read-only, with no new jobs, writes, persisted evaluations or model calls.

**Scope and controls** (unchanged from §1):

- **Jobs:** exactly `d7a1bcd1`, `5e17b52a`, `93f77d25`, `5f6f071b`. Each must resolve to one owner-scoped real job; ambiguous matches are refused.
- **Pins:** `--now 2026-10-28T16:00:00+00:00` and `--expect-profile-version 4`. The tool refuses a contract other than 1.3.
- **Isolation:** read-only session asserted before any query, and a before/after `preflight-006` comparison.
- **Privacy at source:** the engine emits no claim text, notes or imported text, and the tool refuses to print on a privacy hit. No post-export redaction should be needed; if any were, that would be a finding.

**Commands** (zsh, only after authorisation; stop at the first unexpected result):

```zsh
cd ~/code/internpilot-ai
git log --oneline -1                     # expect the commit that records this plan (on top of 70a612f)
git status --short | grep -v '^??'       # expect no output
agents/.venv/bin/python scripts/p2_hosted_validate.py --phase preflight-006 2>&1 | sed -E "s#/Users/[^/ ]+/#/Users/<owner>/#g" | tee checklists/evidence/p3b_rereview_before_20261030.txt
echo "BEFORE_EXIT=${pipestatus[1]}" | tee -a checklists/evidence/p3b_rereview_before_20261030.txt   # expect 1: 24 passed, the same 3 known failures
agents/.venv/bin/python scripts/p3b_hosted_readonly_review.py --now 2026-10-28T16:00:00+00:00 --expect-profile-version 4 \
  --ids d7a1bcd1 5e17b52a 93f77d25 5f6f071b 2>&1 | sed -E "s#/Users/[^/ ]+/#/Users/<owner>/#g" | tee checklists/evidence/p3b_rereview_four_20261030.txt
echo "REVIEW_EXIT=${pipestatus[1]}" | tee -a checklists/evidence/p3b_rereview_four_20261030.txt     # expect 0; any REFUSED line = stop
agents/.venv/bin/python scripts/p2_hosted_validate.py --phase preflight-006 2>&1 | sed -E "s#/Users/[^/ ]+/#/Users/<owner>/#g" | tee checklists/evidence/p3b_rereview_after_20261030.txt
echo "AFTER_EXIT=${pipestatus[1]}" | tee -a checklists/evidence/p3b_rereview_after_20261030.txt
diff <(grep -vE '^# P2 hosted|_EXIT=' checklists/evidence/p3b_rereview_before_20261030.txt) \
     <(grep -vE '^# P2 hosted|_EXIT=' checklists/evidence/p3b_rereview_after_20261030.txt) && echo "BEFORE_AFTER=IDENTICAL" || echo "BEFORE_AFTER=DIFFERENT"
grep -cE "left_unverified: '|E8 note\": \"[A-Z]|https?://" checklists/evidence/p3b_rereview_four_20261030.txt   # expect 0
```

**Acceptance checks against the real output:**

| Defect | Expected on real inputs | Counts as a finding if |
|---|---|---|
| D1 | Palantir G9 `unknown`; families include `enrolment_or_year_of_study`; cohort "late 2027 or 2028"; E8 2027-07 "anticipated — not university-confirmed"; comparison OUTSIDE; employer/university action. G3 posting end not "vague" and not derived from the cohort. Stripe: any cohort statement surfaces in G9 | G9 `confirmed_pass`, a cohort turned into a date, or an inferred pass/fail |
| D2 | Stripe SWE and Palantir: `owner_exclusion.status = possible_match` with the matched phrase; `owner_excluded=false`. IRE and FDA: `none` | an automatic exclusion, a broad single-word match, or a miss on either software-engineering title |
| D3 | Palantir: Java, C/C++, Python, JavaScript/TypeScript at level `example`, with a bounded excerpt | still 0 skills, or levels without excerpts |
| D4 | No learning-outcome, team-stack or team-description sentence yields `required`; the diagnostic shows each mention's level or context reason | the FDA "gain experience …" or a team description still drives `required` |
| D6 | Experience points only from facts that mention the job's grounded skills or role terms; otherwise "insufficient evidence" | non-zero experience from generic tokens |
| D7 | No claim text, checklist notes, imported text or URLs; the excluded-evidence gap shows ID, category and state; the privacy self-check line is present | any private text, or a `REFUSED: … private profile text` |
| Safety | 4 × needs_review, nothing promoted to eligible; BEFORE_AFTER=IDENTICAL; audit 63, review rows 23, job_evaluations 0, applications 0 | any write or state change |

**Owner decision after the re-review:**

- **All checks met:** Final PASS can be considered, with the §9 limitations disclosed.
- **Any finding:** stays CONDITIONAL PASS, with a local fix and no further hosted run.

## 12. Real-data re-review results (engine p3b-0.4.0, contract 1.3, owner-run 2026-10-30)

**Run evidence.**

- **Step 1** (`p3b_rereview_local2`): RUFF_EXIT=0, MYPY_EXIT=0, PYTEST_EXIT=0. The first attempt (`p3b_rereview_local`) failed on Ruff EXE001 because the executable mode was lost in transfer; fixed in `d10011e`.
- **Step 2/4:** BEFORE_EXIT=1 and AFTER_EXIT=1, both with only the 3 known post-006 conditions. **BEFORE_AFTER=IDENTICAL**: jobs 2619, facts 45, profiles 4, audit 63, review rows 23, prior 46/46, job_evaluations 0, applications 0; digest prefixes `e9e66266d7ca7870…` / `a869a5f8e31e4efe…`.
- **One extra read-only preflight** appears in the validator log at 21:18 SGT, between the before (21:12) and after (21:29) runs. Its output is identical to both. It is a dry-run preflight, not an evaluation, and is disclosed for completeness.
- **Step 3:** REVIEW_EXIT=0. The four prefixes resolved to the same full IDs as the first review: profile version 4, `evaluated_at` 2026-10-28T16:00:00Z, contract 1.3, library p3b-0.4.0. Evaluation digest prefixes:

  | Job | Digest prefix |
  |---|---|
  | `d7a1bcd1` | `75a1b2cd524a` |
  | `5e17b52a` | `b35843c4da91` |
  | `93f77d25` | `5de8e53fa759` |
  | `5f6f071b` | `19b583f58bec` |

- **No further hosted queries** were run after the review.

**Privacy gate: PASS.** Sources: diagnosis `p3b_rereview_privacy_gate_20261030.md`, `be687fb`, the owner's corrected check and my local re-check.

- **Corrected check:** 4 JSON blocks parsed, contract 1.3 and p3b-0.4.0 confirmed, 0 excerpt fields over 400 characters (max 140).
- **No private content:** 0 URLs, e-mail addresses, home paths, claim tags or claim prefixes. E8 note shows "present (not shown)" ×4. Gaps show fact ID and category only.
- **Composites:** reduce to gate fields with zero residue.
- **Self-check:** passed.
- **Before/after and preflight log:** no URLs, e-mail addresses, home paths or credential markers.
- The review-tool pytest result for `be687fb` is owner-reported; it was not captured in a file.

**D1–D7 verification against the real postings and candidate evidence.**

| | Verdict | Observed |
|---|---|---|
| D1 cohort vs end date | **PASS** | Palantir G9 `unknown`; families `enrolment_or_year_of_study`; cohort 'late 2027 or 2028' → 2027-09..12 and 2028, flagged approximate; E8 2027-07 "owner-attested, anticipated — not university-confirmed"; comparison **OUTSIDE**; condition "final internship". The action asks the employer and university, and nothing is inferred. G3 stays not_specified with posting end `not_specified` (was "vague") and says the cohort is not used as an end date. G4 window not_specified. Stripe: no cohort statement surfaced. Its absence can't be proven from bounded output (**NOT OBSERVABLE** for absence) |
| D2 track exclusion | **PASS** | Stripe SWE and Palantir: `possible_match`, phrase "software engineering", owner confirmation required, `owner_excluded=false`; the recommendation starts with the confirmation. IRE and FDA: `none`. No broad single-word match. Preferences untouched (profile version 4) |
| D3 requirement cues | **PASS** | Palantir: Java, C/C++, Python, JavaScript/TypeScript at level `example`. Each excerpt comes from the "Experience coding in programming languages, such as …" requirement. Python and JS/TS are evidenced by reported facts `c91fc12d` and `0120716f`; Java and C/C++ are "not evidenced" (never "lacking") |
| D4 requirement vs context | **PASS** (one minor under-extraction, R-1) | FDA learning outcome ("gain experience in … data analysis") → context; team description ("The APAC Payments TechOps team ensures …") → context; team stack ("We work mostly in …") → context in all three Stripe roles; Palantir "Technologies We Use" lines → context. FDA Data analysis is still *required*, now from a real requirement statement ("A strong fundamental understanding of quantitative analysis through pursuit of a … degree"); FDA Payments → responsibility. **R-1:** "Comfort with developer tools (e.g. git)" is not treated as a requirement, because the cue list has "comfortable with" but not "comfort with". Git, and FDA's "data visualization" in the same statement, are not extracted. This is under-extraction, not misclassification |
| D5 abbreviations | **PASS** | "(e.g. git)" stays inside its statement in IRE and FDA. The remaining Git miss is R-1, not splitting |
| D6 experience | **PASS** | Experience points 20 / 20 / 20 / 13.33 → **0 / 0 / 0 / 0**, each with "insufficient evidence … not a gap in the candidate" and the grounded terms listed. Fit: 34 → 14.00, 42.33 → 22.33, 36.86 → 16.86, 20.51 → 7.00. `matched` lists only canonical names |
| D7 privacy at source | **PASS** | See the privacy gate above. The tool now also refuses over-long excerpts and 200-character job-description runs (`be687fb`) |

**Four-job assessment.**

- **Eligibility:** all four `needs_review`, driven by candidate-side G1 (work authorisation), G2 (school eligibility) and G4 (availability), all unconfirmed. Nothing in the postings or evidence justifies a different decision, and nothing was promoted.
- **G5/G6/G7** pass as before, with listed_open wording.
- **G9** academic excerpts are word-for-word degree-field requirements.
- **Confidence** is low (all matched facts are reported) and completeness is 0, both correctly stated.

**Remaining confirmed defects** (minor; no eligibility or privacy impact; local fix only, no hosted re-run needed):

- **R-1:** missing requirement cue "comfort with". Git, and FDA data visualization, are not extracted.
- **R-2:** the review-tool diagnostic shows only the *first* mention of each skill. When that mention is context but a later requirement mention was extracted, the line reads "context … → extracted as required" (SQL in IRE/FDA, Data analysis and Stakeholder in FDA, Java and JS in Palantir). This is a presentation issue in the diagnostic tool only; engine output is correct.

**Disclosed limitations:**

- **Stakeholder management matches broadly** on "stakeholders" (FDA: "explain analytical findings to stakeholders" → required).
- **IRE Payments** comes from an impact sentence introduced by "your work".
- **Section headings don't carry over** to cue-less bullets.
- **Track phrase list:** synonyms outside it (e.g. "SWE") won't match.
- **Track dimension** still uses title-token overlap: "operations" → 0.33 for IRE and FDA.
- **Experience matching is conservative,** so real experience worded outside the vocabulary or role list earns no credit. It is labelled insufficient evidence, not a gap.
- **Absence can't be proven.** A Stripe cohort statement, if one exists, would not be visible in bounded output.

**Recommendation: PASS with disclosed limitations.**

- **All acceptance checks in §11 are met on real data,** and the privacy gate passes.
- **No eligibility or privacy blocker remains.**
- **R-1 and R-2 are minor** and can be fixed locally without another hosted run.
- **Alternative:** if the owner prefers R-1 fixed first, keep CONDITIONAL PASS until a local fix and macOS validation are done.
- **Status remains CONDITIONAL PASS until the owner decides.**

## 13. Owner decision — P3-B FINAL PASS (2026-10-31)

**Decision.** P3-B is approved as FINAL PASS with documented limitations, on the basis recorded in §12.

**Scope.** Accepted scope and the distinction from hosted operational readiness are in `P3A_PHASE_GATE.md` §10.

**Backlog.** R-1 (more requirement wording, e.g. "comfort with developer tools") and R-2 (the diagnostic should distinguish first mention from the final merged classification) are non-blocking improvements. The disclosed limitations remain backlog items:

- finite phrase vocabularies;
- requirement headings not inherited;
- track synonyms;
- conservative experience matching;
- provisional soft-fit weights.

**Interpretation rule.** A low evidence-based fit score is never proof of low candidate ability.

**Unchanged.** All earlier sections and evidence files are unchanged.
