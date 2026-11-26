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
