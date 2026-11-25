# InternPilot AI 2.0

Evidence-based, human-supervised internship workflow on top of the P0–P3 system. Branch `p4/internpilot-2.0`,
18 Nov 2026. The system finds, checks, scores and prepares; the owner reviews and applies. It never submits.

| Document | Content |
|---|---|
| [01_ARCHITECTURE_AUDIT.md](01_ARCHITECTURE_AUDIT.md) | What existed at `5e93a44`, verified against recorded, and the gaps |
| [02_PRODUCT_REQUIREMENTS.md](02_PRODUCT_REQUIREMENTS.md) | Rules, modules, states and the automation policy |
| [03_DATA_MODEL_AND_MIGRATION_PLAN.md](03_DATA_MODEL_AND_MIGRATION_PLAN.md) | Reused tables, proposal 007, history import |
| [04_EMAIL_TEMPLATES.md](04_EMAIL_TEMPLATES.md) | Digest and CV-ready alert, safety rules, what real delivery needs |
| [05_REGRESSION_TEST_REPORT.md](05_REGRESSION_TEST_REPORT.md) | Test totals, the ten historical cases, quality gates |
| [06_OPERATIONS.md](06_OPERATIONS.md) | Setup, dry run, settings, steps before anything live, rollback |
| [07_GAPS_AND_LIMITATIONS.md](07_GAPS_AND_LIMITATIONS.md) | Status per component, limitations, open decisions |
| [08_PRE_MERGE_REPORT.md](08_PRE_MERGE_REPORT.md) | P4.1 real-world validation and pre-merge QA: gates, results, decision |
| [09_FINAL_PRE_MERGE_CHECKS.md](09_FINAL_PRE_MERGE_CHECKS.md) | Final checks: experience rule, EU boards, diff, flags, privacy, rollback |
| [10_SANITIZED_INTEGRATION_REPORT.md](10_SANITIZED_INTEGRATION_REPORT.md) | Sanitized integration branch: method, live-read rule, privacy scan, equivalence, merge |
| [11_P44_GATE_A_REPORT.md](11_P44_GATE_A_REPORT.md) | P4.4 Gate A: database target safety, upload verification, 007 validation tooling, offline rehearsal, G-B procedure |
| [12_P44_GATE_B_REPORT.md](12_P44_GATE_B_REPORT.md) | P4.4 Gate B: disposable Singapore staging project, explicit identity + `verify-full` TLS, read-only connection check, G-C steps |
| [13_P44_GATE_C0_PREPARATION.md](13_P44_GATE_C0_PREPARATION.md) | P4.4 Gate C0: marker bootstrap and rollback, baseline 001-006 plan, CLI TLS verdict, least-privilege matrix and proposal 009, offline rehearsal, G-C1/G-C2 commands |
| [14_P44_GATE_C1_BOOTSTRAP_REPORT.md](14_P44_GATE_C1_BOOTSTRAP_REPORT.md) | P4.4 Gate C1: staging marker bootstrap executed (bootstrap id, 44/44 checks, marker-only change), undo, G-C2 readiness |
| [15_P44_GATE_C2_BASELINE_REPORT.md](15_P44_GATE_C2_BASELINE_REPORT.md) | P4.4 Gate C2: migrations 001-006 applied to staging (versions and checksums, 59/59 checks, schema and grants equal the rehearsal), remaining exposures and storage limitations |
| [16_P44_GATE_C3_009_SECURITY_REVIEW.md](16_P44_GATE_C3_009_SECURITY_REVIEW.md) | P4.4 Gate C3: proposal 009 offline security review (exact statements, the 55 exposures, least-privilege matrix, behavioural tests, apply/rollback on a staging-like PostgreSQL 17.12, 007 grant fix plan, recommendation) |
| [17_P44_GATE_C3_EXECUTION_PACKAGE.md](17_P44_GATE_C3_EXECUTION_PACKAGE.md) | P4.4 Gate C3: migration ordering and versioning (db/release/sequence.json), 007/008 explicit grants, final 009 matrix, read-only staging preflight, expected grant changes, execute and roll-forward revert, commands |
| [18_P44_GATE_C3_COMPLETION_REPORT.md](18_P44_GATE_C3_COMPLETION_REPORT.md) | P4.4 Gate C3: migration 009 applied to staging (83/83 checks, grants 310 to 86, exposures 55 to 1, nothing else changed), privilege state, recovery, remaining risks |
| [19_P44_GATE_D_007_REVIEW_PLAN.md](19_P44_GATE_D_007_REVIEW_PLAN.md) | P4.4 Gate D plan: migration 007 as revised (explicit grants, service_role fix), compatibility with 009, deployment version, tooling changes, gate procedure, owner checklist |
| [20_P44_GATE_D_TOOLING_REPORT.md](20_P44_GATE_D_TOOLING_REPORT.md) | P4.4 Gate D tooling (offline): 007's deployment version and statement digest, the hardened 007 phases, roll-forward revert, tests, smoke rehearsal on PostgreSQL 16, what still needs PostgreSQL 17 |
| [21_P44_GATE_D_COMPLETION_REPORT.md](21_P44_GATE_D_COMPLETION_REPORT.md) | P4.4 Gate D: migration 007 applied to staging (dry run 44/44, execute 135/135, what was added, what did not change, agreement with the rehearsal), recovery, open items |
| [22_P44_008_REVIEW_PLAN.md](22_P44_008_REVIEW_PLAN.md) | P4.4 plan for proposal 008 (upload verification): what it is, review findings, measured changes, design options, tooling changes, gate procedure, owner checklist |
| [23_P44_008_TOOLING_REPORT.md](23_P44_008_TOOLING_REPORT.md) | P4.4 tooling for proposal 008 (offline): its deployment version and digest, the four 008 commands, the recorded inventory rows, a flaw found and fixed, tests and rehearsals on PostgreSQL 17, what cannot be rehearsed; addenda: the dry-run package and the owner-run read-only dry run on staging (82 of 82, nothing changed), one open point on storage triggers |
| [24_P44_008_COMPLETION_REPORT.md](24_P44_008_COMPLETION_REPORT.md) | P4.4: proposal 008 applied to staging (dry run 82/82, execute 218/218, what was added, what did not change, agreement with the rehearsal), recovery, open items |
| [25_P44_GATE_E_REVIEW_PLAN.md](25_P44_GATE_E_REVIEW_PLAN.md) | P4.4 plan for Gate E (behaviour on staging with synthetic users): starting point, findings on the existing tools, the corrected access matrix, design options, tooling changes, gate procedure, risks, owner checklist |
| [26_P44_GATE_E_TOOLING_REPORT.md](26_P44_GATE_E_TOOLING_REPORT.md) | P4.4 tooling for Gate E (offline): the three G-E commands, the emulator and its limits, the rehearsal, the web launcher and fix, test results, the missing API keys, the export and package install, next steps; addendum: the hidden-input key helper and the owner's key step |
| [27_P44_GATE_E_COMPLETION_REPORT.md](27_P44_GATE_E_COMPLETION_REPORT.md) | P4.4 Gate E done: every hosted run (preflight 82/82, write runs 229/229 and 226/226, status 78/78), what it showed, the end state on staging, the browser part and its traces, agreement with the rehearsal, findings, open items |
| [28_P44_GATE_F_REVIEW_PLAN.md](28_P44_GATE_F_REVIEW_PLAN.md) | P4.4 plan for Gate F (save the evidence, delete the staging project): starting point, findings, what saving the evidence means, design options, tooling, gate procedure, the deletion checklist, risks, owner checklist |
| [29_P44_GATE_F_TOOLING_REPORT.md](29_P44_GATE_F_TOOLING_REPORT.md) | P4.4 tooling for Gate F (offline): the six commands of `staging_close.py`, their safeguards, the evidence index, test results, the exports, the next steps in order with their commands |
| [30_P44_GATE_F_CLOSURE_REPORT.md](30_P44_GATE_F_CLOSURE_REPORT.md) | P4.4 Gate F closure: the staging project is deleted and the deletion confirmed (identity, the four checks, "Project removed"), the live project outside the scope, what is saved, the local clean-up, P4.4 in one table, what remains before live use |
| [31_P45_LIVE_ROLLOUT_REVIEW_PLAN.md](31_P45_LIVE_ROLLOUT_REVIEW_PLAN.md) | P4.5 plan for bringing 009, 007 and 008 to the live project (plan only, nothing run or built): what is on record and what was never read, the owner's backup, what the staging tooling cannot do there, options and a recommendation, the separate live target, the gates in order, each migration's preflight, instruction, execution, post-checks and revert, risks, owner checklist, out of scope. Revised in review the same day: the stored files in the backup, and the owner's look at the web app as the close of the 009 gate. Approved on 24 Nov; section 15 is the addendum after approval: one correction and three conditions the tool now checks itself |
| [32_P45_L1_TOOLING_REPORT.md](32_P45_L1_TOOLING_REPORT.md) | P4.5 gate L1, tooling for the live rollout (offline): what the owner approved, what was built, the commands with their checks, what a write needs, what L1 found and fixed, the web app in use against the 009 matrix, the backup helper with its restore test and the check of the stored files, test and rehearsal results, what cannot be rehearsed offline, risks, the export, the package for gate L2 (not approved, not run); section 14: the owner's eight decisions on the interim review and the documentation reading, and the final independent review (nothing blocks L2 to L5; its one finding for L6 fixed); section 14.6: the case the reviewer added (the tool's own connection gone) fixed; section 14.7: the reviewer's check of the fix (nothing blocks L2; one point to fix before L6; L2 needs the owner's go-ahead); section 14.8: that point fixed (a revert's dry run says "not settled yet" while a session of the role is busy); section 11: the owner's L2 commands, prepared; section 14.9: the reviewer's check of them and of `79aeb9d` (both right); section 15: gate L2, run by the owner on 25 Nov, done by its evidence (18 of 18 read-only checks, history 001-006, fingerprint recorded; its binding shown by the approval's file time until L3 proves it); section 16: the owner's L3 commands (optional key, the fingerprint from the approval, `inventory` read-only), prepared and checked |

Code map: `agents/src/internpilot/screening` (language gate, requirement checks, relevance, decision),
`pipeline` (state machine, policy, identity, daily run), `cv` (registry, tailoring, render, QA, packages),
`notify`, `history`, `cli`, `privacy.py`; `packages/cv-builder`; `db/proposals/007_*`;
`apps/web/src/app/(app)/review`, `pipeline`, `apps/web/src/lib/pipeline`; `scripts/v2_daily_run.py`,
`scripts/v2_history_import.py`; P4.4: `agents/src/internpilot/targets.py`, `dbcheck.py`, `scripts/staging_validate.py`,
`scripts/staging_target.py`, `scripts/v2_db_replay.py`, `apps/web/src/lib/upload-check`, `db/proposals/008_*`;
G-C0: `agents/src/internpilot/bootstrap.py`, `privileges.py`, `rehearsal.py`, `scripts/gc0_rehearsal.py`,
`db/proposals/009_*`; G-C3: `release.py`, `privprobe.py`, `db/release/sequence.json`, `scripts/gc3_rehearsal.py`,
`scripts/gc3_sequence_rehearsal.py`; G-D: `scripts/gd_rehearsal.py`; 008 gate: `scripts/g008_rehearsal.py`; G-E:
`scripts/ge_validate.py`, `scripts/ge_rehearsal.py` (with `scripts/ge_emulator.py`), `scripts/staging_web.py` and
`scripts/staging_keys.py`; G-F: `scripts/staging_close.py`. `P44_EVIDENCE_INDEX.json` lists the private staging
evidence by name, size and SHA-256.
