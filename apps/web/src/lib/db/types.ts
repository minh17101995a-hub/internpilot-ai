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

export type FactTrust = "unverified" | "cv_reported" | "self_reported" | "owner_reported" | "owner_attested" | "document_backed";
export type EvidenceClass = "T1" | "T2" | "T3" | "T4" | null;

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
  /** Migration 004 columns (null/defaults on pre-004 rows). */
  trust: FactTrust;
  evidence_class: EvidenceClass;
  evidence_document_id: string | null;
  import_batch_id: string | null;
  source_row_sha256: string | null;
  /** Migration 005 columns (review lifecycle; set only through review_fact()). */
  review_state: ReviewState;
  corroboration: CorroborationLevel;
  last_reviewed_at: string | null;
};

export type ReviewState = "pending" | "accepted" | "edited" | "rejected" | "left_unverified";
export type CorroborationLevel = "none" | "cv_match" | "supporting_document" | "partial" | "independent";
export type ReviewDecision = "accept" | "edit" | "reject" | "leave_unverified" | "unverify" | "direct_update" | "marker_migrated";

/** Append-only change log written by the Migration 005 trigger (one row per change of a fact). */
export type EvidenceFactReviewRow = {
  id: number;
  owner_id: string;
  fact_id: string;
  decision: ReviewDecision;
  actor: "owner" | "service";
  prev_claim: string;
  new_claim: string;
  prev_source_ref: string;
  new_source_ref: string;
  prev_verified: boolean;
  new_verified: boolean;
  prev_trust: string;
  new_trust: string;
  prev_review_state: string;
  new_review_state: string;
  prev_corroboration: string;
  new_corroboration: string;
  prev_document_id: string | null;
  new_document_id: string | null;
  note: string | null;
  evidence_excerpt: string | null;
  evidence_location: string | null;
  value_confirmed: boolean | null;
  period_confirmed: boolean | null;
  scope_confirmed: boolean | null;
  content_checks: Record<string, unknown> | null;
  decided_on: string | null;
  created_at: string;
};

export type DocumentKind = "original_cv" | "transcript" | "portfolio" | "other" | "prior_tailored_cv" | "application_receipt" | "eligibility_document" | "third_party_letter";

export type CandidateDocumentRow = {
  id: string;
  owner_id: string;
  bucket_id: "candidate-originals" | "tailored-resumes" | "application-receipts";
  storage_key: string;
  kind: DocumentKind;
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

/** Migration 004 — historical opportunities with three independent states (see db/proposals/004). */
export type ResearchStage = "researched" | "cv_drafted";
export type SubmissionState = "unknown" | "not_submitted" | "submitted";
export type ProgressState = "none" | "acknowledged" | "assessment" | "interview" | "offer" | "rejected" | "withdrawn" | "closed";

export type PriorOpportunityRow = {
  id: string;
  owner_id: string;
  import_batch_id: string | null;
  source_ref: string | null;
  employer: string;
  employer_normalized: string;
  role_title: string;
  title_normalized: string;
  location_claimed: string | null;
  location_verified: boolean;
  posting_url: string | null;
  posting_url_normalized: string | null;
  ats_requisition_id: string | null;
  canonical_key: string | null;
  job_id: string | null;
  research_stage: ResearchStage;
  submission_state: SubmissionState;
  progress_state: ProgressState;
  submitted_on: string | null;
  evidence_class: "T1" | "T2" | null;
  evidence_document_id: string | null;
  attestation_text: string | null;
  attested_at: string | null;
  cv_version_ref: string | null;
  cv_document_id: string | null;
  live_status: "unknown" | "open" | "closed";
  live_checked_at: string | null;
  source_snapshot_date: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
};

export type PriorOpportunityEventRow = {
  id: number;
  opportunity_id: string;
  event_type: string;
  from_state: string | null;
  to_state: string | null;
  evidence_class: "T1" | "T2" | null;
  evidence_document_id: string | null;
  occurred_on: string | null;
  note: string | null;
  created_at: string;
};
