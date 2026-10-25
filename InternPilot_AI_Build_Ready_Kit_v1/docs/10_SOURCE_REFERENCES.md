# 10 — Official technical source references
Checked 2026-10-25; revalidate at implementation because APIs, access scopes and terms may change.

1. Greenhouse Job Board API: https://docs.greenhouse.io/job-board — public GET, application POST needs Job Board API key; avoid treating as candidate-owned API.
2. Lever Postings API: https://github.com/lever/postings-api — read-only public postings endpoints; apply endpoint requires separate credential/flow and may be rate-limited.
3. Lever developer documentation: https://hire.lever.co/developer/documentation — account/API variants and posting application fields.
4. Gmail API scopes: https://developers.google.com/workspace/gmail/api/auth/scopes — `gmail.readonly` restricted scope for reading messages; minimize requested scopes.
5. Gmail messages listing: https://developers.google.com/workspace/gmail/api/guides/list-messages — q query and pagination; `messages.get` to retrieve message details.
6. Supabase Row Level Security: https://supabase.com/docs/guides/database/postgres/row-level-security — RLS, bypass service role, security definer cautions.
7. Supabase private storage: https://supabase.com/docs/guides/storage/serving/downloads — signed URLs or authenticated fetch for non-public buckets.
8. Vercel Cron limits: https://vercel.com/docs/cron-jobs/usage-and-pricing — Hobby daily cron, hourly precision; Pro per-minute.
9. Vercel cron timezone: https://vercel.com/docs/cron-jobs — UTC-only scheduling.
10. Vercel cron secret: https://vercel.com/docs/cron-jobs/manage-cron-jobs — protect cron invocations.

## Research-backed vs project decisions
The URLs above support **technical integration claims**, not the effectiveness of AI internships, job match scores or chance of hire. The scoring weights, thresholds, cadence and success targets are design proposals pending owner validation and measured pilot outcomes. Website automation/auto-submission must be checked against each individual site terms and technical behavior before enablement.
