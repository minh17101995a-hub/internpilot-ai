"use client";
import { useActionState } from "react";
import { addFact, setFactVerified, type ActionResult } from "./actions";
import { Badge, buttonClass, FormMessage, inputClass, subtleButtonClass } from "@/components/ui";
import type { EvidenceFactRow } from "@/lib/db/types";
import { FACT_CATEGORIES } from "@/lib/validation/profile";

export function FactsEditor({ facts, hasProfile }: { facts: EvidenceFactRow[]; hasProfile: boolean }) {
  const [state, action, pending] = useActionState<ActionResult | undefined, FormData>(addFact, undefined);
  return (
    <div className="grid gap-4 md:grid-cols-[1fr_2fr]">
      <form action={action} className="grid gap-2 text-sm">
        <label>Category<select className={inputClass} name="category" defaultValue="experience">{FACT_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}</select></label>
        <label>Claim (exact, as evidenced)<textarea className={inputClass} name="claim" rows={3} required minLength={3} maxLength={600} /></label>
        <label>Source reference<input className={inputClass} name="source_ref" placeholder="cv:experience:2 | transcript:2025 | portfolio:url | owner:statement" required /></label>
        <div><button className={buttonClass} disabled={pending || !hasProfile}>{pending ? "Adding…" : "Add fact (unverified)"}</button></div>
        {!hasProfile ? <p className="text-xs text-amber-700">Save a career brief first.</p> : null}
        <FormMessage state={state} />
      </form>
      <ul className="divide-y divide-zinc-100 text-sm dark:divide-zinc-800">
        {facts.length === 0 ? <li className="py-1 text-zinc-500">No facts yet.</li> : null}
        {facts.map((f) => (
          <li key={f.id} className="flex items-start justify-between gap-2 py-2">
            <div>
              <div className="text-xs text-zinc-500">{f.category} · <code>{f.source_ref}</code></div>
              <div>{f.claim}</div>
            </div>
            <form action={setFactVerified} className="flex shrink-0 items-center gap-2">
              <input type="hidden" name="fact_id" value={f.id} />
              <input type="hidden" name="verified" value={f.verified_by_owner ? "false" : "true"} />
              <Badge tone={f.verified_by_owner ? "ok" : "warn"}>{f.verified_by_owner ? "verified" : "unverified"}</Badge>
              <button className={subtleButtonClass}>{f.verified_by_owner ? "Unverify" : "Verify"}</button>
            </form>
          </li>
        ))}
      </ul>
    </div>
  );
}
