from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.dependencies import get_db
from app.models.benchmark import BenchmarkRun
from app.schemas.benchmark import (
    BenchmarkCreate,
    BenchmarkResultsResponse,
    BenchmarkRunResponse,
    BenchmarkStatusResponse,
)
from app.services.benchmark_engine import run_benchmark

router = APIRouter()


@router.post(
    "/benchmarks",
    response_model=BenchmarkRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Benchmarks"],
)
def create_benchmark(
    request: BenchmarkCreate,
    background_tasks: BackgroundTasks,
    db: Annotated[Session, Depends(get_db)],
) -> BenchmarkRun:
    run = BenchmarkRun(
        benchmark_name=request.benchmark_name,
        provider=request.provider,
        model_name=request.model_name,
        execution_type=request.execution_type,
        server_url=str(request.server_url) if request.server_url else None,
        status="queued",
        request_count=request.request_count,
        concurrency=request.concurrency,
        input_tokens=request.input_tokens,
        output_tokens=request.output_tokens,
        simulated_latency_ms=request.simulated_latency_ms,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    background_tasks.add_task(run_benchmark, run.id)
    return run


@router.get(
    "/benchmarks",
    response_model=list[BenchmarkRunResponse],
    tags=["Benchmarks"],
)
def list_benchmarks(
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[BenchmarkRun]:
    statement = (
        select(BenchmarkRun)
        .order_by(BenchmarkRun.created_at.desc(), BenchmarkRun.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(statement).all())


@router.get(
    "/benchmarks/{benchmark_id}/results",
    response_model=BenchmarkResultsResponse,
    tags=["Benchmarks"],
)
def get_benchmark_results(
    benchmark_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> BenchmarkRun:
    run = db.get(BenchmarkRun, benchmark_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Benchmark not found",
        )
    return run


@router.get(
    "/benchmarks/{benchmark_id}/status",
    response_model=BenchmarkStatusResponse,
    tags=["Benchmarks"],
)
def get_benchmark_status(
    benchmark_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> BenchmarkRun:
    run = db.get(BenchmarkRun, benchmark_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Benchmark not found",
        )
    return run


@router.get(
    "/benchmarks/{benchmark_id}",
    response_model=BenchmarkRunResponse,
    tags=["Benchmarks"],
)
def get_benchmark(
    benchmark_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> BenchmarkRun:
    run = db.get(BenchmarkRun, benchmark_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Benchmark not found",
        )
    return run
