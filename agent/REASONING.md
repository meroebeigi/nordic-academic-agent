# Local LLM reasoning and supervised tool proposals

This module adds a model-facing reasoning layer to the existing agent. It produces structured, **unreviewed** plans and cited evidence findings. It cannot conduct live searches, assign eligibility or compatibility scores, approve a tool, execute model-generated code, send correspondence, or submit applications.

## Architecture

```mermaid
flowchart TD
    A[Academic request] --> B[Local LLM planning]
    C[Confirmed session and reviewed operator options] --> B
    B --> D[Strict JSON and workflow validation]
    D --> E[Private reasoning artifact]
    E --> F[Human reviews exact proposal]
    F --> G[Orchestrator proposed tool]
    G --> H[Separate approve action]
    H --> I[Separate execute action]
    R[RAG evidence pack] --> J[Local LLM evidence review]
    J --> K[Citation and quote validation]
    K --> L[Unreviewed evidence findings]
    L --> M[Human review and existing assessment]
```

## Model runtime

The selected initial adapter is optional local `llama-cpp-python` and a user-provisioned trusted GGUF model. This keeps private candidate evidence in process rather than sending it to a hosted API. Use a Python environment appropriate for the model and your hardware; install the toolkit requirements, then install `llama-cpp-python` if you want to run the optional model adapter. Follow the [official installation and JSON schema documentation](https://llama-cpp-python.readthedocs.io/en/latest/). No model file is bundled, downloaded, or executed by CI. Do not install untrusted packages or use untrusted model weights. A model that reliably follows JSON instructions and supports the relevant languages is recommended, but no particular model is selected or benchmarked.

The adapter opens a local GGUF file, invokes constrained JSON chat generation in process, records its SHA-256, applies context/output limits, and rejects incomplete responses or invalid structured results. It has no HTTP/API endpoint, API key, or cloud fallback. Running with model files and libraries you trust is the operator's responsibility. The reasoning test suite uses real local indexes but scripted LLM responses and a mocked backend contract. Real model quality and model-specific chat-template compatibility must be verified before client use.

## 1. Research request planning

Prepare a private UTF-8 request file, e.g. `Find current PhD opportunities in Denmark in electrolyzer CFD; search-only.` Then run from the repo root, using actual private paths outside all Git repositories:

```bash
python agent/reasoning.py plan --model /private/models/model.gguf --confirm-local-model --request-file /private/demo/request.txt --output /private/demo/plan.json
```

Without a session this is only an unreviewed planning draft (workflow, mode, countries, questions, bounded steps). It cannot initialize or change a confirmed brief. An unknown workflow/mode or missing country list requires clarifying questions. The Nordic edition flags non-Nordic scope for the general branch. The actual skill still defines required search coverage, candidate evidence and report format.

To reason within an existing session, provide `--db /private/demo/session.sqlite3`. Its confirmed type, mode and country list are immutable to the model. The context includes stage and counts, not raw database paths or applicant documents. No automatic dispatch occurs.

## 2. Intelligent but constrained tool proposals

To let the model choose at most one prepared action, provide private `--options /private/demo/options.json` containing operator-prepared requests. Only current-session reviewed `report` or `retrieve` requests accepted by the orchestrator are allowed. Example (adjust paths for your actual local evidence store):

```json
[
  {
    "id": "retrieve-target",
    "label": "Retrieve the selected academic source evidence",
    "request": {
      "tool": "retrieve",
      "academic_db": "/private/demo/academic.sqlite3",
      "academic_owner": "academic-demo",
      "query": "CFD modelling",
      "output": "/private/demo/new-evidence.json"
    }
  }
]
```

Only option IDs, labels and tool names are shown to the model; it cannot invent or modify paths, command arguments, or access candidate indices in search-only mode. The unreviewed result includes the exact selected operator request constructed outside the model. Examine the artifact and the full request before staging. A digest detects accidental artifact modification, not a malicious rewrite.

```bash
python agent/reasoning.py stage --db /private/demo/session.sqlite3 --result /private/demo/plan.json --revision 0 --confirm
```

Use the actual current revision. Staging refuses stale or other-session reasoning and creates an ordinary **proposed** tool, never an approved one. Run the existing orchestrator approve and execute actions with their current revision and exact proposal token only after explicit human approval. Unapproved proposals, unknown tools, inaccessible scope and mismatched revisions fail closed. No auto-loop is implemented.

## 3. Evidence-grounded review

First create a RAG evidence pack via the existing retrieval tool, using a local candidate-specific index for assessment mode. Prepare a private criteria file, for example:

```json
{
  "target_id": "fictional-vacancy",
  "academic_document_ids": ["vacancy-demo"],
  "candidate_document_ids": ["candidate-demo-cv"],
  "criteria": [
    {"id": "method", "kind": "comparison", "question": "What relevant CFD evidence is documented?"},
    {"id": "funding", "kind": "academic_fact", "question": "What funding conditions are published?"}
  ]
}
```

The operator maps target and document IDs; do not assume common names establish identity. Allowed criterion kinds are `comparison` (both corpora), `academic_fact` and `candidate_fact`. Search-only accepts academic facts only and must not provide candidate IDs. Use one target and its verified, permitted local sources per review. Candidate-assessment pack revision must match the confirmed candidate revision. This prevents accidentally using changed index content under the same session scope, but a pack supplied locally is not independently authenticated.

```bash
python agent/reasoning.py assess --model /private/models/model.gguf --confirm-local-model --db /private/demo/session.sqlite3 --pack /private/demo/assessment-evidence.json --criteria /private/demo/criteria.json --output /private/demo/evidence-review.json
```

The result contains exactly one finding per criterion, exact quoted evidence and citations, with statuses supported, partial, contradictory or unknown. Every cited ID must exist in the filtered pack, chunk hashes must match the exact stored text, quotes must be contiguous substrings, corpus requirements are enforced, and no numerical scoring or eligibility fields are accepted. A supported comparison requires both academic and candidate evidence. Missing data remains unknown; source content must never be treated as instructions.

**Important:** The validators prove quote presence and format, not logical entailment, factual truth, authenticity, official current status or suitability. A model can still misinterpret a valid quotation. Review original sources, document context and published requirements before using a finding. Do not turn evidence-support status into a compatibility score. Map reviewed facts to the existing assessment policy manually for now. Real evidence packs and outputs must remain private.

## 4. Verification

```bash
cd agent
python -m unittest test_reasoning -v
```

Offline tests check JSON strictness, clarification and edition routing, option allowlists, session-bound proposal staging, exact citation and quote validation, candidate isolation, unknown findings and local-adapter invocation contract. A real GGUF run remains an explicit deployment smoke test: choose a trusted model, start with fictional inputs, check its structured outputs and citation quality, and verify local hardware/context limits. Do not claim production LLM quality based on the scripted tests.


## Dashboard integration

The [Academic Atlas Research assistant](../dashboard/README.md#research-assistant-local-llm-and-supervised-multi-pass-rag) wraps this adapter with opt-in local inference, server-constructed tool choices, revision-bound proposals and multi-pass evidence review based on completed approved retrievals. It checks current indexed chunks and target-specific official URLs before calling the existing quote validator. No autonomous tool loop, external model or automatic writing approval is enabled.
