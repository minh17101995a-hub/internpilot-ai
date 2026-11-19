import "server-only";
import { fromDbError } from "@/lib/errors";
import type { OwnerContext } from "@/lib/auth/require-owner";
import type { HistoryQuery } from "@/lib/validation/history";
import type { PriorOpportunityEventRow, PriorOpportunityRow } from "./types";

/** All historical opportunities (owner-only via RLS). 46 rows today; capped generously. */
export async function listOpportunities(ctx: OwnerContext, q: HistoryQuery = {}): Promise<PriorOpportunityRow[]> {
  let query = ctx.supabase.from("prior_opportunities").select("*").order("employer").order("role_title").limit(500);
  if (q.research_stage) query = query.eq("research_stage", q.research_stage);
  if (q.submission_state) query = query.eq("submission_state", q.submission_state);
  if (q.progress_state) query = query.eq("progress_state", q.progress_state);
  if (q.q) {
    const s = q.q.replace(/[%_,()]/g, "");
    query = query.or(`employer.ilike.%${s}%,role_title.ilike.%${s}%,source_ref.ilike.%${s}%`);
  }
  const { data, error } = await query;
  if (error) throw fromDbError(error);
  return (data ?? []) as PriorOpportunityRow[];
}

export async function getOpportunity(ctx: OwnerContext, id: string): Promise<PriorOpportunityRow | null> {
  const { data, error } = await ctx.supabase.from("prior_opportunities").select("*").eq("id", id).maybeSingle();
  if (error) throw fromDbError(error);
  return (data as PriorOpportunityRow | null) ?? null;
}

export async function listEvents(ctx: OwnerContext, opportunityId: string): Promise<PriorOpportunityEventRow[]> {
  const { data, error } = await ctx.supabase.from("prior_opportunity_events").select("id, opportunity_id, event_type, from_state, to_state, evidence_class, evidence_document_id, occurred_on, note, created_at").eq("opportunity_id", opportunityId).order("id");
  if (error) throw fromDbError(error);
  return (data ?? []) as PriorOpportunityEventRow[];
}

/** Only confirmed submissions count as applications (view confirmed_prior_applications). */
export async function countConfirmedApplications(ctx: OwnerContext): Promise<number> {
  const { count, error } = await ctx.supabase.from("confirmed_prior_applications").select("id", { count: "exact", head: true });
  if (error) throw fromDbError(error);
  return count ?? 0;
}

// ---- writes: owner-checked SECURITY DEFINER functions from migration 004 only (no direct table writes) ----
const nz = (v: string | undefined) => (v ? v : null);

export async function linkOpportunity(ctx: OwnerContext, i: { id: string; posting_url?: string; ats_requisition_id?: string; canonical_key?: string; job_id?: string; cv_document_id?: string }): Promise<void> {
  const { error } = await ctx.supabase.rpc("link_prior_opportunity", {
    p_id: i.id, p_posting_url: nz(i.posting_url), p_ats_requisition_id: nz(i.ats_requisition_id), p_canonical_key: nz(i.canonical_key), p_job_id: nz(i.job_id), p_cv_document_id: nz(i.cv_document_id),
  });
  if (error) throw fromDbError(error);
}

export async function recordSubmission(ctx: OwnerContext, i: { id: string; submitted_on: string; evidence_document_id?: string; attestation_text?: string }): Promise<void> {
  const { error } = await ctx.supabase.rpc("record_prior_submission", { p_id: i.id, p_submitted_on: i.submitted_on, p_evidence_document_id: nz(i.evidence_document_id), p_attestation_text: nz(i.attestation_text) });
  if (error) throw fromDbError(error);
}

export async function setProgress(ctx: OwnerContext, i: { id: string; state: string; occurred_on?: string; note?: string }): Promise<void> {
  const { error } = await ctx.supabase.rpc("set_prior_progress", { p_id: i.id, p_state: i.state, p_occurred_on: nz(i.occurred_on), p_note: nz(i.note) });
  if (error) throw fromDbError(error);
}

export async function setNotSubmitted(ctx: OwnerContext, i: { id: string; note?: string }): Promise<void> {
  const { error } = await ctx.supabase.rpc("set_prior_not_submitted", { p_id: i.id, p_note: nz(i.note) });
  if (error) throw fromDbError(error);
}
