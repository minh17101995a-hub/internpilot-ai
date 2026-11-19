// InternPilot CV template "ats-a4-v1": the builder approved for the owner's earlier CVs (Nov 2026).
// One column, A4, 0.5 inch margins, Arial 10 pt body, real list bullets, dates on a right-aligned tab stop.
// No tables, images or text boxes. Content comes only from the JSON file; this script writes no text of its own
// except the four fixed section headings. Changing this file changes the template hash recorded with every CV.
// usage: node build_cv.js <content.json> '<cfg json>' <out.docx>
const fs = require("fs");
const { Document, Packer, Paragraph, TextRun, Tab, TabStopType, AlignmentType, LevelFormat, BorderStyle, LineRuleType } = require("docx");
const c = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const cfg = JSON.parse(process.argv[3] || "{}");
const FONT = "Arial";
const BODY = cfg.body || 20;            // half-points: 20 = 10pt
const LINE = cfg.line || 276;           // 240 = single, 276 = 1.15
const MARGIN = cfg.margin || 720;       // 0.5 inch
const PAGE_W = 11906, PAGE_H = 16838;   // A4 in DXA
const TEXT_W = PAGE_W - 2 * MARGIN;
const run = (text, o = {}) => new TextRun({ text, font: FONT, size: BODY, ...o });
const tabRun = (text, o = {}) => new TextRun({ children: [new Tab(), text], font: FONT, size: BODY, ...o });
const rightTab = [{ type: TabStopType.RIGHT, position: TEXT_W }];
const sp = (before, after) => ({ before, after, line: LINE, lineRule: LineRuleType.AUTO });

const heading = (text) => new Paragraph({
  children: [new TextRun({ text, font: FONT, size: BODY + 1, bold: true })],
  spacing: sp(cfg.secBefore ?? 120, 40), keepNext: true,
  border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: "000000", space: 1 } },
});
const orgLine = (org, detail, dates, before = 40) => new Paragraph({
  children: [run(org, { bold: true }), run(detail || ""), ...(dates ? [tabRun(dates)] : [])],
  tabStops: rightTab, spacing: sp(before, 0), keepNext: true,
});
const roleLine = (title, dates, bold = true, before = 0) => new Paragraph({
  children: [run(title, { bold }), tabRun(dates)],
  tabStops: rightTab, spacing: sp(before, 0), keepNext: true,
});
const bullet = (children) => new Paragraph({
  children, numbering: { reference: "bullets", level: 0 }, spacing: sp(0, 0),
});

const body = [];
body.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: sp(0, 20),
  children: [new TextRun({ text: c.name, font: FONT, size: cfg.name || 30, bold: true })] }));
body.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: sp(0, 0), children: [run(c.contact)] }));
body.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: sp(0, 0), children: [run(c.availability)] }));

body.push(heading("SUMMARY"));
body.push(new Paragraph({ spacing: sp(0, 0), children: [run(c.summary)] }));

body.push(heading("EDUCATION"));
c.education.forEach((e, i) => {
  body.push(orgLine(e.org, e.detail, null, i === 0 ? 0 : 40));
  body.push(new Paragraph({ spacing: sp(0, 0), children: [run(e.line + " | " + e.dates)] }));
});

const sections = {
  projects: () => {
    body.push(heading(c.projectsHeading || "SELECTED AI AND ANALYTICS PROJECTS"));
    c.projects.forEach((p, i) => {
      body.push(orgLine(p.org, p.detail, p.dates, i === 0 ? 0 : 40));
      p.bullets.forEach((b) => body.push(bullet([run(b)])));
    });
  },
  experience: () => {
    body.push(heading("EXPERIENCE"));
    c.experience.forEach((x, i) => {
      body.push(orgLine(x.org, x.detail, x.dates, i === 0 ? 0 : 40));
      x.roles.forEach((r, j) => {
        body.push(roleLine(r.title, r.dates, true, j === 0 ? 0 : (cfg.roleBefore ?? 20)));
        r.bullets.forEach((b) => body.push(bullet([run(b)])));
      });
    });
  },
};
(c.order || ["projects", "experience"]).forEach((k) => sections[k]());

body.push(heading("SKILLS"));
c.skills.forEach(([k, v]) => body.push(bullet([run(k + ": ", { bold: true }), run(v)])));

const doc = new Document({
  creator: c.name, title: c.name + " - Resume", description: "Resume", lastModifiedBy: c.name,
  styles: { default: { document: { run: { font: FONT, size: BODY }, paragraph: { spacing: { line: LINE, lineRule: LineRuleType.AUTO, before: 0, after: 0 } } } } },
  numbering: { config: [{ reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
    style: { paragraph: { indent: { left: 284, hanging: 170 } }, run: { font: FONT } } }] }] },
  sections: [{ properties: { page: { size: { width: PAGE_W, height: PAGE_H }, margin: { top: cfg.top || MARGIN, bottom: cfg.bottom || MARGIN, left: MARGIN, right: MARGIN } } }, children: body }],
});
Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(process.argv[4] || "out.docx", buf); console.log("docx written", buf.length); });
