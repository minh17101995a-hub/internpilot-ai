# 55 · C3: the owner's review of the first CVs, and five improvement proposals

26 Nov 2026 · local branch `p44/gate-d-tooling` (not pushed) · recorded at the owner's request ("Please formally close
C2 and prepare C3"), from the P4.4 session's analysis · **proposals only, for the owner's approval.** No code, weights,
profile, registry or evidence changed, and nothing was run.
- **The content rule:** positions and categories only. No employer, title or job ID apart from Stripe; no CV content;
  no posting text (where a posting's wording matters, it is described, not quoted).
- **Code references** are to the reviewed export `bcab860` (`build/p52-item4/bcab860/agents/src/internpilot/`). The
  builder checked each one, read only (section 9).

## 1. Outcome

- **C2 is closed** (report 54, section 26). C3 now has two parts:
  - the owner's private review of the two CVs (section 3);
  - five improvement proposals from C2's findings, each for the owner's separate approval (sections 4 to 8).
- **Proposed order:**
  1. findings 3 and 4, the parser misreads and the smallest;
  2. then finding 1;
  3. then finding 2 (i) if possible, otherwise 2 (ii);
  4. then finding 5.
- **Any code change** needs a new export, new pins and a review before another run.
- **Nothing clears a hold automatically, and no eligibility rule is weakened.** Each proposal keeps hard failures and
  genuine conditions blocking, and names its acceptance tests.

## 2. The owner's words

Pasted in the P4.4 session; received before 17:27 (+08), when the P4.4 session checked the time with `date`. Quoted
verbatim, with employers bracketed.
- "I accept the C2 execution results. The run successfully processed eight real internship postings, generated two CVs
  for [postings 6 and 3], and passed all technical and privacy checks. Please formally close C2 and prepare C3."
- **Findings to investigate:**
  1. [posting 1] held on the credit-bearing condition, despite the owner's confirmation;
  2. Microsoft Office in the profile but not representable in the registry;
  3. [posting 5]'s LLM skill hold, mandatory versus preferred;
  4. [posting 7]'s "one or more of" tools requirement and OR conditions;
  5. "a minimal owner-resolution workflow for held opportunities, especially those scoring 80 or above."

  For each: the root cause, current versus expected behaviour, the business impact, the minimum correction, whether it
  needs code, profile or registry changes, and acceptance criteria.
- "Do not automatically clear holds or weaken eligibility rules."
- **C3:** "I will manually review the [two] CVs for factual accuracy, JD alignment, achievement selection, writing
  quality, readability and application readiness. Keep both CVs and their records private."
- "Do not modify code, scoring weights or candidate evidence until I review the findings and approve the proposed
  changes. Do not execute another C2 run, contact production, send emails, submit applications, push GitHub or deploy.
  Stop after C2 closure and the C3 improvement proposal."

## 3. C3, part one: the owner's private review of the two CVs

- **What the owner reviews:** CV `4f6c750f9a64` and CV `62a09688e3f3` (report 54, section 25), for factual accuracy,
  JD alignment, achievement selection, writing quality, readability and application readiness.
- **Where they stay:** both CVs and their records stay private, in `c2_run/20261126T091811Z`.
- **How it is recorded:** as report 52, section 8 says, the owner reports a decision in their own words, and a report
  records it. No CV content enters git.
- **Known before the review:** neither CV states Microsoft Office (finding 2).

## 4. Finding 1: the credit-bearing hold (posting 1, score 71.2)

**Root cause:** the owner's fact is only in the profile's provenance (free text), which no code reads.
- `ScreeningProfile` has no field for it (`extra="forbid"`, `screening/profile.py`).
- `screening/requirements.py:104-106`: `_SCHOOL` puts "credit-bearing" in one pattern with endorsement letters, leave
  of absence and "for academic credit".
- `screening/requirements.py:372-377`: any match returns R-SCHOOL unknown, blocking, without reading the profile.

**Current versus expected:**
- **Current:** a posting that mentions credit-bearing status is always held.
- **Expected:**
  - a confirmed credit-bearing status turns a credit-only condition into a non-blocking note;
  - endorsement letters and leave of absence stay blocking;
  - duration stays separate.

**Impact:**
- Posting 1 would move to the review band (71.2: shortlisted, no automatic CV).
- Credit-bearing wording is common in Singapore postings, so future roles would otherwise be held needlessly.

**Minimum correction: code and profile.**
- An optional profile field for the owner's credit-bearing status (`owner_confirmed`, `documented` or `unknown`). It is
  left out of `sha256()` when unknown, so existing fingerprints stay as they are.
- Split `_SCHOOL` into a credit group and an endorsement-and-leave group. A credit-only match with a confirmed status
  gives a non-blocking condition.
- A new profile version that sets the field, with the owner's 26 Nov provenance.
- R-PERIOD is untouched, and there is no six-month rule.

**Acceptance:**
- credit-only with the status unknown: blocking, unchanged;
- credit-only with the status confirmed: non-blocking;
- an endorsement letter or leave of absence: blocking, even when confirmed;
- the fingerprints `ff97e87b…` and `9def8412…` unchanged;
- no duration inference: posting 1's 16 to 24 weeks is not called compliant;
- the whole suite passes;
- the offline preview: posting 1 clear, so in the review band; the other 7 unchanged.

## 5. Finding 2: Microsoft Office can't reach the registry

**Root cause:**
- `cv/registry.py` approves an entry only through a source of kind `owner_submitted` or `owner_approved`, which is a CV.
  No kind exists for an owner's dated statement.
- Skills reach a CV only as one whole reviewed block: QA check A9 (`cv/qa.py:181`) and the block choice in
  `cv/tailor.py:157-170`.
- No approved block states Office.

**Current versus expected:**
- **Current:** the profile's Office cleared posting 3's eligibility, but posting 3's CV cannot state Office.
- **Expected:** an owner-confirmed tool can appear on a CV through approved evidence, without inventing a source CV.

**Impact:** CVs for roles that ask for Microsoft Office (posting 3) can't show it, so their JD alignment is weaker.

**Minimum correction, in order:**
- **(i) Registry only.** If one of the six submitted CVs not yet imported states Office (the registry note lists them),
  import it as an `owner_submitted` source. Only the owner knows: the P4.4 session opens no CVs.
- **(ii) Otherwise, code and registry.**
  - A source kind for a dated owner statement, which can approve a skills block only: never statements or summaries.
  - One new skills block, with wording the owner approves.

**Acceptance:**
- the registry validates;
- Office appears only through an approved block (A9);
- A10 passes;
- Excel stays "Intermediate";
- the new kind cannot approve achievement statements (a test);
- the previous registry version is kept;
- a later CV for posting 3 states Office and passes 19 of 19.

## 6. Finding 3: posting 5's LLM hold (score 81.2), mandatory versus preferred

**Root cause: a parser misread, not the posting's requirement list.**
- The mandatory skill "LLM development / prompt engineering" comes from a responsibility bullet. The bullet starts with
  an imperative verb, mentions LLMs, and ends with the noun "needs".
- The imperative cue is missed:
  - `eligibility/skills.py:73`: `IMPERATIVE_START` is anchored at the start of the line, and the statement keeps its
    "- " list marker;
  - the run's own `text.html_to_text` (`text.py:46-47`) also writes "- " for list items, so real job-board data has it
    too.
- `REQUIRED_CUES`' `need(s|ed)?` (`eligibility/skills.py:66`) then matches the noun "needs". That makes the line
  "required", and so the skill mandatory. Without the marker, the same mention is a "responsibility", and so "expected".
- **The posting's real requirement list goes unread.**
  - The posting has no preferred section. Its requirements sit under a heading that `_HEAD_REQUIRED`
    (`screening/statements.py:36`) does not recognise, so those bullets are read as context.
  - Its line on using AI tools gets no level, and isn't checked at all.

**Current versus expected:**
- **Current:** R-SKILL blocking.
- **Expected:** responsibilities never create mandatory skills.

**Impact:** an 81.2 role is held, so an automatic CV is missed.

**Minimum correction: code.** Strip a leading list marker before cue detection; optionally, limit "need(s)" to verb uses.

**The P4.4 session's in-memory estimate** over the 8 postings:
- only posting 5 changes: R-SKILL from blocking to pass, and both skills from mandatory to expected;
- posting 5 would then be clear at 81.2, so it would get an automatic CV.

**Known limit:**
- The posting's real "AI-builder" asks (prototypes, demos, a builder presence) are not technical keys. They stay the
  owner's judgement.
- Recognising that heading would also need "use of LLMs" mapped to tool use. Propose it only together with that mapping.

**Acceptance:**
- "- Drive …" gives a responsibility (a test);
- "• " and "* " markers too;
- "enterprise needs" is no longer a requirement cue (if that option is adopted);
- the preview changes only posting 5;
- the whole suite passes.

## 7. Finding 4: posting 7's "one or more of" (score 73.6)

**Root cause:**
- `technical_needs` (`screening/requirements.py:305`) judges each skill mention on its own, through `mention_level`
  (line 317).
- `mention_level` sees "familiarity with" as a required cue (`eligibility/skills.py:67`).
- `EXAMPLE_CUES` (`eligibility/skills.py:82`) covers "such as", "e.g.", "including" and "like", but there is no group
  for alternatives.
- So "one or more of: A, B, C" makes every listed tool mandatory (an AND). Several unmet tools block, even though two
  listed tools are verified.
- The parser does not handle OR conditions.

**Current versus expected:**
- **Current:** R-SKILL blocking.
- **Expected:** an OR group is met if any listed tool is verified. If none is, the group is one blocking item, not one
  per tool.

**Impact:** a well-aligned role is held. Posting 7 would otherwise be in the review band.

**Minimum correction: code.**
- Detect alternative cues after a required cue: "one or more of", "at least one of", "any of", "either … or".
- Make the listed tools a group: met if any one is met, with the unmet ones reported as examples.

**Acceptance:**
- posting 7's statement is met (through a verified tool);
- "one or more of: SQL, Python", with neither verified, is blocking;
- "SQL and Python" is unchanged: both mandatory;
- "such as" examples are unchanged;
- the preview: posting 7 clear, so in the review band; the others unchanged;
- the whole suite passes.

## 8. Finding 5: an owner-resolution workflow for held roles

**Root cause:**
- The state machine already has owner overrides (`pipeline/state.py:74-77`): `NEEDS_CONFIRMATION` to `SHORTLISTED`,
  and `ARCHIVED` to `SHORTLISTED`, each with a written reason. Hard failures can never be overridden (line 11).
- But no local tool records the owner's decision (report 52, section 8: "No local tool records decisions").

**Current versus expected:**
- **Current:** holds stay held run after run, even at 82.3 (posting 2) and 81.2 (posting 5).
- **Expected:** the owner resolves each open point explicitly, and the run then routes normally.

**Impact:** the best-scoring held roles never reach a CV.

**Minimum correction: code.** A small owner-run helper with a trace, which applies the existing override.
- **Input:** the key; the action (shortlist or reject); the check IDs resolved; a written reason; and the basis
  (employer confirmation, an owner fact, or the owner accepting the gap).
- **It refuses** if:
  - the state isn't `NEEDS_CONFIRMATION` (or `ARCHIVED`, per the existing list);
  - the posting is `INELIGIBLE`;
  - a blocking check is not named;
  - the evaluation hash is stale.
- **It writes** an append-only event. A CV is owed only if the score is 80 or more, within the cap of 3.
- **The review queue** lists held roles by score, 80 or more first, each with its blocker and what resolves it.
- **Candidate facts** go to the profile or the registry instead (as in findings 1 and 2), never into an override.

**Acceptance:**
- an override needs the owner, a reason and named check IDs;
- `INELIGIBLE` is refused;
- a JD change re-evaluates. The builder must confirm that the run doesn't silently re-hold an overridden role whose JD
  is unchanged, or adjust it;
- a fixture like posting 2 gets its CV on the next run;
- the whole suite passes;
- no submission path is touched.

## 9. The builder's check of the code references (read only, the export `bcab860`)

| Reference | What it shows |
|---|---|
| `screening/profile.py:37, 46` | `extra="forbid"`: no field for the credit-bearing fact |
| `screening/requirements.py:104-106` | `_SCHOOL`: credit-bearing, school-endorsed, endorsement or support letters, leave of absence, "for academic credit" in one pattern |
| `screening/requirements.py:372-377` | any `_SCHOOL` match returns R-SCHOOL unknown, blocking; the profile is not read |
| `cv/registry.py:22, 97, 154` | source kinds `owner_submitted`, `owner_approved`, `prepared`; only the first two make an entry approved |
| `cv/qa.py:181` | A9: the skills section is one reviewed block, ending with the languages line |
| `cv/tailor.py:157-170` | the skills block is chosen whole, from approved blocks |
| `eligibility/skills.py:66-67` | `REQUIRED_CUES` includes `need(s\|ed)?` and `familiar(ity)? with` |
| `eligibility/skills.py:73` | `IMPERATIVE_START` is anchored at the start (`^`) |
| `eligibility/skills.py:82` | `EXAMPLE_CUES`: "such as", "for example", "for instance", "including", "like", "e.g."; no alternatives group |
| `text.py:46-47` | list items are written with a "- " marker |
| `screening/statements.py:36` | `_HEAD_REQUIRED` is here (also `screening/language.py:94`), not in `requirements.py` |
| `screening/requirements.py:305, 317` | `technical_needs` judges each mention through `mention_level` |
| `pipeline/state.py:11, 74-77` | an override needs a written reason and never lifts a hard failure; `(NEEDS_CONFIRMATION, SHORTLISTED)` and `(ARCHIVED, SHORTLISTED)` are listed overrides |

- **Every reference matches.** The P4.4 session gave no file for `_HEAD_REQUIRED`; it is in `screening/statements.py`.
- **Not checked by the builder:** the in-memory estimates (finding 3's and the previews), which need the private
  postings and profile.

## 10. What stays unchanged until the owner approves

- The code and the scoring weights.
- The profile (`9def8412…`), the registry (`2026-11-26.1`), the history (`2026-11-26.1`) and the postings file.
- The export and every pin.
- No C2 run, no production contact, no emails, no submissions, no push and no deploy.

## 11. Files

- **Changed:**
  - this report;
  - report 54 (section 26: C2 closed);
  - `docs/v2/43_MINIMAL_GO_LIVE_PLAN.md`;
  - `docs/v2/README.md`.
- **Nothing outside git changed.** The builder ran only read-only `grep` and `sed` on the export's code.

## 12. The owner's approval and the implementation (26 Nov 2026)

**Recorded from the P4.4 session's message.** Sections 1 to 11 stay as written.

**The owner's words,** pasted in the P4.4 session and received before 17:35 (+08), when the P4.4 session checked the
time with `date`. Quoted verbatim, with employers bracketed by posting number:
- "I accept the C2 closure and root cause analysis. I approve the five proposed improvements, together with a revised CV
  generation policy."
- **Policy:**
  - "Score >= 80: High Priority — Generate CV. Score >= 65 and < 80: Medium Priority — Generate CV. Score >= 50 and < 65:
    Exploratory — Generate CV. Score < 50: Archive."
  - "Increase the configurable daily CV generation cap from 3 to 10 for my active internship search period."
  - "Keep all relevance scoring weights unchanged."
  - "Prioritize higher-scoring eligible opportunities when the daily cap is reached."
  - "Do not regenerate existing valid CVs unnecessarily. Use the existing deduplication and versioning mechanisms."
- **Credit-bearing:** "Introduce the optional structured credit-bearing profile field." "Record my explicit confirmation
  on 26 November 2026." "Separate credit-bearing requirements from endorsement letters and leave-of-absence
  requirements." "Preserve backward compatibility and previous profile fingerprints." "Keep internship duration as a
  separate consideration."
- **Office:** "I explicitly confirm that I am proficient in Microsoft Office. My Excel proficiency remains
  Intermediate." "Prefer a reusable, dated owner-confirmed evidence source rather than relying exclusively on previously
  submitted CVs." The new source must "Support explicitly approved skills statements only. Never authorize employment
  achievements, metrics or unsupported qualifications. Preserve evidence provenance. Require approval of any newly
  composed skills block. Remain compatible with A9 and the existing CV quality checks." "Proposed approved wording:
  'Microsoft Office; Microsoft Excel (Intermediate)'. Do not infer VBA, macros, advanced Excel or other specialized
  capabilities."
- **Parser, [posting 5]:** "Normalize leading bullet markers before requirement classification." "Distinguish
  responsibility statements from mandatory qualifications." "Recognize 'Skills for Success' as a qualifications
  heading." "Distinguish hands-on use of LLM tools from LLM development or training." "Use only verified candidate
  skills and evidence." "Preserve genuine mandatory requirements." "Do not clear [posting 5] solely by ignoring its
  actual qualifications section."
- **Parser, [posting 7]:** "Implement alternative skill-group logic for: One or more of. At least one of. Any of.
  Either ... or." "Require at least one verified match for an OR group." "Preserve existing AND requirements,
  example-list handling and mandatory skill checks."
- **Owner resolution:** "Explicit owner decision. Posting identity and fingerprint. Specific unresolved check IDs.
  Written reason and supporting basis. Append-only audit history. Reassessment when the posting changes. Persistence
  across subsequent runs." "Never allow an override of hard eligibility failures or genuine mandatory qualification
  gaps." "Owner acceptance of a non-mandatory gap must not be represented as a candidate skill." "Resolved opportunities
  can enter CV generation at the new threshold of 50, subject to all remaining checks."
- **Testing:** "Preserve the original C2 run as the baseline. Implement the changes in small, reviewable commits." The
  tests to cover; "Run the full regression suite and an offline preview using the same eight real C2 postings."
- **Expected, "subject to genuine eligibility":** [6] CV-ready; [3] CV-ready with approved Office evidence; [5], [7] and
  [1] potentially CV-ready; [2] keeps the unresolved degree condition; [4] keeps genuine qualification gaps; [8] remains
  ineligible. "Do not manipulate eligibility or scoring to force these outcomes. Report actual results and explain any
  differences."
- "Approved: local implementation, the confirmed profile and evidence updates, automated tests, offline previews and
  local commits. Not approved: another real C2 execution, production access, application submissions, email sending,
  GitHub push or deployment. Stop after implementation, regression testing and independent review. My review of the
  original [two] CVs' content remains separate and must not be marked complete without my explicit acceptance."

**The split of work** (the P4.4 session's message):
- **The builder:** code, synthetic tests, docs, the frozen copy, the helper and the command blocks; local commits only;
  nothing under `private/` beyond names.
- **The P4.4 session, afterwards:**
  - the private updates with the new models;
  - the offline preview on the eight real postings;
  - an independent review.

**The owner's review of the two CVs' content stays open** (section 3). Nothing here marks it complete.

**The state before the work:**
- the branch at `c4e063d`, its code identical to the reviewed export `bcab860` (`a772de79…`, 79 files);
- the worker suite at 1,170 passed, 35 skipped, 0 failed.

## 13. The commits

| Commit | Scope |
|---|---|
| `cd0d072` | (1/5) the CV policy bands and a cap of ten (`pipeline/policy.py`, `pipeline/run.py`, `cli/daily_run.py`; tests) |
| `40012bf` | (2/5) the optional credit-bearing status, and credit conditions split from endorsement and leave of absence (`screening/profile.py`, `screening/requirements.py`; tests) |
| `059bb5e` | (3/5) owner-confirmed skills evidence, exact-lines approval, the composer, and tool-aware block choice (`cv/registry.py`, new `cv/compose.py`, new `cli/compose_skill_blocks.py`, `pipeline/run.py`; tests) |
| `282244e` | (4/5) requirement parsing: list markers, duties, the noun "needs", "Skills for Success", LLM use, OR groups (`screening/statements.py`, `eligibility/skills.py`, `screening/requirements.py`; tests) |
| `69508b9` | (5/5) owner resolutions (file, screening, run, CLI) and new CV versions only on changed content (new `pipeline/resolutions.py`, new `cli/owner_resolve.py`, `screening/decision.py`, `pipeline/run.py`, `cv/package.py`, `cli/daily_run.py`; tests) |
| `88634d9` | fix: `--root` for the two owner CLIs, so they work from a frozen export (found by the helper v3 rehearsal, section 19); tests. **The final code commit** |

- Every commit passed the whole suite, `ruff` and `mypy --strict`.
- Every commit was scanned with both addresses (staged and range): no findings, no ref-shaped tokens, no binary files.
- All fixtures are synthetic. Posting wording is paraphrased: no real posting text, name or CV content is in git.

## 14. What changed, finding by finding

**Policy (the owner's revised policy):**
- `Policy(high_min=80, medium_min=65, exploratory_min=50, max_cv_packages_per_run=10)`, with `band(score)`.
- **Clear postings:** at 50 or more → `SHORTLISTED` with a CV, the band named in the reason; below 50 → `ARCHIVED`.
- **Held postings:** wait for the owner at 50 or more; archived below 50.
- **Unchanged:** ineligible, duplicate, closed, owner-excluded and unverified postings.
- **The cap order** is unchanged (score, then first seen, then key) and counts CVs already made that day.
- **The report** records planned CVs by band (`cv_bands`). The daily-run CLI defaults to `--max-cv 10`.
- **The weights** are untouched.

**Finding 1, credit-bearing:**
- **The field:** `credit_bearing` (`owner_confirmed`, `documented` or `unknown`; unknown by default) in the profile and
  the constraints. It is left out of the fingerprint while unknown, as `experience_years` is.
- **The anchor:** the synthetic profile keeps the export's fingerprint `fed8c277…`. By the same rule, `ff97e87b…` and
  `9def8412…` cannot change; the P4.4 session can confirm that on the private files.
- **The school check splits:**
  - a credit-only condition blocks while the status is unknown;
  - with a recorded status it becomes a non-blocking note that names the basis, and says the duration is checked
    separately;
  - an endorsement letter or a leave of absence always blocks.
- **R-PERIOD is untouched;** there is no six-month rule.

**Finding 2, Microsoft Office:**
- **A source kind `owner_confirmed`:** a dated owner statement, quoted, with no file.
- **What it can back:** skills blocks only. A statement or summary citing it fails validation.
- **Approval:** a block citing it is approved only with an approval record (owner, date, SHA-256 of its exact lines).
- **Wording:** such a block may not mention VBA, macros or advanced Excel.
- **Fingerprints:** unset optional fields stay out of the registry fingerprint (the synthetic registry keeps
  `e076b2e5…`).
- **The composer** (section 16) proposes blocks; it writes nothing.
- **The CV terms** gain `tool:<skill>` tags for verified tools the posting asks for. So the planner prefers an approved
  block that shows such a tool, and a posting without the ask keeps its original block.
- **QA checks A9 and A10** are unchanged.

**Finding 3, parsing (posting 5):**
- **List markers** (-, •, –, *, ·) are stripped before heading, cue and imperative detection.
- **"need"** is a requirement cue only as a verb; the noun ("business needs") is not.
- **A duty never makes a skill mandatory:** an imperative bullet, or a statement in a responsibilities section. A
  statement under a requirements heading still does.
- **"Skills for Success"** and close variants are a qualifications heading.
- **A bare "LLM(s)" mention** is tool use, met by verified Generative AI tools, only when a usage cue comes before it
  and no development cue does. Building, training, prototyping, fine-tuning, deploying, prompt engineering or RAG
  stays development.
- **Genuine mandatory items stay mandatory.** A posting-5-like fixture's qualifications section is read, and a genuine
  gap in it still blocks.

**Finding 4, OR groups (posting 7):**
- **The cues:** after a requirement cue, "one or more of", "at least one of", "any (one) of" and "either … or" make the
  listed skills one group.
- **Met** when any member is verified: the others become alternatives, recorded as examples with a note.
- **With none verified,** the group is one blocking item.
- **Unchanged:** AND lists, "such as" examples, and a standalone requirement elsewhere in the posting.

**Finding 5, owner resolution:**
- **The file and its CLI** (section 17).
- **Screening:**
  - a matching `resolve` entry (same posting key, same JD snapshot) turns the named blocking unknowns into conditions
    marked "resolved by you on <date> (<id>; <basis>)";
  - nothing is written to the profile or the evidence.
- **The run:**
  - a posting's own entries join its evaluation inputs, so a new decision is acted on, and a changed posting is
    assessed again;
  - `reject` is an owner state change to `REJECTED_BY_OWNER`, applied once;
  - `redraft_cv` is described in section 18.
- **Persistence:** the file persists across run folders.

## 15. Tests and commands

**The worker suite**, under a clean environment:
- Command: `env -i HOME LC_ALL=en_US.UTF-8 PATH=/usr/bin:/bin PYTHONPATH=<worktree>/agents/src PYTHONDONTWRITEBYTECODE=1
  <venv python> -B -m pytest agents/tests`.
- **Before:** 1,170 passed, 35 skipped, 0 failed.
- **After `88634d9`, the final code commit:** 1,259 passed, 35 skipped, 0 failed (1,257 after `69508b9`).
- **The skips:**
  - the private real-posting test, which reads the worktree's own empty `private/`;
  - the local-PostgreSQL and hosted tests;
  - the rendering tests that need Node with `docx` beside the worktree's builder.

**The new tests, against the owner's list:**

| The owner's item | Where |
|---|---|
| Score boundaries 49.9, 50, 64.9, 65, 79.9, 80 | `test_c3_policy.py::test_score_boundaries`; `test_policy_and_identity.py` |
| Daily cap enforcement and score-based priority | `test_c3_policy.py` (cap of ten across bands, ties, CVs already made today); `test_daily_run.py` (eleven postings: ten CVs, the eleventh the next day) |
| Duplicate CV prevention | `test_c3_resolutions.py` (no second CV across run folders; none made again without a request; a redraft refused when unchanged) |
| Credit-bearing confirmed and unconfirmed | `test_c3_credit_bearing.py` |
| Endorsement and leave of absence | `test_c3_credit_bearing.py` (block even when confirmed) |
| Owner-confirmed skills evidence restrictions | `test_c3_owner_evidence.py` |
| Responsibility versus qualification | `test_c3_parser.py` |
| OR versus AND skill groups | `test_c3_parser.py` |
| Owner-resolution persistence and invalidation | `test_c3_resolutions.py`; `test_v2_cli.py` (the daily-run CLI reads the file, and refuses a tampered one) |
| High-scoring ineligible postings | `test_c3_policy.py`; `test_c3_resolutions.py` |
| Previously submitted applications | `test_c3_resolutions.py` (a possible repeat stays held whatever is resolved; duplicates are skipped) |
| Backward compatibility | the profile and registry fingerprint anchors; old state files load (new fields default) |

**Tests changed because they encoded the 18 Nov policy or the old statement text:**
- `test_policy_and_identity.py`: thresholds, cap, validation;
- `test_daily_run.py`: the planned count is 3 (not 2); the default cap is 10;
- `regression/cases.json`: the synthetic sales case is now in the medium band with a CV;
- `test_real_wording_patterns.py`: statement text without its list marker.

No other existing test changed.

**The earlier rehearsals, re-run unchanged against their pinned exports:**

| Rehearsal | Result |
|---|---|
| Report 53 (T1, T2) | 30 of 30 scenarios, 131 of 131 checks |
| Report 54 (C2 v2) | 16 of 16 scenarios, 160 of 160 checks |
| Report 52 (C1, C2 v1) | 33 of 35 scenarios, 330 of 334 checks |

- **The two report 52 failures are environmental,** not code:
  - scenario C2-A ("the tools missing") and C2-H ("LibreOffice missing") assume the document tools are absent;
  - since T1 and T2 installed them, C2-A rendered 3 synthetic CVs, and C2-H found LibreOffice;
  - that export and helper are unchanged.
- **A deviation, caused by that re-run:**
  - report 52's helper (C2 v1) runs LibreOffice without the sandbox and with its default profile. So the re-run created
    `~/Library/Application Support/LibreOffice/4` (49 files) at 18:56:20 today;
  - the data was synthetic, and no LibreOffice process was left;
  - whether LibreOffice tried the network during those conversions is unknown (no sandbox, no log);
  - the builder did not remove the folder. Moving it to the Trash restores the earlier state, and that is the owner's
    call: `mv "${HOME}/Library/Application Support/LibreOffice" "${HOME}/.Trash/"`;
  - **the lesson:** report 52's rehearsal must not be re-run on this Mac now that the tools are installed.

## 16. The composer's interface (for the P4.4 session's private update)

**The functions** (`internpilot.cv.compose`):
- `compose_office_blocks(registry, source_id, wording=DEFAULT_WORDING)` returns `(candidates, skipped)`. It raises
  `ValueError` when `source_id` is not an `owner_confirmed` source, or the wording does not name Microsoft Office, or it
  mentions VBA, macros or advanced Excel.
- `composition_report(registry, source_id, wording)` returns the same as a JSON-ready dictionary.
- `DEFAULT_WORDING` is the owner's approved wording: "Microsoft Office; Microsoft Excel (Intermediate)".

**The rule:**
- for each approved block, in registry order, the first Excel mention in a non-Languages line (with any level in
  brackets) is replaced by the wording;
- the candidate's id is `<base id>+office`; its tags are the base's plus `tool:Microsoft Office`; its sources are the
  base's plus the owner-confirmed source; its status is `pending_review`;
- a base is skipped, with the reason, when it already states Microsoft Office, mentions VBA, macros or advanced Excel,
  has no Excel mention, or its composed id is taken.

**The CLI** (prints JSON on stdout; writes nothing; refuses a registry outside `private/`):

```
python -m internpilot.cli.compose_skill_blocks --registry private/internpilot2/evidence_registry.json --source-id <id> [--wording "..."] [--root <repository>]
```

The output holds `registry_version`, `registry_sha256`, `source_id`, `wording`, and `candidates`: each candidate has
`base_id`, `block` (ready to add as `pending_review`), `lines_sha256` and an `approval_template`. It also lists
`skipped`, each with its reason.

**The steps for the private update:**
1. Keep the current registry version byte-identical.
2. In the new version, add the source: `{"id": "<id>", "label": "...", "kind": "owner_confirmed", "dated": "2026-11-26",
   "statement": "<the owner's words, quoted>"}`.
3. Run the composer.
4. Show the owner each candidate's exact lines.
5. Add only the blocks the owner approves, with `"status": "approved"` and `"approval": {"owner": "...", "approved_on":
   "YYYY-MM-DD", "lines_sha256": "<as printed>"}`. Any other block stays `pending_review` or is left out.
6. Validate with the loader.

**A check for the private update:** if the registry's `forbidden_patterns` name Microsoft Office, QA check A10 fails any
CV that uses the composed block. Those patterns are the owner's content, to adjust only on the owner's word.

## 17. The owner-resolutions file and its CLI

**The file:** `private/internpilot2/owner_resolutions.json`, holding `{"schema_version": "1.0", "file_version": <number of
entries>, "entries": [...]}`. Each entry:

| Field | Meaning |
|---|---|
| `id` | `res-0001`, `res-0002`, … in order |
| `kind` | `resolve`, `reject` or `redraft_cv` |
| `posting_key` | the job key |
| `snapshot_sha256` | the JD snapshot the decision was made on. A changed posting no longer matches |
| `check_ids` | `resolve` only: the blocking checks settled |
| `basis` | `resolve` only: `employer_confirmation`, `owner_fact` or `owner_accepts_gap` |
| `reason` | in the owner's words (10 or more characters) |
| `owner`, `decided_on` | who decided, and the date (YYYY-MM-DD) |
| `prev_sha256`, `entry_sha256` | the chain: an edited, removed or reordered entry makes the file fail to load |

**Resolvable checks and their bases:**

| Check | Bases |
|---|---|
| R-PERIOD, R-COHORT | `employer_confirmation`, `owner_fact`, `owner_accepts_gap` |
| R-DEGREE, R-SCHOOL, R-ACADEMIC, R-CLEARANCE, R-AUTH, R-ROLE | `employer_confirmation`, `owner_fact` |
| R-LOCATION | `employer_confirmation` |

**Never resolvable here:** R-SKILL, R-EXPERIENCE, any failed check, the language gate, an exclusion-list match, a stale
posting, and a possible repeat of a submitted application.

**The CLI** (`python -m internpilot.cli.owner_resolve`):

```
python -m internpilot.cli.owner_resolve --state private/internpilot2/c2_run/<stamp>/state.json \
    --resolutions private/internpilot2/owner_resolutions.json --key <job key> --kind resolve \
    --checks R-DEGREE --basis employer_confirmation --reason "<why>" --decided-on YYYY-MM-DD [--write] [--root <repository>]
```

- **What it checks,** against the latest state:
  - the key exists;
  - the posting is unchanged since its last evaluation;
  - `resolve`: the role is held, every blocking check is named, and each check is resolvable with the basis given.
    It refuses a hard failure, or a hold that includes R-SKILL;
  - `reject`: the state allows it;
  - `redraft_cv`: a CV is waiting for review.
- **What it does:** it prints the entry, and appends it only with `--write` (an atomic replace, mode 600). It never
  changes the state, the profile or the registry.
- **From a frozen export:** both CLIs need `--root <repository folder>`, so paths are checked against that repository's
  `private/`.
- **Where the file is read:** the daily run takes `--resolutions <path>`, and helper v3 takes `--resolutions <file name>`.
- **One order matters:** a `resolve` decision needs an evaluation by this version, because older states do not record
  their blocking check ids. So resolutions for the eight postings can be recorded only after the first run on this code.

## 18. CV versions: what happens to postings 3 and 6

- **The rule.**
  - A CV waiting for the owner's review is never made again automatically: the state machine allows the move back to
    `CV_DRAFTED` only as an owner override.
  - A new version is made only when the owner records `redraft_cv`, and the CV's content fingerprint differs from the
    latest version's.
  - The fingerprint, `cv_content_sha256`, covers the template and the designed content of the base plan: its
    statements, skills block, summary and headings, with their exact text.
  - An unchanged CV is refused, and the reason is recorded.
  - A version made before fingerprints existed, such as C2's, has none. An explicit request then makes the new version:
    the owner decides.
- **Posting 6:** without a request, it is never made again, whatever the profile or registry change. That is the
  expected outcome.
- **Posting 3:**
  - its v1 lacks Microsoft Office. Once the owner approves a composed Office block (section 16), the owner records
    `redraft_cv` for posting 3;
  - the next run then makes v2: posting 3 asks for Microsoft Office, so the planner picks the approved composed block
    through its tool tag, and QA runs as usual;
  - "[3] CV-ready with approved Office evidence" therefore needs that one owner decision.

## 19. Helper v3, its rehearsal and the fresh export

**The fresh frozen export:**
- `build/p52-item4/88634d9`: `agents/src` and `packages/cv-builder` of the final code commit, made by `git archive`.
- 83 files (the 79 before, plus the 4 new modules); no bytecode caches.
- Digest `2079e295e8aab2c25fce44ba975600085f78d57ab3450a502e0f91490d910d22`, computed as the helpers do. The same code
  gives `a772de79…` for `bcab860`.
- It lives inside `build/p52-item4`, so `docx` resolves from T1's folder.
- An intermediate export, `build/p52-item4/69508b9` (`e049d1bd…`), is superseded and not to be used: the pinned digest
  refuses it.

**Helper v3:**
- `build/p52-item4/helper/c2_daily_run_v3.py`, 659 lines, SHA-256
  `1c5a4c3f22947469b0d491b826edf494619b743f87db812b95566602b5b26120`. The same file is in the notes folder `p55-c3/`.
- It is C2 v2 (report 54, appendix A) with these changes:
  - the CV cap may be up to 10;
  - `--expect-profile-sha` is required;
  - an optional `--resolutions <file name>`, whose chain the helper checks before the run; the trace records its hash
    and its entry count by kind;
  - `--seed-trace` replaces V2's folder as the seed:
    - the last completed run's `state.json` and `cv/` folder are checked against that run's trace (`state.json`
      hash, CV file hashes, the CV records' check IDs), then copied into the new run folder;
    - so CVs already made are known and not made again, and each run folder holds the whole current state;
    - the seed folder is checked again after the run;
  - the trace is named `c3-daily_<stamp>` and records the run folder, so the next run can seed from it;
  - the run report's bands, applied resolutions and decision outcomes go into the trace as counts and fixed outcome
    strings.
- **Unchanged:** the sandbox, the environment check, the tripwire, the probes, the process-group end and the sweep.

**The rehearsal** (`p55-c3/rehearse_c2v3.py`, `f34f9313…`):
- Synthetic data, the new export, the pinned sandbox profile, and the installed LibreOffice.
- **14 of 14 scenarios, 144 of 144 checks:**

| Scenario | Result |
|---|---|
| A: cap 10, real CVs | completed: 5 CVs (the five clear postings), each passing 19 of 19 checks; the held posting waits; bands recorded; LibreOffice's profile only in the run folder |
| B: a chained run seeded from A's trace | completed: no CV made again; A's folder unchanged; A's CVs carried into the new folder |
| C: a resolution recorded with the owner CLI, then a run | completed: the resolved posting's CV made; the resolution applied; the trace records the file by hash and count only |
| D: a redraft request for an unchanged CV | completed: no CV; outcome "not applied: the CV content would not change" |
| E: time limit 4 s | stopped: the group ended, nothing left running, the sandbox proof kept |
| F, G: a permissive or unpinned sandbox profile | refused |
| R01 to R07: a switch on; a wrong export digest; a seed folder that differs from its trace; a seed run not completed; the cap raised to 11; a tampered resolutions file; a profile whose fingerprint differs | refused |

- **Every scenario also checked:** the trace holds no fact, posting text, employer, title, candidate name, CV file name or
  home path; the seed folder is unchanged; the helper writes only its run folder and its trace; nothing new in
  `~/Library`.

**Found and fixed by the rehearsal:**
- **A privacy defect in the first helper v3 draft:** the trace recorded the seed's files keyed by path, and CV file paths
  name the candidate, the employer and the role. The trace now keeps a file count and tree digests only.
- **A code defect,** fixed in `88634d9`: the two owner CLIs took the repository from their own location, so they
  refused from a frozen export. Both now take `--root`.
- **A fixture:** "bachelor's students only" is a hard conflict for a master's student, not a hold. The held fixture now
  says "Currently pursuing a bachelor's degree".

## 20. Draft command blocks for the next controlled run: NOT APPROVED

**Draft only:**
- for the P4.4 session's review;
- nothing here is approved to run;
- `PROFILE_FILE_TBD` and `PROFILE_SHA_TBD` stand for the new profile version's file name and fingerprint, which the P4.4
  session gives after its private updates.

As written, the helper refuses the blocks (the profile file is missing).

**Block C3-1 (checks; names only):**

```zsh
R=${HOME}/code/internpilot-ai
H=${R}/build/p44-gate-d-tooling/build/p52-item4
PY=${R}/agents/.venv/bin/python
print -r -- "1c5a4c3f22947469b0d491b826edf494619b743f87db812b95566602b5b26120  ${H}/helper/c2_daily_run_v3.py" | shasum -a 256 -c
print -r -- "a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085  ${H}/t2/c2-offline.sb" | shasum -a 256 -c
ls -d ${R}/private/internpilot2/c2_postings.json ${R}/private/internpilot2/PROFILE_FILE_TBD ${R}/private/internpilot2/c2_run/20261126T091811Z ${R}/private/internpilot2/live_evidence/c2-daily_20261126T091811Z.json /Applications/LibreOffice.app ${H}/node_modules/docx ${H}/88634d9
```

**Block C3-2a (the run, without owner resolutions):**

```zsh
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin WORKER_MODE=dry_run ENABLE_REAL_JOB_FETCH=false SUBMISSION_MODE=disabled DAILY_APPLICATION_LIMIT=0 MODEL_CALLS_ENABLED=false EMAIL_DELIVERY_MODE=disabled SOFFICE_BIN=/Applications/LibreOffice.app/Contents/MacOS/soffice ${PY} -I -B ${H}/helper/c2_daily_run_v3.py --root ${R} --export ${H}/88634d9 --expect-digest 2079e295e8aab2c25fce44ba975600085f78d57ab3450a502e0f91490d910d22 --sandbox-profile ${H}/t2/c2-offline.sb --expect-sandbox-sha a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085 --profile PROFILE_FILE_TBD --expect-profile-sha PROFILE_SHA_TBD --postings c2_postings.json --seed-trace c2-daily_20261126T091811Z.json
```

**Block C3-2b (the same, with the owner's resolutions file):** C3-2a with ` --resolutions owner_resolutions.json`
added at the end. A `redraft_cv` entry for posting 3 can be recorded against C2's state, because a redraft needs no
blocking check ids. `resolve` entries need this version's first run (section 17).

**Checked offline:**

| Check | Result |
|---|---|
| `zsh -n` | all three blocks parse |
| The owner-block rules | no `!` or `#`; every variable braced; no user name, no secret |
| C3-2a and C3-2b, word by word | they differ only by `--resolutions owner_resolutions.json` |
| A stand-in interpreter | exactly 10 environment names; 21 and 23 arguments, with the new export, its digest, the seed trace, and the placeholders |

**What the seed check will verify** against C2's trace:
- `state.json` `fab32585…`;
- the 4 CV file hashes;
- the 2 records' check IDs.

The C2 folder holds exactly those files in `cv/` (2 PDF, 2 DOCX, 2 records), and it is only read.

## 21. Expected results, fingerprints, remaining holds and next steps

**Expected in the next run,** subject to genuine eligibility. These are the builder's reading of the code; the P4.4
session's preview on the real postings decides:

| Posting | Expected | Why |
|---|---|---|
| 6 | keeps its v1; no new CV | no redraft request |
| 3 | keeps v1; v2 only on the owner's `redraft_cv` | v2 then shows the approved Office block (section 18) |
| 1 | possibly clear, CV (score 71.2, medium band) | with the profile's credit-bearing status recorded, a credit-only condition no longer blocks; other open points are unknown |
| 5 | possibly clear, CV (81.2, high band) | the duty bullet no longer makes a skill mandatory; its qualifications section is now read, and a genuine gap there would still hold it |
| 7 | possibly clear, CV (73.6, medium band) | the OR group is met by a verified tool |
| 2 | held (R-DEGREE) | resolvable only by an owner decision with a basis |
| 4 | held (R-DEGREE; R-SKILL for tools recorded as not held) | R-SKILL is never resolvable |
| 8 | `INELIGIBLE` (R-LOCATION) | the negative control |

- **New CVs:** from 0 to 3, plus posting 3's v2 if requested, within the cap of 10.
- **Scores:** may differ slightly from C2's where parsing changed a skill's strength (postings 5 and 7). The weights are
  unchanged.

**Fingerprints:**
- **The code's:** the export `2079e295…` (83 files) and helper v3 `1c5a4c3f…`; the sandbox profile `a0526421…` is
  unchanged.
- **The private ones,** from the P4.4 session's updates:
  - the new profile version and its fingerprint;
  - the new registry version and its canonical hash.
- By this code, the fingerprints of the earlier profile versions (`ff97e87b…`, `9def8412…`) stay as they are.

**Remaining holds by design:**
- posting 2's degree wording, until an owner decision;
- posting 4's genuine gaps;
- posting 8's location.

**Next:**
1. The P4.4 session's independent review of `cd0d072..88634d9`, the export, helper v3, the rehearsal and these blocks.
2. Its private updates: the profile with `credit_bearing`; the registry with the owner-confirmed source and the composed
   blocks, kept pending until the owner approves their exact lines.
3. Its offline preview on the eight real postings, baseline against new.
4. The owner's decision on the LibreOffice folder in `~/Library` (section 15).
5. A separate approval of any run.

The owner's review of the two C2 CVs stays open.

## 22. Files

- **In git:**
  - the code and tests of the six commits;
  - this report (sections 12 to 22);
  - `docs/v2/43_MINIMAL_GO_LIVE_PLAN.md`;
  - `docs/v2/README.md`.
- **Outside git:**
  - `build/p52-item4/88634d9` (the export) and `build/p52-item4/helper/c2_daily_run_v3.py`;
  - the superseded `build/p52-item4/69508b9`;
  - the notes folder `p55-c3/`: the helper, the rehearsal, `SHA256SUMS`, the rehearsal record and four example traces.
- **Nothing under `private/` was read beyond names, and nothing was written there.**

## 23. The owner's refinements: reused, revised or new (26 Nov 2026)

**Recorded from the P4.4 session's two messages.** Sections 12 to 22 stay as written. This section supersedes their final
commit, export, helper SHA and draft blocks (sections 19 and 20).

**The owner's words, before 17:40 (+08),** verbatim, with employers bracketed:
- "I accept the implementation plan and the separation of responsibilities. Please continue within the approved scope."
- **CV versioning:**
  - "Preserve the original C2 run as an immutable baseline."
  - "Carry forward existing CV records and generation history."
  - "Reuse the [posting 6] CV unless a meaningful content change is required."
  - "Generate [posting 3] CV version 2 after the new skills block is approved."
  - "Preserve previous CV versions and their evidence records."
- **Skills evidence:**
  - "I confirm proficiency in Microsoft Office and Intermediate proficiency in Microsoft Excel."
  - "I approve the exact wording: 'Microsoft Office; Microsoft Excel (Intermediate)'."
  - "Any newly composed full skills block must still be presented for my approval."
- **Routing policy:** "Minimum CV generation score: 50." "Daily CV generation cap: 10." "Prioritize eligible
  opportunities by relevance score." "Preserve all hard eligibility gates."
- **Acceptance:** "Complete implementation and regression testing. Conduct independent review. Produce the
  before-and-after preview using the same eight postings. Clearly distinguish reused CVs, revised CVs and newly
  generated CVs."
- "No additional feature development beyond the approved scope. Do not execute the next real run, access production,
  submit applications, send emails, push GitHub or deploy without separate approval. My C3 review of actual CV content
  remains open."

**At about 17:44 (+08):**
- "Confirmed. Continue the implementation within the approved scope."
- "I accept the deterministic Reused / Revised / New CV classification and the preservation of all previous CV versions."
- One consolidated review package at the end, which the P4.4 session assembles.
- "Avoid additional intermediate approval rounds unless a material issue arises."
- The minimum of 50, the cap of 10 and the hard gates are unchanged.
- "My review of actual CV content remains open."

### 23.1 The decision: `cv_action` (commit `692938d`)

- **Where:** `internpilot.cv.versions.cv_action(registry, target, previous)` returns a `CvAction`: `action` (`new`,
  `reuse` or `revise`), `reasons`, `content_sha256`, `previous_version` and `skill_block_id`.
- **It is pure:** it writes nothing, and uses approved registry entries only.
- **The rules:**
  - **new:** no earlier version passed QA;
  - **reuse:** what the run would make now equals the latest valid version. No new files;
  - **revise:** otherwise, with the reasons: "approved Office evidence", "approved owner-confirmed evidence", "skills block
    changed", "JD snapshot changed", "statements changed", "summary changed", "layout changed", "template changed".
- **The comparison:**
  - a version made by this code records `content_sha256`, which is compared exactly;
  - a C2 version has no fingerprint, so its private record is compared instead: the template, the JD snapshot, the
    skills block and summary (by id), the section order and headings, and every bullet's id and text. The plan is made
    again at the record's own compaction level, so a fit-to-page step is not mistaken for a change;
  - a version with a fingerprint but no record gets the generic reason "content changed".
- **`PreviousCv(version, qa_status, content_sha256, record)`** describes an earlier version; the record is the version's
  private `.record.json`.

**A material point, raised as asked: a revision is made only on the owner's `redraft_cv` decision.**
- **Why:** re-drafting a CV that waits for the owner's review (`READY_FOR_OWNER_REVIEW` → `CV_DRAFTED`) is an owner
  override in the state machine. That table is mirrored in the web app (`apps/web/src/lib/pipeline/transitions.json`,
  kept equal by `test_contract_parity.py`) and in migration 007, which is applied on the live database.
- **So** making revisions automatic would change a production contract, which is outside the approved scope.
- **The run therefore:**
  - classifies every CV waiting for review in its input;
  - reuses an unchanged CV (no files);
  - makes a revision only where the owner has recorded `redraft_cv`;
  - counts any other revision as `revision_available`, for the owner to decide.
- **For posting 3,** the owner's words ("Generate [posting 3] CV version 2 after the new skills block is approved") are
  that decision. Recording them once with the CLI after the block's approval is the mechanism; it is not a further
  approval round.

**The run:**
- `RunReport.cv_actions` counts `new`, `revised`, `reused` and `revision_available`;
- `cv_action_details` lists, privately, each posting's action and reasons;
- a revised version records `revision_reasons`;
- every earlier version and its record stay.

**The block order:** a registry is now invalid unless blocks citing an owner-confirmed source come after all other
blocks. On a tie, the planner keeps the earlier block, so a posting that does not ask for the confirmed tool keeps its
original block.

**Routing is unchanged:** a minimum of 50, a cap of 10, score order, and every hard gate.

### 23.2 Postings 3 and 6

- **Posting 6:** reused. The test: a posting like 6 is reused when only an unrelated composed block was added, whether
  pending or approved.
- **Posting 3:**
  - reused while the composed block is pending;
  - once the owner approves its exact lines, revise with "approved Office evidence" (the test);
  - v2 is made in a later approved run, with the `redraft_cv` entry; v1 and its record stay.
- **History:**
  - helper v3 seeds from C2's `state.json` and `cv/` folder (the CV files and their records), checked against C2's
    trace;
  - `c2_run/20261126T091811Z` is only read, and checked again after the run;
  - each later run folder holds the whole carried history.

### 23.3 Tests, the export, the helper and its rehearsal

- **The suite after `692938d`:** 1,267 passed, 35 skipped, 0 failed. `mypy --strict` and `ruff` are clean.
- **New tests:** `test_c3_cv_versions.py` (8 tests) and run-level reuse and revise counts in `test_c3_resolutions.py`.
- **The final export:** `build/p52-item4/692938d`, digest
  `5297da6897f7eedf127e611e12eb8116e0a11f05f2b1fc811f83d039a1cac4fe`, 84 files, no bytecode caches. The exports
  `69508b9` and `88634d9` are superseded; the pinned digest refuses them.
- **The final helper v3:** `build/p52-item4/helper/c2_daily_run_v3.py`, 660 lines, SHA-256
  `d67040b4b422678ac8bd0df346b2b9bce9fb9f03ed763c9dd9784e6aba9d66f8`. It adds the run's `cv_actions` counts to the
  trace.
- **The rehearsal on this export** (`p55-c3/rehearse_c2v3.py`, `a7bdce3b…`): 14 of 14 scenarios, 148 of 148 checks.
  The classification checks:
  - A: 5 new;
  - B, a chained run: 5 reused, none made again;
  - C: 1 new (the resolved posting) and 5 reused;
  - D: 5 reused, and the redraft refused as "not applied: the CV is reused (its content would not change)".

### 23.4 The draft blocks: NOT APPROVED (they supersede section 20's)

They are the same as section 20's except for three values: the helper SHA-256, the export folder and its digest.
`PROFILE_FILE_TBD` and `PROFILE_SHA_TBD` still wait for the private profile update.

```zsh
R=${HOME}/code/internpilot-ai
H=${R}/build/p44-gate-d-tooling/build/p52-item4
PY=${R}/agents/.venv/bin/python
print -r -- "d67040b4b422678ac8bd0df346b2b9bce9fb9f03ed763c9dd9784e6aba9d66f8  ${H}/helper/c2_daily_run_v3.py" | shasum -a 256 -c
print -r -- "a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085  ${H}/t2/c2-offline.sb" | shasum -a 256 -c
ls -d ${R}/private/internpilot2/c2_postings.json ${R}/private/internpilot2/PROFILE_FILE_TBD ${R}/private/internpilot2/c2_run/20261126T091811Z ${R}/private/internpilot2/live_evidence/c2-daily_20261126T091811Z.json /Applications/LibreOffice.app ${H}/node_modules/docx ${H}/692938d
```

```zsh
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin WORKER_MODE=dry_run ENABLE_REAL_JOB_FETCH=false SUBMISSION_MODE=disabled DAILY_APPLICATION_LIMIT=0 MODEL_CALLS_ENABLED=false EMAIL_DELIVERY_MODE=disabled SOFFICE_BIN=/Applications/LibreOffice.app/Contents/MacOS/soffice ${PY} -I -B ${H}/helper/c2_daily_run_v3.py --root ${R} --export ${H}/692938d --expect-digest 5297da6897f7eedf127e611e12eb8116e0a11f05f2b1fc811f83d039a1cac4fe --sandbox-profile ${H}/t2/c2-offline.sb --expect-sandbox-sha a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085 --profile PROFILE_FILE_TBD --expect-profile-sha PROFILE_SHA_TBD --postings c2_postings.json --seed-trace c2-daily_20261126T091811Z.json
```

- **C3-2b** is C3-2a with ` --resolutions owner_resolutions.json` added at the end. It is the block for a run that
  makes posting 3's v2 after its `redraft_cv` entry.
- **Checked offline:** `zsh -n`; no `!` or `#`; every variable braced; no user name or secret; a stand-in interpreter (10
  environment names; 21 and 23 arguments).

### 23.5 For the P4.4 session's preview: the classification in memory

Nothing needs to leave `private/`. For each posting with a CV in C2's state (posting 3, posting 6):
1. Load the new profile and registry.
2. Screen the posting with `screen()` to get its family and CV terms. These are `terms_for_cv(...)` plus the tool tags:
   one `tool:<skill>` per verified tool the posting asks for, as `pipeline/run.py` builds them.
3. Build `PreviousCv` from the store's version entries, reading each version's `.record.json` from
   `c2_run/20261126T091811Z/cv/<folder>/`.
4. Call `cv_action`.

A posting without a CV is `new` when it is clear at 50 or more. The run's own report gives the same counts
(`cv_actions`).

**The builder's expected classification,** subject to the preview:

| Posting | Expected |
|---|---|
| 6 | reused |
| 3 | reused while the block is pending; revised (v2, "approved Office evidence") after the owner's approval and the `redraft_cv` entry |
| 1, 5, 7 | new, if clear |
| 2, 4 | held: no CV |
| 8 | ineligible: no CV |

So once the block is approved and the entry recorded: reused 1, revised 1, new 0 to 3.

## 24. The P4.4 session's review, the R-COHORT fix and the final blocks (26 Nov 2026)

**Recorded from the P4.4 session's message.** Earlier sections stay as written. This section:
- supersedes section 23.3's final commit and export, and section 23.4's blocks;
- corrects one row of section 17's table.

### 24.1 The review of `c4e063d..05aa534`: correct, with one fix

**What the P4.4 session checked itself:**
- the suite, independently: 1,267 passed, 35 skipped, 0 failed (clean environment, at `692938d`);
- export `692938d`: the digest recomputed, 84 files, no bytecode caches, `agents/src` identical to the commit;
- helper v3's SHA-256 (`d67040b4…`), and its difference from v2: the cap of 10, the seed checked against its trace, the
  resolutions chain verified, and `--expect-profile-sha` required;
- a privacy scan of the 3,041 added lines: clean;
- the material point (section 23.1): agreed. The P4.4 session records the owner's words of 17:40 with the CLI after the
  block's approval.

**The fix it asked for,** within the owner's approved rule and with no approval round: R-COHORT took the basis
`owner_accepts_gap`. A stated graduation cohort is the employer's eligibility condition, and accepting that gap would
override it, against the owner's rule "Never allow an override of hard eligibility failures or genuine mandatory
qualification gaps."

### 24.2 The fix (commit `1ddfc18`)

- **The change:** in `pipeline/resolutions.py`, R-COHORT takes `employer_confirmation` and `owner_fact` only. R-PERIOD
  keeps `owner_accepts_gap`, because the availability is the owner's own.
- **Tests:** `owner_accepts_gap` is refused for R-COHORT; `employer_confirmation` and `owner_fact` are accepted; R-PERIOD
  is unchanged.
- **A correction to section 17's table:** R-COHORT now sits with R-DEGREE, R-SCHOOL, R-ACADEMIC, R-CLEARANCE, R-AUTH and
  R-ROLE (`employer_confirmation`, `owner_fact`). R-PERIOD alone takes all three bases.
- **The suite at `1ddfc18`:** 1,269 passed, 35 skipped, 0 failed. `mypy --strict` and `ruff` are clean.
- **The final export:** `build/p52-item4/1ddfc18`, digest
  `19f71e78e0a69d9cbb805c466dc0e9c8d80f58b84fcfd8db8029f8fb4e5aa6ca`, 84 files, no bytecode caches. Only
  `pipeline/resolutions.py` differs from `692938d`, which is now superseded.
- **Helper v3 is unchanged** (`d67040b4…`): it does not name R-COHORT. Its rehearsal on this export: 14 of 14 scenarios, 148 of 148 checks.

### 24.3 The private updates (the P4.4 session, 19:28 to 19:29 +08), for the record

**The profile:** `screening_profile.c3-20261126T112812Z.json`, version
`2026-11-18.1+c1-20261126+facts-20261126+c3-20261126`, fingerprint
`9ccdabd5b72711cf83d38059c5d382414d424f47da285d13541455edce207efb`.
- It changes only `credit_bearing`, now `owner_confirmed`, and the provenance: the "recorded only" note is replaced by
  the field's provenance.
- Under the new code, C1's fingerprint (`ff97e87b…`) and the facts version's (`9def8412…`) are unchanged. The P4.4
  session checked this.

**The registry:** version `2026-11-26.2`, file SHA-256 `53a0ae4a…`, canonical hash `e2228862…`.
- Version `2026-11-26.1` is kept byte-identical as `evidence_registry.v2026-11-26.1.json`.
- It adds one owner-confirmed source quoting the owner's 26 Nov confirmations and the approved wording.
- No composed block is added yet: that waits for the owner's approval of each block's exact lines.

### 24.4 The P4.4 session's in-memory preview of the 8 postings

Positions only. It used the new code with the new profile and registry `.2`, and wrote nothing.

| Posting | C2 | Now | CV |
|---|---|---|---|
| 1 | held, 71.2 | clear, 71.2 (medium band) | **new** |
| 2 | held (degree wording) | held (R-DEGREE) | none |
| 3 | CV v1 | unchanged | **reused** (v1) while the composed block is pending; **revised** ("approved Office evidence") once approved, made only with the `redraft_cv` entry |
| 4 | held | held (R-DEGREE; R-SKILL) | none |
| 5 | held, 81.2 | clear, 84.0 (high band) | **new** |
| 6 | CV v1 | unchanged | **reused** (v1), with the composed blocks pending or approved |
| 7 | held, 73.6 | clear, 79.0 (medium band) | **new** |
| 8 | ineligible | ineligible (R-LOCATION fails) | none |

- **The scores:** `relevance.py` is byte-identical between `bcab860` and the new code, so the weights are unchanged.
  Postings 5 and 7 moved because their skill needs are now read correctly.
- **The composer** gave 9 candidates, one per approved block. Each changes one line: "Excel (Intermediate)" becomes
  "Microsoft Office; Microsoft Excel (Intermediate)".
- **For the owner's package,** not a change here: a forbidden pattern in the registry names Microsoft Office terms. It
  would fail QA check A10 on any CV that uses a composed block. Narrowing it is the owner's decision.
- **The expected counts for the next run:** new 3 (postings 1, 5 and 7); reused 1 (posting 6), plus posting 3 while its
  block is pending; revised 1 (posting 3), only after the owner approves the block and the `redraft_cv` entry is
  recorded.

### 24.5 The final blocks: NOT APPROVED to run (they supersede section 23.4)

**Which pair:** C3-1a with C3-2a for a run without owner decisions. C3-1b with C3-2b once `owner_resolutions.json`
exists, which is when the P4.4 session records the owner's `redraft_cv` decision for posting 3 after the block's
approval.

**Block C3-1a (checks; names only):**

```zsh
R=${HOME}/code/internpilot-ai
H=${R}/build/p44-gate-d-tooling/build/p52-item4
PY=${R}/agents/.venv/bin/python
print -r -- "d67040b4b422678ac8bd0df346b2b9bce9fb9f03ed763c9dd9784e6aba9d66f8  ${H}/helper/c2_daily_run_v3.py" | shasum -a 256 -c
print -r -- "a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085  ${H}/t2/c2-offline.sb" | shasum -a 256 -c
ls -d ${R}/private/internpilot2/c2_postings.json ${R}/private/internpilot2/screening_profile.c3-20261126T112812Z.json ${R}/private/internpilot2/evidence_registry.json ${R}/private/internpilot2/c2_run/20261126T091811Z ${R}/private/internpilot2/live_evidence/c2-daily_20261126T091811Z.json /Applications/LibreOffice.app ${H}/node_modules/docx ${H}/1ddfc18
```

**Block C3-1b (as C3-1a, also listing the owner-resolutions file):**

```zsh
R=${HOME}/code/internpilot-ai
H=${R}/build/p44-gate-d-tooling/build/p52-item4
PY=${R}/agents/.venv/bin/python
print -r -- "d67040b4b422678ac8bd0df346b2b9bce9fb9f03ed763c9dd9784e6aba9d66f8  ${H}/helper/c2_daily_run_v3.py" | shasum -a 256 -c
print -r -- "a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085  ${H}/t2/c2-offline.sb" | shasum -a 256 -c
ls -d ${R}/private/internpilot2/c2_postings.json ${R}/private/internpilot2/screening_profile.c3-20261126T112812Z.json ${R}/private/internpilot2/evidence_registry.json ${R}/private/internpilot2/c2_run/20261126T091811Z ${R}/private/internpilot2/live_evidence/c2-daily_20261126T091811Z.json /Applications/LibreOffice.app ${H}/node_modules/docx ${H}/1ddfc18 ${R}/private/internpilot2/owner_resolutions.json
```

**Block C3-2a (the run, without owner decisions):**

```zsh
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin WORKER_MODE=dry_run ENABLE_REAL_JOB_FETCH=false SUBMISSION_MODE=disabled DAILY_APPLICATION_LIMIT=0 MODEL_CALLS_ENABLED=false EMAIL_DELIVERY_MODE=disabled SOFFICE_BIN=/Applications/LibreOffice.app/Contents/MacOS/soffice ${PY} -I -B ${H}/helper/c2_daily_run_v3.py --root ${R} --export ${H}/1ddfc18 --expect-digest 19f71e78e0a69d9cbb805c466dc0e9c8d80f58b84fcfd8db8029f8fb4e5aa6ca --sandbox-profile ${H}/t2/c2-offline.sb --expect-sandbox-sha a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085 --profile screening_profile.c3-20261126T112812Z.json --expect-profile-sha 9ccdabd5b72711cf83d38059c5d382414d424f47da285d13541455edce207efb --postings c2_postings.json --seed-trace c2-daily_20261126T091811Z.json
```

**Block C3-2b (the run, with the owner-resolutions file):**

```zsh
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin WORKER_MODE=dry_run ENABLE_REAL_JOB_FETCH=false SUBMISSION_MODE=disabled DAILY_APPLICATION_LIMIT=0 MODEL_CALLS_ENABLED=false EMAIL_DELIVERY_MODE=disabled SOFFICE_BIN=/Applications/LibreOffice.app/Contents/MacOS/soffice ${PY} -I -B ${H}/helper/c2_daily_run_v3.py --root ${R} --export ${H}/1ddfc18 --expect-digest 19f71e78e0a69d9cbb805c466dc0e9c8d80f58b84fcfd8db8029f8fb4e5aa6ca --sandbox-profile ${H}/t2/c2-offline.sb --expect-sandbox-sha a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085 --profile screening_profile.c3-20261126T112812Z.json --expect-profile-sha 9ccdabd5b72711cf83d38059c5d382414d424f47da285d13541455edce207efb --postings c2_postings.json --seed-trace c2-daily_20261126T091811Z.json --resolutions owner_resolutions.json
```

**Checked offline:**

| Check | Result |
|---|---|
| `zsh -n` | all four blocks parse |
| The owner-block rules | no `!` or `#`; every variable braced; no user name, no secret |
| C3-1a against C3-1b, word by word | they differ only by `${R}/private/internpilot2/owner_resolutions.json` |
| C3-2a against C3-2b, word by word | they differ only by `--resolutions owner_resolutions.json` |
| A stand-in interpreter | exactly 10 environment names. 21 and 23 arguments, with the export `1ddfc18` and its digest, the profile file and its fingerprint, and the seed trace |
| C3-1a, run for real (checksums, then names only) | both checksums `OK`; all eight names present |
| C3-1b, run for real | both checksums `OK`; `owner_resolutions.json` not present yet, as expected until the `redraft_cv` entry |

**What the helper checks at the start of the run:**
- the export digest;
- the sandbox profile;
- the profile fingerprint `9ccdabd5…`;
- the seed run against C2's trace;
- with C3-2b, the resolutions chain.

**What to check in the trace afterwards** (the P4.4 session): the result; `cv_actions` (expected: new 3, reused 1, plus a
revision only with C3-2b); the bands; the seed folder unchanged; and section 13's checks.

## 25. The owner's acceptance of C3 and the final inputs (26 Nov 2026)

**Recorded from the P4.4 session's message.** Earlier sections stay as written. No code changed, and nothing was run.

### 25.1 The owner's words

Received in the P4.4 session before 19:45 (+08). Quoted verbatim, with employers bracketed:
- "I accept the C3 implementation and independent review package, including the final fix at commit `1ddfc18` and the
  regression results of 1,269 passed, 35 skipped and zero failed."
- **The composed blocks (4a):**
  - "I approve the exact wording: 'Microsoft Office; Microsoft Excel (Intermediate)'."
  - "I approve the nine composed Office skills blocks, conditional on verifying that each block differs from its
    previously approved original only by this exact replacement."
  - "If any block contains another change, do not approve that block automatically. Preserve the original blocks and
    record the exact approval fingerprints."
- **The pattern (4b):**
  - "I approve the proposed pattern adjustment: `Microsoft(?! Office\b| Excel\b)|M365|MS Office`."
  - The checks to make: the approved wording passes; unsupported Microsoft products stay blocked; advanced Excel, VBA,
    macros and other unsupported capabilities stay blocked; all CV skills still require approved evidence.
  - "Create registry version `2026-11-26.3` and preserve previous versions."
- **[Posting 3]:** "I explicitly approve redrafting [posting 3]'s CV using the approved Office skills evidence. Preserve
  version 1 and its evidence record." "Reuse [posting 6]'s existing CV if its content remains identical."
- **The preview expected:** 3 new ([1], [5], [7]), 1 revised ([3] v2), 1 reused ([6]), 2 held ([2], [4]) and 1
  ineligible ([8]).
- "Keep [posting 1]'s internship duration as an open point to confirm before application."
- **Operations:**
  - "The intended CV generation limit is 10 per day, not simply 10 per execution. Please confirm whether the current cap
    is cumulative across daily runs. If it is only per run, record cumulative daily enforcement as a requirement before
    live automation. This does not block the next controlled offline run."
  - "Defer the old LibreOffice settings cleanup unless it causes a functional or security issue."
- **The next gate:**
  - verify all final input fingerprints, and confirm the final preview;
  - "Provide only the applicable reviewed execution blocks for the path with the resolutions file";
  - report material changes.
- "Do not execute the real run yet. No production access, external data transfer, application submissions, email
  sending, GitHub push or deployment. My actual CV content review remains open."

### 25.2 The verification and registry `2026-11-26.3` (the P4.4 session, 19:45 to 19:46)

**Each of the 9 composed blocks was checked against its approved original:**
- exactly one line differs, with the same label;
- the original line contains "Excel (Intermediate)" exactly once, and the new line is that line with it replaced by the
  approved wording;
- the tags are the base's plus `tool:Microsoft Office`, and the sources are the base's plus the owner-confirmed source;
- `lines_sha256` equals the fingerprint shown to the owner.

All 9 passed, so all were approved.

**Registry `2026-11-26.3`:** canonical hash `2624f47aea7815240469e2e45e5bb19e715ff3f22ef570c55c90a1f414f25b08`, file
`8f05a0fe…`, mode 600, 74,074 bytes.
- **The blocks:** the 9 are appended after every original, approved, each with its approval record (the owner, 2026-11-26,
  `lines_sha256`).
- **The pattern:** the forbidden pattern is replaced, as approved.
- **The note:** one note records both approvals.
- **Unchanged (checked):** the originals, statements, summaries, sources, layouts and every other pattern.
- **Kept:** `2026-11-26.2`, byte-identical, as `evidence_registry.v2026-11-26.2.json`.

**The pattern checks (4b):**
- The approved wording and all 9 blocks' full text pass every pattern.
- **Still blocked:** Microsoft Copilot, Teams, Power BI, Microsoft 365, Word, Azure, M365, MS Office, PowerPoint, Copilot
  and VBA.
- **"Macros" and "advanced Excel"** are not in A10's own list. They are refused at the evidence layer (the registry's
  no-inference rule, section 14), and no approved entry contains them, so they cannot reach a CV.
- **"Microsoft Office 365"** passes the narrowed pattern, but no approved entry contains it.
- **Refused by validation:** a composed line changed without a new approval; "Excel (Advanced)"; an approved composed
  block without an approval record; a statement backed only by the owner-confirmed source. These rules are section 14's.

### 25.3 The owner's decision for posting 3

The P4.4 session created `owner_resolutions.json` with the CLI from export `1ddfc18` at 19:46: mode 600, 616 bytes,
SHA-256 `8f2d8fda…`.
- Entry `res-0001`, kind `redraft_cv`, for posting 3's key and its snapshot `afc132f0…`.
- The reason quotes the owner's approval; `decided_on` is 2026-11-26. The chain is valid.
- The builder's names-only listing confirms that the file exists.

### 25.4 The daily cap is cumulative per day (the owner's question)

**How the code counts:**
- every CV made, new or revised, increments `store.cv_made_on[local_date]` (`pipeline/run.py:593`). The local date is
  Asia/Singapore (`cli/daily_run.py:101`);
- the plan's budget is the cap minus that day's count (`pipeline/run.py:530`; `pipeline/policy.py:120`);
- helper v3 seeds every run from the last completed run's state, so the count carries across chained runs;
- C2's store records 2 for 26 Nov. So a run on 26 Nov has 8 left, and a run on 27 Nov has 10.
- The builder checked these references in the final code.

**A requirement before live automation:**
- the count lives in the run's state file, so a run seeded from an older state, parallel runs, or another path that makes
  CVs would not share it;
- the 10-per-day cap must be enforced in the persistent store (the database), across every path that makes CVs;
- it does not block the next controlled offline run.

### 25.5 The final preview

Made in memory by the P4.4 session, with the final code `1ddfc18`, profile `9ccdabd5…`, registry `.3` and the
resolutions file. Positions only. It is exactly what the owner expected:

| Posting | Result |
|---|---|
| 1 | **new** (medium band, 71.2) |
| 5 | **new** (high band, 84.0) |
| 7 | **new** (medium band, 79.0) |
| 3 | **revised**, v1 to v2 ("approved Office evidence", `res-0001`); v1 and its record kept |
| 6 | **reused** (v1) |
| 2 | held (R-DEGREE) |
| 4 | held (R-DEGREE, R-SKILL) |
| 8 | ineligible (R-LOCATION) |

- **CVs to make:** 4, within the 8 left that day.
- **Posting 1's duration** (16 to 24 weeks, against the owner's six-month requirement) stays an open point before any
  application. The run does not judge duration (section 14).

### 25.6 The final inputs (19:47 +08)

| Input | Fingerprint |
|---|---|
| Postings | `29d1f19d…` |
| Profile file | `05476105…` (fingerprint `9ccdabd5…`) |
| Registry | `8f05a0fe…` (version `2026-11-26.3`, canonical `2624f47a…`) |
| History | `58b3bde5…` |
| Owner resolutions | `8f2d8fda…` |
| Seed | C2's `state.json` `fab32585…` and its 4 CV files, matching C2's trace |
| Seed trace (file) | `6926c6f0…` |
| Export | `1ddfc18`, digest `19f71e78…` (the builder recomputed it: 84 files) |
| Helper v3 | `d67040b4…` (the builder checked it) |
| Sandbox profile | `a0526421…` |

- There is no `c3-daily` trace, and no second run folder; the builder's names-only listing agrees.
- The LibreOffice cleanup is deferred, as the owner said.

### 25.7 The applicable blocks: C3-1b and C3-2b, unchanged from section 24.5, NOT APPROVED to run

These are the blocks for the path with the resolutions file. They name the registry and the resolutions file by name,
and they pin the profile, the export and the helper. They are byte-identical to section 24.5's, and no other block
applies.

**Block C3-1b:**

```zsh
R=${HOME}/code/internpilot-ai
H=${R}/build/p44-gate-d-tooling/build/p52-item4
PY=${R}/agents/.venv/bin/python
print -r -- "d67040b4b422678ac8bd0df346b2b9bce9fb9f03ed763c9dd9784e6aba9d66f8  ${H}/helper/c2_daily_run_v3.py" | shasum -a 256 -c
print -r -- "a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085  ${H}/t2/c2-offline.sb" | shasum -a 256 -c
ls -d ${R}/private/internpilot2/c2_postings.json ${R}/private/internpilot2/screening_profile.c3-20261126T112812Z.json ${R}/private/internpilot2/evidence_registry.json ${R}/private/internpilot2/c2_run/20261126T091811Z ${R}/private/internpilot2/live_evidence/c2-daily_20261126T091811Z.json /Applications/LibreOffice.app ${H}/node_modules/docx ${H}/1ddfc18 ${R}/private/internpilot2/owner_resolutions.json
```

**Block C3-2b:**

```zsh
env -i HOME=${HOME} LC_ALL=en_US.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin WORKER_MODE=dry_run ENABLE_REAL_JOB_FETCH=false SUBMISSION_MODE=disabled DAILY_APPLICATION_LIMIT=0 MODEL_CALLS_ENABLED=false EMAIL_DELIVERY_MODE=disabled SOFFICE_BIN=/Applications/LibreOffice.app/Contents/MacOS/soffice ${PY} -I -B ${H}/helper/c2_daily_run_v3.py --root ${R} --export ${H}/1ddfc18 --expect-digest 19f71e78e0a69d9cbb805c466dc0e9c8d80f58b84fcfd8db8029f8fb4e5aa6ca --sandbox-profile ${H}/t2/c2-offline.sb --expect-sandbox-sha a0526421d53ce38996768b8d5dec4f9e494633adf9ce19dc32132080679e4085 --profile screening_profile.c3-20261126T112812Z.json --expect-profile-sha 9ccdabd5b72711cf83d38059c5d382414d424f47da285d13541455edce207efb --postings c2_postings.json --seed-trace c2-daily_20261126T091811Z.json --resolutions owner_resolutions.json
```

**What to check in the trace afterwards** (the P4.4 session):
- the result;
- `cv_actions`: expected `{"new": 3, "revised": 1, "reused": 1}`;
- the owner decision's outcome: "version 2 made (approved Office evidence)";
- the bands;
- the seed folder unchanged;
- each CV's 19 check IDs;
- section 13's checks.

The owner's review of the CV content stays open, and the run is not approved.

## 26. The owner's approval of the C3 run, and a first attempt refused by the seed check (26 Nov 2026)

**Recorded from the P4.4 session's message.**
- The builder cross-checked it against the trace's text, and by names-only listings.
- Earlier sections stay as written.
- No code changed, and the builder ran nothing.

### 26.1 The approval

- **The owner's words:** "Approve the run", in the P4.4 session at about 19:49 (+08). The P4.4 session checked the time
  with `date`, at 19:49:06.
- **What it covers:** blocks C3-1b and C3-2b, as in section 24.5 (reprinted in section 25.7).

### 26.2 The refused attempt

- **The trace:** `c3-daily_20261126T114850Z` (`.txt` 1,452 bytes, `.json` 2,239 bytes), at 19:48:50 (+08).
- **The timing:** the attempt ran 16 seconds before the P4.4 session's time check, and the approval message reached the
  P4.4 session just after it. The P4.4 session believes the owner ran the blocks.
- **The checks before the run all passed:** Python; the environment (exactly 10 names, both live-read switches off); the
  sandbox profile; the export (digest `19f71e78…`, 84 files); the code's origin; the settings; the profile (version
  `…+c3-20261126`, fingerprint `9ccdabd5…`); the postings (8).
- **Then:** "REFUSED before the run: the seed run's folder differs from its trace; nothing is copied".
- **The effect:** the refusal is fail-closed, as designed (section 19): nothing was copied, there was no daily run, no
  CV, and LibreOffice did not start.
- **The builder's names-only listing:** there is no new run folder; `c2_run/` holds only C2's folder.

### 26.3 The cause

- **A macOS Finder metadata file,** `.DS_Store`, in `c2_run/20261126T091811Z/cv/` (8,196 bytes, modified at 19:05:28).
  Finder wrote it when that folder was opened for the owner's private CV review.
- **Why it refuses:** helper v3 refuses any file in the seed's `cv/` tree that is not a PDF, a DOCX or a CV record.
- **The P4.4 session's read-only replay of the seed check:** `state.json`, the 4 CV files and the 2 records all match
  C2's trace. The `.DS_Store` file is the only difference. So C2's records are unchanged; this is Finder metadata only.
- **The builder's names-only listing:**
  - Finder files exist in two places only: `cv/.DS_Store` (the cause), and the run folder's top-level `.DS_Store`, which
    the seed check does not read;
  - the two CV subfolders hold none.

### 26.4 The owner's choice (being asked by the P4.4 session)

- **(a)** Move that one Finder file (`c2_run/20261126T091811Z/cv/.DS_Store`) to the Trash, then re-run C3-1b and C3-2b.
  Keep the C2 `cv` folder closed in Finder. No code change, and the blocks stay as they are.
- **(b)** First make helper v3 ignore Finder metadata in the seed, while still refusing anything else. That is a code
  change: a new helper SHA-256, a review, and new blocks.
- **The P4.4 session recommends (a) now,** with (b) recorded as a requirement: it will recur whenever a run folder is
  opened in Finder before the next run seeds from it.

**The builder's notes:**
- **On (a):**
  - a re-run gets a new stamp, so a new trace and run folder. The refused attempt's trace stays as evidence;
  - moving the Finder file changes no record of the C2 run: `state.json`, the CVs and the records stay byte-identical,
    and the seed check compares them with C2's trace. It does change the baseline folder, which is the owner's call;
  - after the run, the helper compares only the seed files it listed before the run, so a Finder file written during
    the run does not fail it. But any Finder file in the new run folder's `cv/` would refuse the next run seeded from it;
  - so keep both folders closed in Finder until the next run has seeded.
- **On (b), a sketch for its later review:**
  - when listing the seed's `cv/` tree, skip a fixed list of operating-system metadata names (`.DS_Store`, and
    AppleDouble `._*` files): don't copy them, and don't compare them;
  - any other unexpected file still refuses;
  - add a test for each case, rehearse again, and give the helper a new SHA-256 and new blocks.

### 26.5 The owner chose (a); the Finder file moved; the blocks handed over again (19:52 +08)

**Recorded from the P4.4 session's message.** The owner may be running the blocks, so the builder did not touch
`private/` for this record. No code changed, and the builder ran nothing.

- **The owner's words:** "Move it and re-run", in the P4.4 session. It was acted on at 19:52 (+08), when the P4.4
  session checked the time with `date`.
- **The move:** at 19:52:13, the P4.4 session moved `c2_run/20261126T091811Z/cv/.DS_Store` to the owner's Trash, as
  `c2_run_cv_finder.DS_Store`. The file was Finder's format, 8,196 bytes, modified at 19:05:28, and it can be
  recovered.
  - Nothing else in the C2 run folder was touched.
  - Its top-level `.DS_Store` stays; the seed check does not read it.
- **The recheck (read only, the P4.4 session):**
  - helper v3's seed rules, replayed, now pass: `state.json`, the 4 CV files and the 2 records match C2's trace, and
    there are no other files;
  - the inputs are unchanged: postings `29d1f19d…`, profile file `05476105…` (fingerprint `9ccdabd5…`), registry
    `8f05a0fe…`, history `58b3bde5…`, resolutions `8f2d8fda…`; helper `d67040b4…`; sandbox `a0526421…`;
  - the only C3 trace is the refused `c3-daily_20261126T114850Z`; there is no new run folder, and no process running.
- **Handed to the owner:** blocks C3-1b and C3-2b, as in section 24.5 (reprinted in section 25.7). The owner was asked
  to keep C2's `cv/` folder closed in Finder until the run ends.
- **A requirement before the next cycle** (option (b), section 26.4):
  - the helper should ignore Finder metadata in the seed folder, while still refusing anything else;
  - the builder's sketch for its review is in section 26.4 (it names `.DS_Store` and AppleDouble `._*` files);
  - it is a code change, so it needs a new helper SHA-256, a review and new blocks.

## 27. C3 done, as previewed: four CVs made (26 Nov 2026)

**Recorded from the P4.4 session's reading** of the trace, the run's store and the file checks.
- **The builder cross-checked the trace itself,** the text and the JSON: every fact below that the trace holds matches.
  The builder opened nothing else under `private/`.
- **Earlier sections stay as written.**
- **The content rule:** positions, counts and hashes only. No employer, title or job ID, and never CV content.

### 27.1 The run

- The owner ran blocks C3-1b and C3-2b (section 24.5) in their own Terminal and reported "C3 done". The P4.4 session
  checked the time with `date`, at 19:53:46 (+08).
- It was the re-run after the Finder file was moved (section 26.5). The refused attempt's trace stays as evidence.
- **The trace:** `private/internpilot2/live_evidence/c3-daily_20261126T115307Z.txt` (6,043 bytes) and `.json` (10,349
  bytes). It records helper v3 `d67040b4…` (trace version 3).
- **The run:** START 11:53:08.719Z, END 11:53:24.257Z (19:53:08 to 19:53:24 +08). The sandboxed part took 15.5 s, with
  inner exit code 0. The daily run was given at most 10 CVs and a 1,800 s limit.
- **`RESULT: COMPLETED`**, "no stop rule fired"; 0 stderr lines.

### 27.2 The checks before the run: all ok

| Check | Recorded |
|---|---|
| Python | 3.14.6, isolated, no bytecode files |
| Environment | exactly 10 names; both live-read switches off |
| Sandbox profile | `a0526421…`; the inner part proves it is active |
| Export | digest `19f71e78…` (84 files) |
| Code origin | the export |
| Settings | live reads off; `SUBMISSION_MODE` disabled; `DAILY_APPLICATION_LIMIT` 0; model calls off; email disabled; credentials unset 4 of 4 |
| Profile | `screening_profile.c3-20261126T112812Z.json`, version `…+c3-20261126`, fingerprint `9ccdabd5…`: the approved one |
| Postings | 8 owner-picked, each with an `https` link and a description; inputs 3 of 3 present; file SHA-256 `29d1f19d…`: the approved one |
| Seed run | C2's `state.json` and the 6 files of its `cv/` folder (4 CV files and 2 records) match C2's trace; only read |
| Owner resolutions | 1 entry (`redraft_cv`), chain verified; file `8f2d8fda…` |
| Run folder | new: `c2_run/20261126T115307Z` |
| Document tools | Node v24.15.0, `docx 9.8.1`, LibreOffice 26.2.7.3, with a dedicated profile in the run folder |
| Database | no driver loaded; no database credential in the environment |
| Seed | those 7 files copied into the new folder; C2's folder only read |

### 27.3 The daily run's counts

| | Recorded |
|---|---|
| Postings | seen 8: new 0, changed 0, unchanged 8, closed 0; evaluated 6 |
| Store states | `INELIGIBLE` 35, `NEEDS_CONFIRMATION` 16 (C2: 19), `READY_FOR_OWNER_REVIEW` 5 (C2: 2), `SOURCE_LIMITED` 722 |
| Store totals | 778 opportunities (as after C2); events 1,708 (28 added); CVs owed 0; CV versions 6 (C2's 2 plus 4) |
| CVs | planned 4, created 4, QA passed 4 |
| CV actions | new 3, revised 1, reused 1 |
| CV bands | high 2, medium 2 |
| Owner decisions | 1: `redraft_cv`, "version 2 made (approved Office evidence)". Resolutions applied 0 (the file holds no resolve decision) |
| CVs made on 26 Nov | 6 (C2's 2 plus 4), within the cap of 10 a day (the P4.4 session, from the store) |
| Messages | 4 written as files (dry run, nothing sent); warnings 0 |
| Safeguards | applications submitted 0; employer forms opened 0; employer messages 0; real emails 0 |

### 27.4 The eight postings

From the run's store; the P4.4 session read only the state, the score, the eligibility and the CV versions of the 8
keys. **The results match the final preview (section 25.5) exactly,** scores included.

| Posting | After C2 (report 54, section 25.4) | After C3 | CV |
|---|---|---|---|
| 1 | `NEEDS_CONFIRMATION`, 71.2 | `READY_FOR_OWNER_REVIEW`, 71.2, clear | **new**: v1 `650240cc7eba` |
| 2 | `NEEDS_CONFIRMATION`, 82.3 | unchanged: held (R-DEGREE) | none |
| 3 | `READY_FOR_OWNER_REVIEW`, 86.6 | unchanged | **revised**: v2 `89ec0401cc41` made ("approved Office evidence", `res-0001`); v1 `4f6c750f9a64` kept |
| 4 | `NEEDS_CONFIRMATION`, 73.8 | unchanged: held (R-DEGREE, R-SKILL) | none |
| 5 | `NEEDS_CONFIRMATION`, 81.2 | `READY_FOR_OWNER_REVIEW`, 84.0, clear | **new**: v1 `d6ed7eede793` |
| 6 | `READY_FOR_OWNER_REVIEW`, 92.2 | unchanged | **reused**: v1 `62a09688e3f3`; no new files |
| 7 | `NEEDS_CONFIRMATION`, 73.6 | `READY_FOR_OWNER_REVIEW`, 79.0, clear | **new**: v1 `d18e95e15820` |
| 8 | `INELIGIBLE`, 75.3 | unchanged: R-LOCATION fails (R-SKILL and R-COHORT open) | none |

**Why they moved** (section 24.4): posting 1 clears at the same score because the profile now records the
credit-bearing status; postings 5 and 7 score higher because their skill needs are now read correctly. The weights are
unchanged.

### 27.5 The CVs

All 6 CVs in the run folder: C2's 2, copied with the seed, and the 4 this run made.

| CV | Posting | Version | This run | QA | Checks | Failed |
|---|---|---|---|---|---|---|
| `650240cc7eba` | 1 | 1 | new | passed | 19: A1-A11, B1-B8 | none |
| `89ec0401cc41` | 3 | 2 | revised | passed | 19: A1-A11, B1-B8 | none |
| `d6ed7eede793` | 5 | 1 | new | passed | 19: A1-A11, B1-B8 | none |
| `d18e95e15820` | 7 | 1 | new | passed | 19: A1-A11, B1-B8 | none |
| `4f6c750f9a64` | 3 | 1 | kept (C2's) | passed | 19: A1-A11, B1-B8 | none |
| `62a09688e3f3` | 6 | 1 | reused (C2's) | passed | 19: A1-A11, B1-B8 | none |

- **The files:** PDF 6, DOCX 6, record 6, other 0; temporary files 0.
- **The 8 new CV files' SHA-256:** `04ae1787…`, `38e16037…`, `650240cc…`, `7b948a27…`, `89ec0401…`, `94b342a6…`,
  `d18e95e1…`, `d6ed7eed…`.
  - C2's 4 (`0a2923c9…`, `4f6c750f…`, `62a09688…`, `fef17d97…`) are the same as in report 54, section 25.5.
  - The P4.4 session re-hashed all 12 against the trace: all match.
- **The run's outputs,** also matching the trace: review queue `0732f1f7…`, run report `f757fe35…`, `state.json`
  `ad495b14…`.
- **The run folder:** 25 files, plus 49 in LibreOffice's dedicated profile. The outbox holds 4 `.eml` messages, written,
  not sent.
- **Opened by nobody but the owner:** neither the P4.4 session nor the builder opened any CV, record, message or the
  review queue.

### 27.6 Network, processes and leftovers

- **Sandbox probes:** ip "denied", dns_daemon "denied".
- **Tripwire attempts:** 0.
- **Denials logged for this run:** 0, with no targets.
  - The probe gauge caught 0 of 2 (log query exit 0), so macOS's best-effort log was not complete for this run. C2's
    gauge had caught 2 of 2 (report 54, section 25.6).
  - The probes' own results prove the denial, as in report 53, section 21.
- **Processes:** group signalled 0, leftovers 0. The P4.4 session found none left at 19:54.
- **`~/Library`:** nothing LibreOffice-related changed since 19:52 (the P4.4 session).
- **The seed folder:** unchanged.
  - The helper compared its 7 files before and after, and the two tree digests match.
  - The P4.4 session re-checked C2's `state.json` `fab32585…` and its 4 CV files, and found no extra files.

### 27.7 The inputs after the run (the P4.4 session, 19:54 +08): all unchanged

| Input | After the run |
|---|---|
| Postings | `29d1f19d…` |
| Profile file | `05476105…` (fingerprint `9ccdabd5…`) |
| Registry | `8f05a0fe…` (`2026-11-26.3`) |
| History | `58b3bde5…` |
| Owner resolutions | `8f2d8fda…` |

The trace agrees on the postings file, the profile's fingerprint and the resolutions file.

### 27.8 Against the final preview (section 25.5) and the run's checks

| Check | Result |
|---|---|
| The result | `COMPLETED` |
| The pinned inputs | helper `d67040b4…`, export `19f71e78…`, sandbox `a0526421…`, profile `9ccdabd5…`: the approved ones |
| The postings | 8, file `29d1f19d…`; seen 8, unchanged 8 |
| New 3: postings 1, 5 and 7 | 3: postings 1, 5 and 7, at 71.2, 84.0 and 79.0 |
| Revised 1: posting 3, v2 | posting 3: v2 made; v1 and its record kept |
| Reused 1: posting 6 | posting 6: v1, no new files |
| Held 2: postings 2 and 4 | postings 2 and 4, unchanged |
| Ineligible 1: posting 8 | posting 8, `INELIGIBLE` |
| 4 CVs, within the 8 left for 26 Nov | 4 made; 6 on 26 Nov in all |
| Each CV's result | all 6 in the folder passed 19 of 19; failed none |
| The safeguards | all 0 |
| Messages | 4 written, none sent |
| The sandbox probes and tripwire | both denied; 0 |
| Leftover processes | none |
| The seed folder | unchanged |
| LibreOffice's profile only in the run folder; nothing new in `~/Library` | 49 files in the run folder; nothing changed |
| No database driver | none loaded |

**Every check holds. C3 is done, as previewed.**

### 27.9 Observations (not faults)

- **The probe gauge caught 0 of 2 this time** (C2: 2 of 2). So "denials logged 0" cannot be read as complete for this
  run. The denial itself is proven by the probes inside the sandbox.
- **The next run would be seeded from this run's folder** (helper v3 seeds from the last completed run).
  - If Finder opens its `cv/` folder during the owner's review of the new CVs, it may write a `.DS_Store` there. That
    run would then be refused the same way as in section 26.
  - So requirement (b) (section 26.5) should land before the next cycle. Until then, keep the folder closed in Finder,
    or move such a file away again, as in (a).

### 27.10 Next

- **The owner's private review of the new CVs:** postings 1, 5 and 7, and posting 3's v2, in
  `c2_run/20261126T115307Z`. It goes alongside the still-open review of C2's two CVs. Each PDF should be one A4 page,
  with selectable text, and read right.
- **Posting 1's duration** against the owner's six-month requirement, before any application (section 25.5).
- **The requirements recorded earlier:**
  - before live automation: the daily cap enforced in the database (section 25.4; plan 43, item 9);
  - before the next cycle: the helper ignoring Finder metadata in the seed folder (section 26.5).
- **Carried over:** the LibreOffice cleanup stays deferred (section 25).
- **Nothing was submitted,** and nothing can be without the owner's explicit approval. Nothing was pushed, and there
  was no live access.

**The builder's deferred scan** (section 26.5): `b49f648..dbee82f`, run after C3 ended, with both addresses: no
findings, no ref-shaped tokens, no binary files.

## 28. The owner's independent review of the C3 CVs, and the P4.4 session's analysis (26 Nov 2026)

**Recorded from the P4.4 session's message.** The P4.4 session did the analysis the owner asked for: it read code and
ran an in-memory simulation, and wrote or generated nothing. Nothing was implemented or run. Earlier sections stay as
written.
- **The content rule:** registry IDs and positions only; no CV text.
- **One naming rule:** the registry's first summary and first skills block appear as `S-[first]` and `K-[first]`.
  - Their real IDs stay out of git, as since section 24, because one of them could hint at a personal term.
  - Every other ID below is the registry's own.

### 28.1 The owner's request

Pasted in the P4.4 session after C3, titled "Independent C3 CV Quality Review".
- **What the owner verified:**
  - the 12 file hashes match the records;
  - each CV's PDF and DOCX text are consistent, on one A4 page;
  - posting 3's v2 has exactly the approved Office change;
  - QA passed 19 of 19 for all six.
- **The main finding:** "Main finding: insufficient CV differentiation. The normalized CV text for [6], [5] and [7] is
  100% identical." The owner added that postings 1, 6, 5 and 7 all use the same summary and skills block
  (`S-[first]`, `K-[first]`).
- **Finding 2:** "A7 may restrict tailoring". The owner distinguishes the master registry's completeness from each
  CV's relevance.
- **The eight deliverables asked for:**
  1. a CV-to-JD comparison;
  2. a coverage matrix;
  3. why the CVs are identical;
  4. omitted or underemphasised evidence;
  5. role-specific summaries and selections;
  6. the minimum registry and generator changes;
  7. a revised A7;
  8. the expected improvement.
- **The owner's limits:** "Do not change scoring weights, the minimum score of 50, daily cap of 10, eligibility rules
  or existing approved facts. Preserve all C2 and C3 outputs. This is an analysis request only."

### 28.2 Confirmed: three CVs share one plan

- **Postings 6, 5 and 7 have the same plan,** so their content is identical:
  - summary `S-[first]` and skills block `K-[first]`;
  - the same layouts: `X:E1+E2; H:C1+C2b+C2a; M:M1+M2b+M2a; P:P1; D:D1; A:A1; RA:RA1+RA2; IP:IP1ac+IP2ac`;
  - compaction level 1, projects first.
- **Posting 1** also uses `S-[first]` and `K-[first]`, with other layouts and the AI heading.
- **Posting 3** uses `S-A04`, with `K-A04` (v1) and `K-A04+office` (v2).
- Posting 6's CV is C2's version 1, reused (section 27.4). Postings 5 and 7's CVs are new in C3.

### 28.3 The causes (the P4.4 session read the code only)

- **(a) A7** (`cv/qa.py:172-176`) requires every role to state every recorded achievement exactly once. `plan_cv` takes
  the most detailed layout first (`cv/tailor.py:96-97`). So every CV carries the same set of achievements; only the
  wording variant and the bullet order change.
- **(b) The planning terms** come from 16 themes mapped to small, generic tag sets (`screening/relevance.py`,
  `THEME_TAGS`, lines 59-76).
  - "governance", "safeguards", "coordination", "prototype" and "ai" dominate for every posting.
  - The "trading, treasury and risk" theme gives the tags crypto and fintech, which no approved entry carries.
- **(c) Summaries and skills blocks carry 2 or 3 coarse tags each,** so ties are common. The tie-break (registry order)
  picks the first entries, `S-[first]` and `K-[first]`.
- **(d) All three postings are in the family "product".** There is no finer career family.

### 28.4 The in-memory simulation (approved entries only; nothing written or generated)

It used the planner's existing `PlanOverrides`.

| Posting | Proposed summary and skills block | Lead bullets |
|---|---|---|
| 6 | `S-A04`, `K-A04+office` | M2b and C2b |
| 7 | `S-A04`, `K-A04+office` | C1, M1 and IP2uat |
| 5 | `S-A02`, `K-A02` | IP |
| 1 | `S-[first]` kept; `K-[first]+office` | RA2 |
| 3 | v2 kept | unchanged |

- **Postings 6, 5 and 7** go from identical to 3 distinct CVs, and posting 6 differs from posting 3.
- **JD-theme hits:**
  - posting 7's summary plus skills: 9 of 9 (was 8);
  - posting 6's lead bullets: 9 of 9 (was 8). With the pending `S-C01` approved, posting 6's summary plus skills
    would reach 9 of 9 (was 7).
- **Posting 1's current summary already fits** (8 of 9), so no change is forced. Posting 3 is unchanged.

### 28.5 The proposed minimum changes (each for the owner's separate approval)

- **Registry, by the owner's approval:**
  - optionally, approve the pending summaries `S-C01` (financial products plus delivery) and `S-B01` (AI-enabled
    product innovation), after reading their exact text;
  - four positioning profiles, as metadata;
  - a core or optional mark on each achievement atom;
  - optionally, new IP statements, drafted from recorded facts.
- **Generator (code):**
  - a deterministic career family from the JD: AI Product & Digital Innovation; Product Management & Delivery;
    Financial Products & Digital Platforms; Growth & Marketing;
  - the family's profile applied before tag scoring, with today's scoring as the fallback;
  - bullets ordered by the family's priority;
  - controlled omission of optional atoms only;
  - the family, the profile and the omissions recorded in the CV record.
- **QA:** a revised A7 (section 28.6).
- **Unchanged:** the weights, the thresholds, the eligibility rules and the facts.

### 28.6 The revised A7, as proposed

- Every role and project line appears exactly once (A3 unchanged).
- Every core achievement appears exactly once.
- Every included achievement appears exactly once, in the registry's wording.
- Optional achievements may be omitted only by the selection policy, each listed in the CV record with its reason.
- Each role keeps at least one achievement.
- The registry keeps every achievement.
- A5, A6 and A8 are unchanged.

### 28.7 The builder's notes (no decision)

- **The code references hold.** The builder checked them against `1ddfc18`, the code that ran (`agents/src` has not
  changed since): A7 at `cv/qa.py:172-176`; the most detailed layout first at `cv/tailor.py:96-97`; `THEME_TAGS`, 16
  themes, at `screening/relevance.py:59-76`; `PlanOverrides` at `cv/tailor.py:44`.
- **Existing CVs would stay as they are.**
  - After a generator change, `cv_action` would say "revise" for any posting whose plan changes.
  - A revision of a CV under review is made only on the owner's `redraft_cv` decision (section 23), so nothing is
    regenerated automatically.
  - Each redraft is a new version: the earlier versions and their records stay.
  - Each counts toward the day's cap of 10: `run.py:593` counts every package made, new or revised. C3's revised v2
    was counted (section 27.3).
- **Nothing compares CVs across postings today:** QA checks each CV on its own.
  - A run-level warning when two postings' CVs have the same normalized text would have flagged this automatically.
  - It could come with the generator change. This is for the owner's consideration; it is not part of the P4.4
    session's proposal.

### 28.8 Status

- **Analysis only.** The weights, the minimum score of 50, the daily cap of 10, the eligibility rules and the approved
  facts are unchanged. All C2 and C3 outputs are preserved.
- **Each proposed change needs the owner's separate approval.** Any code change also needs a new export, new pins, a
  review and new blocks.
- **The owner's CV content review stays open.**

## 29. Career-specific positioning and the revised A7: implemented locally, for review (26 Nov 2026)

**The owner's approval,** pasted in the P4.4 session before 20:21 (+08) and relayed verbatim (employers bracketed as
positions). Key lines:
- "I accept the CV analysis recorded in report 55, section 28, commit `918c064`. I approve implementing the minimum
  career-specific positioning improvements. Avoid another lengthy implementation proposal."
- "Use the career family as the initial positioning strategy, followed by JD-specific evidence selection. Do not turn
  the four families into four fixed CV templates."
- "Do not default to the first registry entry merely because generic tags produce equal scores."
- On A7: "I approve the proposed distinction between core and optional achievements", with the conditions listed in
  section 29.6, including "approximately 450–500 words where practical, without imposing an arbitrary word limit or
  removing important evidence".
- Role directions for postings 6, 3, 5, 7 and 1, kept in the P4.4 session; they are the expectations for the
  five-posting comparison.
- **Approved:** local implementation, synthetic testing and offline previews, regression testing, local commits, and
  preparing pending statements and summaries. **Not approved:** activating unapproved evidence, regenerating any real
  CV, production access, external data transfer, email, push or deployment, and application submission.
- **Unchanged by instruction:** the minimum score of 50, 10 CVs a day, the relevance weights, the eligibility and
  duplicate checks, owner review before any application, and no automatic submission.

**The split of work (the P4.4 session's message):** the builder does the code, the synthetic tests, the docs and the
frozen copy, and does not touch `private/`. The P4.4 session then makes the private registry changes, runs the real
five-posting comparison in memory, reviews independently and prepares the owner's single package.

### 29.1 The commits (local, `918c064..db22529`)

| Commit | Scope |
|---|---|
| `9c889d5` | A8 counts numbers from approved entries only (the P4.4 session's finding) |
| `32cc5ca` | the exact-text owner approval for summaries and statements, and its CLI `pending_text` |
| `b6e530f` | the positioning module: four career families, the JD-specific vocabulary, the classifier (its message says 24 tags; there are 23) |
| `1ed77b3` | the planner: selection, tie-breaking, section and bullet order, core achievements and recorded omissions |
| `78038bb` | the revised A7, checked against an independently recomputed core set; the record's new fields |
| `5365d1c` | the pipeline stores and uses each posting's positioning; versions name left-out bullets |
| `db22529` | the read-only preview for the five-posting comparison, `preview_positioning`. **The final code commit** |

### 29.2 The career classifier (`internpilot/cv/positioning.py`)

- **The families:** AI Product & Digital Innovation (`ai_product`), Financial Products & Digital Platforms
  (`financial_products`), Product Management & Delivery (`product_delivery`), Growth & Marketing (`growth_marketing`).
- **Points for each family:**
  - the title: 4 for an AI or innovation title, 3 for a financial or growth title, 2 for a generic product or delivery
    title;
  - the JD-specific tags: each tag's strength times its weight for the family (for example UAT counts fully for
    delivery; prototyping counts half for AI product and half for delivery);
  - the industry: 3 for a financial industry (digital assets, fintech and payments, banking and capital markets);
  - the role family from screening: 1.
- **The choice:** the highest total. A tie goes to the title's points, then the tags' points, then a fixed order. The
  basis (every family's points, the title's points, the industry and role family) is recorded in the plan's trace.
- **Not a template:** the family sets the priority tags and the section order; the posting's own JD-specific tags then
  refine every choice.
- **Calibration:** on synthetic archetypes only (seven: AI product, a trading platform, lending, delivery, delivery at a
  bank, digital innovation, growth). The real five postings are the P4.4 session's comparison.

### 29.3 The JD-specific vocabulary

- **23 tags:** AI-assisted development, workflow automation, digital innovation, process improvement, requirements,
  prototyping, testing, UAT, KPI governance, dashboards, cross-functional delivery, Office, financial products, trading
  and investing, lending and liquidity, compliance, product management, product adoption, customer analysis,
  commercial impact, growth marketing, partnerships, experimentation.
- **The posting:** each requirement clause that shows a tag counts 1 (a preferred clause 0.5), at most 3; the title
  adds 2. Company boilerplate does not count; a credit-bearing condition does not count as lending. The JD's top tags
  are its four strongest.
- **The registry:** the same patterns read each entry's own text, combined with the stored tags that already carry a
  specific meaning (for example `kpi`, `dashboard`, `acceptance`). So the private registry needs no manual tagging.
- **Relevance scoring is untouched:** `THEME_TAGS` and `terms_for_cv` are unchanged. A new test pins the ten synthetic
  cases' scores, role families, industries and planning terms as they were before this change, and the weights.

### 29.4 Selection and tie-breaking (`internpilot/cv/tailor.py`)

- **An entry's relevance** is the sum of three things for each tag it shows: the family's priority weight, the
  posting's JD-specific strength, and the existing planning terms (scaled so the strongest term counts 2). That sum is
  divided by the square root of how many tags the entry shows. Tools the posting requires, and the role-family bonus,
  are added after that.
- **Why the square root (the builder's decision, beyond the design notes):** without it, a broad text that mentions a
  little of everything collects points from every family and wins everywhere. That is how one summary and skills block
  came to serve four postings (section 28). A synthetic test shows the broad first summary now wins no family.
- **Summaries and skills blocks** are chosen by relevance. On a tie the order is:
  1. more of the posting's specific tags;
  2. more of the family's tags;
  3. more of the JD's top tags;
  4. registry order, only as the last resort, and the trace says when it decided.
- **A target with no recorded positioning** (an older state) takes its family from the role family, and its JD tags
  from the planning terms that carry a specific meaning.

### 29.5 Achievements, sections and readability

- **Bullet order:** every role's and project's bullets by relevance. Roles stay in registry (chronological) order;
  projects are ordered by their strongest bullet. Project bullets were in recorded order before; they now follow
  relevance too, as the owner asked ("Bullet ordering").
- **Sections:** AI product and delivery lead with projects; financial products and growth lead with experience. A
  registry may name career ids in `projects_first_families` to decide instead. The projects heading comes from the
  career, then its role family, then the posting's.
- **Core achievements (`core_atoms`), per role and project:**
  - its most relevant achievement;
  - any achievement whose bullet shows a core tag of the family (its weight-3 tags) or one of the JD's top tags.
  - So a marketing achievement is core for a growth posting, and can be optional for an AI posting.
- **Omissions:** while the CV is above about 500 words, the least relevant optional bullet is left out. A bullet is
  never left out if it states a core achievement, if it is its role's last bullet, or if the owner specified the
  layout. Each omission is recorded with its statement, achievements and reason.
- **The plan and the private record** now carry the career, the JD's top tags, the core set, the omissions, the owner
  relevance, the word count and the positioning. The generator is `cv-engine-1.1.0`; the record schema is `2.1`.

### 29.6 The revised A7 (`internpilot/cv/qa.py`)

**The rule text:** "every role and project keeps at least one achievement; every core achievement and every included
achievement appears exactly once, in registry wording; every achievement left out is optional and recorded with its
reason".

| The owner's condition | How it holds |
|---|---|
| Preserve every achievement in the master registry | omission happens only in a CV's plan; the registry is never changed |
| Preserve all employment and project titles and dates | A3, unchanged: every employer, title and project line, with its dates, exactly once |
| Keep at least one approved achievement for every included role | A7: a role or project with no bullet fails; the planner never removes a role's last bullet |
| Core achievements stay | A7: every core achievement must be stated; the core set is recomputed by QA, not taken from the plan |
| Optional achievements omitted only by documented, role-specific rules | section 29.5; A7 fails an omission of a core achievement |
| Record every omission and its reason | A7: every achievement not stated must be recorded, naming one of the role's statements, with a reason |
| No misleading employment history | every role and project line stays (A3), each with at least one achievement (A7) |
| Every included statement stays approved and traceable | A6 (approved registry statement of that role), A8 (approved numbers only), unchanged |
| Importance depends on the family and the JD | core is decided per family and JD (section 29.5) |
| Other safeguards preserved | A1 to A6, A8 to A11 and B1 to B8 are unchanged |
| About 450 to 500 words where practical | omission only above about 500 words, and never of a core achievement |

Without a selection, A7 keeps the earlier rule (every recorded achievement, exactly once). Tests show a missing core
achievement, a silent omission, an omission without a reason, a core one recorded as left out, an unknown statement,
an empty role and a repeat all fail.

### 29.7 The exact-text approval path, its CLI, and the A8 fix

- **The registry:**
  - a `draft` source kind (no file) for text drafted for the owner;
  - summaries and statements take an approval record (the owner, the date, the SHA-256 of the exact text) and an
    evidence note; summaries also take evidence fact ids.
- **The rules:**
  - a drafted entry needs traceable facts (fact ids, or a note naming the record);
  - it is approved only with an approval naming its exact text;
  - the same record can approve a pending summary or statement seen only in prepared CVs (for example the two pending
    summaries the owner may approve);
  - a draft source cannot back a skills block;
  - nothing approves automatically.
- **`python -m internpilot.cli.pending_text draft|approve`:**
  - every file must be inside `private/`; the text is read from a file, never from the command line, and is not printed
    (its length and SHA-256 are);
  - `draft` adds the entry as pending and unplaced, so it can never be used while pending;
  - `approve` refuses unless `--expect-text-sha` equals the SHA-256 of the entry's text now. A statement is placed only
    on request: `--place append` adds it to every layout of its role as a new achievement, `--place variant-of:<id>`
    adds it as another wording of a statement with the same achievements, and `--place none` places it nowhere;
  - `--write` writes a new registry file only after it validates; it never replaces a file.
- **A8:** `numeric_tokens()` now reads approved statements, summaries and skills blocks only, so a pending draft's
  figures cannot pass. A build the owner explicitly allowed to use pending entries still counts them.

### 29.8 Versions, compatibility and the pipeline

- **Fingerprints unchanged:** the synthetic registry keeps `e076b2e5…` and the synthetic profile `fed8c277…` (both
  pinned by tests); unset new fields stay out of the registry's fingerprint.
- **The daily run** decides each evaluated posting's positioning from its verified JD and stores it (`cv_positioning`).
  A state file written before this version loads, and its postings fall back to the role family until they are
  evaluated again. A CV waiting for review is checked with a freshly decided positioning.
- **Reuse, revise or new:** the comparison now also covers bullets left out. Records made before positioning (C2's and
  C3's) have none, and still compare. A positioning that changes a CV gives "revise" (a revision is available), with
  reasons such as "summary changed", "skills block changed", "statements changed", "layout changed" or "optional
  achievements left out (recorded)". **A new version is still made only on the owner's `redraft_cv` decision**, and
  every version made counts toward the day's cap of 10.

### 29.9 The preview for the five-posting comparison

`python -m internpilot.cli.preview_positioning --postings <file> --profile <file> --registry <file> --state
<run>/state.json --now <time> [--resolutions <file>] [--root <repository>]`:
- read only: it screens and plans each posting in memory, and writes, renders and sends nothing;
- for each posting it prints, next to the latest valid version's record:
  - the family and its basis;
  - the summary and skills block;
  - the lead bullets and strongest evidence;
  - the core set and the bullets left out, with reasons;
  - the JD-to-evidence coverage;
  - the word count;
  - the reuse / revise / new decision;
- it prints positions, job keys, registry ids, tags and counts, never CV text. The output is private (job keys name
  employers).

### 29.10 Tests and checks

- **The worker suite:** 1,342 passed, 35 skipped, 0 failed (it was 1,269; 73 new tests), with the usual command
  (`env -i`, the venv Python, `-B`, no extra `-q`).
- **`mypy --strict`:** clean, 77 files. **`ruff`:** clean on the source and on the test folders this work touches.
- **New tests:**
  - `test_pos_numbers.py`, `test_pos_text_approval.py`, `test_pos_positioning.py`, `test_pos_plan.py` and
    `test_pos_a7.py`, in `agents/tests/cv`;
  - `test_pos_relevance_unchanged.py`, in `agents/tests/screening`;
  - `test_pos_pipeline.py`, in `agents/tests/pipeline`;
  - `test_pos_preview_cli.py`, in `agents/tests/cli`.
- **Changed test:** the compaction test now asserts the rule (the least relevant role compacts first) instead of one
  pinned role, which positioning legitimately changes.
- **Rendering:** the suite's render tests stay skipped (no document tools on its PATH), as before. The end-to-end
  check with real rendering is the helper v3 rehearsal (section 29.11).

### 29.11 The frozen copy and the rehearsal

- **The export:** `build/p52-item4/db22529`, made by `git archive` of `agents/src` and `packages/cv-builder` at
  `db22529`. Digest `6c544e8ae906bc620c8e343fa3a64a9fcecf81c40cfbcf60726cf82f991fd189` (computed as the helper
  does), 89 files, no bytecode caches.
  - Against `1ddfc18`: 5 modules added (`cli/pending_text.py`, `cli/preview_positioning.py`, `cv/drafts.py`,
    `cv/positioning.py`, `cv/preview.py`); 6 changed (`cv/package.py`, `cv/qa.py`, `cv/registry.py`, `cv/tailor.py`,
    `cv/versions.py`, `pipeline/run.py`); none removed.
- **Helper v3:** unchanged, `d67040b4…`.
- **The rehearsal** (`p55-c3/rehearse_c2v3.py`, `a7bdce3b…`, unchanged) on `db22529`: **14 of 14 scenarios, 148 of
  148 checks**.
  - It used synthetic data, the real document tools inside the pinned sandbox, and nothing new appeared in
    `~/Library`.
  - The completed scenarios made real synthetic CVs with `cv-engine-1.1.0`. Each passed its 19 checks, the revised A7
    included ("core 4 present; 9 stated; 0 optional left out").
  - The chained run reused every CV, the owner's resolution led to one new CV, and a redraft of an unchanged CV was
    refused.
  - Those synthetic CVs are under 500 words, so no omission was rendered; the unit tests cover omissions.

### 29.12 For the review: decisions and open points

- **Material: the classifier was calibrated on synthetic archetypes only.** The real five postings may classify
  differently from the owner's directions. The preview shows each posting's family with its points, so a misfit is
  visible before any CV is made.
- **Decisions beyond the design notes:**
  - the square-root breadth rule (section 29.4);
  - financial products and growth lead with experience (postings currently led with projects will change order);
  - project bullets follow relevance;
  - a target with no recorded positioning falls back to the role family.
- **Not implemented:** fixed per-achievement core marks in the registry. Core is decided by the family and JD rules
  only.
- **Unchanged and still open:** requirement (b), the helper ignoring Finder metadata in the seed folder, before the
  next cycle. The next run would seed from C3's folder.
- **Nothing ran for real:** no real CV was made or regenerated, nothing in `private/` was read or written by the
  builder, and nothing was pushed.
- **Next (the P4.4 session):**
  1. the private registry changes through `pending_text` (drafts A and B pending; the pending summaries' approvals
     only after the owner's exact-text approval);
  2. the real five-posting comparison with `preview_positioning`;
  3. an independent review of `918c064..db22529`;
  4. the owner's single package.

## 30. Positioning calibrated after the P4.4 session's review of the real preview (26 Nov 2026)

**Recorded from the P4.4 session's message.**
- **The review:** the code of `918c064..db22529` is sound. The real five-posting preview (read only, positions only),
  however, showed calibration defects: the risk flagged in section 29.12, confirmed.
- **The fix:** made within the approved scope. It is not a new feature, and not an owner approval round.
- **Unchanged:** earlier sections stay as written.
- **The content rule:** registry IDs and positions only. The registry's first summary appears as `S-[first]`, as in
  section 28.

### 30.1 What the review found sound

- the independent suite on `db22529` (1,342 passed, 35 skipped, 0 failed); the export digest recomputed, 89 files,
  equal to the commit;
- the A8 fix; the draft and approval path (no approval without an exact-SHA record, traceable facts required, no draft
  behind a skills block);
- the revised A7 (core within stated, stated and recorded-omitted equal to the full set, at least one per role, every
  role present, a reason required, core recomputed independently); the tie-break order; generator 1.1.0 and schema 2.1.
- The P4.4 session has entered drafts A and B privately, pending and unplaced, in registry `2026-11-26.4` (`.3` kept).

### 30.2 The real preview against the owner's directions

| Posting | The preview on `db22529` | The owner's direction |
|---|---|---|
| 5 | Product Management & Delivery (18.5 against AI Product's 17.5; the title gave AI 4, product 2), so `S-A04` and `K-A04` | "Position me as an AI product owner and builder." |
| 6 | Financial Products, right; but `S-[first]` and `K-A02`; `M2a`, a user-growth achievement, left out, while `D1a` ranked among the strongest | "digital financial products, trading platforms, product adoption, analytics and commercial impact" |
| 1 | AI Product, right; but `RA2` left out (relevance 0), and no Office variant | "process improvement"; "Include relevant approved Office evidence" |
| 7 | Product Management & Delivery, right; but `K-A04` rather than `K-A04+office` | "Office" |
| 3 | Product Management & Delivery (financial 4.5, delivery 8.5); the plan equals v2 except two omissions | "Lending, Liquidity, financial product delivery and customer analysis"; keep v2 unless meaningfully better |

### 30.3 The causes (found with generic phrases) and the fixes

| Rule | Cause | Fix (`cv/positioning.py`, `cv/tailor.py`) |
|---|---|---|
| (a) | "partners" alone counted as partnerships | business-development context only: partnerships, alliances, business development, affiliates, partner programmes, referral programmes, KOLs, influencers |
| (b) | an improvement to how work is done counted only as adoption | process improvement also matches improving or improvements of a process, workflow or operations, and analysis turned into improvements; "improved user satisfaction" alone does not count |
| (c) | a user-growth figure counted only as adoption | commercial impact also covers user, customer or merchant growth figures, trading and transaction volumes, money figures, market share and cost savings |
| (d) | finance words in a title did not count | finance, trade finance, banking, payments, lending, liquidity, investing, trading, treasury and wealth count in a title; finance as a domain counts in the body; a finance team does not; "invest" no longer matches "investigation" |
| (e) | an AI title did not decide the family | title intent: a title naming AI (AI, GenAI, generative AI, LLM, machine learning) decides AI Product, one naming finance decides Financial Products, unless another family's JD tag points are at least double and 4 more; the basis says which |
| (f) | the breadth rule penalised relevant richness | the weighted matches are divided by the square root of one plus the number of tags the posting gives no weight |
| (g) | the Office variant lost a tie to its base block | when the posting signals Office, Excel or Microsoft tools (a JD tag, or a tool need from screening) and the chosen block has an approved `<id>+office` variant, the variant is used; the trace says so |

**Unchanged:** the relevance scores (the pinned test passes), the weights, the minimum score, the daily cap, the
eligibility and duplicate checks, and the A7 rules.

### 30.4 Commits, tests and the frozen copy

- **Commits:**
  - `91898b5`: the calibration, rules (a) to (g);
  - `9ea55a5`: the calibration tests and one code comment rephrased with synthetic wording. The review's probe phrases
    may echo real CV text or real posting titles, which stay out of git. **The final code commit.**
- **Tests:** `test_pos_calibration.py`, 24 cases (rule (a) 6, (b) 6, (c) 6, (d) 1, (e) 2, (f) 1, (g) 2), on generic
  phrases and fictional postings only.
  - One planner test now gives its posting a partnerships-only JD. Under rule (f), a bullet showing three growth tags
    rightly leads when the JD asks for growth too.
- **The worker suite:** 1,366 passed, 35 skipped, 0 failed. `mypy --strict` clean (77 files); `ruff` clean.
- **The export:** `build/p52-item4/9ea55a5`, digest `52c1756fe42756e86e0aab9feba90143a20db0d1619276e638a2f93f20e52702`,
  89 files, no bytecode caches. Against `db22529`, only `cv/positioning.py` and `cv/tailor.py` differ.
  - `db22529` and the intermediate `91898b5` are superseded. The rehearsal of `91898b5` was stopped after its first
    scenario passed, because the comment fix followed.
- **Helper v3:** unchanged, `d67040b4…`.
- **The rehearsal on `9ea55a5`:** 14 of 14 scenarios, 148 of 148 checks.
  - It used synthetic data, the real document tools inside the pinned sandbox, and nothing new appeared in
    `~/Library`.
  - No process was left after it, nor after the stopped rehearsal of `91898b5`.

### 30.5 Next

- **The P4.4 session re-runs the real preview** on the five postings with export `9ea55a5` (read only), against the
  owner's directions. Then the review and the owner's single package.
- **No tuning on the real postings' text:** the rules stay generic.
- **Still open, unchanged:** requirement (b), the helper ignoring Finder metadata in the seed folder.

## 31. C3 closed: the owner's acceptance, Application Mode, the history remediation and the application package (26 Nov 2026; recorded 1 Dec)

**Recorded from the P4.4 session's messages,** with the builder's own read-only checks where stated. Earlier sections
stay as written. Positions only; no employer, title or CV text.

### 31.1 The owner's acceptance of the CV content

Pasted in the P4.4 session, received before 21:28 (+08) on 26 Nov 2026; verbatim, with the employer bracketed:
- "I have reviewed the existing CVs and am satisfied with their overall content, structure, factual accuracy and
  professional quality. I consider the current CV quality sufficient for internship applications."
- "Record my acceptance of the existing reviewed CV content. Preserve all approved CV versions and evidence records.
  Complete any already-approved final calibration work without introducing new optimization cycles. Keep [posting 3]
  version 2. Do not regenerate existing CVs unless there is a meaningful improvement or factual correction. Stop
  further CV optimization unless a material issue is identified. I do not want additional calibration rounds, keyword
  optimization or template redesign."

**This closes the C3 content review,** open since section 27.10.
- **The CVs in use,** all from `c2_run/20261126T115307Z`: posting 6 v1, posting 3 v2, posting 5 v1, posting 7 v1 and
  posting 1 v1.
- **The four follow-up fixes were not taken up.**
- **Still pending, not approved and not active:** drafts A and B, and the summaries `S-C01` and `S-B01`.

### 31.2 Application Mode and the feature freeze

The owner's words, from the same message:
- **Preserved:** "Minimum CV generation score of 50. Maximum of 10 CV generations per day. Current relevance scoring
  weights. Existing eligibility and duplicate checks. Evidence-based CV generation. CV versioning and reuse.
  Mandatory owner review. Disabled automatic application submission."
- **The limit on new work:** "Only address material security, privacy, factual accuracy, data integrity or
  operational reliability issues."
- **The remaining approved tasks:** "Local Git history privacy remediation. Database-level cumulative daily CV cap.
  Finder metadata handling. Secure GitHub synchronization preparation. Controlled live discovery. Notification
  testing preparation. Daily automation readiness. Provide one consolidated go-live readiness report with remaining
  blockers and exact execution steps. Avoid unnecessary intermediate approval rounds."
- **The mode:** "Transition from Development Mode to Application Mode."
- **Still needing separate approvals:** "Do not submit applications, push GitHub, deploy, modify production or
  activate external email delivery without the required separate approvals."

### 31.3 The history remediation (the P4.4 session, 21:29 +08, owner-approved)

**As relayed:**
- A scan of all 77 unpushed commits, diffs and messages, found private-looking text only in `91898b5`: 6 lines, the
  probe phrases of section 30.4.
- `91898b5` and `9ea55a5` are now **one commit, `cefc258`** (parent `5ad13e0`). Its tree is the former `9ea55a5`'s,
  and its message notes the remediation. `87663b3` was replayed as **`9516428`**, with the same tree.
- It used `update-ref` with an old-value guard, and the working tree stayed clean.
- The superseded export folder `build/p52-item4/91898b5` (git-ignored) was deleted.
- A second scan of everything reachable from the branch found 0 sensitive lines.
- `91898b5` survives only in the local reflog. It was never pushed, and no branch contains it. A full purge is
  repository-wide and was not done; it is an optional owner step (report 56, section 5.5).

**The builder's read-only checks:**
- the trees are equal: `cefc258` and the former `9ea55a5`; `9516428` and the former `87663b3`;
- the parents are as stated, and no branch contains `91898b5`;
- the probe phrases appear 0 times in the diffs and messages of the unpushed range;
- the export folder `9ea55a5` equals `cefc258`'s exported paths, file for file.

**How to read earlier sections:** where section 30 names `91898b5` or `9ea55a5`, the commit is now `cefc258`; where
it names `87663b3`, it is `9516428`. The export folder keeps the name `9ea55a5`; `7f40ab8` now supersedes it.

**The builder's lesson:** a reviewer's probe phrases are never copied into tests, comments or commit messages.
Synthetic wording and different figures are used from the start.

### 31.4 The five postings confirmed open (the P4.4 session, 21:30 +08)

- Read from the official job feeds and pages, 2 s apart; nothing about the candidate was sent.
- **Postings 1, 6 and 7:** the job feed says posted and open to applications, with no end date.
- **Postings 5 and 3:** the page is live with an apply control and no closed notice.
- **No posting states an application deadline.**

### 31.5 The application package (the P4.4 session, private)

- **Where:** `private/internpilot2/applications/2026-11-26/`, mode 700, git-ignored.
- **What:** five priority folders, each holding the latest reviewed CV as a PDF and a DOCX copy. The 10 files each
  have the SHA-256 of their original in the C3 run folder. Plus a README, a manifest and checksums.
- **The original run folders are untouched:** copies only.
- **Nothing is marked submitted.** A submission is recorded in the history only when the owner confirms it.

| Priority | Posting | Status | Score | Before applying |
|---|---|---|---|---|
| 1 | 6 | ready | 92.2 | |
| 2 | 3 (v2) | ready | 86.6 | confirm the work rights |
| 3 | 5 | ready | 84.0 | confirm the intake dates |
| 4 | 7 | ready | 79.0 | |
| 5 | 1 | open, but confirm the duration first | 71.2 | 16 to 24 weeks against the six-month requirement, kept open |

### 31.6 The readiness tasks

The builder's part of the remaining approved tasks is report 56: helper v4 for Finder metadata, proposal 010 for the
daily CV cap in the database, the GitHub synchronization package, the controlled discovery blocks, the notification
test plan and the daily scheduler entry. Nothing in it ran on a live system.
