# 44 · Gate S1: the pre-push scan of `p44/gate-d-tooling` (offline)

25 Nov 2026 · plan 43, section 3, gate S1 · for the P4.4 session's review.
- **Outcome: nothing blocks the push,** with one small finding of mine (section 3): the macOS user name in two lines
  of report 34, at the head. No secret, no credential, no private file, no evidence, and not the live ref.
- **The range scanned:** exactly what a push would add at the time of the scan, `9f35ce5..589ac35`: **126 commits**,
  ending at HEAD `589ac352f0672412c3d2654548e86a537e0bfa01`. This report's own commit comes after; it was scanned
  with the same patterns before it was made (section 5).
- **Offline:** git objects of this worktree, and one fingerprint from the live evidence. Nothing fetched, nothing
  pushed. S3, the push and the pull request, needs the owner's own approval after the P4.4 session's review.

## 1. What was scanned

| Part | How |
|---|---|
| Every commit's tree | read as what each commit adds to the base already on GitHub (`9f35ce5`): every added line of every commit, with its file and line, so content later removed again is scanned too |
| File names | every path added or changed in the range |
| Binary files | every binary file added or changed |
| Messages | every commit's full message |
| Identities | the author and the committer fields of every commit |

**What it looked for:**
- **credentials:** Supabase secret and publishable keys, JWTs, Anthropic, OpenAI-style, AWS, GitHub, Slack, Google,
  Resend and SendGrid keys, private-key blocks, URLs with a password, `PGPASSWORD` with a value, quoted password
  assignments;
- **files:** `private/` paths, env files other than `.env.example`, evidence folders, dumps and archives, images and
  documents, keys and certificates;
- **local traces:** the macOS home path with the user name, and macOS temporary paths;
- **the live ref:** every ref-shaped token (in a `supabase.co` host, a `postgres.<ref>` user, a project-ref setting,
  or any token starting `zvgc`), compared with the live identity by fingerprint (section 2);
- **report 10's personal terms:** 45 terms the sanitization removed and 6 it kept on purpose in the applied
  migrations and one web file, derived from what the sanitization diff replaced (`p4/internpilot-2.0` to `f1e23b9`);
  plus the owner's email, its local part, the school's mail domain, the GitHub handle and the macOS user name. No term
  was printed or written anywhere.

Every match was shown masked: its first four characters, its length and its location.

## 2. The live ref, by fingerprint only

The P4.4 session's method, applied to every ref-shaped token: for each token, each 20-character window, and for a
21-character token each one-character deletion, the tool's own `DbIdentity` fingerprint was computed for the live
endpoint (the Sydney session pooler, port 5432, user `postgres.<ref>`, database `postgres`). Each was compared with
the `approved_identity` of `live-connect_20261125T012231Z.json`. A control on a made-up ref confirmed that the tool
parses that form exactly as the record describes, and that the password is no part of the fingerprint.

| Token (masked) | Where | Judged |
|---|---|---|
| `fhes…` (20) | tests of gate E, report 30 | the staging project deleted at G-F; not the live ref |
| `prod…` (20), `stag…` (20) | tests | synthetic refs; not the live ref |
| `zvgc…` (20) | `agents/tests/test_p44_gate_e.py`, commit `05661cc` only; replaced later | **not the live ref** |
| `zvgc…` (21) | the same test, from `68a0551` on; the only one at the head | **not the live ref** (as the P4.4 session found) |

**No token matched the live identity:** 5 distinct tokens, 25 occurrences.

## 3. Results

| What | Matches | Judged |
|---|---|---|
| Supabase secret and publishable keys | 9 and 5 | synthetic, all in tests (low variety, values such as "…FAKEFAKE…") |
| JWT-shaped values | 2 | synthetic, 43 and 49 characters, in token-shape tests |
| URLs with a password | 27 | every password a template (`{…}`) or a placeholder word; hosts are templates, `localhost` for the rehearsal clusters, or the deleted staging project's pooler |
| A private-key block | 1 | a test's header with the one-letter body "x", in `test_p44_targets.py` at `71a444b`, gone since: a test that a CA file holding a key is refused |
| Other credential patterns | 0 | — |
| `private/` paths, env files, evidence, dumps, archives, images, documents, keys, certificates | 0 | — |
| Binary files | 0 | — |
| macOS temporary paths | 0 | — |
| Report 10's personal terms; the owner's email, its local part, the school's domain, the GitHub handle | 0 | — |
| Commit messages | 0 matches of any kind | — |
| **The macOS user name, in the home path** | **2** | **my finding: report 34, lines 163 and 170, at the head**, added by `c1c4781` (gate L4). The command lines quote a path under the owner's home folder. Report 10 replaced local user names with placeholders |
| The identity fields | 126 commits | this Mac's identity in both fields on 103, the neutral one on 23, none mixed. As decided at S2: kept |

**On my finding:** the same name is already in the identity fields of every commit kept at S2, and the repository is
private. Two ways, for the owner or the P4.4 session to choose:
- **redact the two lines at the head** (`/Users/<user>` becomes `~`) in a docs commit before S3. Clean at the head;
  the history keeps it, as with the identity. This is what I recommend;
- **or accept it as is.**

A history rewrite would break the SHAs cited in reports 32 to 44, as S2 weighed.

## 4. Before S3

- **The scan is a snapshot.** Every later commit adds to the range, so S3 runs it again at push time, on the same
  patterns, and records the new count and head.
- **The base stays `internpilot-v2`** (`9f35ce5`): the push adds exactly this range.

## 5. This report's own commit

Before committing, its added lines (this report and its index row) were scanned with the same patterns, terms and
fingerprint test: no match. The range is then `9f35ce5..` this commit: 127 commits.

## 6. The P4.4 session's review, and the redaction (25 Nov 2026)

**The verdict** on `4d40f57`, relayed: its own independent scan agrees with this report, and nothing blocks the push.
On my finding it decided: redact.

**Its scan,** offline, of `9f35ce5..4d40f57`:
- **the range:** 127 commits, 121 paths, 46,443 added lines, every message, both identity fields. This Mac's identity
  in both fields on 104 commits, the neutral one on 23, none mixed;
- **paths:** no `private/` path, env file other than `.env.example`, evidence, dump, archive, image, document, key or
  certificate; no binary file;
- **the live ref:** every token of 20 to 40 lowercase letters and digits in the added lines and messages, 220 tokens
  and 2,816 candidates (every 20-character window, and every one-character deletion of 21-character tokens),
  fingerprinted against live-connect's `approved_identity`: no match;
- **key-shaped values, all synthetic:**
  - Supabase secret keys: 8 distinct. 4 are marked fake, test or repeated; the rest are short, single-letter, or a
    15-character value of plain words labelled "a secret-key-shaped value";
  - publishable keys: 6 distinct, all short or marked;
  - JWT-shaped values: 2, of 43 and 49 characters;
  - the one private-key block: the test header;
  - other providers: none;
- **URLs with a password:** 40 by its broader pattern. 23 are templates and 16 short words; the one longer value is
  a local rehearsal password (`pw-r…`, 12 characters) in `scripts/gc0_rehearsal.py`, on a templated host;
- **personal terms:** the owner's email, its local part and the GitHub handle, none. A mail domain matched once: a
  generic example address at a public webmail provider in `test_p44_gate_e.py`, not the owner's. The macOS home path
  and user name: the two lines of report 34.

**The redaction,** as decided:
- in report 34's section 10, the two command lines now write the home folder's path as `~`, with a dated note at
  the report's end. Report 34 now holds the user name nowhere; the history keeps the old lines, as with the identity
  kept at S2;
- the commit's added lines were scanned with the same patterns, terms and fingerprint test before it was made: no
  match.

**Still to come:** the full re-scan at push time (section 4), and the owner's own approval of S3.
