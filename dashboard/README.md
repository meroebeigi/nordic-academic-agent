# Academic Atlas — local interactive dashboard

A portfolio-oriented, single-operator browser interface for the supervised Nordic Academic Agent. The app runs on the user's own computer, using the existing Python assessment, reporting, RAG and orchestration engines. No SaaS hosting, third-party frontend assets, external model invocation or telemetry is used by the dashboard. Optional local model inference is documented below.

## Launch

Install the existing dependencies (Python 3.10+):

```bash
python -m pip install -r tools/academic-discovery/requirements.txt -r tools/academic-rag/requirements.txt
python dashboard/app.py --workspace /private/academic-atlas
```

Replace the example with a writable private folder **outside every Git repository**. On Windows, use an actual private path, for example a private directory under your user profile outside the Git checkout. Open the exact URL printed by the server, normally http://127.0.0.1:8765. Stop with Ctrl+C. Use `--port 8766` if needed.

The listener binds only to IPv4 loopback. Keep the workspace on access-controlled/encrypted storage; this is a single-operator local prototype, not a multi-user authenticated service. Do not expose it through a tunnel, reverse proxy, public bind or shared browser. Other local users/processes with access to the machine may access its local interface or plaintext state. This app does not replace operating-system access controls.

## Demo

From Dashboard, choose **Open fictional demo**, or select any of the four discovery types on Discovery and choose **Create fictional demo**. Every demo session creates independent fictional academic and candidate evidence indexes and a partial reviewed snapshot. Demo data is clearly labelled and must not be used as live opportunities. Review or export demo data without including real client information.

## Workspaces

| Page | Working functionality |
|---|---|
| Dashboard | Session selection, reviewed opportunity metrics and workflow stage |
| Discovery | Confirm new brief, create demo, inspect exact active brief, import version-3 reviewed snapshot, prepare source-plan JSON |
| Opportunities | Delivered records, filters, source links, explicit applicant selection, proposal for workbook/CSV export |
| Evidence library | Create separate candidate/public indexes, local PDF/DOCX/TXT/MD ingestion, remove documents, propose cited retrieval |
| Application review | Record externally prepared reviewed artifacts at existing workflow gates; no automatic drafting/sending |
| Agent activity | Review exact pending request, approve separately, execute approved local tool, abandon interrupted proposals, view citations and download produced reports; checkpoint history |
| Performance | Recorded offline benchmark snapshot and link to verified CI run |

For a real candidate assessment, create a candidate index and add authorized evidence first, then confirm a session with that index. The index revision is bound to the session brief. Changes invalidate comparable candidate retrieval; make a new session/brief with revised evidence rather than reusing a stale revision. Use the exact confirmed session scope and target when preparing a reviewed version-3 JSON snapshot with the existing discovery workflow. The import action attests review; it cannot independently verify official facts. Do not import scraped or unreviewed lead bundles as verified discoveries.

The public source planner uses existing skill inventories, creates suggested manual and documented API routes, and can download a source plan. The Monitoring page can run explicitly approved public source connectors; it produces unverified leads only. The dashboard can optionally invoke trusted local GGUF generation with explicit inference consent; automatic application writing remains outside the interface. The application review page attaches an already reviewed artifact, not a generated draft. The benchmark display is explicitly the recorded 1 Jan 2027 fixture run, not a dynamic real-world performance claim.

## Security and integrity

- All API requests require the exact loopback Host, same-origin header, and random launch token. Static assets are restricted to a fixed allowlist; no arbitrary file-serving route, CORS or public API. Content security policy denies third-party assets and frames.
- Uploads are bounded to 8 MB and permitted types; extracted text stays in local indexes. Uploaded originals are staged temporarily for parsing; review artifacts and generated outputs remain private. SQLite is plaintext; removal from the index does not erase prior exported packs or backups. Review the existing RAG privacy policy.
- Session IDs and index IDs are generated opaque identifiers. Dashboard output paths are generated inside the private workspace. Files are downloaded only for completed tool artifacts under that session's output folder. Do not point the workspace at untrusted shared storage.
- The model cannot approve or execute its own tools. The dashboard separately proposes, approves and executes retrieval/report tools through the existing revisioned checkpoint gates. Application-related actions require explicit reviewed artifact attachment and stage validation. A failed/interrupted job requires human inspection, not automatic retry. Sending and submission have no route.
- The local HTTP handler is for trusted operators and bounded local work; it is not hardened for concurrent public traffic or hostile document parsing. The previous benchmark covers engine mechanics, not UI security certification.

## Tests

```bash
cd dashboard
python -m unittest -v
node --check static/app.js
```

Tests create fictional sessions for all four discovery workflows, then test scoped evidence retrieval, approval before execution, artifact downloads/path checks, rejected unauthorized tools, workbook export (with openpyxl), and actual loopback HTTP origin/token enforcement. The local execution sandbox blocked loopback connections; GitHub Actions runs the HTTP boundary tests with the existing dependencies. JavaScript syntax was checked locally. A real visual/browser walkthrough remains required in a network-enabled local browser before production use.

## Next

Continue with explicitly authorized local model and live-network smoke runs, visual testing, independently reviewed evaluation cases, and production architecture only after appropriate authentication, encryption, consent, data-retention and security review. Do not deploy the private local prototype publicly as-is.

## Recurring public discovery and application tracker

Open **Monitoring** to prepare a separate public research brief, choose up to three permitted official HTML/feed or documented Crossref/OpenAlex routes, and explicitly approve the exact configuration. Do not copy candidate names, CV content, private identifiers or confidential research into public queries. The monitor stores the approved source plan and request settings in the private SQLite workspace; it does not read candidate indexes. Publication results are leads, not available supervisor or vacancy records. Major platform search remains manual.

- **Run now** performs a bounded request through the existing connector. Results retain source attempts and observation provenance. No results are automatically verified or imported into discovery sessions.
- New lead counts refer to first observation of each canonical connector ID within that monitoring job; absence never proves closure. Review official sources, then prepare a reviewed snapshot using the existing handoff workflow.
- Enable daily, weekly, fortnightly or 30-day cadence; a paused job can still be manually run after confirmation. The UI shows the next due timestamp in UTC. No process or recurring task is installed automatically.
- Run a private scheduled worker with the same project checkout, Python environment, and workspace:

```bash
python dashboard/app.py --workspace /private/academic-atlas --tick
```

Each invocation claims at most one enabled due job. Configure a local operating-system scheduled task to invoke it regularly (e.g. hourly), using an absolute script path, private workspace, and authorized account; do not use public CI or upload this workspace. The next due time advances from the run start; missed intervals do not generate catch-up bursts. A SQLite claim prevents two workers executing the same job. Failed runs, entirely inaccessible routes, and explicitly recovered interrupted jobs pause monitoring. Inspect the result, stop any earlier process before recovery and only re-enable after review. Stop the OS schedule or pause jobs to cease recurring requests. An already-running request is not cancelled by pausing.

**Application tracker** shows currently delivered, non-reference records with manually recorded application status and deadline alerts (3, 7, 14 and 30 days). Unknown dates stay unknown and past dates are labelled; date alerts use UTC. Status history persists in the private database and never changes the orchestration approval or submission stage. No email, reminders to external services, automatic submissions or applications are sent.

## Operational and deployment boundary

Local operation remains the supported deployment. The public GitHub repository contains only code and fictional examples; the private dashboard is not an authenticated multi-user SaaS. Use OS access controls, protected/encrypted local storage, backups and a dedicated trusted operator account. The same-origin launch token protects against ordinary cross-origin requests, not another local user. Network requests can block the single-threaded local interface until their bounded connector work finishes. DNS validation is not a hardened public SSRF defense; do not expose this service. A public deployment requires independently reviewed authentication, tenant isolation, consent and deletion, encrypted storage, network egress controls and rate limits. A public portfolio can use the fictional local demo or sanitized screen recording; never publish the private workspace. Actual external endpoint and browser visual smoke testing remain outstanding.

Tests now include mocked monitored routes, due-time behavior, repeated lead detection, explicit permission, paused jobs, inaccessible sources, failure recovery, persisted manual statuses, deadline alerts and session isolation. No scheduled task or live network smoke test is activated by CI.

## Research assistant: local LLM and supervised multi-pass RAG

Start the dashboard with a **trusted, user-provided local GGUF** model and compatible `llama-cpp-python` in your private Python environment:

```bash
python -m pip install llama-cpp-python
python dashboard/app.py --workspace /private/academic-atlas --model /private/models/trusted-model.gguf --context 8192 --max-tokens 1800
```

Choose real local paths, and review the model's provenance and license. No download, cloud LLM, API key or remote model endpoint is used. The runtime is loaded only after explicit inference consent; without the model flag, the assistant page displays the configuration requirement and permits reading existing private drafts. Do not select untrusted model files. Model inference can block the single-operator interface, and hardware and context requirements vary.

### Guided multi-step workflow

1. Confirm a discovery session with its country scope and research mode. Search-only sessions cannot access candidate indexes.
2. On **Research assistant**, write a natural-language research request. Optionally select a public evidence index and type up to three distinct retrieval queries. A reviewed report export can also be offered. These are operator-defined options, not executable model-generated arguments.
3. Generate an unreviewed research plan. The model may suggest a single allowed option or ask questions. It cannot change the confirmed scope. Review the exact suggestion and stage it; in **Agent activity**, separately approve and execute the proposal. Repeat with refined queries as needed. The assistant does not execute a network search or initiate another retrieval itself.
4. Index documents from the reviewed opportunity's exact official URL, and complete one to three approved retrievals within the current discovery run. For each pass, the service checks the session checkpoint, approval history, private artifact path, academic index identity and current revision, candidate binding, and exact stored chunk content/metadata. Retrieving the same excerpt twice does not multiply the evidence.
5. On **Multi-pass evidence review**, select the target and one to three completed retrievals. Provide up to four criteria and their evidence type. The service filters academic excerpts to the exact official target URL; candidate excerpts come only from the session-bound candidate index. Cross-index, stale, altered, or unrelated evidence is rejected or excluded. For supported comparisons, the existing reasoning validator requires exact citations from both corpora.
6. Read the resulting draft, inspect quotes and source dates, and verify conclusions against original sources. Historic drafts are saved privately with their checkpoint revision and may be downloaded. A historic plan cannot stage a new proposal after the checkpoint changes.

Opportunity recommendations display the top five existing **reviewed** shortlist/conditional records, ordered by delivery category then reviewed match score; search-only rows may have no score. This is a deterministic presentation of reviewed decisions, not LLM ranking or probability of admission. Evidence drafts can support later human scoring but cannot assign or change a match score, eligibility, application policy or submission status. Exact quote checks do not prove semantic entailment; missing evidence remains uncertain. No sending, submission, automatic writing or unattended tool execution is provided.

### Validation scope

Dashboard tests exercise scripted local-model plans, option allowlisting, separate staging/approval, private historical drafts, revision and session binding, multi-pass exact-source filtering, exact chunk verification, citation validation and search-only isolation. Model outputs are always unreviewed. A real user-provisioned model smoke run and externally verified evaluation corpus are still required; fictional fixtures do not establish factual accuracy or real-world admissions performance. Browser walkthrough and external-source smoke tests also remain pending.
