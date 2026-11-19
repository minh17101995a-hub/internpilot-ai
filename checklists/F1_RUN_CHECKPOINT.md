# Fast-Track F1 — GO-F1 RUN checkpoint, rev 2 (final; NOT authorised)

| | |
|---|---|
| Prepared | 2026-11-01, after **F1 LOCAL PASS** on macOS (`b009272`; evidence `f1_macos2_20261101.txt`) |
| Scope | ONE bounded, read-only hosted run of `scripts/f1_shortlist.py`. Nothing persisted, fetched or modelled |
| Authorisation | needs an explicit **GO-F1 RUN** |

## 0. Open question: E5 Save integrity
There is **no outstanding E5 integrity check**: no Stage B Save was attempted (no `private/c5_g1_after.json`, no comparison or post-save preflight files; the hosted profile is still v4, availability unset — Stage A baseline 2026-10-31). The F1 run therefore shows G4 as candidate-unknown and reports the Jan–Jun 2027 window as a separate *intended-availability* check. That is fine for shortlisting. If a Save **was** pressed since, say so first: the Stage B after-checks (`P3C_G1_STAGE_B.md` §5) must run before F1, because the F1 preflight would otherwise report an unexplained +1 profile / +2 audit delta.

## 0b. Manual-postings workflow (fastest way to 8–15 entries)
1. Create the file once: `cp checklists/private_manual_postings.template.json private/manual_postings.json` (git-ignored — confirmed with `git check-ignore`).
2. **Pick 8–15 roles**, in this order of effort:
   - the 24 Oct research list (`internship-research-sg-jan2027.md`): [employer] AI Solutions & Automation, [employer] AI Engineer, [employer] Data Analyst H1 2027, [employer] Data Analyst Applied AI, [employer] GenAI Citizen Developer/PM, [employer] Digital & AI, [employer] AI & Business Process Transformation, [employer] 2027 programme, [employer] [employer] CMI, [employer] AI Agent Engineer, plus any [employer] / [employer] / [employer] / [employer] roles you find open;
   - skip entries the research already marked "undergrad or citizens/PR only" unless the page now says otherwise;
   - for each: open the employer's own careers page (not an aggregator), copy **employer, exact title, https URL, location**, and paste the posting text into `description_text` (keep it under 20,000 characters; drop the company boilerplate if long).
3. Fill `deadline`, `posting_start` / `posting_end` (YYYY-MM-DD) and `duration_months` **only when the posting states them**; otherwise leave them empty.
4. If you checked the page today and it still accepts applications, set `verified_on` (today) **and** `verified_evidence` (one line: what you saw, e.g. "Apply button present, posted 24 Oct, no closing notice"). Both are needed for `source_verified`; either alone keeps it `owner_entered_unverified`.
5. Never paste personal identifiers; the file holds postings only. Validate offline before the run:
   `agents/.venv/bin/python scripts/f1_shortlist.py --fixture agents/src/internpilot/data/eligibility_fixtures/f1_demo.json --manual private/manual_postings.json --now 2026-11-01T00:00:00+00:00 | grep -E '^inputs|Rejected'` — fix any rejected entry (reason shown) and repeat. This touches no hosted data.
6. Budget: about 3–4 minutes per posting; 10 postings ≈ 40 minutes.

## What the run does
1. Opens one read-only hosted session (`default_transaction_read_only = on`, asserted by the shared adapter loader before any query).
2. Reads the latest profile (expected v4), the 45 evidence facts, the 46 prior-opportunity rows and every real Singapore-signal job (expected 98).
3. Loads `private/manual_postings.json` (owner-entered, ≤ 25). Malformed entries are listed and skipped, never guessed.
4. Evaluates each kept row with engine `p3b-0.5.0` in memory; writes the full report to `private/` and prints the sanitised summary.

## Owner preparation (before GO-F1 RUN)
- Fill `private/manual_postings.json` from the template (`checklists/private_manual_postings.template.json` or `scripts/f1_shortlist.py --template`): 8–15 postings from the 24 Oct research list; copy the posting text yourself; `https://` URLs only; no personal identifiers; `verified_on` + `verified_evidence` only if you checked the page that day.
- Confirm `git log --oneline -1` shows the F1 build commit and `git status --short | grep -v '^??'` is empty.

## Commands (zsh; only after GO-F1 RUN)
```zsh
cd ~/code/internpilot-ai
D=$(date +%Y%m%d)
B=checklists/evidence/f1_preflight_before_$D.txt
agents/.venv/bin/python scripts/p2_hosted_validate.py --phase preflight-006 2>&1 | sed -E "s#/Users/[^/ ]+/#/Users/<owner>/#g" | tee $B
echo "BEFORE_EXIT=${pipestatus[1]}" | tee -a $B          # expect 1: 24 passed + the 3 known failures; profiles 4, audit 63, job_evaluations 0
S=checklists/evidence/f1_shortlist_summary_$D.txt
agents/.venv/bin/python scripts/f1_shortlist.py --now "$(date -u +%Y-%m-%dT%H:00:00+00:00)" --manual private/manual_postings.json \
  --out private/f1_shortlist_$D.md --limit 20 2>&1 | sed -E "s#/Users/[^/ ]+/#/Users/<owner>/#g" | tee $S
echo "F1_EXIT=${pipestatus[1]}" | tee -a $S                 # expect 0; any REFUSED line = stop
A=checklists/evidence/f1_preflight_after_$D.txt
agents/.venv/bin/python scripts/p2_hosted_validate.py --phase preflight-006 2>&1 | sed -E "s#/Users/[^/ ]+/#/Users/<owner>/#g" | tee $A
echo "AFTER_EXIT=${pipestatus[1]}" | tee -a $A
diff <(grep -vE '^# P2 hosted|_EXIT=|evidence appended' $B) <(grep -vE '^# P2 hosted|_EXIT=|evidence appended' $A) && echo "BEFORE_AFTER=IDENTICAL" || echo "BEFORE_AFTER=DIFFERENT"
grep -cE 'https?://' $S                                        # expect 0 (the summary carries no URLs or posting text)
```

## Expected output (also: the run prints `full report written to private/f1_shortlist_<date>.md`; the output-path guard refuses anything else — fail-closed, verified on macOS)
- Summary header `inputs: db=<n> manual=<m> shown=<k≤20> rejected_manual=<r>` and the decision counts (kept internship / kept ambiguous / excluded non-internship / excluded closed-stale).
- One line per shortlisted row: rank, employer, title, domain + relevance, role kind, provenance, eligibility (`needs_review` expected for all: G1/G2/G4 candidate-side unknown), owner-exclusion status, fit with confidence, window check vs the intended Jan–Jun 2027 availability.
- `BEFORE_AFTER=IDENTICAL`; `job_evaluations` still 0.

## Stop conditions
Any `REFUSED` line, `BEFORE_AFTER=DIFFERENT`, a preflight that is not 24 + the 3 known failures, a profile version other than 4, or a URL in the summary → stop and report; do not re-run.

## Evidence to commit (after my inspection)
`f1_preflight_before_$D.txt`, `f1_shortlist_summary_$D.txt`, `f1_preflight_after_$D.txt`. The full report `private/f1_shortlist_$D.md` and `private/manual_postings.json` are never committed.

## After the run
You review the full report, verify each candidate posting on its source page (record `verified_on` + `verified_evidence` in the manual file), and pick **one** job for F2. GO-F2 is a separate decision.
