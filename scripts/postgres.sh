#!/usr/bin/env bash

container_cli() {
  if command -v docker >/dev/null 2>&1; then
    printf '%s\n' docker
    return 0
  fi
  if command -v podman >/dev/null 2>&1; then
    printf '%s\n' podman
    return 0
  fi
  echo "Install Docker or Podman to start Postgres." >&2
  return 1
}

postgres_is_listening() {
  if command -v pg_isready >/dev/null 2>&1; then
    pg_isready -h 127.0.0.1 -p 5432 >/dev/null 2>&1
    return
  fi
  timeout 1 bash -c ':</dev/tcp/127.0.0.1/5432' >/dev/null 2>&1
}

ensure_postgres() {
  if postgres_is_listening; then
    echo "Postgres is already running on localhost:5432."
    return 0
  fi

  local cli
  cli="$(container_cli)"
  echo "Starting Postgres with ${cli} compose..."
  "${cli}" compose up -d postgres

  for _ in {1..30}; do
    if postgres_is_listening; then
      return 0
    fi
    sleep 1
  done

  echo "Postgres did not start listening on localhost:5432." >&2
  return 1
}
