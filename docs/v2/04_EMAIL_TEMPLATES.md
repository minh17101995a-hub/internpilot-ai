# InternPilot AI 2.0 — Email notifications

Code: `agents/src/internpilot/notify/`. Tests: `agents/tests/notify/`, `agents/tests/pipeline/test_daily_run.py`.
Delivery in this build: **dry run only**. `DryRunSender` writes one `.eml` file per message under
`<state-dir>/outbox/` and opens no connection. There is no live sender; `EMAIL_DELIVERY_MODE` accepts `disabled` or
`dry_run` and nothing else.

## Daily digest

- Sent when at least one role is new and relevant: shortlisted, needs your decision, or CV ready, with a score of 65 or
  more. No such role, no email.
- Subject: `InternPilot: N new relevant opportunities (YYYY-MM-DD)`.
- Per role: employer and role, score, one or two sentences on fit, the open conditions, the official posting link, a link
  to the role in the signed-in app.
- Footer: postings scanned, number excluded on eligibility, the note that the score is not a chance of an offer, and
  that InternPilot never submits applications.
- Not included: excluded roles, roles whose posting could not be read, possible repeats of submitted roles, anything
  already reported on an earlier day. At most 15 roles are listed; the rest are counted.
- Key: one per owner and local date.

## CV-ready alert

- Built only for a package whose QA status is `passed`; any other status raises `QA_NOT_PASSED`.
- Subject: `InternPilot: CV ready for review, <employer>: <role> (vN)`.
- Body: version and the first 12 characters of the PDF hash, the conditions still open before applying, a link to the
  review page in the signed-in app, the official posting link, and the sentence that opening the posting does not mark
  anything as submitted.
- Key: owner, role, version and PDF hash. A new version is a new alert; the same version is never announced twice.

## Safety rules in the templates

| Rule | Check |
|---|---|
| No CV text, contact details, storage links or signed URLs in a message | Links are validated: https only, no query string, no storage host, no credential-like parameter |
| App links require sign-in; the page issues a short-lived download link after the session check | `app_link()` accepts plain paths only |
| Posting text is escaped in HTML | Test with a script tag |
| A key already sent is not sent again | Outbox |
| A failed send is recorded and retried at most 3 times | Outbox; any exception becomes a `failed` attempt, never a crash |
| The recipient address is not in the worker's messages | The dry-run file names the owner by an opaque reference |

## Before real delivery (not done)

Choose a provider; store its key in the environment's secret manager, never in the repository; add the provider's host
to `WORKER_EGRESS_ALLOWLIST`; write a sender with the same `send()` signature; add a `live` mode to the settings with its
own tests; send one message to yourself in a controlled run; record the result in a phase gate.
