# Documentation index

Start here. A new session or contributor should read in this order:

1. [CLAUDE.md](../CLAUDE.md): rules, authorisation and the never-list. It points to the owner's [Engineering Operating Constitution](governance/CLAUDE_CODE_CONSTITUTION.md) (A21)
2. [EXECUTION_PROTOCOL.md](EXECUTION_PROTOCOL.md): roles, ticket states, the session steps and the review contract
3. [Progress register](progress-register.md): what is done, open and blocked
4. [Decision register](decision-register.md): **wins over every other document**, and includes the owner decision queue
5. [Complete development roadmap](roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md) and [backlog](roadmap/BACKLOG.md), which holds the single READY ticket
6. [Project master specification](project/PROJECT_MASTER_SPECIFICATION.md): charter, scope, limits
7. The READY ticket, its phase plan in [roadmap/phases/](roadmap/phases/), and its ADRs

AfrikaFX master specification (proposal, 10 Dec 2026): [product/afrikafx/README.md](product/afrikafx/README.md) (assessment, PRD, architecture, capability matrix, accounting and profit allocation, risk register, testing, roadmap, Claude Code batch 12, investor description).

AfrikaFX brand and design system: [brand/BRAND_GUIDELINES.md](brand/BRAND_GUIDELINES.md) (name, logo, wording), [brand/DESIGN_SYSTEM.md](brand/DESIGN_SYSTEM.md) (colours, type, status words, components, accessibility) and [brand/ASSET_REGISTER.md](brand/ASSET_REGISTER.md) (every logo and font file with its licence).

Latest audit: [reports/PROJECT_ALIGNMENT_REPORT_2026-12-05.md](reports/PROJECT_ALIGNMENT_REPORT_2026-12-05.md) (product alignment against the owner's 5 Dec directive). Earlier: [reports/BASELINE_AUDIT_2026-12-03.md](reports/BASELINE_AUDIT_2026-12-03.md).

## Map from the master project instructions (3 Dec 2026) to actual files

The master instructions say to adapt to existing conventions rather than create duplicates. The requested paths on the left; the canonical file on the right.

| Requested | Canonical file |
|---|---|
| `CLAUDE.md` | [CLAUDE.md](../CLAUDE.md) |
| `docs/PROJECT_CHARTER.md` | [project/PROJECT_MASTER_SPECIFICATION.md](project/PROJECT_MASTER_SPECIFICATION.md), section 1 |
| `docs/PRODUCT_REQUIREMENTS.md` | [requirements-mapping.md](requirements-mapping.md) (FR-01..34, NFR-01..10, NEW-1..7, with the source IDs kept) |
| `docs/architecture/SYSTEM_ARCHITECTURE.md` | [architecture/SYSTEM_ARCHITECTURE.md](architecture/SYSTEM_ARCHITECTURE.md) |
| `docs/architecture/DATA_MODEL.md` | [architecture/DATABASE_ARCHITECTURE.md](architecture/DATABASE_ARCHITECTURE.md) |
| `docs/architecture/SECURITY_AND_THREAT_MODEL.md` | [security/THREAT_MODEL.md](security/THREAT_MODEL.md) and [security/SECURITY_CONTROLS.md](security/SECURITY_CONTROLS.md) |
| `docs/architecture/FINANCIAL_SAFETY_SPEC.md` | [architecture/FINANCIAL_SAFETY_SPEC.md](architecture/FINANCIAL_SAFETY_SPEC.md) (new) |
| `docs/architecture/ADR_INDEX.md` | [adr/README.md](adr/README.md) (index added) |
| `docs/roadmap/MASTER_ROADMAP.md` | [roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md](roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md) |
| `docs/roadmap/TRACEABILITY_MATRIX.md` | [roadmap/TRACEABILITY_MATRIX.md](roadmap/TRACEABILITY_MATRIX.md) (new) |
| `docs/decisions/DECISION_REGISTER.md` | [decision-register.md](decision-register.md) |
| `docs/progress/PROGRESS_REGISTER.md` | [progress-register.md](progress-register.md) |
| `docs/quality/DEFINITION_OF_DONE.md` | [quality/DEFINITION_OF_DONE.md](quality/DEFINITION_OF_DONE.md) (new) |
| `docs/quality/TEST_STRATEGY.md` | [development/TESTING_STRATEGY.md](development/TESTING_STRATEGY.md) |
| `docs/operations/RUNBOOK.md` | [operations/RUNBOOK.md](operations/RUNBOOK.md) (new; links the local runbook and incident response) |
| `docs/security/SECRETS_AND_ENVIRONMENT_POLICY.md` | [security/SECRETS_MANAGEMENT.md](security/SECRETS_MANAGEMENT.md), section 6 added |
| `docs/EXECUTION_PROTOCOL.md` | [EXECUTION_PROTOCOL.md](EXECUTION_PROTOCOL.md) (new) |
| `docs/tickets/README.md` and ticket files | [roadmap/BACKLOG.md](roadmap/BACKLOG.md) (states); tickets in [sprint-1/closeout/](sprint-1/closeout/), [sprint-1/issues/](sprint-1/issues/) and [roadmap/issues/](roadmap/issues/) |
| `docs/reports/BASELINE_AUDIT_<date>.md` | [reports/BASELINE_AUDIT_2026-12-03.md](reports/BASELINE_AUDIT_2026-12-03.md) (new) |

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
- [Paper trade export](research/PAPER_TRADE_EXPORT.md): the `paper-trades/v1` format and the weekly paper report (S6-09 Part A)
- [Governance ruleset](governance/main-ruleset.json): the `main` protection as applied (active and enforced; A12, A24)
- [Draft merge policy](governance/MERGE_POLICY.md) and [merge log](governance/MERGE_LOG.md): A22, not adopted; the owner merges every PR (A23)

## Precedence
Decision register, then requirements mapping, ADRs and issue specs, then the master specification and roadmap, then the blueprint, then the original SDLC document (historical, never edited).
