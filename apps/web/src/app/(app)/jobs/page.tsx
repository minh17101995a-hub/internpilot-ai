import Link from "next/link";
import { requireOwner } from "@/lib/auth/require-owner";
import { listJobs, listRuns, listSources, listWorkItems, SYNTHETIC_PROVIDERS } from "@/lib/db/jobs";
import { parseJobsQuery, INTERNSHIP_TYPES, JOB_STATUSES } from "@/lib/validation/sources";
import { relativeAge, sgt } from "@/lib/format";
import { requestNow } from "@/lib/request-time";
import { Badge, Card, inputClass, subtleButtonClass } from "@/components/ui";
import { ScanNow } from "./scan-now";
import { listOpportunities } from "@/lib/db/history";
import { matchJobToHistory, priorIndicator } from "@/lib/history/match";

export const instant = false;

const statusTone = { ok: "ok", partial: "warn", blocked: "danger", failed: "danger", never: "neutral" } as const;

export default async function JobsPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const ctx = await requireOwner();
  const now = await requestNow(); // one request-bound clock read, passed explicitly to every row
  const q = parseJobsQuery(await searchParams);
  const [jobs, sources, runs, items, history] = await Promise.all([listJobs(ctx, q), listSources(ctx), listRuns(ctx, 5), listWorkItems(ctx, 5), listOpportunities(ctx)]);
  const lastRun = runs[0];
  const liveSources = sources.filter((s) => !SYNTHETIC_PROVIDERS.has(s.provider));
  return (
    <div className="grid gap-4">
      <div className="grid gap-4 md:grid-cols-3">
        <Card title="Sources">
          {sources.length === 0 ? <p className="text-sm text-zinc-500">No sources configured. <Link className="underline" href="/settings/sources">Add one</Link>.</p> : null}
          <ul className="space-y-1 text-sm">
            {sources.map((s) => (
              <li key={s.id} className="flex items-center justify-between gap-2">
                <span>
                  <code>{s.provider}:{s.site_token}</code> {SYNTHETIC_PROVIDERS.has(s.provider) ? <Badge tone="warn">synthetic</Badge> : <Badge tone="neutral">live</Badge>} {!s.enabled ? <Badge tone="neutral">disabled</Badge> : null}
                </span>
                <span title={s.last_error ?? ""}><Badge tone={statusTone[s.last_status]}>{s.last_status}</Badge> <span className="text-xs text-zinc-500">{relativeAge(s.last_checked_at, now)}</span></span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-zinc-500">{liveSources.length === 0 ? "Live boards appear here once you add a Greenhouse board token or Lever site in Settings." : "Live fetches run only when the worker has ENABLE_REAL_JOB_FETCH=true."}</p>
        </Card>
        <Card title="Latest discovery run">
          {lastRun ? (
            <dl className="grid grid-cols-2 gap-y-1 text-sm">
              <dt>Kind</dt><dd>{lastRun.run_type}</dd>
              <dt>Status</dt><dd><Badge tone={lastRun.status === "success" ? "ok" : lastRun.status === "partial" ? "warn" : lastRun.status === "running" ? "neutral" : "danger"}>{lastRun.status}</Badge></dd>
              <dt>Started</dt><dd>{sgt(lastRun.started_at)}</dd>
              <dt>Inserted / updated</dt><dd>{String((lastRun.result_summary as Record<string, unknown>)?.inserted ?? 0)} / {String((lastRun.result_summary as Record<string, unknown>)?.updated ?? 0)}</dd>
            </dl>
          ) : <p className="text-sm text-zinc-500">No scan has run yet.</p>}
          <div className="mt-3"><ScanNow /></div>
          {items.length ? <p className="mt-2 text-xs text-zinc-500">Queue: {items.map((i) => `${i.kind}:${i.status}`).join(", ")}</p> : null}
          <p className="mt-2 text-xs text-zinc-500">Daily scan from the worker scheduler: 08:00 SGT (00:00 UTC) by default, or from 09:00 SGT when the worker runs with DAILY_RUN_LOCAL_TIME=09:00. Vercel Hobby cron is daily-only with ±59 min jitter and is not used for scans.</p>
        </Card>
        <Card title="Filters">
          <form className="grid gap-2 text-sm" method="get">
            <input className={inputClass} name="q" placeholder="title or employer" defaultValue={q.q ?? ""} />
            <select className={inputClass} name="status" defaultValue={q.status ?? ""}><option value="">any status</option>{JOB_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}</select>
            <select className={inputClass} name="internship_type" defaultValue={q.internship_type ?? ""}><option value="">any type</option>{INTERNSHIP_TYPES.map((s) => <option key={s} value={s}>{s}</option>)}</select>
            <select className={inputClass} name="source_id" defaultValue={q.source_id ?? ""}><option value="">any source</option>{sources.map((s) => <option key={s.id} value={s.id}>{s.provider}:{s.site_token}</option>)}</select>
            <div className="flex gap-2"><button className={subtleButtonClass} type="submit">Apply</button><Link className={subtleButtonClass} href="/jobs">Reset</Link></div>
          </form>
        </Card>
      </div>
      <Card title={`Jobs (${jobs.length}${jobs.length === q.limit ? "+" : ""})`}>
        {jobs.length === 0 ? <p className="text-sm text-zinc-500">No jobs match. Nothing is fabricated: run a scan or widen the filters.</p> : null}
        <table className="w-full text-left text-sm">
          <thead><tr className="text-xs text-zinc-500"><th className="py-1">Title</th><th>Employer</th><th>Location</th><th>Type</th><th>Status</th><th>Source</th><th>Seen</th><th>JD</th><th>Prior</th></tr></thead>
          <tbody>
            {jobs.map((j) => {
              const provider = j.job_sources?.provider ?? j.raw_metadata?.provider ?? "?";
              const synthetic = SYNTHETIC_PROVIDERS.has(provider);
              const prior = priorIndicator(matchJobToHistory(j, history));
              return (
                <tr key={j.id} className="border-t border-zinc-100 align-top dark:border-zinc-800">
                  <td className="py-1"><Link className="underline" href={`/jobs/${j.id}`}>{j.title}</Link></td>
                  <td>{j.employer}</td>
                  <td>{j.location ?? "—"}</td>
                  <td><Badge tone={j.internship_type === "internship" ? "ok" : j.internship_type === "unknown" ? "warn" : "neutral"}>{j.internship_type}</Badge></td>
                  <td><Badge tone={j.status === "open" ? "ok" : j.status === "stale" ? "warn" : "neutral"}>{j.status}</Badge></td>
                  <td>{synthetic ? <Badge tone="warn">synthetic</Badge> : <Badge tone="neutral">{provider}</Badge>}</td>
                  <td className="whitespace-nowrap text-xs" title={sgt(j.last_seen_at)}>{relativeAge(j.last_seen_at, now)}</td>
                  <td>{j.description_sha256 ? <Badge tone="ok">text</Badge> : <Badge tone="warn">missing</Badge>}</td>
                  <td className="text-xs">{prior ? <Badge tone={prior.tone}>{prior.label}</Badge> : null}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
