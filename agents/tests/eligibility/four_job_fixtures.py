"""SANITISED local reconstructions of the four Round-2 / final-review jobs (2026-10-30), for regression and the
before/after comparison. They are NOT the real postings: each contains only short phrases already present as bounded
excerpts in the committed evidence (checklists/evidence/p3b_review_four_20261030.txt) plus synthetic filler, so the
same defects (D1–D6) reproduce. The profile and facts are synthetic: same structure as the hosted profile (candidate
gates unconfirmed, E8 attested with an anticipated July 2027 graduation, one excluded-track label), no real claims.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from internpilot.eligibility.types import ChecklistItem, Fact, Job, ProfileSnapshot

NOW = datetime(2026, 10, 28, 16, 0, tzinfo=UTC)
SEEN = NOW - timedelta(days=2)

SWE_JD = """Who we are
Stripe is a financial infrastructure platform for businesses. Millions of companies use Stripe to accept payments.
Recent intern projects include expanding Stripe's Payments Foundation Model capabilities to improve generalization.
And our significant advances in risk and fraud infrastructure over many years are making the internet safer.
What you'll do
- Write high quality code and ship it to production.
- Collaborate with other engineers and cross-functional stakeholders to proactively seek and incorporate feedback.
We work mostly in Ruby, Java, Javascript, Go, and Scala.
Who you are
- Demonstrated interest in computer science through pursuit of a Bachelor's or Master's degree in computer science, math, or a related discipline.
- Experience writing high quality code in any programming language.
We help people and teams in every program grow; the best year for new users and products."""

IRE_JD = """Who we are
Stripe is a financial infrastructure platform for businesses.
And our significant advances in risk and fraud infrastructure over many years are making the internet safer.
Recent intern projects include building models to detect anomalies in financial data, improving reconciliation tooling, or streamlining certificate management workflows.
What you'll do
- Your work goes to production and has meaningful impact to Stripe's payment operations.
- Collaborate with other engineers and cross-functional stakeholders to proactively seek and incorporate feedback.
We work mostly in Ruby, Go, and Python.
Who you are
- Demonstrated interest in computer science through pursuit of a Bachelor's, Master's, or PhD degree in computer science, information systems, data science, or a related field.
- Familiarity with SQL and working with data, either through coursework or projects.
- Familiarity with developer tooling (e.g. git)
- Interest in areas like data engineering, systems debugging, or financial data analysis.
We help people and teams in every program grow; the best year for new users and products in each market."""

FDA_JD = """Who we are
Stripe is a financial infrastructure platform for businesses.
And our significant advances in risk and fraud infrastructure over many years are making the internet safer.
The APAC Payments TechOps team ensures the accuracy of financial data across Stripe's payment flows and needs analysts who can investigate discrepancies.
What you'll do
- Analyze data by writing queries and examining data quality, reconciliation accuracy, or cost structures across Stripe's payment flows.
- In this role you will work with real financial data, gain experience in payments data analysis and operational problem-solving, and have opportunities to present your work.
- Collaborate with engineers, product managers, and finance stakeholders to seek and incorporate feedback on your work.
Example projects include building data quality checks for payment flows, creating dashboards to surface aging balance trends, automating compliance reports.
Every intern has a manager, and every project is part of the team's roadmap and will directly help Stripe's mission.
We work mostly in SQL, Python, and Ruby.
Who you are
- Demonstrated interest in quantitative analysis through pursuit of a Bachelor's, Master's, or PhD degree in computer science, data science, finance, economics, information systems, or a related field.
- Familiarity with SQL and querying relational databases, either through coursework or projects.
- Familiarity with developer tools (e.g. git) and data visualization."""

PALANTIR_JD = """A World-Changing Company
Palantir builds the world's leading software for data-driven decisions and operations.
Core Responsibilities
- Work across the stack to build product features for our customers.
- Collaborate with designers and product managers.
What We Value
- Strong engineering background, preferably in fields such as Computer Science, Mathematics, Software Engineering, or Physics.
- Familiarity with data structures, storage systems, cloud infrastructure, and other technical tools.
- Experience coding in programming languages, such as Java, C++, Python, JavaScript, or similar languages.
- You must be planning to graduate in late 2027 or 2028, and this should be your final internship before graduation.
Technologies We Use
- Varying languages, including Java and Go for backend and Typescript for frontend
- Open-source technologies like Cassandra, Spark, Elasticsearch, React, and Redux
- Industry-standard build tooling, including Gradle, Webpack, and GitHub
We help people grow; the best new users and products."""

JOBS = {
    "d7a1bcd1": Job("d7a1bcd1-sanitised", "Stripe", "Software Engineer, Intern", "open", "internship", "Singapore", "singapore", SWE_JD, SEEN, None),
    "5e17b52a": Job("5e17b52a-sanitised", "Stripe", "Integration Reliability Engineer Intern, Technical Operations", "open", "internship", "Singapore", "singapore", IRE_JD, SEEN, None),
    "93f77d25": Job("93f77d25-sanitised", "Stripe", "Financial Data Analyst Intern, Technical Operations", "open", "internship", "Singapore", "singapore", FDA_JD, SEEN, None),
    "5f6f071b": Job("5f6f071b-sanitised", "Palantir", "Software Engineer, Internship", "open", "internship", "Singapore, Singapore", "singapore", PALANTIR_JD, SEEN, None),
}

E8 = ChecklistItem("owner_confirmed", "owner_attestation", "2026-10-28", "Currently enrolled. Expected graduation: July 2027 (anticipated; subject to university confirmation).")
PROFILE = ProfileSnapshot(
    "synthetic-profile", 4, "unknown", "unknown", None, None,
    {"E1": ChecklistItem(), "E2": ChecklistItem(), "E3": ChecklistItem(), "E4": ChecklistItem(), "E5": ChecklistItem("needs_review"), "E8": E8},
    tracks=("AI Solutions & AI Implementation", "AI-enabled Product Operations", "Product Analytics & Growth Analytics", "Fintech & Payments Product Strategy"),
    excluded_tracks=("Pure Software Engineering / Backend Engineering", "Machine Learning Research / AI Algorithm Research"),
)

# synthetic facts: three grounded skills, one left-unverified, and generic experience facts that share only common
# words ("people", "program", "best", "year", "new", "users", "products", "growth", "market") with the postings (D6)
FACTS = [
    Fact("f-sql", "skill", "SQL [ACADEMIC] — synthetic", "self_reported", False, "pending", "none"),
    Fact("f-stake", "skill", "Stakeholder management [PROFESSIONAL] — synthetic", "self_reported", False, "pending", "none"),
    Fact("f-pay", "skill", "Payments product exposure [PROFESSIONAL] — synthetic", "self_reported", False, "pending", "none"),
    Fact("f-unver", "skill", "Prompt Engineering [ACADEMIC] — SYNTHETIC-UNVERIFIED-CLAIM", "self_reported", False, "left_unverified", "none"),
    *[Fact(f"f-gen-{i:02d}", "experience", text, "self_reported", False, "pending", "none") for i, text in enumerate([
        "Led people program for a regional team", "Ran a program with many pieces", "Program coordinator", "Customer growth in a new market, present",
        "Manager of a small team", "Growth initiatives", "Customer growth market opportunity", "Assembled pieces of a program", "Launched products",
        "Onboarded new users", "Scaled products volume", "Growth lead", "Platform growth for users", "Best year award"])],
]
