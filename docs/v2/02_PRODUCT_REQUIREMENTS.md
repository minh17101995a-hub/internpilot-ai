# InternPilot AI 2.0 — Product requirements

Supersedes the automation sections of `docs/01_PRD.md` for the 2.0 workflow. Everything else there still applies.

## Purpose

Find internships, check them against the official posting, prepare a tailored CV from approved evidence, and tell the
owner. The owner reviews and applies. **The system never submits an application, opens an employer form, creates an
account or contacts an employer.**

    Discover → Verify JD → Evaluate → Tailor CV → QA → Tell the owner → Owner review → Owner applies

## Rules that cannot be configured away

| # | Rule | Enforced in |
|---|---|---|
| R1 | No application is submitted by the system | Worker start-up, queue function, dispatch (existing); the daily run has no submit path |
| R2 | A role is "submitted" only on the owner's own statement with a date. Opening a posting or downloading a CV never counts | State machine, proposal 007, review form |
| R3 | A posting with a mandatory language the owner has not verified is excluded | Gate G10 |
| R4 | Unknown is never treated as eligible | Screening decision, policy |
| R5 | A mandatory conflict overrides any score and cannot be overridden | Policy, state machine, proposal 007 |
| R6 | A CV contains only owner-approved evidence; no skill, number or date is invented | Evidence registry, document QA |
| R7 | A document that fails QA is never announced | Notification templates |
| R8 | Work authorisation, school approval and employer declarations are the owner's to answer | Requirement checks (never "pass") |
| R9 | Private data stays in private storage or the git-ignored `private/` folder | Path guard, `.gitignore`, tests |
| R10 | An existing CV file is never overwritten; a change is a new version | CV package builder |

## Modules

**A. Discovery.** Read-only sources, Greenhouse and Lever first (existing). Identity = provider, site and posting id where
the link carries them; otherwise employer and requisition id; otherwise employer and canonical link. Tracking parameters
are ignored. Each observation is a timestamped snapshot; a run reports new, changed, reopened and closed postings.

**B. Eligibility screening.** Deterministic checks, each with the posting excerpt it relied on:

| Check | Fail (excluded) | Blocks automation (owner decides) | Carried as a condition |
|---|---|---|---|
| Language (G10) | Mandatory language not verified | Language named, strength unclear | Preferred language not held |
| Role type | Not an internship | Type unclear | — |
| Location | On-site outside Singapore | Multi-location or unclear | Remote: hiring entity and location limits to confirm |
| Period | Stated period does not overlap availability | Starts before or ends after availability; minimum duration too long; vague timing | Dates not stated (intake unknown) |
| Degree level | Posting excludes the owner's level | Wording names another level only | — |
| Technical skills | — | Mandatory tool not on the verified record | Preferred tools not held (affects the score only) |
| Work authorisation | — | Posting states a citizenship, residency, pass or sponsorship condition | Always: the owner answers declarations |
| School approval | — | Credit-bearing, endorsement letter or leave of absence asked for | Always: approval is owner-reported unless documented |
| Academic criteria, graduation cohort, security clearance | — | Stated | — |

**C. Relevance.** Five dimensions weighted to 100: evidence match 35, career alignment 25, industry advantage 15, skill
readiness 15, seniority and scope 10 (owner-approved provisionally for testing, 18 Nov 2026; previously 35/20/15/20/10). Each dimension lists its reason and the evidence ids used. The score orders work for
review. It is not a probability of an interview or an offer.

**D. CV tailoring.** Approved registry entries only; role-specific summary and skills block chosen from approved ones;
achievements reordered, never rewritten. Output: editable DOCX and matching PDF, one A4 page preferred, template
`ats-a4-v1`. QA checks content against the registry, numbers, dates, forbidden wording, DOCX/PDF equality, page count,
fonts and layout. Each package records template, registry and JD snapshot hashes.

**E. Notifications.** A daily digest of new relevant roles and a CV-ready alert per QA-passed package. Content: role,
employer, fit, open conditions, official posting link, link into the signed-in app. No CV text, no file links. One
digest per day, each alert once, bounded retries, every attempt recorded. Delivery is separate from application.

**F. Review dashboard.** Discover (Jobs), Shortlist and CV review queue (Review), Application tracker (Pipeline and
History), Evidence registry (Profile), Runs and audit log (Dashboard and Activity).

## States

    DISCOVERED → JD_VERIFIED → EVALUATED → SHORTLISTED → CV_DRAFTED → QA_PASSED → READY_FOR_OWNER_REVIEW
      → OWNER_REVIEWED → SUBMITTED_USER_CONFIRMED

Side branches: INELIGIBLE, NEEDS_CONFIRMATION, SOURCE_LIMITED, ARCHIVED, QA_FAILED, REJECTED_BY_OWNER, CLOSED, DUPLICATE.
Every transition carries evidence (snapshot hash, evaluation hash, CV hash or a written reason), is recorded in an
append-only log with an idempotency key, and is validated in the worker and again in the database.

## Automation policy (initial settings)

| Setting | Value |
|---|---|
| Run | Once a day, 09:00 Asia/Singapore (`DAILY_RUN_LOCAL_TIME=09:00`) |
| Score 80–100, screening clear, JD verified | CV prepared automatically |
| Score 65–79 | Review queue, no automatic CV |
| Score below 65 | Archived |
| Mandatory conflict | Excluded whatever the score |
| CV packages per run | 3 per local date, highest score first; a role held back keeps its CV owed and gets it on a later day while the posting is still listed |
| Failed JD read | 3 attempts, then waits for the owner |
| Failed document build | 2 attempts, then waits for the owner |
| Manual override | Owner only, with a written reason; never past a mandatory conflict |

## Out of scope in this release

Live email delivery; worker handlers that write evaluations and CV packages to the hosted database; CV preview and
download in the web app; reading employer sites other than Greenhouse and Lever; model-written summaries.
