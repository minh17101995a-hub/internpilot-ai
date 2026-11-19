/**
 * Wire-format types mirroring contracts/*.schema.json (the JSON Schemas remain the source of truth; the
 * worker validates with them in Python). Field names follow the contracts; docs/DB_REVIEW.md §5 maps them to SQL.
 */
export type UUID = string;
export type ISODateTime = string;
export type Sha256Hex = string; // ^[0-9a-f]{64}$

export type SourceProvider = "greenhouse" | "lever" | "gmail_alert" | "career_page" | "manual" | "fixture";
export type SourceStatus = "ok" | "partial" | "blocked" | "failed";
export type InternshipType = "internship" | "non_internship" | "unknown";
export type Eligibility = "eligible" | "ineligible" | "needs_review";
export type QaStatus = "pending" | "passed" | "failed";
export type ExecutionMode = "disabled" | "assisted" | "permitted_browser" | "authorized_api";
export type SubmissionState = "blocked" | "manual_handoff" | "needs_verification" | "applied";
export type PackageStatus = "draft" | "qa_failed" | "awaiting_approval" | "approved" | "revision_requested" | "rejected" | "invalidated";
export type ApplicationState =
  | "discovered" | "qualified" | "cv_ready" | "awaiting_approval" | "approved" | "manual_handoff"
  | "submitting" | "needs_verification" | "applied" | "rejected" | "withdrawn";

export interface JobRecord {
  schema_version: "1.0";
  source: { provider: SourceProvider; source_key: string; status: SourceStatus; checked_at: ISODateTime; count: number; error?: string | null };
  external_job_id: string;
  canonical_key: string;
  company: string;
  title: string;
  location?: string | null;
  original_url: string; // https only
  description_text?: string | null;
  internship_type: InternshipType;
  last_observed_at: ISODateTime;
  limitations?: string[];
}

export interface Evaluation {
  schema_version: "1.0";
  job_id: UUID;
  profile_id: UUID;
  eligibility: Eligibility;
  eligibility_reasons: string[];
  score: number; // 0..100
  score_breakdown: { role_alignment: number; experience_evidence: number; timing_eligibility: number; industry_preference: number; learning_value: number; recency: number };
  rationale: string;
  evidence_fact_ids: UUID[];
  evidence_gaps: string[];
  model_version?: string | null;
  evaluated_at: ISODateTime;
}

export interface ResumeBullet { text: string; evidence_fact_ids: UUID[]; jd_requirement_ids?: string[] }

export interface ResumePackage {
  schema_version: "1.0";
  job_id: UUID;
  profile_id: UUID;
  resume_version_id: UUID;
  version: number;
  template_id: string;
  cv_sha256: Sha256Hex;
  pdf_storage_key: string;
  bullets: ResumeBullet[];
  qa_status: QaStatus;
  qa_errors: string[];
  created_at: ISODateTime;
}

export interface SubmissionResult {
  schema_version: "1.0";
  application_id: UUID;
  package_id: UUID;
  approval_id: UUID | null;
  state: SubmissionState;
  execution_mode: ExecutionMode;
  attempt_key: string | null;
  confirmation_reference: string | null;
  receipt_key: string | null;
  verified_at: ISODateTime | null;
  error_code: string | null;
  message: string;
}

export const SCHEMA_FILES = {
  job_record: "schemas/job_record.schema.json",
  evaluation: "schemas/evaluation.schema.json",
  resume_package: "schemas/resume_package.schema.json",
  submission_result: "schemas/submission_result.schema.json",
} as const;
