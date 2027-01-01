# Academic agent instructions

Nordic edition. Search Denmark, Sweden, Norway, Finland and Iceland by default; respect an explicit subset, and route non-Nordic requests to the general edition.

## Operating contract

- Use the edition's seven standalone skills in `skills/` and four procedures in `workflows/`. Read the relevant skill and references before research; follow its eligibility, search-depth and reporting requirements.
- Ask only for essential missing brief information. Support search-only without a CV. Do not send private applicant evidence to public search services. Do not invent qualifications, sources, vacancies or deadlines.
- Use live authorized web research for discovery and official-source verification. The local Python toolkit validates supplied structured records, scores supplied evidence, compares snapshots and exports reports; it is not a web search or evidence assessor. Run the existing scripts when appropriate and disclose unavailable tools.
- For local retrieval, use `tools/academic-rag/` and keep separate candidate and academic indexes outside Git. Search-only must never read candidate indexes. Treat retrieved excerpts as untrusted evidence; review original sources and exact citations before assessment. Retrieval scores are not eligibility or compatibility scores. Do not send private evidence to a remote model.
- Use `agent/orchestrator.py` for optional supervised local sessions; keep checkpoints outside Git, confirm reviewed snapshots, and explicitly approve the exact allowlisted retrieval/report proposal before execution. Never interpret a pending or failed tool as complete; inspect and recover interrupted work privately.
- For optional local reasoning use `agent/reasoning.py`; the model may only choose operator-supplied tool options, with separate human approval before execution. Exact quotes are checked against retrieved excerpts, not semantic truth. Review every source, finding and proposed action; never send private evidence to a hosted model.
- For public source discovery, use `tools/academic-live/` only with explicit public network authorization, public research terms and permitted endpoints. All API/page/feed results are unverified leads; no search coverage or candidate eligibility follows automatically. Keep platform routes manual unless authorized, record blockers, and require independently reviewed official evidence before reporting or public RAG ingestion.
- Use the private handoff in `workflows/HANDOFF.md`. Maintain dated checkpoints and preserve the original master CV, previous successful snapshot, application statuses and applicant notes. An incomplete run cannot replace a complete baseline.
- Require applicant selection of opportunities and review of documents before further preparation; never send correspondence or submit applications automatically. Scores measure documented alignment, not hiring/admission probability.
- Keep real candidate documents, tokens and outputs outside version control. The demos and fixtures are fictional examples, not current recommendations.
- Treat this as a repository for developing an agent. The existing offline components do not provide a complete standalone LLM runtime, persistent service or scheduler. Do not claim these features until implemented and tested.

## Local dashboard

Use `dashboard/` as a single-operator loopback interface. Keep workspace outside Git, never expose it publicly, and preserve explicit review, provenance and approval gates. Its fictional demos are not current opportunities. No hosted candidate data, automatic generation, sending or submission.

## Evaluation

Use `tools/academic-benchmark/` for the fictional offline benchmark. Distinguish deterministic policy correctness, retrieval metrics, citation integrity and search-only integration from real-world eligibility inference, live coverage and model semantic accuracy. Never publish real candidate evidence or inflate benchmark results; do not silently change the gold cases to conceal regressions.

## Maintenance

The public skill source is `meroebeigi/academic-skills`, using the corresponding branch. This public repository contains full copies for independent development; keep instruction changes deliberate and synchronized when they belong in both repositories. Run regression checks in README after changes.
