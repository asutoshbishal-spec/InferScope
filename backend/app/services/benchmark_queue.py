from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.database.session import SessionLocal
from app.models.benchmark import BenchmarkRun, WorkerHeartbeat


@dataclass(frozen=True)
class ClaimedBenchmark:
    benchmark_id: int
    worker_id: str
    lease_token: str


def retry_delay_seconds(attempt_count: int, base_seconds: float, maximum_seconds: float) -> float:
    exponent = max(attempt_count - 1, 0)
    return min(base_seconds * (2**exponent), maximum_seconds)


def register_worker(
    worker_id: str,
    session_factory: sessionmaker[Session] = SessionLocal,
) -> None:
    now = datetime.now(UTC)
    with session_factory.begin() as db:
        worker = db.get(WorkerHeartbeat, worker_id)
        if worker is None:
            db.add(
                WorkerHeartbeat(
                    worker_id=worker_id,
                    status="starting",
                    heartbeat_at=now,
                )
            )
        else:
            if worker.status == "busy" and worker.current_job_id is not None:
                worker.heartbeat_at = now
            else:
                worker.status = "starting"
                worker.current_job_id = None
                worker.started_at = now
                worker.heartbeat_at = now
                worker.stopped_at = None


def set_worker_state(
    worker_id: str,
    state: str,
    current_job_id: int | None = None,
    session_factory: sessionmaker[Session] = SessionLocal,
    expected_job_id: int | None = None,
) -> None:
    now = datetime.now(UTC)
    with session_factory.begin() as db:
        worker = db.get(WorkerHeartbeat, worker_id)
        if worker is None:
            db.add(
                WorkerHeartbeat(
                    worker_id=worker_id,
                    status=state,
                    current_job_id=current_job_id,
                    heartbeat_at=now,
                    stopped_at=now if state == "stopped" else None,
                )
            )
        else:
            if state == "idle" and (
                worker.status == "stopped"
                or (expected_job_id is not None and worker.current_job_id != expected_job_id)
            ):
                return
            worker.status = state
            worker.current_job_id = current_job_id
            worker.heartbeat_at = now
            worker.stopped_at = now if state == "stopped" else None


def heartbeat_job(
    claim: ClaimedBenchmark,
    session_factory: sessionmaker[Session] = SessionLocal,
) -> bool:
    now = datetime.now(UTC)
    with session_factory.begin() as db:
        result = db.execute(
            update(BenchmarkRun)
            .where(
                BenchmarkRun.id == claim.benchmark_id,
                BenchmarkRun.status == "running",
                BenchmarkRun.worker_id == claim.worker_id,
                BenchmarkRun.lease_token == claim.lease_token,
            )
            .values(heartbeat_at=now)
        )
        if result.rowcount != 1:
            return False
        worker = db.get(WorkerHeartbeat, claim.worker_id)
        if worker is not None and worker.current_job_id == claim.benchmark_id:
            worker.status = "busy"
            worker.current_job_id = claim.benchmark_id
            worker.heartbeat_at = now
        return True


def _recover_stale_leases(db: Session, now: datetime) -> None:
    cutoff = now - timedelta(seconds=settings.benchmark_worker_lease_seconds)
    stale_jobs = db.scalars(
        select(BenchmarkRun)
        .where(
            BenchmarkRun.status == "running",
            func.coalesce(
                BenchmarkRun.heartbeat_at,
                BenchmarkRun.started_at,
                BenchmarkRun.created_at,
            )
            < cutoff,
        )
        .order_by(BenchmarkRun.id)
        .with_for_update(skip_locked=True)
    ).all()

    for job in stale_jobs:
        if job.worker_id:
            worker_result = db.execute(
                update(WorkerHeartbeat)
                .where(
                    WorkerHeartbeat.worker_id == job.worker_id,
                    WorkerHeartbeat.current_job_id == job.id,
                    WorkerHeartbeat.heartbeat_at < cutoff,
                )
                .values(
                    status="stopped",
                    current_job_id=None,
                    stopped_at=now,
                )
            )
            if worker_result.rowcount == 0:
                pass

        job.worker_id = None
        job.lease_token = None
        job.heartbeat_at = None
        if job.attempt_count < job.max_attempts:
            job.status = "retrying"
            delay = retry_delay_seconds(
                job.attempt_count,
                settings.benchmark_retry_base_seconds,
                settings.benchmark_retry_max_seconds,
            )
            job.next_retry_at = now + timedelta(seconds=delay)
            job.error_message = "Worker lease expired; the benchmark may be repeated."
        else:
            job.status = "failed"
            job.completed_at = now
            job.next_retry_at = None
            job.failed_requests = max(
                job.failed_requests, job.request_count - job.successful_requests
            )
            job.error_message = "Worker lease expired after the maximum execution attempts."


def _claim_job(job: BenchmarkRun, worker_id: str, now: datetime) -> ClaimedBenchmark:
    if job.attempt_count >= job.max_attempts:
        raise ValueError("Cannot claim benchmark beyond max_attempts")
    token = str(uuid4())
    job.status = "running"
    job.attempt_count += 1
    job.worker_id = worker_id
    job.lease_token = token
    job.heartbeat_at = now
    job.next_retry_at = None
    job.started_at = job.started_at or now
    job.completed_at = None
    job.error_message = None
    return ClaimedBenchmark(job.id, worker_id, token)


def claim_next_benchmark(
    worker_id: str,
    session_factory: sessionmaker[Session] = SessionLocal,
) -> ClaimedBenchmark | None:
    now = datetime.now(UTC)
    ready = or_(
        BenchmarkRun.status == "queued",
        and_(
            BenchmarkRun.status == "retrying",
            or_(BenchmarkRun.next_retry_at.is_(None), BenchmarkRun.next_retry_at <= now),
        ),
    )
    ready = and_(ready, BenchmarkRun.attempt_count < BenchmarkRun.max_attempts)

    with session_factory.begin() as db:
        _recover_stale_leases(db, now)
        job = db.scalar(
            select(BenchmarkRun)
            .where(ready)
            .order_by(BenchmarkRun.created_at, BenchmarkRun.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        worker = db.get(WorkerHeartbeat, worker_id)
        if job is None:
            if worker is not None:
                worker.status = "idle"
                worker.current_job_id = None
                worker.heartbeat_at = now
            return None

        claim = _claim_job(job, worker_id, now)
        if worker is not None:
            worker.status = "busy"
            worker.current_job_id = job.id
            worker.heartbeat_at = now
        return claim


def claim_benchmark_by_id(
    benchmark_id: int,
    worker_id: str,
    session_factory: sessionmaker[Session] = SessionLocal,
) -> ClaimedBenchmark | None:
    now = datetime.now(UTC)
    with session_factory.begin() as db:
        job = db.scalar(
            select(BenchmarkRun)
            .where(
                BenchmarkRun.id == benchmark_id,
                or_(
                    BenchmarkRun.status == "queued",
                    and_(
                        BenchmarkRun.status == "retrying",
                        or_(
                            BenchmarkRun.next_retry_at.is_(None),
                            BenchmarkRun.next_retry_at <= now,
                        ),
                    ),
                ),
                BenchmarkRun.attempt_count < BenchmarkRun.max_attempts,
            )
            .with_for_update(skip_locked=True)
        )
        if job is None:
            return None
        claim = _claim_job(job, worker_id, now)
        worker = db.get(WorkerHeartbeat, worker_id)
        if worker is not None:
            worker.status = "busy"
            worker.current_job_id = job.id
            worker.heartbeat_at = now
        return claim


def queue_depth(session_factory: sessionmaker[Session] = SessionLocal) -> int:
    with session_factory() as db:
        return int(
            db.scalar(
                select(func.count())
                .select_from(BenchmarkRun)
                .where(BenchmarkRun.status.in_(("queued", "retrying")))
            )
            or 0
        )
