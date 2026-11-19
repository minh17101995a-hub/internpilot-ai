"use client";
import { useActionState } from "react";
import { saveEligibilityChecklist, type ActionResult } from "./actions";
import { buttonClass, FormMessage, inputClass } from "@/components/ui";
import { ELIGIBILITY_ITEMS } from "@/lib/validation/profile";
import { EVIDENCE_GUIDANCE, itemState, ruleDefaults, type StoredItem } from "@/lib/profile/evidence";

type Item = StoredItem & { status?: string; evidence_type?: string; source?: string; document_id?: string; confirmed_on?: string; note?: string };
type Props = {
  checklist: Record<string, Item>;
  savedOn: string | null;
  hard: { work_auth_status: string; school_eligibility_status: string; availability_start: string; availability_end: string };
  documents: Array<{ id: string; label: string }>;
};

/**
 * E1–E11 privacy-conscious checklist. Every item defaults to needs_review; owner_confirmed requires an evidence type and
 * a date. Document numbers are never collected — only the type of evidence, a source reference and the linked upload.
 * P3-C: each item shows its evidence state (never "confirmed" unless owner-confirmed with a referenced document or
 * official source) and what it could help clarify — and what it cannot establish. Nothing is verified automatically.
 */
export function EligibilityChecklistForm({ checklist, savedOn, hard, documents }: Props) {
  const [state, action, pending] = useActionState<ActionResult | undefined, FormData>(saveEligibilityChecklist, undefined);
  return (
    <form action={action} className="grid gap-3 text-sm">
      <p className="text-xs text-zinc-500">{savedOn ? `Last saved ${savedOn}.` : "Not yet saved — every item is needs_review."} Nothing here is inferred from enrolment, nationality, location or past employment.</p>
      <p className="text-xs text-zinc-500">{EVIDENCE_GUIDANCE.disclaimer}</p>
      <div className="grid gap-2">
        {ELIGIBILITY_ITEMS.map(([id, label]) => {
          const v = checklist[id] ?? {};
          const state = itemState(v);
          const help = EVIDENCE_GUIDANCE.items[id];
          const rule = ruleDefaults(v);
          return (
            <fieldset key={id} className="rounded border border-zinc-200 p-2 dark:border-zinc-800">
              <legend className="px-1 text-xs font-medium">{id} · {label}</legend>
              <p className="mb-1 text-xs text-zinc-500" data-testid={`${id}-state`}>Evidence state: {EVIDENCE_GUIDANCE.state_labels[state]}</p>
              {help ? (
                <p className="mb-1 text-xs text-zinc-500" data-testid={`${id}-guidance`}>
                  Could help clarify ({help.gates.join(", ")}): {help.clarifies} <span className="italic">Cannot establish: {help.cannot}</span>
                </p>
              ) : null}
              <div className="grid gap-2 md:grid-cols-[1fr_1fr_1fr_1fr]">
                <label className="text-xs">Status
                  <select className={inputClass} name={`${id}.status`} defaultValue={v.status ?? "needs_review"}>
                    <option value="needs_review">needs_review</option><option value="owner_confirmed">owner_confirmed (reviewed by you)</option><option value="not_applicable">not_applicable</option>
                  </select>
                </label>
                <label className="text-xs">Evidence type
                  <select className={inputClass} name={`${id}.evidence_type`} defaultValue={v.evidence_type ?? "none"}>
                    <option value="none">none</option><option value="owner_attestation">owner attestation</option><option value="document">document (linked upload or reference)</option><option value="official_source">official source (URL)</option>
                  </select>
                </label>
                <label className="text-xs">Confirmed on<input className={inputClass} name={`${id}.confirmed_on`} type="date" defaultValue={v.confirmed_on ?? ""} /></label>
                <label className="text-xs">Linked document
                  <select className={inputClass} name={`${id}.document_id`} defaultValue={v.document_id ?? ""}>
                    <option value="">—</option>
                    {documents.map((d) => <option key={d.id} value={d.id}>{d.label}</option>)}
                  </select>
                </label>
                <label className="text-xs md:col-span-2">Source (URL / reference, no personal identifiers)<input className={inputClass} name={`${id}.source`} maxLength={200} defaultValue={v.source ?? ""} /></label>
                <label className="text-xs md:col-span-2">Note<input className={inputClass} name={`${id}.note`} maxLength={300} defaultValue={v.note ?? ""} /></label>
                {id === "E4" ? (
                  <>
                    <label className="text-xs">Academic rule unit (as the official source states it)
                      <select className={inputClass} name="E4.rule_source_unit" defaultValue={rule.unit}><option value="">—</option><option value="weeks">weeks</option><option value="months">months</option></select>
                    </label>
                    <label className="text-xs">Rule minimum<input className={inputClass} name="E4.rule_source_min" type="number" step="0.5" min="0" defaultValue={rule.min} /></label>
                    <label className="text-xs">Rule maximum<input className={inputClass} name="E4.rule_source_max" type="number" step="0.5" min="0" defaultValue={rule.max} /></label>
                    <label className="text-xs">Rule wording (optional quote, ≤ 200)<input className={inputClass} name="E4.rule_wording" maxLength={200} defaultValue={String(v.rule_wording ?? "")} /></label>
                  </>
                ) : null}
                {id === "E5" ? (
                  <label className="text-xs">Hours per week (optional, owner-reported)<input className={inputClass} name="E5.hours_per_week" type="number" min="1" max="60" defaultValue={v.hours_per_week === undefined ? "" : String(v.hours_per_week)} /></label>
                ) : null}
                {id === "E8" ? (
                  <>
                    <label className="text-xs">Expected graduation (YYYY-MM)<input className={inputClass} name="E8.expected_graduation" pattern="20[0-9]{2}-(0[1-9]|1[0-2])" placeholder="2027-07" defaultValue={String(v.expected_graduation ?? "")} /></label>
                    <label className="text-xs">Graduation provenance
                      <select className={inputClass} name="E8.graduation_provenance" defaultValue={String(v.graduation_provenance ?? "")}>
                        <option value="">—</option><option value="anticipated">anticipated (not university-confirmed)</option><option value="university_confirmed">university-confirmed (referenced document / official source)</option>
                      </select>
                    </label>
                  </>
                ) : null}
              </div>
            </fieldset>
          );
        })}
      </div>
      <fieldset className="rounded border border-zinc-300 p-2 dark:border-zinc-700">
        <legend className="px-1 text-xs font-medium">Hard statuses (audited via set_profile_eligibility)</legend>
        <div className="grid gap-2 md:grid-cols-2">
          <label className="text-xs">Work authorisation<select className={inputClass} name="work_auth_status" defaultValue={hard.work_auth_status}><option value="unknown">unknown</option><option value="needs_review">needs_review</option><option value="owner_confirmed">owner_confirmed</option></select></label>
          <label className="text-xs">School eligibility<select className={inputClass} name="school_eligibility_status" defaultValue={hard.school_eligibility_status}><option value="unknown">unknown</option><option value="needs_review">needs_review</option><option value="owner_confirmed">owner_confirmed</option></select></label>
          <label className="text-xs">Availability start<input className={inputClass} name="availability_start" type="date" defaultValue={hard.availability_start} /></label>
          <label className="text-xs">Availability end<input className={inputClass} name="availability_end" type="date" defaultValue={hard.availability_end} /></label>
          <label className="flex items-start gap-2 text-xs md:col-span-2"><input name="attestation" type="checkbox" className="mt-1" /> <span>I confirm the statuses marked owner_confirmed are true to my knowledge, based on the evidence listed above (required when confirming).</span></label>
          <label className="text-xs md:col-span-2">Attestation statement (10+ characters when confirming)<textarea className={inputClass} name="attestation_text" rows={2} maxLength={1000} /></label>
        </div>
      </fieldset>
      <div><button className={buttonClass} disabled={pending}>{pending ? "Saving…" : "Save checklist and statuses"}</button></div>
      <FormMessage state={state} />
    </form>
  );
}
