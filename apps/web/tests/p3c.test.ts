import { describe, expect, it } from "vitest";
import { buildChecklistFromForm, EVIDENCE_GUIDANCE, itemState, ruleDefaults } from "@/lib/profile/evidence";
import { mergeBriefPatch } from "@/lib/profile/brief";
import { ELIGIBILITY_ITEMS, eligibilityChecklistSchema, eligibilityItemSchema, weeksFrom } from "@/lib/validation/profile";

/* P3-C (C2–C4): synthetic data only; no hosted calls. */
function form(fields: Record<string, string>): FormData {
  const fd = new FormData();
  for (const [id] of ELIGIBILITY_ITEMS) { fd.set(`${id}.status`, "needs_review"); fd.set(`${id}.evidence_type`, "none"); }
  for (const [k, v] of Object.entries(fields)) fd.set(k, v);
  return fd;
}

describe("evidence state mirrors the engine", () => {
  it("matches every engine state vector", () => {
    expect(EVIDENCE_GUIDANCE.state_vectors.length).toBe(48);
    for (const v of EVIDENCE_GUIDANCE.state_vectors) {
      const s = itemState({ status: v.status, evidence_type: v.evidence_type, document_id: v.has_document ? "00000000-0000-4000-8000-000000000000" : "", source: v.has_source ? "ref" : "" });
      expect(s, JSON.stringify(v)).toBe(v.state);
    }
  });
  it("attestation and references never become confirmed on their own", () => {
    expect(itemState({ status: "owner_confirmed", evidence_type: "owner_attestation" })).toBe("owner_attested");
    expect(itemState({ status: "owner_confirmed", evidence_type: "official_source" })).toBe("owner_attested");
    expect(itemState({ status: "needs_review", evidence_type: "official_source", source: "university page" })).toBe("documented");
    expect(itemState({})).toBe("missing");
    expect(EVIDENCE_GUIDANCE.state_labels.documented).toMatch(/counts for nothing/);
  });
  it("guidance never promises eligibility", () => {
    expect(EVIDENCE_GUIDANCE.disclaimer).toMatch(/never guarantees eligibility/);
    for (const g of Object.values(EVIDENCE_GUIDANCE.items)) {
      expect(g.cannot.length).toBeGreaterThan(10);
      expect(`${g.clarifies} ${g.cannot}`.toLowerCase()).not.toMatch(/will pass|guarantee[sd]? (a )?pass|makes you eligible/);
    }
  });
});

describe("structured fields (C2)", () => {
  it("normalises the E4 rule from its source unit, with boundaries", () => {
    expect(weeksFrom("months", 6)).toBe(26);
    expect(weeksFrom("months", 3)).toBe(13);
    expect(weeksFrom("weeks", 12)).toBe(12);
    const cl = buildChecklistFromForm(form({ "E4.status": "owner_confirmed", "E4.evidence_type": "official_source", "E4.source": "university policy", "E4.confirmed_on": "2026-10-31",
      "E4.rule_source_unit": "months", "E4.rule_source_min": "3", "E4.rule_source_max": "6", "E4.rule_wording": "3 to 6 months" }));
    expect(cl.E4).toMatchObject({ rule_source_unit: "months", rule_source_min: 3, rule_source_max: 6, allowed_min_weeks: 13, allowed_max_weeks: 26, rule_wording: "3 to 6 months" });
    expect(eligibilityChecklistSchema.safeParse(cl).success).toBe(true);
  });
  it("rejects invalid or unsupported rules", () => {
    const base = { status: "owner_confirmed", evidence_type: "official_source", source: "university policy", confirmed_on: "2026-10-31" };
    expect(eligibilityItemSchema.safeParse({ ...base, rule_source_unit: "weeks", rule_source_min: 26, rule_source_max: 12 }).success).toBe(false);
    expect(eligibilityItemSchema.safeParse({ ...base, rule_source_unit: "months", rule_source_min: 1, rule_source_max: 25 }).success).toBe(false); // > 104 weeks
    expect(eligibilityItemSchema.safeParse({ ...base, rule_source_min: 12 }).success).toBe(false); // no unit
    expect(eligibilityItemSchema.safeParse({ status: "owner_confirmed", evidence_type: "owner_attestation", confirmed_on: "2026-10-31", rule_source_unit: "weeks", rule_source_min: 12 }).success).toBe(false);
    expect(eligibilityItemSchema.safeParse({ ...base, rule_source_unit: "weeks", rule_source_min: 12, rule_source_max: 26 }).success).toBe(true);
  });
  it("E5 hours are optional and bounded", () => {
    expect(buildChecklistFromForm(form({})).E5.hours_per_week).toBeUndefined();
    expect(buildChecklistFromForm(form({ "E5.hours_per_week": "40" })).E5.hours_per_week).toBe(40);
    expect(eligibilityItemSchema.safeParse({ hours_per_week: 90 }).success).toBe(false);
    expect(eligibilityItemSchema.safeParse({ hours_per_week: "" }).success).toBe(true);
  });
  it("E8 provenance: university-confirmed needs a referenced document or source and the month", () => {
    const att = { status: "owner_confirmed", evidence_type: "owner_attestation", confirmed_on: "2026-10-31", expected_graduation: "2027-07" };
    expect(eligibilityItemSchema.safeParse({ ...att, graduation_provenance: "anticipated" }).success).toBe(true);
    expect(eligibilityItemSchema.safeParse({ ...att, graduation_provenance: "university_confirmed" }).success).toBe(false);
    expect(eligibilityItemSchema.safeParse({ ...att, evidence_type: "document", graduation_provenance: "university_confirmed" }).success).toBe(false); // no reference
    expect(eligibilityItemSchema.safeParse({ ...att, evidence_type: "document", source: "registrar letter", graduation_provenance: "university_confirmed" }).success).toBe(true);
    expect(eligibilityItemSchema.safeParse({ ...att, expected_graduation: "2027-13" }).success).toBe(false);
  });
  it("item-specific fields stay on their item", () => {
    const cl = buildChecklistFromForm(form({}));
    expect(eligibilityChecklistSchema.safeParse({ ...cl, E1: { ...cl.E1, hours_per_week: 10 } }).success).toBe(false);
    expect(eligibilityChecklistSchema.safeParse({ ...cl, E2: { ...cl.E2, rule_source_unit: "weeks", rule_source_min: 12 } }).success).toBe(false);
  });
});

describe("saves preserve data (C4)", () => {
  it("missing / unknown statuses stay as they are; nothing is upgraded", () => {
    const cl = eligibilityChecklistSchema.parse(buildChecklistFromForm(form({ "E1.evidence_type": "official_source", "E1.source": "MOM page" })));
    expect(cl.E1.status).toBe("needs_review");
    expect(itemState(cl.E1)).toBe("documented");
    for (const [id] of ELIGIBILITY_ITEMS) if (id !== "E1") expect(cl[id].status).toBe("needs_review");
  });
  it("pre-P3-C items keep exactly their shape; no new keys appear when unused", () => {
    const cl = buildChecklistFromForm(form({ "E8.status": "owner_confirmed", "E8.evidence_type": "owner_attestation", "E8.confirmed_on": "2026-10-28", "E8.note": "synthetic note" }));
    expect(Object.keys(cl.E8).sort()).toEqual(["confirmed_on", "document_id", "evidence_type", "note", "source", "status"]);
    expect(Object.keys(cl.E4).sort()).toEqual(["confirmed_on", "document_id", "evidence_type", "note", "source", "status"]);
  });
  it("a legacy E4 rule in weeks is pre-filled, so a re-save keeps it", () => {
    expect(ruleDefaults({ allowed_min_weeks: 12, allowed_max_weeks: 26 })).toEqual({ unit: "weeks", min: "12", max: "26" });
    expect(ruleDefaults({ rule_source_unit: "months", rule_source_min: 3, rule_source_max: 6, allowed_min_weeks: 13, allowed_max_weeks: 26 })).toEqual({ unit: "months", min: "3", max: "6" });
  });
  it("a checklist save keeps every unrelated career-brief key", () => {
    const latest = { target_market: "Singapore", tracks: ["A", "B"], education: "kept", eligibility_checklist: {} };
    const cl = eligibilityChecklistSchema.parse(buildChecklistFromForm(form({ "E5.hours_per_week": "20" })));
    const merged = mergeBriefPatch(latest, { eligibility_checklist: cl, eligibility_checklist_saved_on: "2026-10-31" });
    expect(merged).toMatchObject({ target_market: "Singapore", tracks: ["A", "B"], education: "kept", eligibility_checklist_saved_on: "2026-10-31" });
    expect((merged.eligibility_checklist as Record<string, Record<string, unknown>>).E5.hours_per_week).toBe(20);
  });
});
