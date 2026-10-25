"use client";
import { useActionState } from "react";
import { addSource } from "./actions";
import { buttonClass, FormMessage, inputClass } from "@/components/ui";
import type { ActionResult } from "@/app/(app)/profile/actions";

export function AddSourceForm() {
  const [state, action, pending] = useActionState<ActionResult | undefined, FormData>(addSource, undefined);
  return (
    <form action={action} className="grid gap-2 text-sm">
      <label>Provider<select className={inputClass} name="provider" defaultValue="fixture"><option value="fixture">fixture (synthetic, offline)</option><option value="greenhouse">greenhouse (public board GET)</option><option value="lever">lever (public postings GET)</option></select></label>
      <label>Board token / site name<input className={inputClass} name="site_token" placeholder="e.g. synthetic-board, examplecorp" required /></label>
      <label>Company display name (optional)<input className={inputClass} name="company_name" maxLength={120} /></label>
      <label>Lever region<select className={inputClass} name="region" defaultValue="us"><option value="us">global (api.lever.co)</option><option value="eu">EU (api.eu.lever.co)</option></select></label>
      <label className="flex items-center gap-2"><input type="checkbox" name="enabled" /> Enabled for scans</label>
      <div><button className={buttonClass} disabled={pending}>{pending ? "Saving…" : "Save source"}</button></div>
      <FormMessage state={state} />
    </form>
  );
}
