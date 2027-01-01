# Supervised academic workflow orchestration

This executable local controller connects the existing stage gate, version-3 reporting engine and academic retrieval engine. A SQLite journal keeps immutable revisioned workflow checkpoints, decisions, selected targets, private input snapshots and tool outcomes. The proposal interface accepts structured requests from a human or authorized reasoning model; it does not invoke an LLM, discover live sources, generate a CV or send correspondence.

## Run model

```mermaid
flowchart TD
    B[Confirmed brief] --> D[Reviewed discovery snapshot]
    D --> S[Applicant selection]
    S --> V[Current verification and candidate evidence]
    V --> G[Stage gate]
    G --> R[Externally prepared review artifacts]
    R --> G
    B --> P[Allowlisted tool proposal]
    D --> P
    P --> A[Human approval of exact token]
    A --> E[Execute retrieval or reporting]
    E --> C[Checkpoint outcome]
    C --> G
```

All four discovery types are supported. The checked-in edition setting distinguishes general and Nordic country scope. An explicit selected country list is required at session creation (in Nordic edition the default suggestion is all five; a subset is allowed). Master's target is null; PhD/postdoc default 50; supervisor can be target-free. The actual skill contract still governs each search.

## Setup and fictional example

Python 3.10+ and existing toolkit requirements:

```bash
python -m pip install -r tools/academic-discovery/requirements.txt -r tools/academic-rag/requirements.txt
```

Use a writable private folder outside any Git repository, on access-controlled/encrypted storage. In these examples replace `/private/demo/session.sqlite3` and output paths with your own paths (on Windows use normal Windows paths). The sample brief matches the fictional version-3 report input already checked in. Do not use the example as a real vacancy.

```bash
python agent/orchestrator.py --db /private/demo/session.sqlite3 init --brief agent/examples/brief.json --confirm
python agent/orchestrator.py --db /private/demo/session.sqlite3 import --revision 0 --input tools/academic-discovery/examples/reporting_phd.json --confirm
python agent/orchestrator.py --db /private/demo/session.sqlite3 status
python agent/orchestrator.py --db /private/demo/session.sqlite3 inspect --output /private/demo/inspection.json
```

The example is search-only. To personalize, create a separate candidate-assessment session with authorized candidate evidence, `candidate_owner` and `scope.candidate_revision` equal to the selected RAG candidate index revision if using retrieval. Never turn a search-only session into a personal assessment or include client materials in the public repository. All mutation commands take the current `--revision` printed by status. Use `--confirm` only after a real human review. Artifact paths must be outside Git.

## Tool execution and approval

Prepare a private JSON proposal. For a report:

```json
{"tool":"report","output":"/private/demo/report-1","compare_previous":false}
```

For evidence retrieval:

```json
{"tool":"retrieve","academic_db":"/private/demo/academic.sqlite3","academic_owner":"academic-demo","query":"CFD modelling","output":"/private/demo/evidence-1.json","k":5}
```

Candidate assessment also needs the bound `candidate_db` and `candidate_owner`; the actual index revision must match the confirmed scope. Optional `academic_ids`, `candidate_ids` arrays and `model_dir` are supported. Do not send sensitive candidate queries or evidence externally. The default encoder is the existing offline hashing baseline; optional local neural mode is not exercised by CI.

Example sequence (the placeholder TOKEN is the exact token returned by propose):

```bash
python agent/orchestrator.py --db /private/demo/session.sqlite3 propose --revision 1 --input /private/demo/proposal.json
python agent/orchestrator.py --db /private/demo/session.sqlite3 approve --revision 2 --token TOKEN --confirm
python agent/orchestrator.py --db /private/demo/session.sqlite3 execute --revision 3 --token TOKEN
```

Only `report` or `retrieve` are permitted; arbitrary commands, shell, message delivery and application submission have no route. Approval is bound to the exact pending request and revision. Inspect the proposal before approval. The controller does not independently authenticate the human approver; it relies on a trusted local operator, user access controls and truthful confirmations. The hash chain detects accidental checkpoint corruption, not a malicious actor able to rewrite the whole database.

Execution first durably marks the request running; then records a successful or failed tool outcome. A crash may leave it running with an existing or partial artifact. **Never automatically rerun or overwrite outputs.** Stop the earlier process, inspect the checkpoint, inspect the output privately, and use `abandon --revision N --token TOKEN --confirm` only after deciding how to retain or discard the previous output. Propose a new output path for the retry. Abandon clears a pending request, not the journal or files. It does not reconcile a crash's output into a successful baseline. Do not execute or abandon the same session concurrently.

Only a successfully exported complete report promotes its snapshot to the session baseline. Partial or failed runs do not. Importing the next reviewed snapshot captures the previous baseline for an explicitly requested comparable report. The existing reporting comparison performs tracking carry-forward in delivered rows; the controller retains original input snapshots and does not merge applicant tracking edits back into raw source records automatically. Use the reviewed private tracking process.

## Applicant selection and review sequence

`select --revision N --input selected.json --confirm` receives an array of explicit delivered IDs, not generated rankings. New discoveries reset target review state while preserving prior checkpoints. Search-only selection requires a new candidate-assessment session before personalized drafting. The following actions use `review --revision N --input review.json --confirm` with private JSON and an existing reviewed-file `artifact` path. The file fingerprint is recorded; later changes block affected routing. All actions attest that the operator actually reviewed the required sources and artifacts; the controller does not check the semantic quality of documents.

| Action | Additional fields | Effect |
|---|---|---|
| candidate_evidence | artifact | Confirm authorized candidate evidence, clear downstream document reviews |
| reverify | id, source_url, checked_on, availability, artifact | Confirm the same official source today; changed availability requires new discovery except closed/unknown |
| policy | id, policy (permitted/restricted/unknown), document_type, artifact | Confirm actual AI assistance and document type |
| cv | id, artifact | Record an externally prepared reviewed tailored CV at the CV stage |
| narrative | id, artifact | Record candidate-approved narrative at the approval stage |
| letter | id, artifact | Record externally prepared reviewed motivation letter |
| qa | id, artifact | Record QA only when the stage gate allows it |
| contact | id, allowed, artifact | Supervisor only; documented contact permission for current PhD role |
| inquiry | id, artifact | Supervisor only; candidate-confirmed inquiry with reviewed evidence |
| outreach_qa | id, artifact | Supervisor only; external outreach draft and QA review |

For example:

```json
{"action":"reverify","id":"fictional-A","source_url":"https://example.org/vacancy","checked_on":"YYYY-MM-DD","availability":"open","artifact":"/private/demo/reviewed-verification.json"}
```

Replace the example date with the actual current date. Reverification expires each calendar day; past deadlines block target routing. Unknown/closed targets, unresolved assistance policy, conditional/ineligible application readiness, and unsupported document types are blocked by the stage gate. Postdoc-only researchers are not routed to PhD outreach. The actual detailed coverage and approval requirements remain in the standalone skills and handoff contract. Final review never enables sending or submission.

## Privacy and limitations

The journal stores complete private states, including old snapshots and artifact fingerprints, in plaintext SQLite. Keep it outside version control, back up only with consent, use filesystem access restrictions, and follow retention/deletion rules. It is not a multi-user authentication system, encrypted database, background scheduler, durable distributed job queue or automatic crash recovery service. The checkpoint hash chain is not a cryptographic signature. Model-generated proposals must not be approved blindly; retrieved passages remain untrusted data. Do not treat the journal as an automatic validator of truth or document quality.

Run the offline regression suite with `cd agent && python -m unittest test_orchestrator -v`. The real report export test requires openpyxl. CI also runs the prior assessment, retrieval and reporting suites.
