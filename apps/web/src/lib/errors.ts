/** Error vocabulary shared by Server Functions and Route Handlers (docs/API_ENDPOINTS.md §0). */
export type ErrorCode =
  | "VALIDATION"
  | "UNAUTHENTICATED"
  | "NOT_OWNER"
  | "OWNER_NOT_CONFIGURED"
  | "CSRF"
  | "NOT_FOUND"
  | "STATE_CONFLICT"
  | "HASH_MISMATCH"
  | "STALE_VERSION"
  | "SUBMISSION_DISABLED"
  | "RATE_LIMITED"
  | "DEPENDENCY_DOWN"
  | "INTERNAL";

const STATUS: Record<ErrorCode, number> = {
  VALIDATION: 400,
  UNAUTHENTICATED: 401,
  NOT_OWNER: 403,
  OWNER_NOT_CONFIGURED: 403,
  CSRF: 403,
  SUBMISSION_DISABLED: 403,
  NOT_FOUND: 404,
  STATE_CONFLICT: 409,
  HASH_MISMATCH: 409,
  STALE_VERSION: 409,
  RATE_LIMITED: 429,
  INTERNAL: 500,
  DEPENDENCY_DOWN: 503,
};

export class AppError extends Error {
  readonly code: ErrorCode;
  readonly status: number;
  readonly details?: Record<string, unknown>;
  constructor(code: ErrorCode, message?: string, details?: Record<string, unknown>) {
    super(message ?? code);
    this.code = code;
    this.status = STATUS[code];
    this.details = details;
  }
}

/** Map a PostgREST/Postgres error raised by our SECURITY DEFINER functions to an AppError. Never leaks SQL. */
export function fromDbError(err: { message?: string; code?: string } | null | undefined): AppError {
  const m = err?.message ?? "";
  const head = m.split(":")[0].trim();
  switch (head) {
    case "UNAUTHENTICATED":
      return new AppError("UNAUTHENTICATED");
    case "NOT_OWNER":
      return new AppError("NOT_OWNER");
    case "NOT_FOUND":
    case "NOT_FOUND_OR_NOT_PENDING":
      return new AppError("NOT_FOUND");
    case "HASH_MISMATCH":
      return new AppError("HASH_MISMATCH");
    case "STALE_VERSION":
      return new AppError("STALE_VERSION");
    case "STATE_CONFLICT":
    case "INVALID_TRANSITION":
    case "PACKAGE_FROZEN":
    case "IMMUTABLE_ROW":
    case "IMMUTABLE_SUBMISSION":
    case "IMMUTABLE_PROVENANCE":
    case "REVIEW_REQUIRED":
    case "TERMINAL_STATE":
    case "HARD_ELIGIBILITY_CONFLICT":
    case "PIPELINE_DIRECT_UPDATE":
    case "PIPELINE_INITIAL_STATE":
      return new AppError("STATE_CONFLICT", head);
    case "OWNER_REQUIRED":
      return new AppError("NOT_OWNER");
    case "SUBMISSION_DISABLED":
    case "UNAUTHORIZED_CHANNEL":
    case "KIND_NOT_ALLOWED_FROM_UI":
      return new AppError("SUBMISSION_DISABLED", head);
    case "VALIDATION":
    case "ATTESTATION_REQUIRED":
    case "EVIDENCE_REQUIRED":
    case "EXPLICIT_CONFIRM_REQUIRED":
    case "REASON_REQUIRED":
    case "SUBMISSION_NOT_CONFIRMED":
    case "UNKNOWN_EVENT":
      return new AppError("VALIDATION", m.length > 200 ? head : m);
    default:
      if (/row-level security|permission denied/i.test(m)) return new AppError("NOT_OWNER");
      if (/fetch failed|ECONNREFUSED|ENOTFOUND/i.test(m)) return new AppError("DEPENDENCY_DOWN");
      return new AppError("INTERNAL", "Unexpected database error");
  }
}

export function toResponse(err: unknown, requestId: string): Response {
  const e = err instanceof AppError ? err : new AppError("INTERNAL", "Unexpected error");
  return Response.json({ error: { code: e.code, message: e.message, request_id: requestId, ...(e.details ? { details: e.details } : {}) } }, { status: e.status });
}
