# P3-B re-review — Step 5 privacy-gate diagnosis (2026-10-30)

Input: only the local, uncommitted file `p3b_rereview_four_20261030.txt` (1,663 lines; REVIEW_EXIT=0; BEFORE_AFTER=IDENTICAL per owner). No hosted access. Excerpt contents are not reproduced here.

## 1. Fields over 400 characters (lengths only)
| Field path | d7a1bcd1 | 5e17b52a | 93f77d25 | 5f6f071b | Data category |
|---|---|---|---|---|---|
| `score_breakdown.dimensions[track].reason` | 425 | 425 | 425 | 425 | engine template plus the owner's 10 career-brief **track labels** (preferences, not fact text or notes; the same text is in earlier committed evidence) |
| `eligibility_basis` | 645 | 645 | 645 | 920 | composite of gate names and gate reasons |
| `recommendation` | 832 | 551 | 551 | 1030 | composite of gate actions |
| `fit_rationale` | 1301 | 1034 | 1034 | 1579 | composite of the basis, the G7/G8 reasons and the confidence reason |

**Job-text excerpt fields** (all within the limit; max length in characters):

| Field | d7a1bcd1 | 5e17b52a | 93f77d25 | 5f6f071b |
|---|---|---|---|---|
| `posting_excerpt` | 129 | 129 | 130 | 109 |
| G9 `inputs.excerpts` | 129 | 129 | 130 | 140 |
| `skill_requirements.items[].excerpt` | 102 | 102 | 114 | 102 |

**No excerpt field exceeds 400.** The only field over 400 that appears exactly once per job (4 in total) is the 425-char track-dimension `reason`. That most likely accounts for the 4 reported failures. The Step 5 checker as written would also fail for a separate reason (§3).

## 2. Composite strings decomposed
Removing every gate name, gate reason, gate action and the confidence reason, plus the fixed template phrases, leaves **0 residual characters** in `eligibility_basis`, `recommendation` and `fit_rationale` for all four jobs. They contain no text that is not already in the bounded gate fields. The maximum gate reason is 257 characters and the maximum action 270: engine templates with short inserted values such as the title, ≤ 80 characters, and the cohort expression, ≤ 80 characters.

## 3. Why the self-check passed and the external check failed
- **Different scope.** The tool's self-check covered claims, checklist notes and URLs. It had no length or job-text-run rule. Over-long composite strings are neither of those, so it passed correctly for what it checked.
- **Stale label in the review tool (confirmed defect).** It printed the hard-coded section label `--- full evaluation (contract 1.2) ---` even though every evaluation is `contract_version 1.3` / `p3b-0.4.0`. The Step 5 checker searched for `(contract 1.3)`, so as written it could not locate the JSON blocks and had to be adapted.

## 4. Other leakage scan (counts only)
- Claim scope tags `[PROFESSIONAL|ACADEMIC|LEARNING]`: 0.
- E-mail addresses: 0. URLs/`www.`: 0. Home paths: 0. Phone-like numbers: 0.
- `E8 note`: 4 × "present (not shown)". Imported-text inputs: 0.
- `excluded_evidence` gaps: 4, each "fact <id>… (skill, left_unverified)", with no claim prefix.
- Experience `matched` terms: 5 distinct values, all canonical vocabulary names.
- Longest diagnostic line: 242 characters (skill name, reason and a ≤ 120-char excerpt).
- Privacy self-check line: present.

## 5. Classification
- **Not an output privacy defect.** No fact text, notes, URLs or long JD runs were found.
- **Not an over-permissive excerpt formatter.** Every excerpt is ≤ 140 characters.
- **The failure comes from the verification step:** composite reasons were counted against an excerpt-only limit, combined with the stale section label in the tool. The acceptance threshold stays unchanged: job-text excerpts ≤ 400.

## 6. Local correction (no change to the engine or the criteria)
In `scripts/p3b_hosted_readonly_review.py`:
- the section label now uses `CONTRACT_VERSION`;
- the self-check now also refuses (a) any excerpt field over 400 characters and (b) any 200-character run of any job description in the output or evaluation strings, so "no full JD" is enforced at the source for future runs.

Regression tests were added to `test_hosted_readonly_review.py`. Cloud results: 165 passed; ruff clean; mypy `--strict` clean.

## 7. Limits of the retroactive check
The 200-character JD-run check needs the job descriptions, which would mean a hosted read, so it was **not applied retroactively**. For the existing file the equivalent argument is structural: every posting-derived field is ≤ 140 characters, and the composites reduce to gate fields with zero residue.
