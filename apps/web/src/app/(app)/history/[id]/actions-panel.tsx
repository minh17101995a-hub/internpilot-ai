"use client";
import { useActionState } from "react";
import { linkOpportunityAction, recordSubmissionAction, setNotSubmittedAction, setProgressAction } from "../actions";
import type { ActionResult } from "../../profile/actions";
import { Card, buttonClass, FormMessage, inputClass, subtleButtonClass } from "@/components/ui";
import type { PriorOpportunityRow } from "@/lib/db/types";
import { PROGRESS_STATES } from "@/lib/validation/history";

type Doc = { id: string; label: string };

export function OpportunityActions({ row, cvDocs, receipts }: { row: PriorOpportunityRow; cvDocs: Doc[]; receipts: Doc[] }) {
  const [linkState, linkAction, linkPending] = useActionState<ActionResult | undefined, FormData>(linkOpportunityAction, undefined);
  const [subState, subAction, subPending] = useActionState<ActionResult | undefined, FormData>(recordSubmissionAction, undefined);
  const [progState, progAction, progPending] = useActionState<ActionResult | undefined, FormData>(setProgressAction, undefined);
  const [nsState, nsAction, nsPending] = useActionState<ActionResult | undefined, FormData>(setNotSubmittedAction, undefined);
  const submitted = row.submission_state === "submitted";
  return (
    <div className="grid gap-4">
      <Card title="1. Link the requisition and the CV you used">
        <form action={linkAction} className="grid gap-2 text-sm">
          <input type="hidden" name="id" value={row.id} />
          <label>Original posting URL (https)<input className={inputClass} name="posting_url" type="url" placeholder="https://…" defaultValue={row.posting_url ?? ""} /></label>
          <div className="grid grid-cols-2 gap-2">
            <label>ATS requisition id<input className={inputClass} name="ats_requisition_id" defaultValue={row.ats_requisition_id ?? ""} /></label>
            <label>Canonical key<input className={inputClass} name="canonical_key" placeholder="greenhouse:token:id" defaultValue={row.canonical_key ?? ""} /></label>
          </div>
          <label>Link an existing discovered job (uuid, optional)<input className={inputClass} name="job_id" placeholder="job id from /jobs" /></label>
          <label>CV file actually used
            <select className={inputClass} name="cv_document_id" defaultValue="">
              <option value="">— none / keep current —</option>
              {cvDocs.map((d) => <option key={d.id} value={d.id}>{d.label}</option>)}
            </select>
          </label>
          <p className="text-xs text-zinc-500">Upload CVs on the Profile page first (kinds: Master CV, Prior tailored CV). Links are additive and audited; a second row with the same canonical key is refused.</p>
          <div><button className={buttonClass} disabled={linkPending}>{linkPending ? "Linking…" : "Link"}</button></div>
          <FormMessage state={linkState} />
        </form>
      </Card>
      <Card title="2. Record the actual submission (evidence required)">
        {submitted ? (
          <p className="text-sm">Recorded as submitted on {row.submitted_on} ({row.evidence_class === "T1" ? "receipt document" : "owner attestation"}). Submission evidence is immutable.</p>
        ) : (
          <form action={subAction} className="grid gap-2 text-sm">
            <input type="hidden" name="id" value={row.id} />
            <label>Submitted on<input className={inputClass} name="submitted_on" type="date" required /></label>
            <label>Receipt document (portal confirmation, e-mail screenshot)
              <select className={inputClass} name="evidence_document_id" defaultValue="">
                <option value="">— none, I will attest instead —</option>
                {receipts.map((d) => <option key={d.id} value={d.id}>{d.label}</option>)}
              </select>
            </label>
            <label className="flex items-start gap-2"><input name="attest" type="checkbox" className="mt-1" /> <span>Without a receipt: I confirm I submitted this application on the date above (dated attestation, recorded in the audit log).</span></label>
            <label>Attestation statement (10+ characters)<textarea className={inputClass} name="attestation_text" rows={2} placeholder="e.g. Submitted via the company portal on … with the tailored CV; confirmation e-mail received." /></label>
            <p className="text-xs text-zinc-500">A drafted CV is not evidence. Only this step makes the row count as a confirmed application.</p>
            <div><button className={buttonClass} disabled={subPending}>{subPending ? "Recording…" : "Record submission"}</button></div>
            <FormMessage state={subState} />
          </form>
        )}
      </Card>
      <Card title="3. Progress after submission">
        <form action={progAction} className="grid gap-2 text-sm">
          <input type="hidden" name="id" value={row.id} />
          <div className="grid grid-cols-2 gap-2">
            <label>State<select className={inputClass} name="state" defaultValue="acknowledged" disabled={!submitted}>{PROGRESS_STATES.map((p) => <option key={p} value={p}>{p}</option>)}</select></label>
            <label>On<input className={inputClass} name="occurred_on" type="date" disabled={!submitted} /></label>
          </div>
          <label>Note<input className={inputClass} name="note" maxLength={500} disabled={!submitted} /></label>
          {!submitted ? <p className="text-xs text-zinc-500">Progress can only be recorded after a confirmed submission.</p> : null}
          <div><button className={subtleButtonClass} disabled={progPending || !submitted}>{progPending ? "Saving…" : "Set progress"}</button></div>
          <FormMessage state={progState} />
        </form>
      </Card>
      {!submitted ? (
        <Card title="4. Or: mark as not submitted">
          <form action={nsAction} className="grid gap-2 text-sm">
            <input type="hidden" name="id" value={row.id} />
            <label>Note (optional)<input className={inputClass} name="note" maxLength={500} placeholder="e.g. drafted a CV but never applied" /></label>
            <div><button className={subtleButtonClass} disabled={nsPending || row.submission_state === "not_submitted"}>{nsPending ? "Saving…" : "Mark not submitted"}</button></div>
            <FormMessage state={nsState} />
          </form>
        </Card>
      ) : null}
    </div>
  );
}
