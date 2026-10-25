# Start building InternPilot with Claude Code

This is an implementation **kit**, not the finished app. Use a **new private repository**, add the kit contents (unzip folders, not a .zip blob), and use Claude Code with access to the repo. Do not upload actual CVs or credentials to the repository.

## First message to Claude Code
```
Read README.md, CLAUDE.md and prompts/P0_Architecture_and_Contract_Freeze.md.
Execute ONLY P0, respecting every security and evidence requirement.
Do not build the app yet. Produce the architecture decision docs and P1 go/no-go checklist.
```

## After P0 review
Only after the architecture and gates are accepted, use the next prompt file in order:
- `prompts/P1_Foundation_Profile_and_Data.md`
- `prompts/P2_Job_Scout_and_Deduplication.md`
- `prompts/P3_Eligibility_Scoring_and_Explainability.md`
- `prompts/P4_Evidence_Based_CV_Tailoring.md`
- `prompts/P5_Approval_Dashboard_and_Audit.md`
- `prompts/P6_Execution_Adapters_and_Tracking.md`
- `prompts/P7_Deploy_UAT_and_Operations.md`

For any phase:
```
Read README.md, CLAUDE.md and prompts/PX_...md.
Work ONLY on that phase. Run the listed tests, record actual results and blockers,
and produce a PHASE_GATE sign-off before proposing the next phase.
```

## Key guardrails
1. `SUBMISSION_MODE=disabled` until explicitly re-enabled after safety review.
2. A matched job is not proof of applicant eligibility; verify school and work authorization.
3. Greenhouse/Lever job GET != applicant POST permission.
4. Owner must approve exact role + immutable CV and answers before any external submission.
5. Actual CV and contacts stay in private storage, never public repo.
