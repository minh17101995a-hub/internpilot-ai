"use client";
import { useActionState } from "react";
import { saveEligibility, type ActionResult } from "./actions";
import { buttonClass, FormMessage, inputClass } from "@/components/ui";

const OPTIONS = [["unknown", "Unknown (default)"], ["needs_review", "Needs review"], ["owner_confirmed", "Confirmed by me"]] as const;

export function EligibilityForm({ initial }: { initial: { work_auth_status: string; school_eligibility_status: string; availability_start: string; availability_end: string } }) {
  const [state, action, pending] = useActionState<ActionResult | undefined, FormData>(saveEligibility, undefined);
  return (
    <form action={action} className="grid gap-2 text-sm">
      <label>Right to work in Singapore for this internship
        <select className={inputClass} name="work_auth_status" defaultValue={initial.work_auth_status}>{OPTIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
      </label>
      <label>Programme permits this internship (dates, credit, hours)
        <select className={inputClass} name="school_eligibility_status" defaultValue={initial.school_eligibility_status}>{OPTIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
      </label>
      <div className="grid grid-cols-2 gap-2">
        <label>Available from<input className={inputClass} name="availability_start" type="date" defaultValue={initial.availability_start} /></label>
        <label>Available until<input className={inputClass} name="availability_end" type="date" defaultValue={initial.availability_end} /></label>
      </div>
      <label className="flex items-start gap-2"><input name="attestation" type="checkbox" className="mt-1" /> <span>I confirm the statuses marked &quot;Confirmed by me&quot; are true to my knowledge and based on documents I hold. This is recorded in the audit log.</span></label>
      <label>Attestation statement (required when confirming)<textarea className={inputClass} name="attestation_text" rows={2} placeholder="e.g. Student pass permits internship per programme office email of …" /></label>
      <div><button className={buttonClass} disabled={pending}>{pending ? "Saving…" : "Record eligibility"}</button></div>
      <FormMessage state={state} />
    </form>
  );
}
