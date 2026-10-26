import "server-only";
import { AppError, fromDbError } from "@/lib/errors";
import type { OwnerContext } from "@/lib/auth/require-owner";
import type { CareerBrief, EligibilityInput, FactInput, UploadRequest } from "@/lib/validation/profile";
import type { AgentRunRow, AuditEventRow, CandidateDocumentRow, CandidateProfileRow, EvidenceFactRow } from "./types";

/** Typed server methods. Every call runs under the owner's JWT (RLS) and the DB re-checks ownership in functions. */

export async function getLatestProfile(ctx: OwnerContext): Promise<CandidateProfileRow | null> {
  const { data, error } = await ctx.supabase.from("candidate_profiles").select("*").order("profile_version", { ascending: false }).limit(1).maybeSingle();
  if (error) throw fromDbError(error);
  return (data as CandidateProfileRow | null) ?? null;
}

export async function createProfileVersion(ctx: OwnerContext, brief: CareerBrief): Promise<string> {
  const { data, error } = await ctx.supabase.rpc("create_profile_version", { p_career_brief: brief });
  if (error) throw fromDbError(error);
  return data as string;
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

export type UploadGrant = { document_id: string; storage_key: string; bucket: "candidate-originals"; token: string };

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
  const signed = await ctx.supabase.storage.from("candidate-originals").createSignedUploadUrl(row.storage_key);
  if (signed.error) throw new AppError("DEPENDENCY_DOWN", "Could not create upload URL");
  return { document_id: row.document_id, storage_key: row.storage_key, bucket: "candidate-originals", token: signed.data.token };
}

export async function markUploaded(ctx: OwnerContext, documentId: string, sha256: string): Promise<void> {
  const { error } = await ctx.supabase.rpc("mark_candidate_document_uploaded", { p_document_id: documentId, p_sha256: sha256 });
  if (error) throw fromDbError(error);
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
