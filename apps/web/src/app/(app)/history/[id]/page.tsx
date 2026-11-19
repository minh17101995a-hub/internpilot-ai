import Link from "next/link";
import { notFound } from "next/navigation";
import { z } from "zod";
import { requireOwner } from "@/lib/auth/require-owner";
import { getOpportunity, listEvents, listOpportunities } from "@/lib/db/history";
import { listDocuments } from "@/lib/db/profile";
import { nearDuplicates } from "@/lib/history/match";
import { sgt } from "@/lib/format";
import { Badge, Card } from "@/components/ui";
import { OpportunityActions } from "./actions-panel";

export const instant = false;

export default async function OpportunityPage({ params }: { params: Promise<{ id: string }> }) {
  const ctx = await requireOwner();
  const { id } = await params;
  if (!z.string().uuid().safeParse(id).success) notFound();
  const row = await getOpportunity(ctx, id);
  if (!row) notFound();
  const [events, documents, all] = await Promise.all([listEvents(ctx, id), listDocuments(ctx), listOpportunities(ctx)]);
  const uploaded = documents.filter((d) => d.status === "uploaded");
  const cvDocs = uploaded.filter((d) => d.kind === "original_cv" || d.kind === "prior_tailored_cv");
  const receipts = uploaded.filter((d) => d.kind === "application_receipt");
  const dupes = nearDuplicates(all).filter((d) => d.a.id === id || d.b.id === id);
  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_1fr]">
      <Card title={`${row.employer} — ${row.role_title}`}>
        <p className="flex flex-wrap gap-2 text-sm">
          <Badge tone={row.research_stage === "cv_drafted" ? "warn" : "neutral"}>research: {row.research_stage}</Badge>
          <Badge tone={row.submission_state === "submitted" ? "ok" : row.submission_state === "unknown" ? "warn" : "neutral"}>submission: {row.submission_state}</Badge>
          <Badge tone={row.progress_state === "none" ? "neutral" : "warn"}>progress: {row.progress_state}</Badge>
        </p>
        <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
          <dt className="text-zinc-500">Package ref</dt><dd>{row.source_ref ?? "—"} {row.source_snapshot_date ? <span className="text-xs text-zinc-500">(research snapshot {row.source_snapshot_date}; live status {row.live_status})</span> : null}</dd>
          <dt className="text-zinc-500">Location</dt><dd>{row.location_claimed ?? "—"} {row.location_verified ? <Badge tone="ok">verified</Badge> : <Badge tone="warn">claimed, unverified</Badge>}</dd>
          <dt className="text-zinc-500">Posting URL</dt><dd>{row.posting_url ? <a className="underline" href={row.posting_url} target="_blank" rel="noreferrer noopener">{row.posting_url}</a> : "—"}</dd>
          <dt className="text-zinc-500">Requisition / key</dt><dd>{row.ats_requisition_id ?? "—"} {row.canonical_key ? <code>{row.canonical_key}</code> : null}</dd>
          <dt className="text-zinc-500">Linked job</dt><dd>{row.job_id ? <Link className="underline" href={`/jobs/${row.job_id}`}>open job</Link> : "—"}</dd>
          <dt className="text-zinc-500">CV used</dt><dd>{row.cv_document_id ? <Badge tone="ok">file linked</Badge> : "—"} {row.cv_version_ref ? <span className="text-xs text-zinc-500">package ref {row.cv_version_ref} (a draft reference, not proof of submission)</span> : null}</dd>
          <dt className="text-zinc-500">Submitted on</dt><dd>{row.submitted_on ?? "—"} {row.evidence_class ? <Badge tone="ok">{row.evidence_class === "T1" ? "receipt document" : "owner attestation"}</Badge> : null}</dd>
          {row.attestation_text ? <><dt className="text-zinc-500">Attestation</dt><dd className="whitespace-pre-wrap">{row.attestation_text} <span className="text-xs text-zinc-500">({row.attested_at ? sgt(row.attested_at) : ""})</span></dd></> : null}
          <dt className="text-zinc-500">Notes</dt><dd className="text-xs text-zinc-500">{row.notes ?? "—"}</dd>
        </dl>
        {dupes.length ? (
          <p className="mt-3 rounded border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900 dark:border-amber-700 dark:bg-amber-900/30 dark:text-amber-100">
            Possible duplicate of {dupes.map((d) => { const o = d.a.id === id ? d.b : d.a; return <Link key={o.id} className="underline" href={`/history/${o.id}`}>{o.source_ref} “{o.role_title}”</Link>; })}. Review before linking; nothing is merged automatically.
          </p>
        ) : null}
        <h3 className="mt-4 text-sm font-semibold">Timeline (append-only)</h3>
        <ul className="mt-1 text-xs">
          {events.map((e) => (
            <li key={e.id} className="border-t border-zinc-100 py-1 dark:border-zinc-800">
              <span className="text-zinc-500">{sgt(e.created_at)}</span> · <strong>{e.event_type}</strong>{e.from_state || e.to_state ? ` ${e.from_state ?? ""} → ${e.to_state ?? ""}` : ""}{e.occurred_on ? ` (on ${e.occurred_on})` : ""}{e.evidence_class ? ` · ${e.evidence_class}` : ""}{e.note ? ` — ${e.note}` : ""}
            </li>
          ))}
        </ul>
        <p className="mt-3 text-xs"><Link className="underline" href="/history">← back to history</Link></p>
      </Card>
      <OpportunityActions row={row} cvDocs={cvDocs.map((d) => ({ id: d.id, label: `${d.label ?? d.kind} (${d.kind})` }))} receipts={receipts.map((d) => ({ id: d.id, label: d.label ?? d.kind }))} />
    </div>
  );
}
