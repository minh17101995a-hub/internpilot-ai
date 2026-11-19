"use client";
import { useActionState } from "react";
import { scanNow } from "./actions";
import { buttonClass, FormMessage } from "@/components/ui";
import type { ActionResult } from "@/app/(app)/profile/actions";

export function ScanNow() {
  const [state, action, pending] = useActionState<ActionResult | undefined, void>(async () => scanNow(), undefined);
  return (
    <form action={() => action()} className="flex flex-col items-start gap-1">
      <button className={buttonClass} disabled={pending} type="submit">{pending ? "Queuing…" : "Scan now"}</button>
      <FormMessage state={state} />
    </form>
  );
}
