<!-- markdownlint-disable-file -->
# Task Research: GCP PostgreSQL Server Locations

Research the repository's server declarations to identify where the GCP PostgreSQL server is configured and whether its provisioning is automated.

## Task Implementation Requests

* Identify repository paths and exact lines where production, local, and test servers are declared.
* Distinguish server provisioning from application connection settings and app-server commands.
* Recommend the first check for a missing PostgreSQL service in GCP.

## Scope and Success Criteria

* Scope: GCP deployment guidance, Docker Compose, CI test services, app container commands, and backend database connection configuration.
* Assumptions: The intended production database architecture remains the one documented in this checkout. The repository does not provide access to the user's live GCP project.
* Success Criteria:
  * Provide exact source locations for PostgreSQL and application servers.
  * State whether GCP PostgreSQL provisioning is declarative or automated in this repository.
  * Provide a non-destructive diagnostic next step.

## Outline

* Production database and Cloud Run configuration
* Local, CI, and application server declarations
* Connection configuration versus provisioning
* Recommended diagnostic and alternatives

## Potential Next Research

* Verify whether the `pokemon-db` Cloud SQL instance exists and is healthy in the intended GCP project.
  * Reasoning: Repository documentation cannot establish the current state of live GCP resources.
  * Reference: `docs/gcp-deployment.md`, lines 135-137

## Research Executed

### File Analysis

* `docs/gcp-deployment.md`
  * Lines 3-7 describe production architecture: Cloud Run backend, Cloud SQL for PostgreSQL, and Firebase Hosting frontend.
  * Lines 101-124 give manual Cloud SQL PostgreSQL 16 instance and database setup instructions, including instance `pokemon-db` and database `pokemon`.
  * Lines 135-144 describe checking the instance status and granting the Cloud Run service account Cloud SQL client access.
  * Lines 295-310 deploy the backend with a Cloud SQL attachment and database connection URL using a Cloud SQL Unix socket.
* `docs/cicd.md`
  * Line 18 explains the backend workflow deploys an image and preserves existing Cloud Run configuration.
  * Line 237 states first-time setup is manual. The deployment workflow does not provision the initial Cloud SQL service or connection.
* `docker-compose.yml`
  * Lines 2-9 define local `postgres` using the PostgreSQL 16 image and publish port 5432.
  * Lines 47 and 65 map backend and frontend app ports; these are not the production database.
* `.github/workflows/deploy-backend.yml`
  * Lines 28-30 define a temporary PostgreSQL service for CI tests; line 54 configures the test connection. It is not a persistent production database.
* `backend.Dockerfile`
  * Line 20 runs the backend with Uvicorn on port 8000.
* `frontend.Dockerfile`
  * Line 13 runs the frontend development server on port 5173.
* `backend/db/config.py`
  * Lines 27-38 build PostgreSQL connection settings from `POSTGRES_*` defaults, while `DATABASE_URL` takes precedence. These settings describe how the app connects, not how a server is provisioned.
* `backend/scripts/create_database.py`
  * Lines 25, 33, and 40 connect to an existing PostgreSQL server, create a database, and run initialization. This script does not create a Cloud SQL instance.
* `AGENTS.md`
  * Lines 21-23 list local PostgreSQL and Uvicorn startup commands.
* `backend/AGENTS.md`
  * Line 36 notes the required `DATA_PROVIDER=postgres` setting for relevant repositories.
* `backend/db/AGENTS.md`
  * Line 33 documents preserving the `DATABASE_URL` fallback.

### Code Search Results

* Cloud SQL and PostgreSQL server declarations
  * Production: `docs/gcp-deployment.md`, especially lines 101-144 and 295-310.
  * Local container: `docker-compose.yml`, lines 2-9.
  * Temporary test container: `.github/workflows/deploy-backend.yml`, lines 28-30 and 54.
* App server commands
  * Backend: `backend.Dockerfile`, line 20.
  * Frontend development server: `frontend.Dockerfile`, line 13.
* Connection configuration
  * `backend/db/config.py`, lines 27-38.

### External Research

* No external sources used. Findings concern repository configuration only.

### Project Conventions

* Standards referenced: `AGENTS.md` architecture and database guidance; `backend/AGENTS.md`; `backend/db/AGENTS.md`.
* Instructions followed: Keep database provisioning distinct from application code and do not infer live cloud state from repository configuration.

## Key Discoveries

### Project Structure

Production expects Cloud Run for the backend, Cloud SQL for PostgreSQL, and Firebase Hosting for the frontend. The production database resource is a managed Cloud SQL instance named `pokemon-db`, with an application database named `pokemon`.

The repository documents manual creation and connection steps but contains no declarative GCP provisioning configuration for the Cloud SQL instance. CI deploys application code, while its PostgreSQL container exists only for tests.

### Implementation Patterns

* `docker-compose.yml` starts a local Postgres container; it is not a production service.
* `backend/db/config.py` configures client connection settings; it does not start a Postgres server.
* `backend/scripts/create_database.py` operates against a reachable Postgres server; it does not provision a Cloud SQL instance.
* GCP setup and Cloud Run attachment instructions are documented in `docs/gcp-deployment.md`.

### Complete Examples

Check whether Cloud SQL instances exist in the currently selected GCP project:

```bash
gcloud sql instances list
```

The deployment guide identifies `pokemon-db` as the expected instance and describes checking that its state is `RUNNABLE` at `docs/gcp-deployment.md`, lines 135-137.

### API and Schema Documentation

* Cloud SQL instance creation and database setup: `docs/gcp-deployment.md`, lines 101-124.
* Cloud SQL attachment and connection URL on Cloud Run: `docs/gcp-deployment.md`, lines 295-310.
* Database URL behavior: `backend/db/config.py`, lines 27-38.

### Configuration Examples

The documented production connection uses a Cloud SQL Unix socket, with the instance attached to the Cloud Run backend. See the deploy command and explanation in `docs/gcp-deployment.md`, lines 295-310. Local configuration defaults to a local host, while `DATABASE_URL` takes precedence in `backend/db/config.py`, lines 27-38.

## Technical Scenarios

### Diagnose a Missing Production PostgreSQL Service

The problem statement suspects that the application no longer works in GCP because a PostgreSQL server is missing. The repository confirms that production relies on Cloud SQL, but cannot reveal whether the live instance currently exists or is reachable.

**Requirements:**

* Check the intended GCP project before creating or changing resources.
* Confirm `pokemon-db` exists and is in `RUNNABLE` state.
* If it exists, inspect Cloud Run's Cloud SQL attachment, connection URL, credentials, and Cloud SQL client IAM binding.

**Preferred Approach:**

* First run `gcloud sql instances list` while authenticated to the intended project. Compare the result with `pokemon-db`; the deployment guide explicitly gives this as the instance check. This is read-only and avoids creating a duplicate database.
* If the instance is absent, follow the manual Cloud SQL creation steps in `docs/gcp-deployment.md`, lines 101-124, after confirming project, region, and desired data recovery requirements.
* If it exists, verify its state and then compare the Cloud Run configuration against the documented attachment and socket URL in `docs/gcp-deployment.md`, lines 135-144 and 295-310.

```text
Production: Cloud Run backend -> Cloud SQL PostgreSQL instance `pokemon-db` -> database `pokemon`
Local:      Docker Compose -> PostgreSQL container on port 5432
CI:         GitHub Actions -> temporary PostgreSQL service for tests
```

**Implementation Details:**

The relevant server locations are:

* GCP production PostgreSQL: `docs/gcp-deployment.md`, lines 101-144.
* Cloud Run database attachment: `docs/gcp-deployment.md`, lines 295-310.
* Local Postgres service: `docker-compose.yml`, lines 2-9.
* CI Postgres test service: `.github/workflows/deploy-backend.yml`, lines 28-30.
* Backend Uvicorn server: `backend.Dockerfile`, line 20.
* Frontend development server: `frontend.Dockerfile`, line 13.
* Database connection configuration: `backend/db/config.py`, lines 27-38.

No code change is recommended based on repository evidence alone. A live GCP check is required to determine whether provisioning is the cause.

#### Considered Alternatives

* Treat the Compose PostgreSQL container as the production database. Rejected because Compose defines a local container, while production documentation specifies Cloud SQL.
* Treat `create_database.py` or `DATABASE_URL` as server provisioning. Rejected because they create a database on or configure a connection to an already available server; neither creates the Cloud SQL instance.
* Create a new Cloud SQL instance immediately. Rejected as the first action because it may duplicate an existing resource or complicate data recovery. Check the intended project and existing instance first.
