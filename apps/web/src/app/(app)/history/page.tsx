import Link from "next/link";
import { requireOwner } from "@/lib/auth/require-owner";
import { countConfirmedApplications, listOpportunities } from "@/lib/db/history";
import { groupCounts, nearDuplicates } from "@/lib/history/match";
import { parseHistoryQuery } from "@/lib/validation/history";
import { Badge, Card, inputClass, subtleButtonClass } from "@/components/ui";

export const instant = false;

const stageTone = { researched: "neutral", cv_drafted: "warn" } as const;
const subTone = { unknown: "warn", not_submitted: "neutral", submitted: "ok" } as const;
const progTone = (p: string) => (p === "offer" ? "ok" : p === "rejected" || p === "withdrawn" || p === "closed" ? "neutral" : p === "none" ? "neutral" : "warn") as "ok" | "neutral" | "warn";

export default async function HistoryPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const ctx = await requireOwner();
  const q = parseHistoryQuery(await searchParams);
  const [rows, all, confirmed] = await Promise.all([listOpportunities(ctx, q), listOpportunities(ctx), countConfirmedApplications(ctx)]);
  const dupes = nearDuplicates(all);
  const dupeIds = new Set(dupes.flatMap((d) => [d.a.id, d.b.id]));
  const groups = groupCounts(all).filter((g) => g.employers.length > 1 || g.total > 1);
  const counts = {
    stage: { researched: all.filter((r) => r.research_stage === "researched").length, cv_drafted: all.filter((r) => r.research_stage === "cv_drafted").length },
    sub: { unknown: all.filter((r) => r.submission_state === "unknown").length, not_submitted: all.filter((r) => r.submission_state === "not_submitted").length, submitted: all.filter((r) => r.submission_state === "submitted").length },
  };
  return (
    <div className="grid gap-4">
      <div className="grid gap-4 md:grid-cols-3">
        <Card title="Three independent states">
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
            <dt className="text-zinc-500">research</dt><dd>{counts.stage.cv_drafted} CV drafted · {counts.stage.researched} researched</dd>
            <dt className="text-zinc-500">submission</dt><dd>{counts.sub.submitted} submitted · {counts.sub.not_submitted} not submitted · {counts.sub.unknown} unknown</dd>
            <dt className="text-zinc-500">applications</dt><dd><strong>{confirmed}</strong> confirmed (only <code>submission_state=submitted</code> counts)</dd>
          </dl>
          <p className="mt-2 text-xs text-zinc-500">A drafted CV is never an application. &quot;Unknown&quot; means unresolved, not &quot;not applied&quot;.</p>
        </Card>
        <Card title="Possible duplicates (owner review)">
          {dupes.length === 0 ? <p className="text-sm text-zinc-500">None detected.</p> : (
            <ul className="text-sm">
              {dupes.map((d) => (
                <li key={d.a.id + d.b.id} className="py-1">
                  <span className="font-medium">{d.a.employer}</span>: <Link className="underline" href={`/history/${d.a.id}`}>{d.a.source_ref}</Link> “{d.a.role_title}” vs <Link className="underline" href={`/history/${d.b.id}`}>{d.b.source_ref}</Link> “{d.b.role_title}” <span className="text-xs text-zinc-500">(title overlap {Math.round(d.jaccard * 100)}%)</span>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-2 text-xs text-zinc-500">Never merged automatically. Link both rows to the same requisition only if they are one posting; the database refuses a second row with the same canonical key.</p>
        </Card>
        <Card title="Employer groups (cap review)">
          <ul className="text-sm">
            {groups.map((g) => (
              <li key={g.group} className="py-0.5"><span className="font-medium">{g.group}</span> — {g.employers.join(" / ")}: {g.total} rows, {g.submitted} confirmed submissions</li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-zinc-500">TikTok and ByteDance are one group for cap counting (e.g. a two-application limit); counts use confirmed submissions only.</p>
        </Card>
      </div>
      <Card title={`Historical opportunities (${rows.length}${rows.length !== all.length ? ` of ${all.length}` : ""})`}>
        <form method="get" className="mb-3 grid gap-2 text-sm md:grid-cols-[2fr_1fr_1fr_1fr_auto]">
          <input className={inputClass} name="q" placeholder="employer, role or APP-id" defaultValue={q.q ?? ""} />
          <select className={inputClass} name="research_stage" defaultValue={q.research_stage ?? ""}><option value="">any research stage</option><option value="cv_drafted">cv_drafted</option><option value="researched">researched</option></select>
          <select className={inputClass} name="submission_state" defaultValue={q.submission_state ?? ""}><option value="">any submission</option><option value="unknown">unknown</option><option value="not_submitted">not_submitted</option><option value="submitted">submitted</option></select>
          <select className={inputClass} name="progress_state" defaultValue={q.progress_state ?? ""}><option value="">any progress</option>{["none", "acknowledged", "assessment", "interview", "offer", "rejected", "withdrawn", "closed"].map((p) => <option key={p} value={p}>{p}</option>)}</select>
          <div className="flex gap-2"><button className={subtleButtonClass} type="submit">Apply</button><Link className={subtleButtonClass} href="/history">Reset</Link></div>
        </form>
        <table className="w-full text-left text-sm">
          <thead><tr className="text-xs text-zinc-500"><th className="py-1">Ref</th><th>Employer</th><th>Role</th><th>Research</th><th>Submission</th><th>Progress</th><th>Identity</th><th>CV</th><th>Flags</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className="border-t border-zinc-100 align-top dark:border-zinc-800">
                <td className="py-1"><Link className="underline" href={`/history/${r.id}`}>{r.source_ref ?? r.id.slice(0, 8)}</Link></td>
                <td>{r.employer}</td>
                <td>{r.role_title}</td>
                <td><Badge tone={stageTone[r.research_stage]}>{r.research_stage}</Badge></td>
                <td><Badge tone={subTone[r.submission_state]}>{r.submission_state}</Badge>{r.submitted_on ? <span className="ml-1 text-xs text-zinc-500">{r.submitted_on} · {r.evidence_class}</span> : null}</td>
                <td><Badge tone={progTone(r.progress_state)}>{r.progress_state}</Badge></td>
                <td className="text-xs">{r.canonical_key ? <code>{r.canonical_key}</code> : r.posting_url ? "url" : <span className="text-zinc-500">none</span>}{r.job_id ? <span> · <Link className="underline" href={`/jobs/${r.job_id}`}>job</Link></span> : null}</td>
                <td className="text-xs">{r.cv_document_id ? <Badge tone="ok">file linked</Badge> : r.cv_version_ref ? <span className="text-zinc-500">{r.cv_version_ref} (ref only)</span> : "—"}</td>
                <td className="text-xs">{dupeIds.has(r.id) ? <Badge tone="warn">possible duplicate</Badge> : null} {!r.location_verified ? <span className="text-zinc-500">location unverified</span> : null}</td>
              </tr>
            ))}
            {rows.length === 0 ? <tr><td className="py-2 text-zinc-500" colSpan={9}>No rows match.</td></tr> : null}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
