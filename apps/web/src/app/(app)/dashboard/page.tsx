import { requireOwner } from "@/lib/auth/require-owner";
import Link from "next/link";
import { getDashboardCounts, getLatestHeartbeat } from "@/lib/db/profile";
import { listRuns } from "@/lib/db/jobs";
import { sgt } from "@/lib/format";
import { requestNow } from "@/lib/request-time";
import { Badge, Card, Placeholder } from "@/components/ui";

export default async function DashboardPage() {
  const ctx = await requireOwner();
  const now = await requestNow(); // request-bound clock read, passed explicitly
  const [counts, { run: hb, stale }, runs] = await Promise.all([getDashboardCounts(ctx), getLatestHeartbeat(ctx, now), listRuns(ctx, 1)]);
  const lastScan = runs[0];
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card title="Candidate data (P1)">
        <dl className="grid grid-cols-2 gap-y-1 text-sm">
          <dt>Evidence facts</dt><dd>{counts.facts}</dd>
          <dt>Verified by owner</dt><dd>{counts.verifiedFacts}</dd>
          <dt>Uploaded documents</dt><dd>{counts.documents}</dd>
        </dl>
      </Card>
      <Card title="Worker">
        <p className="text-sm">Last heartbeat: {hb ? new Date(hb.started_at).toLocaleString("en-SG", { timeZone: "Asia/Singapore" }) + " SGT" : "none recorded"} {stale ? <Badge tone="warn">stale / not running</Badge> : <Badge tone="ok">alive</Badge>}</p>
        <p className="mt-1 text-xs text-zinc-500">The worker only records heartbeats in P1. Discovery runs arrive in P2.</p>
      </Card>
      <Card title="Latest discovery run">
        {lastScan ? (
          <p className="text-sm">{lastScan.run_type} · <Badge tone={lastScan.status === "success" ? "ok" : lastScan.status === "partial" ? "warn" : "danger"}>{lastScan.status}</Badge> · {sgt(lastScan.started_at)} · inserted {String((lastScan.result_summary as Record<string, unknown>)?.inserted ?? 0)}, updated {String((lastScan.result_summary as Record<string, unknown>)?.updated ?? 0)} — <Link className="underline" href="/jobs">jobs</Link></p>
        ) : <p className="text-sm text-zinc-500">No scan yet. Configure a <Link className="underline" href="/settings/sources">source</Link> and press Scan now on the Jobs page.</p>}
      </Card>
      <Placeholder title="Pending approvals" phase="P5" description="Packages awaiting your explicit per-job approval." />
    </div>
  );
}
