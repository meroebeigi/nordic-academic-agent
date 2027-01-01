# Academic discovery processing toolkit

Use this offline Python toolkit **after the AI-assisted discovery and verification step**. It supports four independent record types: `phd`, `postdoc`, `masters`, and `supervisor`. It validates structure, calculates weighted scores from supplied assessments, normalizes duplicates, compares successful search snapshots, and exports tabular data. Nothing in this tool performs live discovery, verifies a vacancy, assesses a person's evidence, or sends applications. The original weekly PhD Excel tracker remains available unchanged.

## Setup and CLI

Python 3.10+ and openpyxl for Excel output:

```sh
python -m pip install -r tools/academic-discovery/requirements.txt
cd tools/academic-discovery
python -m unittest discover -s tests -v
python discovery.py validate fixtures/phd.json
python discovery.py normalize fixtures/phd.json --out /tmp/normal-phd.json
python discovery.py export /tmp/normal-phd.json --out /tmp/phd.xlsx
python discovery.py export /tmp/normal-phd.json --out /tmp/phd.csv
python discovery.py compare previous-success.json current.json --out changes.json --baseline-out next-success.json
python discovery.py score private-assessment.json --out private-score.json
```

All existing output files are protected from overwrite. Outputs are local; keep candidate documents, applicant history, and application drafts private. CSV/XLSX exports escape formula-like strings; the known applicant notes, submission and application-status fields are omitted by default, but arbitrary metadata and sources may themselves contain personal information: **review the entire export before sharing publicly**. To include applicant-owned fields in a private export, use `--include-applicant-data`.

Fixtures are deliberately fictional and use `example.invalid`; they do not represent verified opportunities, institutions, or people. No private applicant data is included.

## Snapshot contract (schema version 1)

See [snapshot.schema.json](snapshot.schema.json) for the structural contract. The CLI applies additional validation, including actual calendar dates and record type agreement. Example (fictional):

```json
{
  "schema_version": 1,
  "type": "postdoc",
  "verified_on": "2026-01-01",
  "complete": true,
  "scope": {"countries": ["Example country"], "topics": ["Example topic"], "search_mode": "search-only"},
  "records": [
    {
      "id": "example-university:PD01",
      "type": "postdoc",
      "title": "Fictional research post",
      "institution": "Example University",
      "country": "Example country",
      "official_url": "https://example.invalid/PD01",
      "verified_on": "2026-01-01",
      "status": "fixture-not-verified",
      "sources": [{"url": "https://example.invalid/PD01", "note": "Fictional"}],
      "deadline": "unknown",
      "metadata": {"fixture": true},
      "coverage": {"fixture": true}
    }
  ]
}
```

- **Identity:** `id` is a stable institution/provider-scoped vacancy, programme or researcher identifier. Use official IDs where available; otherwise derive a consistent ID from the canonical official URL during discovery. This tool does not invent an ID. Keep the same ID across runs. `type` must match snapshot type. The original official URL and source evidence are retained; canonical URL strips known marketing tags and fragments only.
- **Scope:** record identical search inputs, filters, countries, completeness rules, and modes when comparing successive snapshots. Even one filter change means a different baseline. For comprehensive searches, set `complete` false unless the requested institutional coverage and verification are complete. For target-driven searches, set it true only when the documented agreed stopping rule is met or a justified smaller complete result is delivered. A valid JSON schema is not proof of actual completeness.
- **Dates and status:** ISO calendar dates; deadline may be `null`, `"rolling"` or `"unknown"`. Preserve source-specific deadlines, funding, contact details, supervisor role, etc. in additional record fields or metadata. Status must be explicit, not inferred; this tool does not infer a live application deadline.
- **Sources:** array of URLs or objects containing a URL; objects may preserve evidence notes, source dates and claims. Do not copy candidate documents into these fields. `coverage`, if supplied, is an object describing record-specific discovery coverage or gaps; use a separate metadata field for numeric personal match-evidence coverage.
- **Deduplication:** exact equivalent rows with the same stable ID merge source lists. Conflicting rows for an ID, or different IDs sharing a canonical URL, are retained in review records and withheld from the accepted set. A conflict makes the normalized snapshot incomplete. The review records retain original rows for human resolution.
- **Snapshot comparison:** `new`, `updated`, `unchanged`, `no_longer_verified`, `not_observed_partial`, and `needs_review` are returned separately. Source revisions or verification dates alone are not substantive fact changes. Absence from current results never proves a vacancy closed, programme disappeared, or researcher left. Prior applicant notes, application status and submission dates are preserved for known or returning IDs. A partial/conflicting snapshot cannot produce a replacement baseline; the comparison report remains available and a baseline request exits with status 2. First baseline: normalize the snapshot, inspect any reviews/limitations, and keep it only if complete.
- **Exports:** preserve extra type-specific record fields and structured JSON values, excluding the known private fields unless requested. Excel includes a Summary sheet with snapshot completeness, scope, and conflict count. CSV is the accepted-row table only; retain its companion normalized JSON snapshot for completeness and conflict reviews.

## Score contract

`score` reads a separate private assessment JSON object:

```json
{
  "type": "postdoc",
  "candidate_evidence": {"reference": "private assessed CV and publications"},
  "mandatory_eligibility": "unknown",
  "evidence": {"research": 0.9, "technical": 1, "outputs": 0.8, "doctoral": 1, "other": null}
}
```

The legacy score command supports all four discovery types with the current compatibility rubrics. For PhD and postdoc the default model applies. For master's use balanced, academic-focused, career-transition or research-oriented; for supervisors explicitly select phd or postdoc. Postdoc weights are outputs 35, research 25, technical 20, doctoral 10 and other 10. The legacy command does not classify verified deliverables; use the v2 assessment command below for explicit eligibility, verification and availability gates.

The output of this calculation measures evidence alignment, not an admission or hiring probability.

## Evidence-reviewed assessment v2

The existing snapshot version 1 stays backward compatible; the separate [assessment contract](assessment.schema.json) is version 2. Run `python discovery.py assess private-assessment.json --out private-result.json`. Results are private working records; never publish an excluded row or its evidence. This evaluates reviewed values, not the underlying applicant or live official facts.

Example (fictional):

```json
{
  "schema_version": 2,
  "id": "fictional-programme",
  "type": "masters",
  "mode": "candidate_assessment",
  "verified": true,
  "hard_filters_met": true,
  "relevant": true,
  "availability": "open",
  "eligibility": "eligible",
  "candidate_evidence": "private:reviewed-profile",
  "model": "balanced",
  "evidence": {"academic": 0.8, "curriculum": 1, "career": 0.6, "technical": 0.8},
  "priority": {"values": {"deadline": 100}, "not_applicable": ["affordability", "scholarship", "country"]}
}
```

- `score` and `assess` calculate the current PhD, postdoc, master's and role-specific supervisor weights. A missing alignment is null; documented zero contributes to coverage. Definitive scores require 80% coverage; minimum fit is 60 (PhD compares displayed rounding; other types compare unrounded). Supervisor role model must be explicit; a higher supervisor threshold may be provided.
- `assess` requires explicit verification, relevance and hard-filter evidence. Search-only never computes personal scores. Conditional postdoc/master's opportunities are separate; closed master's intakes are references, not submission-ready. Supervisor results are role-specific; callers must consolidate unique researcher IDs, preserve authority and recruitment restrictions, and rank separately.
- Priority is adaptive: values are reviewed 0–100 inputs, match is calculated from compatibility. Not-applicable criteria are explicitly removed; unknown values remain in coverage and produce provisional priority. Deadline/funding/authority/budget criterion derivation remains the responsibility of the reviewed evidence workflow, as do target counting across batches and per-run consistency of preference applicability. No priority for PhD, excluded or reference records.
- `delivery` labels: shortlist, conditional, reference, excluded. `counts_toward_target` is a per-record/role flag, not a deduplicated batch count. The generic version-1 snapshot exporter is unchanged; assembling the new skill-specific workbooks, withholding excluded rows and producing aggregate reconciliation across a complete batch remain future integration work.
- Run the provider-neutral workflow gate from the repository root with `python agent/stage_gate.py private-workflow-state.json`; see [agent architecture](../../agent/README.md).


## Version-3 batch reports

Run `python reporting.py INPUT.json NEW_OUTPUT_DIRECTORY` (optional `--previous PRIVATE_BASELINE.json`). See [REPORTING.md](REPORTING.md) for all four independent report types, the reviewed evidence contract, coverage and privacy rules, Excel/CSV outputs and limitations.
