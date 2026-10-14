<!-- markdownlint-disable-file -->
# Planning Log: Diagnose GCP PostgreSQL Availability

## Discrepancy Log

Gaps and differences identified between research findings and the implementation plan.

### Unaddressed Research Items

* None. The live GCP state remains unverified and is a planned diagnosis dependency, not an unaddressed repository research item.

### Resolved Findings

* DR-01: Exact production, local, CI, and app-server declaration locations were missing from the original plan. Resolved by adding the Server Location Inventory with source line references and the manual-provisioning finding.
* DR-02: The original plan lacked a failed-validation route. Resolved by adding a return-to-diagnosis step and a separate blocker handoff while preserving the approval gate for further production changes.
* DR-03: An unfiltered Cloud Run description and raw log output could expose database credentials or sensitive application data. Resolved by using an allowlisted service projection, checking the Cloud SQL attachment in the Cloud Run Connections view without opening environment variables, and prohibiting raw log/output sharing.
* DR-04: Phase 3 step numbering differed between plan and details. Resolved by aligning Step 3.1 validation, Step 3.2 failure routing, and Step 3.3 blocker handoff in both files.

### Plan Deviations from Research

* DD-01: The plan adds an explicit user-approval gate before production-changing remediation.
  * Research recommends checking for `pokemon-db` first and following manual creation instructions if it is absent after confirming project, region, and recovery requirements.
  * Plan implements read-only diagnosis first, then performs only evidence-supported remediation after explicit user approval.
  * Rationale: This is a justified safeguard beyond the research recommendation, not a conflicting recovery approach. It prevents unapproved billable or destructive changes when live state and data-recovery needs are not yet known. No GCP action is authorized by this validation; remediation remains a future conditional branch requiring explicit approval.

## Implementation Paths Considered

### Selected: Diagnose first, remediate conditionally

* Approach: Inspect the intended GCP project's Cloud SQL instance, then Cloud Run attachment, IAM, database readiness, and logs. Change production resources only after a failing layer is identified and the user approves the relevant action.
* Rationale: Matches the documented architecture while preserving data and avoiding an unsupported assumption about live GCP state.
* Evidence: `.copilot-tracking/research/2026-10-14/gcp-postgres-server-locations-research.md` (Lines 39-49, 110-158)

### IP-01: Recreate Cloud SQL immediately

* Approach: Create a new Cloud SQL PostgreSQL instance and database based on the deployment guide before checking whether the existing instance is present.
* Trade-offs: May restore service if the instance is truly gone, but risks duplicate billable resources, a disconnected app configuration, and confusion or loss around existing data.
* Rejection rationale: The repository recommends checking for the documented `pokemon-db` instance first; an outage does not prove the instance is absent.

### IP-02: Introduce GCP infrastructure-as-code as part of incident recovery

* Approach: Add Terraform or another provisioning framework for Cloud SQL and Cloud Run configuration, then deploy through it.
* Trade-offs: Improves reproducibility over time but expands scope, requires project-specific decisions and state management, and does not directly establish the current cause.
* Rejection rationale: The repository currently documents manual first-time setup, and no GCP project/state details are available. Keep infrastructure-as-code as follow-on work rather than mixing it into diagnosis.

## Suggested Follow-On Work

* WI-01: Add managed GCP infrastructure-as-code — Define and review Terraform or equivalent for Cloud SQL, Cloud Run attachment, IAM, and secret references after the incident is understood. (Priority: Medium; effort: Large)
  * Source: `docs/cicd.md` states initial infrastructure setup is manual; the research found no declarative GCP provisioning configuration.
  * Dependency: Confirm intended GCP project, regions, resource sizing, backup policy, and deployment ownership.
* WI-02: Add a production deployment verification checklist — Document non-secret checks for Cloud SQL instance state, Cloud Run attachment, IAM, and a database-backed health path. (Priority: Low; effort: Small)
  * Source: The diagnostic plan spans existing deployment and database guidance in `docs/gcp-deployment.md`.
  * Dependency: None; use the confirmed incident findings to keep the checklist accurate.
