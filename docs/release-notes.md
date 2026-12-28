# InferScope v0.1.1

Patch release focused on trace attribute sanitization hardening and release/CI preparation.

## Changes since v0.1.0

- Fixed sensitive OTLP attribute-key detection so separators and casing are normalized consistently before matching. Covered variants include `api-key`, `access-token`, `refresh-token`, `client-secret`, `private-key`, `connection-string`, `database-url`, `proxy-authorization`, camelCase/PascalCase/acronym forms, and dotted nested keys.
- Nested attribute dictionaries and historically stored trace attributes returned by the API are sanitized with the same rules. Harmless keys such as `agent.token_count`, `cache.key`, and `request.count` remain visible.
- Added regression coverage for sensitive key variants, nested dictionaries, OTLP ingestion, and stored trace detail responses.
- Added the MIT `LICENSE`, a README license link and CI badge, and a GitHub Actions CI workflow covering backend checks, migrations, and frontend checks.

## Verification

- Local backend suite: 120 tests passed.
- Local Ruff lint and format checks: passed.
- Local `uv lock --check`: passed.
- Local Alembic schema-drift check against the configured database: no new upgrade operations detected.
- Local frontend typecheck, lint, and production build: passed.
- GitHub Actions CI is configured for pull requests, pushes to `main`, and `v*` tags. It has not been claimed as passed until a real workflow run succeeds.

## Setup

See the repository [README](../README.md) for prerequisites and full startup instructions. In brief: start the Docker Compose services, run `uv sync`, apply `uv run alembic upgrade head`, start the FastAPI backend, then install frontend dependencies and run `npm run dev` from `frontend/`.

## Known limitations

Authentication and authorization are not implemented. Trace ingestion currently supports OTLP HTTP JSON only. Benchmark jobs use in-process background tasks and do not survive an API process restart. A real vLLM benchmark needs a separately running compatible inference server; the sample agent simulates operations and does not call an LLM.
