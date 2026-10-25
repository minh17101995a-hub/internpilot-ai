import { requireOwner } from "@/lib/auth/require-owner";
import { listSources, SYNTHETIC_PROVIDERS } from "@/lib/db/jobs";
import { sgt } from "@/lib/format";
import { Badge, Card, subtleButtonClass } from "@/components/ui";
import { AddSourceForm } from "./add-source-form";
import { setSourceEnabled } from "./actions";

export const instant = false;

export default async function SourcesPage() {
  const ctx = await requireOwner();
  const sources = await listSources(ctx);
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Add a read-only source">
        <p className="mb-2 text-xs text-zinc-500">Only public Greenhouse board tokens and Lever site names you have confirmed. Reading a board never grants permission to apply. The system never guesses which company uses which ATS.</p>
        <AddSourceForm />
      </Card>
      <Card title="Configured sources">
        {sources.length === 0 ? <p className="text-sm text-zinc-500">None yet. Add <code>fixture:synthetic-board</code> for an offline demo.</p> : null}
        <ul className="divide-y divide-zinc-100 text-sm dark:divide-zinc-800">
          {sources.map((s) => (
            <li key={s.id} className="flex items-center justify-between gap-2 py-2">
              <div>
                <div><code>{s.provider}:{s.site_token}</code> {SYNTHETIC_PROVIDERS.has(s.provider) ? <Badge tone="warn">synthetic</Badge> : null} {s.config?.company_name ? <span className="text-xs text-zinc-500">({String(s.config.company_name)})</span> : null}</div>
                <div className="text-xs text-zinc-500">last: <Badge tone={s.last_status === "ok" ? "ok" : s.last_status === "never" ? "neutral" : s.last_status === "partial" ? "warn" : "danger"}>{s.last_status}</Badge> {sgt(s.last_checked_at)} {s.last_error ? <span className="text-red-700 dark:text-red-300"> — {s.last_error}</span> : null}</div>
              </div>
              <form action={setSourceEnabled}>
                <input type="hidden" name="provider" value={s.provider} />
                <input type="hidden" name="site_token" value={s.site_token} />
                <input type="hidden" name="company_name" value={String(s.config?.company_name ?? "")} />
                <input type="hidden" name="region" value={String(s.config?.region ?? "us")} />
                <input type="hidden" name="enabled" value={s.enabled ? "false" : "true"} />
                <button className={subtleButtonClass}>{s.enabled ? "Disable" : "Enable"}</button>
              </form>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
