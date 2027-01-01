# Live academic discovery (bounded connectors)

This module bridges the existing research-source references and version-3 report engine. It generates an explicit source plan, retrieves public scholarly metadata and permitted academic page/feed leads, records attempts and blockers, deduplicates leads, and accepts independently reviewed official evidence for handoff. Every network result starts **unverified**. No live retrieval automatically increments a shortlist count or replaces a successful baseline.

## Scope and coverage

- **Nordic edition:** Denmark, Sweden, Norway, Finland, Iceland, using the existing skill-specific institutional portal CSV and platform references. Choose the exact country subset; the controller rejects out-of-region requests.
- **General edition:** explicit countries; approved platform references are seeded from the selected skill. Supply applicable institution URLs from verified official directories and reconcile current coverage. National catalogues are not a complete institution inventory.
- Supports PhD, postdoc, master's and supervisor discovery. For master's and supervisors, the institution homepage is used as a manual programme/profile research route, not a vacancy portal.
- English and Nordic-language role terms are provided as search suggestions. Specific research-topic translations/synonyms must be confirmed by the operator. They are not machine translations or search completeness claims.

| Source family | Adapter | What it delivers |
|---|---|---|
| Crossref | Documented public REST API | Publication metadata, DOI, author/affiliation leads; query is not country-filtered |
| OpenAlex | Documented Works API | Public works and author/institution leads, Nordic affiliation country filter |
| Permitted public institutional pages | HTTPS, structured JSON-LD and relevant link extraction | Unverified jobs/programmes/researcher links |
| Permitted public RSS/Atom feeds | Bounded XML parsing | Unverified entries and published dates |
| EURAXESS, Academic Positions, FindAPhD and other skill platforms | Manual research route | Official search interface and source ledger; no undocumented scraper |
| Official funding/scholarship/catalogue sources | Manual or permitted public page/feed routes | Leads requiring verification of actual eligibility, funding and terms |

Publication search uses [Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) and [OpenAlex API](https://help.openalex.org/api/). Use OpenAlex's optional `OPENALEX_API_KEY` environment variable if applicable; it is sent in the Authorization header, never persisted or put into URLs. Keep API credentials private. No automatic multi-page search, paid API enrollment, credential creation, or retries. Follow actual quotas and service terms. A published work does not establish a current appointment, supervisor authority, recruitment, funding or acceptance.

## Plan

Python 3.10+; core transport and parsers use the standard library. The reporting and RAG integrations use existing project requirements. Keep all generated data outside every Git repository.

Create a public research-only brief (no name, CV, transcript, ID, e-mail, or private candidate facts):

```json
{
  "type": "phd",
  "countries": ["Denmark", "Sweden"],
  "public_topics": ["alkaline electrolyzers", "computational fluid dynamics"],
  "include_publications": true,
  "institutions": [{"country":"Denmark","name":"Aarhus University","url":"https://www.au.dk/om/stillinger/"}]
}
```

The example is a search brief, not an actual vacancy. `authorized_endpoints` may contain the same country/name/URL shape for a **specific** permitted public detail page or feed, such as a feed that the institution explicitly publishes for this use. The operator must verify authorization and terms before requesting it; don't add unofficial or private service endpoints. The `institutions` list is optional for the Nordic edition, which seeds the existing CSV. For general edition the operator supplies the current institutional inventory.

```bash
python tools/academic-live/live.py plan --brief tools/academic-live/examples/public_brief.json --output /private/demo/source-plan.json
```

Inspect all tasks and scopes. The planner itself does not access the network. Every task starts unsearched. It records public search query and local-language suggestion for manual use. All platform and institution routes remain manual by default; optional publication tasks use the specific documented API adapter.

## Retrieve a bounded batch

Select actual task IDs from the generated plan and construct a private requests JSON. Before retrieval confirm that each URL is a public endpoint, the service permits the intended access, and the query contains public research topics only.

```json
[
  {"task_id":"REPLACE_WITH_CROSSREF_TASK_ID","adapter":"crossref","permission_confirmed":true,"limit":5},
  {"task_id":"REPLACE_WITH_INSTITUTION_TASK_ID","adapter":"official_page","permission_confirmed":true}
]
```

```bash
python tools/academic-live/live.py run --plan /private/demo/source-plan.json --requests /private/demo/requests.json --output /private/demo/leads.json --confirm-public-network
```

Up to 10 explicitly selected tasks per invocation and up to 25 API results per search. Choose `crossref`, `openalex`, `official_page`, `public_feed`, or `manual` according to the task. HTML/feed access is permitted only for institution or explicitly operator-authorized routes; platforms otherwise remain manual. The transport uses TLS, public hostname/DNS checks, no redirects/proxies/cookies, robots checks for websites, bounded response size and timeout, and minimum per-host request spacing. Blocked requests, unsupported response formats and rate limits are documented as inaccessible. Never bypass login, robots disallow, CAPTCHA, paywalls, restrictions or quotas. This is a trusted local CLI, not a hardened public server or network security boundary; run with controlled egress if required.

The result records exact request URL, timestamp, source country, adapter, per-task attempted/blocked status, unsearched IDs, metadata observations and DOI/URL-based deduplication. No full protected article or vacancy body is harvested. The bounded HTML parser reads structured metadata and relevant links but cannot render JavaScript, guarantee relevant results or establish that a vacancy is open. Redirects require the operator to verify the new official URL and explicitly plan it. Crossref country labels are search context, not a validated affiliation.

## Review and handoff

The researcher must open the original official source, verify identity, current availability, deadlines, eligibility and hard filters, then create a version-3 private snapshot according to [reporting](../academic-discovery/REPORTING.md). Use one verification row per record (stable ID and observed lead ID, official URL, check date and public factual evidence note). Example structure:

```json
{
  "snapshot": {"schema_version":3,"type":"phd","mode":"search_only","scope":{"countries":["Denmark","Sweden"]},"verified_on":"YYYY-MM-DD","complete":false,"records":[]},
  "verification": []
}
```

The example is intentionally empty; use actual reviewed source records, assessments and coverage. Each verification row must have `record_id`, `lead_id`, `official_url`, `checked_on`, `reviewed: true`, `evidence_note`. Notes must be public factual evidence, not applicant information. Publications cannot become vacancy/supervisor records merely because they share authors or topics. For real research from a manual platform, explicitly plan permitted official endpoints or use the existing independent reviewed snapshot workflow. The module checks structure and binding, not the truth or authenticity of the operator's attestation.

```bash
python tools/academic-live/live.py review --bundle /private/demo/leads.json --review /private/demo/review.json --output /private/demo/handoff.json --confirm-reviewed
```

The handoff validates the version-3 snapshot through the existing report builder. Its snapshot must remain partial: this bounded run cannot prove exhaustive or required coverage. Extract the reviewed snapshot field to a separate private JSON file for the ordinary orchestrator import, approval and export workflow. The full standalone skill's coverage and stopping conditions still govern whether independently reviewed expanded research can be complete.

To index a selected reviewed **public** factual source into an existing local hashing-encoder academic RAG index:

```bash
python tools/academic-live/live.py ingest --handoff /private/demo/handoff.json --record-id STABLE_REVIEWED_ID --db /private/demo/academic.sqlite3 --owner academic-demo --confirm-public-evidence
```

Only allowed public record fields and the operator-reviewed evidence note are included; do not insert applicant information in those fields. Raw candidate assessment, private notes and scores are not indexed. Index creation and private candidate evidence are handled separately by the existing RAG module. Neural index ingestion is not supported by this connector yet. Human review remains mandatory.

## Tests and limitations

```bash
cd tools/academic-live
python -m unittest -v
```

CI uses fictional fixtures and a mocked transport to validate plans, URL/robots checks, API parameters, blocked requests, deduplication, verification handoff and RAG ingestion. The current execution environment blocks direct public DNS; live API responses and university portal compatibility still require an opt-in smoke run from an authorized network. No production search completeness, scraping permissions, live vacancy availability, or autonomous discovery is claimed. The next phase is smoke testing and end-to-end evaluation with a provisioned local model and reviewed official sources.
