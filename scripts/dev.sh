#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

backend_pid=""
frontend_pid=""

stop_servers() {
  if [[ -n "${backend_pid}" ]]; then
    kill -- "-${backend_pid}" 2>/dev/null || kill "${backend_pid}" 2>/dev/null || true
  fi
  if [[ -n "${frontend_pid}" ]]; then
    kill -- "-${frontend_pid}" 2>/dev/null || kill "${frontend_pid}" 2>/dev/null || true
  fi
  wait 2>/dev/null || true
}

cleanup() {
  trap - EXIT INT TERM
  stop_servers
}

on_signal() {
  trap - EXIT INT TERM
  echo
  echo "Stopping API and frontend. Postgres keeps running."
  stop_servers
  exit 130
}

trap cleanup EXIT
trap on_signal INT TERM

# Empty shell exports block python-dotenv from reading the root .env file.
if [[ -z "${SCRYDEX_API_KEY:-}" ]]; then
  unset SCRYDEX_API_KEY
fi
if [[ -z "${SCRYDEX_TEAM_ID:-}" ]]; then
  unset SCRYDEX_TEAM_ID
fi

# shellcheck source=postgres.sh
source "${REPO_ROOT}/scripts/postgres.sh"
ensure_postgres

echo "Applying migrations..."
uv run python -c 'from dotenv import load_dotenv; import subprocess, sys; load_dotenv(); raise SystemExit(subprocess.call([sys.executable, "-m", "alembic", "upgrade", "head"]))'

echo "Starting API and frontend..."
echo "App: https://localhost:5173"
echo "API: http://localhost:8000/docs"
echo "Press Ctrl+C to stop the API and frontend."

setsid uv run uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload &
backend_pid=$!

setsid npm --prefix frontend run dev -- --host 0.0.0.0 --port 5173 &
frontend_pid=$!

set +e
wait -n "${backend_pid}" "${frontend_pid}"
status=$?
set -e
exit "${status}"
