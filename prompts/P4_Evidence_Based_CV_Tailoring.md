# P4 — Evidence-Grounded Resume Tailor, QA & PDF/DOCX (Claude Code)

Implement ONLY truthful job-specific application documents. Review `CLAUDE.md`, CV requirements, data model, `contracts/resume_package.schema.json`, P3 deliverables and owner-verified fact evidence. Use synthetic profile and jobs until private verified candidate data exists.

## Build
1. JD requirements extractor outputs requirement IDs, importance and original text reference; map each proposed CV claim to one or more verified candidate evidence facts.
2. Tailoring engine selects/reorders/rephrases approved experiences for role family: (a) AI/Product Strategy, (b) AI Transformation, (c) Growth/Fintech Strategy; preserve dates, employers, positions, metrics, education, titles.
3. Implement evidence mapping per bullet: `bullet_text -> evidence_fact_ids -> original_source_ref -> JD requirement`. Unsupported content is QA failure, not acceptable after automatic correction without evidence.
4. Generate one ATS-compatible DOCX and text-selectable PDF per job, using deterministic templates; aim 1 page when it remains accurate, otherwise allow 2 pages. Avoid layout hacks, hidden keyword stuffing, images-heavy designs.
5. Quality gates: required verified facts, no novel numeric claim, accurate timeline, correct role, spellcheck, no overlapping PDF elements and file readable. Save structured QA report.
6. Persist immutable `resume_versions` with version, PDF/DOCX private storage keys and SHA-256. A content change always creates a new version, never overwrites approved file bytes.
7. Optional short cover letter supported with same fact-provenance checking; default disabled if JD does not require it.
8. Add JD-CV preview panel and download links with authenticated signed short-lived URLs. Never public URL or commit actual CV.

## Tests / acceptance
- T09–T11, T29, T32.
- Use three synthetic roles with materially different JD needs; produce distinct resumes.
- At least one adversarial fixture requests fabricated growth numbers: QA blocks output.
- PDF selectable text and render inspected, no clipping/overlap.
- No generated candidate claim without a verified evidence ID.
- No sends, emails to employers, or forms submitted.

## Deliver
CV examples with synthetic data only, PDF screenshots, exact QA & command output, provenance validation report, P5 handoff; stop at P4.
