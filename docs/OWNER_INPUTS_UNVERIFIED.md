# OWNER_INPUTS_UNVERIFIED — inputs the system must not guess

Everything below is `UNVERIFIED` as of P0. Nothing was inferred from the kit, the owner's email address, or any other source. Each row names the phase that is blocked until the owner supplies it through the authenticated UI or the hosting dashboards — **never by pasting into chat or committing to git**.

| # | Input | Status | Needed by | How it is supplied |
|---|---|---|---|---|
| 1 | Master CV (PDF/DOCX) and the facts the owner confirms from it | UNVERIFIED | P4 for real tailoring (P1–P4 can use synthetic) | authenticated upload to `candidate-originals`; facts verified one by one in Profile |
| 2 | Work authorisation / right to work in Singapore for an internship | UNVERIFIED (`unknown`) | P3 eligibility; blocks any submit | Profile → eligibility attestation (`owner_confirmed` only with explicit attestation) |
| 3 | Programme rules: whether/when the MSc permits an internship, credit requirements, required start/end window, hours | UNVERIFIED | P3 | same |
| 4 | Exact availability dates (kit assumes Jan 2027, ~6 months) | UNVERIFIED | P3 | same |
| 5 | Contact email/phone to appear on the CV | UNVERIFIED | P4 | private profile only |
| 6 | Track ordering and exclusions (AI product/strategy, innovation/product ops, growth/fintech) | UNVERIFIED (kit default) | P3 | career brief |
| 7 | Target company list / blacklist; Greenhouse board tokens and Lever site names the owner permits the system to read | UNVERIFIED | P2 | Sources settings; the system never guesses tokens |
| 8 | Salary/paid-internship preference | UNVERIFIED | P3 | career brief |
| 9 | Resume template preference (ATS-friendly single template proposed) | UNVERIFIED | P4 | settings |
| 10 | Notification destination (verified email or Telegram chat id) | UNVERIFIED | P5 | settings + verification round-trip |
| 11 | Gmail OAuth: whether to connect at all; Google Cloud project, consent-screen status, test-user listing | UNVERIFIED | P2+ (optional) | Google console by owner; tokens to Vault |
| 12 | Hosting accounts and plans: Vercel (Hobby vs Pro), Supabase plan, worker host (Railway/Fly) | UNVERIFIED | P1 (Supabase), P7 (others) | owner-created accounts; keys entered in dashboards |
| 13 | Monthly budget: model spend cap (`DAILY_MODEL_COST_CAP_USD`), hosting | UNVERIFIED | P3, P7 | env/config |
| 14 | Owner Supabase user (email) to become `OWNER_USER_ID`; sign-ups disabled | UNVERIFIED | P1 | Supabase dashboard |
| 15 | Decision on the stray git repository at the home directory (delete `~/.git` or not) | UNVERIFIED | P1 entry | owner action on their machine |
| 16 | Explicit approval of ADR-002 (Railway) and ADR-006 (no service key on Vercel) | UNVERIFIED | P1 | phase gate sign-off |
