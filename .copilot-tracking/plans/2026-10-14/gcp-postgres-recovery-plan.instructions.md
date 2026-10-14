---
applyTo: '.copilot-tracking/changes/2026-10-14/gcp-postgres-recovery-changes.md'
---
<!-- markdownlint-disable-file -->
# Implementation Plan: Diagnose GCP PostgreSQL Availability

## Overview

Identify why the deployed Oak Report app cannot reach its documented Cloud SQL PostgreSQL dependency, then apply only the evidence-supported, user-approved GCP remediation.

## Objectives

### User Requirements

* The app is no longer working in GCP, and the user suspects a missing PostgreSQL server; identify where relevant servers are configured and plan a diagnosis. Source: user conversation and `.copilot-tracking/research/2026-10-14/gcp-postgres-server-locations-research.md`.

### Derived Objectives

* Verify Cloud SQL instance presence and state before attempting creation. Derived from the production architecture and manual setup documented in `docs/gcp-deployment.md`.
* Distinguish instance provisioning from Cloud Run attachment, database connection settings, IAM, credentials, and schema readiness. Derived from `backend/db/config.py`, `backend/scripts/create_database.py`, and the deployment guide.
* Protect existing data and avoid unapproved billable or destructive production changes. Derived from the unknown live GCP state and the possibility that the instance exists but is misconfigured.

## Context Summary

### Project Files

* `docs/gcp-deployment.md` - Documents Cloud Run, Cloud SQL instance `pokemon-db`, database `pokemon`, manual setup, IAM, and Unix socket attachment.
* `docs/cicd.md` - Describes image deployment and states first-time setup is manual.
* `docker-compose.yml` - Defines local PostgreSQL, not the production instance.
* `.github/workflows/deploy-backend.yml` - Defines a temporary test database for CI.
* `backend/db/config.py` - Defines PostgreSQL connection configuration, not server provisioning.
* `backend/scripts/create_database.py` - Initializes a database on an already reachable PostgreSQL server.
* `backend.Dockerfile` and `frontend.Dockerfile` - Define app server commands, not the production database.

### Server Location Inventory

* Production Cloud SQL instance creation and access: `docs/gcp-deployment.md` (Lines 101-144); Cloud Run attachment and database URL: Lines 295-310.
* Local PostgreSQL container: `docker-compose.yml` (Lines 2-9).
* CI PostgreSQL test service: `.github/workflows/deploy-backend.yml` (Lines 28-30, 54).
* Backend Uvicorn server: `backend.Dockerfile` (Line 20); frontend development server: `frontend.Dockerfile` (Line 13).
* PostgreSQL client configuration, not server provisioning: `backend/db/config.py` (Lines 27-38).
* GCP first-time setup is documented as manual; no Cloud SQL provisioning configuration is defined in this repository: `docs/cicd.md` (Lines 18, 237).

### References

* `.copilot-tracking/research/2026-10-14/gcp-postgres-server-locations-research.md` - Repository findings and recommended first diagnostic.
* `.copilot-tracking/details/2026-10-14/gcp-postgres-recovery-details.md` - Exact operational commands, dependencies, and phase-level success criteria.
* `AGENTS.md` - Project architecture boundaries and database workflow conventions.

### Standards References

* `AGENTS.md` - Keep HTTP, business logic, and data access in established layers; preserve database and migration boundaries.
* `backend/AGENTS.md` and `backend/db/AGENTS.md` - Preserve the existing PostgreSQL provider and connection URL behavior if code changes later become necessary.

## Implementation Checklist

### [ ] Implementation Phase 1: Read-Only GCP Diagnosis

<!-- parallelizable: false -->

* [ ] Step 1.1: Confirm target project and check Cloud SQL `pokemon-db` presence, region, and status.
  * Details: `.copilot-tracking/details/2026-10-14/gcp-postgres-recovery-details.md` (Lines 12-41)
* [ ] Step 1.2: If the instance exists, inspect Cloud Run attachment, runtime database configuration, and logs without exposing secrets.
  * Details: `.copilot-tracking/details/2026-10-14/gcp-postgres-recovery-details.md` (Lines 43-73)
* [ ] Step 1.3: Verify Cloud Run service account access, database readiness, and migration/schema state.
  * Details: `.copilot-tracking/details/2026-10-14/gcp-postgres-recovery-details.md` (Lines 75-95)
* [ ] Step 1.4: Identify the failing layer and choose a remediation branch based on evidence.
  * Details: `.copilot-tracking/details/2026-10-14/gcp-postgres-recovery-details.md` (Lines 97-109)

### [ ] Implementation Phase 2: Conditional Remediation

<!-- parallelizable: false -->

* [ ] Step 2.1: Apply only the diagnosed production repair after explicit approval; if Cloud SQL is absent, confirm region, cost, backup, and recovery requirements before provisioning.
  * Details: `.copilot-tracking/details/2026-10-14/gcp-postgres-recovery-details.md` (Lines 111-136)
* [ ] Step 2.2: Verify backend health, a PostgreSQL-backed workflow, and relevant Cloud Run logs.
  * Details: `.copilot-tracking/details/2026-10-14/gcp-postgres-recovery-details.md` (Lines 138-150)

### [ ] Implementation Phase 3: Validation and Handoff

<!-- parallelizable: false -->

* [ ] Step 3.1: Record the verified cause, change, health-check evidence, and remaining blockers without including secrets.
* [ ] Step 3.1: Validate the live instance and database-backed workflow, then record the verified cause and evidence without including secrets.
  * Details: `.copilot-tracking/details/2026-10-14/gcp-postgres-recovery-details.md` (Lines 157-172)
* [ ] Step 3.2: If a production validation check fails, return to the diagnosis step matching the failing layer; stop before another production change until evidence is reviewed and approval is obtained.
  * Details: `.copilot-tracking/details/2026-10-14/gcp-postgres-recovery-details.md` (Lines 174-187)
* [ ] Step 3.3: Hand off access blockers and deferred work with only non-secret evidence.
  * Details: `.copilot-tracking/details/2026-10-14/gcp-postgres-recovery-details.md` (Lines 189-202)

## Planning Log

See `.copilot-tracking/plans/logs/2026-10-14/gcp-postgres-recovery-log.md` for unaddressed live-state research, the conditional remediation decision, alternatives, and follow-on work.

## Dependencies

* Google Cloud SDK (`gcloud`) authenticated to the intended GCP project.
* Read access to Cloud SQL and Cloud Run; production changes require appropriate IAM and user approval.
* Project ID, Cloud Run service name and region, and runtime service account identity.
* No repository code changes are assumed unless live diagnosis exposes a tracked configuration defect.

## Success Criteria

* The live cause is identified at a specific infrastructure or application configuration layer. Traces to: user-reported GCP outage and research findings.
* The database-backed production workflow works after approved remediation, or remaining blockers and required permissions are documented. Traces to: research findings and implementation details Step 3.1.
* No resource is recreated and no secret is exposed without an evidence-based need and approval. Traces to: DD-01 in the Planning Log.
