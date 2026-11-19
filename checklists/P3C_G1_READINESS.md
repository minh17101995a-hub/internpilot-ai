# P3-C G-1 (E5 availability) — readiness package (for owner review; G-1 NOT AUTHORISED)

Prepared 2026-10-31 after C5-0 was validated on macOS (`6f978d4`). Nothing below has been run. Every hosted step, including the read-only before-snapshot, happens **only after an explicit owner GO for G-1**.

## 0. Rules

- **One GO = one Save attempt.** A second press for any reason, including after `NO_WRITE`, needs a **renewed explicit owner GO**.
- **No automatic retry and no corrective save.** A corrective save is a new G-x decision.
- **Expected result of a fully successful save:** exactly **+1 `candidate_profiles` row** (version N+1) and **+2 `audit_events`**:
  1. `profile_version_created` for N+1;
  2. `profile_eligibility_set` for N+1.
- **Nothing else changes:** no fact, opportunity, job, evaluation, application or review row, and no earlier version.
- **Not atomic.** The two writes are separate calls. A failure between them gives `PARTIAL_W1`: +1 version and +1 audit event, with the new version carrying the old dates.
- **The read-only tools** set and assert `default_transaction_read_only = on` and contain only SELECT statements.
- **Snapshots stay in `private/`.** It is git-ignored (`.gitignore` line 71; checked with `git check-ignore`), and no file under `private/` is tracked. Snapshots are never committed; only comparison and preflight outputs go into evidence.
- **Privacy:** history, snapshot and comparison output never contain notes (E8 included), attestation text, source or wording contents, career-brief free text, or document or owner identifiers. Snapshots hold only fingerprints of free text.

## 1. Pre-conditions (before any hosted step)

1. **Git state.** `git log --oneline -1` shows the commit recording this package (on top of `6f978d4`), and `git status --short | grep -v '^??'` prints nothing.
2. **App version.** The web app you save from is started from this checkout (`cd apps/web && npm run dev`, as for Flow 5). Only builds from `f522460` onwards have the E5 hours field and the P3-C checklist handling.
3. **Intended values written down** (§3), before opening the form.
4. **Session.** Signed in as the owner, with a single browser tab open on Profile ▸ E1–E11.

## 2. Before the save (read-only; only after the G-1 GO)

```zsh
cd ~/code/internpilot-ai
B=checklists/evidence/p3c_g1_preflight_before_YYYYMMDD.txt
agents/.venv/bin/python scripts/p2_hosted_validate.py --phase preflight-006 2>&1 | sed -E "s#/Users/[^/ ]+/#/Users/<owner>/#g" | tee $B
echo "BEFORE_EXIT=${pipestatus[1]}" | tee -a $B
grep -E '^## summary|baseline row counts|review rows=' $B
#   expect BEFORE_EXIT=1 with "24 passed, 3 failed" (only the 3 known post-006 conditions)
agents/.venv/bin/python scripts/p3_profile_history.py --snapshot private/c5_g1_before.json
#   prints: versions=… latest=v… counts={…} audit_max_id=…
agents/.venv/bin/python scripts/p3_profile_history.py 6 > private/c5_g1_history_before.txt   # private reference; not committed
```

**Baseline gate.** Compare with the last known values: candidate_profiles **4**, latest **v4**, audit_events **63**, review rows **23**, applications 0, job_evaluations 0, digest prefixes `e9e66266…` / `a869a5f8…`.

**If any value differs, do not save.** Stop and report, because something changed since the last verified state.

## 3. Intended E5 payload (owner fills in before saving)

| Field (form) | Value |
|---|---|
| Hard section ▸ Availability start | `____-__-__` (your own plan) |
| Hard section ▸ Availability end | `____-__-__` (on or after start) |
| E5 ▸ Status | `owner_confirmed (reviewed by you)` |
| E5 ▸ Evidence type | `owner attestation` |
| E5 ▸ Confirmed on | the save date |
| E5 ▸ Hours per week | optional, 1–60, or blank |
| E5 ▸ Linked document / Source / Note | leave empty (recommended) |

**Everything else stays exactly as loaded:**

- E1–E4 and E6–E11 unchanged;
- E8 unchanged, including its note;
- Work authorisation = `unknown`, School eligibility = `unknown`;
- the attestation checkbox **unticked** and the attestation text **empty** (no status is confirmed, so none is needed).

**Expected state after the save:**

- E5 is *owner-attested* (never "confirmed"), and the hours are context only.
- G4's candidate side becomes complete. For the four reviewed jobs G4 becomes "posting window not stated": job-side, **not a pass**.

## 4. The save (one attempt)

- Press **Save checklist and statuses once**, then wait for the message.
- **No second press**, even after an error message.
- If the page shows nothing (timeout, closed tab, network error), do not press again. Go straight to §5.

## 5. After the save (read-only)

```zsh
cd ~/code/internpilot-ai
agents/.venv/bin/python scripts/p3_profile_history.py --snapshot private/c5_g1_after.json
C=checklists/evidence/p3c_g1_compare_YYYYMMDD.txt
agents/.venv/bin/python scripts/p3_profile_history.py --compare private/c5_g1_before.json private/c5_g1_after.json \
  --expect-items E5 --expect-hard availability_start,availability_end 2>&1 | tee $C
echo "COMPARE_EXIT=${pipestatus[1]}" | tee -a $C
A=checklists/evidence/p3c_g1_preflight_after_YYYYMMDD.txt
agents/.venv/bin/python scripts/p2_hosted_validate.py --phase preflight-006 2>&1 | sed -E "s#/Users/[^/ ]+/#/Users/<owner>/#g" | tee $A
echo "AFTER_EXIT=${pipestatus[1]}" | tee -a $A
diff <(grep -vE '^# P2 hosted|_EXIT=' $B) <(grep -vE '^# P2 hosted|_EXIT=' $A)
#   expect differences ONLY in the lines carrying candidate_profiles (4 → 5) and audit_events / audit rows (63 → 65)
```

**Expected comparison output for a fully successful save:**

```
OUTCOME: COMPLETE
counts delta: {'candidate_profiles': 1, 'audit_events': 2}
new audit event: profile_version_created v5 {"profile_version": 5}
new audit event: profile_eligibility_set v5 {"attestation_text": "absent", "attested": false, "availability_end": "<your end>", "availability_start": "<your start>", "school_eligibility_status": "unknown", "work_auth_status": "unknown"}
hard availability_start: None → <your start>
hard availability_end: None → <your end>
checklist E5: status: needs_review → owner_confirmed; evidence_type: none → owner_attestation; confirmed_on: - → <date>; [hours_per_week: - → <h>;] state: missing → owner_attested
career_brief keys added=[] removed=[] changed=[]
ACTION: Exactly one version and the two expected audit events; only the expected fields changed. Owner reviews and accepts.
```

## 6. Decision and stop rules

| Comparison outcome | Meaning | What happens next |
|---|---|---|
| `COMPLETE` (COMPARE_EXIT=0) **and** the preflight diff shows only the profile and audit counts | Fully successful | Send me the comparison and preflight files. I check them, record the evidence and you decide on acceptance |
| `NO_WRITE` (COMPARE_EXIT=0) | Nothing was written (e.g. a validation message) | **G-1 GO is used up.** Report the message. Another attempt needs a **new explicit GO** |
| `PARTIAL_W1` | Only write 1 happened | **STOP.** No retry, no corrective save. Report. The owner decides on any next step under a new GO |
| `COMPLETE_WITH_UNEXPECTED_FIELDS` | Writes as expected, but something else changed (e.g. another item, an unrelated profile key) | **STOP.** Report. Nothing is corrected automatically |
| `UNEXPECTED` / `UNCERTAIN`, any preflight difference beyond the two counts, or any check that cannot be run | Unknown state | **STOP.** Report. No further hosted action without a new GO |

**Evidence to commit after review:**

- the two preflight files;
- the comparison file;
- a short record of the intended payload (dates, hours, confirmed_on; no notes).

**Never committed:** `private/c5_g1_*`.

## 7. Unchanged

- **P3-B FINAL PASS** and **P3-C C1–C4 LOCAL PASS** stand.
- **Rules:** all eligibility confirmations and the evidence and provenance rules are unchanged.
- **Out of scope:** no uploads, migrations, evaluations, job fetching, models, Matching Engine or submissions.
- **Open items:** Deviation A OPEN; Deviation D intent pending; profile recovery deferred; Flow 6b BLOCKED.

## 10. Stage A outcome (2026-10-31)

**Executed by the owner at 11:53 SGT and ACCEPTED** after inspection.

- **Baseline matched exactly:** 4 profiles, latest v4, 63 audit events, 23 review rows, 0 evaluations, 0 applications, identical digests.
- **Profile state as expected:** statuses `unknown`, availability unset, E5 empty, E8 owner-attested with its note present.
- **No deviations.**

The final Stage B checklist is in `P3C_G1_STAGE_B.md`. **GO-B is required.**
