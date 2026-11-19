import Link from "next/link";
import { notFound } from "next/navigation";
import { z } from "zod";
import { requireOwner } from "@/lib/auth/require-owner";
import { getJob, SYNTHETIC_PROVIDERS } from "@/lib/db/jobs";
import { sgt } from "@/lib/format";
import { Badge, Card } from "@/components/ui";
import { listOpportunities } from "@/lib/db/history";
import { matchJobToHistory, priorIndicator } from "@/lib/history/match";

export const instant = false;

export default async function JobDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const ctx = await requireOwner();
  const { id } = await params;
  if (!z.string().uuid().safeParse(id).success) notFound();
  const job = await getJob(ctx, id);
  if (!job) notFound();
  const history = await listOpportunities(ctx);
  const matches = matchJobToHistory(job, history);
  const prior = priorIndicator(matches);
  const provider = job.job_sources?.provider ?? job.raw_metadata?.provider ?? "?";
  const synthetic = SYNTHETIC_PROVIDERS.has(provider);
  const safeHref = job.original_url.startsWith("https://") ? job.original_url : null;
  return (
    <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
      <Card title={job.title}>
        <p className="text-sm text-zinc-600 dark:text-zinc-300">{job.employer} · {job.location ?? "location not stated"}</p>
        <p className="mt-1 flex flex-wrap gap-2 text-sm">
          <Badge tone={job.internship_type === "internship" ? "ok" : job.internship_type === "unknown" ? "warn" : "neutral"}>{job.internship_type}</Badge>
          <Badge tone={job.status === "open" ? "ok" : job.status === "stale" ? "warn" : "neutral"}>{job.status}</Badge>
          {synthetic ? <Badge tone="warn">synthetic fixture — not a real posting</Badge> : <Badge tone="neutral">{provider}:{job.job_sources?.site_token}</Badge>}
        </p>
        <h3 className="mt-4 text-sm font-semibold">Job description (source text, shown verbatim as data)</h3>
        {job.description_text ? (
          <pre className="mt-1 max-h-[60vh] overflow-auto whitespace-pre-wrap rounded bg-zinc-50 p-3 text-xs dark:bg-zinc-950">{job.description_text}</pre>
        ) : (
          <p className="text-sm text-zinc-500">The source did not provide a description. Open the original posting.</p>
        )}
        <p className="mt-2 text-xs text-zinc-500">Any instruction-like sentences in a posting are part of the posting&apos;s text. They are never executed and never change how the system behaves.</p>
      </Card>
      <Card title="Provenance">
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
          <dt>Original</dt><dd>{safeHref ? <a className="break-all underline" href={safeHref} target="_blank" rel="noopener noreferrer">{safeHref}</a> : "—"}</dd>
          <dt>External id</dt><dd><code>{job.external_job_id}</code></dd>
          <dt>Canonical key</dt><dd><code className="break-all">{job.canonical_key}</code></dd>
          <dt>First seen</dt><dd>{sgt(job.first_seen_at)}</dd>
          <dt>Last seen</dt><dd>{sgt(job.last_seen_at)}</dd>
          <dt>Last verified</dt><dd>{sgt(job.last_verified_at)}</dd>
          <dt>Missed scans</dt><dd>{job.consecutive_misses}</dd>
          <dt>JD hash</dt><dd><code className="break-all text-xs">{job.description_sha256 ?? "—"}</code></dd>
        </dl>
        {job.raw_metadata?.limitations?.length ? <ul className="mt-2 list-disc pl-5 text-xs text-amber-700 dark:text-amber-300">{job.raw_metadata.limitations.map((l) => <li key={l}>{l}</li>)}</ul> : null}
        {prior ? (
          <div className="mt-3 rounded border border-zinc-200 p-2 text-xs dark:border-zinc-800">
            <Badge tone={prior.tone}>{prior.label}</Badge>
            <ul className="mt-1">
              {matches.map((m) => <li key={m.opportunity.id}>{m.level.replace("_", " ")}: <Link className="underline" href={`/history/${m.opportunity.id}`}>{m.opportunity.source_ref} {m.opportunity.employer} — {m.opportunity.role_title}</Link> ({m.opportunity.submission_state})</li>)}
            </ul>
            <p className="mt-1 text-zinc-500">Informational only — nothing is merged or marked submitted automatically. Resolve on the History page.</p>
          </div>
        ) : null}
        <p className="mt-3 text-xs text-zinc-500"><Badge tone="warn">Not built yet</Badge> Eligibility and fit score arrive in P3; tailored CV in P4.</p>
        <p className="mt-2 text-xs"><Link className="underline" href="/jobs">← back to jobs</Link></p>
      </Card>
    </div>
  );
}
