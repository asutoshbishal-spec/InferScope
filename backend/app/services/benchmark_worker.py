import logging
import os
import signal
import socket
from threading import Event, Thread
from uuid import uuid4

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.database.session import SessionLocal
from app.services.benchmark_engine import execute_claimed_benchmark
from app.services.benchmark_queue import (
    ClaimedBenchmark,
    claim_benchmark_by_id,
    claim_next_benchmark,
    heartbeat_job,
    register_worker,
    set_worker_state,
)

logger = logging.getLogger(__name__)


def new_worker_id() -> str:
    return f"{socket.gethostname()}-{os.getpid()}-{uuid4().hex[:12]}"


class BenchmarkWorker:
    def __init__(
        self,
        worker_id: str | None = None,
        session_factory: sessionmaker[Session] = SessionLocal,
        poll_seconds: float | None = None,
        heartbeat_seconds: float | None = None,
    ) -> None:
        self.worker_id = worker_id or new_worker_id()
        self.session_factory = session_factory
        self.poll_seconds = (
            settings.benchmark_worker_poll_seconds if poll_seconds is None else poll_seconds
        )
        self.heartbeat_seconds = (
            settings.benchmark_worker_heartbeat_seconds
            if heartbeat_seconds is None
            else heartbeat_seconds
        )

    def run_once(self, provider_factory=None) -> bool:
        register_worker(self.worker_id, self.session_factory)
        claim = claim_next_benchmark(self.worker_id, self.session_factory)
        if claim is None:
            return False
        self._execute(claim, provider_factory)
        return True

    def run_benchmark_by_id(self, benchmark_id: int, provider_factory=None) -> bool:
        register_worker(self.worker_id, self.session_factory)
        claim = claim_benchmark_by_id(benchmark_id, self.worker_id, self.session_factory)
        if claim is None:
            return False
        self._execute(claim, provider_factory)
        return True

    def run_forever(self, stop_event: Event) -> None:
        register_worker(self.worker_id, self.session_factory)
        logger.info("Benchmark worker started", extra={"worker_id": self.worker_id})
        try:
            while not stop_event.is_set():
                claim = claim_next_benchmark(self.worker_id, self.session_factory)
                if claim is None:
                    stop_event.wait(self.poll_seconds)
                    continue
                self._execute(claim)
        finally:
            set_worker_state(self.worker_id, "stopping", session_factory=self.session_factory)
            set_worker_state(self.worker_id, "stopped", session_factory=self.session_factory)
            logger.info("Benchmark worker stopped", extra={"worker_id": self.worker_id})

    def _execute(self, claim: ClaimedBenchmark, provider_factory=None) -> None:
        heartbeat_stop = Event()
        heartbeat_thread = Thread(
            target=self._heartbeat_while_running,
            args=(claim, heartbeat_stop),
            name=f"benchmark-heartbeat-{claim.benchmark_id}",
            daemon=True,
        )
        heartbeat_thread.start()
        try:
            execute_claimed_benchmark(
                claim.benchmark_id,
                claim.worker_id,
                claim.lease_token,
                session_factory=self.session_factory,
                provider_factory=provider_factory,
            )
        finally:
            heartbeat_stop.set()
            heartbeat_thread.join(timeout=self.heartbeat_seconds + 1)
            set_worker_state(
                self.worker_id,
                "idle",
                session_factory=self.session_factory,
                expected_job_id=claim.benchmark_id,
            )

    def _heartbeat_while_running(self, claim: ClaimedBenchmark, stop_event: Event) -> None:
        while not stop_event.wait(self.heartbeat_seconds):
            if stop_event.is_set():
                return
            try:
                if not heartbeat_job(claim, self.session_factory):
                    logger.warning(
                        "Benchmark lease was lost",
                        extra={"worker_id": self.worker_id, "benchmark_id": claim.benchmark_id},
                    )
                    return
            except Exception:
                logger.exception(
                    "Benchmark heartbeat failed",
                    extra={"worker_id": self.worker_id, "benchmark_id": claim.benchmark_id},
                )


def main() -> None:
    stop_event = Event()
    worker = BenchmarkWorker()

    def request_shutdown(_signum, _frame) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, request_shutdown)
    signal.signal(signal.SIGTERM, request_shutdown)
    worker.run_forever(stop_event)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
