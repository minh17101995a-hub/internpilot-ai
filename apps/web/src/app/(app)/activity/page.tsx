import { requireOwner } from "@/lib/auth/require-owner";
import { listAuditEvents } from "@/lib/db/profile";
import { Card } from "@/components/ui";

export default async function ActivityPage() {
  const ctx = await requireOwner();
  const events = await listAuditEvents(ctx, 200);
  return (
    <Card title="Activity log (append-only audit events)">
      {events.length === 0 ? <p className="text-sm text-zinc-500">No events yet.</p> : null}
      <table className="w-full text-left text-xs">
        <thead><tr className="text-zinc-500"><th className="py-1">When (SGT)</th><th>Actor</th><th>Event</th><th>Entity</th><th>Metadata</th></tr></thead>
        <tbody>
          {events.map((e) => (
            <tr key={e.id} className="border-t border-zinc-100 align-top dark:border-zinc-800">
              <td className="py-1 whitespace-nowrap">{new Date(e.occurred_at).toLocaleString("en-SG", { timeZone: "Asia/Singapore" })}</td>
              <td>{e.actor}</td>
              <td>{e.event_type}</td>
              <td>{e.entity_type}{e.entity_id ? ` ${e.entity_id.slice(0, 8)}…` : ""}</td>
              <td><code className="break-all">{JSON.stringify(e.metadata)}</code></td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}
