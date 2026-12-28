# InferScope Project Submission

## Project title

**InferScope: an observability and benchmarking platform for LLM inference and AI agent workloads**

## Executive summary

InferScope is an open-source local development platform for recording inference request metadata, running simulated or vLLM-backed benchmarks, inspecting operational telemetry, and exploring persisted OpenTelemetry agent traces. It combines a FastAPI backend, PostgreSQL storage, a React and TypeScript dashboard, Prometheus metrics, and runnable benchmark and tracing examples.

The current implementation is suitable for development and demonstration. It does not claim production readiness: authentication is not implemented, benchmark jobs use in-process background tasks, and real model execution requires a separately configured compatible inference server.

## Problem statement

LLM inference experiments and agent executions produce data across separate tools and formats. Without a shared view, it is difficult to inspect request latency and token metadata, distinguish measured model execution from simulation, retain benchmark results, or follow an agent operation across its spans. InferScope provides a small application that stores these records and exposes them through documented APIs and a dashboard.

## Project objectives

- Provide a backend API and persistent data model for inference records and benchmark runs.
- Offer simulated benchmarks without requiring a model, plus an optional vLLM-compatible streaming provider.
- Expose application and benchmark metrics for Prometheus and telemetry views in the dashboard.
- Ingest OTLP trace data and make agent trace structure, status, timing, attributes, and events inspectable.
- Keep database changes explicit and reproducible through Alembic migrations.
- Document local setup, sample workflows, verification, and known limits.

## Architecture overview

```text
Browser (React, TypeScript, Vite)
             |
             | HTTP / JSON
             v
FastAPI application (REST APIs, benchmark providers, OTLP HTTP JSON)
       |                      |                       |
       | SQLAlchemy           | Prometheus queries    | OTLP export
       v                      v                       v
PostgreSQL              Prometheus             Instrumented agents
       ^
       |
Persisted inference requests, benchmark runs, trace summaries, spans, and events
```

The API owns validation and persistence. Alembic manages PostgreSQL schema changes. The frontend calls the API and presents inference, benchmark, telemetry, settings, and trace views. The sample agent exports simulated operations to the trace ingestion endpoint.

## Technology stack

- **Backend:** Python 3.13, FastAPI, SQLAlchemy 2, Pydantic Settings, psycopg 3, Alembic, HTTPX, OpenTelemetry SDK and OTLP support.
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, Recharts, and Lucide React.
- **Storage and telemetry:** PostgreSQL 17, Prometheus, and optional Grafana from Docker Compose.
- **Quality tooling:** pytest and Ruff for Python; TypeScript checks, ESLint, and Vite build for the frontend; `uv` for Python dependency and lock management.

## Implemented features

- CRUD and query APIs for inference request metadata, with dashboard summaries and activity views.
- Benchmark run creation, status and result retrieval, and persisted run history.
- A CPU-only simulated benchmark provider and an optional streaming vLLM-compatible provider. Results label simulated and real-provider execution separately.
- Request, inference, and benchmark Prometheus metrics plus telemetry overview and readiness APIs.
- Settings and system status views in the dashboard.
- Persisted agent traces with searchable and filterable summaries, per-span hierarchy, waterfall timing, attributes, instrumentation metadata, and span events.
- A sample agent with `success`, `recovered-error`, and `failed` scenarios.

## Backend architecture

The FastAPI application groups API routes by function and uses SQLAlchemy models and service code for persistence and benchmark execution. Pydantic schemas define API input and output. Benchmark runs and their request measurements are stored separately from inference records. A provider boundary supports the simulator and the vLLM-compatible adapter. Database initialization is performed through Alembic rather than creating or altering schema during application startup.

## Frontend architecture

The Vite application is a React and TypeScript single-page dashboard. Components are organized around dashboard areas and call typed API helpers. The Agent Traces view supports server-side pagination and filters, a trace detail view, span relationships and timing, and inspection of attributes and events. The UI distinguishes the root operation's outcome from the independent count of failed spans.

## Database design

PostgreSQL stores inference records, benchmark runs and measurements, and agent trace summaries, spans, and events. Trace attributes use JSONB. Stable trace and span identifiers support incremental OTLP delivery: a repeated span ID updates the persisted span rather than adding a duplicate. Alembic revisions include the baseline schema, benchmark integrity constraints, trace storage, and a backfill that derives existing trace outcomes from root-span status.

Schema setup for a new local database is performed with:

```bash
uv run alembic upgrade head
```

## Observability architecture

The backend exposes Prometheus metrics at `/metrics`. The telemetry API queries Prometheus for supported time ranges and reports missing series as unavailable samples. Recorded inference and benchmark metrics are kept distinct from live model-server telemetry. Agent trace data is persisted in PostgreSQL and queried by the backend for summaries, statistics, and detail views.

## OpenTelemetry trace ingestion workflow

1. An agent or service exports an OTLP trace request using HTTP with JSON encoding.
2. `POST /api/v1/traces/ingest` validates and processes the request, with a 2 MiB request limit.
3. Trace summaries, spans, and span events are persisted in PostgreSQL; repeated span IDs update their stored span data.
4. The API exposes trace list, statistics, and detail endpoints.
5. The dashboard displays summary status, span hierarchy and timing, attributes, and events.

Trace outcome follows the selected root span's explicit status. `error_count` separately counts spans marked `ERROR`; a failed child span does not change an explicitly successful root outcome. OTLP/gRPC and protobuf HTTP payloads are not supported.

## Benchmarking functionality

The simulated provider runs without a GPU, credentials, or external inference service. It measures the local simulator and labels output as simulated; its token counts come from the configured values. The optional vLLM provider streams chat-completion requests to a separately running compatible endpoint. It labels output as real-provider execution and only reports token throughput when the server supplies usage data. Tests use mocked responses and do not claim performance for a deployed model.

Benchmark results include request counts, status, latency summaries, throughput where available, execution type, and provider diagnostics. Jobs currently run through FastAPI's in-process background task mechanism and are not durable across an API process restart.

## Demonstration instructions

From the repository root, start PostgreSQL, Prometheus, and Grafana, apply migrations, then start the API and frontend:

```bash
docker compose up -d
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --app-dir backend --reload --host 0.0.0.0 --port 8000
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. With the API running, use a third terminal from the repository root to send one of the sample traces:

```bash
uv run python examples/agent_tracing/agent.py --scenario recovered-error
```

Choose `success` or `failed` to inspect the other outcomes. The sample operations are simulated and do not call an LLM. Additional trace setup and API details are in [Agent Traces documentation](agent-traces.md).

To create a benchmark, use the dashboard or the documented `POST /api/v1/benchmarks` API. The default simulated provider is suitable for a local demonstration. Select the vLLM provider only when a compatible server is available and configured.

## Installation and startup

Prerequisites are Python 3.13, Node.js 20.19+ or 22.12+, `uv`, and Docker Engine with Docker Compose. Copy `.env.example` to `.env` and configure local settings as needed. Install Python dependencies with `uv sync`; install frontend dependencies with `npm install` from `frontend/`. Start the infrastructure with `docker compose up -d`, migrate a new database with `uv run alembic upgrade head`, then start the backend and frontend using the commands above. For a database created before Alembic was introduced, follow the baseline adoption note in [Agent Traces documentation](agent-traces.md) before migration. The default frontend API URL is documented in the repository README.

## Automated testing and verification

For the v0.1.1 source snapshot, local verification completed during release preparation reported:

- Backend suite: **120 passed**.
- Ruff lint and format checks: passed.
- Python dependency lock check: passed.
- Alembic schema-drift check on the configured local database: no new upgrade operations detected.
- Frontend TypeScript check, lint, and production build: passed.

The backend test run emitted a deprecation notice from Starlette/httpx, and the frontend production build emitted Vite's advisory about a large output chunk. GitHub Actions CI is configured in `.github/workflows/ci.yml` for pull requests, pushes to `main`, and `v*` tags; it has not been claimed as passed until a real workflow run succeeds. Exact commands and project workflows are in the repository README.

## Security considerations

Trace ingestion limits request size and validates the OTLP request before persistence. Credential attributes and credential-like assignments are redacted, and absolute filesystem paths in exception details are reduced before they are returned. Trace attribute keys are normalized for camelCase, dotted, hyphenated, and concatenated uppercase variants before sensitive-key matching; nested attribute dictionaries and stored attributes returned by the API are sanitized with the same rules, while harmless keys such as `agent.token_count`, `cache.key`, and `request.count` remain visible. Regression coverage exercises sensitive key variants, nested dictionaries, OTLP ingestion, and stored trace detail responses. Benchmark request headers are not stored in benchmark history and credential-like values in bounded diagnostics are redacted.

These safeguards do not replace authentication, authorization, deployment hardening, or a broader security assessment. The API currently has no authentication or authorization, so it should not be exposed as a secured multi-user service without additional controls.

## Known limitations

- Authentication and authorization are not implemented.
- Trace ingestion supports OTLP HTTP JSON only; OTLP/gRPC and protobuf payloads are unsupported.
- OTLP has no trace-completion signal, so a trace summary may change as spans arrive.
- Benchmark background jobs are in-process and may be lost on API restart.
- Real-provider benchmarks need a separately running compatible inference server; no model or GPU is included.
- Inference request APIs store metadata and do not execute live inference.
- Prometheus counters are not rebuilt from historical database records at startup.
- Dashboard activity analytics remain basic.

## Future improvement areas

- Add authentication, authorization, and deployment-specific security controls.
- Use a durable worker queue for benchmark jobs and define restart/retry behavior.
- Add OTLP/gRPC ingestion and trace lifecycle or retention controls.
- Improve historical metric reconciliation and dashboard analytics.
- Add deployment automation and expand CI coverage beyond the current backend/frontend workflow.

## Repository and release record

- **GitHub repository:** [asutoshbishal-spec/InferScope](https://github.com/asutoshbishal-spec/InferScope)
- **Package version:** `0.1.1`
- **Intended release tag:** `v0.1.1`
- **Release page:** [InferScope v0.1.1](https://github.com/asutoshbishal-spec/InferScope/releases/tag/v0.1.1), subject to successful publication.
- **CI workflow:** [`.github/workflows/ci.yml`](../.github/workflows/ci.yml); configured but not yet claimed as passed until a real workflow run succeeds.
- **Final commit SHA:** recorded in the release handoff and available from the `v0.1.1` tag after the final commit is created. A commit cannot contain its own SHA because the hash is calculated from the commit contents.

The project uses the MIT License. Any screenshots added to a separate presentation should be captured from a genuine running local instance; no screenshots or deployment claims are included in this report.
