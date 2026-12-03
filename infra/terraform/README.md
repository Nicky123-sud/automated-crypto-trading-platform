# Terraform skeleton (S1-12)

Two AWS accounts modelled as code, as ADR-004 requires: the **platform** account (engine key, logs,
and one role the watchdog may assume to stop the engine service) and the separate **watchdog**
account (alert topic, logs, and a role that can only publish alerts and assume that stop role).

**Nothing here is applied.** `terraform apply`, a remote backend and any AWS account creation are
not authorised (decision A19) and need the owner's separate written approval because they cost
money. CI runs only `terraform fmt -check`, `init -backend=false`, `validate` and Checkov, with no
AWS credentials.

- Account IDs, region and role ARNs are variables supplied at plan time and are never committed
  (public repository). `*.tfvars`, `*.tfplan`, `.terraform/` and state files are gitignored.
- No exchange keys are modelled in AWS. Exchange keys stay out of Actions secrets (CLAUDE.md).
- Region is not chosen yet; it is an owner decision.

Layout: `modules/platform-account`, `modules/watchdog-account`, and one root per account in `envs/`.
