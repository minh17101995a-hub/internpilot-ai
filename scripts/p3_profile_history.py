#!/usr/bin/env python3
"""READ-ONLY profile history, snapshot and before/after comparison for owner-authorised C5 saves (P3-C, C5-0).

Modes
  python3 scripts/p3_profile_history.py [N]                    history: every profile version + newest N audit events (default 12)
  python3 scripts/p3_profile_history.py --snapshot OUT.json    write a privacy-safe snapshot (keep it under private/, git-ignored)
  python3 scripts/p3_profile_history.py --compare BEFORE.json AFTER.json [--expect-items E5,E8] [--expect-hard availability_start,availability_end]
                                                               OFFLINE comparison of two snapshots (no database connection)

Read-only: the session is set to `default_transaction_read_only = on` and that is asserted before the first query; the
script contains SELECT statements only. Privacy by default: no checklist note text (E8 included), no attestation text,
no source or rule-wording contents, no document or profile identifiers, no career-brief free text, no fact text. Those
appear only as present/absent, and in snapshot files as SHA-256 digests so a later snapshot can tell "changed" from
"unchanged" without showing content. Comparison output shows only field-level changes needed to verify a save.

Save write contract (Flow 5 / P3-C §10.1): one save = W1 create_profile_version (+1 version, audit
`profile_version_created`) then W2 set_profile_eligibility (updates that new version's statuses/dates, audit
`profile_eligibility_set`). Not atomic. The comparison classifies NO_WRITE / PARTIAL_W1 / COMPLETE / UNEXPECTED and never
suggests a retry or a corrective save — those need a new owner approval.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))

from internpilot.eligibility.checklist import item_from_stored
from internpilot.eligibility.tiers import item_state

ITEMS = [f"E{i}" for i in range(1, 12)]
SNAPSHOT_CONTRACT = "profile_snapshot-1.0"
SAFE_AUDIT_KEYS = ("profile_version", "work_auth_status", "school_eligibility_status", "availability_start", "availability_end", "attested")
HARD_FIELDS = ("work_auth_status", "school_eligibility_status", "availability_start", "availability_end")
FREE_TEXT = ("note", "source", "rule_wording")
SAFE_VALUE_FIELDS = ("status", "evidence_type", "confirmed_on", "rule_source_unit", "rule_source_min", "rule_source_max", "allowed_min_weeks",
                     "allowed_max_weeks", "hours_per_week", "expected_graduation", "graduation_provenance")
COUNT_TABLES = ("candidate_profiles", "audit_events", "evidence_facts", "prior_opportunities", "applications", "job_evaluations", "jobs")
AUDIT_WINDOW = 25
CHECKLIST_KEYS = ("eligibility_checklist", "eligibility_checklist_saved_on")


def _sha(v: Any) -> str:
    return hashlib.sha256(json.dumps(v, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def _present(v: Any) -> str:
    if isinstance(v, str):
        return "present" if v.strip() else "absent"
    return "absent" if v is None else "present"


def safe_item(item_id: str, raw: dict[str, Any] | None) -> dict[str, Any]:
    """Privacy-safe summary of one stored checklist item: states and structured values; free text as presence + digest."""
    raw = raw or {}
    out: dict[str, Any] = {k: raw.get(k) for k in SAFE_VALUE_FIELDS if raw.get(k) not in (None, "")}
    out["state"] = item_state(item_from_stored(item_id, raw))
    out["document"] = _present(raw.get("document_id"))
    for f in FREE_TEXT:
        out[f] = _present(raw.get(f))
        out[f"{f}_sha256"] = _sha(raw.get(f) or "")
    out["unknown_keys"] = sorted(k for k in raw if k not in SAFE_VALUE_FIELDS and k not in FREE_TEXT and k != "document_id")
    return out


def safe_audit_meta(meta: dict[str, Any] | None) -> dict[str, Any]:
    meta = meta or {}
    out: dict[str, Any] = {k: meta[k] for k in SAFE_AUDIT_KEYS if k in meta}
    if "attestation_text" in meta:
        out["attestation_text"] = _present(meta.get("attestation_text"))
    other = sorted(k for k in meta if k not in SAFE_AUDIT_KEYS and k != "attestation_text")
    if other:
        out["other_keys_not_shown"] = other
    return out


# ---- database (read-only) ----------------------------------------------------------------------------------------

def _connect() -> Any:
    spec = importlib.util.spec_from_file_location("p2v_ro", ROOT / "scripts" / "p2_hosted_validate.py")
    assert spec is not None and spec.loader is not None
    v = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(v)
    dsn = os.environ.get("INTERNPILOT_RO_DSN")  # local harness only (tests); the Mac uses agents/.env like the validator
    if not dsn:
        env = v.load_env(ROOT / "agents/.env")
        dsn = v.encode_db_url(env["SUPABASE_DATABASE_URL"])
    conn = v.connect(dsn)
    conn.execute("set default_transaction_read_only = on")
    if conn.execute("show default_transaction_read_only").fetchone()[0] != "on":
        raise SystemExit("REFUSED: could not make the session read-only")
    return conn


def snapshot(conn: Any) -> dict[str, Any]:
    """Deterministic, privacy-safe snapshot of the owner's profile versions, counts and newest audit events."""
    owner = conn.execute("select owner_id from public.app_owner limit 1").fetchone()[0]
    counts = {t: conn.execute(f"select count(*) from public.{t} where owner_id=%s", (owner,)).fetchone()[0] for t in COUNT_TABLES}  # fixed table names only
    rows = conn.execute(
        "select id, profile_version, created_at, reviewed_at, work_auth_status, school_eligibility_status, availability_start, availability_end, career_brief"
        " from public.candidate_profiles where owner_id=%s order by profile_version", (owner,)).fetchall()
    id_to_version = {str(r[0]): r[1] for r in rows}
    versions = []
    for _pid, ver, created, reviewed, wa, se, a0, a1, brief in rows:
        brief = brief or {}
        cl = brief.get("eligibility_checklist")
        versions.append({
            "version": ver, "created_at": created.isoformat(), "reviewed_at": reviewed.isoformat() if reviewed else None,
            "hard": {"work_auth_status": wa, "school_eligibility_status": se, "availability_start": a0.isoformat() if a0 else None,
                     "availability_end": a1.isoformat() if a1 else None},
            "career_brief_keys": sorted(brief.keys()),
            "career_brief_key_sha256": {k: _sha(brief[k]) for k in sorted(brief) if k not in CHECKLIST_KEYS},
            "checklist_saved_on": brief.get("eligibility_checklist_saved_on"),
            "checklist": None if cl is None else {k: safe_item(k, cl.get(k)) for k in ITEMS},
        })
    audit = conn.execute(
        "select id, event_type, entity_type, entity_id, metadata from public.audit_events where owner_id=%s order by id desc limit %s", (owner, AUDIT_WINDOW)).fetchall()
    max_id = conn.execute("select coalesce(max(id), 0) from public.audit_events where owner_id=%s", (owner,)).fetchone()[0]
    return {
        "contract": SNAPSHOT_CONTRACT, "counts": counts, "audit_max_id": max_id,
        "latest_version": versions[-1]["version"] if versions else None,
        "versions": versions,
        "recent_audit": [{"id": a[0], "event_type": a[1], "entity_type": a[2], "entity_version": id_to_version.get(str(a[3])) if a[3] else None,
                          "metadata": safe_audit_meta(a[4])} for a in audit],
    }


# ---- offline comparison -----------------------------------------------------------------------------------------

def _item_changes(before: dict[str, Any] | None, after: dict[str, Any] | None) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    b_cl, a_cl = (before or {}).get("checklist") or {}, (after or {}).get("checklist") or {}
    for k in ITEMS:
        b, a = b_cl.get(k) or {}, a_cl.get(k) or {}
        ch = [f"{f}: {b.get(f, '-')} → {a.get(f, '-')}" for f in (*SAFE_VALUE_FIELDS, "state", "document") if b.get(f) != a.get(f)]
        ch += [f"{f}: changed (content not shown)" for f in FREE_TEXT if b.get(f"{f}_sha256") != a.get(f"{f}_sha256")]
        if ch:
            out[k] = ch
    return out


def compare(before: dict[str, Any], after: dict[str, Any], expect_items: set[str] | None = None, expect_hard: set[str] | None = None) -> dict[str, Any]:
    """Classify the outcome of ONE save attempt and list field-level changes. Never proposes a retry."""
    for s in (before, after):
        if s.get("contract") != SNAPSHOT_CONTRACT:
            return {"outcome": "UNCERTAIN", "problems": ["snapshot contract missing or unknown"], "action": STOP}
    problems: list[str] = []
    d = {t: after["counts"][t] - before["counts"][t] for t in COUNT_TABLES}
    for t in COUNT_TABLES:
        if t not in ("candidate_profiles", "audit_events") and d[t] != 0:
            problems.append(f"{t} changed by {d[t]:+d}")
    new_events = sorted((e for e in after["recent_audit"] if e["id"] > before["audit_max_id"]), key=lambda e: e["id"])
    if len(new_events) != d["audit_events"] or len(new_events) >= AUDIT_WINDOW:
        problems.append("audit window does not account for every new event — outcome uncertain")
    b_versions = {v["version"]: v for v in before["versions"]}
    a_versions = {v["version"]: v for v in after["versions"]}
    for ver, bv in b_versions.items():
        if a_versions.get(ver) != bv:
            problems.append(f"existing version {ver} differs (history must be immutable)")
    n = before["latest_version"]
    new_ver = (n or 0) + 1
    types = [(e["event_type"], e["entity_version"]) for e in new_events]
    result: dict[str, Any] = {"counts_delta": {t: d[t] for t in ("candidate_profiles", "audit_events")}, "new_audit_events": [
        {"event_type": e["event_type"], "entity_version": e["entity_version"], "metadata": e["metadata"]} for e in new_events]}
    if not problems and d["candidate_profiles"] == 0 and d["audit_events"] == 0:
        return {**result, "outcome": "NO_WRITE", "problems": [], "action": "No write occurred. Fix the inputs and resubmit only under the same owner approval."}
    if problems or d["candidate_profiles"] != 1 or set(a_versions) - set(b_versions) != {new_ver}:
        return {**result, "outcome": "UNEXPECTED", "problems": problems or ["unexpected profile/audit deltas"], "action": STOP}
    prev, latest = b_versions.get(n) if n else None, a_versions[new_ver]
    changes: dict[str, Any] = {
        "hard": {f: f"{(prev or {}).get('hard', {}).get(f)} → {latest['hard'][f]}" for f in HARD_FIELDS if (prev or {}).get("hard", {}).get(f) != latest["hard"][f]},
        "checklist_items": _item_changes(prev, latest),
        "career_brief_keys_added": sorted(set(latest["career_brief_keys"]) - set((prev or {}).get("career_brief_keys", []))),
        "career_brief_keys_removed": sorted(set((prev or {}).get("career_brief_keys", [])) - set(latest["career_brief_keys"])),
        "career_brief_keys_changed": sorted(k for k, h in latest["career_brief_key_sha256"].items() if (prev or {}).get("career_brief_key_sha256", {}).get(k, h) != h),
    }
    result["changes_vs_previous_version"] = changes
    if d["audit_events"] == 1 and types == [("profile_version_created", new_ver)]:
        copied = prev is not None and latest["hard"] == prev["hard"]
        return {**result, "outcome": "PARTIAL_W1", "problems": ["only W1 completed: the new version carries the previous statuses/dates" + ("" if copied else " (and they differ — unexpected)")],
                "action": STOP}
    if d["audit_events"] != 2 or types != [("profile_version_created", new_ver), ("profile_eligibility_set", new_ver)]:
        return {**result, "outcome": "UNEXPECTED", "problems": [f"new audit events {types} are not the expected pair"], "action": STOP}
    outside: list[str] = []
    if expect_items is not None:
        outside += [f"checklist {k} changed but was not expected" for k in changes["checklist_items"] if k not in expect_items]
        outside += [f"expected checklist {k} did not change" for k in sorted(expect_items) if k not in changes["checklist_items"]]
    if expect_hard is not None:
        outside += [f"hard field {f} changed but was not expected" for f in changes["hard"] if f not in expect_hard]
    if changes["career_brief_keys_removed"] or changes["career_brief_keys_changed"] or changes["career_brief_keys_added"]:
        outside.append("career-brief keys outside the checklist were added, removed or changed")
    if outside:
        return {**result, "outcome": "COMPLETE_WITH_UNEXPECTED_FIELDS", "problems": outside, "action": STOP}
    return {**result, "outcome": "COMPLETE", "problems": [], "action": "Exactly one version and the two expected audit events; only the expected fields changed. Owner reviews and accepts."}


STOP = "STOP. Do not retry and do not make a corrective save; report to the owner. Any further save needs a new explicit owner approval."


def history_lines(snap: dict[str, Any], n_audit: int) -> list[str]:
    out = [f"candidate_profiles versions (owner-scoped): {len(snap['versions'])}; counts: " + ", ".join(f"{k}={v}" for k, v in snap["counts"].items())]
    prev = None
    for v in snap["versions"]:
        h = v["hard"]
        out.append(f"\n== version {v['version']} created_at={v['created_at']} reviewed_at={v['reviewed_at']}")
        out.append(f"   hard: work_auth={h['work_auth_status']} school_eligibility={h['school_eligibility_status']} availability={h['availability_start']}..{h['availability_end']}")
        out.append(f"   career_brief keys: {v['career_brief_keys']} checklist_saved_on={v['checklist_saved_on']}")
        if v["checklist"] is None:
            out.append("   (no eligibility_checklist stored in this version)")
        else:
            for k in ITEMS:
                it = v["checklist"][k]
                same = "" if prev is None or prev.get("checklist") is None else ("  (unchanged)" if prev["checklist"][k] == it else "  (CHANGED vs previous version)")
                structured = " ".join(f"{f}={it[f]}" for f in SAFE_VALUE_FIELDS[3:] if f in it)
                out.append(f"   {k:<4} status={it.get('status', '-'):<15} evidence={it.get('evidence_type', '-'):<17} confirmed_on={it.get('confirmed_on', '-')} state={it['state']}"
                           f" source={it['source']} document={it['document']} note={it['note']}" + (f" {structured}" if structured else "") + same)
        prev = v
    out.append(f"\nnewest {min(n_audit, len(snap['recent_audit']))} of {snap['counts']['audit_events']} audit_events (newest first):")
    for e in snap["recent_audit"][:n_audit]:
        out.append(f"   #{e['id']} {e['event_type']:<28} {e['entity_type']}" + (f" v{e['entity_version']}" if e["entity_version"] else "") + f" {json.dumps(e['metadata'], ensure_ascii=False)}")
    return out


def compare_lines(r: dict[str, Any]) -> list[str]:
    out = [f"OUTCOME: {r['outcome']}", f"counts delta: {r.get('counts_delta')}"]
    out += [f"new audit event: {e['event_type']} v{e['entity_version']} {json.dumps(e['metadata'], ensure_ascii=False)}" for e in r.get("new_audit_events", [])]
    ch = r.get("changes_vs_previous_version")
    if ch:
        out += [f"hard {k}: {v}" for k, v in ch["hard"].items()]
        out += [f"checklist {k}: " + "; ".join(v) for k, v in ch["checklist_items"].items()]
        out.append(f"career_brief keys added={ch['career_brief_keys_added']} removed={ch['career_brief_keys_removed']} changed={ch['career_brief_keys_changed']}")
    out += [f"problem: {p}" for p in r.get("problems", [])]
    out.append(f"ACTION: {r['action']}")
    return out


def main(argv: list[str]) -> int:
    if argv[:1] == ["--compare"]:
        if len(argv) < 3:
            raise SystemExit("usage: --compare BEFORE.json AFTER.json [--expect-items E5] [--expect-hard availability_start,availability_end]")
        opts = dict(zip(argv[3::2], argv[4::2], strict=False))
        exp_i = set(filter(None, opts["--expect-items"].split(","))) if "--expect-items" in opts else None
        exp_h = set(filter(None, opts["--expect-hard"].split(","))) if "--expect-hard" in opts else None
        r = compare(json.loads(Path(argv[1]).read_text()), json.loads(Path(argv[2]).read_text()), exp_i, exp_h)
        print("\n".join(compare_lines(r)))
        return 0 if r["outcome"] in ("COMPLETE", "NO_WRITE") else 2
    with _connect() as conn:
        snap = snapshot(conn)
    if argv[:1] == ["--snapshot"]:
        if len(argv) < 2:
            raise SystemExit("usage: --snapshot OUT.json")
        Path(argv[1]).write_text(json.dumps(snap, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
        print(f"snapshot written: versions={len(snap['versions'])} latest=v{snap['latest_version']} counts={snap['counts']} audit_max_id={snap['audit_max_id']}")
        return 0
    print("\n".join(history_lines(snap, int(argv[0]) if argv else 12)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
