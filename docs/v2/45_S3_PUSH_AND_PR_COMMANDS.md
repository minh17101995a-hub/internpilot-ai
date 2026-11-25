# 45 · Gate S3: the push and the pull request — the owner's command package (prepared; not run)

25 Nov 2026 · plan 43, section 3, gate S3 · local branch `p44/gate-d-tooling`.
- **Run by the owner on 25 Nov 2026:** the branch is pushed and draft pull request #1 is open (section 8).
- **Prepared** at the owner's approval, relayed: "Yes, prepare S3". **Preparation only:** nothing here has run, and
  the side session contacted nothing: no fetch, no push, no `gh`.
- **Reviewed by the P4.4 session** (section 7), with a dry run of its git lines against a local throwaway bare
  repository: correct as written; its one fix, to step 5's count check, is made.
- **Steps 3, 4 and 5 contact GitHub,** each with the owner's own go-ahead at the step, in their own Terminal, with
  their own credentials. No token ever goes in a command line or the conversation.

## 1. In short

| Step | What | Who | Contacts | Writes |
|---|---|---|---|---|
| 1 | The final re-scan at the head to be pushed | the side session | nothing | nothing |
| 2 | The local push settings, read | the owner | nothing | nothing |
| 3 | The integrations, read | the owner, with `gh` | GitHub, read-only | nothing |
| 4 | The remote refs, the dry run, the push, the check | the owner | GitHub | one new branch |
| 5 | The pull request, as a draft | the owner, with `gh` | GitHub | one draft pull request |

- **What is pushed:** exactly the branch `p44/gate-d-tooling`, the commits on top of `internpilot-v2` (`9f35ce5`):
  129 at this report's commit, recounted by step 1. No tag, no other branch, no force.
- **Not here:** the merge (S4, its own approval); GitHub's default branch, the old branches and `main` (S5).

## 2. Set these first

The same window for steps 2 to 5. No comments in the block: zsh does not treat `#` as a comment at its prompt.

```bash
REPO=~/code/internpilot-ai
WT=$REPO/build/p44-gate-d-tooling
SCANNED=
```

After `SCANNED=`, type the 40-character SHA that step 1 reports.

## 3. The steps

### Step 1: the final re-scan (the side session, offline)

- **Purpose:** report 44's scan, at exactly the head that will be pushed, so that every commit added since is covered.
- **When:** when the owner says they are ready to push.
- **How:** the side session runs `p46-s1_scan.py` from the side sessions' notes folder, offline, with the same
  patterns, terms and fingerprint test (report 44, sections 1 and 2). The script stays outside the repository,
  because it names the identifiers it looks for. Its command:

  ```text
  <the worker's Python> -I -B <notes folder>/p46-s1_scan.py <the worktree> 9f35ce5 p44/gate-d-tooling <the export of 598de23> "<the owner's email>"
  ```

- **Contacts:** nothing. **Pushes:** nothing.
- **It records:** the range `9f35ce5..<head>`, the number of commits, the head's SHA, and every match, masked and
  judged. The P4.4 session reads the result.
- **Expected:** report 44's judgments, and no new match. **Stop** if anything new appears.
- **Then:** its head SHA goes into `SCANNED`.

### Step 2: the local push settings (offline)

```bash
git -C "$REPO" remote get-url origin | sed -E 's#^([a-z]+://)[^/@]*@#\1<CREDENTIAL REMOVED>@#'
```

- **Expected:** `https://github.com/<owner>/internpilot-ai.git`. **Stop** if the line shows `<CREDENTIAL REMOVED>`:
  the URL embeds a credential.

```bash
for k in push.default push.followTags remote.origin.push remote.origin.mirror remote.pushDefault core.hooksPath; do printf '%s=%s\n' "$k" "$(git -C "$REPO" config --get-all "$k")"; done
```

- **Expected:** six lines, each ending in `=`: nothing set. **Stop** if `remote.origin.push`, `remote.origin.mirror`
  or `push.followTags` is set: each could push more than the one branch.

```bash
ls "$REPO/.git/hooks" | grep -v '\.sample$'
```

- **Expected:** no output: only the sample hooks, none active. The line's exit status 1 just means that.
- **As read on 25 Nov,** offline: the URL holds no credential; the six settings are unset; the credential helper is
  the macOS keychain; only sample hooks; no file under `.github/` in any branch.

### Step 3: the integrations, read-only on GitHub (the owner, with `gh`)

- **Purpose:** nothing deploys or runs on push. Report 11 found three GitHub apps with access to all repositories,
  and no Vercel project for this one.

```bash
gh auth status
```

- **Contacts:** GitHub, read. **Expected:** signed in to github.com as the owner, the token shown masked. Never add
  `--show-token`.

```bash
( cd "$WT" && gh api 'repos/{owner}/{repo}/hooks' --jq '.[] | [(.id|tostring), (.active|tostring), (.events|join(",")), (.config.url // "" | sub("^(?<h>https?://[^/]+).*$"; "\(.h)"))] | @tsv' )
```

- **Expected:** no output: no webhooks. Each hook, if any, shows only its id, state, events and host. **Stop** on any
  line and paste it.

```bash
( cd "$WT" && gh api 'repos/{owner}/{repo}/environments' --jq '.total_count' )
```

```bash
( cd "$WT" && gh api 'repos/{owner}/{repo}/deployments' --jq 'length' )
```

```bash
( cd "$WT" && gh api 'repos/{owner}/{repo}/actions/workflows' --jq '.total_count' )
```

- **Expected:** `0`, `0` and `0`: no deployment environment, no deployment, no workflow. **Stop** on anything else.
- **Then, in the browser,** read-only: GitHub, Settings, Applications, Installed GitHub Apps. For each app with
  access to all repositories, check whether it deploys this repository on push. In the Vercel dashboard, no project
  is linked to `internpilot-ai` (as report 11 found). **Stop** if any app deploys it.

### Step 4: the push (the owner)

**4a. The branch is the scanned head** (offline):

```bash
test "$(git -C "$REPO" rev-parse p44/gate-d-tooling)" = "$SCANNED" && echo "the branch is the scanned head"
```

- **Expected:** `the branch is the scanned head`. No output: **stop**.

**4b. The remote refs, read** (contacts GitHub, read-only; changes nothing on the Mac):

```bash
git -C "$REPO" ls-remote origin refs/heads/internpilot-v2 refs/heads/p44/gate-d-tooling
```

- **Expected:** exactly one line, `9f35ce517e8be71fa7493f9ccb3e0d77588159d6` and `refs/heads/internpilot-v2`.
- **Stop** if `internpilot-v2` has another SHA, or if a line for `p44/gate-d-tooling` appears (section 4).

**4c. The dry run** (contacts GitHub; writes nothing):

```bash
git -C "$REPO" push --dry-run --porcelain origin p44/gate-d-tooling:refs/heads/p44/gate-d-tooling
```

- **Expected,** as rehearsed on a local bare repository: `To https://github.com/<owner>/internpilot-ai.git`; then
  `*`, the refspec and `[new branch]`; then `Done`.
- **Stop** on anything else.

**4d. The push,** its own go-ahead:

```bash
git -C "$REPO" push --porcelain origin p44/gate-d-tooling:refs/heads/p44/gate-d-tooling
```

- **Expected:** the same three lines, with `[new branch]`.
- No `--force`, no `--tags`, no `--all`, no other branch, and no `-u`: no local setting changes.
- **Contacts:** GitHub over HTTPS. **Writes:** one new branch in the owner's private repository.

**4e. The check** (contacts GitHub, read-only):

```bash
test "$(git -C "$REPO" ls-remote origin refs/heads/p44/gate-d-tooling | cut -f1)" = "$SCANNED" && echo "GitHub has exactly the scanned head"
```

- **Expected:** `GitHub has exactly the scanned head`. No output: **stop** (section 4).

### Step 5: the pull request, as a draft (the owner, with `gh`)

```bash
( cd "$WT" && gh pr create --draft --base internpilot-v2 --head p44/gate-d-tooling --title "P4.4 and P4.5: staging validation and the live rollout (009, 007, 008 on the live project)" --body-file docs/v2/45_S3_PULL_REQUEST_BODY.md )
```

- **The body** is `docs/v2/45_S3_PULL_REQUEST_BODY.md`, written offline: no personal data, no live ref. It was
  scanned with the same patterns (section 6).
- **Expected:** `gh` prints the pull request's address.
- **A draft** cannot be merged until it is marked ready: S4 does both, with its own approval. Drop `--draft` only if
  the owner prefers.

```bash
( cd "$WT" && gh api "repos/{owner}/{repo}/pulls/$(gh pr view p44/gate-d-tooling --json number --jq .number)" --jq '[.base.ref, .head.ref, (.draft|tostring), (.commits|tostring)] | @tsv' )
```

- **Expected:** `internpilot-v2`, `p44/gate-d-tooling`, `true`, and the number of commits step 1 counted.
- **The count is the pull request's own total,** from GitHub's REST object. A list of its commits could stop at
  100 and give a false difference.
- **Stop** if the number differs (section 4).

## 4. Stop rules and recovery (never force)

| What happens | What it means | What then |
|---|---|---|
| 4b: `internpilot-v2` at another SHA | the base moved on GitHub | stop; nothing is pushed; the range and the base are checked again |
| 4b: a line for `p44/gate-d-tooling` | the branch exists on GitHub already | its SHA equal to `SCANNED`: the push happened; go to 4e and step 5. Otherwise stop: nothing is overwritten |
| `[rejected]`, non-fast-forward or fetch first | GitHub's branch holds other history | stop; never force |
| `[up to date]` | the branch already holds the head | go to 4e |
| GitHub declines the push, for example its push protection naming a secret | — | stop; nothing is bypassed; the scan is checked again |
| A prompt for a username or password | git has no stored credential | stop; sign in the usual way (the keychain, or `gh auth setup-git`). Never type a token into a command line or the conversation |
| The push ends without a clear result, for example a dropped connection | unknown | run 4e: the SHA tells. Never repeat blindly |
| Step 5's count differs from step 1's | the base or the head is not what was scanned | stop; do not merge; check `baseRefName` and 4b. Closing the draft is the owner's decision |
| `gh pr create` reports the head branch missing | the push did not land | run 4e |

**Undo,** should it ever be wanted: deleting the remote branch and closing the pull request, each its own decision.
The commits would stay in GitHub's storage until it cleans up; the repository is private.

## 5. Not covered, and not approved

- **Nothing here is approved to run.** Steps 3, 4 and 5 each need the owner's own go-ahead.
- **Not covered:** the merge (S4); GitHub's default branch, deleting the old branches, `main`, the P0 base commits
  (S5); any deployment.
- **The side session** fetches nothing and contacts nothing.

## 6. Checked offline for this package

- **The push settings,** read on 25 Nov: section 3, step 2.
- **The git lines of step 4,** against a throwaway local bare repository:
  - the dry run and the push print `[new branch]`, and `ls-remote` gives the local head's SHA;
  - the same push again prints `[up to date]`;
  - a branch with other history prints `[rejected] (non-fast-forward)`;
  - the repository's own settings stayed unchanged, and the bare repository was removed.
- **Every block parses** (`zsh -n`, nothing executed).
- **The offline blocks ran** in `zsh -f`, with `REPO` set to this worktree, the same repository; the hooks line read
  its shared git folder. They printed the URL without a credential, the six settings unset, no active hook, and step
  4a's "the branch is the scanned head". The blocks that contact GitHub were not run.
- **This report and the pull request's body** were scanned with report 44's patterns, terms and fingerprint test
  before their commit: no match.

## 7. The P4.4 session's review (25 Nov 2026)

**The verdict** on `2eaaa4d` and `e31af6b`, relayed: "correct as written, with one small robustness fix".

**What the reviewer checked,** offline:
- **The redaction:** report 34's two lines read `~`; the home path appears nowhere at the head.
- **Step 2, on the real repository:** the URL holds no credential; `push.default`, `push.followTags`,
  `remote.origin.push`, `remote.origin.mirror`, `remote.pushDefault` and `core.hooksPath` are unset; no active hook.
- **Step 4's lines, exactly as written,** against a throwaway local bare repository seeded with `internpilot-v2` at
  `9f35ce5`:
  - 4b gives one line, `internpilot-v2` at `9f35ce5…`, equal to the local copy of it;
  - the 4c dry run prints `[new branch]` and `Done`, and writes nothing; 4d prints the same; 4e matches the head;
  - the range is 129 commits; only the two refs exist; no tags;
  - the same push again prints `[up to date]`;
  - the real repository's settings are unchanged (their hash before and after), and the throwaway is removed.
- **The blocks:** every line parses (`zsh -n`); none uses `--force`, `--tags`, `--all`, `--mirror`, `-u`,
  `--set-upstream`, `--show-token` or `--delete`.
- **The pull request's body:** no personal data, no live ref; a draft, as it says. `gh` is 2.105.0.

**The fix,** made: step 5's check read the count from `gh pr view --json commits`, a list that may stop at 100, which
with 129 commits could give a false "stop: the number differs". The check now reads the pull request's own total
from GitHub's REST object, with its base, head and draft state; the list-based line is gone. The new line parses
(`zsh -n`).

**Still to come:** step 1, the final re-scan, only when the owner says they are ready; then steps 3 to 5, each with
the owner's own go-ahead.

## 8. Executed on 25 Nov 2026

**S3 is done:** the owner pushed `p44/gate-d-tooling` and opened draft pull request #1 into `internpilot-v2`. From
the owner's pastes and the P4.4 session's own checks:

| Step | Result |
|---|---|
| 1 | My final re-scan and the P4.4 session's independent one agree: `9f35ce5..44fc212`, 130 commits, head `44fc2120fc06cafc2144240157cee006e98bed49`, nothing new beyond report 44's judgments. Nothing was committed after the scan |
| 2 | The URL holds no credential; the six settings are unset; no active hook. The owner's paste for the hooks; the P4.4 session's re-read for the other two |
| 3 | `gh` signed in; no webhooks; environments 0, deployments 0, workflows 0 (the owner's paste). The apps with access to all repositories, from the owner's screenshot: ChatGPT Codex Connector, Claude and Vercel. None deploys this repository: Vercel has no project linked to it, and GitHub has never recorded a deployment or an environment; the two assistants act only when invoked |
| 4 | 4a: the branch is the scanned head. 4b: one line, `internpilot-v2` at `9f35ce517e8be71fa7493f9ccb3e0d77588159d6`. 4c: the dry run gave `[new branch]` and `Done`. 4d: the push gave `[new branch]` and `Done`, at about 23:15 SGT; GitHub resolved 856 deltas. 4e: "GitHub has exactly the scanned head" |
| 5 | Draft pull request #1, "P4.4 and P4.5: staging validation and the live rollout (009, 007, 008 on the live project)", at `https://github.com/<owner>/internpilot-ai/pull/1`. The REST check: `internpilot-v2`, `p44/gate-d-tooling`, `true`, `130`. GitHub reads it as mergeable and clean, with no checks (no workflows). Automatic fixing and automatic merging are off |

**Notes:**
- **All three apps can read the pushed branch,** as they can the branches already on GitHub. Limiting them to
  selected repositories is an open owner decision.
- **This record is a local commit.** Pushing it would add a commit to pull request #1, so it needs the owner's
  approval and a re-scan first.

**For S4,** its own approval: the merge must keep the commits' SHAs, which reports 32 to 45 cite. That means
GitHub's "Create a merge commit", or a fast-forward of `internpilot-v2` to the head. Never "Squash and merge" or
"Rebase and merge".
