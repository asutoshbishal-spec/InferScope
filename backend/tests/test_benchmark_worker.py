from datetime import UTC, datetime, timedelta
from threading import Event, Lock, Thread
from uuid import uuid4

from app.database.session import SessionLocal
from app.models.benchmark import BenchmarkRun, WorkerHeartbeat
from app.providers.benchmark import BenchmarkProviderError, BenchmarkResponse
from app.services.benchmark_engine import execute_claimed_benchmark
from app.services.benchmark_queue import (
    ClaimedBenchmark,
    claim_benchmark_by_id,
    heartbeat_job,
    register_worker,
    set_worker_state,
)
from app.services.benchmark_worker import BenchmarkWorker
from sqlalchemy import inspect, select


def _create_run(**overrides: object) -> int:
    values: dict[str, object] = {
        "benchmark_name": "Durable worker test",
        "provider": "simulated",
        "model_name": "test-model",
        "execution_type": "SIMULATED",
        "status": "queued",
        "request_count": 1,
        "concurrency": 1,
        "input_tokens": 1,
        "output_tokens": 1,
        "simulated_latency_ms": 0,
    }
    values.update(overrides)
    with SessionLocal.begin() as db:
        run = BenchmarkRun(**values)
        db.add(run)
        db.flush()
        return run.id


def _delete_runs(*benchmark_ids: int) -> None:
    if not benchmark_ids:
        return
    with SessionLocal.begin() as db:
        worker_ids = [
            worker_id
            for worker_id in db.scalars(
                select(BenchmarkRun.worker_id).where(BenchmarkRun.id.in_(benchmark_ids))
            ).all()
            if worker_id is not None
        ]
        db.query(WorkerHeartbeat).filter(WorkerHeartbeat.current_job_id.in_(benchmark_ids)).update(
            {WorkerHeartbeat.current_job_id: None}, synchronize_session=False
        )
        for benchmark_id in benchmark_ids:
            run = db.get(BenchmarkRun, benchmark_id)
            if run is not None:
                db.delete(run)
        for worker_id in worker_ids:
            worker = db.get(WorkerHeartbeat, worker_id)
            if worker is not None and worker.current_job_id is None:
                db.delete(worker)


def test_worker_executes_persisted_queue_job_and_stores_result() -> None:
    benchmark_id = _create_run()
    worker = BenchmarkWorker(worker_id=f"integration-{uuid4().hex[:12]}")

    try:
        assert worker.run_benchmark_by_id(benchmark_id)
        with SessionLocal() as db:
            run = db.get(BenchmarkRun, benchmark_id)
            assert run is not None
            assert run.status == "completed"
            assert run.attempt_count == 1
            assert run.worker_id is None
            assert run.lease_token is None
            assert run.successful_requests == 1
            assert run.execution_duration_seconds is not None
    finally:
        _delete_runs(benchmark_id)


def test_worker_fences_duplicate_claims() -> None:
    benchmark_id = _create_run()
    started = Event()
    release = Event()
    calls = 0
    calls_lock = Lock()

    class PausingProvider:
        def execute(self, _request: object) -> BenchmarkResponse:
            nonlocal calls
            with calls_lock:
                calls += 1
            started.set()
            assert release.wait(timeout=5)
            return BenchmarkResponse(time_to_first_token_ms=1)

    first = BenchmarkWorker(worker_id=f"first-{uuid4().hex[:12]}")
    second = BenchmarkWorker(worker_id=f"second-{uuid4().hex[:12]}")
    thread = Thread(
        target=first.run_benchmark_by_id,
        args=(benchmark_id,),
        kwargs={"provider_factory": PausingProvider},
    )
    try:
        thread.start()
        assert started.wait(timeout=5)
        assert not second.run_benchmark_by_id(benchmark_id, provider_factory=PausingProvider)
    finally:
        release.set()
        thread.join(timeout=5)

    try:
        assert not thread.is_alive()
        assert calls == 1
        with SessionLocal() as db:
            run = db.get(BenchmarkRun, benchmark_id)
            assert run is not None
            assert run.status == "completed"
            assert run.attempt_count == 1
    finally:
        _delete_runs(benchmark_id)


def test_two_workers_execute_distinct_jobs_concurrently() -> None:
    benchmark_ids = (_create_run(), _create_run())
    both_started = Event()
    release = Event()
    active = 0
    maximum_active = 0
    lock = Lock()

    class ConcurrentProvider:
        def execute(self, _request: object) -> BenchmarkResponse:
            nonlocal active, maximum_active
            with lock:
                active += 1
                maximum_active = max(maximum_active, active)
                if active == 2:
                    both_started.set()
            assert release.wait(timeout=5)
            with lock:
                active -= 1
            return BenchmarkResponse(time_to_first_token_ms=1)

    workers = [
        BenchmarkWorker(worker_id=f"concurrent-{index}-{uuid4().hex[:8]}") for index in range(2)
    ]
    threads = [
        Thread(
            target=worker.run_benchmark_by_id,
            args=(benchmark_id,),
            kwargs={"provider_factory": ConcurrentProvider},
        )
        for worker, benchmark_id in zip(workers, benchmark_ids, strict=True)
    ]
    try:
        for thread in threads:
            thread.start()
        assert both_started.wait(timeout=5)
    finally:
        release.set()
        for thread in threads:
            thread.join(timeout=5)

    try:
        assert all(not thread.is_alive() for thread in threads)
        assert maximum_active == 2
        with SessionLocal() as db:
            runs = db.scalars(select(BenchmarkRun).where(BenchmarkRun.id.in_(benchmark_ids))).all()
            assert {run.status for run in runs} == {"completed"}
            assert {run.attempt_count for run in runs} == {1}
    finally:
        _delete_runs(*benchmark_ids)


def test_retry_is_scheduled_then_exhausts_maximum_attempts() -> None:
    benchmark_id = _create_run(max_attempts=2)
    worker = BenchmarkWorker(worker_id=f"retry-{uuid4().hex[:12]}")

    class FailingProvider:
        def execute(self, _request: object) -> BenchmarkResponse:
            raise BenchmarkProviderError("provider temporarily unavailable")

    try:
        assert worker.run_benchmark_by_id(benchmark_id, provider_factory=FailingProvider)
        with SessionLocal.begin() as db:
            run = db.get(BenchmarkRun, benchmark_id)
            assert run is not None
            assert run.status == "retrying"
            assert run.attempt_count == 1
            assert run.next_retry_at is not None
            assert "temporarily unavailable" in (run.error_message or "")
            run.next_retry_at = datetime.now(UTC) - timedelta(seconds=1)

        assert worker.run_benchmark_by_id(benchmark_id, provider_factory=FailingProvider)
        with SessionLocal() as db:
            run = db.get(BenchmarkRun, benchmark_id)
            assert run is not None
            assert run.status == "failed"
            assert run.attempt_count == run.max_attempts == 2
            assert run.next_retry_at is None
            assert run.completed_at is not None
    finally:
        _delete_runs(benchmark_id)


def test_stale_lease_is_recovered_after_worker_disappears() -> None:
    benchmark_id = _create_run(
        status="running",
        attempt_count=1,
        max_attempts=2,
        worker_id=f"dead-{uuid4().hex[:8]}",
        lease_token=str(uuid4()),
        heartbeat_at=datetime.now(UTC) - timedelta(hours=1),
        started_at=datetime.now(UTC) - timedelta(hours=1),
    )
    worker = BenchmarkWorker(worker_id=f"recovery-{uuid4().hex[:12]}")

    try:
        worker.run_once()
        with SessionLocal.begin() as db:
            run = db.get(BenchmarkRun, benchmark_id)
            assert run is not None
            assert run.status == "retrying"
            assert run.worker_id is None
            assert run.lease_token is None
            assert run.next_retry_at is not None
            run.next_retry_at = datetime.now(UTC) - timedelta(seconds=1)

        assert worker.run_benchmark_by_id(benchmark_id)
        with SessionLocal() as db:
            run = db.get(BenchmarkRun, benchmark_id)
            assert run is not None
            assert run.status == "completed"
            assert run.attempt_count == 2
    finally:
        _delete_runs(benchmark_id)


def test_worker_shutdown_persists_stopped_state() -> None:
    worker = BenchmarkWorker(worker_id=f"shutdown-{uuid4().hex[:12]}")
    stop_event = Event()
    stop_event.set()

    worker.run_forever(stop_event)

    with SessionLocal() as db:
        heartbeat = db.get(WorkerHeartbeat, worker.worker_id)
        assert heartbeat is not None
        assert heartbeat.status == "stopped"
        assert heartbeat.stopped_at is not None


def test_claimed_execution_rejects_lease_token_mismatch() -> None:
    benchmark_id = _create_run()
    try:
        execute_claimed_benchmark(
            benchmark_id,
            f"wrong-worker-{uuid4().hex[:8]}",
            str(uuid4()),
        )
        with SessionLocal() as db:
            run = db.get(BenchmarkRun, benchmark_id)
            assert run is not None
            assert run.status == "queued"
            assert run.attempt_count == 0
            assert run.worker_id is None
            assert run.lease_token is None
    finally:
        _delete_runs(benchmark_id)


def test_lease_expiration_during_execution_cannot_persist_results() -> None:
    benchmark_id = _create_run()
    old_worker = f"old-{uuid4().hex[:8]}"
    claim = claim_benchmark_by_id(benchmark_id, old_worker)
    assert claim is not None

    class ReplacingProvider:
        def execute(self, _request: object) -> BenchmarkResponse:
            with SessionLocal.begin() as db:
                run = db.get(BenchmarkRun, benchmark_id)
                assert run is not None
                run.worker_id = f"new-{uuid4().hex[:8]}"
                run.lease_token = str(uuid4())
                run.heartbeat_at = datetime.now(UTC)
            return BenchmarkResponse(time_to_first_token_ms=1)

    try:
        execute_claimed_benchmark(
            benchmark_id,
            claim.worker_id,
            claim.lease_token,
            provider_factory=ReplacingProvider,
        )
        with SessionLocal() as db:
            run = db.get(BenchmarkRun, benchmark_id)
            assert run is not None
            assert run.status == "running"
            assert run.worker_id != claim.worker_id
            assert run.lease_token != claim.lease_token
            assert run.successful_requests == 0
    finally:
        _delete_runs(benchmark_id)


def test_heartbeat_updates_only_with_matching_lease() -> None:
    benchmark_id = _create_run()
    worker_id = f"heartbeat-{uuid4().hex[:8]}"
    claim = claim_benchmark_by_id(benchmark_id, worker_id)
    assert claim is not None
    try:
        assert heartbeat_job(claim)
        assert not heartbeat_job(
            ClaimedBenchmark(
                benchmark_id=benchmark_id,
                worker_id=worker_id,
                lease_token=str(uuid4()),
            )
        )
    finally:
        _delete_runs(benchmark_id)


def test_unexpected_provider_factory_exception_retries_then_exhausts() -> None:
    benchmark_id = _create_run(max_attempts=1)
    worker = BenchmarkWorker(worker_id=f"unexpected-{uuid4().hex[:8]}")

    def failing_factory() -> object:
        raise RuntimeError("private provider details")

    try:
        assert worker.run_benchmark_by_id(benchmark_id, provider_factory=failing_factory)
        with SessionLocal() as db:
            run = db.get(BenchmarkRun, benchmark_id)
            assert run is not None
            assert run.status == "failed"
            assert run.attempt_count == 1
            assert run.completed_at is not None
            assert run.worker_id is None
            assert run.lease_token is None
            assert run.heartbeat_at is None
            assert run.next_retry_at is None
            assert "private provider details" not in (run.error_message or "")
    finally:
        _delete_runs(benchmark_id)


def test_worker_idle_state_does_not_replace_newer_job_ownership() -> None:
    benchmark_id = _create_run()
    worker_id = f"ownership-{uuid4().hex[:8]}"
    claim = claim_benchmark_by_id(benchmark_id, worker_id)
    assert claim is not None
    try:
        set_worker_state(worker_id, "busy", claim.benchmark_id)
        set_worker_state(
            worker_id,
            "idle",
            expected_job_id=claim.benchmark_id + 1,
        )
        with SessionLocal() as db:
            worker = db.get(WorkerHeartbeat, worker_id)
            assert worker is not None
            assert worker.status == "busy"
            assert worker.current_job_id == claim.benchmark_id
    finally:
        _delete_runs(benchmark_id)


def test_orm_matches_durable_migration_schema() -> None:
    inspector = inspect(SessionLocal.kw["bind"])
    run_columns = {column["name"]: column for column in inspector.get_columns("benchmark_runs")}
    worker_columns = {
        column["name"]: column for column in inspector.get_columns("benchmark_workers")
    }

    assert {
        "attempt_count",
        "max_attempts",
        "worker_id",
        "lease_token",
        "heartbeat_at",
        "next_retry_at",
    } <= set(run_columns)
    assert {
        "worker_id",
        "status",
        "current_job_id",
        "started_at",
        "heartbeat_at",
        "stopped_at",
    } <= set(worker_columns)
    assert run_columns["attempt_count"]["nullable"] is False
    assert run_columns["heartbeat_at"]["nullable"] is True
    assert worker_columns["heartbeat_at"]["nullable"] is False


def test_heartbeat_with_valid_lease_updates_both_records() -> None:
    benchmark_id = _create_run()
    worker_id = f"heartbeat-valid-{uuid4().hex[:8]}"
    register_worker(worker_id)
    claim = claim_benchmark_by_id(benchmark_id, worker_id)
    assert claim is not None
    try:
        with SessionLocal() as db:
            run = db.get(BenchmarkRun, benchmark_id)
            assert run is not None
            initial_run_heartbeat = run.heartbeat_at
            worker = db.get(WorkerHeartbeat, worker_id)
            assert worker is not None
            assert worker.status == "busy"
            assert worker.current_job_id == benchmark_id
            initial_worker_heartbeat = worker.heartbeat_at

        heartbeat_job(claim)

        with SessionLocal() as db:
            run = db.get(BenchmarkRun, benchmark_id)
            assert run is not None
            assert run.heartbeat_at > initial_run_heartbeat
            worker = db.get(WorkerHeartbeat, worker_id)
            assert worker is not None
            assert worker.status == "busy"
            assert worker.current_job_id == benchmark_id
            assert worker.heartbeat_at > initial_worker_heartbeat
    finally:
        _delete_runs(benchmark_id)


def test_heartbeat_with_invalid_lease_does_not_update_either_record() -> None:
    benchmark_id = _create_run()
    worker_id = f"heartbeat-invalid-{uuid4().hex[:8]}"
    register_worker(worker_id)
    claim = claim_benchmark_by_id(benchmark_id, worker_id)
    assert claim is not None
    try:
        with SessionLocal() as db:
            run = db.get(BenchmarkRun, benchmark_id)
            assert run is not None
            initial_run_heartbeat = run.heartbeat_at
            worker = db.get(WorkerHeartbeat, worker_id)
            assert worker is not None
            initial_worker_heartbeat = worker.heartbeat_at

        invalid_claim = ClaimedBenchmark(
            benchmark_id=benchmark_id,
            worker_id=worker_id,
            lease_token=str(uuid4()),
        )
        result = heartbeat_job(invalid_claim)
        assert result is False

        with SessionLocal() as db:
            run = db.get(BenchmarkRun, benchmark_id)
            assert run is not None
            assert run.heartbeat_at == initial_run_heartbeat
            worker = db.get(WorkerHeartbeat, worker_id)
            assert worker is not None
            assert worker.heartbeat_at == initial_worker_heartbeat
    finally:
        _delete_runs(benchmark_id)


def test_stale_lease_recovery_clears_obsolete_busy_worker() -> None:
    benchmark_id = _create_run(
        status="running",
        attempt_count=1,
        max_attempts=2,
        worker_id=f"stale-worker-{uuid4().hex[:8]}",
        lease_token=str(uuid4()),
        heartbeat_at=datetime.now(UTC) - timedelta(hours=1),
        started_at=datetime.now(UTC) - timedelta(hours=1),
    )
    worker_id = f"recovery-worker-{uuid4().hex[:12]}"
    worker = BenchmarkWorker(worker_id=worker_id)

    try:
        with SessionLocal.begin() as db:
            worker_heartbeat = WorkerHeartbeat(
                worker_id=f"stale-worker-{uuid4().hex[:8]}",
                status="busy",
                current_job_id=benchmark_id,
                heartbeat_at=datetime.now(UTC) - timedelta(hours=1),
            )
            db.add(worker_heartbeat)
            stale_worker_id = worker_heartbeat.worker_id

        with SessionLocal.begin() as db:
            run = db.get(BenchmarkRun, benchmark_id)
            assert run is not None
            run.worker_id = stale_worker_id

        worker.run_once()

        with SessionLocal() as db:
            stale_worker = db.get(WorkerHeartbeat, stale_worker_id)
            assert stale_worker is not None
            assert stale_worker.status == "stopped"
            assert stale_worker.current_job_id is None
            assert stale_worker.stopped_at is not None
    finally:
        _delete_runs(benchmark_id)


def test_stale_lease_recovery_does_not_stop_worker_with_new_job() -> None:
    benchmark_id = _create_run(
        status="running",
        attempt_count=1,
        max_attempts=2,
        worker_id=f"old-worker-{uuid4().hex[:8]}",
        lease_token=str(uuid4()),
        heartbeat_at=datetime.now(UTC) - timedelta(hours=1),
        started_at=datetime.now(UTC) - timedelta(hours=1),
    )
    new_benchmark_id = _create_run()
    worker_id = f"recovery-worker-{uuid4().hex[:12]}"
    worker = BenchmarkWorker(worker_id=worker_id)

    try:
        with SessionLocal.begin() as db:
            worker_heartbeat = WorkerHeartbeat(
                worker_id=f"old-worker-{uuid4().hex[:8]}",
                status="busy",
                current_job_id=new_benchmark_id,
                heartbeat_at=datetime.now(UTC),
            )
            db.add(worker_heartbeat)
            old_worker_id = worker_heartbeat.worker_id

        with SessionLocal.begin() as db:
            run = db.get(BenchmarkRun, benchmark_id)
            assert run is not None
            run.worker_id = old_worker_id

        worker.run_once()

        with SessionLocal() as db:
            recovered_worker = db.get(WorkerHeartbeat, old_worker_id)
            assert recovered_worker is not None
            assert recovered_worker.status == "busy"
            assert recovered_worker.current_job_id == new_benchmark_id
    finally:
        _delete_runs(benchmark_id, new_benchmark_id)


def test_late_heartbeat_cannot_overwrite_worker_state_after_execution() -> None:
    benchmark_id = _create_run()
    worker_id = f"late-heartbeat-{uuid4().hex[:8]}"
    claim = claim_benchmark_by_id(benchmark_id, worker_id)
    assert claim is not None

    heartbeat_thread_started = Event()
    heartbeat_can_proceed = Event()
    heartbeat_completed = Event()
    execution_finished = Event()

    def delayed_heartbeat():
        heartbeat_thread_started.set()
        heartbeat_can_proceed.wait(timeout=5)
        heartbeat_job(claim)
        heartbeat_completed.set()

    try:
        thread = Thread(target=delayed_heartbeat)
        thread.start()
        assert heartbeat_thread_started.wait(timeout=5)

        set_worker_state(worker_id, "idle", None, expected_job_id=benchmark_id)
        execution_finished.set()
        heartbeat_can_proceed.set()
        assert heartbeat_completed.wait(timeout=5)
        thread.join(timeout=5)

        with SessionLocal() as db:
            worker = db.get(WorkerHeartbeat, worker_id)
            assert worker is not None
            assert worker.status == "idle"
            assert worker.current_job_id is None
    finally:
        _delete_runs(benchmark_id)


def test_heartbeat_thread_respects_stop_event_immediately() -> None:
    benchmark_id = _create_run()
    worker_id = f"heartbeat-stop-{uuid4().hex[:8]}"
    claim = claim_benchmark_by_id(benchmark_id, worker_id)
    assert claim is not None

    stop_event = Event()
    worker = BenchmarkWorker(worker_id=worker_id, heartbeat_seconds=0.1)

    try:
        thread = Thread(
            target=worker._heartbeat_while_running,
            args=(claim, stop_event),
        )
        thread.start()
        stop_event.set()
        thread.join(timeout=1)

        assert not thread.is_alive()
    finally:
        _delete_runs(benchmark_id)


def test_heartbeat_thread_exits_on_lease_loss() -> None:
    benchmark_id = _create_run()
    worker_id = f"heartbeat-lease-loss-{uuid4().hex[:8]}"
    claim = claim_benchmark_by_id(benchmark_id, worker_id)
    assert claim is not None

    stop_event = Event()
    worker = BenchmarkWorker(worker_id=worker_id, heartbeat_seconds=0.1)

    try:
        thread = Thread(
            target=worker._heartbeat_while_running,
            args=(claim, stop_event),
        )
        thread.start()

        with SessionLocal.begin() as db:
            run = db.get(BenchmarkRun, benchmark_id)
            assert run is not None
            run.lease_token = str(uuid4())

        thread.join(timeout=1)

        assert not thread.is_alive()
    finally:
        _delete_runs(benchmark_id)
