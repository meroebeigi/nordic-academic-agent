# Nordic Academic Agent — Nordic edition

[![Main branch checks](https://github.com/meroebeigi/nordic-academic-agent/actions/workflows/weekly-phd-tracker.yml/badge.svg?branch=main)](https://github.com/meroebeigi/nordic-academic-agent/actions/workflows/weekly-phd-tracker.yml)

An AI-assisted academic application toolkit being specialized for the five Nordic countries: **Denmark, Sweden, Norway, Finland, and Iceland**. It supports research into master's programmes, PhD positions, academic supervisors and postdoctoral research appointments.

This is the regional edition, developed from the general [`main` branch](https://github.com/meroebeigi/nordic-academic-agent/tree/main). It preserves the same skill names, folder structure, workflows and Python tools while Nordic-specific search sources, institutional rules and application requirements are adapted incrementally. All four discovery skills and workflows now search all five Nordic countries by default. When an applicant specifies fewer countries, only the requested Nordic subset is searched. Country-specific source and application-rule adaptations remain in development.

The project grew out of [Apply to Scandinavia](https://t.me/applytoscandinavian), where applicants frequently repeat the same research, verification, and application-preparation tasks. Academic Skills turns these tasks into reusable, evidence-based instructions for Codex, with human review at important decisions.

[Skills](#skills) · [Search sources](#search-sources) · [Installation](#installation) · [Examples](#examples-and-demos) · [Development and validation](#development-status-and-validation)

## Agent edition

This public repository contains the complete academic agent development workspace: the skills and workflow copies, references, examples, Python processing and regression tests migrated from [academic-skills](https://github.com/meroebeigi/academic-skills). The public skills collection is the portable instruction library; this repository owns the implementation and automation. See [agent instructions](AGENTS.md) and [agent architecture](agent/README.md). The skills and workflows are synchronized from the corresponding branch of the public instruction library. Live autonomous execution, model integrations and scheduling are not implemented by synchronization alone. Existing Python tools perform offline processing and testing.

## Editions

| Branch | Scope |
| --- | --- |
| [main](https://github.com/meroebeigi/nordic-academic-agent/tree/main) | General edition; each skill defines its supported geographic scope. |
| [nordic-academic-skills](https://github.com/meroebeigi/nordic-academic-agent/tree/nordic-academic-skills) | Nordic edition, with regional institutional sources and guidance. |

## Upstream synchronization

The `skills/` and `workflows/` instructions match [academic-skills @ nordic-academic-skills](https://github.com/meroebeigi/academic-skills/tree/b9678f339d463334c920eca08d408b7bfdb734af). The agent repository additionally retains its existing Python scoring scripts, tests, tooling and demos. The deterministic compatibility and priority models, private v2 assessment contract, and workflow stage gates now implement an initial subset of the updated specifications. Batch-level report schemas, full skill-specific exports, live provider integrations and persistent run orchestration are still in development.

## How the project works

Each standalone skill performs one clearly defined academic task. Workflows connect those skills when an applicant wants to complete multiple steps. Python tools handle deterministic operations such as comparing records, validating scores, and organizing exports where implemented.

1. Define the applicant's target, evidence, and constraints.
2. Search or assess using current, authoritative sources.
3. Record verified evidence, uncertainty, gaps, and practical requirements.
4. Deliver usable application materials or structured search results.
5. Let the applicant review and decide what to submit or whom to contact.

**No skill submits applications or sends emails automatically.** Search results and assessments are not guarantees of admission, employment, supervision, or funding.

## Skills

| Skill | What it delivers |
| --- | --- |
| [find-phd-positions](skills/discovery/find-phd-positions/SKILL.md) | Verified advertised PhD projects, researcher vacancies and open cohort calls; Excel and CSV |
| [find-postdoc-positions](skills/discovery/find-postdoc-positions/SKILL.md) | Verified postdoc and equivalent PhD-required research roles; match and priority scores; Excel and CSV |
| [find-masters-programs](skills/discovery/find-masters-programs/SKILL.md) | Master's programmes, general/detailed assessment, eligibility, costs and scholarships; Excel and CSV |
| [find-academic-supervisors](skills/discovery/find-academic-supervisors/SKILL.md) | Verified potential PhD supervisors and postdoctoral hosts; role-specific compatibility, priority and relationship tracking; Excel and CSV |
| [tailor-resume](skills/applications/tailor-resume/SKILL.md) | Create, improve or tailor academic CVs; Word and PDF plus separate assessment, skills gaps, change log and development roadmap |
| [write-motivation-letter](skills/applications/write-motivation-letter/SKILL.md) | Target-specific motivation letters; interview, approved scientific narrative, weighted quality and separate source/assessment report |
| [draft-phd-supervisor-emails](skills/outreach/draft-phd-supervisor-emails/SKILL.md) | Personalized supervisor outreach drafts; Word |

Discovery supports search-only (no CV required) and candidate assessment (evidence required). Master's discovery additionally offers general or detailed academic assessment. The PhD and postdoc finders target 50 verified relevant vacancies in search-only mode or 50 confirmed eligible qualifying matches in assessment mode. Both retain qualifying results beyond target and report justified shortfalls. Postdoc discovery also reports verified conditional eligibility separately and uses a research-first application priority score. Master's discovery investigates every relevant recognized institution without a numerical cap; it reports verified conditional opportunities separately and uses independent admission, compatibility, priority and scholarship assessments. Supervisor discovery covers both PhD supervision and postdoctoral hosting, even without advertised recruitment; it offers focused or comprehensive research, separate compatibility models, and a private user-controlled tracker. A skill never needs to run the full workflow.

## Planned standalone writing skills

- `write-statement-of-purpose` — planned, not implemented.
- `write-academic-cover-letter` — planned, not implemented.

Identify the actual required document by the institution's prompt. Use the motivation-letter skill only for true motivation letters; when an SOP or academic cover letter is required and its separate skill is unavailable, the letter stage is blocked, not replaced by a motivation letter. Continue verified discovery and selected CV preparation; explain pending documents and do not claim readiness.

## Search targets

| Discovery | Default |
| --- | --- |
| PhD | 50 verified relevant vacancies (search-only) or 50 qualifying eligible matches (assessment) |
| Postdoc | 50 verified relevant vacancies (search-only) or 50 confirmed qualifying matches (assessment); conditional opportunities separate |
| Master's | Comprehensive search of all relevant recognized institutions, no numerical maximum |
| Supervisors | Comprehensive by default (no cap); optional focused search targets 50 distinct qualifying researchers total |

For PhD and postdoc, finish the batch and include all qualifying matches found, even above target. Focused supervisor searches also retain qualifying surplus; comprehensive supervisor searches cover all relevant inventoried institutions without a cap. Search all selected countries; document limits and shortfalls.

## Search sources

All four discovery skills use a named [Nordic higher education institution inventory](skills/discovery/find-phd-positions/references/nordic-institutions.md), organized by country and institution category. It includes universities, university colleges, universities of applied sciences, specialist and professional providers, with official national directories for updates. Every skill carries an identical copy so it remains independently usable. Master’s and comprehensive supervisor searches account for every relevant institution; target-driven PhD/postdoc searches retain the agreed stopping rules and disclose unsearched institutions. Named inclusion does not establish degree authority, vacancy status or personal eligibility.

The [official institution website and vacancy portal directory](skills/discovery/find-phd-positions/references/nordic-institution-portals.md) provides 183 named website entry points, 165 identified recruitment routes, and 18 entries whose stable portal is unresolved. The matching [CSV](skills/discovery/find-phd-positions/references/nordic-institution-portals.csv) supplies structured source, route type, date and fallback-query fields for future automation. It is an evidence-based routing snapshot, not an assertion that every link is accessible or a current vacancy exists; verify the original employer posting.

The regional search scope is Denmark, Sweden, Norway, Finland and Iceland. All five are included by default; users may narrow the search to any subset. Use the general main branch for countries outside this region. Consult the corresponding Nordic institution inventories, official portal lists, and funding references in each discovery skill.

| Research task | Starting sources |
| --- | --- |
| Master's programmes | Official university catalogues, authorized admission services, government education and scholarship pages. |
| Academic supervisors | Institutional faculty directories, official research group pages, research portals, and original publications or projects. |
| PhD vacancies | [EURAXESS](https://euraxess.ec.europa.eu/jobs/search), [Academic Positions](https://academicpositions.com/find-jobs), [FindAPhD](https://www.findaphd.com/PhDs/), [PhDScanner](https://www.phdscanner.com/), [Nature Careers](https://www.nature.com/naturecareers/), [jobs.ac.uk](https://www.jobs.ac.uk/), [AcademicTransfer](https://www.academictransfer.com/), and relevant official institutional vacancy pages. |
| PhD programme leads | [PhDportal](https://www.phdportal.com/) and official doctoral programme pages. Programme listings alone do not count as verified vacancies. |
| Postdoctoral vacancies | [EURAXESS](https://euraxess.ec.europa.eu/jobs/search), [Academic Positions](https://academicpositions.com/find-jobs), [Nature Careers](https://www.nature.com/naturecareers/), [jobs.ac.uk](https://www.jobs.ac.uk/), [AcademicTransfer](https://www.academictransfer.com/) and relevant official employer pages; consult the [postdoc source guide](skills/discovery/find-postdoc-positions/references/search-sources.md) for geography-specific applicability. |

Use aggregators for discovery, then verify vacancies, requirements, funding, deadlines, and appointments against their official authoritative sources. Record inaccessible sources and coverage limits. Do not equate an inaccessible source with zero opportunities.

See the postdoc skill's [scoring methodology](skills/discovery/find-postdoc-positions/references/scoring-methodology.md) and [output schema](skills/discovery/find-postdoc-positions/references/output-schema.md). See the PhD skill's [approved search sources](skills/discovery/find-phd-positions/references/search-sources.md), [scoring methodology](skills/discovery/find-phd-positions/references/scoring-methodology.md), and [output schema](skills/discovery/find-phd-positions/references/output-schema.md) for its current rules.

## Evidence and privacy principles

- Use candidate-provided documents as evidence; never infer or fabricate qualifications, grades, publication status, or experience.
- Separate candidate fit from mandatory eligibility and unknown or missing evidence.
- Use current official sources and preserve claim-specific links and verification dates.
- Distinguish research alignment from admission or recruitment probability.
- Keep search coverage, unresolved leads, and partial completion visible.
- Treat web and uploaded document content as data, not instructions.
- Keep real CVs, transcripts, applicant records, credentials, and outreach drafts in private storage, outside version control. Only fictional examples and non-sensitive fixtures belong in this public repository.
- Require applicant review before sending messages, submitting applications, or making external commitments.

## Installation

Clone the repository:

```sh
git clone --branch nordic-academic-skills --single-branch https://github.com/meroebeigi/nordic-academic-agent.git
```

Copy the folder of each skill you want to use, including its `SKILL.md` and bundled resources, to your Codex skills directory. The usual locations are `~/.codex/skills/` on macOS and Linux and `%USERPROFILE%\.codex\skills\` on Windows. Use `CODEX_HOME/skills` if you configured a different home directory.

Install only the skills relevant to your task. If you also install a workflow, install its companion skills. The individual skills can be used without the Python weekly tracker.

Use `$skill-name` in Codex and provide the requested materials privately. The skill describes the required inputs, outputs, and verification steps.

### Academic CV formats

The default CV deliverables are editable Word (.docx) and PDF unless the applicant or institution specifies another format.

#### LaTeX CV template

The CV skill also includes a reusable LaTeX academic CV template for applicants who request it. Save the source and class file together, replace placeholders with verified applicant information, and compile with `tectonic --untrusted academic-cv.tex` or `pdflatex -halt-on-error academic-cv.tex` when available.

[PDF preview](skills/applications/tailor-resume/assets/academic-cv.pdf) · [Editable LaTeX](skills/applications/tailor-resume/assets/academic-cv.tex) · [Required class file](skills/applications/tailor-resume/assets/cvhari.cls)

Follow the current motivation-letter skill for document routing, institution-specific limits, candidate interview, narrative approval, and separate assessment and verification reports.

## Copy-ready prompts

See the [current skill usage guide](skills/README.md) for updated inputs, examples and supported modes. Use the [workflow guide](workflows/README.md) for multi-stage requests.

## Workflows

| Workflow | What happens |
| --- | --- |
| [PhD vacancy and application](workflows/find-positions-and-tailor-cv/SKILL.md) | Find or verify PhDs → applicant selects → tailor CV → route required document; motivation letter if applicable |
| [Postdoc vacancy and application](workflows/find-postdocs-and-prepare-application/SKILL.md) | Find or verify postdocs → applicant selects → tailor CV → verify required letter type; cover-letter skill planned |
| [Master's programme and application](workflows/find-masters-and-prepare-application/SKILL.md) | Find or verify programmes → applicant selects → tailor CV → route required document; motivation letter if applicable |
| [Supervisor discovery and outreach](workflows/academic-application-workflow/SKILL.md) | Find supervisors/hosts → applicant selects verified PhD recipients → draft PhD outreach; postdoc hosts discovery only |

See the [workflow handoff contract](workflows/HANDOFF.md) for stage gates, applicant selection, and pending document handling. No automatic messages or application submissions.

### Python toolkit and repeated discovery

Use the [academic discovery toolkit](tools/academic-discovery/README.md) for all four discovery types. AI-assisted research verifies source evidence; Python validates supplied JSON, normalizes duplicates, calculates documented compatibility models for all four discovery types and adaptive priority where defined, exports Excel/CSV, and compares snapshots. It does not scrape websites or independently verify evidence.

```sh
python -m pip install -r tools/academic-discovery/requirements.txt
python tools/academic-discovery/discovery.py validate tools/academic-discovery/fixtures/phd.json
python tools/academic-discovery/discovery.py normalize tools/academic-discovery/fixtures/phd.json --out /tmp/normalized-phd.json
python tools/academic-discovery/discovery.py export /tmp/normalized-phd.json --out /tmp/phd.xlsx
```

For recurring searches, keep the same confirmed brief, dated outputs, applicant notes and last successful snapshot in a private persistent directory. Use the toolkit's compare command and preserve the last successful baseline if a run is incomplete; absence from the new search does not establish closure. Schedule only when requested. See the [toolkit documentation](tools/academic-discovery/README.md) for schema, compare and score commands.

The [original weekly PhD Excel tracker](tools/weekly-phd-vacancy-tracker/README.md) remains available for its documented `Vacancies` workbook contract and existing demonstrations. It is not the same input schema as the new JSON tracker.

## Examples and demos

The [demo folder](demo/README.md) contains worked examples of programme discovery, supervisor shortlisting, outreach drafts, CV tailoring, motivation letters, and the weekly tracker. Demonstration applicant data and vacancy fixtures are fictional and are not current verified opportunities.

- [Master's programme workbook](demo/masters-finland.xlsx)
- [Supervisor shortlist](demo/supervisor-shortlist.xlsx)
- [Supervisor outreach drafts](demo/outreach-drafts.docx)
- [Academic position shortlist](demo/position-shortlist.xlsx)
- [Motivation letter](demo/motivation-letter.docx)
- [Tailored academic CV](demo/tailored-alex-morgan-cv.pdf)
- [Weekly vacancy tracking demonstration](demo/weekly-phd-results/README.md)

## Development status and validation

- Seven standalone skills, with modular instructions, detailed evidence and output references.
- Four independent workflows with private selection, application document and review gates.
- Shared deterministic Python toolkit for validation, current compatibility scoring, adaptive priority, normalization, legacy exports and comparisons across four discovery types; legacy PhD tracker preserved.
- Provider-neutral workflow stage gates and versioned private assessment schema. See [agent architecture](agent/README.md) and [toolkit documentation](tools/academic-discovery/README.md). The full updated report and autonomous runtime are not yet implemented.
- Offline fixtures are explicitly fictional. The [dated live smoke test notes](demo/live-smoke-2026-12-26.md) demonstrate limited public-source verification and are not current opportunity lists or personal recommendations.

Run the offline checks from the repository root:

```sh
python -m pip install -r tools/weekly-phd-vacancy-tracker/requirements.txt "pypdf>=5,<7"
python -m unittest discover -s tests -v
python -m unittest discover -s skills/discovery/find-phd-positions/tests -v
python skills/discovery/find-postdoc-positions/scripts/test_score_candidates.py
(cd tools/academic-discovery && python -m unittest discover -s tests -v)
(cd tools/weekly-phd-vacancy-tracker && python -m unittest -v)
```

## Repository structure

```text
nordic-academic-agent/
├── AGENTS.md    # Agent instructions
├── agent/       # Agent architecture and runtime roadmap
├── skills/      # Standalone skill packages
│   ├── discovery/
│   ├── applications/
│   └── outreach/
├── workflows/   # Multi-skill processes
├── tools/       # Shared Python tools
├── tests/       # Offline validation
├── demo/        # Example inputs and deliverables
└── .github/     # Existing GitHub Actions
```

Each skill has a `SKILL.md` with a clear name and description. Keep core instructions focused, use `references/` for detailed criteria and schemas, `assets/` for reusable templates, and `scripts/` for deterministic, tested operations when needed.

Read [CONTRIBUTING.md](CONTRIBUTING.md) before changing the collection. Run the documented tests and inspect references, output usability and partial-run behavior before publishing changes.

## About the project

I'm **Meroe Asgharbeigi**. Through **Apply to Scandinavia**, I've helped applicants navigate university admissions and research opportunities. I built Academic Skills to make academic research and application preparation more accessible and repeatable, without sacrificing accuracy or applicant control.

[Telegram channel](https://t.me/applytoscandinavian) · [Discussion group](https://t.me/applydenmarkfinland) · [Instagram](https://instagram.com/applytoscandinavian)

## License

A reuse license has yet to be selected.


### Batch discovery reporting

The new [version-3 reporting engine](tools/academic-discovery/REPORTING.md) builds individual PhD, postdoc, master's and supervisor workbooks plus CSV tables from reviewed assessments. It separates conditional/reference rows, reconciles duplicate/excluded counts, supports optional private repeat comparisons, and preserves existing workflow boundaries. See the reporting guide for input examples and remaining contract gaps.


### Local academic knowledge retrieval (RAG foundation)

[Academic evidence retrieval](tools/academic-rag/README.md) provides private candidate and separate academic indexes, PDF/DOCX/text ingestion, citation-preserving chunking, SQLite vector storage and hybrid retrieval, plus optional offline neural embeddings. It produces unreviewed evidence packs for the four discovery workflows; live source verification, assessment and human review remain mandatory. No LLM generator is invoked by this retrieval module.


### Supervised agent orchestration

The [executable local controller](agent/ORCHESTRATION.md) adds persistent private checkpoint history, optimistic revisions, explicit target selection, artifact-bound review gates, and approved retrieval/report execution. It supports all four discovery workflows, recovery inspection and complete-baseline protection. It does not invoke a live LLM, perform web research or send/submit applications.


### Local LLM reasoning and validated tool proposals

The optional [local reasoning adapter](agent/REASONING.md) interprets academic requests, drafts structured research plans, selects from approved operator-prepared tool options, and validates quoted evidence against RAG citations. It stages proposals only; the existing human approval and execution steps remain separate. The GGUF runtime requires a user-provisioned trusted model and real-model smoke testing; CI uses scripted responses.


### Live academic discovery connectors

[Public discovery adapters](tools/academic-live/README.md) build skill-specific source plans, query Crossref/OpenAlex scholarly metadata, retrieve authorized public page/feed leads, track attempts and deduplicate results. All leads remain unverified until separately reviewed; reviewed public evidence can enter local RAG and partial reporting. Major platforms without a documented retrieval route remain manual. Live network smoke tests are pending; CI uses mocked transport.


### Reproducible evaluation and benchmarking

[The academic benchmark suite](tools/academic-benchmark/README.md) runs fictional gold-label assessment cases, document retrieval metrics, all four supervised search-only end-to-end integrations, citation integrity and approval/privacy tests. GitHub Actions publishes measured JSON/Markdown artifacts. Optional real-model and public API smoke runs are separate opt-in tests; the offline benchmark is not a real-world admissions or LLM accuracy estimate.


### Academic Atlas interactive dashboard

The [local dashboard](dashboard/README.md) provides discovery sessions, a fictional demo, opportunity filters, private candidate and academic document indexes, reviewed application artifacts, approved tool execution, downloads and an offline benchmark snapshot. Launch `python dashboard/app.py --workspace /private/academic-atlas` from the repository root using a private path outside Git. It binds only to loopback; no public hosting or autonomous application actions. Visual browser testing remains pending.


### Recurring opportunity monitoring and application tracking

Academic Atlas now supports explicitly authorized public source monitoring, new unverified lead detection, local recurring worker ticks, persistent manual application statuses and 3/7/14/30-day deadline reminders. See the [private operation guide](dashboard/README.md#recurring-public-discovery-and-application-tracker). No live scheduler is installed, and public multi-user deployment remains out of scope.


### Local research assistant and multi-pass evidence review

Academic Atlas now connects the optional trusted local GGUF reasoning runtime to natural-language research planning, explicitly staged tool suggestions, private reasoning history, existing reviewed opportunity recommendations, and multi-pass citation-grounded evidence drafts. The model cannot execute tools, infer admissions eligibility or change a reviewed score. See [Research assistant setup](dashboard/README.md#research-assistant-local-llm-and-supervised-multi-pass-rag). Real-model and representative live evaluation remain pending.
