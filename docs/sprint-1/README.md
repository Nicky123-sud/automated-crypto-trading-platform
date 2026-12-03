# Sprint 1 issue specifications

Prepared in Phase 0 (Assignment F). **Published on 3 Dec 2026** after the owner approved Sprint 1 (A19), as GitHub issues #2 (S1-01) to #13 (S1-12) in milestone "Phase 1: Foundation and financial core". S1-13 (#27, knowledge base) was added from the owner's directive of 3 Dec 2026. Current status per issue: [PHASE_01_FOUNDATION.md](../roadmap/phases/PHASE_01_FOUNDATION.md). The commands below are kept as the record of how they were created; do not re-run them.

| ID | Title | Priority | Complexity | Depends on |
|---|---|---|---|---|
| [S1-01](issues/S1-01-repo-governance.md) | Repository governance and documentation baseline | critical | S | Owner approval of the Phase 0 package |
| [S1-02](issues/S1-02-tooling.md) | Python and web tooling with pinned dependencies and secret scanning | critical | M | S1-01 |
| [S1-03](issues/S1-03-ci-security-scans.md) | CI pipeline with tests, coverage gates and security scans | critical | M | S1-02 |
| [S1-04](issues/S1-04-local-stack.md) | Local Docker stack with dry-run-only Freqtrade | high | M | S1-02 |
| [S1-05](issues/S1-05-migrations.md) | Baseline database schema and migrations | high | M | S1-04 |
| [S1-06](issues/S1-06-money-core.md) | Decimal money core and position sizing | critical | M | S1-02 |
| [S1-07](issues/S1-07-metrics.md) | Performance metrics library | high | M | S1-06 |
| [S1-08](issues/S1-08-candles.md) | Public candle downloader with gap report | high | M | S1-05 |
| [S1-09](issues/S1-09-orderbook-recorder.md) | L2 order-book and trade recorder | medium | M | S1-05 |
| [S1-10](issues/S1-10-key-permission-checker.md) | Exchange key permission checker | critical | S | S1-06 |
| [S1-11](issues/S1-11-spikes.md) | Spikes: Freqtrade entry paths (M18) and testnet stop orders (M19) | high | M | S1-04 |
| [S1-12](issues/S1-12-terraform-skeleton.md) | Terraform skeleton for platform and watchdog accounts | medium | S | S1-03 |

## Commands used to create the issues (already run on 3 Dec 2026)

```sh
gh issue create --title "[S1-01] Repository governance and documentation baseline" --body-file docs/sprint-1/issues/S1-01-repo-governance.md --label "priority:critical,type:governance,area:devops" --milestone "Phase 1: Foundation and financial core"
gh issue create --title "[S1-02] Python and web tooling with pinned dependencies and secret scanning" --body-file docs/sprint-1/issues/S1-02-tooling.md --label "priority:critical,type:feature,area:devops" --milestone "Phase 1: Foundation and financial core"
gh issue create --title "[S1-03] CI pipeline with tests, coverage gates and security scans" --body-file docs/sprint-1/issues/S1-03-ci-security-scans.md --label "priority:critical,type:security,area:devops" --milestone "Phase 1: Foundation and financial core"
gh issue create --title "[S1-04] Local Docker stack with dry-run-only Freqtrade" --body-file docs/sprint-1/issues/S1-04-local-stack.md --label "priority:high,type:feature,area:infrastructure,area:trading" --milestone "Phase 1: Foundation and financial core"
gh issue create --title "[S1-05] Baseline database schema and migrations" --body-file docs/sprint-1/issues/S1-05-migrations.md --label "priority:high,type:feature,area:backend" --milestone "Phase 1: Foundation and financial core"
gh issue create --title "[S1-06] Decimal money core and position sizing" --body-file docs/sprint-1/issues/S1-06-money-core.md --label "priority:critical,type:feature,area:risk" --milestone "Phase 1: Foundation and financial core"
gh issue create --title "[S1-07] Performance metrics library" --body-file docs/sprint-1/issues/S1-07-metrics.md --label "priority:high,type:feature,area:trading" --milestone "Phase 1: Foundation and financial core"
gh issue create --title "[S1-08] Public candle downloader with gap report" --body-file docs/sprint-1/issues/S1-08-candles.md --label "priority:high,type:feature,area:trading" --milestone "Phase 1: Foundation and financial core"
gh issue create --title "[S1-09] L2 order-book and trade recorder" --body-file docs/sprint-1/issues/S1-09-orderbook-recorder.md --label "priority:medium,type:feature,area:trading" --milestone "Phase 1: Foundation and financial core"
gh issue create --title "[S1-10] Exchange key permission checker" --body-file docs/sprint-1/issues/S1-10-key-permission-checker.md --label "priority:critical,type:security,area:trading" --milestone "Phase 1: Foundation and financial core"
gh issue create --title "[S1-11] Spikes: Freqtrade entry paths (M18) and testnet stop orders (M19)" --body-file docs/sprint-1/issues/S1-11-spikes.md --label "priority:high,type:research,area:trading" --milestone "Phase 1: Foundation and financial core"
gh issue create --title "[S1-12] Terraform skeleton for platform and watchdog accounts" --body-file docs/sprint-1/issues/S1-12-terraform-skeleton.md --label "priority:medium,type:feature,area:infrastructure" --milestone "Phase 1: Foundation and financial core"
```


## Closeout
The remaining Phase 1 work is defined as tickets CO-1 to CO-9 in [closeout/](closeout/README.md). Their states are in [BACKLOG.md](../roadmap/BACKLOG.md).
