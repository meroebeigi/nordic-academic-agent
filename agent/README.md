# Academic agent architecture

Nordic edition. Search Denmark, Sweden, Norway, Finland and Iceland by default; respect an explicit subset, and route non-Nordic requests to the general edition.

## Responsibility split

1. Agent orchestration understands the brief and selects the correct workflow or standalone skill.
2. The skills supply research, evidence, assessment and writing methods; workflows define sequencing and human review gates.
3. AI-assisted research verifies source evidence. `tools/academic-discovery/` processes structured JSON offline; `tools/weekly-phd-vacancy-tracker/` compares Excel snapshots. The PhD and postdoc scoring helpers are in their skill packages.
4. Applicant selection and review always precede application-specific drafting or outreach; no automatic sending or submission.
5. A future scheduler may trigger the same validated run plan, but only after explicit configuration and access to persistent private storage.

## Implementation status

- Migrated: complete skill and workflow copies, institutional references, Python scoring, processing and tracker, demo files, regression tests and CI.
- Implemented: deterministic compatibility/priority policy and private assessment schema (all four discovery types), plus provider-neutral workflow stage gates in `stage_gate.py`.
- Implemented: version-3 batch reporting and local academic evidence retrieval with private indexes and cited evidence packs; see [RAG foundation](../tools/academic-rag/README.md).
- Implemented: [supervised local orchestration](ORCHESTRATION.md), private revisioned SQLite checkpoints, allowlisted tool proposals and human approval, target review artifacts and safe baseline promotion.
- Implemented: [local LLM reasoning adapter](REASONING.md), validated research plans, citation checks and session-bound proposal staging. Optional in-process GGUF backend; actual model deployment/quality testing remains pending.
- Implemented: [bounded live public discovery adapters](../tools/academic-live/README.md) and source plan, unverified lead ledger and reviewed public RAG handoff.
- Implemented: [reproducible offline evaluation](../tools/academic-benchmark/README.md), retrieval metrics, policy gold labels and all four search-only workflow integrations. Optional real-model and live-API smoke tests remain opt-in.
- Implemented: [Academic Atlas local dashboard](../dashboard/README.md), private session navigation, reviewed artifacts and supervised retrieval/reporting controls.
- Next: local deployment/operation, model/network smoke testing and reviewed representative evaluation; secure production architecture requires separate review.

Do not represent the repository as an independently running agent until these runtime components have been delivered.

## Workflow gate (offline)

Run `python agent/stage_gate.py private-workflow-state.json` from the repository root for a read-only routing decision. It does not research, draft, contact, submit or persist state. The caller must provide truthful reviewed flags, evidence and explicit selections.

Example input (fictional):

```json
{
  "schema_version": 1,
  "type": "phd",
  "brief_confirmed": true,
  "discovery_reviewed": true,
  "candidate_evidence_ready": true,
  "selected_ids": ["fictional-A"],
  "records": [
    {"id": "fictional-A", "delivery": "shortlist", "reverified": true,
     "availability": "open", "eligibility": "eligible",
     "assistance_policy": "permitted", "cv_complete": true,
     "document_type": "motivation_letter", "narrative_approved": false}
  ]
}
```

This returns a candidate-approval gate for the selected target, with sending/submission always disabled. Planned SOP/cover-letter skills block their own document stage; unresolved policy, closed/excluded targets, missing explicit selection and unresolved eligibility are not submission-ready. PhD outreach requires verified current appropriate PhD roles and confirmed inquiry; postdoc hosts never route to the PhD outreach skill. Actual target verification, permission interpretation, candidate approval, QA, private checkpoints and generation are external to this pure gate.
