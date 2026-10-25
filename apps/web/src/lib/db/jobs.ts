import "server-only";
import { AppError, fromDbError } from "@/lib/errors";
import type { OwnerContext } from "@/lib/auth/require-owner";
import type { JobSourceInput, JobsQuery } from "@/lib/validation/sources";
import type { AgentRunRow, JobRow, JobSourceRow } from "./types";

export const SYNTHETIC_PROVIDERS = new Set(["fixture", "manual"]);

export async function listSources(ctx: OwnerContext): Promise<JobSourceRow[]> {
  const { data, error } = await ctx.supabase.from("job_sources").select("*").order("created_at");
  if (error) throw fromDbError(error);
  return (data ?? []) as JobSourceRow[];
}

/** Create or update a read-only source through the validating DB function (never a direct insert). */
export async function upsertSource(ctx: OwnerContext, input: JobSourceInput): Promise<string> {
  const config: Record<string, unknown> = {};
  if (input.company_name) config.company_name = input.company_name;
  if (input.provider === "lever") config.region = input.region;
  const { data, error } = await ctx.supabase.rpc("upsert_job_source", { p_provider: input.provider, p_site_token: input.site_token, p_enabled: input.enabled, p_config: config });
  if (error) throw fromDbError(error);
  return data as string;
}

export async function listJobs(ctx: OwnerContext, q: JobsQuery): Promise<JobRow[]> {
  let query = ctx.supabase
    .from("jobs")
    .select("id, source_id, external_job_id, canonical_key, employer, title, location, original_url, status, internship_type, first_seen_at, last_seen_at, last_verified_at, raw_metadata, consecutive_misses, description_sha256, job_sources(provider, site_token)")
    .order("last_seen_at", { ascending: false })
    .limit(q.limit);
  if (q.status) query = query.eq("status", q.status);
  if (q.internship_type) query = query.eq("internship_type", q.internship_type);
  if (q.source_id) query = query.eq("source_id", q.source_id);
  if (q.q) query = query.or(`title.ilike.%${escapeLike(q.q)}%,employer.ilike.%${escapeLike(q.q)}%`);
  const { data, error } = await query;
  if (error) throw fromDbError(error);
  return (data ?? []) as unknown as JobRow[];
}

function escapeLike(s: string): string {
  return s.replace(/[%_,()]/g, "");
}

export async function getJob(ctx: OwnerContext, id: string): Promise<JobRow | null> {
  const { data, error } = await ctx.supabase.from("jobs").select("*, job_sources(provider, site_token)").eq("id", id).maybeSingle();
  if (error) throw fromDbError(error);
  return (data as unknown as JobRow | null) ?? null;
}

export async function listRuns(ctx: OwnerContext, limit = 20): Promise<AgentRunRow[]> {
  const { data, error } = await ctx.supabase.from("agent_runs").select("id, run_type, started_at, finished_at, status, result_summary, source_summary, errors").in("run_type", ["scan_daily", "scan_priority", "scan_manual"]).order("started_at", { ascending: false }).limit(limit);
  if (error) throw fromDbError(error);
  return (data ?? []) as AgentRunRow[];
}

export type ScanEnqueueResult = { work_item_id: string; status: string; reused: boolean };

/** "Scan now": enqueue a durable work item for the worker; idempotent per minute so double clicks collapse. */
export async function enqueueScan(ctx: OwnerContext): Promise<ScanEnqueueResult> {
  const minute = new Date().toISOString().slice(0, 16);
  const key = `scan_manual:${ctx.userId}:${minute}`;
  const before = await ctx.supabase.from("work_items").select("id, status").eq("idempotency_key", key).maybeSingle();
  const { data, error } = await ctx.supabase.rpc("enqueue_work_item", { p_kind: "scan_manual", p_payload: {}, p_idempotency_key: key });
  if (error) throw fromDbError(error);
  if (!data) throw new AppError("INTERNAL", "enqueue returned no id");
  return { work_item_id: data as string, status: before.data?.status ?? "queued", reused: Boolean(before.data) };
}

export async function listWorkItems(ctx: OwnerContext, limit = 10) {
  const { data, error } = await ctx.supabase.from("work_items").select("id, kind, status, attempts, last_error, created_at, finished_at").order("created_at", { ascending: false }).limit(limit);
  if (error) throw fromDbError(error);
  return (data ?? []) as { id: string; kind: string; status: string; attempts: number; last_error: string | null; created_at: string; finished_at: string | null }[];
}
