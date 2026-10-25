import Link from "next/link";
import type { ReactNode } from "react";

export function Card({ title, children, className = "" }: { title?: string; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-lg border border-zinc-200 bg-white p-4 shadow-sm dark:border-zinc-800 dark:bg-zinc-900 ${className}`}>
      {title ? <h2 className="mb-3 text-base font-semibold">{title}</h2> : null}
      {children}
    </section>
  );
}

export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "ok" | "warn" | "danger" }) {
  const tones = {
    neutral: "bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-200",
    ok: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-200",
    warn: "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-200",
    danger: "bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-200",
  } as const;
  return <span className={`inline-block rounded px-2 py-0.5 text-xs font-medium ${tones[tone]}`}>{children}</span>;
}

/** Honest placeholder for screens that belong to a later phase (never a fake functional card). */
export function Placeholder({ title, phase, description }: { title: string; phase: string; description: string }) {
  return (
    <Card title={title}>
      <p className="text-sm text-zinc-600 dark:text-zinc-300">
        <Badge tone="warn">Not built yet</Badge> <span className="ml-2">Arrives in {phase}.</span>
      </p>
      <p className="mt-2 text-sm text-zinc-600 dark:text-zinc-300">{description}</p>
      <p className="mt-2 text-xs text-zinc-500">
        See <Link className="underline" href="/settings">Settings</Link> for the current phase and submission mode.
      </p>
    </Card>
  );
}

export const inputClass = "w-full rounded border border-zinc-300 bg-white px-2 py-1.5 text-sm dark:border-zinc-700 dark:bg-zinc-950";
export const buttonClass = "rounded bg-zinc-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-zinc-700 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900";
export const subtleButtonClass = "rounded border border-zinc-300 px-2 py-1 text-xs hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800";

export function FormMessage({ state }: { state: { ok: boolean; message?: string; fieldErrors?: Record<string, string[]> } | undefined }) {
  if (!state) return null;
  return (
    <div className={`mt-2 rounded px-2 py-1 text-sm ${state.ok ? "bg-emerald-50 text-emerald-800 dark:bg-emerald-900/30 dark:text-emerald-200" : "bg-red-50 text-red-800 dark:bg-red-900/30 dark:text-red-200"}`} role="status">
      {state.message}
      {!state.ok && state.fieldErrors ? (
        <ul className="mt-1 list-disc pl-5 text-xs">
          {Object.entries(state.fieldErrors).map(([k, v]) => (
            <li key={k}>
              {k}: {v.join("; ")}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
