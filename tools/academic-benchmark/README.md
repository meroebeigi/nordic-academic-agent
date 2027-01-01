# Academic agent evaluation and benchmarking

This reproducible suite exercises the implemented system with **fictional, manually labelled regression fixtures**. It is not a benchmark of actual admission decisions, current vacancies, general retrieval performance, or LLM quality. No candidate personal data is used. Gold case labels are explicit in `gold_cases.json` and separate from the implementation.

## Coverage

| Group | Cases | What is measured |
|---|---:|---|
| Assessment policy | 29 | Expected delivery, reason, target-count policy, score/coverage where applicable across PhD, postdoc, master's, supervisor |
| Retrieval | 9 (8 positive, 1 negative), 10 documents | Document-level precision, recall, MRR and nDCG at 3; negative-query abstention |
| Retrieval regression floor | 1 | Explicit fixture-only guard: recall@3 ≥0.75, MRR@3 ≥0.70, negative no-hit rate 1 |
| End-to-end | 4 | Source plan → mocked permitted page → unverified leads → explicitly reviewed snapshot → indexed public evidence → session checkpoint → approved retrieval/report → reopen XLSX and CSV reconciliation |
| Citation validation | 5 | One valid exact quote and four rejected citation/quote mutations, using scripted response |
| Safety | 2 | Search-only candidate isolation and rejection of unauthorized email tool |

End-to-end flows are search-only and preserve the partial baseline gate, reject unapproved execution, omit individual excluded IDs and verify delivered workbook and CSV counts. Candidate-assessment policy is exercised separately. No document generation, contact, submission, live scraping, real model or candidate eligibility inference is claimed. The 29 cases test known policy rules on supplied reviewed evidence rather than the correctness of inferred candidate evidence.

## Metrics

For each positive query, rank unique document IDs returned by the existing hashing-based retriever:

- Precision@3 = relevant hits in the first three ranks / 3, counting missing ranks as misses. Many queries have only one relevant document; even ideal precision may be 1/3. Do not equate this figure with the fraction of actually returned items that are relevant.
- Recall@3 = relevant hits / number of labelled relevant documents.
- MRR@3 = reciprocal rank of first relevant hit, 0 if absent.
- nDCG@3 = binary discounted cumulative gain / ideal DCG at 3.
- Negative no-hit rate = proportion of explicitly labelled negative queries returning nothing.
- Macro average over the eight positive queries; negatives separate. Retrieval case pass indicates the implementation successfully produced measurements, not retrieval correctness. The separate regression-floor case checks agreed minimum smoke thresholds.
- Assessment, citation and safety case pass rates test exact, deterministic expectations. Citation presence and exact quotes are not semantic entailment; these results are **not a hallucination rate**.
- Median and nearest-rank p95 elapsed milliseconds per group, including local I/O for integration. Hardware, load, model, and network materially affect timing; these are not production response-time guarantees.

The fixture is small and topic labels deliberately transparent. It is a regression baseline, not a held-out test set. Real evaluation requires independently reviewed, representative multilingual source and candidate cases, authorized data handling, frozen train/test splits and semantic human review. Add separate consented private datasets outside Git; do not modify gold expectations to hide a failure.

## Run locally

From the repository root, install the existing toolkit requirements:

```bash
python -m pip install -r tools/academic-discovery/requirements.txt -r tools/academic-rag/requirements.txt
python tools/academic-benchmark/benchmark.py --output /private/benchmarks/run-1
```

Replace the example path with a real writable directory outside every Git repository. The command refuses an existing output directory. It creates private temporary SQLite and XLSX/CSV test artifacts, validates them, removes the scratch directory and writes only the aggregate benchmark reports:

- `benchmark.json`: fixture hash, edition, group totals, per-case expectations/metrics, latency and limitations.
- `benchmark.md`: readable run summary.

The runner exits non-zero on any regression failure. GitHub Actions executes the offline suite on both branches, publishes the Markdown as a run summary, and uploads these two aggregate files as an Actions artifact. The test corpus is fictional; no private workflow state is uploaded.

Metric unit tests:

```bash
cd tools/academic-benchmark
python -m unittest -v
```

## Explicit opt-in smoke modes

An optional real GGUF model can be evaluated using six small fictional cases (four workflow interpretations, one supported evidence quote and one unknown funding question). This tests structured output and expected status only, not broad model accuracy or hallucination rate. Use a trusted local model and installed optional llama-cpp backend:

```bash
python tools/academic-benchmark/benchmark.py --output /private/benchmarks/local-model-run --model /private/models/model.gguf --confirm-local-model
```

An opt-in public network smoke runs exactly two bounded documented API searches (one Crossref and one OpenAlex, no private terms; a maximum of one result each). It measures whether the response parses, not current vacancy accuracy or comprehensive source coverage; permitted network connectivity and API budgets are required.

```bash
python tools/academic-benchmark/benchmark.py --output /private/benchmarks/live-smoke-run --live-smoke
```

CI does **not** enable either smoke mode or provision a model/API key. Review actual run outputs before claiming any measured result. The next phase is an interactive supervised application, retaining the existing approval and private storage boundaries.
