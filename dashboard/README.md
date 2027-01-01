# Academic Atlas — local interactive dashboard

A portfolio-oriented, single-operator browser interface for the supervised Nordic Academic Agent. The app runs on the user's own computer, using the existing Python assessment, reporting, RAG and orchestration engines. No SaaS hosting, third-party frontend assets, external model invocation or telemetry is used by the dashboard.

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

The public source planner uses existing skill inventories, creates suggested manual and documented API routes, and can download a source plan. The dashboard does not execute external academic searches, local GGUF generation or automatic application writing; run those opt-in CLI steps using their own documented authorization and review process. The application review page attaches an already reviewed artifact, not a generated draft. The benchmark display is explicitly the recorded 1 Jan 2027 fixture run, not a dynamic real-world performance claim.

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

Add guided deployment/operation, explicitly authorized local model and live-network smoke runs, independently reviewed evaluation cases, and a production architecture only after appropriate authentication, encryption, consent, data-retention and security review. Do not deploy the private local prototype publicly as-is.
