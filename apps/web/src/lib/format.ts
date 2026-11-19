export const SGT = "Asia/Singapore";

/** Render a UTC timestamp in Singapore time (all storage is UTC; display is SGT). */
export function sgt(iso: string | null | undefined, opts: Intl.DateTimeFormatOptions = { dateStyle: "medium", timeStyle: "short" }): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat("en-SG", { ...opts, timeZone: SGT }).format(d) + " SGT";
}

/**
 * Deterministic relative age. `now` is required (epoch ms) so this never reads the clock itself: callers take
 * one `Date.now()` after the request boundary (requireOwner → connection()) and pass it to every row.
 */
export function relativeAge(iso: string | null | undefined, now: number): string {
  if (!iso) return "never";
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return "—";
  const ms = now - t;
  const h = Math.floor(ms / 3_600_000);
  if (h < 1) return `${Math.max(0, Math.floor(ms / 60_000))} min ago`;
  if (h < 48) return `${h} h ago`;
  return `${Math.floor(h / 24)} d ago`;
}
