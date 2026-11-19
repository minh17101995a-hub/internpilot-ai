"use client";
import { useActionState, useState } from "react";
import { reviewFact, type ActionResult } from "../actions";
import { buttonClass, FormMessage, inputClass, subtleButtonClass } from "@/components/ui";
import { documentCompatibility, expectedCorroboration } from "@/lib/profile/review";

type Props = { fact: { id: string; claim: string; verified: boolean; excluded: boolean; category: string }; documentId: string; sources: Array<{ id: string; label: string; kind: string }>; suggestedExcerpt?: string };

/** One decision per submit. Accept goes through verify_fact (+ link_fact_document); the others never verify. */
export function ReviewForm({ fact, documentId, sources, suggestedExcerpt }: Props) {
  const [state, action, pending] = useActionState<ActionResult | undefined, FormData>(reviewFact, undefined);
  const [decision, setDecision] = useState<string>(fact.verified ? "unverify" : "accept");
  const [docId, setDocId] = useState<string>(sources.some((s) => s.id === documentId) ? documentId : "");
  const [excerpt, setExcerpt] = useState<string>(suggestedExcerpt ?? "");
  const [conf, setConf] = useState({ value_confirmed: false, period_confirmed: false, scope_confirmed: false });
  const kind = sources.find((s) => s.id === docId)?.kind ?? "";
  const ceiling = kind ? documentCompatibility(fact.category, fact.claim, kind) : null;
  const preview = kind ? expectedCorroboration(fact, kind, { excerpt, ...conf }) : null;
  if (fact.excluded) return <p className="text-xs text-zinc-500">Excluded exercise (Exercise A / Exercise B / Exercise C): no review action is offered; the fact stays unverified.</p>;
  return (
    <form action={action} className="grid gap-1 text-xs">
      <input type="hidden" name="fact_id" value={fact.id} />
      <label>Decision
        <select className={inputClass} name="decision" value={decision} onChange={(e) => setDecision(e.target.value)}>
          {fact.verified ? <option value="unverify">Unverify (return to unverified)</option> : (
            <>
              <option value="accept">Accept — verify with document link</option>
              <option value="edit">Edit wording (stays unverified)</option>
              <option value="reject">Reject (stays unverified, marked)</option>
              <option value="leave_unverified">Leave unverified (explicit)</option>
            </>
          )}
        </select>
      </label>
      {decision === "accept" ? (
        <label>Evidence document
          <select className={inputClass} name="document_id" value={docId} onChange={(e) => setDocId(e.target.value)}>
            <option value="">— none (owner attestation only → owner_attested) —</option>
            {sources.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
          </select>
        </label>
      ) : null}
      {decision === "accept" && docId ? (
        <fieldset className="grid gap-1 rounded border border-zinc-200 p-2 dark:border-zinc-800">
          <legend className="px-1">Claim ↔ document review (required with a document)</legend>
          <label>Excerpt that states this claim (quote 20–2000 characters)<textarea className={inputClass} name="excerpt" rows={3} maxLength={2000} value={excerpt} onChange={(e) => setExcerpt(e.target.value)} /></label>
          <label>Where in the document (optional, e.g. p.1 ¶2)<input className={inputClass} name="location" maxLength={120} /></label>
          {ceiling === "independent" ? (
            <>
              <label className="flex items-start gap-2"><input type="checkbox" name="value_confirmed" className="mt-0.5" checked={conf.value_confirmed} onChange={(e) => setConf({ ...conf, value_confirmed: e.target.checked })} /> <span>The excerpt states the same value / figure as the claim</span></label>
              <label className="flex items-start gap-2"><input type="checkbox" name="period_confirmed" className="mt-0.5" checked={conf.period_confirmed} onChange={(e) => setConf({ ...conf, period_confirmed: e.target.checked })} /> <span>The excerpt covers the same period / timeframe</span></label>
              <label className="flex items-start gap-2"><input type="checkbox" name="scope_confirmed" className="mt-0.5" checked={conf.scope_confirmed} onChange={(e) => setConf({ ...conf, scope_confirmed: e.target.checked })} /> <span>The excerpt refers to the same scope (role, team, product, metric) as the claim</span></label>
            </>
          ) : null}
          <p className="text-zinc-500">
            {preview?.result === null ? <span className="text-amber-700">Will be refused: {preview.reason}.</span>
              : preview?.result === "independent" ? "Will be recorded as independently corroborated (reviewed excerpt confirms value, period and scope)."
              : preview?.result === "partial" ? `Will be recorded as partial — ${preview.reason}; the stronger-evidence warning stays.`
              : preview?.result === "cv_match" ? "Will be recorded as CV match — the CV states it; not independent corroboration."
              : preview?.result === "supporting_document" ? "Will be recorded as supporting document (owner-produced); not independent." : null}
          </p>
        </fieldset>
      ) : null}
      {decision === "accept" ? <p className="text-zinc-500">No document → <em>owner-attested</em>. Master CV → <em>CV match</em> only. A third-party document becomes <em>independently corroborated</em> only after you quote the excerpt and confirm value, period and scope — and the excerpt must contain the claim&apos;s figure and year. Only documents whose kind is relevant to this claim are listed.</p> : null}
      {decision === "edit" ? <label>Corrected claim<textarea className={inputClass} name="claim" rows={2} defaultValue={fact.claim} maxLength={1000} /></label> : null}
      {decision !== "accept" && decision !== "unverify" ? <label>Note (optional)<input className={inputClass} name="note" maxLength={120} /></label> : null}
      <div><button className={decision === "accept" ? buttonClass : subtleButtonClass} disabled={pending}>{pending ? "Saving…" : "Save decision"}</button></div>
      <FormMessage state={state} />
    </form>
  );
}
