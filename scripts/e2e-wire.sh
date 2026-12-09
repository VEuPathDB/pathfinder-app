#!/usr/bin/env bash
# The e2e suite on recorded WDK answers.
#   replay [--no-build] [playwright args]  the suite against apps/web/e2e/wire (Mac, CI)
#   catalogs                       build the catalog snapshots from QA through wdk-wire
#   record --test <spec:line> ...  record the named tests against QA
#   record --all                   record the whole suite
#   refresh                        re-send every recording to QA
# catalogs, record and refresh read WDK_TEST_EMAIL and WDK_TEST_PASSWORD from the shell.
# catalogs, record and refresh reach QA from inside the VEuPathDB network, or
# through the HTTP proxy WIRE_UPSTREAM names, as the wdk-wire container sees it.
# Outside the network, a record run also takes WDK_TEST_TOKEN from the shell.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

ENV_FILE="${E2E_ENV_FILE:-.env.test}"
WIRE="apps/web/e2e/wire"
REPLAY_FILES=(-f docker-compose.yml -f docker-compose.e2e.yml)
RECORD_FILES=("${REPLAY_FILES[@]}" -f docker-compose.e2e-wire-record.yml)
RECORD_LOGS="${RECORD_LOGS:-apps/web/test-results/record-stack.log}"
SERVICES=(db wdk-wire api worker web)
READY_TRIES=300

compose() {
  docker compose --env-file "$ENV_FILE" "$@"
}

need_account() {
  if [ -z "${WDK_TEST_EMAIL:-}" ] || [ -z "${WDK_TEST_PASSWORD:-}" ]; then
    echo "export WDK_TEST_EMAIL and WDK_TEST_PASSWORD first" >&2
    exit 2
  fi
}

stack_healthy() {
  curl -fsS http://localhost:8000/health/ready > /dev/null 2>&1 \
    && curl -fsS http://localhost:3000/strategist/ > /dev/null 2>&1 \
    && curl -fsS http://localhost:8000/health/system | grep -q '"workerAlive":true'
}

wait_for_stack() {
  for _ in $(seq 1 "$READY_TRIES"); do
    if stack_healthy; then
      return 0
    fi
    sleep 1
  done
  echo "the stack did not become ready" >&2
  compose "${REPLAY_FILES[@]}" logs --no-color --tail 80 wdk-wire api worker >&2
  return 1
}

start_replay() {
  WIRE_DIR="$1" compose "${REPLAY_FILES[@]}" up -d --build --force-recreate "${SERVICES[@]}"
  wait_for_stack
}

suite() {
  (cd apps/web && E2E_WIRE="$1" corepack yarn playwright test "${@:2}")
}

replay() {
  local no_build="${E2E_NO_BUILD:-0}"
  if [ "${1:-}" = "--no-build" ]; then
    no_build=1
    shift
  fi
  if [ "$no_build" = "1" ] && stack_healthy; then
    echo "reusing healthy replay stack" >&2
  elif [ "$no_build" = "1" ]; then
    WIRE_DIR="./$WIRE" compose "${REPLAY_FILES[@]}" up -d "${SERVICES[@]}"
    wait_for_stack
  else
    start_replay "./$WIRE"
  fi
  suite replay "$@"
}

TESTS=()
ALL=""

read_tests() {
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --test) TESTS+=("$2"); shift 2 ;;
      --all) ALL=1; shift ;;
      *) echo "record takes --test <spec:line> or --all, not $1" >&2; exit 2 ;;
    esac
  done
  if [ "${#TESTS[@]}" -eq 0 ] && [ -z "$ALL" ]; then
    echo "name at least one --test <spec:line>, or --all" >&2
    exit 2
  fi
  if [ ! -d "$WIRE/catalogs" ]; then
    echo "build the catalog snapshots first: scripts/e2e-wire.sh catalogs" >&2
    exit 2
  fi
}

# wire_command <docker run options> -- <command>: runs the command in a wdk-wire container.
wire_command() {
  local options=()
  while [ "$1" != "--" ]; do options+=("$1"); shift; done
  shift
  compose "${RECORD_FILES[@]}" run --rm --no-deps -T \
    -e WDK_TEST_EMAIL -e WDK_TEST_PASSWORD "${options[@]}" wdk-wire "$@"
}

record() {
  need_account
  read_tests "$@"
  local status=0
  staging="$(mktemp -d)"
  scratch="$(mktemp -d)"
  report="$(mktemp -d)/report.json"
  trap 'rm -rf "$staging" "$scratch" "$(dirname "$report")"' EXIT

  WIRE_DIR="$staging" compose "${RECORD_FILES[@]}" up -d --build --force-recreate "${SERVICES[@]}"
  wait_for_stack
  PLAYWRIGHT_JSON_OUTPUT_NAME="$report" suite record --reporter=list,json \
    ${TESTS[@]+"${TESTS[@]}"} || status=$?
  mkdir -p "$(dirname "$RECORD_LOGS")"
  WIRE_DIR="$staging" compose "${RECORD_FILES[@]}" logs --no-color api worker wdk-wire \
    > "$RECORD_LOGS" 2>&1 || echo "the record stack's logs were not kept" >&2
  node apps/web/scripts/redact-traces.mjs apps/web/test-results apps/web/playwright-report

  # The self-check replays only the specs the record run kept.
  local passed=()
  while IFS= read -r location; do passed+=("$location"); done \
    < <(node scripts/passed-tests.mjs "$report" "$ROOT/apps/web")
  if [ "${#passed[@]}" -eq 0 ]; then
    echo "no test passed; nothing to merge" >&2
    return 1
  fi

  cp -R "$WIRE/." "$scratch/"
  WIRE_DIR="$staging" wire_command -v "$staging:/staging:ro" -v "$scratch:/scratch" -- \
    python -m veupathdb.testing.wire merge /staging /scratch

  # The merged set is written even when its self-check fails, so a long run is
  # never lost; the failures name the specs that need another look.
  start_replay "$scratch"
  suite replay "${passed[@]}" || status=$?

  rm -rf "${WIRE:?}"
  cp -R "$scratch/." "$WIRE/"
  node scripts/check-wire-recordings.mjs
  return "$status"
}

catalog_stack() {
  compose -p strategist-catalogs "${RECORD_FILES[@]}" "$@"
}

build_catalogs() {
  local built
  built="$(mktemp -d)"
  local -x WIRE_DIR
  WIRE_DIR="$(mktemp -d)"
  catalog_stack down -v
  catalog_stack up -d --build db api
  local loaded=""
  for _ in $(seq 1 "$READY_TRIES"); do
    if curl -fsS http://localhost:8000/api/v1/sites 2>/dev/null \
      | python3 -c 'import json, sys; sys.exit(0 if all(s["available"] for s in json.load(sys.stdin)) else 1)'; then
      loaded=1
      break
    fi
    sleep 4
  done
  if [ -z "$loaded" ]; then
    catalog_stack logs --no-color --tail 80 api >&2
    catalog_stack down -v
    rm -rf "$built" "$WIRE_DIR"
    echo "QA did not answer every catalog; the old snapshots stay" >&2
    return 1
  fi
  catalog_stack cp api:/app/data/catalogs/. "$built/"
  catalog_stack down -v
  mkdir -p "$WIRE/catalogs"
  for snapshot in "$built"/*.json; do
    gzip -n -c "$snapshot" > "$WIRE/catalogs/$(basename "$snapshot").gz"
  done
  rm -rf "$built" "$WIRE_DIR"
}

refresh() {
  need_account
  local reports status=0
  reports="$(mktemp -d)"
  compose "${REPLAY_FILES[@]}" down
  WIRE_DIR="$ROOT/$WIRE" compose "${RECORD_FILES[@]}" build wdk-wire
  WIRE_DIR="$ROOT/$WIRE" wire_command -v "$reports:/reports" -- \
    python -m veupathdb.testing.wire refresh /wire/recordings \
    --sites /wire/sites.yaml --report /reports/refresh-report.md || status=$?
  cp "$reports/refresh-report.md" "$ROOT/refresh-report.md"
  rm -rf "$reports"
  build_catalogs
  node scripts/check-wire-recordings.mjs
  replay || status=$?
  echo "refresh report: $ROOT/refresh-report.md"
  return "$status"
}

case "${1:-}" in
  replay) shift; replay "$@" ;;
  catalogs) need_account; compose "${REPLAY_FILES[@]}" down; build_catalogs ;;
  record) shift; record "$@" ;;
  refresh) shift; refresh "$@" ;;
  *) echo "usage: scripts/e2e-wire.sh replay|catalogs|record (--test <spec:line> | --all)|refresh" >&2; exit 2 ;;
esac
