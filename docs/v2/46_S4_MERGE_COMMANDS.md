# 46 · Gate S4: the merge of pull request #1 — the owner's command package (prepared; not run)

25 Nov 2026 · plan 43, section 3, gate S4.
- **Run by the owner on 25 Nov 2026:** pull request #1 is merged into `internpilot-v2` as a merge commit,
  `8cf8985897c10668d470a14331424adcc2fa3dd1` (section 9).
- **Prepared** at the owner's approval, relayed: "Yes, prepare S4". **Preparation only:** nothing here has run, and
  the side session contacted nothing: no fetch, no push, no `gh`.
- **Reviewed by the P4.4 session** (section 8), with a dry run of its git parts against a throwaway bare
  repository: correct as written; nothing changed.
- **Every step that contacts GitHub** is run by the owner in their own Terminal, with their own credentials, after
  their own go-ahead at the step. No token ever goes in a command line or the conversation.

## 1. In short

| | |
|---|---|
| What is merged | Pull request #1 as it stands: head `44fc2120fc06cafc2144240157cee006e98bed49`, 130 commits, exactly what both final scans covered (report 45, section 8) |
| Into | `internpilot-v2`, at `9f35ce517e8be71fa7493f9ccb3e0d77588159d6` |
| How | **Recommended:** a merge commit: `gh pr ready 1`, then `gh pr merge 1 --merge --match-head-commit` with the scanned SHA. **Alternative:** a fast-forward of `internpilot-v2` to the scanned head. Both keep every commit's SHA, which reports 32 to 45 cite |
| Kept | The head branch on GitHub (no `--delete-branch`), and every local branch |
| Not in S4 | Local `main` and `integration/…`, GitHub's default branch, the old branches: S5, the owner's separate decisions |

## 2. What is merged, and the local record commits

The local branch is ahead of GitHub: `ef9c153`, S3's record, and this report's commit, S4's package. S4's own record
will follow.

- **Option A, recommended:** merge pull request #1 exactly as scanned: 130 commits up to `44fc212`. The record
  commits go to GitHub afterwards, in their own push and pull request, with their own scan and approval.
  - The merged content stays exactly what both scans covered.
  - No scan is repeated now.
  - The records describe the push and the merge, so they belong after them.
- **Option B:** push the record commits to `p44/gate-d-tooling` first, so that pull request #1 carries them. That
  needs a full re-scan at the new head and the owner's approval; the counts and heads below change with it, and the
  merged content is no longer the one scanned at `44fc212`.
- **Under either option, until S4 is over:** nothing pushes `p44/gate-d-tooling`, since any push adds commits to
  pull request #1.

## 3. Set these first

The same window for every step. No comments in the block: zsh does not treat `#` as a comment at its prompt.

```bash
REPO=~/code/internpilot-ai
WT=$REPO/build/p44-gate-d-tooling
SCANNED=44fc2120fc06cafc2144240157cee006e98bed49
BASE=9f35ce517e8be71fa7493f9ccb3e0d77588159d6
```

**Where a colon follows a variable, it is written in braces, `${SCANNED}`.** zsh reads `$SCANNED:r…` as one of its
modifiers and silently breaks the line: the rehearsal showed `$SCANNED:refs/heads/internpilot-v2` becoming
`44fc…efs/heads/internpilot-v2`.

## 4. The steps

### Step 1: before merging (read-only)

**1a. The two refs on GitHub** (contacts GitHub, read-only; changes nothing on the Mac):

```bash
test "$(git -C "$REPO" ls-remote origin refs/heads/internpilot-v2 | cut -f1)" = "$BASE" && echo "internpilot-v2 is still the base"
```

```bash
test "$(git -C "$REPO" ls-remote origin refs/heads/p44/gate-d-tooling | cut -f1)" = "$SCANNED" && echo "the branch on GitHub is the scanned head"
```

- **Expected:** `internpilot-v2 is still the base`, then `the branch on GitHub is the scanned head`.
- **Stop** if either line is missing.

**1b. The pull request** (contacts GitHub, read-only):

```bash
( cd "$WT" && gh api 'repos/{owner}/{repo}/pulls/1' --jq '[.state, (.draft|tostring), (.mergeable|tostring), .mergeable_state, (.commits|tostring), .head.sha, .base.ref] | @tsv' )
```

- **Expected:** `open`, `true`, `true`, a merge state, `130`, `44fc2120fc06cafc2144240157cee006e98bed49`,
  `internpilot-v2`.
- **The merge state** of a draft may read `draft`; `clean` is expected once it is marked ready (step 2).
- **If `mergeable` reads `null` or the state `unknown`,** GitHub is still computing: run the line again after a few
  seconds.
- **Stop** on `dirty`, `blocked`, `behind` or `unstable`, on any other count or head, or if the state is not `open`.

### Step 2: the merge, as a merge commit (recommended; its own go-ahead)

**2a. Mark the draft ready:**

```bash
( cd "$WT" && gh pr ready 1 )
```

- **Expected:** `gh` reports the pull request marked ready for review.

**2b. Read it again,** with 1b's line. **Expected:** `open`, `false`, `true`, `clean`, `130`, the scanned head,
`internpilot-v2`. **Stop** on anything else.

**2c. Merge:**

```bash
( cd "$WT" && gh pr merge 1 --merge --match-head-commit "$SCANNED" )
```

- **`--merge`:** a merge commit; every commit of the branch keeps its SHA.
- **`--match-head-commit`:** GitHub refuses the merge unless the pull request's head is exactly the scanned commit.
- **No** `--squash`, `--rebase`, `--admin`, `--auto` or `--delete-branch`. If `gh` asks whether to delete the
  branch, answer no.
- **Expected:** `gh` reports the pull request merged.
- **Contacts:** GitHub. **Writes:** one merge commit on `internpilot-v2`, made by the owner's account.

**Why the merge commit rather than the fast-forward:**
- it is the pull request's own merge, behind GitHub's mergeability check and `--match-head-commit`;
- nothing is written directly to a base branch from the Mac;
- should it ever need undoing, one merge commit is reverted with a new commit, with no force. A fast-forward could
  only be undone by moving `internpilot-v2` back, which is a force push, or by reverting 130 commits;
- both keep every SHA; the merge commit adds one commit, which records the pull request.

### The alternative: a fast-forward (only if the owner prefers it)

Instead of 2a to 2c:

```bash
git -C "$REPO" push --dry-run --porcelain origin "${SCANNED}:refs/heads/internpilot-v2"
```

- **Expected,** as rehearsed on a local bare repository: `To https://github.com/<owner>/internpilot-ai.git`; then a
  line starting with a space, `44fc2120…:refs/heads/internpilot-v2` and `9f35ce5..44fc212`; then `Done`.
- **Stop** on anything else, `[rejected]` above all.

```bash
git -C "$REPO" push --porcelain origin "${SCANNED}:refs/heads/internpilot-v2"
```

- **Expected:** the same lines. No `--force`. GitHub then marks the pull request merged, since its head is in the
  base.

### Step 3: after merging (read-only)

```bash
( cd "$WT" && gh api 'repos/{owner}/{repo}/commits/internpilot-v2' --jq '[.sha, (.parents | map(.sha) | join(" "))] | @tsv' )
```

- **Expected, after a merge commit:** a new SHA, then the parents `9f35ce517e8be71fa7493f9ccb3e0d77588159d6` and
  `44fc2120fc06cafc2144240157cee006e98bed49`, in that order.
- **Expected, after a fast-forward:** the SHA `44fc2120fc06cafc2144240157cee006e98bed49` itself.

```bash
( cd "$WT" && gh api 'repos/{owner}/{repo}/pulls/1' --jq '[.state, (.merged|tostring), .merge_commit_sha] | @tsv' )
```

- **Expected:** `closed`, `true`, and the merge commit's SHA (after a fast-forward, `44fc2120…`).

```bash
( cd "$WT" && gh api "repos/{owner}/{repo}/compare/${BASE}...internpilot-v2" --jq '[.status, (.ahead_by|tostring), (.behind_by|tostring)] | @tsv' )
```

- **Expected:** `ahead`, `131` (the 130 commits and the merge commit; `130` after a fast-forward), `0`.
- **No local fetch:** these lines read GitHub directly, so nothing on the Mac changes. A fetch would move the local
  copies of the remote branches; it is not needed here.

## 5. Stop rules and recovery (never force)

| What happens | What it means | What then |
|---|---|---|
| 1a: `internpilot-v2` is not the base | someone pushed to it | stop; nothing is merged; the base is checked again |
| 1a or 1b: the head is not the scanned one | the branch changed after the scan | stop; a re-scan comes before anything else |
| 1b: another count | the base or the head differs | stop |
| A merge state `dirty`, `blocked`, `behind` or `unstable` | a conflict, a rule, or a base ahead | stop; never `--admin` |
| `gh pr merge` refuses: the head does not match, not mergeable, a branch rule | — | stop; nothing is bypassed |
| `gh` asks to delete the branch | — | answer no |
| The merge ends without a clear result, for example a dropped connection | unknown | run step 3: the commit on `internpilot-v2` tells. Never repeat blindly |
| Step 3: other parents, or another SHA | a different merge happened | stop |
| The fast-forward: `[rejected] (non-fast-forward)` | the base moved | stop; never force |

**Undo,** should it ever be needed: reverting the merge commit with a new commit, in its own reviewed pull request.
Never a force push.

## 6. Not covered, and not approved

- **Nothing here is approved to run.** Every step that contacts GitHub needs the owner's own go-ahead.
- **Not covered:**
  - the local record commits (`ef9c153` and after): a later push and pull request, with their own scan (option A);
  - local `main` and `integration/internpilot-v2-sanitized`, GitHub's default branch, deleting the old branches
    (S5);
  - limiting the GitHub apps to selected repositories.
- **The side session** fetches nothing and contacts nothing.

## 7. Checked offline for this package

- **The git parts,** against a throwaway local bare repository seeded as GitHub is now (`internpilot-v2` at
  `9f35ce5`, the branch at `44fc212`):
  - the reads give the two expected lines;
  - the fast-forward's dry run and push print the fast-forward line (`9f35ce5..44fc212`) and `Done`; afterwards
    `internpilot-v2` equals `44fc212`;
  - the same push again prints `[up to date]`; a base moved elsewhere gives `[rejected] (non-fast-forward)`;
  - the repository's own settings stayed unchanged, and the bare repository was removed.
- **The zsh trap:** `$SCANNED:refs/…` expands to `44fc…efs/…` (shown in the rehearsal). Every such use here is
  braced.
- **Every block parses** (`zsh -n`); none uses `--force`, `--squash`, `--rebase`, `--admin`, `--auto`, `--delete` or
  `--delete-branch`. The lines that contact GitHub were not run.
- **This report** was scanned with report 44's patterns, terms and fingerprint test before its commit: no match.

## 8. The P4.4 session's review (25 Nov 2026)

**The verdict** on `ef9c153` (S3's record) and `e9e8236` (this report), relayed: "correct as written, nothing to
change". It agrees with option A, and with the merge commit with `--match-head-commit`.

**What the reviewer checked,** offline:
- **`gh` 2.105.0's own help:** `gh pr merge` has `--merge`, `--match-head-commit`, `--delete-branch` (not used),
  `--admin`, `--auto`, `--squash` and `--rebase`; `gh pr ready` exists.
- **The zsh trap, in `zsh -f`:** the unbraced form gives "44fc…bed49efs/heads/internpilot-v2", the braced one the
  refspec. No variable stands unbraced before a colon in any of the 11 blocks; all parse; none uses `--force`,
  `--squash`, `--rebase`, `--admin`, `--auto` or `--delete`.
- **Both forms on a throwaway bare repository,** seeded as GitHub is now (`internpilot-v2` at `9f35ce5`, the branch
  at `44fc212`):
  - a merge commit made as GitHub makes it (no fast-forward, the base first) has the parents `9f35ce5…` then
    `44fc2120…`. It gives 131 commits from the base, and all 130 scanned commits keep their SHAs, none missing;
  - the braced fast-forward prints the fast-forward line with `9f35ce5..44fc212` and `Done`, and moves
    `internpilot-v2` to `44fc212`;
  - the real repository's settings stayed unchanged, and the throwaway was removed.
- **Step 3's expected values** agree: the parents in that order, the compare ahead 131 and behind 0, merged `true`.

**Nothing changed** in the steps. Until S4 is over, nothing pushes `p44/gate-d-tooling` (section 2). The owner runs
step 1 first; step 2 needs their own go-ahead.

## 9. Executed on 25 Nov 2026

**S4 is done:** the owner merged pull request #1 into `internpilot-v2` as a merge commit. From the owner's pastes and
the app's status of the pull request:

| Step | Result |
|---|---|
| 1 | `internpilot-v2 is still the base`; `the branch on GitHub is the scanned head`. Pull request #1: open, a draft, mergeable, merge state `clean`, 130 commits. The merge state read `clean` while it was still a draft, not `draft` as section 4 expected; it allowed either. The head column printed one character short, run into the next column: a copying artefact of the terminal. The full-SHA `ls-remote` test had matched, and `--match-head-commit` enforced the head |
| 2 | 2a: the draft marked ready. 2b: `open`, `false`, `true`, `clean`, `130`, the scanned head, `internpilot-v2`. 2c: `gh pr merge 1 --merge --match-head-commit` with the scanned SHA printed "✓ Merged pull request <owner>/internpilot-ai#1 (…)" |
| 3 | `internpilot-v2` is `8cf8985897c10668d470a14331424adcc2fa3dd1`, with the parents `9f35ce517e8be71fa7493f9ccb3e0d77588159d6` and `44fc2120fc06cafc2144240157cee006e98bed49`, in that order. Pull request #1: `closed`, merged `true`, merge commit `8cf8985897c10668d470a14331424adcc2fa3dd1`. The compare from `9f35ce5`: ahead 131, behind 0. Every scanned commit keeps its SHA |

- **Kept:** the head branch `p44/gate-d-tooling` on GitHub. The app shows the pull request merged, with no checks;
  automatic fixing, merging and archiving are off.
- **Unchanged on the Mac:** local `main`, `integration/internpilot-v2-sanitized` and the local copy of
  `origin/internpilot-v2` still point at `9f35ce5`, since nothing was fetched. Updating them is S5, the owner's
  decision.
- **The record commits:** the local branch holds `ef9c153`, `e9e8236`, `c2b6362` and this record after `44fc212`.
  With `44fc212` now in `internpilot-v2`, a later pull request from this branch would show only them. Their push is
  its own decision, with its own scan.
