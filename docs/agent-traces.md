# Agent Traces

Agent Traces receives OpenTelemetry Protocol (OTLP) trace data over HTTP using
JSON encoding. The backend parses the generated OpenTelemetry protobuf schema,
stores trace summaries, spans, and span events in PostgreSQL, and serves a
server-paginated explorer in the frontend. Requests are limited to 2 MiB to
bound parsing and storage work. Span, resource, and instrumentation scope
attributes are stored as JSONB.

The collector accepts incremental delivery. A trace can arrive in multiple
requests, and a repeated trace/span ID updates that span rather than adding a
duplicate. Events for an updated span are replaced from the latest span
payload. Root operation and summary timing are recomputed from the persisted
spans. A trace does not receive a separate “complete” marker because OTLP does
not tell the receiver that no more spans will arrive.

## Migrations

Application startup does not create or alter tables. Apply schema migrations
before starting the backend:

```bash
uv run alembic upgrade head
```

For a new, empty database, run the command above as written. An existing
database created by an earlier InferScope version already has the baseline
tables and must be adopted before applying later revisions. First back up the
database and verify that its `inference_requests` and `benchmark_runs` tables
match revision `b54edcfb647e`; then mark that baseline as applied and run the
remaining migrations:

```bash
uv run alembic stamp b54edcfb647e
uv run alembic upgrade head
```

Do not stamp an empty database. The stamp command records the revision without
running the baseline table-creation migration.

The benchmark integrity revision `408ae95317d6` checks existing rows before
adding its two check constraints. It fails without changing rows if any record
violates a check. Revision `8f068d7dd880` adds the trace tables and indexes.
Revision `c74d9a6e130f` backfills trace outcomes from root span status without
changing span-level status or error counts. Migrations use PostgreSQL JSONB and
PostgreSQL percentile statistics.

## OTLP HTTP endpoint

Send OTLP HTTP JSON to:

```text
POST http://127.0.0.1:8000/api/v1/traces/ingest
Content-Type: application/json
```

The endpoint follows OTLP trace request JSON and returns an OTLP
`ExportTraceServiceResponse` with `partialSuccess`. Valid empty requests are
accepted. A malformed request is rejected as a whole with HTTP 400, so a
request cannot leave only some of its spans persisted. OTLP/gRPC is not
implemented.

An OTLP HTTP JSON exporter must send JSON using the standard OTLP request
mapping. The endpoint is the complete InferScope URL:

```python
from examples.agent_tracing.agent import OTLPHTTPJSONSpanExporter

exporter = OTLPHTTPJSONSpanExporter(
    endpoint="http://127.0.0.1:8000/api/v1/traces/ingest",
)
```

The Python package `opentelemetry-exporter-otlp-proto-http` installed in this
project sends protobuf by default. The sample therefore uses the OpenTelemetry
SDK's generated OTLP span encoder with a small HTTP JSON transport. It maps
IDs to OTLP's required hex strings and enum values to integers instead of
sending protobuf bytes or standard protobuf JSON base64 IDs. Other SDKs can
use their standard OTLP HTTP JSON exporter. Set
`INFERSCOPE_OTLP_ENDPOINT` in the sample agent environment to use a different
backend address.

## API

- `POST /api/v1/traces/ingest` — ingest OTLP HTTP JSON.
- `GET /api/v1/traces/` — list summaries with `limit` (1–100), `offset`
  (0–1,000,000), `search` (trace ID, service, or operation),
  `service_name`, `status` (`UNSET`, `OK`, `ERROR`), `operation_name`,
  `min_duration_ms`, `max_duration_ms`, `start_time_from`, `start_time_to`,
  `errors_only`, `sort_by` (`start_time` or `duration`), and `sort_order`.
- `GET /api/v1/traces/{trace_id}` — retrieve trace metadata and all its spans,
  relationships, attributes, instrumentation scope metadata, and events.
- `GET /api/v1/traces/stats` — retrieve database-derived totals, errors,
  average and P95 duration, distinct service count, and hourly activity over
  the most recent 24 hours.

Durations are derived from OTLP nanosecond timestamps. A duration is `null`
when persisted timestamps do not provide both endpoints. Average and P95 are
also `null` when no traces have a known duration. Trace outcome comes only from
the selected root span: an explicit root `ERROR` means the agent operation
failed; an explicit root `OK` means it completed successfully, even when a
child span has `ERROR`; root `UNSET` remains `UNSET`; and a trace with no root
has an unavailable outcome. InferScope does not infer success from `UNSET`.
`error_count` independently counts every span whose status is `ERROR`, so a
successful root with a failed child is shown as completed with span errors.
Per-span status is preserved. Service and root operation summaries use the
selected root span when it has arrived; individual spans retain their own
resource metadata for distributed traces.

Exception messages and stack traces retain their diagnostic text while
absolute filesystem paths are reduced to a `<path>/filename` form. Credential
attributes and credential-like assignments are redacted before persistence.

## Sample agent

The sample uses the project’s already-installed OpenTelemetry SDK and OTLP
HTTP exporter. Its planning, retrieval, tool, and synthesis operations are
simulated; it does not call an LLM or claim to measure inference. Each run
creates a unique trace and exports it to InferScope.

1. Start PostgreSQL and apply migrations as described in the repository README.
2. Start the backend and frontend using the normal local development commands.
3. From the repository root, run:

   ```bash
   uv run python examples/agent_tracing/agent.py --scenario recovered-error
   ```

4. Open the Agent Traces navigation item. Filter for service
   `inferscope-sample-agent` and open the newest `agent.run` trace. The
   recovered scenario has root status `OK`, one failed tool span, and an
   exception event.
5. Inspect its span hierarchy, waterfall, attributes, and exception event.
   The trace is persisted in PostgreSQL and remains available after frontend
   refreshes and backend restarts.

Run the other outcomes with:

```bash
uv run python examples/agent_tracing/agent.py --scenario success
uv run python examples/agent_tracing/agent.py --scenario failed
```

The `success` scenario marks the root and all children `OK` and emits no
exception. The `failed` scenario marks the root `ERROR`, records the terminal
failure, and does not create the synthesis span.

For another backend URL, set `INFERSCOPE_OTLP_ENDPOINT`, for example:

```bash
INFERSCOPE_OTLP_ENDPOINT=http://localhost:8000/api/v1/traces/ingest \
  uv run python examples/agent_tracing/agent.py
```

On PowerShell:

```powershell
$env:INFERSCOPE_OTLP_ENDPOINT = "http://localhost:8000/api/v1/traces/ingest"
uv run python examples/agent_tracing/agent.py
```

## Current limits

- Only OTLP HTTP JSON is supported; gRPC and protobuf HTTP payloads are not.
- OTLP does not provide a trace completion signal, so traces can continue to
  change as more spans arrive.
- One summary service name and root operation are shown per trace. Per-span
  resource attributes preserve multi-service details.
- Missing span timestamps remain unavailable; no duration is estimated.
- This feature does not add authentication or authorization.
