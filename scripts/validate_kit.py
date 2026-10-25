#!/usr/bin/env python3
"""Validate docs, JSON schema syntax, fixtures and contract checks. No network or secrets."""
from pathlib import Path
import json,sys
root=Path(__file__).resolve().parents[1]
errors=[]
required=['README.md','CLAUDE.md','00_START_WITH_P0.md','HUONG_DAN_BAT_DAU_VI.md',
'docs/01_PRD.md','docs/02_ARCHITECTURE.md','docs/03_DATA_MODEL.md',
'docs/04_AGENT_CONTRACTS.md','docs/05_TEST_PLAN.md','docs/06_SECURITY_AND_POLICY.md',
'docs/07_DEPLOY_RUNBOOK.md','docs/08_ROADMAP.md','docs/09_CANDIDATE_INPUT_CHECKLIST.md',
'docs/10_SOURCE_REFERENCES.md','db/migrations/001_initial.sql',
'contracts/job_record.schema.json','contracts/evaluation.schema.json',
'contracts/resume_package.schema.json','contracts/submission_result.schema.json']
for i in range(8):
 choices=list((root/'prompts').glob(f'P{i}_*.md'))
 if len(choices)!=1: errors.append(f'expected 1 prompt P{i}, found {len(choices)}')
for path in required:
 if not (root/path).is_file(): errors.append('missing '+path)
for p in root.rglob('*.json'):
 try: json.loads(p.read_text())
 except Exception as exc: errors.append(f'invalid JSON {p.relative_to(root)}: {exc}')
try:
 from jsonschema import Draft202012Validator,validate
 for p in (root/'contracts').glob('*.schema.json'):
  schema=json.loads(p.read_text()); Draft202012Validator.check_schema(schema)
 schema=json.loads((root/'contracts/job_record.schema.json').read_text())
 for j in json.loads((root/'fixtures/mock_jobs.json').read_text()): validate(j,schema)
 sub=json.loads((root/'contracts/submission_result.schema.json').read_text())
 validate(json.loads((root/'fixtures/mock_submission_result.json').read_text()),sub)
except ImportError:
 print('jsonschema not installed: skipped schema semantics (JSON syntax validated).')
except Exception as exc:
 errors.append(f'contract validation: {exc}')
if errors:
 print('FAIL',len(errors));[print(' -',x) for x in errors];sys.exit(1)
print('PASS: all required files, 8 phase prompts, valid JSON, checked available contracts')
