import { describe, expect, it } from "vitest";
import { fromDbError } from "@/lib/errors";
import table from "@/lib/pipeline/transitions.json";
import { actionTarget, canMove, MIN_REASON, ownerActions, overrideSchema, QUEUES, rejectSchema, safeHttpsUrl, STATE_LABEL, stateTone, submittedSchema, transitionKey } from "@/lib/pipeline/states";

const JOB = "0b9d6a54-3c1e-4c55-9d5a-7f1f2a3b4c5d";

describe("pipeline states", () => {
  it("covers every state of the worker's state machine", () => {
    expect(table.states).toHaveLength(17);
    for (const s of table.states) {
      expect(STATE_LABEL[s]).toBeTruthy();
      expect(["neutral", "ok", "warn", "danger"]).toContain(stateTone(s));
    }
    const queued = [...QUEUES.cvReview, ...QUEUES.shortlist, ...QUEUES.decide, ...QUEUES.closedOut];
    expect(new Set(queued).size).toBe(queued.length);
    for (const s of queued) expect(table.states).toContain(s);
  });

  it("offers the owner only the decisions the state machine allows", () => {
    expect(ownerActions("READY_FOR_OWNER_REVIEW", false)).toEqual(["mark_reviewed", "reject"]);
    expect(ownerActions("OWNER_REVIEWED", false)).toEqual(["confirm_submitted", "reject"]);
    expect(ownerActions("NEEDS_CONFIRMATION", false)).toEqual(["override_shortlist", "reject"]);
    expect(ownerActions("SUBMITTED_USER_CONFIRMED", false)).toEqual([]); // final
    expect(ownerActions("INELIGIBLE", false)).toEqual([]); // no override reaches the shortlist from a hard failure
    expect(ownerActions("EVALUATED", false)).toEqual([]); // the system shortlists by rule; that is not an owner override
    expect(canMove("READY_FOR_OWNER_REVIEW", "SUBMITTED_USER_CONFIRMED")).toBe(false); // review comes first
    expect(actionTarget("confirm_submitted")).toBe("SUBMITTED_USER_CONFIRMED");
  });

  it("never offers the shortlist override when a mandatory conflict is recorded", () => {
    expect(ownerActions("NEEDS_CONFIRMATION", true)).toEqual(["reject"]);
    expect(ownerActions("ARCHIVED", true)).toEqual([]);
    expect(ownerActions("ARCHIVED", false)).toEqual(["override_shortlist"]);
  });

  it("marks owner-only targets and overrides in the shared table", () => {
    const ownerOnly = new Set(table.transitions.filter((t) => t.owner_only).map((t) => t.to));
    expect([...ownerOnly].sort()).toEqual(["OWNER_REVIEWED", "REJECTED_BY_OWNER", "SUBMITTED_USER_CONFIRMED"]);
    expect(table.transitions.filter((t) => t.from === "SUBMITTED_USER_CONFIRMED")).toEqual([]);
    expect(table.non_transition_events).toContain("apply_link_opened");
    expect(table.states).not.toContain("apply_link_opened"); // an event, never a state
  });

  it("a submission needs the owner's own words, a date and an explicit tick", () => {
    const ok = { job_id: JOB, owner_statement: "Submitted by me on the employer site", confirmed_on: "2026-11-20", confirm: true };
    expect(submittedSchema.safeParse(ok).success).toBe(true);
    expect(submittedSchema.safeParse({ ...ok, confirm: false }).success).toBe(false);
    expect(submittedSchema.safeParse({ ...ok, owner_statement: "yes" }).success).toBe(false);
    expect(submittedSchema.safeParse({ ...ok, confirmed_on: "" }).success).toBe(false);
    expect(rejectSchema.safeParse({ job_id: JOB, reason: "short" }).success).toBe(false);
    expect(overrideSchema.safeParse({ job_id: JOB, evaluation_sha256: "a".repeat(64), reason: "The recruiter confirmed it" }).success).toBe(true);
    expect(overrideSchema.safeParse({ job_id: JOB, evaluation_sha256: "", reason: "The recruiter confirmed it" }).success).toBe(false);
    expect(MIN_REASON).toBe(10);
  });

  it("builds a stable idempotency key and only offers https postings", () => {
    const a = transitionKey(JOB, "REJECTED_BY_OWNER", { reason: "not interested in this team" });
    expect(a).toMatch(/^[0-9a-f]{64}$/);
    expect(transitionKey(JOB, "REJECTED_BY_OWNER", { reason: "not interested in this team" })).toBe(a);
    expect(transitionKey(JOB, "REJECTED_BY_OWNER", { reason: "a different reason given" })).not.toBe(a);
    expect(transitionKey(JOB, "X", { a: 1, b: 2 })).toBe(transitionKey(JOB, "X", { b: 2, a: 1 }));
    expect(safeHttpsUrl("https://job-boards.greenhouse.io/acme/jobs/1")).toBe("https://job-boards.greenhouse.io/acme/jobs/1");
    for (const bad of ["http://example.com/job", "javascript:alert(1)", "", null, "not a url", "data:text/html,x"]) expect(safeHttpsUrl(bad)).toBeNull();
  });

  it("maps the pipeline's database errors without leaking SQL", () => {
    expect(fromDbError({ message: "OWNER_REQUIRED: only the owner can move an opportunity to OWNER_REVIEWED" }).status).toBe(403);
    expect(fromDbError({ message: "HARD_ELIGIBILITY_CONFLICT: a mandatory eligibility conflict cannot be overridden" }).status).toBe(409);
    expect(fromDbError({ message: "TERMINAL_STATE: SUBMITTED_USER_CONFIRMED is final" }).status).toBe(409);
    expect(fromDbError({ message: "SUBMISSION_NOT_CONFIRMED: a submission is recorded only on the owner's explicit statement" }).code).toBe("VALIDATION");
    expect(fromDbError({ message: "REASON_REQUIRED: an override needs a written reason of 10+ characters" }).code).toBe("VALIDATION");
    expect(fromDbError({ message: "PIPELINE_DIRECT_UPDATE: change the state through pipeline_transition()" }).status).toBe(409);
  });
});
