import Link from "next/link";
import { requireOwner } from "@/lib/auth/require-owner";
import { submissionModeForDisplay } from "@/lib/env";
import { Badge, Card } from "@/components/ui";

const WEB_VARS = ["NEXT_PUBLIC_SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "OWNER_USER_ID", "APP_BASE_URL", "SUBMISSION_MODE"] as const;
const FORBIDDEN = ["SUPABASE_SECRET_KEY", "SUPABASE_DATABASE_URL", "ANTHROPIC_API_KEY", "CLAUDE_API_KEY"] as const;

export default async function SettingsPage() {
  await requireOwner();
  const mode = submissionModeForDisplay();
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card title="Submission policy">
        <p className="text-sm">SUBMISSION_MODE: <Badge tone={mode === "disabled" ? "ok" : "danger"}>{mode}</Badge></p>
        <p className="mt-2 text-xs text-zinc-500">Authorized employer sends to date: 0. Enabling any live channel is a separate P6 owner decision (docs/SUBMISSION_POLICY.md). This control is read-only by design.</p>
      </Card>
      <Card title="Web environment (names only, never values)">
        <ul className="text-sm">
          {WEB_VARS.map((k) => (
            <li key={k} className="flex justify-between"><code>{k}</code>{process.env[k] ? <Badge tone="ok">set</Badge> : <Badge tone="warn">missing</Badge>}</li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-zinc-500">Worker-only secrets must be absent here (ADR-006):</p>
        <ul className="text-sm">
          {FORBIDDEN.map((k) => (
            <li key={k} className="flex justify-between"><code>{k}</code>{process.env[k] ? <Badge tone="danger">PRESENT — remove</Badge> : <Badge tone="ok">absent</Badge>}</li>
          ))}
        </ul>
      </Card>
      <Card title="Sources, schedule, notifications">
        <p className="text-sm"><Link className="underline" href="/settings/sources">Job sources</Link> — read-only Greenhouse / Lever boards and the synthetic fixture.</p>
        <p className="mt-1 text-xs text-zinc-500">Schedule: daily from the worker scheduler, 08:00 SGT (00:00 UTC) by default or from 09:00 SGT with DAILY_RUN_LOCAL_TIME=09:00. Owner notifications are written as files in dry-run mode; no e-mail is sent.</p>
      </Card>
    </div>
  );
}
