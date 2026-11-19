import "server-only";
import { AppError, fromDbError } from "@/lib/errors";
import type { OwnerContext } from "@/lib/auth/require-owner";

export type PipelineRow = {
  job_id: string; state: string; score: number | null; eligibility: string | null; hard_conflict: boolean;
  evaluation_sha256: string | null; conditions: string[]; reasons: string[]; history_ref: string | null;
  jd_changed_since_cv: boolean; updated_at: string;
};
export type PipelineJob = { id: string; employer: string; title: string; location: string | null; original_url: string; status: string };
export type PipelineItem = PipelineRow & { job: PipelineJob | null };
export type PipelineEvent = { id: string; event_type: string; from_state: string | null; to_state: string | null; actor: string; occurred_at: string; payload: Record<string, unknown> };

const COLUMNS = "job_id, state, score, eligibility, hard_conflict, evaluation_sha256, conditions, reasons, history_ref, jd_changed_since_cv, updated_at";

/** The pipeline tables arrive with migration 007. Until it is applied the pages say so instead of failing. */
function tableMissing(error: { code?: string; message?: string } | null): boolean {
  return Boolean(error) && (error!.code === "42P01" || error!.code === "PGRST205" || /opportunity_pipeline|opportunity_events/.test(error!.message ?? "") && /does not exist|schema cache/i.test(error!.message ?? ""));
}

export async function listPipeline(ctx: OwnerContext): Promise<{ available: boolean; items: PipelineItem[] }> {
  const { data, error } = await ctx.supabase.from("opportunity_pipeline").select(COLUMNS).order("score", { ascending: false, nullsFirst: false }).limit(500);
  if (tableMissing(error)) return { available: false, items: [] };
  if (error) throw fromDbError(error);
  const rows = (data ?? []) as PipelineRow[];
  if (rows.length === 0) return { available: true, items: [] };
  const jobs = await ctx.supabase.from("jobs").select("id, employer, title, location, original_url, status").in("id", rows.map((r) => r.job_id));
  if (jobs.error) throw fromDbError(jobs.error);
  const byId = new Map((jobs.data ?? []).map((j) => [j.id as string, j as PipelineJob]));
  return { available: true, items: rows.map((r) => ({ ...r, job: byId.get(r.job_id) ?? null })) };
}

export async function getPipelineItem(ctx: OwnerContext, jobId: string): Promise<{ available: boolean; item: PipelineItem | null }> {
  const { data, error } = await ctx.supabase.from("opportunity_pipeline").select(COLUMNS).eq("job_id", jobId).maybeSingle();
  if (tableMissing(error)) return { available: false, item: null };
  if (error) throw fromDbError(error);
  if (!data) return { available: true, item: null };
  const job = await ctx.supabase.from("jobs").select("id, employer, title, location, original_url, status").eq("id", jobId).maybeSingle();
  if (job.error) throw fromDbError(job.error);
  return { available: true, item: { ...(data as PipelineRow), job: (job.data as PipelineJob | null) ?? null } };
}

export async function listPipelineEvents(ctx: OwnerContext, jobId: string): Promise<PipelineEvent[]> {
  const { data, error } = await ctx.supabase.from("opportunity_events").select("id, event_type, from_state, to_state, actor, occurred_at, payload").eq("job_id", jobId).order("occurred_at");
  if (tableMissing(error)) return [];
  if (error) throw fromDbError(error);
  return (data ?? []) as PipelineEvent[];
}

/** Owner decision. The database checks the transition, the owner, the evidence and the reason again. */
export async function pipelineTransition(ctx: OwnerContext, jobId: string, toState: string, payload: Record<string, unknown>, key: string): Promise<{ applied: boolean }> {
  const { data, error } = await ctx.supabase.rpc("pipeline_transition", { p_job_id: jobId, p_to_state: toState, p_payload: payload, p_idempotency_key: key });
  if (tableMissing(error) || error?.code === "PGRST202") throw new AppError("DEPENDENCY_DOWN", "The pipeline storage (migration 007) is not applied yet.");
  if (error) throw fromDbError(error);
  return { applied: Boolean((data as { applied?: boolean } | null)?.applied) };
}

/** Something that happened without changing the state (opening the employer's page, for example). */
export async function pipelineEvent(ctx: OwnerContext, jobId: string, eventType: string, payload: Record<string, unknown>, key: string): Promise<void> {
  const { error } = await ctx.supabase.rpc("pipeline_event", { p_job_id: jobId, p_event_type: eventType, p_payload: payload, p_idempotency_key: key });
  if (tableMissing(error) || error?.code === "PGRST202") return; // logging must never block the owner from reading a posting
  if (error) throw fromDbError(error);
}
