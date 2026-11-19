# P3-C G-1 Stage B — final execution checklist (for owner GO-B; NOT AUTHORISED)

| | |
|---|---|
| Prepared | 2026-10-31, after Stage A was accepted (§1) |
| Base | builds on `P3C_G1_READINESS.md` rev 2 (payload review PASS) |
| Execution status | Nothing in this file has been run |
| Authorisation | Stage B needs an explicit **GO-B** |

## 1. Stage A — accepted baseline (owner-run 2026-10-31 11:53 SGT; inspected)

| Check | Evidence | Result |
|---|---|---|
| Preflight | `evidence/p3c_g1_preflight_before_20261031.txt` | 24 passed, exactly the 3 known post-006 failures; `BEFORE_EXIT=1`; "READ-ONLY, nothing changed" |
| Project and owner identity | same file | project ref matches; owner `357b8ddf…` = expected |
| Safeguards | same file | `SUBMISSION_MODE=disabled`, `WORKER_MODE=dry_run`, `ENABLE_REAL_JOB_FETCH=false`, `MODEL_CALLS_ENABLED=false`, `DAILY_APPLICATION_LIMIT=0` |
| Counts and fingerprints | same file | profiles 4, audit 63, review rows 23, facts 45, opportunities 46/46, jobs 2619, applications 0, job_evaluations 0. Digests `e9e66266d7ca7870…` / `a869a5f8e31e4efe…`. **Identical** to the last verified preflight (2026-10-30 re-review "after"); only the log file name differs |
| Snapshot and history | `private/c5_g1_before.json`, `private/c5_g1_history_before.txt` (git-ignored, never committed) | exit 0; read-only guard asserted |
| Baseline check | `evidence/p3c_g1_baseline_20261031.txt` | 13/13 PASS: latest **v4**; both statuses `unknown`; availability unset; E5 `needs_review`, no evidence, no source/document/note/hours; E8 `owner_confirmed` / `owner_attestation` / *owner_attested*, note present (content hidden) |
| Privacy | both evidence files | 0 URLs, unmasked paths, tokens or note text |

**Stage A: ACCEPTED.**

**From here until Stage B completes, make no other profile or evidence change anywhere.** The comparison treats any intervening activity as `UNEXPECTED`.

## 2. Rules for Stage B

1. **One GO-B = exactly one press** of **"Save checklist and statuses"** (Profile ▸ E1–E11 section). There is no second press under the same GO, for any reason, including after an error message or `NO_WRITE`.
2. **Never use the "Record eligibility" form** higher on the page. It would modify existing version v4 in place.
3. **Expected result of a fully successful save:** +1 profile version (**v5**) and +2 audit events:
   - `profile_version_created` for v5;
   - `profile_eligibility_set` for v5.

   Nothing else changes.
4. **No retry and no corrective save** after `PARTIAL_W1`, unexpected fields, `UNEXPECTED` or `UNCERTAIN`. Report and stop.
5. **Snapshots stay in `private/`.** Only the comparison and preflight files go into evidence, after my inspection.

## 3. Final payload review in the actual form (before pressing Save)

1. Make sure the checkout is unchanged: `git log --oneline -1` shows the commit recording this file, and `git status --short | grep -v '^??'` is empty.
2. Start the app from this checkout (`cd ~/code/internpilot-ai/apps/web && npm run dev`). Sign in. Open **one** tab on **Profile ▸ Eligibility checklist E1–E11**.
3. **Reload the page once** so the form shows the stored v4 values. Don't edit anything yet.
4. **Check the loaded form matches the Stage A baseline:**
   - E5 status `needs_review`, evidence `none`, every E5 field empty;
   - E8 status `owner_confirmed`, evidence `owner attestation`, confirmed on `2026-10-28`, note field **filled**. Don't read it aloud or copy it; just leave it;
   - both hard statuses `unknown`;
   - both availability dates empty.

   If anything differs, **don't edit and don't save**. STOP and report.
5. **Enter only these values:**

| Form field | Enter |
|---|---|
| Hard statuses ▸ Availability start | `2027-01-01` |
| Hard statuses ▸ Availability end | `2027-06-30` |
| E5 ▸ Status | `owner_confirmed (reviewed by you)` |
| E5 ▸ Evidence type | `owner attestation` |
| E5 ▸ Confirmed on | **today's date** (the actual save date) |
| E5 ▸ Hours per week | **leave empty** |
| E5 ▸ Linked document / Source / Note | leave empty |

6. **Leave untouched:**
   - every other item (E1–E4, E6–E11), including E8 and its note;
   - both hard-status selects (`unknown`);
   - the attestation checkbox (unticked) and attestation text (empty).
7. **Read the whole form once more** against steps 5 and 6. If any untouched field shows a value you didn't expect, STOP.

**How unrelated data is preserved.** The form loads every stored item value and resubmits it unchanged. The save builder writes back exactly the stored base fields, and adds P3-C keys only when filled. The save path merges into the latest brief, so every other `career_brief` key is carried over unchanged. The after-comparison verifies this:

- per item, by field values and note/source fingerprints;
- per `career_brief` key, by fingerprint;
- earlier versions must be byte-identical in the snapshot.

## 4. The save — one attempt

- Press **"Save checklist and statuses" once.** Wait for the message.
- **Write down the exact message text.** Expected: *"Eligibility checklist saved as a new profile version; hard statuses recorded with an audit event."*
- **Don't press again** under any circumstance.
- **If no message appears** (spinner, timeout, closed tab, network error): don't reload, don't press again. Go straight to §5.

## 5. After the save (read-only; run immediately)

```zsh
cd ~/code/internpilot-ai
D=$(date +%Y%m%d)
C="$HOME/code/internpilot-ai/checklists/evidence/p3c_g1_compare_$D.txt"
A="$HOME/code/internpilot-ai/checklists/evidence/p3c_g1_preflight_after_$D.txt"
B="$HOME/code/internpilot-ai/checklists/evidence/p3c_g1_preflight_before_20261031.txt"

# 1 — after-snapshot (read-only guard asserted)
agents/.venv/bin/python scripts/p3_profile_history.py --snapshot private/c5_g1_after.json; echo "SNAPSHOT_EXIT=$?"
#   a "REFUSED" line or non-zero exit → STOP (outcome UNCERTAIN)

# 2 — offline comparison against the Stage A snapshot
agents/.venv/bin/python scripts/p3_profile_history.py --compare private/c5_g1_before.json private/c5_g1_after.json \
  --expect-items E5 --expect-hard availability_start,availability_end 2>&1 | tee "$C"
echo "COMPARE_EXIT=${pipestatus[1]}" | tee -a "$C"

# 3 — hosted read-only preflight after
agents/.venv/bin/python scripts/p2_hosted_validate.py --phase preflight-006 2>&1 \
  | sed -E "s#/Users/[^/ ]+/#/Users/<owner>/#g" | tee "$A"
echo "AFTER_EXIT=${pipestatus[1]}" | tee -a "$A"
diff <(grep -vE '^# P2 hosted|_EXIT=|evidence appended' "$B") <(grep -vE '^# P2 hosted|_EXIT=|evidence appended' "$A")
#   expect ONLY: the "baseline row counts" line (candidate_profiles=4 → 5, audit_events=63 → 65)
#   and the "review rows=23; audit rows=63 …" line (audit rows 63 → 65; review rows and both digests unchanged)

# 4 — privacy check of the files to be committed
grep -cE 'Enrolled|anticipated|attestation_text": "[^ap]|https?://|/Users/[^<]' "$C" "$A"    # expect 0 for each
git check-ignore -q private/c5_g1_after.json && echo "SNAPSHOT_GITIGNORED=yes"
```

**Expected comparison output** (`COMPARE_EXIT=0`):

```
OUTCOME: COMPLETE
counts delta: {'candidate_profiles': 1, 'audit_events': 2}
new audit event: profile_version_created v5 {"profile_version": 5}
new audit event: profile_eligibility_set v5 {"attestation_text": "absent", "attested": false, "availability_end": "2027-06-30", "availability_start": "2027-01-01", "school_eligibility_status": "unknown", "work_auth_status": "unknown"}
hard availability_start: None → 2027-01-01
hard availability_end: None → 2027-06-30
checklist E5: status: needs_review → owner_confirmed; evidence_type: none → owner_attestation; confirmed_on: - → <today>; state: missing → owner_attested
career_brief keys added=[] removed=[] changed=[]
ACTION: Exactly one version and the two expected audit events; only the expected fields changed. Owner reviews and accepts.
```

**Deviations, even within `COMPLETE`:**

- any `hours_per_week` in the E5 line;
- a `confirmed_on` other than today;
- any line about E8 or another item;
- a `hard work_auth_status` or `school_eligibility_status` line.

## 6. Immediate STOP instructions

| What you see | Outcome | Do immediately |
|---|---|---|
| `OUTCOME: COMPLETE`, `COMPARE_EXIT=0`, the preflight diff only in the two count lines, and the E5 line exactly as in §5 | success | Send me `$C`, `$A` and the save message. Commit nothing yet; I inspect, then you decide acceptance |
| `OUTCOME: NO_WRITE` | nothing written | **STOP.** GO-B is used up. Send the message and `$C`. A new attempt needs a new GO-B |
| `OUTCOME: PARTIAL_W1` (+1 version, +1 audit; dates not set) | partial write | **STOP NOW.** No retry, no reload-and-save, no "Record eligibility", no corrective save. Send `$C` and `$A` |
| `OUTCOME: COMPLETE_WITH_UNEXPECTED_FIELDS` | unexpected changes | **STOP.** No correction. Send `$C` and `$A` |
| `OUTCOME: UNEXPECTED` / `UNCERTAIN`, `REFUSED`, a non-zero snapshot exit, a preflight diff beyond the two lines, or a privacy count > 0 | unknown state | **STOP.** No further hosted command. Send what you have |
| No message after Save | uncertain | Don't press again. Run §5; the comparison decides the outcome |

In every STOP case the next step is my analysis and **your new decision**. Nothing is fixed automatically.

## 7. Unchanged

- **Phase status:** P3-B FINAL PASS; P3-C C1–C4 and C5-0 LOCAL PASS.
- **Rules:** eligibility and provenance rules are unchanged.
- **After the save:** E5 becomes *owner-attested*, never confirmed. G4's candidate side becomes complete, but the four reviewed jobs remain `needs_review` (posting window not stated). A posting whose stated window falls fully outside Jan–Jun 2027 would fail G4.
- **Out of scope:** no evaluations, uploads, migrations, recovery, job fetching, models, Matching Engine or submissions.
- **Open items:** Deviation A OPEN; Deviation D intent pending; profile recovery deferred; Flow 6b BLOCKED.
