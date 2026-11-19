import { describe, expect, it } from "vitest";
import { matchClaim, splitExcerpts, tokens } from "@/lib/text/match";
import { groupCounts, matchJobToHistory, nearDuplicates, priorIndicator } from "@/lib/history/match";
import { EXCLUDED_EXERCISES, evidenceClassOf, factGroup, mentionsExcludedExercise, needsStrongerEvidence, REVIEW_STATE_LABEL } from "@/lib/profile/review";
import { eligibilityChecklistSchema, eligibilityItemSchema, factReviewSchema, uploadRequestSchema } from "@/lib/validation/profile";
import { linkOpportunitySchema, parseHistoryQuery, recordSubmissionSchema, setProgressSchema } from "@/lib/validation/history";
import type { EvidenceFactRow, PriorOpportunityRow } from "@/lib/db/types";

/* ---------- synthetic fixtures (no real candidate data) ---------- */
function opp(p: Partial<PriorOpportunityRow> & { employer: string; role_title: string }): PriorOpportunityRow {
  const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  return {
    id: p.id ?? crypto.randomUUID(), owner_id: "o", import_batch_id: null, source_ref: p.source_ref ?? "APP-X",
    employer: p.employer, employer_normalized: p.employer_normalized ?? norm(p.employer), role_title: p.role_title, title_normalized: p.title_normalized ?? norm(p.role_title),
    location_claimed: null, location_verified: false, posting_url: p.posting_url ?? null, posting_url_normalized: p.posting_url_normalized ?? null,
    ats_requisition_id: null, canonical_key: p.canonical_key ?? null, job_id: null,
    research_stage: p.research_stage ?? "researched", submission_state: p.submission_state ?? "unknown", progress_state: p.progress_state ?? "none",
    submitted_on: p.submitted_on ?? null, evidence_class: p.evidence_class ?? null, evidence_document_id: null, attestation_text: null, attested_at: null,
    cv_version_ref: p.cv_version_ref ?? null, cv_document_id: null, live_status: "unknown", live_checked_at: null, source_snapshot_date: null, notes: null,
    created_at: "2026-10-26T00:00:00Z", updated_at: "2026-10-26T00:00:00Z",
  } as PriorOpportunityRow;
}
function fact(p: Partial<EvidenceFactRow> & { claim: string; category: EvidenceFactRow["category"] }): EvidenceFactRow {
  return { id: "f", owner_id: "o", profile_id: "p", category: p.category, claim: p.claim, source_ref: p.source_ref ?? "pkg:row1", verified_by_owner: p.verified_by_owner ?? false,
    trust: p.trust ?? "cv_reported", evidence_class: p.evidence_class ?? "T3", evidence_document_id: p.evidence_document_id ?? null, import_batch_id: null, source_row_sha256: null, verified_at: null, review_state: p.review_state ?? "pending", corroboration: p.corroboration, last_reviewed_at: null, created_at: "", updated_at: "" } as EvidenceFactRow;
}

/* ---------- deterministic text matching ---------- */
describe("text matching (no AI)", () => {
  it("tokenises, dropping stop words and scope tags", () => {
    expect(tokens("[PROFESSIONAL] Reduced churn by 12% at Acme")).toEqual(["reduced", "churn", "12%", "acme"]);
  });
  it("splits long lines at sentence ends", () => {
    const text = "Short line\n" + "A".repeat(100) + " first sentence. Second sentence here. " + "B".repeat(100) + " third.";
    const ex = splitExcerpts(text);
    expect(ex[0]).toBe("Short line");
    expect(ex.length).toBeGreaterThan(2);
  });
  it("ranks the excerpt sharing numbers and words first, deterministically", () => {
    const ex = ["Led a team of 4 analysts to cut reporting time by 30%", "Studied econometrics", "Cut reporting time 30% for the finance team"];
    const m = matchClaim("Cut reporting time by 30% leading 4 analysts", ex);
    expect(m[0].excerpt).toBe(ex[0]);
    expect(m.every((x) => x.score > 0)).toBe(true);
    expect(matchClaim("Nothing in common", ["totally different words"])).toEqual([]);
  });
});

/* ---------- prior application indicator ---------- */
describe("jobs ↔ history indicator", () => {
  const key = "greenhouse:acme:123";
  const job = { canonical_key: key, original_url: "https://boards.greenhouse.io/acme/jobs/123", employer: "Acme", title: "Data Intern" };
  it("exact key + submitted → previously applied", () => {
    const h = [opp({ employer: "Acme", role_title: "Data Intern", canonical_key: key, submission_state: "submitted", submitted_on: "2026-09-01", evidence_class: "T2" })];
    expect(priorIndicator(matchJobToHistory(job, h))).toEqual({ tone: "ok", label: "previously applied 2026-09-01" });
  });
  it("exact url + unknown → review warning, never 'applied'", () => {
    const h = [opp({ employer: "Acme", role_title: "Other", posting_url_normalized: "https://boards.greenhouse.io/acme/jobs/123", research_stage: "cv_drafted" })];
    const r = priorIndicator(matchJobToHistory(job, h));
    expect(r?.tone).toBe("warn");
    expect(r?.label).toContain("review");
  });
  it("probable (employer+title only) → owner review, neutral; drafted CV never counts as applied", () => {
    const h = [opp({ employer: "Acme", role_title: "Data Intern", research_stage: "cv_drafted", submission_state: "unknown" })];
    expect(priorIndicator(matchJobToHistory(job, h))).toEqual({ tone: "neutral", label: "probable match — owner review" });
  });
  it("no match → null; unrelated history ignored", () => {
    expect(priorIndicator(matchJobToHistory(job, [opp({ employer: "Zeta", role_title: "Data Intern" })]))).toBeNull();
  });
});

describe("near duplicates and employer groups", () => {
  it("flags same-employer overlapping titles (same-employer pairs) and nothing across employers", () => {
    const rows = [
      opp({ source_ref: "APP-004", employer: "Northwind", role_title: "Data Analyst Intern" }),
      opp({ source_ref: "APP-038", employer: "Northwind", role_title: "Data Analytics Intern (Growth)" }),
      opp({ source_ref: "APP-013", employer: "Southport", role_title: "Digital Strategy Intern" }),
      opp({ source_ref: "APP-019", employer: "Southport", role_title: "Strategy & Digital Intern" }),
      opp({ source_ref: "APP-020", employer: "Southport", role_title: "Finance Intern" }),
      opp({ source_ref: "APP-021", employer: "Other Co", role_title: "Data Analyst Intern" }),
    ];
    const d = nearDuplicates(rows).map((x) => [x.a.source_ref, x.b.source_ref].sort().join("|"));
    expect(d).toContain("APP-004|APP-038");
    expect(d).toContain("APP-013|APP-019");
    expect(d.some((x) => x.includes("APP-020"))).toBe(false);
    expect(d.some((x) => x.includes("APP-021"))).toBe(false);
  });
  it("groups TikTok and ByteDance and counts only confirmed submissions", () => {
    const rows = [
      opp({ employer: "TikTok", role_title: "A", submission_state: "submitted" }),
      opp({ employer: "ByteDance", role_title: "B", research_stage: "cv_drafted" }),
      opp({ employer: "TikTok", role_title: "C" }),
    ];
    const g = groupCounts(rows).find((x) => x.group === "bytedance");
    expect(g?.total).toBe(3);
    expect(g?.submitted).toBe(1);
    expect(g?.employers.sort()).toEqual(["ByteDance", "TikTok"]);
  });
});

/* ---------- fact review semantics ---------- */
describe("fact review helpers", () => {
  it("review states have labels and markers are retired from source_ref handling", () => {
    expect(Object.keys(REVIEW_STATE_LABEL).sort()).toEqual(["accepted", "edited", "left_unverified", "pending", "rejected"]);
    expect(REVIEW_STATE_LABEL.rejected.tone).toBe("danger");
  });
  it("groups professional vs academic vs education", () => {
    expect(factGroup(fact({ category: "experience", claim: "[PROFESSIONAL] Analyst at Acme" }))).toBe("professional");
    expect(factGroup(fact({ category: "skill", claim: "[ACADEMIC] Python (course exercise)" }))).toBe("academic");
    expect(factGroup(fact({ category: "education", claim: "MSc, university" }))).toBe("education");
  });
  it("flags quantified achievements and excluded exercises; evidence class follows trust", () => {
    expect(needsStrongerEvidence(fact({ category: "achievement", claim: "Grew revenue 25%" }))).toBe(true);
    expect(needsStrongerEvidence(fact({ category: "achievement", claim: "Led a team" }))).toBe(false);
    expect(mentionsExcludedExercise(`Built ${EXCLUDED_EXERCISES[0]} pricing model`)).toBe(true);        // names live in the code only
    expect(mentionsExcludedExercise(`${EXCLUDED_EXERCISES[2].toUpperCase()} prototype`)).toBe(true);
    expect(mentionsExcludedExercise("Analyst at Acme")).toBe(false);
    expect(evidenceClassOf(fact({ category: "skill", claim: "x", trust: "cv_reported", evidence_class: "T3" }))).toBe("T3");
  });
  it("review schema: accept may carry a document; unknown decisions rejected", () => {
    expect(factReviewSchema.safeParse({ fact_id: crypto.randomUUID(), decision: "accept", document_id: crypto.randomUUID() }).success).toBe(false); // document without a reviewed excerpt
    expect(factReviewSchema.safeParse({ fact_id: crypto.randomUUID(), decision: "accept", document_id: crypto.randomUUID(), excerpt: "Grew partner revenue 25% at Acme by launching a referral programme" }).success).toBe(true);
    expect(factReviewSchema.safeParse({ fact_id: crypto.randomUUID(), decision: "accept" }).success).toBe(true); // owner attestation needs no excerpt
    expect(factReviewSchema.safeParse({ fact_id: crypto.randomUUID(), decision: "auto_verify" }).success).toBe(false);
  });
});

/* ---------- eligibility checklist ---------- */
describe("eligibility checklist E1–E11", () => {
  it("defaults to needs_review and never confirms without evidence type and date", () => {
    expect(eligibilityItemSchema.parse({}).status).toBe("needs_review");
    expect(eligibilityItemSchema.safeParse({ status: "owner_confirmed" }).success).toBe(false);
    expect(eligibilityItemSchema.safeParse({ status: "owner_confirmed", evidence_type: "owner_attestation" }).success).toBe(false);
    expect(eligibilityItemSchema.safeParse({ status: "owner_confirmed", evidence_type: "owner_attestation", confirmed_on: "2026-10-26" }).success).toBe(true);
    expect(eligibilityItemSchema.safeParse({ status: "owner_confirmed", evidence_type: "official_source", confirmed_on: "2026-10-26", source: "" }).success).toBe(false);
  });
  it("checklist requires exactly E1–E11 keys", () => {
    const all = Object.fromEntries(["E1", "E2", "E3", "E4", "E5", "E6", "E7", "E8", "E9", "E10", "E11"].map((k) => [k, {}]));
    expect(eligibilityChecklistSchema.safeParse(all).success).toBe(true);
    expect(eligibilityChecklistSchema.safeParse({ ...all, E12: {} }).success).toBe(false);
  });
});

/* ---------- uploads and history actions ---------- */
describe("upload kinds", () => {
  it("accepts images only as application receipts", () => {
    const base = { size_bytes: 1000, label: "" };
    expect(uploadRequestSchema.safeParse({ ...base, kind: "application_receipt", content_type: "image/png" }).success).toBe(true);
    expect(uploadRequestSchema.safeParse({ ...base, kind: "original_cv", content_type: "image/png" }).success).toBe(false);
    expect(uploadRequestSchema.safeParse({ ...base, kind: "prior_tailored_cv", content_type: "application/pdf" }).success).toBe(true);
    expect(uploadRequestSchema.safeParse({ ...base, kind: "eligibility_document", content_type: "application/pdf" }).success).toBe(true);
  });
});

describe("history validation", () => {
  const id = crypto.randomUUID();
  it("submission needs a receipt or a dated attestation with text", () => {
    expect(recordSubmissionSchema.safeParse({ id, submitted_on: "2026-09-01" }).success).toBe(false);
    expect(recordSubmissionSchema.safeParse({ id, submitted_on: "2026-09-01", attest: true, attestation_text: "short" }).success).toBe(false);
    expect(recordSubmissionSchema.safeParse({ id, submitted_on: "2026-09-01", attest: true, attestation_text: "Submitted via portal, confirmation e-mail received." }).success).toBe(true);
    expect(recordSubmissionSchema.safeParse({ id, submitted_on: "2026-09-01", evidence_document_id: crypto.randomUUID() }).success).toBe(true);
  });
  it("links require https URLs and well-formed canonical keys", () => {
    expect(linkOpportunitySchema.safeParse({ id, posting_url: "http://x.test/j" }).success).toBe(false);
    expect(linkOpportunitySchema.safeParse({ id, posting_url: "https://x.test/j", canonical_key: "greenhouse:acme:123" }).success).toBe(true);
    expect(linkOpportunitySchema.safeParse({ id, canonical_key: "bad key with spaces" }).success).toBe(false);
  });
  it("progress states are closed-set; query parsing ignores junk", () => {
    expect(setProgressSchema.safeParse({ id, state: "interview", occurred_on: "2026-10-01" }).success).toBe(true);
    expect(setProgressSchema.safeParse({ id, state: "hired!" }).success).toBe(false);
    const q = parseHistoryQuery({ q: "acme", submission_state: "nonsense", research_stage: "cv_drafted" });
    expect(q.q).toBe("acme");
    expect(q.submission_state).toBeUndefined();
    expect(q.research_stage).toBe("cv_drafted");
  });
});

/* ---------- trust ladder: a CV match is never independent corroboration ---------- */
import { corroborationOf, documentCompatibility, excerptStatesClaim, expectedCorroboration, relevantDocumentKinds, stillNeedsStrongerEvidence, EVIDENCE_DOCUMENT_KINDS } from "@/lib/profile/review";
const factCorroboration = documentCompatibility;
describe("trust ladder (claim-specific)", () => {
  const q = fact({ category: "achievement", claim: "Grew revenue 25%", trust: "document_backed", evidence_document_id: "d" } as Partial<EvidenceFactRow> & { claim: string; category: EvidenceFactRow["category"] });
  const edu = fact({ category: "education", claim: "MSc, university", trust: "document_backed", evidence_document_id: "d" } as Partial<EvidenceFactRow> & { claim: string; category: EvidenceFactRow["category"] });
  it("a CV only proves the CV states it; a transcript corroborates education, never a business achievement", () => {
    expect(corroborationOf(q, "original_cv")).toBe("cv_match");
    expect(corroborationOf(edu, "original_cv")).toBe("cv_match");
    expect(corroborationOf(q, "transcript")).toBe("none");
    expect(factCorroboration("achievement", "Grew revenue 25%", "transcript")).toBeNull();
    // pre-005 display: a compatible third-party document is only ever "partial" — the contents were not reviewed
    expect(corroborationOf(edu, "transcript")).toBe("partial");
    expect(corroborationOf(edu, "eligibility_document")).toBe("partial");
    expect(corroborationOf(edu, "transcript", "independent")).toBe("independent"); // explicit stored value
    expect(corroborationOf({ ...edu, corroboration: "independent" }, "transcript")).toBe("independent"); // Migration 005 column is authoritative
    expect(corroborationOf({ ...edu, corroboration: "partial" }, "transcript")).toBe("partial");
    expect(corroborationOf({ ...edu, corroboration: "none" }, "transcript")).toBe("none"); // stored 'none' = incompatible pairing from the backfill
    expect(corroborationOf({ ...edu, corroboration: undefined }, "transcript")).toBe("partial"); // no stored value: never more than partial
    expect(factCorroboration("education", "MSc", "transcript")).toBe("independent"); // ceiling only
    expect(factCorroboration("skill", "[ACADEMIC] Python (course exercise)", "transcript")).toBe("independent");
    expect(factCorroboration("skill", "[PROFESSIONAL] Python", "transcript")).toBeNull();
    expect(corroborationOf(q, "portfolio")).toBe("partial");
    expect(factCorroboration("achievement", "x", "portfolio")).toBe("supporting_document");
    expect(factCorroboration("education", "MSc", "portfolio")).toBeNull();
    expect(corroborationOf(q, "third_party_letter")).toBe("partial");
    expect(factCorroboration("achievement", "x", "third_party_letter")).toBe("independent");
    expect(factCorroboration("education", "MSc", "third_party_letter")).toBeNull();
    expect(corroborationOf({ ...q, trust: "owner_attested" }, "original_cv")).toBe("none");
    expect(corroborationOf({ ...q, evidence_document_id: null }, "original_cv")).toBe("none");
  });
  it("offers only relevant document kinds per claim", () => {
    expect(relevantDocumentKinds(q)).toEqual(["original_cv", "portfolio", "third_party_letter"]);
    expect(relevantDocumentKinds(edu)).toEqual(["original_cv", "transcript", "eligibility_document"]);
  });
  it("keeps the stronger-evidence flag on quantified achievements until independent corroboration", () => {
    expect(stillNeedsStrongerEvidence(q, "cv_match")).toBe(true);
    expect(stillNeedsStrongerEvidence(q, "none")).toBe(true);
    expect(stillNeedsStrongerEvidence(q, "supporting_document")).toBe(true);
    expect(stillNeedsStrongerEvidence(q, corroborationOf(q, "transcript"))).toBe(true); // irrelevant document never clears it
    expect(stillNeedsStrongerEvidence(q, "independent")).toBe(false);
    expect(stillNeedsStrongerEvidence({ ...q, claim: "Led a team" }, "none")).toBe(false);
  });
  it("tailored CVs are never evidence kinds; third_party_letter is an upload kind now", () => {
    expect((EVIDENCE_DOCUMENT_KINDS as readonly string[]).includes("prior_tailored_cv")).toBe(false);
    expect(uploadRequestSchema.safeParse({ size_bytes: 1000, label: "", kind: "third_party_letter", content_type: "application/pdf" }).success).toBe(true);
    expect(uploadRequestSchema.safeParse({ size_bytes: 1000, label: "", kind: "third_party_letter", content_type: "image/png" }).success).toBe(false);
    expect((EVIDENCE_DOCUMENT_KINDS as readonly string[]).includes("application_receipt")).toBe(false);
  });
});

/* ---------- evidence integrity: compatibility is not corroboration ---------- */
describe("evidence integrity (mirror of review_fact decision table)", () => {
  const q = { category: "achievement" as const, claim: "[PROFESSIONAL] Grew partner revenue 25% at Acme in 2025" };
  const ok = { excerpt: "We confirm that during 2025 the candidate grew partner revenue by 25% at Acme, leading the referral programme.", value_confirmed: true, period_confirmed: true, scope_confirmed: true };
  it("deterministic figure and year checks", () => {
    expect(excerptStatesClaim(q.claim, ok.excerpt)).toEqual({ value: true, period: true, figures: ["25%"], years: ["2025"] });
    expect(excerptStatesClaim(q.claim, "grew partner revenue by 15% in 2025").value).toBe(false);
    expect(excerptStatesClaim(q.claim, "grew partner revenue by 25% in FY2024").period).toBe(false);
    expect(excerptStatesClaim(q.claim, "grew partner revenue by 25%").period).toBe(true);
    expect(excerptStatesClaim("Handled SGD 1,200,000 in volume", "volume of SGD1200000 monthly").value).toBe(true);
    expect(excerptStatesClaim("Led a team of analysts", "led the analyst team").value).toBe(true);
  });
  it("irrelevant letter, wrong value, wrong period, employment-only letter, transcript → never independent", () => {
    expect(expectedCorroboration(q, "third_party_letter", { ...ok, excerpt: "We confirm the candidate was employed as Partnerships Analyst from Jan 2024 to Dec 2025." }).result).toBeNull();
    expect(expectedCorroboration(q, "third_party_letter", { ...ok, excerpt: "During 2025 the candidate grew partner revenue by 15% at Acme." }).result).toBeNull();
    expect(expectedCorroboration(q, "third_party_letter", { ...ok, excerpt: "In FY2024 the candidate grew partner revenue by 25% at Acme." }).result).toBeNull();
    expect(expectedCorroboration(q, "third_party_letter", { ...ok, excerpt: "We confirm employment from Jan 2024 to Dec 2025 as Partnerships Analyst.", value_confirmed: false }).result).toBe("partial");
    expect(expectedCorroboration(q, "transcript", ok).result).toBeNull();
    expect(expectedCorroboration(q, "original_cv", ok).result).toBe("cv_match");
    expect(expectedCorroboration(q, "third_party_letter", { ...ok, scope_confirmed: false }).result).toBe("partial");
    expect(expectedCorroboration(q, "third_party_letter", { ...ok, excerpt: "25%" }).result).toBeNull();
  });
  it("correct claim-specific evidence with explicit owner review → independent; warning clears only then", () => {
    expect(expectedCorroboration(q, "third_party_letter", ok).result).toBe("independent");
    expect(stillNeedsStrongerEvidence(q, "partial")).toBe(true);
    expect(stillNeedsStrongerEvidence(q, "cv_match")).toBe(true);
    expect(stillNeedsStrongerEvidence(q, "independent")).toBe(false);
  });
});

describe("career brief merge (Observation E: MERGE, never overwrite)", async () => {
  const { mergeCareerBrief, mergeBriefPatch, assertNoReservedKeys, droppedKeys, CAREER_BRIEF_FORM_KEYS, RESERVED_BRIEF_KEYS } = await import("@/lib/profile/brief");
  const { careerBriefSchema } = await import("@/lib/validation/profile");
  const imported = {
    education: [{ school: "university", programme: "MSc" }], positioning: "growth", school_rules: { credit_bearing: true },
    work_auth: "reported: pass type X (unconfirmed)", internship_window_reported: "Jan–Jul 2027", credit_bearing_minimum_weeks_reported: 24,
    preferred_duration_months: 6, targeting: { tracks: ["growth"] },
  };
  const checklist = { eligibility_checklist: { E8: { status: "owner_confirmed", evidence_type: "owner_attestation", confirmed_on: "2026-10-28" } }, eligibility_checklist_saved_on: "2026-10-28" };
  const form = (over: Partial<Record<string, unknown>> = {}) => careerBriefSchema.parse({ target_market: "Singapore", target_start: "2027-01", target_duration_months: 6, tracks: ["growth"], excluded_tracks: [], preferred_companies: ["Acme"], excluded_companies: [], notes: "n", ...over });

  it("keeps every imported-context and checklist key when the brief form is saved (version 2 would have kept version 1's keys)", () => {
    const latest = { ...imported, ...checklist };
    const merged = mergeCareerBrief(latest, form());
    expect(droppedKeys(latest, merged)).toEqual([]);
    for (const k of Object.keys(imported)) expect(merged[k]).toEqual((imported as Record<string, unknown>)[k]);
    expect(merged.eligibility_checklist).toEqual(checklist.eligibility_checklist);
    expect(merged.tracks).toEqual(["growth"]); expect(merged.preferred_companies).toEqual(["Acme"]);
  });
  it("explicitly edited and explicitly cleared form fields take the owner's new values", () => {
    const latest = { ...imported, tracks: ["old"], notes: "old note", preferred_companies: ["Old Co"], target_duration_months: 3 };
    const merged = mergeCareerBrief(latest, form({ tracks: [], notes: "", preferred_companies: [], target_duration_months: null }));
    expect(merged.tracks).toEqual([]); expect(merged.notes).toBe(""); expect(merged.preferred_companies).toEqual([]); expect(merged.target_duration_months).toBeNull();
    expect(merged.education).toEqual(imported.education);
  });
  it("a form field left undefined (optional, missing) keeps the latest stored value rather than deleting it", () => {
    const latest = { ...imported, target_duration_months: 6 };
    const merged = mergeCareerBrief(latest, form({ target_duration_months: undefined }));
    expect(merged.target_duration_months).toBe(6);
  });
  it("repeated saves are stable: brief → checklist → brief → checklist never discards an unrelated field", () => {
    let latest: Record<string, unknown> = { ...imported };
    latest = mergeCareerBrief(latest, form({ notes: "first" }));
    latest = mergeBriefPatch(latest, checklist);
    latest = mergeCareerBrief(latest, form({ notes: "second", tracks: ["ai"] }));
    latest = mergeBriefPatch(latest, { eligibility_checklist: { E8: { status: "needs_review", evidence_type: "none" } }, eligibility_checklist_saved_on: "2026-10-29" });
    expect(Object.keys(latest).sort()).toEqual([...Object.keys(imported), ...CAREER_BRIEF_FORM_KEYS, ...RESERVED_BRIEF_KEYS].sort());
    expect(latest.notes).toBe("second"); expect(latest.tracks).toEqual(["ai"]); expect(latest.positioning).toBe("growth");
    expect((latest.eligibility_checklist as Record<string, unknown>).E8).toEqual({ status: "needs_review", evidence_type: "none" });
  });
  it("does not reach back to older versions: a key absent from the latest version stays absent (no silent restore)", () => {
    const v1 = { ...imported }; const v4 = { tracks: ["growth"], notes: "x" };
    const merged = mergeCareerBrief(v4, form());
    expect("education" in merged).toBe(false); expect("work_auth" in merged).toBe(false);
    expect(droppedKeys(v4, merged)).toEqual([]); void v1;
  });
  it("imported work_auth / school_rules stay brief context and are never read as confirmed eligibility", () => {
    const merged = mergeCareerBrief({ ...imported }, form());
    expect(merged.work_auth).toBe("reported: pass type X (unconfirmed)");
    // hard statuses are columns written only by set_profile_eligibility; the brief carries no such field
    expect("work_auth_status" in merged).toBe(false); expect("school_eligibility_status" in merged).toBe(false);
    expect(eligibilityChecklistSchema.safeParse(merged.eligibility_checklist ?? {}).success).toBe(false); // an empty checklist is not a confirmation
  });
  it("the brief form cannot write checklist keys (strict schema + reserved-key guard)", () => {
    expect(careerBriefSchema.safeParse({ target_market: "Singapore", eligibility_checklist: {} }).success).toBe(false);
    expect(() => assertNoReservedKeys({ eligibility_checklist: {} })).toThrow(/cannot be written/);
    expect(() => assertNoReservedKeys({ notes: "ok" })).not.toThrow();
  });
  it("merging with no latest version yields exactly the form content", () => {
    expect(mergeCareerBrief(null, form())).toEqual(form());
  });
});
