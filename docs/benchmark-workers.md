# Durable benchmark workers

## Architecture decision

InferScope stores benchmark jobs in PostgreSQL and uses PostgreSQL row locks as
the durable work queue. A worker claims one eligible row in a short transaction
with `FOR UPDATE SKIP LOCKED`, records a unique lease token, and commits before
contacting a provider. This fits the existing single PostgreSQL dependency and
keeps benchmark history and results authoritative in the same database.

Celery, RQ, and ARQ would add Redis or another broker and require a second
message to remain consistent with the PostgreSQL benchmark record. For this
single-installation deployment, a database-backed queue avoids that additional
service and its operational memory cost. PostgreSQL supports concurrent worker
claims without workers blocking on the same job.

Queue delivery is **at least once**. If a worker disappears after contacting a
provider but before committing its result, the lease can expire and another
worker can repeat the benchmark. A new lease token fences off writes from the
old attempt; it cannot undo provider requests already sent. The system does not
claim exactly-once provider execution.

## Job lifecycle

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running: worker claims row
    running --> completed: at least one request succeeded
    running --> retrying: attempt failed and attempts remain
    running --> failed: attempt limit reached
    retrying --> running: retry time reached
    queued --> cancelled: cancellation transaction
    retrying --> cancelled: cancellation transaction
```

`attempt_count` increments during the atomic claim. The configured maximum is
stored on the job so later configuration changes do not alter an existing
job's policy. Retry delays use bounded exponential backoff. Provider failure
details are sanitized by the existing benchmark provider layer before they are
stored in `error_message`.

## Worker and recovery

Start a worker from the repository root with:

```powershell
uv run --directory backend python -m app.services.benchmark_worker
```

Each worker has a process-unique ID and persists its status and heartbeat in
`benchmark_workers`. It checks the database queue every two seconds by default,
renews active job leases every ten seconds, and stops claiming work after
SIGINT or SIGTERM. Shutdown waits for the current bounded provider call to
finish. A later worker reclaims jobs whose heartbeat is older than the
configured lease. The default lease is 45 seconds, longer than two heartbeat
intervals.

The API remains responsible for accepting and persisting requests. It does not
execute benchmark work. `POST /api/v1/benchmarks` returns a queued job;
`GET /api/v1/benchmarks/{id}` and `/status` expose lifecycle state;
`GET /api/v1/benchmarks/{id}/results` exposes persisted results;
`POST /api/v1/benchmarks/{id}/retry` creates a linked retry run for a failed
run; and `POST /api/v1/benchmarks/{id}/cancel` cancels queued or waiting retry
work. `GET /api/v1/benchmarks/workers` reports persisted worker heartbeats.

Clients may send an `Idempotency-Key` header when submitting a benchmark. A
repeat with the same key and same request returns the existing job. Reusing the
key for a different request returns HTTP 409.

## Configuration

| Variable | Default | Purpose |
| --- | ---: | --- |
| `BENCHMARK_MAX_ATTEMPTS` | `3` | Total automatic attempts per job |
| `BENCHMARK_RETRY_BASE_SECONDS` | `2` | Initial retry delay |
| `BENCHMARK_RETRY_MAX_SECONDS` | `60` | Retry delay cap |
| `BENCHMARK_WORKER_POLL_SECONDS` | `2` | Idle queue polling interval |
| `BENCHMARK_WORKER_HEARTBEAT_SECONDS` | `10` | Worker and job heartbeat interval |
| `BENCHMARK_WORKER_LEASE_SECONDS` | `45` | Stale worker detection threshold |

The lease must be greater than twice the heartbeat interval. PostgreSQL
migrations remain the only schema initialization mechanism; start the API and
worker after `uv run alembic upgrade head`.
