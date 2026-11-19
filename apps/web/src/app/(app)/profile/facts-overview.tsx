import Link from "next/link";
import { Badge } from "@/components/ui";
import type { EvidenceFactRow } from "@/lib/db/types";
import { CORROBORATION_LABEL, corroborationOf, evidenceClassOf, factGroup, mentionsExcludedExercise, needsStrongerEvidence, REVIEW_STATE_LABEL, stillNeedsStrongerEvidence, TRUST_LABEL, type FactGroup } from "@/lib/profile/review";

const TITLES: Record<FactGroup, string> = {
  professional: "Professional experience, achievements, projects",
  academic: "Academic skills and coursework (kept separate from professional experience)",
  education: "Education",
  other: "Other",
};

/** Server component: read-only overview of every imported fact with trust, evidence class, provenance and review state. */
export function FactsOverview({ facts, docKinds }: { facts: EvidenceFactRow[]; docKinds: Record<string, string> }) {
  const groups: FactGroup[] = ["professional", "academic", "education", "other"];
  const corr = (f: EvidenceFactRow) => corroborationOf(f, docKinds[f.evidence_document_id ?? ""]);
  const quantified = facts.filter(needsStrongerEvidence).length;
  const stillFlagged = facts.filter((f) => stillNeedsStrongerEvidence(f, corr(f))).length;
  const verified = facts.filter((f) => f.verified_by_owner).length;
  const independent = facts.filter((f) => corr(f) === "independent").length;
  return (
    <div className="grid gap-3">
      <p className="text-xs text-zinc-500">
        {facts.length} facts · {verified} verified ({independent} independently corroborated) · {facts.length - verified} unverified · {stillFlagged} of {quantified} quantified achievements still flagged for stronger (third-party) evidence.
        A claim found in your CV is <em>CV-reported</em> until you accept it; accepting with the master CV makes it <em>document-backed (CV match)</em>, which is not independent corroboration.
        CV-reported and self-reported facts are never promoted automatically; use <Link className="underline" href="/profile/review">Evidence review</Link> to accept, edit, reject or leave each one unverified against your uploaded master CV.
      </p>
      {groups.map((g) => {
        const rows = facts.filter((f) => factGroup(f) === g);
        if (rows.length === 0) return null;
        return (
          <div key={g}>
            <h3 className="text-sm font-semibold">{TITLES[g]} ({rows.length})</h3>
            <ul className="divide-y divide-zinc-100 text-sm dark:divide-zinc-800">
              {rows.map((f) => {
                const trust = TRUST_LABEL[f.trust] ?? TRUST_LABEL.unverified;
                const rs = REVIEW_STATE_LABEL[f.review_state ?? "pending"] ?? REVIEW_STATE_LABEL.pending;
                return (
                  <li key={f.id} className="py-1.5">
                    <div className="flex flex-wrap items-center gap-1 text-xs">
                      <Badge tone="neutral">{f.category}</Badge>
                      <Badge tone={trust.tone}>{trust.label}</Badge>
                      <Badge tone="neutral">{evidenceClassOf(f)}</Badge>
                      {f.verified_by_owner ? <Badge tone="ok">verified by owner</Badge> : <Badge tone="warn">unverified</Badge>}
                      {f.evidence_document_id ? <Badge tone="ok">document linked</Badge> : null}
                      {f.trust === "document_backed" ? <Badge tone={CORROBORATION_LABEL[corr(f)].tone}>{CORROBORATION_LABEL[corr(f)].label}</Badge> : null}
                      {stillNeedsStrongerEvidence(f, corr(f)) ? <Badge tone="warn">quantified — stronger (third-party) evidence recommended</Badge> : null}
                      {mentionsExcludedExercise(f.claim) ? <Badge tone="danger">excluded exercise</Badge> : null}
                      <Badge tone={rs.tone}>{rs.label}{f.last_reviewed_at ? ` · ${f.last_reviewed_at.slice(0, 10)}` : ""}</Badge>
                    </div>
                    <p className="mt-0.5">{f.claim}</p>
                    <p className="text-xs text-zinc-500">provenance: <code>{f.source_ref}</code></p>
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
    </div>
  );
}
