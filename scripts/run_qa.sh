#!/bin/bash

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

cd "$REPO_ROOT"

cleanup_qa_artifacts() {
  rm -f .coverage
  rm -rf frontend/coverage
}

trap cleanup_qa_artifacts EXIT

cleanup_qa_artifacts

# shellcheck source=postgres.sh
source "${REPO_ROOT}/scripts/postgres.sh"
ensure_postgres

uv run pytest backend/tests --cov=backend --cov-report=term-missing
VITE_API_BASE_URL= npm --prefix frontend run test:coverage
