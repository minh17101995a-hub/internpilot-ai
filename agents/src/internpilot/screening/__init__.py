"""InternPilot 2.0 screening layer: deterministic checks added on top of the P3-B eligibility engine.

`language` is the mandatory-language gate (G10); `requirements` holds the period, degree, technical-skill, work
authorisation, school, cohort, role and location checks; `relevance` is the five-dimension score; `decision` composes
them into one result per posting. Nothing here reads a database, calls a network or a model.
"""
