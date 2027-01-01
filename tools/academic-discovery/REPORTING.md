# Batch discovery reports (version 3)

The four skills remain independently selectable. This deterministic reporting layer takes reviewed evidence, not raw web leads, and calls the existing version-2 assessment policy for each record or requested supervisor role.

```bash
cd tools/academic-discovery
python -m pip install -r requirements.txt
python reporting.py examples/reporting_phd.json ./private-output/phd-2027-01-01
# Optional, explicitly requested repeat comparison:
python reporting.py /private/current.json /private/new-report --previous /private/previous.json
```

The example is fictional and only demonstrates the contract. Always use a new output directory outside version control for personal results. Do not copy real applicant data into this public repository.

## Input contract

- `schema_version: 3`, `type: phd|postdoc|masters|supervisor`, `mode: search_only|candidate_assessment`, ISO `verified_on`, explicit boolean `complete`.
- `scope.countries`: confirmed country names; other private scope filters should be recorded here. In assessment mode `scope.candidate_revision` is a private revision identifier which must change if material candidate evidence changes. Supervisor runs require `scope.roles` (phd, postdoc or both). Neither private scope revision nor raw candidate documents are exported.
- `target`: defaults to 50 for PhD/postdoc. Master's runs have no numerical target. Supervisor target is optional. When a complete target-driven run falls short, provide `stopping_reason`.
- `records`: normalized version-1 discovery facts (`id,type,title,institution,country,official_url,verified_on,status,sources`; optional deadline), plus `assessments`: one complete version-2 assessment per record, or one per requested supervisor role. Identity, mode, availability and type must match. See assessment.schema.json.
- Optional report-safe scalar factual attributes are defined in COMMON and EXTRA in reporting.py. Optional `report_details` maps supported worksheet names (see DETAILS) to lists of claim-specific facts with `source_url`, `verified_on`, and for supervisors the requested `role`. Do not put personal identifiers, unverified claims, hidden notes or credentials in factual fields. This is a field allowlist, not a general-purpose data-loss prevention scanner.
- `institution_coverage` and `search_coverage` are lists of coverage entries: country, name, url, status (searched, not_applicable, inaccessible, unsearched), checked_on, query, language, limitation, next_step. Non-searched states require a reason. The report downgrades missing country coverage, unresolved coverage routes, and identity conflicts to partial. Search teams must supply the complete applicable source/institution inventory; the processor cannot prove independently that every required source was attempted.

## Outputs

Each type has its own main shortlist and supporting public facts; conditional/reference results are separate, and the supervisor main sheet combines qualifying roles by researcher, with separate role results. Current delivered identities alone are exported to source and detail tables; rejected identities, candidate evidence locators and conflicts are not included. Reports include outcome counts, country distribution, search/institution coverage, match component values (assessment only), source links and deadline alerts. Excel includes typed calendar dates, filters, frozen headers, a summary chart and source links; CSVs and a count/column manifest accompany it. Report generation reopens the workbook and checks sheet/header/row counts. Externally supplied formula-like strings are escaped.

Repeat comparisons require exact scope, mode, type, and a complete earlier baseline; former non-current identities are summarized by count, not rows. Prior applicant tracking fields are carried only for current retained identities. The input snapshots remain private; the exporter does not automatically write or replace a baseline. No automatic application or correspondence action occurs.

## Current implementation boundary

The batch engine is a first operational reporting layer, not a complete implementation of every detailed field in the four skills' output-schema references. More granular candidate profile, evidence-linked rationale, eligibility remediation, priority component and applicant-history tables still need dedicated schemas; the complete-inventory and source-verification decisions still belong to the research workflow. The optional fact detail columns are intentionally limited. The agent must use the exact skill contract and disclose gaps rather than treating a partial report as a complete final deliverable. This module does not add a live search connector, RAG, persistent database or scheduler.
