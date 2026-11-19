import Link from "next/link";
import { z } from "zod";
import { requireOwner } from "@/lib/auth/require-owner";
import { downloadDocumentBytes, listDocuments, listFactAudit, listFactReviews, listFacts } from "@/lib/db/profile";
import { extractDocumentText, matchClaim, splitExcerpts } from "@/lib/text/extract";
import { CORROBORATION_LABEL, corroborationOf, EVIDENCE_DOCUMENT_KINDS, evidenceClassOf, factGroup, mentionsExcludedExercise, relevantDocumentKinds, REVIEW_STATE_LABEL, stillNeedsStrongerEvidence, TRUST_LABEL } from "@/lib/profile/review";
import { Badge, Card, inputClass, subtleButtonClass } from "@/components/ui";
import { ReviewForm } from "./review-form";

export const instant = false;

const GROUP_TITLES = { professional: "Professional experience, achievements and projects", academic: "Academic skills and coursework (never presented as production experience)", education: "Education", other: "Other" } as const;

export default async function ReviewPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const ctx = await requireOwner();
  const sp = await searchParams;
  const docParam = typeof sp.document === "string" && z.string().uuid().safeParse(sp.document).success ? sp.document : "";
  const [facts, documents] = await Promise.all([listFacts(ctx), listDocuments(ctx)]);
  const ids = facts.map((f) => f.id);
  const [audit, reviewRows] = await Promise.all([listFactAudit(ctx, ids), listFactReviews(ctx, ids)]);
  const sources = documents.filter((d) => d.status === "uploaded" && (d.kind === "prior_tailored_cv" || (EVIDENCE_DOCUMENT_KINDS as readonly string[]).includes(d.kind)));
  // only these kinds may be linked as evidence (link_fact_document rule); a tailored CV can be read for excerpts but never linked
  const evidenceSources = sources.filter((d) => (EVIDENCE_DOCUMENT_KINDS as readonly string[]).includes(d.kind));
  const docKind = new Map(documents.map((d) => [d.id, d.kind]));
  let extraction: { text: string; pages: number | null; method: string; label: string; kind: string } | null = null;
  let excerpts: string[] = [];
  if (docParam) {
    const { bytes, row } = await downloadDocumentBytes(ctx, docParam);
    const r = await extractDocumentText(bytes, row.content_type);
    extraction = { ...r, label: row.label ?? row.kind, kind: row.kind };
    excerpts = splitExcerpts(r.text);
  }
  const groups = ["professional", "academic", "education", "other"] as const;
  const counts = { total: facts.length, verified: facts.filter((f) => f.verified_by_owner).length, rejected: facts.filter((f) => f.review_state === "rejected").length };
  return (
    <div className="grid gap-4">
      <Card title="Evidence review — claim ↔ source excerpt">
        <p className="text-xs text-zinc-500">Deterministic text extraction from your uploaded document (PDF text layer / DOCX XML; no AI, nothing leaves the server). Excerpts are suggestions ranked by word overlap; you decide. Accept verifies the fact through the audited database function and links the document; Reject and Leave unverified never verify.</p>
        <p className="mt-1 text-xs text-zinc-500"><strong>Trust ladder:</strong> CV-reported (found in a CV, nothing checked) → owner-attested (accepted without a document) → document-backed. A match in your master CV is <em>CV match</em>: it proves the CV states the claim, not that the achievement happened. A document&apos;s kind only sets a ceiling (transcript → education/coursework, employer or referee letter → experience/achievements; a transcript cannot corroborate a business achievement). <em>Independently corroborated</em> is recorded only when you quote the excerpt that states the claim and confirm its value, period and scope, and the excerpt contains the claim&apos;s figure and year; otherwise the fact is <em>partial</em> and keeps its stronger-evidence recommendation. Attaching a document never promotes a claim by itself.</p>
        <form method="get" className="mt-2 flex flex-wrap items-end gap-2 text-sm">
          <label className="min-w-64">Source document
            <select className={inputClass} name="document" defaultValue={docParam}>
              <option value="">— choose an uploaded document —</option>
              {sources.map((d) => <option key={d.id} value={d.id}>{d.label ?? d.kind} ({d.kind})</option>)}
            </select>
          </label>
          <button className={subtleButtonClass} type="submit">Extract and match</button>
          <Link className={subtleButtonClass} href="/profile">← Profile</Link>
        </form>
        {extraction ? (
          <p className="mt-2 text-xs text-zinc-600 dark:text-zinc-300">Extracted {extraction.text.length.toLocaleString()} characters{extraction.pages ? ` from ${extraction.pages} page(s)` : ""} via {extraction.method} from “{extraction.label}” ({extraction.kind === "prior_tailored_cv" ? "a tailored CV: wording that differs from the master CV is not evidence on its own" : extraction.kind}).{extraction.text.length < 200 ? " Very little text was found — a scanned PDF without a text layer cannot be matched; use the original file." : ""}</p>
        ) : sources.length === 0 ? <p className="mt-2 text-xs text-amber-700">No uploaded source document yet. Upload your master CV on the Profile page first.</p> : null}
        <p className="mt-2 text-xs text-zinc-500">{counts.total} facts · {counts.verified} verified · {counts.rejected} rejected · {counts.total - counts.verified - counts.rejected} unverified or pending.</p>
      </Card>
      {groups.map((g) => {
        const rows = facts.filter((f) => factGroup(f) === g);
        if (rows.length === 0) return null;
        return (
          <Card key={g} title={`${GROUP_TITLES[g]} (${rows.length})`}>
            <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {rows.map((f) => {
                const trust = TRUST_LABEL[f.trust] ?? TRUST_LABEL.unverified;
                const rs = REVIEW_STATE_LABEL[f.review_state ?? "pending"] ?? REVIEW_STATE_LABEL.pending;
                const matches = extraction ? matchClaim(f.claim, excerpts) : [];
                const history = audit.filter((a) => a.entity_id === f.id);
                const reviews = reviewRows.filter((r) => r.fact_id === f.id);
                const lastAccept = reviews.find((r) => r.decision === "accept" && r.evidence_excerpt);
                const excluded = mentionsExcludedExercise(f.claim);
                const corroboration = corroborationOf(f, docKind.get(f.evidence_document_id ?? ""));
                return (
                  <li key={f.id} className="grid gap-2 py-3 md:grid-cols-[3fr_2fr]">
                    <div>
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <Badge tone="neutral">{f.category}</Badge>
                        <Badge tone={trust.tone}>{trust.label}</Badge>
                        <Badge tone="neutral">class {evidenceClassOf(f)}</Badge>
                        {f.trust === "document_backed" ? <Badge tone={CORROBORATION_LABEL[corroboration].tone}>{CORROBORATION_LABEL[corroboration].label}</Badge> : null}
                        {stillNeedsStrongerEvidence(f, corroboration) ? <Badge tone="warn">quantified — stronger (third-party) evidence recommended</Badge> : null}
                        {excluded ? <Badge tone="danger">excluded exercise — cannot be verified</Badge> : null}
                        <Badge tone={rs.tone}>{rs.label}{f.last_reviewed_at ? ` · ${f.last_reviewed_at.slice(0, 10)}` : ""}</Badge>
                        {f.evidence_document_id ? <Badge tone="ok">document linked</Badge> : null}
                      </div>
                      <p className="mt-1 text-sm">{f.claim}</p>
                      <p className="mt-1 text-xs text-zinc-500">provenance: <code>{f.source_ref}</code></p>
                      {lastAccept ? (
                        <p className="mt-1 rounded bg-emerald-50 p-1 text-xs text-emerald-900 dark:bg-emerald-900/20 dark:text-emerald-100">
                          reviewed evidence{lastAccept.evidence_location ? ` (${lastAccept.evidence_location})` : ""}: “{lastAccept.evidence_excerpt}” · value {lastAccept.value_confirmed ? "✓" : "–"} period {lastAccept.period_confirmed ? "✓" : "–"} scope {lastAccept.scope_confirmed ? "✓" : "–"}
                        </p>
                      ) : null}
                      {extraction ? (
                        matches.length ? (
                          <ul className="mt-1 text-xs">
                            {matches.map((m) => (
                              <li key={m.excerpt} className="rounded bg-zinc-50 p-1 dark:bg-zinc-800/60"><span className="text-zinc-500">excerpt · overlap {Math.round(m.score * 100)}% ({m.shared.slice(0, 6).join(", ")})</span><br />{m.excerpt}</li>
                            ))}
                          </ul>
                        ) : <p className="mt-1 text-xs text-amber-700">No overlapping excerpt found in this document.</p>
                      ) : null}
                      {reviews.length || history.length ? (
                        <details className="mt-1 text-xs text-zinc-500"><summary>review history ({reviews.length} decisions · {history.length} audit events)</summary>
                          <ul>
                            {reviews.map((r) => (
                              <li key={`r${r.id}`}>
                                {new Date(r.created_at).toLocaleString("en-SG", { timeZone: "Asia/Singapore" })} · <strong>{r.decision.replace("_", " ")}</strong> ({r.actor})
                                {r.prev_verified !== r.new_verified ? ` · verified ${r.prev_verified} → ${r.new_verified}` : ""}
                                {r.prev_trust !== r.new_trust ? ` · trust ${r.prev_trust} → ${r.new_trust}` : ""}
                                {r.prev_corroboration !== r.new_corroboration ? ` · corroboration ${r.prev_corroboration} → ${r.new_corroboration}` : ""}
                                {r.prev_claim !== r.new_claim ? ` · claim “${r.prev_claim}” → “${r.new_claim}”` : ""}
                                {r.prev_source_ref !== r.new_source_ref ? ` · provenance restored` : ""}
                                {r.decided_on ? ` · decided ${r.decided_on}` : ""}{r.note ? ` · note: ${r.note}` : ""}
                              </li>
                            ))}
                            {history.map((h) => <li key={h.id}>{new Date(h.occurred_at).toLocaleString("en-SG", { timeZone: "Asia/Singapore" })} · audit {h.event_type}{typeof h.metadata.trust === "string" ? ` · ${h.metadata.trust}` : ""}</li>)}
                          </ul>
                        </details>
                      ) : null}
                    </div>
                    <ReviewForm fact={{ id: f.id, claim: f.claim, verified: f.verified_by_owner, excluded, category: f.category }} documentId={docParam} suggestedExcerpt={matches[0]?.excerpt} sources={evidenceSources.filter((d) => relevantDocumentKinds(f).includes(d.kind)).map((d) => ({ id: d.id, label: `${d.label ?? d.kind} (${d.kind})`, kind: d.kind }))} />
                  </li>
                );
              })}
            </ul>
          </Card>
        );
      })}
    </div>
  );
}
