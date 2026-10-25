# InternPilot AI — Build-Ready Kit
**Version:** 1.0 | **Date:** 2026-10-25 | **Owner:** single-user pilot | **Language:** build specs in English

## Product in one sentence
A Singapore-focused internship application operating system that discovers jobs, assesses eligibility and fit, produces evidence-grounded tailored resumes, requests explicit per-package human approval, and submits only through permitted execution paths with verifiable confirmation.

## What this kit IS / IS NOT
- **IS:** implementation specification with executable SQL migration, JSON contracts, test plan and eight copy/paste Claude Code prompts.
- **NOT:** a deployed application, proof of an integration, actual CV, live job shortlist or a guarantee that any ATS permits automated submission.
- Current candidate's verified CV, work authorization, email, LinkedIn account and actual internship eligibility are **not provided** in this kit. Configure from owner-reviewed inputs; never invent missing facts.

## Quick start
1. Read `docs/01_PRD.md`, `docs/02_ARCHITECTURE.md` and `docs/06_SECURITY_AND_POLICY.md`.
2. Fill `docs/09_CANDIDATE_INPUT_CHECKLIST.md` and `fixtures/career_brief.example.json`; DO NOT commit a real CV or contact information to public git.
3. Create a private repository named `internpilot-ai`; unzip this kit into its root; copy `CLAUDE.md` into project root as-is.
4. Begin with `prompts/P0_Architecture_and_Contract_Freeze.md`. Wait for its architecture review / plan; **do not build all phases at once**.
5. Run P1 → P2 → ... → P7, satisfying acceptance gates before proceeding. Each prompt expects a clear handoff and evidence.
6. Use `db/migrations/001_initial.sql` as **reviewed baseline**, not an unreviewed production migration. Apply in a disposable Supabase project first.
7. Set `SUBMISSION_MODE=disabled` by default. Phase 6 must first pass mock ATS tests; only later authorize any live submission separately.

## Contents
| Path | Purpose |
|---|---|
| `docs/01_PRD.md` | Goals, personas, scope, requirements, prioritization |
| `docs/02_ARCHITECTURE.md` | System boundaries, sequence flows, retry model, hosting |
| `docs/03_DATA_MODEL.md` | DB design, relationships, privacy and invariants |
| `docs/04_AGENT_CONTRACTS.md` | Tool interfaces, inputs, outputs, errors, guards |
| `docs/05_TEST_PLAN.md` | Acceptance, regression, security, integration, UAT |
| `docs/06_SECURITY_AND_POLICY.md` | Human approval, personal-data controls, platform constraints |
| `docs/07_DEPLOY_RUNBOOK.md` | Secrets, setup, workers, monitoring, rollback |
| `docs/08_ROADMAP.md` | Phases, dependencies, decision gates, estimates |
| `docs/09_CANDIDATE_INPUT_CHECKLIST.md` | Candidate inputs required from owner |
| `docs/10_SOURCE_REFERENCES.md` | Official technical references and verification dates |
| `prompts/P0...P7...md` | Eight sequential prompts for Claude Code |
| `db/migrations/001_initial.sql` | Supabase/Postgres baseline schema & RLS |
| `contracts/*.schema.json` | JSON Schema for agent structured outputs |
| `fixtures/*.json` | Synthetic sample configs, no real PII |
| `checklists/PHASE_GATE.md` | Run / evidence signoff template |
| `CLAUDE.md` | Persistent project engineering rules |
| `.env.example` | Environment variable names; no secrets |

## Freeze decisions
- Market: Singapore; target internship start **Jan 2027** and duration ~6 months, confirm actual dates and availability before applying.
- Career tracks: AI Product/Strategy/Transformation, Innovation/Product Ops, Growth/Fintech Strategy.
- Jobs P0: Greenhouse public GET, Lever public GET; Gmail job alerts P1 after OAuth; other job sources are optional gated adapters.
- Day-to-day: one morning discovery, optional priority checks when the scheduler supports them. Priority notification requires an eligibility pass and score >= 90; daily review >= 80.
- Resume: verified facts only; unique immutable PDF per application package; never silently alter after approval.
- Approval: per job/package/version **required for every external submission**. Approval is not a blanket authorization to invent responses or bypass MFA/CAPTCHA.
- Live auto-apply: **off by default**, dependent on site permissions and confirmed employer form flow. There is no universal applicant POST API.
- A role is `applied` only with confirmation evidence; otherwise `needs_verification`.

## Definition of Done (product)
- All P0-P7 phase gates accepted; no unauthorized submission; no duplicate submissions; source failures visible; protected PII; a human successfully completes a mocked end-to-end pilot and a permitted real **assisted** application, with explicit approval.

## Sources
See `docs/10_SOURCE_REFERENCES.md`. Documentation links are reference context, not authorization to submit applications to employers.

## Kit integrity test
Run `python scripts/validate_kit.py` (install `jsonschema` for semantic checks). It requires no credentials and makes no network calls.
