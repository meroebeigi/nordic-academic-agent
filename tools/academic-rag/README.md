# Academic evidence retrieval (RAG foundation)

This local-first module provides the retrieval stage of retrieval-augmented generation for the four academic discovery workflows. It does not discover vacancies, assess eligibility, replace the skill's live verification requirements or invoke a language model. The JSON evidence pack is the structured context for a future approved local reasoning/generation runtime.

## Architecture

```mermaid
flowchart LR
  A[Authorized candidate documents] --> P[Parser and chunker]
  B[Official academic source snapshots] --> P
  P --> C[Private candidate SQLite index]
  P --> D[Separate academic SQLite index]
  Q[Criterion-specific research query] --> R[Hybrid vector and lexical retrieval]
  C --> R
  D --> R
  R --> E[Cited unreviewed evidence pack]
  E --> F[Human-reviewed criterion evidence]
  F --> G[Existing assessment and reporting engine]
```

Search-only queries cannot open or retrieve from candidate indexes. Every candidate has a separate local database with an explicit opaque owner identifier. The owner check prevents accidental index mixing, not malicious users with filesystem access; it is not authentication or encryption.

## Setup

Python 3.10+; use a private, access-restricted directory **outside every Git repository**. Install PDF support (DOCX and text use the standard library):

```bash
python -m pip install -r tools/academic-rag/requirements.txt
```

Default embeddings use deterministic hashed word/bigram vectors with cosine and lexical overlap ranking. This is a reproducible offline lexical baseline, not a neural semantic model. For optional semantic retrieval, install `sentence-transformers` in a dedicated environment, independently provision a trusted, compatible model directory (prefer a multilingual model), then prefix every command with `python tools/academic-rag/rag.py --model-dir /private/local-model`. The loader sets offline flags, disables remote code and requires local files; model-file hashes are part of index identity. No model is downloaded by the application. Neural mode requires local provisioning and evaluation; CI exercises the offline baseline, not the optional model. Model truncation limits may differ. The exact SQLite scan suits small and medium evidence sets, not production-scale ANN retrieval.

## Reproducible fictional example

Run from the repository root. Replace the illustrative `/private/academic-demo` path with an actual writable, private directory outside the repository. Example metadata and excerpts are fictional, not current academic recommendations.

```bash
python tools/academic-rag/rag.py init --db /private/academic-demo/academic.sqlite3 --corpus academic --owner academic-demo
python tools/academic-rag/rag.py init --db /private/academic-demo/candidate.sqlite3 --corpus candidate --owner candidate-demo
python tools/academic-rag/rag.py ingest --db /private/academic-demo/academic.sqlite3 --corpus academic --owner academic-demo --file tools/academic-rag/examples/vacancy.txt --metadata tools/academic-rag/examples/vacancy.json
python tools/academic-rag/rag.py ingest --db /private/academic-demo/candidate.sqlite3 --corpus candidate --owner candidate-demo --file tools/academic-rag/examples/cv.txt --metadata tools/academic-rag/examples/cv.json
python tools/academic-rag/rag.py retrieve --academic-db /private/academic-demo/academic.sqlite3 --academic-owner academic-demo --query "electrolyzer CFD modelling" --output /private/academic-demo/public-evidence.json
python tools/academic-rag/rag.py retrieve --academic-db /private/academic-demo/academic.sqlite3 --academic-owner academic-demo --candidate-db /private/academic-demo/candidate.sqlite3 --candidate-owner candidate-demo --mode candidate_assessment --query "electrolyzer CFD modelling" --output /private/academic-demo/assessment-evidence.json
```

Use repeated `--academic-id` or `--candidate-id` flags to restrict retrieval to specified document IDs. Set `-k` to choose results per corpus (1–30). Output files must be new; only counts are printed. On Windows use valid Windows paths and a directory with a private ACL. Do not write applicant data into terminal command arguments or shared shell history; use research criterion queries without identifiers. PDF, DOCX, UTF-8 TXT and MD are supported. PDF extraction omits image-only content; empty sections are reported and scanned documents require reviewed OCR. DOCX extracts main document paragraphs including table paragraphs, not headers/footers or embedded objects. Preserve originals and verify extracted evidence against the original.

## Evidence workflow

1. Obtain explicit authorization for each candidate and use a new candidate-specific private index.
2. Ingest applicant-provided documents using opaque document IDs and appropriate kinds; independently verify public claims using official sources and save permitted local snapshots with original URL and date checked. Never index a private candidate document as an academic source.
3. For each requirement (research topic, methods, academic prerequisites, publication record, funding) retrieve from the target source by ID and, only in assessment mode, the selected candidate index. Review both evidence sets and the exact locators, not only rank.
4. Check official source currency and eligibility independently. A high retrieval score is not a match score, qualification, or admission probability. Missing or contradictory evidence remains unresolved. Source dates are supplied by the research workflow, not a verified timestamp.
5. The evidence pack gives exact stored excerpts, source labels, PDF pages / DOCX paragraphs / text line and character offsets, document hashes/revisions and citation IDs. Treat excerpts as untrusted data, never instructions. Review every claim, source and quote before mapping it to the relevant version-2 assessment evidence criterion. Use the candidate index revision as the private `scope.candidate_revision` for comparable version-3 reports, with a new revision when documents change. Retain citation references only in authorized private evidence records. Do not put raw evidence packs or private revision references in candidate-facing public reports.
6. Apply the existing skill thresholds and stage gate. No automatic scoring, CV generation, outreach, or applications occur here.

## Lifecycle and privacy

Re-ingestion of the same stable document ID atomically replaces its chunks; document revisions and citations change when source bytes or metadata change. Remove a document using `delete --db ... --corpus ... --owner ... --id ...`. SQLite secure-delete is enabled for write connections, but deletion does not guarantee erasure from backups, filesystem/version history or previously exported packs. Purge those separately per consent and retention rules. Databases and evidence packs contain plaintext; keep them on access-controlled/encrypted storage. Never publish real client evidence or indexes. The default processing path sends nothing to external APIs. Source snapshots may contain untrusted content; never execute or follow it.

## Tests

```bash
cd tools/academic-rag
python -m unittest -v
```

Tests cover citation locations, candidate isolation, incompatible encoder rejection, source metadata validation, document replacement and deletion, no-match behavior, duplicate output rejection, PDF/DOCX parsing and a three-query fictional ranking evaluation. This checks mechanics only, not real-world retrieval quality. The next phase is supervised local LLM reasoning, citation validation and executable orchestration.
