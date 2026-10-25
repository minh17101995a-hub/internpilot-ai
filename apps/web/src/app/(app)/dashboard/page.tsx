import { requireOwner } from "@/lib/auth/require-owner";
import { getDashboardCounts, getLatestHeartbeat } from "@/lib/db/profile";
import { Badge, Card, Placeholder } from "@/components/ui";

export default async function DashboardPage() {
  const ctx = await requireOwner();
  const [counts, { run: hb, stale }] = await Promise.all([getDashboardCounts(ctx), getLatestHeartbeat(ctx)]);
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
      <Placeholder title="Latest discovery run" phase="P2" description="Per-source counts, failures and synthetic-vs-live labels." />
      <Placeholder title="Pending approvals" phase="P5" description="Packages awaiting your explicit per-job approval." />
    </div>
  );
}
