<!-- markdownlint-disable-file -->
# Implementation Details: Diagnose GCP PostgreSQL Availability

## Context Reference

Sources: User conversation requesting help with an app no longer working in GCP and suspected missing PostgreSQL; `.copilot-tracking/research/2026-10-14/gcp-postgres-server-locations-research.md`; `AGENTS.md`.

## Implementation Phase 1: Read-Only GCP Diagnosis

<!-- parallelizable: false -->

### Step 1.1: Confirm target GCP context and Cloud SQL instance

Run read-only commands using the intended GCP account and project. Record the active project before querying resources. Look for the documented `pokemon-db` instance, verify its region and lifecycle state, and do not create or modify resources during this step.

Commands:

```powershell
gcloud config get-value project
gcloud sql instances list
gcloud sql instances describe pokemon-db --project PROJECT_ID
```

Files:
* No repository files. This step inspects live GCP configuration.

Discrepancy references:
* None. The research's recommended first check is retained.

Success criteria:
* The target project is confirmed with the user or against the deployment's known project.
* `pokemon-db` is confirmed present or absent, and its state and region are recorded.

Context references:
* `.copilot-tracking/research/2026-10-14/gcp-postgres-server-locations-research.md` (Lines 39-44, 110-143) - Production Cloud SQL declarations and non-destructive initial check.
* `docs/gcp-deployment.md` (Lines 101-144) - Manual instance setup, status check, and Cloud SQL IAM role.

Dependencies:
* `gcloud` CLI installed and authenticated.
* Permission to inspect Cloud SQL resources in the intended project.
* Confirm the intended GCP project before interpreting an empty result.

### Step 1.2: Verify Cloud Run attachment and runtime database configuration

If the Cloud SQL instance exists, inspect the deployed Cloud Run service's Cloud SQL attachment, region, and runtime service account. Compare with the documented Unix socket connection URL and instance connection name. Do not retrieve, print, or share raw service configuration or environment-variable values. Use the Cloud Run console's Connections view to check the Cloud SQL attachment without opening environment variables; verify secret references and versions without revealing values.

Use an allowlisted projection for non-secret service identity and status only. Never run or share an unfiltered service description:

```powershell
gcloud run services describe SERVICE --region REGION --project PROJECT_ID --format="yaml(metadata.name,status.url,status.conditions,spec.template.spec.serviceAccountName)"
gcloud sql instances describe pokemon-db --project PROJECT_ID
```

For logs, inspect the Cloud Run log viewer for database connection errors. Do not copy raw logs into a handoff; redact request data, tokens, credentials, and personal information from any excerpt.

Files:
* No repository files. This step inspects live GCP configuration and logs.

Discrepancy references:
* None. The checks follow the documented Cloud Run/Cloud SQL architecture.

Success criteria:
* Cloud Run is attached to the expected Cloud SQL instance.
* The deployed database connection targets the expected database and Cloud SQL Unix socket path, verified without displaying credentials.
* Redacted log evidence identifies whether failure is connection, authentication, migration, or another runtime issue.

Context references:
* `.copilot-tracking/research/2026-10-14/gcp-postgres-server-locations-research.md` (Lines 44-49, 145-158) - Deployment connection configuration and distinction from provisioning.
* `docs/gcp-deployment.md` (Lines 295-310) - Deployment command and Cloud SQL attachment.
* `backend/db/config.py` (Lines 27-38) - Application connection setting precedence.

Dependencies:
* Step 1.1 confirms an existing instance and target project.
* Identify the deployed Cloud Run service and region from the deployment configuration or user-provided project context.

### Step 1.3: Check Cloud Run identity and database readiness

Verify that the Cloud Run runtime service account has `roles/cloudsql.client`, that the Cloud SQL instance accepts connections, and that the `pokemon` database exists. Check the application's migration status only after connection settings are confirmed. Avoid changing credentials or IAM until the failing check is identified.

Files:
* No repository files unless a migration repair is explicitly approved in a later task.

Discrepancy references:
* None.

Success criteria:
* The Cloud Run identity and Cloud SQL client grant are identified and checked.
* Database existence and readiness are distinguished from instance existence.
* Any schema mismatch is recorded separately from connectivity failure.

Context references:
* `docs/gcp-deployment.md` (Lines 124-144) - Database creation and Cloud SQL client IAM configuration.
* `backend/scripts/create_database.py` (Lines 25-40) - Script assumes a reachable PostgreSQL server and performs database initialization.

Dependencies:
* Steps 1.1 and 1.2 completion.

### Step 1.4: Validate diagnosis and choose remediation branch

Summarize evidence and map it to one outcome: missing instance, stopped/unhealthy instance, Cloud Run attachment/configuration problem, IAM problem, credentials problem, or database/schema problem. Confirm recovery and data-retention requirements before any destructive or billable resource operation.

Files:
* No repository files.

Success criteria:
* A specific failing layer is supported by command output or Cloud Run logs.
* The recommended next action does not assume the database is missing solely because the app is unavailable.

Dependencies:
* Steps 1.1-1.3 completion.

## Implementation Phase 2: Conditional Remediation

<!-- parallelizable: false -->

### Step 2.1: Restore the diagnosed GCP dependency

Perform only the remediation supported by Phase 1 and explicitly approved by the user. If the instance is absent, confirm project, region, sizing, backups, and whether an existing database must be recovered before following the manual Cloud SQL setup instructions. If the instance exists, repair only the identified Cloud Run attachment, IAM binding, secret reference, or database setup. Do not recreate a database or rotate credentials without a recovery plan.

Files:
* No repository files by default. Update repository deployment configuration only if the diagnosis demonstrates that tracked configuration is wrong and the user requests that code/configuration change.

Discrepancy references:
* DD-01 in the Planning Log: GCP setup is documented as manual and is not represented by infrastructure-as-code in this repository.

Success criteria:
* The affected Cloud SQL or Cloud Run configuration matches the intended architecture.
* A connection from the deployed backend succeeds without exposing credentials.
* Data preservation and backup requirements are satisfied before any destructive operation.

Context references:
* `docs/gcp-deployment.md` (Lines 101-144, 295-310) - Manual provisioning and Cloud Run attachment instructions.
* `docs/cicd.md` (Lines 18, 237) - CI/CD deploys application code and expects first-time infrastructure setup to be manual.

Dependencies:
* Phase 1 diagnosis complete.
* User approval for any billable, destructive, or production-changing action.

### Step 2.2: Verify the production application workflow

After remediation, verify backend health, an application path that reads PostgreSQL, and recent Cloud Run logs. Confirm frontend/API integration if database-backed backend requests now succeed.

Files:
* No repository files unless verification exposes a distinct code defect.

Success criteria:
* Backend readiness and a database-backed workflow succeed in the target production environment.
* No new database connectivity or authentication errors appear in the relevant logs.

Dependencies:
* Step 2.1 completion.

## Implementation Phase 3: Validation and Handoff

<!-- parallelizable: false -->

### Step 3.1: Validate production and record outcome

Validate the live instance, Cloud Run attachment, and backend workflow, then document the confirmed root cause, any GCP resource/configuration changed, verification evidence, and follow-up work. If no live GCP access is available, hand off the read-only commands and request the minimum non-secret output needed to continue.

Validation commands:
* `gcloud sql instances list` - confirm instance presence and state in the intended project.
* `gcloud run services describe SERVICE --region REGION --project PROJECT_ID --format="yaml(metadata.name,status.url,status.conditions,spec.template.spec.serviceAccountName)"` - confirm allowlisted service identity and status without displaying environment values.
* Use Cloud Run's Connections view to check the Cloud SQL attachment; inspect connection-related logs only in the console and redact any evidence before sharing.

Success criteria:
* Diagnosis and remediation outcome are traceable to observed GCP output.
* No secrets or sensitive values are copied into the handoff.
* Any unperformed changes or validation gaps are explicit.

Dependencies:
* Phases 1 and 2 completed, or a clear access blocker recorded.

### Step 3.2: Route failed production validation

If any post-remediation check fails, return to the relevant Phase 1 diagnostic step based on the observed error: instance state to Step 1.1, Cloud Run attachment or connection URL to Step 1.2, IAM/database readiness/schema to Step 1.3, or unclear evidence to Step 1.4. Record the new evidence and stop before making another production change. Further changes require renewed user approval and a documented data-recovery check when they could affect stored data.

Files:
* No repository files unless a distinct code defect is confirmed and the user requests a code change.

Success criteria:
* Each failed check maps to a named diagnosis step and the observed evidence is recorded.
* No repeated or additional production modification occurs without evidence and explicit approval.
* If the failure cannot be diagnosed with available access, hand off the minimal non-secret output and required permissions.

Dependencies:
* Step 3.1 validation results.

### Step 3.3: Hand off blockers and deferred work

If diagnosis or verification cannot be completed, document the missing access, permissions, non-secret evidence, and next approved action. Record follow-on work separately from incident remediation.

Files:
* No repository files unless the user asks for documentation or code changes based on confirmed findings.

Success criteria:
* The handoff contains no raw service configuration, secret values, or unredacted logs.
* Outstanding validation and permissions gaps are explicit.
* Any further production change remains gated on evidence and user approval.

Dependencies:
* Steps 3.1 and 3.2 completion, or an access blocker that prevents validation.

## Dependencies

* Google Cloud SDK (`gcloud`) and authentication to the intended GCP project.
* Read access to Cloud SQL and Cloud Run; production changes require appropriate IAM and user approval.
* Cloud Run service name, region, project ID, and service account identity.
* Repository's documented intended architecture: Cloud Run backend, Cloud SQL PostgreSQL instance `pokemon-db`, database `pokemon`.

## Success Criteria

* The live cause of the GCP outage is identified at a specific infrastructure or application configuration layer.
* The app's production database dependency is restored only when needed and with data safeguards.
* The backend's database-backed workflow is verified, or access/permission blockers are handed off with precise next steps.
