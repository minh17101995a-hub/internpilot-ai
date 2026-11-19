import { requireOwner } from "@/lib/auth/require-owner";
import { getLatestProfile, listDocuments, listFacts } from "@/lib/db/profile";
import Link from "next/link";
import { Badge, Card, subtleButtonClass } from "@/components/ui";
import { DOCUMENT_KIND_LABELS } from "@/lib/validation/profile";
import { CareerBriefForm } from "./career-brief-form";
import { EligibilityForm } from "./eligibility-form";
import { FactsEditor } from "./facts-editor";
import { CvUpload } from "./cv-upload";
import { EligibilityChecklistForm } from "./eligibility-checklist-form";
import { FactsOverview } from "./facts-overview";

export const instant = false;

export default async function ProfilePage() {
  const ctx = await requireOwner();
  const [profile, facts, documents] = await Promise.all([getLatestProfile(ctx), listFacts(ctx), listDocuments(ctx)]);
  const brief = (profile?.career_brief ?? {}) as Record<string, unknown>;
  const uploadedDocs = documents.filter((d) => d.status === "uploaded");
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title={`Career brief ${profile ? `(version ${profile.profile_version})` : "(no profile yet)"}`}>
        <p className="mb-2 text-xs text-zinc-500">Saving creates a new immutable profile version; earlier versions and their facts are preserved.</p>
        <CareerBriefForm initial={(profile?.career_brief ?? {}) as Record<string, unknown>} />
      </Card>
      <Card title="Eligibility (owner-confirmed facts only)">
        <p className="mb-2 text-xs text-zinc-500">Work authorisation and programme eligibility are never inferred. Confirming requires an explicit attestation, recorded in the audit log. Statuses: work authorisation <Badge tone={profile?.work_auth_status === "owner_confirmed" ? "ok" : "warn"}>{profile?.work_auth_status ?? "—"}</Badge> · school eligibility <Badge tone={profile?.school_eligibility_status === "owner_confirmed" ? "ok" : "warn"}>{profile?.school_eligibility_status ?? "—"}</Badge></p>
        {profile ? (
          <EligibilityForm initial={{ work_auth_status: profile.work_auth_status, school_eligibility_status: profile.school_eligibility_status, availability_start: profile.availability_start ?? "", availability_end: profile.availability_end ?? "" }} />
        ) : (
          <p className="text-sm">Save a career brief first.</p>
        )}
      </Card>
      <Card title="Original documents (private bucket)">
        <p className="mb-2 text-xs text-zinc-500">PDF or DOCX up to 10 MB (PNG/JPEG only as application receipts). Stored under an opaque key in a private bucket; downloads use 60-second signed links and are audited. Upload your <strong>master CV</strong> here, then open <Link className="underline" href="/profile/review">Evidence review</Link>.</p>
        <CvUpload />
        <ul className="mt-3 divide-y divide-zinc-100 text-sm dark:divide-zinc-800">
          {documents.map((d) => (
            <li key={d.id} className="flex items-center justify-between py-1">
              <span>{d.label ?? d.kind} <span className="text-xs text-zinc-500">{DOCUMENT_KIND_LABELS[d.kind as keyof typeof DOCUMENT_KIND_LABELS] ?? d.kind} · {d.content_type === "application/pdf" ? "PDF" : d.content_type.startsWith("image/") ? "image" : "DOCX"} · {d.size_bytes ? `${Math.round(d.size_bytes / 1024)} KB` : ""}</span></span>
              <span className="flex items-center gap-2">
                <Badge tone={d.status === "uploaded" ? "ok" : d.status === "pending" ? "warn" : "danger"}>{d.status}</Badge>
                {d.status === "uploaded" ? <a className="text-xs underline" href={`/api/profile/documents/${d.id}/download`}>download (60 s link)</a> : null}
              </span>
            </li>
          ))}
          {documents.length === 0 ? <li className="py-1 text-zinc-500">No documents uploaded.</li> : null}
        </ul>
      </Card>
      <Card title="Eligibility checklist E1–E11 (privacy-conscious)" className="lg:col-span-2">
        {profile ? (
          <EligibilityChecklistForm
            checklist={(brief.eligibility_checklist ?? {}) as Record<string, Record<string, string>>}
            savedOn={typeof brief.eligibility_checklist_saved_on === "string" ? brief.eligibility_checklist_saved_on : null}
            hard={{ work_auth_status: profile.work_auth_status, school_eligibility_status: profile.school_eligibility_status, availability_start: profile.availability_start ?? "", availability_end: profile.availability_end ?? "" }}
            documents={uploadedDocs.map((d) => ({ id: d.id, label: `${d.label ?? d.kind} (${d.kind})` }))}
          />
        ) : <p className="text-sm">Save a career brief first.</p>}
      </Card>
      <Card title="Imported evidence facts (trust and provenance)" className="lg:col-span-2">
        <div className="mb-2"><Link className={subtleButtonClass} href="/profile/review">Open evidence review (claim ↔ CV excerpt)</Link></div>
        <FactsOverview facts={facts} docKinds={Object.fromEntries(documents.map((d) => [d.id, d.kind]))} />
      </Card>
      <Card title="Add or edit facts" className="lg:col-span-2">
        <p className="mb-2 text-xs text-zinc-500">Only facts you verify can ever appear in a tailored CV (P4). Nothing is extracted automatically from uploads without your review.</p>
        <FactsEditor facts={facts} hasProfile={Boolean(profile)} />
      </Card>
    </div>
  );
}
