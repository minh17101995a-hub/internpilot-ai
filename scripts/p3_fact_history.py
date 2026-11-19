#!/usr/bin/env python3
"""READ-ONLY: print the append-only review history and audit trail of evidence facts matching a claim fragment.

Usage (Mac, same env as the validator):  python3 scripts/p3_fact_history.py "Fictional Exchange"
Opens the hosted connection exactly like scripts/p2_hosted_validate.py (agents/.env SUPABASE_DATABASE_URL), runs SELECTs
only, never writes. Excerpt text and claim text are NOT printed in full (CV content stays out of logs): claims are
truncated to 60 characters, excerpts shown as length + sha256 prefix.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__); return 2
    frag = sys.argv[1]
    spec = importlib.util.spec_from_file_location("p2v_ro", ROOT / "scripts" / "p2_hosted_validate.py")
    v = importlib.util.module_from_spec(spec); spec.loader.exec_module(v)  # type: ignore[union-attr]
    dsn = os.environ.get("INTERNPILOT_RO_DSN")  # local harness only (tests); the Mac uses agents/.env like the validator
    if not dsn:
        env = v.load_env(ROOT / "agents/.env")
        dsn = v.encode_db_url(env["SUPABASE_DATABASE_URL"])
    with v.connect(dsn) as conn:  # autocommit connection; this script issues SELECT statements only
        conn.execute("set default_transaction_read_only = on")  # belt and braces: any write would be refused by the server
        owner = conn.execute("select owner_id from public.app_owner limit 1").fetchone()[0]
        facts = conn.execute(
            "select id, category, left(claim, 60), source_ref, verified_by_owner, trust, review_state, corroboration, evidence_document_id, last_reviewed_at, origin_trust"
            " from public.evidence_facts f where owner_id=%s and claim ilike %s order by created_at", (owner, f"%{frag}%")).fetchall()
        print(f"facts matching '{frag}': {len(facts)} (owner-scoped total: {conn.execute('select count(*) from public.evidence_facts where owner_id=%s', (owner,)).fetchone()[0]})")
        for f in facts:
            fid, cat, claim, ref, ver, trust, state, corr, doc, last, origin = f
            print(f"\n== fact {str(fid)[:8]}… [{cat}] “{claim}…” provenance={ref}")
            print(f"   now: verified={ver} origin_trust={origin} trust={trust} review_state={state} corroboration={corr} document={'linked ' + str(doc)[:8] + '…' if doc else 'none'} last_reviewed_at={last}")
            rows = conn.execute(
                "select id, created_at, decision, actor, prev_verified, new_verified, prev_trust, new_trust, prev_review_state, new_review_state,"
                " prev_corroboration, new_corroboration, prev_document_id, new_document_id, note, evidence_excerpt, evidence_location, value_confirmed, period_confirmed, scope_confirmed"
                " from public.evidence_fact_reviews where fact_id=%s order by id", (fid,)).fetchall()
            print(f"   evidence_fact_reviews rows: {len(rows)} (append-only; UPDATE/DELETE refused by trigger)")
            for r in rows:
                (rid, ts, dec, actor, pv, nv, pt, nt, ps, ns, pc, nc, pd, nd, note, ex, loc, vc, pc_, sc) = r
                exs = f"excerpt len={len(ex)} sha={hashlib.sha256(ex.encode()).hexdigest()[:12]} loc={loc!r} confirms=({vc},{pc_},{sc})" if ex else "no excerpt"
                print(f"   #{rid} {ts:%Y-%m-%d %H:%M:%S%z} {dec:<16} {actor:<7} verified {pv}->{nv} trust {pt}->{nt} state {ps}->{ns} corr {pc}->{nc} doc {str(pd)[:8] if pd else '-'}->{str(nd)[:8] if nd else '-'} note={note!r} {exs}")
            audit = conn.execute(
                "select id, occurred_at, actor, event_type, metadata->>'decision', metadata->>'corroboration' from public.audit_events"
                " where owner_id=%s and entity_type='evidence_fact' and entity_id=%s order by id", (owner, fid)).fetchall()
            print(f"   audit_events rows: {len(audit)}")
            for a in audit:
                print(f"   #{a[0]} {a[1]:%Y-%m-%d %H:%M:%S%z} {a[2]:<7} {a[3]:<22} decision={a[4]} corroboration={a[5]}")
        print("\nowner-wide: verified=%s independent=%s reviewed(review_state<>'pending')=%s review rows=%s" % tuple(
            conn.execute("select (select count(*) from public.evidence_facts where owner_id=%s and verified_by_owner),"
                         " (select count(*) from public.evidence_facts where owner_id=%s and corroboration='independent'),"
                         " (select count(*) from public.evidence_facts where owner_id=%s and review_state<>'pending'),"
                         " (select count(*) from public.evidence_fact_reviews where owner_id=%s)", (owner, owner, owner, owner)).fetchone()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
