/** Pure, deterministic claim ↔ excerpt matching (token overlap). Shared by the server and the unit tests. */
export type ExcerptMatch = { excerpt: string; score: number; shared: string[] };

const STOP = new Set(["the", "and", "of", "at", "in", "to", "for", "a", "an", "with", "on", "by", "as", "is", "was", "from", "or", "that", "this", "—", "-", "&"]);

export function tokens(s: string): string[] {
  return s
    .toLowerCase()
    .replace(/\[(professional|academic|learning|academic_exposure|unknown)\]/g, " ")
    .replace(/[^a-z0-9+%$.,/ -]/g, " ")
    .split(/[\s,;:()]+/)
    .map((t) => t.replace(/^[.\-/]+|[.\-/]+$/g, ""))
    .filter((t) => t.length > 1 && !STOP.has(t));
}

/** Lines/sentences of a document; long lines are split at sentence ends so an excerpt stays readable. */
export function splitExcerpts(text: string): string[] {
  const out: string[] = [];
  for (const line of text.split(/\n+/)) {
    const l = line.trim();
    if (!l) continue;
    if (l.length <= 220) out.push(l);
    else for (const s of l.split(/(?<=[.!?])\s+(?=[A-Z0-9•·-])/)) if (s.trim()) out.push(s.trim());
  }
  return out;
}

/** Best excerpts for a claim: Jaccard-like overlap weighted towards numbers and longer tokens; deterministic order. */
export function matchClaim(claim: string, excerpts: string[], top = 3): ExcerptMatch[] {
  const ct = new Set(tokens(claim));
  if (ct.size === 0) return [];
  const scored: ExcerptMatch[] = [];
  for (const e of excerpts) {
    const et = new Set(tokens(e));
    const shared = [...ct].filter((t) => et.has(t));
    if (shared.length === 0) continue;
    const weight = shared.reduce((w, t) => w + (/\d/.test(t) ? 2 : t.length >= 6 ? 1.5 : 1), 0);
    const denom = [...ct].reduce((w, t) => w + (/\d/.test(t) ? 2 : t.length >= 6 ? 1.5 : 1), 0);
    scored.push({ excerpt: e, score: Math.round((weight / denom) * 100) / 100, shared: shared.sort() });
  }
  return scored.sort((a, b) => b.score - a.score || a.excerpt.localeCompare(b.excerpt)).slice(0, top);
}
