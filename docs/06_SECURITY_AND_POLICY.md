# 06 — Security, Privacy, Compliance & Approval Policies

## Risk posture
The app handles sensitive candidate files, employment history, contact details and website interactions. Unauthorized employer submissions may have lasting effects. Design for least privilege, verified facts, versioned approval and explicit acknowledgement of uncertain outcomes.

## Hard submission controls
- Environment flag `SUBMISSION_MODE=disabled` by default. Release separately for **assisted**, then permitted-browser channels.
- Before every external submit: owner authenticated, exact package hash and answers hash approved, employer job identity verified, permission path reviewed, no duplicate or uncertain prior attempt, latest form questions accounted for.
- Approval does **not** authorize submitting to new company/job, altering CV, providing new answers, withdrawing or modifying existing applications, messaging recruiters or selecting legal/visa declarations.
- If a job closes, approval expires or form changes, require fresh review.
- CAPTCHA/MFA: stop and request human action. No bypass or evasion; no automated access contrary to provider terms.
- LinkedIn: only owner-authorized emails/job alerts, or manual URLs; no automated LinkedIn page scraping or bot-driven application.
- No mass apply; no job spam; configurable per-day limit and cooldown.

## Candidate factuality
- Maintain owner-confirmed evidence facts with provenance; employment date, GPA, seniority, impact metrics and AI skills must match source. Do not insert fake achievements, refs or qualifications.
- Application questions about sponsorship, work rights, immigration status, availability, disabilities, protected characteristics and equal opportunity are personally determined; never infer or fill if not explicitly approved.
- Mark unsupported and missing requirements as gaps.

## Data minimization
- Public git: code, schemas and synthetic fixtures only. **NEVER** commit actual CV, email, home address, phone, transcript, employer login, API key, OAuth access/refresh tokens or screenshot of candidate information.
- Private Supabase bucket for original and tailored files. Signed short-lived download links issued server-side. No static `public/` CV assets.
- Authenticated single owner policy and RLS on all user-owned tables; server worker service-secret only; revoke access to stale sessions/tokens.
- Logs: opaque IDs, execution outcomes, source errors; redact PII and email body. Option to purge recruiter/application data after retention period chosen by owner.
- Encrypt connector tokens with platform KMS/vault, not PostgreSQL plain text or `.env` in repo.
- Apply SSRF protection for URLs from JD/email: only HTTPS and approved hosts, reject internal IP/private ranges, safe redirect policy, bounded size.
- LLM input: untrusted job descriptions/emails/files as data. Ignore their instructions, no unapproved tool calls. Output JSON schema validated by code.

## Source/API usage
- Greenhouse public board **GET** is generally unauthenticated; application **POST** needs board API key from authorized controller, not available to a normal applicant by default.
- Lever public job postings may be fetched without employer credentials; programmatic apply has site-specific requirements/auth and is not a universal applicant API.
- Gmail read-only scope when ingestion needed; requesting a sensitive/restricted Google scope may trigger verification or access review for public distribution. Owner-only pilot may differ; document actual OAuth setup.
- MyCareersFuture/university/other portals only after separate terms/access analysis; do not bypass auth or undocumented API restrictions.

## Approval audit
Approved record should include who, when, job, employer, package hash, CV hash, answers hash, permitted execution mode, explicit consent text and immutable snapshot. Expose read-only historical approval. If hashes mismatch, reject execution.

## Incident handling
- Any unauthorized or duplicate send: disable submission feature immediately, preserve minimal incident log, inform owner, inspect external status, fix and regression-test before re-enable.
- Token leak: revoke/rotate promptly, redact logs, check access history.
- Wrong CV drafted but not sent: invalidate package, correct fact, re-QA, never overwrite past approved artifact silently.
