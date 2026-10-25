import { requireOwner } from "@/lib/auth/require-owner";
import { getLatestProfile, listDocuments, listFacts } from "@/lib/db/profile";
import { Badge, Card } from "@/components/ui";
import { CareerBriefForm } from "./career-brief-form";
import { EligibilityForm } from "./eligibility-form";
import { FactsEditor } from "./facts-editor";
import { CvUpload } from "./cv-upload";

export default async function ProfilePage() {
  const ctx = await requireOwner();
  const [profile, facts, documents] = await Promise.all([getLatestProfile(ctx), listFacts(ctx), listDocuments(ctx)]);
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title={`Career brief ${profile ? `(version ${profile.profile_version})` : "(no profile yet)"}`}>
        <p className="mb-2 text-xs text-zinc-500">Saving creates a new immutable profile version; earlier versions and their facts are preserved.</p>
        <CareerBriefForm initial={(profile?.career_brief ?? {}) as Record<string, unknown>} />
      </Card>
      <Card title="Eligibility (owner-confirmed facts only)">
        <p className="mb-2 text-xs text-zinc-500">Work authorisation and programme eligibility are never inferred. Confirming requires an explicit attestation, recorded in the audit log.</p>
        {profile ? (
          <EligibilityForm initial={{ work_auth_status: profile.work_auth_status, school_eligibility_status: profile.school_eligibility_status, availability_start: profile.availability_start ?? "", availability_end: profile.availability_end ?? "" }} />
        ) : (
          <p className="text-sm">Save a career brief first.</p>
        )}
      </Card>
      <Card title="Original documents (private bucket)">
        <p className="mb-2 text-xs text-zinc-500">PDF or DOCX, up to 10 MB. Stored under an opaque key in a private bucket; downloads use 60-second signed links and are audited.</p>
        <CvUpload />
        <ul className="mt-3 divide-y divide-zinc-100 text-sm dark:divide-zinc-800">
          {documents.map((d) => (
            <li key={d.id} className="flex items-center justify-between py-1">
              <span>{d.label ?? d.kind} <span className="text-xs text-zinc-500">{d.content_type === "application/pdf" ? "PDF" : "DOCX"} · {d.size_bytes ? `${Math.round(d.size_bytes / 1024)} KB` : ""}</span></span>
              <span className="flex items-center gap-2">
                <Badge tone={d.status === "uploaded" ? "ok" : d.status === "pending" ? "warn" : "danger"}>{d.status}</Badge>
                {d.status === "uploaded" ? <a className="text-xs underline" href={`/api/profile/documents/${d.id}/download`}>download (60 s link)</a> : null}
              </span>
            </li>
          ))}
          {documents.length === 0 ? <li className="py-1 text-zinc-500">No documents uploaded.</li> : null}
        </ul>
      </Card>
      <Card title="Evidence facts" className="lg:col-span-2">
        <p className="mb-2 text-xs text-zinc-500">Only facts you verify here can ever appear in a tailored CV (P4). Nothing is extracted automatically from uploads without your review.</p>
        <FactsEditor facts={facts} hasProfile={Boolean(profile)} />
      </Card>
    </div>
  );
}
