# Academic agent architecture

Nordic edition. Search Denmark, Sweden, Norway, Finland and Iceland by default; respect an explicit subset, and route non-Nordic requests to the general edition.

## Responsibility split

1. Agent orchestration understands the brief and selects the correct workflow or standalone skill.
2. The skills supply research, evidence, assessment and writing methods; workflows define sequencing and human review gates.
3. AI-assisted research verifies source evidence. `tools/academic-discovery/` processes structured JSON offline; `tools/weekly-phd-vacancy-tracker/` compares Excel snapshots. The PhD and postdoc scoring helpers are in their skill packages.
4. Applicant selection and review always precede application-specific drafting or outreach; no automatic sending or submission.
5. A future scheduler may trigger the same validated run plan, but only after explicit configuration and access to persistent private storage.

## Implementation status

- Migrated: complete skill and workflow copies, institutional references, Python scoring, processing and tracker, demo files, regression tests and CI.
- Next: define the executable agent entry point, model/search adapters, run state, error handling, private storage, and integration tests. Choose a runtime/provider explicitly before adding dependencies.

Do not represent the repository as an independently running agent until these runtime components have been delivered.
