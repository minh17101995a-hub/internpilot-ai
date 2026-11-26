# 48 · Gate D2, step 1: new sign-ups off on the live project (the owner's package)

26 Nov 2026 · plan 43, section 4, gate D2; report 47, section 4, step 1 · prepared for the P4.4 session's review ·
nothing run.

- **What changes:** one Auth setting on the live project. New users can no longer sign up. Anonymous sign-ins stay
  off. Nothing else changes.
- **Why now:** sign-ups are ON (L3, report 32 section 17). D4 will put the project's URL and publishable key in every
  visitor's browser. Before that, nobody else should be able to create an Auth user (report 47, section 4).
- **The package:** a read of Auth's public settings, the toggle in the dashboard, and the same read again.
- **Not in it:** step 2, the Site URL and redirect URLs. It needs D3's address, so it comes with D3's package.
- **Preparation only.** I ran nothing hosted. The two reads and the toggle are the owner's, with their own approval.

## 1. What the change affects, and what it does not

| What | Effect |
|---|---|
| New users through Auth's public sign-up, or any sign-in that would create a user | **refused** |
| The owner's existing account, and its password sign-in | unchanged: signing in is not signing up |
| A user added from the dashboard or the admin API | still possible; that is how the owner's account was made |
| The worker | unchanged: it uses its own database connection and secret key, and signs nobody up |
| The data | unchanged: no table, row, policy, grant or migration. One Auth setting only |
| The web app | unchanged: it offers no sign-up (`apps/web/src/lib/auth/actions.ts`) |

## 2. The steps, in order

| Step | Who and where | What | Contacts |
|---|---|---|---|
| A | the owner, Terminal | the read before (section 3): expect `disable_signup: False` | one GET to the live project's Auth |
| B | the owner, the Supabase dashboard | the toggle (section 4) | the dashboard |
| C | the owner, Terminal | the read after: expect `disable_signup: True` | one GET to the live project's Auth |

- **Each step starts only after the one before it gave its expected result.**
- **After A and C:** paste the printed lines into the message box. They hold neither the ref nor the key. Each read also
  writes them to a trace file in `private/internpilot2/live_evidence/`.

## 3. The read (steps A and C)

**What it does, in order:**
1. **Asks for the live project's ref** at a hidden prompt. It refuses anything that is not 20 lowercase letters or
   digits.
2. **Checks the ref against the live project's approved identity,** by the fingerprint the P4.5 tools and the scans
   use (`live-connect_20261125T012231Z.json`). Another project's ref is refused. Nothing is sent before this passes.
3. **Asks for the publishable key** at a hidden prompt. Only the `sb_publishable_…` form passes (`key_kind()` from
   `api_keys.py`, in the export of `598de23`). A secret key, a legacy JWT key or anything else is refused. Nothing is
   sent before this passes.
4. **Sends one GET** to `https://<ref>.supabase.co/auth/v1/settings`, with the key as `apikey`, following no
   redirect, with a 20-second limit. This is L3's own read (`auth_settings()` in `scripts/live_rollout.py`).
5. **Prints, and writes to a trace file, only:**
   - the label and the time (UTC);
   - that the ref matched;
   - the HTTP status;
   - `disable_signup`;
   - the anonymous setting (`external.anonymous_users`), if Auth reports it.

**The ref and the key never reach a file, the shell's history, the screen or the chat:**
- they are typed at hidden prompts (Python's `getpass`, which works like `read -s`);
- they are not on the command line: no shell variable, nothing in the process list;
- the trace file names neither.

The publishable key is public by design: after D4 it sits in every visitor's browser. It is still kept off the history
and out of files, as the project's rule for keys asks.

**How to paste:** one block at a time, in the owner's own Terminal (zsh). The block ends at the line `PY`; zsh shows
`heredoc>` until then. Then two hidden prompts follow: the ref, then the key.

### Step A: the read before

```bash
~/code/internpilot-ai/agents/.venv/bin/python -I -B - before <<'PY'
import getpass, json, re, sys, time, urllib.error, urllib.request
from pathlib import Path
label = sys.argv[1] if len(sys.argv) > 1 else ""
if label not in ("before", "after"):
    sys.exit("REFUSED: the label must be before or after; nothing was sent")
root = Path.home() / "code" / "internpilot-ai"
sys.path.insert(0, str(root / "build" / "p44-gate-d-tooling" / "build" / "p45-live-tools" / "598de23" / "agents" / "src"))
from internpilot.api_keys import key_kind
from internpilot.targets import identify
evidence = root / "private" / "internpilot2" / "live_evidence"
approved = json.loads((evidence / "live-connect_20261125T012231Z.json").read_text(encoding="utf-8"))["approved_identity"]
ref = getpass.getpass("Live project ref (hidden): ").strip()
if not re.fullmatch(r"[a-z0-9]{20}", ref):
    sys.exit("REFUSED: not a 20-character project ref; nothing was sent")
dsn = "postgresql://postgres." + ref + "@aws-0-ap-southeast-2.pooler.supabase.com:5432/postgres"
if not identify(dsn).fingerprint() == approved:
    sys.exit("REFUSED: this ref is not the live project's approved identity; nothing was sent")
key = getpass.getpass("Publishable key, sb_publishable_... (hidden): ").strip()
if not key_kind(key) == "publishable":
    sys.exit("REFUSED: not a publishable key (" + key_kind(key) + "); nothing was sent")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


request = urllib.request.Request("https://" + ref + ".supabase.co/auth/v1/settings", method="GET", headers={"apikey": key})
error = ""
try:
    with urllib.request.build_opener(NoRedirect).open(request, timeout=20) as response:
        status, body = response.status, json.loads(response.read() or b"null")
except urllib.error.HTTPError as e:
    status, body = e.code, None
except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
    status, body, error = 0, None, type(e).__name__
body = body if isinstance(body, dict) else {}
external = body.get("external") if isinstance(body.get("external"), dict) else {}
stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
lines = [
    "D2 Auth settings, " + label + ", " + stamp,
    "the ref matches the live project's approved identity: yes",
    "HTTP " + str(status) + ((" (" + error + ")") if error else ""),
    "disable_signup: " + str(body.get("disable_signup")),
    "anonymous sign-ins (external.anonymous_users): " + (str(external["anonymous_users"]) if "anonymous_users" in external else "not reported"),
]
out = evidence / ("d2-auth-settings_" + label + "_" + stamp + ".txt")
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
print("trace: " + out.name)
PY
```

**Expected:** `HTTP 200`, `disable_signup: False`, and the anonymous setting `False` (or `not reported`). Then the
trace file's name.

### Step C: the read after

The same block, with `after` in place of `before` on its first line:

```bash
~/code/internpilot-ai/agents/.venv/bin/python -I -B - after <<'PY'
import getpass, json, re, sys, time, urllib.error, urllib.request
from pathlib import Path
label = sys.argv[1] if len(sys.argv) > 1 else ""
if label not in ("before", "after"):
    sys.exit("REFUSED: the label must be before or after; nothing was sent")
root = Path.home() / "code" / "internpilot-ai"
sys.path.insert(0, str(root / "build" / "p44-gate-d-tooling" / "build" / "p45-live-tools" / "598de23" / "agents" / "src"))
from internpilot.api_keys import key_kind
from internpilot.targets import identify
evidence = root / "private" / "internpilot2" / "live_evidence"
approved = json.loads((evidence / "live-connect_20261125T012231Z.json").read_text(encoding="utf-8"))["approved_identity"]
ref = getpass.getpass("Live project ref (hidden): ").strip()
if not re.fullmatch(r"[a-z0-9]{20}", ref):
    sys.exit("REFUSED: not a 20-character project ref; nothing was sent")
dsn = "postgresql://postgres." + ref + "@aws-0-ap-southeast-2.pooler.supabase.com:5432/postgres"
if not identify(dsn).fingerprint() == approved:
    sys.exit("REFUSED: this ref is not the live project's approved identity; nothing was sent")
key = getpass.getpass("Publishable key, sb_publishable_... (hidden): ").strip()
if not key_kind(key) == "publishable":
    sys.exit("REFUSED: not a publishable key (" + key_kind(key) + "); nothing was sent")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


request = urllib.request.Request("https://" + ref + ".supabase.co/auth/v1/settings", method="GET", headers={"apikey": key})
error = ""
try:
    with urllib.request.build_opener(NoRedirect).open(request, timeout=20) as response:
        status, body = response.status, json.loads(response.read() or b"null")
except urllib.error.HTTPError as e:
    status, body = e.code, None
except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
    status, body, error = 0, None, type(e).__name__
body = body if isinstance(body, dict) else {}
external = body.get("external") if isinstance(body.get("external"), dict) else {}
stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
lines = [
    "D2 Auth settings, " + label + ", " + stamp,
    "the ref matches the live project's approved identity: yes",
    "HTTP " + str(status) + ((" (" + error + ")") if error else ""),
    "disable_signup: " + str(body.get("disable_signup")),
    "anonymous sign-ins (external.anonymous_users): " + (str(external["anonymous_users"]) if "anonymous_users" in external else "not reported"),
]
out = evidence / ("d2-auth-settings_" + label + "_" + stamp + ".txt")
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
print("trace: " + out.name)
PY
```

**Expected:** `HTTP 200`, `disable_signup: True`, and the anonymous setting `False` (or `not reported`), as before.

## 4. The toggle (step B), in the Supabase dashboard

These are today's labels as best I can state them; the dashboard's wording may differ slightly.

1. **Open the live project.** Its ref starts `zvgc`; check that before changing anything.
2. **Go to Authentication,** then **Sign In / Providers** (under Configuration).
3. **In "User Signups",** turn **"Allow new users to sign up"** off, and save.
4. **On the same page, "Allow anonymous sign-ins" must be off.** If it shows on: stop (section 5), and do not change it.
5. **Change nothing else:**
   - not the Email provider: it is how the owner signs in;
   - not "Confirm email" or "Allow manual linking";
   - not URL Configuration: that is step 2, with D3;
   - not the rate limits, the email templates or SMTP.

## 5. Stop rules

| What the read shows | What it means | What to do |
|---|---|---|
| A `REFUSED` line | a typo, another project's ref, or a key that is not publishable | nothing was sent. Check the value, then run the block again |
| An HTTP status other than 200 (401 or 403: the key not accepted; 0: no network; 5xx: the service) | the setting was not read | stop. Change nothing in the dashboard; send the printed lines |
| Before: `disable_signup: True` | sign-ups are already off, unlike at L3 | stop before changing anything, and report it |
| Anonymous sign-ins `True`, before or after | not expected | stop and report. Turning it off is a separate decision |
| After: `disable_signup: False` | the change has not taken effect | check that the dashboard shows it off and saved, wait a minute, read once more. Still `False`: stop and report |
| HTTP 200 with `disable_signup: None` | Auth answered without the field | stop and report |

## 6. Rollback

- **The reverse toggle:** "Allow new users to sign up" back on; a read then shows `False`. The plan keeps sign-ups
  off, so this is only for a mistake.
- **Nothing else to undo:** no data, no migration. The only files are the trace files.

## 7. Checked offline for this package

- **The rehearsal:** the Python of both blocks, taken from this report, run with the network blocked, the two prompts
  and Auth's answer stubbed, and a scratch home whose approved identity is a synthetic ref's fingerprint:
  - a malformed ref and another project's ref: refused, nothing sent, the key never asked for;
  - a secret key and a legacy JWT key: refused, nothing sent;
  - a publishable key: exactly one GET, to `https://<the synthetic ref>.supabase.co/auth/v1/settings`, the key only
    in the `apikey` header, a redirect handler that follows nothing, a 20-second limit;
  - Auth's answers before and after: the printed lines and the trace file as expected, and neither holds the ref or
    the key;
  - HTTP 401, no network, and an answer without the field: the lines the stop rules expect.
- **The two blocks** differ only in their label. Both parse with `zsh -n`. They contain no `!` (zsh's history
  expansion) and no `#`.
- **The dashboard's labels** come from my knowledge of Supabase's dashboard, not from a look at it (no hosted
  contact).

## 8. Next

1. The P4.4 session's review: done, correct as written (section 9).
2. The owner's approval of D2, step 1.
3. After the owner's run: the record, from the trace files.
4. Step 2, the Site URL and redirect URLs, with D3's package, after the owner's choice of approach B or A.

## 9. The P4.4 session's review (26 Nov 2026)

**The verdict** on `12d239c` (D1's run and scans, report 47 section 11) and `391de1d` (this report), relayed: correct
as written, nothing to change.

**What the reviewer checked,** offline:
- **D1's record:** the run table matches the logs it read (the tree, the versions, 477 packages, the checks and 102
  tests, `build exit 0`). Both scans agree that nothing is served:
  - the public canaries are in the browser chunk only;
  - the server canaries are nowhere;
  - the exercise names are not served;
  - the live ref: 0.

  The served counts differ only by definition: the 21 + 216 of report 47 count more of the prerendered documents'
  extensions than its 111.
- **This report's blocks:** two, with identical Python except the label. Both compile, and neither has `!` or `#`.
  The heredoc is quoted (`'PY'`), so nothing expands. `getpass` reads `/dev/tty`, so the heredoc on standard input
  does not interfere.
- **The helpers,** imported from the export with `-I -B`:
  - `key_kind()` gives publishable, secret, legacy and unknown for `sb_publishable_…`, `sb_secret_…`, a JWT and junk;
  - `identify()` parses the pooler form, and the export is still byte-identical afterwards;
  - the fingerprint gate (the ref, its identity, live-connect's `approved_identity`) is the method it validated with a
    control on 25 Nov.
- **The design:** the ref and the key at hidden prompts; the ref proven to be the live project before the key is
  asked for; one GET to the project's own host, no redirect, 20 seconds; only the status, `disable_signup` and the
  anonymous flag printed and traced.
- **The dashboard labels** are stated with their caveat. The owner checks the ref's first four characters before the
  toggle.

**Nothing changed** in the steps. Next, the owner runs step A and pastes its lines, then steps B and C. The P4.4
session reads the trace files in `live_evidence` itself.

## 10. Executed on 26 Nov 2026

**D2's step 1 is done: new sign-ups are off on the live project.** The owner ran the three steps. The P4.4 session
read both trace files, and so did I.

| Step | Trace, time (SGT) | Result | As expected? |
|---|---|---|---|
| A, the read before | `d2-auth-settings_before_20261125T230246Z.txt`, 07:02:46 | the ref matches the live project's approved identity; HTTP 200; `disable_signup: False`; anonymous sign-ins `False` | yes |
| B, the toggle | the read after is its trace | in the dashboard, Authentication, Sign In / Providers, User Signups: "Allow new users to sign up" turned off and saved | yes |
| C, the read after | `d2-auth-settings_after_20261125T230824Z.txt`, 07:08:24 | the ref matches; HTTP 200; **`disable_signup: True`**; anonymous sign-ins `False` | yes |

- **Step B, guided:** at the owner's request, the P4.4 session guided it step by step:
  - check that the project's ID starts `zvgc`;
  - change nothing else;
  - reload the page to confirm the change.
- **The dashboard's labels** were the ones section 4 stated.
- **No stop rule was met.** Anonymous sign-ins were off before and after.
- **The traces' SHA-256,** first 16 characters: before `2b1deb5971d46b9f`, after `1705ae29baf3c88e`. They hold
  neither the ref nor the key.
- **Unchanged,** as section 1 says: the owner's sign-in, the worker and the data.

**Still open:**
- **D2's step 2,** the Site URL and redirect URLs, waits for D3's address.
- **Next:** the owner's choice of approach B or A (report 47, section 3), before D3's package.

## 11. Step 2 executed on 26 Nov 2026, with D3

**D2 is done.** The owner set the two URLs as D3's last step (report 49, sections 7 and 15), once D3 had read back the
production address `internpilot-web.vercel.app`.

- **In Supabase,** the live project, under Authentication, URL Configuration. The owner's paste:
  - "the Site URL as it now reads: https://internpilot-web.vercel.app";
  - "the full list of Redirect URLs. https://internpilot-web.vercel.app".
- **One exact URL,** no wildcard and no other entry. The Site URL no longer points to `http://localhost:3000`.
- **The trace:** the owner's words only. Auth's public settings do not include these values, and no screenshot has
  been reported. This is the one step of D2 and D3 without a read-back.
- **Nothing else changed:** new sign-ups stay off (section 10), and anonymous sign-ins too.
