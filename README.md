# InferScope

Open-source platform for monitoring, benchmarking, diagnosing, and optimizing LLM inference and AI agent workloads.

[![CI](https://github.com/asutoshbishal-spec/InferScope/actions/workflows/ci.yml/badge.svg)](https://github.com/asutoshbishal-spec/InferScope/actions/workflows/ci.yml)

## Project Status

InferScope includes a FastAPI and PostgreSQL backend with inference request
tracking, simulated and vLLM benchmark execution, analytics, settings, and
Prometheus telemetry. Its React dashboard includes an inference explorer and
persisted Agent Traces over OTLP HTTP JSON. Authentication and authorization
are not implemented yet; see the known limitations near the end of this
document.

## Technology Stack

### Backend
- Python 3.13
- FastAPI
- SQLAlchemy 2.x
- Pydantic Settings
- PostgreSQL 17
- psycopg 3
- Prometheus (metrics)
- pytest (testing)
- Ruff (linting/formatting)

### Frontend
- React 19
- TypeScript 5.7
- Vite 8
- Tailwind CSS 4
- Recharts 3
- Lucide React
- ESLint

### Infrastructure
- Docker Engine
- Docker Compose

## Local Development

### Prerequisites
- Python 3.13
- Node.js 20.19+ or 22.12+
- Docker Engine
- Docker Compose
- uv (Python package manager)

### Environment Setup

1. Copy the example environment file:
```bash
cp .env.example .env
```

2. Edit `.env` with your desired configuration.

3. Install backend dependencies using uv:
```bash
uv sync
```

4. Install frontend dependencies:
```bash
cd frontend
npm install
```

### Running Services

Start the infrastructure services (PostgreSQL, Prometheus, Grafana):
```bash
docker compose up -d
```

Run the FastAPI backend:
```bash
uv run alembic upgrade head
uv run uvicorn app.main:app --app-dir backend --reload --host 0.0.0.0 --port 8000
```

Apply PostgreSQL schema migrations with `uv run alembic upgrade head` before
starting the backend. The application does not create or update the schema at
startup. For a database created by an older InferScope version before Alembic
was introduced, follow the baseline adoption note in
[Agent Traces documentation](docs/agent-traces.md) before applying migrations.

Run the frontend development server:
```bash
cd frontend
npm run dev
```

The frontend will be available at `http://localhost:5173`.

### Backend Connection Configuration

The frontend connects to the backend using the `VITE_API_URL` environment variable. By default, it is set to `http://127.0.0.1:8000` in `frontend/.env`. To configure a different backend URL:

1. Create or edit `frontend/.env`:
```bash
VITE_API_URL=http://your-backend-url:port
```

2. Restart the frontend development server for changes to take effect.

### Dashboard Features

The InferScope dashboard provides:

- **Overview Statistics**: Total inference requests, successful/failed counts, average latency
- **Token Statistics**: Total input and output tokens processed
- **Activity Charts**: Visual representation of inference activity over time
- **Recent Requests Table**: List of recent inference requests with status, provider, model, and timing information
- **Backend Connection Status**: Real-time indicator showing backend connectivity
- **Delete Requests**: Ability to delete individual inference requests from the dashboard

### Benchmark Engine

Benchmark history is stored in the separate `benchmark_runs` table; benchmark
requests do not create or alter individual inference records. `POST
/api/v1/benchmarks` stores a queued run and schedules it using FastAPI's
in-process background-task mechanism. A worker-owned SQLAlchemy session updates
the run through `queued`, `running`, and a terminal `completed` or `failed`
state. This is not a durable queue: jobs that have not completed are lost if
the API process stops or restarts.

When one or more requests fail, `error_message` in the benchmark detail and
results responses includes the failed-request count and, for vLLM failures,
bounded diagnostics such as connection errors, timeouts, HTTP status and a
short response detail, or malformed/interrupted streams. Repeated failures are
grouped by diagnostic; only a few categories are shown, and the message is
limited to the existing 500-character field. Failed requests do not prevent a
run with successful requests from completing. Request headers are never
included, and response details are truncated with credential-like values
redacted. Other provider exceptions retain a count-only summary.

The default `simulated` provider is CPU-only and requires neither a GPU nor an
external API. It sleeps for the configured service latency and measures request
and run wall-clock time with a monotonic clock. Results are marked
`execution_type: "SIMULATED"` and describe only this local simulator.

An optional `vllm` provider sends streaming chat-completion requests to a
configured vLLM-compatible OpenAI API endpoint. Select it in the dashboard and
provide the server's base URL (for example, `http://127.0.0.1:8000/v1`) and model
name. Requests include usage reporting when supported by the server, and TTFT
is measured to the first generated content chunk. Results are marked
`execution_type: "REAL"`; when the server does not report token usage, token
throughput is unavailable rather than estimated. Only select a server you
intend to send the benchmark prompts to. The optional `VLLM_API_KEY` environment
variable is sent as a bearer token; it is never stored in benchmark history.
`VLLM_REQUEST_TIMEOUT_SECONDS` configures the request timeout (default 60).

Create a run with:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/benchmarks \
  -H "Content-Type: application/json" \
  -d '{
    "benchmark_name": "CPU simulator check",
    "model_name": "local-sim",
    "request_count": 20,
    "concurrency": 4,
    "input_tokens": 128,
    "output_tokens": 64,
    "simulated_latency_ms": 50
  }'
```

The request accepts 1–10,000 requests, concurrency 1–64, nonnegative token
counts up to 1,000,000 each, and simulated latency from 0 to 60,000 ms. The
`simulated` provider requires `SIMULATED` execution; `vllm` requires `REAL`
execution and a server URL. Provider and execution-type provenance, including
the configured vLLM server URL, is persisted with the run.

Benchmark endpoints:

- `POST /api/v1/benchmarks` — create and start a run (`202 Accepted`).
- `GET /api/v1/benchmarks?limit=20&offset=0` — list newest runs (limit 1–100).
- `GET /api/v1/benchmarks/{benchmark_id}` — retrieve a run.
- `GET /api/v1/benchmarks/{benchmark_id}/results` — retrieve measurements.
- `GET /api/v1/benchmarks/{benchmark_id}/status` — retrieve execution state.

Latency values and time-to-first-token are milliseconds. Execution duration is
seconds. Request throughput is successful requests divided by total wall-clock run
duration, reported per second. Simulated token throughput uses configured
token counts; real-provider token throughput uses token usage reported by the
server and is unavailable if usage is omitted. Average latency is the
arithmetic mean.
P50/P95/P99 use linearly interpolated percentiles over observed successful
request latencies. Failed requests are excluded from latency and token
throughput calculations; unavailable measurements are returned as `null`.
Simulated first-token time is measured by the simulator and is not a model
generation measurement.

The dashboard submits configured simulated or vLLM runs, polls status/results
and history, and labels results as simulated or real-provider measurements.

### Testing

Run all backend tests:
```bash
uv run pytest -v
```

Run specific backend test files:
```bash
uv run pytest tests/test_inference_api.py -v
```

### Code Quality

Backend linter:
```bash
uv run ruff check backend
```

Backend formatter:
```bash
uv run ruff format backend
```

Check backend formatting without changes:
```bash
uv run ruff format --check backend
```

Verify the dependency lock:
```bash
uv lock --check
```

Frontend TypeScript check and build:
```bash
cd frontend
npm run typecheck
npm run build
```

Frontend linter:
```bash
cd frontend
npm run lint
```

## API Endpoints

### Root
- `GET /` - Returns API status and version information

### Health
- `GET /api/v1/health` - Health check endpoint with database connectivity status

### System Telemetry
- `GET /api/v1/telemetry/status` - Prometheus connectivity/readiness and the `inferscope` scrape target health.
- `GET /api/v1/telemetry/overview?range=1h` - Prometheus time-series measurements for HTTP, recorded inference, tokens, latency, and benchmarks. Supported ranges: `15m`, `1h`, `6h`, `24h`, and `7d`.

Configure the Prometheus base URL with `PROMETHEUS_URL` (default `http://127.0.0.1:9090`) and the bounded request timeout with `PROMETHEUS_REQUEST_TIMEOUT_SECONDS` (default 3 seconds, maximum 30). Missing Prometheus series are reported as no samples, not zero. Inference and token metrics describe recorded inference data; benchmark metrics are reported separately and do not represent live model-server telemetry.

### Agent Traces

Agent Traces ingests persisted OpenTelemetry trace spans over OTLP HTTP JSON,
provides filtering and database-derived statistics, and displays span
hierarchies, waterfalls, attributes, and events. The ingestion endpoint is
`POST /api/v1/traces/ingest` with `Content-Type: application/json`; OTLP/gRPC
is not supported. See [Agent Traces documentation](docs/agent-traces.md) for
the API filters, migration workflow, exporter setup, and OpenTelemetry sample
agent.
Trace outcome follows the root span status; failed span counts remain
independent, so a recovered tool error can appear on an explicitly successful
agent operation. The sample supports successful, recovered-error, and failed
simulated executions.

### Inference Requests

#### Create Inference Request
- `POST /api/v1/inference`
- Request body:
```json
{
  "provider": "string (1-100 chars)",
  "model_name": "string (1-255 chars)",
  "status": "queued|running|completed|failed",
  "input_tokens": "integer >= 0 (default: 0)",
  "output_tokens": "integer >= 0 (default: 0)",
  "time_to_first_token_ms": "float >= 0 or null (optional)",
  "total_latency_ms": "float >= 0 or null (optional)"
}
```
- Response: `201 Created` with created inference request
- Example response:
```json
{
  "id": 1,
  "provider": "openai",
  "model_name": "gpt-4",
  "status": "completed",
  "input_tokens": 100,
  "output_tokens": 200,
  "time_to_first_token_ms": 45.5,
  "total_latency_ms": 250.0,
  "created_at": "2026-12-17T10:00:00Z"
}
```

#### List Inference Requests
- `GET /api/v1/inference`
- Query parameters:
  - `limit`: integer 1-100 (default: 20)
  - `offset`: integer >= 0 (default: 0)
  - `provider`: string (optional filter)
  - `model_name`: string (optional filter)
  - `status`: string (optional filter, alias: `status`)
- Response: `200 OK` with array of inference requests

#### Get Inference Request
- `GET /api/v1/inference/{inference_id}`
- Response: `200 OK` with inference request
- Response: `404 Not Found` if inference request does not exist

#### Delete Inference Request
- `DELETE /api/v1/inference/{inference_id}`
- Response: `204 No Content` on successful deletion
- Response: `404 Not Found` if inference request does not exist

### Metrics
- `GET /metrics` - Prometheus metrics endpoint
- Returns metrics in Prometheus text format
- Includes:
  - `http_requests_total` - Total completed HTTP requests by method, route
    template (for example `/api/v1/inference/{inference_id}`, or `unmatched`
    for unrouted requests), and status code; `/metrics` itself is excluded
  - `inference_requests_total` - Total inference requests by provider and status
  - `inference_request_duration_seconds` - Histogram of inference request durations by provider
  - `input_tokens_total` - Total input tokens by provider
  - `output_tokens_total` - Total output tokens by provider
  - `benchmark_executions_total` - Terminal benchmark runs by bounded status
  - `benchmark_execution_duration_seconds` - Benchmark wall-clock duration histogram
  - `benchmark_requests_processed_total` - Successful benchmark requests
  - `benchmark_failed_requests_total` - Failed benchmark requests
  - `benchmark_request_latency_seconds` - Observed request latency histogram
  - `benchmark_input_tokens_per_second` / `benchmark_output_tokens_per_second` -
    Latest completed benchmark token-throughput gauges

## HTTP Status Codes

- `200 OK` - Successful GET request
- `201 Created` - Successful POST request
- `204 No Content` - Successful DELETE request
- `404 Not Found` - Resource not found
- `422 Unprocessable Entity` - Validation error

## Infrastructure Access

- PostgreSQL: `127.0.0.1:5433`
- Prometheus: `http://127.0.0.1:9090`
- Grafana: `http://127.0.0.1:3001`

## Current Limitations

- Metrics are only incremented on new inference request creation; historical data from the database is not automatically reflected in Prometheus counters.
- Authentication and authorization are not implemented.
- Agent traces support OTLP HTTP JSON; OTLP/gRPC is not implemented.
- Real-time inference execution is not implemented; the inference API only stores inference metadata.
- Benchmark jobs use in-process background execution and are not durable across API process restarts.
- The vLLM provider requires a separately running, compatible inference server; automated tests use mocked responses and need no GPU or model.
- Prometheus metrics require the `prometheus-client` package declared in `pyproject.toml`; if it cannot be imported, `/metrics` returns an explicit unavailable marker and benchmark metric recording is inactive.
- Frontend activity charts display basic request count over time; more sophisticated analytics are planned.

### Provider Roadmap

The benchmark engine uses a small provider protocol for simulator and vLLM
adapters. The simulated provider remains the default and does not require
credentials. Real-provider execution only occurs after explicit selection.

## License

InferScope is licensed under the [MIT License](LICENSE). See [LICENSE](LICENSE) for the full text.
