import Link from "next/link";
import { requireOwner } from "@/lib/auth/require-owner";
import { countConfirmedApplications } from "@/lib/db/history";
import { listPipeline } from "@/lib/db/pipeline";
import { STATE_LABEL, stateTone } from "@/lib/pipeline/states";
import { sgt } from "@/lib/format";
import { Badge, Card } from "@/components/ui";

export const instant = false;

export default async function PipelinePage() {
  const ctx = await requireOwner();
  const [{ available, items }, confirmed] = await Promise.all([listPipeline(ctx), countConfirmedApplications(ctx)]);
  const counts = new Map<string, number>();
  for (const i of items) counts.set(i.state, (counts.get(i.state) ?? 0) + 1);
  return (
    <div className="grid gap-4">
      <Card title="Application tracker">
        <p className="text-sm">Applications you confirmed in <Link className="underline" href="/history">History</Link>: <strong>{confirmed}</strong>. A role counts as submitted only when you say so yourself, with the date.</p>
        {!available ? (
          <p className="mt-2 text-sm"><Badge tone="warn">Not available yet</Badge> <span className="ml-2">The pipeline storage (migration 007) has not been applied to this database, so discovered roles are not tracked here yet.</span></p>
        ) : (
          <p className="mt-2 flex flex-wrap gap-2 text-sm">{[...counts.entries()].sort().map(([s, n]) => <Badge key={s} tone={stateTone(s)}>{STATE_LABEL[s] ?? s}: {n}</Badge>)}{items.length === 0 ? <span className="text-zinc-500">No discovered role has been evaluated yet.</span> : null}</p>
        )}
      </Card>
      {available && items.length ? (
        <Card title="All tracked roles">
          <table className="w-full text-left text-sm">
            <thead><tr className="text-xs text-zinc-500"><th className="py-1">Role</th><th>State</th><th>Score</th><th>Updated (SGT)</th></tr></thead>
            <tbody>
              {items.map((i) => (
                <tr key={i.job_id} className="border-t border-zinc-100 dark:border-zinc-800">
                  <td className="py-1"><Link className="underline" href={`/review/${i.job_id}`}>{i.job ? `${i.job.employer}: ${i.job.title}` : i.job_id.slice(0, 8)}</Link></td>
                  <td><Badge tone={stateTone(i.state)}>{STATE_LABEL[i.state] ?? i.state}</Badge></td>
                  <td>{i.score ?? "—"}</td>
                  <td className="text-xs text-zinc-500">{sgt(i.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      ) : null}
    </div>
  );
}
