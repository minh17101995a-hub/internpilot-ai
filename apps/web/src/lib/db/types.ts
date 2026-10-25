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

export type AgentRunRow = { id: string; run_type: string; started_at: string; finished_at: string | null; status: string; result_summary: Record<string, unknown> };
