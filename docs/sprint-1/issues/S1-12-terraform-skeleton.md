# [S1-12] Terraform skeleton for platform and watchdog accounts

Labels: `priority:medium`, `type:feature`, `area:infrastructure`. Milestone: Phase 1: Foundation and financial core. Status: **draft, not created**.

## 1. Objective
Model the two AWS accounts as code without applying anything.

## 2. Background
ADR-004 watchdog in a separate account. No cloud cost without approval.

## 3. Requirements
- Modules for platform and watchdog accounts
- terraform validate and Checkov pass
- No backend credentials, no apply

## 4. Files or modules likely affected
- infra/terraform/

## 5. Dependencies
S1-03

## 6. Security considerations
No production credentials, no live venue, no AWS apply. Testnet keys and public data only. Secrets never enter the repo, logs or CI output.

## 7. Implementation instructions
- Local state only; CI runs validate and Checkov
- Follow CLAUDE.md: branch, draft PR with the template, progress-register entry.

## 8. Testing requirements
terraform validate; Checkov.

## 9. Acceptance criteria
- Validate and Checkov pass in CI
- No resources exist in AWS

## 10. Required evidence of completion
CI output. Recorded in docs/progress-register.md. Generated code alone is not evidence.

## 11. Out of scope
terraform apply. AWS account creation.

## 12. Related requirements and ADRs
NEW-1, NFR-03, ADR-004

## 13. Priority and complexity
Priority: medium. Complexity: S.
