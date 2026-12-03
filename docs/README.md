# Documentation index

Start here. A new session or contributor should read in this order:

1. [CLAUDE.md](../CLAUDE.md): rules, authorisation, never-list; it points to the owner's [Engineering Operating Constitution](governance/CLAUDE_CODE_CONSTITUTION.md) (A21)
2. [Project master specification](project/PROJECT_MASTER_SPECIFICATION.md): charter, scope, limits, status
3. [Complete development roadmap](roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md): phases, gates, dependencies
4. [Decision register](decision-register.md): **wins over every other document**
5. The current phase plan in [roadmap/phases/](roadmap/phases/), then the assigned issue spec
6. [Progress register](progress-register.md): what is done, open and blocked

## Map from the owner's proposed layout (3 Dec 2026 directive) to actual files

The owner chose to keep existing paths and add the missing documents (decision of 3 Dec 2026, issue #27). Proposed names on the left; where the content lives on the right.

| Proposed | Actual |
|---|---|
| `docs/source/original-sdlc-document` | [source/2026-11-01-sdlc-project-document.docx](source/2026-11-01-sdlc-project-document.docx) (authoritative) and [.md](source/2026-11-01-sdlc-project-document.md) |
| `project/PROJECT_MASTER_SPECIFICATION.md`, `PROJECT_CHARTER.md` | [project/PROJECT_MASTER_SPECIFICATION.md](project/PROJECT_MASTER_SPECIFICATION.md) (the charter is section 1) |
| `project/COMPLETE_DEVELOPMENT_ROADMAP.md` | [roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md](roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md) |
| `project/REQUIREMENTS_SPECIFICATION.md`, `FUNCTIONAL_REQUIREMENTS.md`, `NON_FUNCTIONAL_REQUIREMENTS.md` | [requirements-mapping.md](requirements-mapping.md) (FR-01..34, NFR-01..10, NEW-1..7, with status, module, phase and evidence) |
| `project/ACCEPTANCE_CRITERIA.md` | [project/ACCEPTANCE_CRITERIA.md](project/ACCEPTANCE_CRITERIA.md) |
| `project/PROJECT_GLOSSARY.md` | [project/GLOSSARY.md](project/GLOSSARY.md) |
| `architecture/SYSTEM_ARCHITECTURE.md` (+ backend, frontend, infrastructure) | [architecture/SYSTEM_ARCHITECTURE.md](architecture/SYSTEM_ARCHITECTURE.md) (sections 4–6) |
| `architecture/DATABASE_ARCHITECTURE.md` | [architecture/DATABASE_ARCHITECTURE.md](architecture/DATABASE_ARCHITECTURE.md) |
| `architecture/EXCHANGE_INTEGRATION.md` | [architecture/EXCHANGE_INTEGRATION.md](architecture/EXCHANGE_INTEGRATION.md) |
| `architecture/RISK_ENGINE_ARCHITECTURE.md` | [architecture/RISK_ENGINE_ARCHITECTURE.md](architecture/RISK_ENGINE_ARCHITECTURE.md) |
| `architecture/ML_ARCHITECTURE.md` | [architecture/ML_ARCHITECTURE.md](architecture/ML_ARCHITECTURE.md) |
| `architecture/SECURITY_ARCHITECTURE.md` | [security/THREAT_MODEL.md](security/THREAT_MODEL.md) and [security/SECURITY_CONTROLS.md](security/SECURITY_CONTROLS.md) |
| `architecture/diagrams/` | Mermaid diagrams inline in the architecture docs; the blueprint's original diagrams remain in the online planning document |
| `decisions/DECISION_REGISTER.md` | [decision-register.md](decision-register.md) |
| `decisions/ADR/` | [adr/](adr/) (ADR-001..010) |
| `development/*` | [development/](development/): setup, coding standards, Git workflow and code review, testing strategy, CI/CD |
| `security/*` | [security/](security/): threat model, controls and testing, secrets, incident response |
| `operations/*` | [operations/](operations/): what exists now and which issue writes each planned runbook |
| `phases/PHASE_01..11` | [roadmap/phases/](roadmap/phases/) (Phases 1–9; the 11 proposed phases are mapped in the roadmap, section 3) |
| `issues/phase-NN/` | [roadmap/issues/](roadmap/issues/) (Phases 2–9) and [sprint-1/issues/](sprint-1/issues/) (Phase 1) |
| `reports/PROGRESS_REGISTER.md` | [progress-register.md](progress-register.md) |
| `reports/TEST_REPORTS/`, `SECURITY_REPORTS/`, `RELEASE_REPORTS/` | [reports/](reports/) (subfolders are created by the first report of each kind) |

## Other documents
- [Engineering blueprint](blueprint/README.md): the approved planning basis (A1), exported
- [Phase 0 readiness report](phase-0-readiness-report.md) and [review package](review-package.md): historical
- [Tooling inventory](tooling-inventory.md): every approved tool, with pinned versions
- [Governance ruleset](governance/main-ruleset.json): the `main` protection as applied (not enforced while the repo is private on GitHub Free; see the merge policy, note I2)
- [Merge authority policy](governance/MERGE_POLICY.md) (A22, pending approval) and [merge log](governance/MERGE_LOG.md)

## Precedence
Decision register, then requirements mapping, ADRs and issue specs, then the master specification and roadmap, then the blueprint, then the original SDLC document (historical, never edited).
