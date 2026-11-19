# 01 — Product Requirements Document (PRD)

## Executive summary
**InternPilot AI** is a single-user application operating system for Singapore internships. It finds currently advertised opportunities, assesses verified eligibility and strategic fit, tailors an evidence-grounded CV for every selected JD, asks the owner to review each application package, and assists/submits only using a technically and contractually allowed channel. Priority opportunities are surfaced promptly; normal opportunities arrive in a daily shortlist.

## User, context and assumptions
- Primary user: experienced business/growth leader completing MSc Business AI (university), pursuing a Singapore internship from Jan 2027 for approximately 6 months. Confirm exact dates, programme internship rules and authorization using user-provided evidence.
- Prefer career tracks: (1) AI Product / Strategy / Transformation, (2) Innovation / Product Operations / Venture Building, (3) Growth / Fintech Strategy / GTM.
- Exclude by default: core-only ML research, SWE, data science/quant engineering or roles requiring undisclosed specialized qualifications.
- Target a meaningful **qualified and confirmed applications** funnel, not unreviewed mass applications.

## User stories / functional requirements
| ID | Priority | Requirement | Acceptance |
|---|---|---|---|
| FR-01 | P0 | Import CV and career brief into private source of truth | Facts visible with source, confidence and owner confirmation |
| FR-02 | P0 | Discover published Greenhouse + Lever jobs daily | Verifiable URLs, source status and timestamps; partial failures tolerated |
| FR-03 | P0 | Normalize, deduplicate, freshness-check jobs | Repeated scans idempotent; one canonical role per employer/posting |
| FR-04 | P0 | Separate eligibility gate from weighted match score | Ineligible not ranked for application; unknown human review |
| FR-05 | P0 | Explain fit and evidence gaps | Every scored job has evidence citation IDs and constraints |
| FR-06 | P0 | Generate job-tailored CV and optional letter | Provenance-verified facts only; DOCX and PDF versions |
| FR-07 | P0 | Present job, JD, CV, disclosures and answers for approval | Approve/reject/revise; per-package immutable fingerprint |
| FR-08 | P0 | Private dashboard: discovered, shortlist, approvals, tracker | Authenticated user only; source and action history visible |
| FR-09 | P0 | Manual/assisted application pathway | Applicant completes submit; system records status evidence |
| FR-10 | P1 | Gmail LinkedIn job alerts ingestion | Consent, least privilege, dedupe, never scrape LinkedIn |
| FR-11 | P1 | Event-style priority notification after each scan | Eligibility confirmed + score >=90; deduplicated notifications |
| FR-12 | P1 | Permitted browser-assisted submission after approval | Mock tests, ToS/permission gate, human MFA/CAPTCHA handoff |
| FR-13 | P1 | Confirmation capture and outcome tracking | `applied` only after evidence, no repeat submits |
| FR-14 | P2 | Additional approved source adapters / permitted ATS APIs | Contract tests, source permissions, anti-abuse safeguards |
| FR-15 | P2 | Weekly response/interview performance report | Explain denominators and event dates |

## Business / matching rules
1. `internship_type` and role location must be supported by observed evidence, not keyword alone; when unclear `needs_review`.
2. Candidate work authorization, school credit criteria, internship dates and graduate status: require explicit owner-confirmed facts; missing information blocks submit.
3. Weighted score: alignment 30, skills/evidence 25, timing/eligibility 20, industry 10, learning 10, recency 5. Score is **priority signal, not eligibility proof**.
4. >=90: priority alert; 80-89: daily shortlist; 70-79: watchlist; <70: archive. Thresholds tunable with review data.
5. Only job descriptions from reputable verifiable URLs; do not fabricate missing job requirements or salaries.
6. Application is never submitted without exact approved package snapshot and any required answers confirmed.
7. If job closes before approval, mark stale/closed, revoke pending application and notify owner.

## Primary workflows
**A. Morning batch:** scheduled fetch -> normalize -> deduplicate -> hard filters -> score -> generate top N CVs -> human review queue -> digest.
**B. Priority:** on source refresh -> new eligible >=90 -> prepare package -> immediate approval request -> approved execution queue.
**C. Revision:** human requests edits -> new resume version -> QA -> re-approval; previous approval invalidated.
**D. Submit:** approval verification -> permitted mode check -> recheck job/form -> answer completeness -> submit OR handoff -> receipt -> tracker.
**E. Reconciliation:** ambiguous submit outcome -> needs_verification -> human checks employer receipt before new action.

## UX screens
1. Dashboard: daily KPIs, latest run status, alerts, pending review.
2. Jobs: searchable/sortable results with filters and fit explanation.
3. Job detail: source JD, company, eligibility, evidence gaps, posting URL.
4. Application Review: side-by-side JD, CV PDF, proposed answers, editable feedback; explicit Approve/Reject/Revise.
5. Pipeline: discovered, qualified, drafted, pending review, approved, manual handoff, applied, response, interview, offer, rejected.
6. Candidate Profile: verified facts with source IDs; edit/confirm work authorization and preferences.
7. Settings: source lists, schedule (SGT), notification channels, disabled auto-submit control, secrets/connectors.
8. Activity Log: agent runs, failed sources, approve/submit events with confirmation.

## Out of scope (MVP)
- Autonomous applications without per-role approval; bulk spam; fake references; employer impersonation.
- LinkedIn automation/scraping/Easy Apply bots, bypassing CAPTCHA/MFA or ToS restrictions.
- Live commercial scraping provider and paid sourcing subscriptions.
- Automatic interviews, psychometric tests, take-home tasks or employer communication.
- Claiming guaranteed visa/eligibility; school-specific legal advice.

## Nonfunctional requirements
- Security: authenticated access; row-level controls; no public candidate files; encrypted secrets.
- Data quality: source + captured-at for extracted facts; explain unknowns; no fabricated jobs.
- Reliability: retry external GET with exponential backoff and limits; durable queue, idempotency, audit trail.
- Explainability: explicit eligibility rationale, score breakdown, CV statement provenance.
- Cost: budget guardrails, per-run usage recording, max N CV drafts/day.
- Usability: mobile-friendly daily digest, full desktop approval view.

## Success measures (pilot)
- 0 unauthorized and duplicate submissions; 0 unsupported facts in approved CVs.
- >=95% ingestion idempotency on fixtures and stable real boards (aim 100%).
- All qualified jobs have actionable review status and source citations.
- Owner time per approved application measured against manual baseline; hypothesized 50% reduction, **to be tested**.
- Applied -> Interview rate measured only on applications with confirmed delivery and sufficient response window.

## Open items to confirm
Actual master CV, contact details, expected graduation/availability, school rules, sponsorship status, GPA policy, target company list, resume format, notification channel/recipient, budget and approved application channels. Mark unknown; never guess.
