# 34 · P4.5 gate L4: a model of the live project, and the rehearsal on it — offline report

25 Nov 2026 · local branch `p44/gate-d-tooling` · code `79aeb9d` (no code change in L4). **Offline only:**
- no hosted contact;
- nothing written under `private/`; the three L3 records were read, as plan 31 allows for L4;
- every run's evidence went to my scratch folder.

**Decision: L4 IS DONE. THE MODEL IS THE LIVE PICTURE, DIGEST FOR DIGEST, AND EVERY PHASE PASSES ON IT (113 OF 113).
THE EXPECTED RESULTS FOR 009 EQUAL WHAT L3 MEASURED. RECOMMENDATION: OPTION B.** The P4.4 session checked this
report from its own copy and confirmed it (section 12). Before L6 the owner decides on the probe fix (section 9).

## 1. What the owner approved

"Yes, start L4" (relayed by the P4.4 session, 25 Nov). That is plan 31's L4, offline only:
- the local model built from L3's reference state;
- the rehearsal on it through the reverts, with the pinned CLI;
- the expected results for this project;
- the rollback of 009 as it would be generated here;
- the A/B decision again;
- the `legacy-functions` profile, as the nearest named picture.

It covers no code change. The probe fix is proposed in section 9, not made.

## 2. The inputs

| Input | What it is |
|---|---|
| `live-state_inventory_20261125T015439Z.json` | L3's reference state: the catalogue, 597 grants, 24 default-privilege entries, owners, buckets, storage triggers, roles, everything outside `public`. Structure only; no row value |
| `live-plan-009_20261125T015439Z.json` | L3's plan of 009 |
| `live-inventory_20261125T020546Z.json` | L3's record: the grant model, exposures, sentinels, and what 009 would do to the default privileges |
| Code and tools | `79aeb9d`; the pinned Supabase CLI 2.122.0; PostgreSQL 17.12 |

The Mac was heavily loaded during the second run (a load average of about 38, from system processes). That run took
about 40 minutes instead of two or three, and still passed.

## 3. The model

`scripts/live_rehearsal.py --model <the reference state>` builds a local cluster that is the recorded picture:
- the roles and schemas of a Supabase project;
- exactly the 24 recorded default-privilege entries: `postgres` in `public` and `storage`; `supabase_admin` in
  `extensions`, `graphql`, `graphql_public`, `public` and `realtime`; `supabase_auth_admin` in `auth`. All 24 were
  reproduced; the build left no note;
- 001-006 pushed through the pinned CLI over `verify-full`, with the pinned statement digests;
- the 597 recorded grants copied in.

Its first L4 check passed: the model is the recorded picture, digest for digest, in schema inventory, default
privileges and exact grants. The grants are equal by construction, since they are copied in. Section 6 shows the
same grants arising without copying.

## 4. The rehearsal on the model: 113 of 113

Every phase, with the cases made to fail on purpose, as in report 32, section 6.

| Phase on the model | Result |
|---|---|
| `connect`; `inventory` | 10 checks; 16 checks; the reference state on file |
| The backup: `dump`; `restore-test` | 12; 12 |
| `migrate-009` dry run | 40 checks; exactly 009 pending; the rollback generated and on file |
| `migrate-009 --execute-009` | 105 checks. Then, independently: 86 grants, only the reviewed exposure left, the defaults of `postgres` in `public` name no API role, and no row, user or stored object changed |
| `validate-009` | 23 |
| `preflight-007`; dry run; execution; `validate-007` | 21; 24; 105; 56. Then: the grants on what existed are exactly as after 009; 007 added exactly its 29 grants; 51 reference rows |
| `preflight-008`; dry run; the execution cut off after its commit; `validate-008` | 26; 28; found committed; 31. Then: the three buckets carry the reviewed limits; one grant more; every role can do exactly the 009 + 007 + 008 matrix |
| The reverts, newest first | `revert-008` (its dry run 18; cut off, then found committed); `revert-007` 41; `revert-009` 40. After each, the picture equals the one before its gate: "differs in: nothing" |

## 5. The expected results for this project

L3's records compared with the model's own inventory and dry run (`l4_compare.py`, section 10).

| Item | L3 (live) | The model | Equal |
|---|---|---|---|
| 009's plan | 597 grants to 86: 511 revoked, 0 granted, 86 unchanged | the same | yes, item for item |
| The default privileges 009 changes | 3 entries of `postgres` in `public` (tables, sequences, functions) | the same | yes, and the picture after them too |
| Grants; default privileges; schema inventory (digests) | `ee51fdbddba4dbcf`; `b0124d83ddfa6123`; `948acb711bc5de9a` | the same | yes |
| Grant model; exposures | legacy; 64 | legacy; 64 | yes, the same 64 |
| The five sentinel privileges | as recorded | the same | yes |

**So 009 on the live project should:**
- revoke exactly those 511 grants and grant none, leaving 86;
- take the three API roles out of the three default-privilege entries of `postgres` in `public`;
- pass its 105 checks;
- change no row, user or stored object.

## 6. The rollback of 009 for this project

| | SHA-256 | Lines |
|---|---|---|
| Generated from L3's recorded grants and sentinels | `cad47371c6e9aee633f08e49436c4952ddae98352f5cc3089ac98d144ae39640` | 304, with 258 `grant` and `revoke` statements |
| Generated by the model's dry run | `cad47371c6e9aee6…` | byte-identical |

- **The rollback is deterministic.** It is built from the grants before 009, the committed grant picture after 009,
  and the five sentinel privileges at that moment (`livecheck.rollback_009_sql`). The same records give the same
  bytes.
- **On the model it was executed** (`revert-009`), and the picture came back exactly as recorded.
- **For L6:** if nothing changes on the live project before then, its 009 dry run generates exactly this file.
  `--rollback-sha256` must then be `cad47371c6e9aee633f08e49436c4952ddae98352f5cc3089ac98d144ae39640`. A different SHA-256 means the live grants or
  sentinels changed since L3: stop and explain, and never pass the new digest on without that.

## 7. The nearest named picture: profile `legacy-functions`, 113 of 113

The profile builds its grants from the older default privileges, without copying anything from L3.

| Item | Compared with L3 |
|---|---|
| Grants (digest `ee51fdbddba4dbcf`), schema inventory, exposures (64), sentinels | **equal** |
| 009's plan (597 to 86, the same 511 items), and the rollback (`cad47371c6e9aee6…`) | **equal** |
| Default-privilege entries | different. The profile has only the three of `postgres` in `public`; live has 24, the other 21 being Supabase's own roles and schemas. After 009 live keeps three entries with `postgres` alone; the profile keeps none. That is a difference of form, not of rights |

**What this shows.** The live grants are exactly what the older default privileges produce. The model's grants are
equal by construction (report 32, section 14.5, finding 2); these are generated, and still equal. The live project
holds no hand-made grant on its 001-006 objects that the rehearsals would not know.

## 8. The A/B decision, again (plan 31, section 5)

B, going to the live project directly with read-only dry runs first, continues only if all five conditions hold.

| Condition | Evidence | Holds |
|---|---|---|
| The model reproduces the live schema inventory and exact grants, digest for digest | Section 3; and section 7, with the grants generated rather than copied | yes |
| Every 001-006 object belongs to `postgres`; no API role inherits broad rights | L3's owner check and its four isolation checks (report 32, section 17) | yes |
| The history is exactly 001-006; any digest difference explained | L3: exactly 001-006, no digest differs from the pins | yes |
| What 008 needs is there; no storage trigger fires on the two limit columns | L3: all five capabilities; no such trigger | yes |
| Nothing unexpected in `public` | L3: the schema equals the recorded 001-006 one, grants aside; everything owned by `postgres` | yes |

**Recommendation: B.** A, a look-alike staging project, would only copy what L3 already read. The model shows the
tools work on exactly this picture, including the rollback. What no model can show stays as plan 31 names it:
Supabase's real storage ownership and policy grants at the first live dry run. That run is read-only.

## 9. Before L6: the probe fix (proposed here; done since in `598de23`)

**Done** at the owner's "Yes, fix it", items 1 to 5, in the code commit `598de23` (report 32, section 18).

009's dry run and its post-checks probe each API role through the same code as L3's probe:
`privprobe._Session.allowed()`, called by `readonly_probe_checks`. Report 32, section 17.4, found two weaknesses
there, and the P4.4 session asked for them to be settled before L6.

**The scope, if the owner says yes:**
1. **A stop is recorded as a stop.** In `allowed()` and the probe's outer clean-up, a failing `ROLLBACK TO SAVEPOINT`
   must not replace an exception already in flight (Ctrl-C, a closing terminal, a connection error). The original is
   re-raised, so `main` records "interrupted", or the real connection error.
2. **An error without a server code is never counted as "allowed".** Today any error whose SQLSTATE is not one of
   five probe errors counts as "past the privilege check", a client-side error included. Errors without a SQLSTATE,
   and connection errors, must be raised instead.
3. **Progress.** One line per role and kind of object, so a minutes-long probe over the pooler is not silent.
4. **Tests.**
   - Unit tests with a fake connection: a client-side error raises; a stop survives the clean-up.
   - The interruption experiment of report 32, section 17.4, as a regression test: a Ctrl-C records "interrupted",
     a dropped session records the connection error, and never "another command is already in progress".
   - The whole suite and the five rehearsal modes.
5. **Optional, in the same commit:** the wording of report 32, section 14.9. A revert's first dry run should not
   speak of an earlier revert when there was none.
6. **Then:** a new code commit, its export, the P4.4 session's check, and the L6 commands naming that export.

No hosted step depends on it until L6. The real backup, report 33's steps on the day of 009, uses no probe.

## 10. Exact commands, and where the results are

From the worktree, with the scratch folder's `r.sh`. It runs in a clean environment: `env -i`, `TMPDIR` a short
link into the scratch folder, `PYTHONPATH` the worktree's `agents/src`, `DO_NOT_TRACK=1`, and the pinned CLI.
Verbatim in `p45-L1-fix-commands.txt` in the side sessions' notes folder.

```sh
r.sh live_rehearsal.py --pg-bin /opt/homebrew/opt/postgresql@17/bin \
  --model ~/code/internpilot-ai/private/internpilot2/live_evidence/live-state_inventory_20261125T015439Z.json \
  --out <scratch>/reh_l4_model.json --keep-evidence <scratch>/ev_l4_model
#  -> "## live rehearsal (model of a recorded inventory (live-state_inventory_20261125T015439Z.json)): 113 passed, 0 failed"
r.sh live_rehearsal.py --pg-bin /opt/homebrew/opt/postgresql@17/bin --profile legacy-functions \
  --out <scratch>/reh_l4_lf.json --keep-evidence <scratch>/ev_l4_lf
#  -> "## live rehearsal (profile legacy-functions): 113 passed, 0 failed"
env -i HOME=<scratch>/home PATH=/usr/bin:/bin LC_ALL=en_US.UTF-8 <venv>/python -I -B l4_compare.py \
  <export of 79aeb9d> ~/code/internpilot-ai/private/internpilot2/live_evidence <scratch>/ev_l4_model
#  and again with <scratch>/ev_l4_lf: the tables of sections 5 to 7
```

The comparison script, its two outputs, and the two runs' summaries are in the notes folder:
- `p45-L4-compare.py`;
- `p45-L4-compare-model-output.txt` and `p45-L4-compare-legacy-functions-output.txt`;
- `p45-L4-rehearsal-model.json` and `p45-L4-rehearsal-legacy-functions.json`.

The kept evidence of both runs stays in my scratch folder: synthetic rows only, and the live structure the model was
built from.

## 11. Next

| Step | Who | Needs |
|---|---|---|
| The probe fix (section 9) | me, offline; the P4.4 session checks | the owner's decision |
| The real backup, report 33's steps 2 to 7, on the day of 009 | the owner | its own go-ahead |
| L6: 009's dry run, then "EXECUTE 009 ON LIVE" | the owner | each its own go-ahead. The dry run's rollback should be `cad47371c6e9aee6…` (the full value in section 6) |

## 12. The P4.4 session's check (25 Nov 2026)

**Confirmed from its own copy; nothing to change.**

| What it checked | Its result |
|---|---|
| The code | No code changed after `79aeb9d`; its export is byte-identical to mine |
| Its own reruns, from that export, with the pinned CLI, in a clean environment (the load was about 5 to 13) | `--model live-state_inventory_20261125T015439Z.json`: 113 passed, 0 failed, in 116 s. `--profile legacy-functions`: 113 of 113, in 113 s |
| 009's plan, by its own comparison script | Every ordinary inventory and dry run of both runs equals L3's plan item for item: 597 to 86, the same 511 revoked, 0 granted, 86 unchanged. The one exception is the step made to fail on purpose ("inventory with an object of another owner in public…"): 621 grants, because of its extra table. That record has 2 failed checks and rightly wrote no reference state |
| The rollback of 009 | Generated by the P4.4 session itself from L3's recorded grants and the sentinels of the L3 inventory record, with `livecheck.rollback_009_sql` and the committed picture after 009: sha256 `cad47371c6e9aee633f08e49436c4952ddae98352f5cc3089ac98d144ae39640`, 304 lines, byte-identical to the dry-run file of both of its runs |
| Option B | Agreed, on the five conditions of section 8 |
| The probe fix | The scope of section 9 is what it asked for. The decision is now the owner's, and it is asking them |

Still open from the practice backup: the output of step 7 (the encrypted copy) is not traced (report 33, section
15.4).

*25 Nov 2026: in section 10's command lines, the home folder's path is now written `~` (two lines; report 44,
section 6). Nothing else changed.*
