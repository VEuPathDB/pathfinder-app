---
type: backlog
status: open
---

# Upgrade orjson when PYSEC-2026-4403..4406 fix ships

`uv run pip-audit` in CI (`Lint API -> Audit dependencies`) flags four advisories on transitive dependency `orjson 3.12.0` (pulled in by `langgraph-checkpoint-postgres`, `langgraph-sdk`, and `langsmith`):

- `PYSEC-2026-4403`: hash collisions in `orjson.loads()` (`last_affected: 3.13.0`)
- `PYSEC-2026-4404`: heap buffer overflow in `orjson.dumps()` serializing strings followed by numbers (no fixed version listed)
- `PYSEC-2026-4405`: use-after-free in `orjson.loads()` decoding a released memoryview (`last_affected: 3.13.0`)
- `PYSEC-2026-4406`: heap buffer overflow in `orjson.dumps()` closing nested arrays (`last_affected: 3.13.0`)

## Current state

- The latest PyPI release (`3.13.0`) is still marked `last_affected` in OSV, so upgrading does not clear `pip-audit`.
- `.github/workflows/ci.yml` keeps `uv run pip-audit` strict with no `--ignore-vuln` bypass.
- Release `v0.9.1-a66` was tagged and promoted to QA after all API unit, API integration (8/8), web unit (6/6), web build, and E2E shards (4/4) passed.

## Follow-up

Once upstream `orjson` publishes a fixed PyPI release:

1. Run `cd apps/api && uv lock --upgrade-package orjson && uv sync`.
2. Confirm `uv run pip-audit` exits 0 with no advisories.
3. Re-run `uv run pytest src/strategist/tests/unit/ -n 4 -q` and commit the lockfile update.
