import Link from "next/link";
import { requireOwner } from "@/lib/auth/require-owner";
import { listPipeline, type PipelineItem } from "@/lib/db/pipeline";
import { QUEUES, STATE_LABEL, stateTone } from "@/lib/pipeline/states";
import { Badge, Card } from "@/components/ui";

export const instant = false;

function Rows({ items, empty }: { items: PipelineItem[]; empty: string }) {
  if (items.length === 0) return <p className="text-sm text-zinc-500">{empty}</p>;
  return (
    <table className="w-full text-left text-sm">
      <thead><tr className="text-xs text-zinc-500"><th className="py-1">Role</th><th>Score</th><th>State</th><th>Open points</th></tr></thead>
      <tbody>
        {items.map((i) => (
          <tr key={i.job_id} className="border-t border-zinc-100 align-top dark:border-zinc-800">
            <td className="py-1"><Link className="underline" href={`/review/${i.job_id}`}>{i.job ? `${i.job.employer}: ${i.job.title}` : i.job_id.slice(0, 8)}</Link></td>
            <td>{i.score ?? "—"}</td>
            <td><Badge tone={stateTone(i.state)}>{STATE_LABEL[i.state] ?? i.state}</Badge>{i.jd_changed_since_cv ? <span className="ml-1"><Badge tone="warn">posting changed</Badge></span> : null}</td>
            <td className="text-xs text-zinc-600 dark:text-zinc-300">{i.conditions.length ? `${i.conditions.length}: ${i.conditions[0]}` : "none recorded"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default async function ReviewPage() {
  const ctx = await requireOwner();
  const { available, items } = await listPipeline(ctx);
  if (!available) {
    return (
      <Card title="Review queue">
        <p className="text-sm"><Badge tone="warn">Not available yet</Badge> <span className="ml-2">The pipeline storage (migration 007) has not been applied to this database.</span></p>
        <p className="mt-2 text-sm text-zinc-600 dark:text-zinc-300">Until then the daily run works in dry-run mode on your computer and keeps its results in the private folder. See <code>docs/v2/06_OPERATIONS.md</code>.</p>
      </Card>
    );
  }
  const pick = (states: readonly string[]) => items.filter((i) => states.includes(i.state));
  return (
    <div className="grid gap-4">
      <Card title="CV ready for your review"><Rows items={pick(QUEUES.cvReview)} empty="No CV is waiting for you." /></Card>
      <Card title="Shortlist"><Rows items={pick(QUEUES.shortlist)} empty="Nothing on the shortlist." /></Card>
      <Card title="Needs your decision"><Rows items={pick(QUEUES.decide)} empty="Nothing needs a decision." /></Card>
      <p className="text-xs text-zinc-500">InternPilot never submits applications. Every role here waits for you; the full list by state is on the <Link className="underline" href="/pipeline">Pipeline</Link> page.</p>
    </div>
  );
}
