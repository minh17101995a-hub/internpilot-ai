import "server-only";
import { AppError, fromDbError } from "@/lib/errors";
import type { OwnerContext } from "@/lib/auth/require-owner";
import type { CareerBrief, EligibilityInput, FactInput, UploadRequest } from "@/lib/validation/profile";
import type { AgentRunRow, AuditEventRow, CandidateDocumentRow, CandidateProfileRow, EvidenceFactReviewRow, EvidenceFactRow } from "./types";
import { assertNoReservedKeys, mergeBriefPatch, mergeCareerBrief } from "@/lib/profile/brief";
import { inspectUpload, MAX_UPLOAD_BYTES, REJECTION_MESSAGE, type InspectResult } from "@/lib/upload-check/inspect";

/** Typed server methods. Every call runs under the owner's JWT (RLS) and the DB re-checks ownership in functions. */

export async function getLatestProfile(ctx: OwnerContext): Promise<CandidateProfileRow | null> {
  const { data, error } = await ctx.supabase.from("candidate_profiles").select("*").order("profile_version", { ascending: false }).limit(1).maybeSingle();
  if (error) throw fromDbError(error);
  return (data as CandidateProfileRow | null) ?? null;
}

/**
 * New profile version from the Career brief form: the edited form keys replace, every other key of the LATEST version
 * (imported context, eligibility checklist) is preserved. Replaces the former overwrite path (createProfileVersion),
 * removed after UAT Observation E so no caller can discard unrelated fields again.
 */
export async function createProfileVersionMergedBrief(ctx: OwnerContext, brief: CareerBrief): Promise<string> {
  const current = await getLatestProfile(ctx);
  const merged = mergeCareerBrief(current?.career_brief ?? null, brief);
  assertNoReservedKeys(brief as Record<string, unknown>);
  return insertProfileVersion(ctx, merged);
}

export async function setEligibility(ctx: OwnerContext, input: EligibilityInput): Promise<string> {
  const { data, error } = await ctx.supabase.rpc("set_profile_eligibility", {
    p_work_auth_status: input.work_auth_status,
    p_school_eligibility_status: input.school_eligibility_status,
    p_availability_start: input.availability_start || null,
    p_availability_end: input.availability_end || null,
    p_attestation: input.attestation,
    p_attestation_text: input.attestation_text || null,
  });
  if (error) throw fromDbError(error);
  return data as string;
}

export async function listFacts(ctx: OwnerContext): Promise<EvidenceFactRow[]> {
  const { data, error } = await ctx.supabase.from("evidence_facts").select("*").order("created_at", { ascending: false }).limit(500);
  if (error) throw fromDbError(error);
  return (data ?? []) as EvidenceFactRow[];
}

export async function addFact(ctx: OwnerContext, profileId: string, input: FactInput): Promise<EvidenceFactRow> {
  const { data, error } = await ctx.supabase
    .from("evidence_facts")
    .insert({ owner_id: ctx.userId, profile_id: profileId, category: input.category, claim: input.claim, source_ref: input.source_ref })
    .select("*")
    .single();
  if (error) throw fromDbError(error);
  return data as EvidenceFactRow;
}

export async function updateFact(ctx: OwnerContext, factId: string, input: FactInput): Promise<void> {
  const { data, error } = await ctx.supabase.from("evidence_facts").update({ category: input.category, claim: input.claim, source_ref: input.source_ref }).eq("id", factId).select("id");
  if (error) throw fromDbError(error);
  if (!data || data.length === 0) throw new AppError("STATE_CONFLICT", "Only unverified facts can be edited; unverify it first.");
}

export async function setFactVerified(ctx: OwnerContext, factId: string, verified: boolean): Promise<void> {
  const { error } = await ctx.supabase.rpc("verify_fact", { p_fact_id: factId, p_verified: verified });
  if (error) throw fromDbError(error);
}

export async function listDocuments(ctx: OwnerContext): Promise<CandidateDocumentRow[]> {
  const { data, error } = await ctx.supabase.from("candidate_documents").select("*").order("created_at", { ascending: false }).limit(100);
  if (error) throw fromDbError(error);
  return (data ?? []) as CandidateDocumentRow[];
}

export type UploadGrant = { document_id: string; storage_key: string; bucket: "candidate-originals" | "application-receipts"; token: string };

/** Registers the document row (DB assigns an opaque key) and mints a one-shot signed upload URL for exactly that key. */
export async function registerUpload(ctx: OwnerContext, req: UploadRequest): Promise<UploadGrant> {
  const { data, error } = await ctx.supabase.rpc("register_candidate_document", {
    p_kind: req.kind,
    p_content_type: req.content_type,
    p_size_bytes: req.size_bytes,
    p_label: req.label || null,
  });
  if (error) throw fromDbError(error);
  const row = (Array.isArray(data) ? data[0] : data) as { document_id: string; storage_key: string } | undefined;
  if (!row) throw new AppError("INTERNAL", "Document registration returned no key");
  const bucket = req.kind === "application_receipt" ? "application-receipts" : "candidate-originals"; // mirrors register_candidate_document()
  const signed = await ctx.supabase.storage.from(bucket).createSignedUploadUrl(row.storage_key);
  if (signed.error) throw new AppError("DEPENDENCY_DOWN", "Could not create upload URL");
  return { document_id: row.document_id, storage_key: row.storage_key, bucket, token: signed.data.token };
}

export async function markUploaded(ctx: OwnerContext, documentId: string, sha256: string): Promise<void> {
  const { error } = await ctx.supabase.rpc("mark_candidate_document_uploaded", { p_document_id: documentId, p_sha256: sha256 });
  if (error) throw fromDbError(error);
}

export type VerifiedUpload = InspectResult & { cleanup?: "marked_failed_and_removed" | "marked_failed" | "kept_pending" };

/**
 * P4.4 G-A: the stored object is read back and inspected before the document is recorded as uploaded: actual byte
 * count, the registered size, the 10 MB limit, the file structure for the registered type, and the hash computed here
 * (the browser's hash must match it). A rejected upload is never recorded as uploaded, so the app never offers it for
 * download, evidence linking or text extraction. Where proposal 008 is applied the row is also marked failed and the
 * object removed; before 008 the row stays pending and the object stays in the owner's private folder, unreachable
 * through the app.
 */
export async function verifyAndMarkUploaded(ctx: OwnerContext, documentId: string, clientSha256: string | null): Promise<VerifiedUpload> {
  const { data, error } = await ctx.supabase
    .from("candidate_documents")
    .select("id, bucket_id, storage_key, kind, content_type, size_bytes, status")
    .eq("id", documentId)
    .maybeSingle();
  if (error) throw fromDbError(error);
  const row = data as Pick<CandidateDocumentRow, "id" | "bucket_id" | "storage_key" | "kind" | "content_type" | "size_bytes" | "status"> | null;
  if (!row) throw new AppError("NOT_FOUND");
  if (row.status !== "pending") throw new AppError("STATE_CONFLICT", "This upload was already checked");
  const dl = await ctx.supabase.storage.from(row.bucket_id).download(row.storage_key);
  let result: InspectResult;
  if (dl.error || !dl.data) result = { ok: false, reason: "not_found", message: REJECTION_MESSAGE.not_found };
  else if (dl.data.size > MAX_UPLOAD_BYTES) result = { ok: false, reason: "too_large", message: REJECTION_MESSAGE.too_large };
  else result = inspectUpload(new Uint8Array(await dl.data.arrayBuffer()), { content_type: row.content_type, size_bytes: row.size_bytes, kind: row.kind }, clientSha256);
  if (result.ok) {
    const { error: markError } = await ctx.supabase.rpc("mark_candidate_document_uploaded", { p_document_id: documentId, p_sha256: result.sha256 });
    if (markError) throw fromDbError(markError);
    return result;
  }
  if (result.reason === "not_found") return { ...result, cleanup: "kept_pending" }; // nothing stored: nothing to remove
  const rej = await ctx.supabase.rpc("reject_candidate_document", { p_document_id: documentId, p_reason: result.reason });
  if (rej.error) return { ...result, cleanup: "kept_pending" }; // proposal 008 not applied yet (PGRST202) or refused
  const removed = await ctx.supabase.storage.from(row.bucket_id).remove([row.storage_key]);
  // Storage answers a delete that a policy blocks with no error and an empty list: count what was really removed.
  const gone = !removed.error && (removed.data ?? []).some((o: { name?: string } | null) => o?.name === row.storage_key);
  return { ...result, cleanup: gone ? "marked_failed_and_removed" : "marked_failed" };
}


export const DOWNLOAD_TTL_SECONDS = 60;

/** Short-lived signed download URL under the owner's JWT + storage RLS (never a public URL). */
export async function getDocumentDownloadUrl(ctx: OwnerContext, documentId: string): Promise<{ url: string; expires_at: string }> {
  const { data, error } = await ctx.supabase.from("candidate_documents").select("bucket_id, storage_key, status").eq("id", documentId).maybeSingle();
  if (error) throw fromDbError(error);
  if (!data || data.status !== "uploaded") throw new AppError("NOT_FOUND");
  const signed = await ctx.supabase.storage.from(data.bucket_id).createSignedUrl(data.storage_key, DOWNLOAD_TTL_SECONDS, { download: true });
  if (signed.error || !signed.data?.signedUrl) throw new AppError("NOT_FOUND");
  await ctx.supabase.rpc("log_owner_event", { p_event_type: "document_downloaded", p_entity_type: "candidate_document", p_entity_id: documentId, p_metadata: { ttl_seconds: DOWNLOAD_TTL_SECONDS } });
  return { url: signed.data.signedUrl, expires_at: new Date(Date.now() + DOWNLOAD_TTL_SECONDS * 1000).toISOString() };
}

export async function listAuditEvents(ctx: OwnerContext, limit = 100): Promise<AuditEventRow[]> {
  const { data, error } = await ctx.supabase.from("audit_events").select("id, occurred_at, actor, event_type, entity_type, entity_id, metadata").order("id", { ascending: false }).limit(limit);
  if (error) throw fromDbError(error);
  return (data ?? []) as AuditEventRow[];
}

export const HEARTBEAT_STALE_MS = 36 * 3600 * 1000;

/** Latest worker heartbeat plus a server-computed staleness flag (36 h, docs/07 runbook). `now` is explicit (epoch ms). */
export function isHeartbeatStale(startedAt: string | null | undefined, now: number): boolean {
  if (!startedAt) return true;
  const t = new Date(startedAt).getTime();
  return Number.isNaN(t) || now - t > HEARTBEAT_STALE_MS;
}

export async function getLatestHeartbeat(ctx: OwnerContext, now: number): Promise<{ run: AgentRunRow | null; stale: boolean }> {
  const { data, error } = await ctx.supabase.from("agent_runs").select("id, run_type, started_at, finished_at, status, result_summary").eq("run_type", "heartbeat").order("started_at", { ascending: false }).limit(1).maybeSingle();
  if (error) throw fromDbError(error);
  const run = (data as AgentRunRow | null) ?? null;
  const stale = isHeartbeatStale(run?.started_at, now);
  return { run, stale };
}

export async function getDashboardCounts(ctx: OwnerContext) {
  const [facts, verified, docs] = await Promise.all([
    ctx.supabase.from("evidence_facts").select("id", { count: "exact", head: true }),
    ctx.supabase.from("evidence_facts").select("id", { count: "exact", head: true }).eq("verified_by_owner", true),
    ctx.supabase.from("candidate_documents").select("id", { count: "exact", head: true }).eq("status", "uploaded"),
  ]);
  return { facts: facts.count ?? 0, verifiedFacts: verified.count ?? 0, documents: docs.count ?? 0 };
}

// ---- P3-A: evidence review, document text, eligibility checklist ---------------------------------------------------

/** Attach an uploaded owner document to a fact (link_fact_document: owner-checked, kind/status-checked, audited). */
export async function linkFactDocument(ctx: OwnerContext, factId: string, documentId: string | null): Promise<void> {
  const { error } = await ctx.supabase.rpc("link_fact_document", { p_fact_id: factId, p_document_id: documentId });
  if (error) throw fromDbError(error);
}

/** Migration 005: the single owner entry point for review decisions (owner-checked, audited, append-only log). */
export type ReviewFactInput = {
  fact_id: string; decision: "accept" | "edit" | "reject" | "leave_unverified" | "unverify";
  document_id?: string | null; claim?: string | null; note?: string | null;
  evidence?: { excerpt: string; location?: string; value_confirmed: boolean; period_confirmed: boolean; scope_confirmed: boolean } | null;
};
export async function reviewFactRpc(ctx: OwnerContext, input: ReviewFactInput): Promise<number> {
  const { data, error } = await ctx.supabase.rpc("review_fact", {
    p_fact_id: input.fact_id, p_decision: input.decision, p_document_id: input.document_id || null,
    p_claim: input.claim || null, p_note: input.note || null, p_evidence: input.evidence ?? null,
  });
  if (error) throw fromDbError(error);
  return Number(data);
}

/** Append-only review history (Migration 005 evidence_fact_reviews; RLS: owner rows only). */
export async function listFactReviews(ctx: OwnerContext, factIds: string[]): Promise<EvidenceFactReviewRow[]> {
  if (factIds.length === 0) return [];
  const { data, error } = await ctx.supabase.from("evidence_fact_reviews").select("*").in("fact_id", factIds).order("id", { ascending: false }).limit(1000);
  if (error) throw fromDbError(error);
  return (data ?? []) as EvidenceFactReviewRow[];
}

/** Review history of one fact from the append-only audit log (fact_verified / fact_unverified / fact_document_linked). */
export async function listFactAudit(ctx: OwnerContext, factIds: string[]): Promise<AuditEventRow[]> {
  if (factIds.length === 0) return [];
  const { data, error } = await ctx.supabase.from("audit_events").select("id, occurred_at, actor, event_type, entity_type, entity_id, metadata").eq("entity_type", "evidence_fact").in("entity_id", factIds).order("id", { ascending: false }).limit(500);
  if (error) throw fromDbError(error);
  return (data ?? []) as AuditEventRow[];
}

/** Bytes of an uploaded owner document, read server-side under the owner's JWT (storage RLS applies). Never cached. */
export async function downloadDocumentBytes(ctx: OwnerContext, documentId: string): Promise<{ bytes: Uint8Array; row: CandidateDocumentRow }> {
  const { data, error } = await ctx.supabase.from("candidate_documents").select("*").eq("id", documentId).maybeSingle();
  if (error) throw fromDbError(error);
  const row = data as CandidateDocumentRow | null;
  if (!row || row.status !== "uploaded") throw new AppError("NOT_FOUND");
  const dl = await ctx.supabase.storage.from(row.bucket_id).download(row.storage_key);
  if (dl.error || !dl.data) throw new AppError("DEPENDENCY_DOWN", "Could not read the document from private storage");
  return { bytes: new Uint8Array(await dl.data.arrayBuffer()), row };
}

/** New profile version with the current brief merged with a patch (brief keys from the import are preserved). */
export async function createProfileVersionMerged(ctx: OwnerContext, patch: Record<string, unknown>): Promise<string> {
  const current = await getLatestProfile(ctx);
  return insertProfileVersion(ctx, mergeBriefPatch(current?.career_brief ?? null, patch));
}

/**
 * The single write path for a new version. create_profile_version() assigns max(profile_version)+1 under the
 * unique (owner_id, profile_version) constraint, so two concurrent saves that both read the same latest version cannot
 * both succeed: the loser gets a unique violation, surfaced as STALE_VERSION ("profile changed, reload and retry")
 * rather than silently overwriting the winner's fields.
 */
async function insertProfileVersion(ctx: OwnerContext, brief: Record<string, unknown>): Promise<string> {
  const { data, error } = await ctx.supabase.rpc("create_profile_version", { p_career_brief: brief });
  if (error) {
    if (error.code === "23505") throw new AppError("STALE_VERSION", "The profile changed while you were editing; reload and save again");
    throw fromDbError(error);
  }
  return data as string;
}
