# 08 — Delivery Roadmap / RACI / Exit Gates

## Four development phases, eight Claude Code prompts
| Phase | Target | Prompts | Primary outputs | Go / no-go criteria |
|---|---|---|---|---|
| 0. Design freeze | Day 0–1 | P0 | PRD review, ADRs, updated schemas, blockers | Owner approves architecture & permissions |
| 1. Discovery foundation | Week 1 | P1+P2 | Private app + candidate facts + real read-only jobs | Two sources + idempotent scan + auth/RLS |
| 2. Matching & documents | Week 2 | P3+P4 | Eligibility score and truthful tailored PDFs | Evidence QA + 3 diverse role-specific PDFs |
| 3. Review workflow | Week 3 | P5 | Approval UI, immutable package binding, notifications | No submit without approval, invalidation on change |
| 4. Execution & production | Weeks 4–6 | P6+P7 | Assisted submission, optional controlled automation, deploy | Mock 0 unauthorized/duplicates, receipts, security UAT |

Estimates reflect a single developer assisted by AI, not guaranteed delivery dates. External OAuth verification, paid hosting, school eligibility checks and ATS permissions may extend timing.

## Responsibility model
- **Human owner:** approves CV facts, criteria, model score overrides, spending, integrations, per-job package and each go-live gate.
- **Claude Code:** implements phase scoped code/tests/docs, outputs limitations and demonstrated evidence.
- **AI runtime:** read-only sourcing, scoring and drafting; optional approved execution strictly within gate.
- **Scheduler:** runs refresh, enqueues work; never independently grants submission permission.

## MVP cutline
**First useful MVP** after P4: daily authentic job shortlist with tailored CVs (no automatic external submission).
**First usable end-to-end** after P5: owner approves/rejects each package and manually applies with tracker.
**Automation-enabled** after P6 only for an explicitly approved website/channel.

## Scope tradeoffs
- Start with Greenhouse and Lever, no Workday or undocumented portals.
- Use a reusable ATS-friendly CV template, not unlimited generated design layouts.
- Single-user account first, no team/collaboration features.
- Separate worker and web app even if it increases initial setup time, to avoid long-running serverless tasks.
- No prediction of hire probability from unvalidated model scores.

## Review cadence
- After each prompt: functional demo, test report, issue list, owner signoff.
- Weekly: review 10 AI-selected jobs and 5 CVs for precision and hallucinations; tune scoring thresholds.
- Before enabling any live submit: check tests T15–T20 and site-specific permission checklist.
