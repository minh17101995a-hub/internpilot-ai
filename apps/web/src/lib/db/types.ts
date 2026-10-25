/** Row shapes for the P1 tables (hand-written; regenerate with `supabase gen types` once the CLI is linked). */
export type EligibilityStatus = "unknown" | "owner_confirmed" | "needs_review";

export type CandidateProfileRow = {
  id: string;
  owner_id: string;
  profile_version: number;
  career_brief: Record<string, unknown>;
  work_auth_status: EligibilityStatus;
  school_eligibility_status: EligibilityStatus;
  availability_start: string | null;
  availability_end: string | null;
  reviewed_at: string | null;
  created_at: string;
};

export type EvidenceFactRow = {
  id: string;
  owner_id: string;
  profile_id: string;
  category: string;
  claim: string;
  source_ref: string;
  verified_by_owner: boolean;
  verified_at: string | null;
  created_at: string;
};

export type CandidateDocumentRow = {
  id: string;
  owner_id: string;
  bucket_id: "candidate-originals" | "tailored-resumes" | "application-receipts";
  storage_key: string;
  kind: "original_cv" | "transcript" | "portfolio" | "other";
  content_type: string;
  size_bytes: number | null;
  sha256: string | null;
  status: "pending" | "uploaded" | "failed";
  label: string | null;
  created_at: string;
  uploaded_at: string | null;
};

export type AuditEventRow = {
  id: number;
  occurred_at: string;
  actor: "owner" | "agent" | "worker" | "system";
  event_type: string;
  entity_type: string;
  entity_id: string | null;
  metadata: Record<string, unknown>;
};

export type AgentRunRow = { id: string; run_type: string; started_at: string; finished_at: string | null; status: string; result_summary: Record<string, unknown>; source_summary?: Record<string, unknown>; errors?: unknown[] };

export type JobSourceRow = {
  id: string;
  provider: "greenhouse" | "lever" | "gmail_alert" | "career_page" | "manual" | "fixture";
  site_token: string;
  config: Record<string, unknown>;
  enabled: boolean;
  last_checked_at: string | null;
  last_status: "never" | "ok" | "partial" | "blocked" | "failed";
  last_error: string | null;
  last_run_id: string | null;
  created_at: string;
};

export type JobRow = {
  id: string;
  source_id: string;
  external_job_id: string;
  canonical_key: string;
  employer: string;
  title: string;
  location: string | null;
  original_url: string;
  description_text: string | null;
  description_sha256: string | null;
  status: "open" | "unverified" | "stale" | "closed";
  internship_type: "internship" | "non_internship" | "unknown";
  first_seen_at: string;
  last_seen_at: string;
  last_verified_at: string | null;
  raw_metadata: { limitations?: string[]; provider?: string };
  consecutive_misses: number;
  job_sources?: { provider: JobSourceRow["provider"]; site_token: string } | null;
};
