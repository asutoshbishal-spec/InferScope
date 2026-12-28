# InferScope v0.1.0

Initial pre-1.0 release of the InferScope monitoring, benchmarking, and agent trace platform.

## Included

- FastAPI APIs and PostgreSQL persistence for inference metadata and benchmark runs.
- Simulated and optional vLLM-compatible streaming benchmark providers, with clear execution-type labeling.
- Prometheus metrics and telemetry overview endpoints.
- Persisted OpenTelemetry agent traces over OTLP HTTP JSON, including filtering, statistics, spans, events, and status-aware trace summaries.
- React and TypeScript dashboard views for inference, benchmarks, telemetry, settings, and Agent Traces.
- A sample agent with successful, recovered-error, and failed scenarios.
- Alembic migrations, setup guidance, and the [submission report](submission.md).

## Verification

- Backend: 85 tests passed.
- Ruff lint/format, Python lock check, frontend typecheck/lint/build, migration checks, and all three sample agent scenarios passed.
- The frontend build reports Vite's large-chunk advisory; pytest reported dependency deprecations and a restricted cache-write warning.

## Setup

See the repository [README](../README.md) for prerequisites and full startup instructions. In brief: start the Docker Compose services, run `uv sync`, apply `uv run alembic upgrade head`, start the FastAPI backend, then install frontend dependencies and run `npm run dev` from `frontend/`.

## Known limitations

Authentication and authorization are not implemented. Trace ingestion currently supports OTLP HTTP JSON only. Benchmark jobs use in-process background tasks and do not survive an API process restart. A real vLLM benchmark needs a separately running compatible inference server; the sample agent simulates operations and does not call an LLM.
