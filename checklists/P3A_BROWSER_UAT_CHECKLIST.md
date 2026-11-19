# P3-A Browser UAT Checklist (owner-run, hosted data, your account only)

Record each step as **PASS / FAIL / BLOCKED** with evidence type: `screenshot <file>` or `owner-attested`. Save the filled copy as `checklists/evidence/p3a_uat_<date>.md`. Nothing here contacts employers, runs discovery, calls a model or changes safeguards; every write is one of your own clicks through the owner-checked functions.

Preconditions: `cd ~/code/internpilot-ai && npm install`; in `apps/web`: `npx tsc --noEmit && npx eslint . && npx vitest run` (expect 53 passed) then `npm run dev`; `.env.local` unchanged (`SUBMISSION_MODE=disabled`).

## A. Access control (signed out, then signed in)
| # | Step | Expected | Result | Evidence |
|---|---|---|---|---|
| A1 | Signed out: open `/history`, `/history/<any uuid>`, `/profile`, `/profile/review` | each redirects to `/login` | | |
| A2 | Signed out: `curl -i http://localhost:3000/api/jobs` | `401 UNAUTHENTICATED` JSON, no data | | |
| A3 | Sign in; nav shows **History** between Profile and Activity; sidebar shows Submission mode `disabled` | | | |

## B. Profile
| # | Step | Expected | Result | Evidence |
|---|---|---|---|---|
| B1 | *Imported evidence facts* card | 45 facts; groups Professional / Academic / Education; badges show `CV-reported` (30) or `self-reported` (15), class `T3`, `unverified`; 7 achievements carry "quantified — stronger (third-party) evidence recommended"; any Exercise A / Exercise B / Exercise C claim shows `excluded exercise` | | |
| B2 | Header line | "45 facts · 0 verified (0 independently corroborated) · 45 unverified · 7 of 7 quantified achievements still flagged" | | |
| B3 | *Original documents*: Kind list | Master CV, Prior tailored CV, Transcript, Portfolio, Eligibility document, Application receipt, Other | | |
| B4 | Upload master CV (PDF or DOCX, label `CV-003 master`) | status `uploaded`, size shown, kind label "Master CV (original)"; `download (60 s link)` opens the file | | |
| B5 | Try uploading a PNG as kind Master CV | refused: "Images are accepted only as application receipts" | | |
| B6 | *Add or edit facts*: add one test fact (category other, claim `UAT test fact`, source `uat`) | appears unverified, trust `unverified`/`owner-reported` | | |

## C. Evidence review (`/profile/review`)
| # | Step | Expected | Result | Evidence |
|---|---|---|---|---|
| C1 | Choose the master CV → *Extract and match* | line "Extracted N characters from P page(s) via pdf-text/docx"; N is in the thousands for a real CV | | |
| C2 | Each fact shows up to 3 excerpts with overlap %; facts absent from the CV show "No overlapping excerpt" | | | |
| C3 | Accept the `UAT test fact` (decision Accept, document = none) | message "Recorded: accept"; badges `verified · owner attested`, `verified by owner`; review history shows `fact_verified` | | |
| C4 | Accept one **education** fact with the master CV: the claim ↔ document review box appears with the top excerpt pre-filled; submit without changing it | badge `verified · document-backed` + `CV match — the CV states it; not independent corroboration` | | |
| C4b | Same, but clear the excerpt box first | refused: "Quote the excerpt (20+ characters)…" | | |
| C5 | Open Accept on a **quantified achievement**: evidence dropdown | lists master CV / portfolio (/ letter after 005) — **no transcript**; with the CV selected the preview says "Will be recorded as CV match"; the stronger-evidence badge stays after accepting | | |
| C5b | (after 005 only) select a letter, tick all three confirmations, paste an excerpt with a different figure | preview and server say "does not contain the claim's figure"; nothing recorded | | |
| C6 | Decision Unverify on C3's fact | returns to `unverified`, trust falls back; history shows `fact_unverified` | | |
| C7 | Decision Reject on the `UAT test fact` with note `uat` | badge `rejected <date>`, provenance line shows note; fact stays unverified | | |
| C8 | Decision Edit on an unverified fact (change one word), then Accept attempt on an `excluded exercise` fact | edit saved, still unverified; excluded fact offers no action / server refuses | | |
| C9 | Select a *Prior tailored CV* as source | excerpts are shown for reading, but it is not offered as evidence in Accept | | |

## D. Eligibility (Profile page)
| # | Step | Expected | Result | Evidence |
|---|---|---|---|---|
| D1 | Checklist E1–E11 initial state | every item `needs_review`, evidence `none`; note "Not yet saved" | | |
| D2 | Set E8 to `owner_confirmed` with evidence `owner attestation` but **no date** → Save | refused: "A confirmed item needs a confirmation date" | | |
| D3 | Set E8 `owner_confirmed`, evidence type, today's date; leave the rest `needs_review`; hard statuses `needs_review`; Save | "saved as a new profile version"; Career brief version number +1; "Last saved <date>" | | |
| D4 | Hard status work authorisation `owner_confirmed` **without** ticking attestation → Save | refused: attestation and statement required | | |
| D5 | Activity page | shows the eligibility audit event for D3 (no document numbers anywhere) | | |

## E. History (`/history`)
| # | Step | Expected | Result | Evidence |
|---|---|---|---|---|
| E1 | Cards | research: 16 CV drafted · 30 researched; submission: 0 submitted · 0 not submitted · 46 unknown; **applications 0 confirmed** | | |
| E2 | *Possible duplicates* | [employer] APP-004 / APP-038 and [employer] APP-013 / APP-019 listed (title overlap %) | | |
| E3 | *Employer groups* | `bytedance — [employer] / [employer]: N rows, 0 confirmed submissions` | | |
| E4 | Filter `research_stage=cv_drafted` → Apply; then search `[employer]` | 16 rows; then only [employer] rows; Reset restores 46 | | |
| E5 | Open a `cv_drafted` row | badges research `cv_drafted`, submission `unknown`, progress `none`; CV column "ref only"; timeline has the `imported` event; Progress form disabled | | |
| E6 | Section 1 Link: paste an `http://` URL | refused: "Only https URLs" | | |
| E7 | Section 1 Link: a valid `https://` posting URL + requisition id | saved; Identity column shows url/key; timeline `identity_linked` | | |
| E8 | Section 2: submit with date but neither receipt nor attestation | refused | | |
| E9 | Section 2 on one row you really applied to: date + attestation checkbox + statement | row becomes `submitted` · T2; cards show **1 confirmed**; timeline `submission_recorded`; Section 2 now says "immutable"; Progress form enabled | | |
| E10 | Section 3: set progress `acknowledged` with date | badge `acknowledged`; timeline `progress_set` | | |
| E11 | Section 4 on a row you never applied to: Mark not submitted, note | badge `not_submitted`; cards update; confirmed count unchanged | | |
| E12 | Upload a receipt (kind Application receipt, PNG) on Profile, then record a submission with it on another row | row `submitted` · T1 "receipt document" | | |
| E13 | Jobs page → *Prior* column | the row linked in E7, if its URL/key matches a discovered job, shows "previously applied <date>" (if E9) or "possible prior application — review"; unrelated jobs show nothing; nothing was merged | | |

## F. Sign-off
| Item | Value |
|---|---|
| Date / commit tested | |
| Steps PASS / FAIL / BLOCKED | |
| Screenshots attached | |
| Owner-attested steps (listed by number) | |
| Decision | ACCEPT P3-A / NOT YET |
