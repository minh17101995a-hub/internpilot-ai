import Link from "next/link";
import { notFound } from "next/navigation";
import { z } from "zod";
import { requireOwner } from "@/lib/auth/require-owner";
import { getPipelineItem, listPipelineEvents } from "@/lib/db/pipeline";
import { ownerActions, safeHttpsUrl, STATE_LABEL, stateTone } from "@/lib/pipeline/states";
import { sgt } from "@/lib/format";
import { Badge, Card } from "@/components/ui";
import { ReviewActions } from "./actions-panel";

export const instant = false;

export default async function ReviewItemPage({ params }: { params: Promise<{ id: string }> }) {
  const ctx = await requireOwner();
  const { id } = await params;
  if (!z.string().uuid().safeParse(id).success) notFound();
  const { available, item } = await getPipelineItem(ctx, id);
  if (!available) return <Card title="Review"><p className="text-sm">The pipeline storage (migration 007) is not applied yet. Nothing can be reviewed here until it is.</p></Card>;
  if (!item) notFound();
  const events = await listPipelineEvents(ctx, id);
  const posting = safeHttpsUrl(item.job?.original_url);
  // the latest CV version the worker recorded for this role, from the append-only log
  const cv = [...events].reverse().find((e) => e.to_state === "READY_FOR_OWNER_REVIEW" || e.to_state === "QA_PASSED");
  const resumeVersion = typeof cv?.payload?.resume_version === "number" ? (cv.payload.resume_version as number) : null;
  const cvSha256 = typeof cv?.payload?.cv_sha256 === "string" ? (cv.payload.cv_sha256 as string) : null;
  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_1fr]">
      <Card title={item.job ? `${item.job.employer}: ${item.job.title}` : "Opportunity"}>
        <p className="flex flex-wrap gap-2 text-sm">
          <Badge tone={stateTone(item.state)}>{STATE_LABEL[item.state] ?? item.state}</Badge>
          {item.score != null ? <Badge>score {item.score}/100</Badge> : <Badge tone="warn">not scored</Badge>}
          {item.hard_conflict ? <Badge tone="danger">mandatory conflict</Badge> : null}
          {item.jd_changed_since_cv ? <Badge tone="warn">posting changed since the CV</Badge> : null}
        </p>
        <p className="mt-2 text-xs text-zinc-500">The score ranks work to review. It is not a chance of an interview or an offer.</p>
        <h3 className="mt-4 text-sm font-semibold">Still open</h3>
        {item.conditions.length ? <ul className="mt-1 list-disc pl-5 text-sm">{item.conditions.map((c) => <li key={c}>{c}</li>)}</ul> : <p className="text-sm text-zinc-500">Nothing recorded.</p>}
        <h3 className="mt-4 text-sm font-semibold">Why it is here</h3>
        {item.reasons.length ? <ul className="mt-1 list-disc pl-5 text-sm">{item.reasons.map((c) => <li key={c}>{c}</li>)}</ul> : <p className="text-sm text-zinc-500">Nothing recorded.</p>}
        <h3 className="mt-4 text-sm font-semibold">Posting and CV</h3>
        <p className="mt-1 text-sm">
          {posting ? <a className="underline" href={`/api/pipeline/${id}/open-posting`} target="_blank" rel="noreferrer noopener">Open the official posting</a> : "No official posting link on record."}
          <span className="ml-2 text-xs text-zinc-500">You apply yourself on the employer&apos;s site. Opening it never marks the role as submitted.</span>
        </p>
        <p className="mt-1 text-sm">{resumeVersion && cvSha256 ? `CV version ${resumeVersion} passed QA (PDF fingerprint ${cvSha256.slice(0, 12)}).` : "No QA-passed CV is recorded for this role."} <span className="text-xs text-zinc-500">Preview and download from private storage are not built yet; the files are in the worker&apos;s private output folder.</span></p>
        {item.history_ref ? <p className="mt-1 text-sm">Earlier record: <Link className="underline" href="/history">{item.history_ref}</Link></p> : null}
        <h3 className="mt-4 text-sm font-semibold">Timeline (append-only)</h3>
        <ul className="mt-1 text-xs">
          {events.map((e) => (
            <li key={e.id} className="border-t border-zinc-100 py-1 dark:border-zinc-800">
              <span className="text-zinc-500">{sgt(e.occurred_at)}</span> · <strong>{e.event_type}</strong>{e.from_state !== e.to_state ? ` ${e.from_state ?? "—"} → ${e.to_state ?? "—"}` : ""} · {e.actor}
            </li>
          ))}
        </ul>
        <p className="mt-3 text-xs"><Link className="underline" href="/review">← back to the review queue</Link></p>
      </Card>
      <ReviewActions jobId={id} actions={ownerActions(item.state, item.hard_conflict)} evaluationSha256={item.evaluation_sha256} resumeVersion={resumeVersion} cvSha256={cvSha256} hardConflict={item.hard_conflict} />
    </div>
  );
}
