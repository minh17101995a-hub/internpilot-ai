"use client";
import { useActionState } from "react";
import { saveCareerBrief, type ActionResult } from "./actions";
import { buttonClass, FormMessage, inputClass } from "@/components/ui";

const str = (v: unknown) => (Array.isArray(v) ? v.join("\n") : typeof v === "string" || typeof v === "number" ? String(v) : "");

export function CareerBriefForm({ initial }: { initial: Record<string, unknown> }) {
  const [state, action, pending] = useActionState<ActionResult | undefined, FormData>(saveCareerBrief, undefined);
  return (
    <form action={action} className="grid gap-2 text-sm">
      <label>Target market<input className={inputClass} name="target_market" defaultValue={str(initial.target_market) || "Singapore"} /></label>
      <div className="grid grid-cols-2 gap-2">
        <label>Target start (YYYY-MM)<input className={inputClass} name="target_start" placeholder="2027-01" defaultValue={str(initial.target_start)} /></label>
        <label>Duration (months)<input className={inputClass} name="target_duration_months" type="number" min={1} max={24} defaultValue={str(initial.target_duration_months)} /></label>
      </div>
      <label>Career tracks (one per line)<textarea className={inputClass} name="tracks" rows={3} defaultValue={str(initial.tracks)} /></label>
      <label>Excluded tracks<textarea className={inputClass} name="excluded_tracks" rows={2} defaultValue={str(initial.excluded_tracks)} /></label>
      <label>Preferred companies<textarea className={inputClass} name="preferred_companies" rows={2} defaultValue={str(initial.preferred_companies)} /></label>
      <label>Excluded companies<textarea className={inputClass} name="excluded_companies" rows={2} defaultValue={str(initial.excluded_companies)} /></label>
      <label>Notes<textarea className={inputClass} name="notes" rows={2} defaultValue={str(initial.notes)} /></label>
      <div><button className={buttonClass} disabled={pending}>{pending ? "Saving…" : "Save as new version"}</button></div>
      <FormMessage state={state} />
    </form>
  );
}
