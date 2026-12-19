from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.dependencies import get_db
from app.metrics import (
    PROMETHEUS_AVAILABLE,
    inference_requests_duration_seconds,
    inference_requests_total,
    input_tokens_total,
    output_tokens_total,
)
from app.models import InferenceRequest
from app.schemas.inference import (
    InferenceRequestCreate,
    InferenceRequestResponse,
)

router = APIRouter()


@router.post(
    "/inference",
    response_model=InferenceRequestResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Inference"],
)
def create_inference_request(
    request: InferenceRequestCreate,
    db: Annotated[Session, Depends(get_db)],
) -> InferenceRequest:
    inference_request = InferenceRequest(**request.model_dump())

    db.add(inference_request)
    db.commit()
    db.refresh(inference_request)

    # Update metrics (only if prometheus_client is available)
    if PROMETHEUS_AVAILABLE:
        inference_requests_total.labels(provider=request.provider, status=request.status).inc()
        input_tokens_total.labels(provider=request.provider).inc(request.input_tokens)
        output_tokens_total.labels(provider=request.provider).inc(request.output_tokens)

        if request.total_latency_ms is not None:
            inference_requests_duration_seconds.labels(provider=request.provider).observe(
                request.total_latency_ms / 1000.0
            )

    return inference_request


@router.get(
    "/inference",
    response_model=list[InferenceRequestResponse],
    tags=["Inference"],
)
def list_inference_requests(
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    provider: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    model_name: Annotated[str | None, Query(min_length=1, max_length=255)] = None,
    request_status: Annotated[
        str | None,
        Query(alias="status", min_length=1, max_length=50),
    ] = None,
) -> list[InferenceRequest]:
    statement = select(InferenceRequest)
    filters = []

    if provider is not None:
        filters.append(InferenceRequest.provider == provider)

    if model_name is not None:
        filters.append(InferenceRequest.model_name == model_name)

    if request_status is not None:
        filters.append(InferenceRequest.status == request_status)

    statement = (
        statement.where(*filters)
        .order_by(
            InferenceRequest.created_at.desc(),
            InferenceRequest.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    return list(db.scalars(statement).all())


@router.get(
    "/inference/{inference_id}",
    response_model=InferenceRequestResponse,
    tags=["Inference"],
)
def get_inference_request(
    inference_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> InferenceRequest:
    inference_request = db.get(InferenceRequest, inference_id)

    if inference_request is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inference request not found",
        )

    return inference_request


@router.delete(
    "/inference/{inference_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Inference"],
)
def delete_inference_request(
    inference_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> None:
    inference_request = db.get(InferenceRequest, inference_id)

    if inference_request is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inference request not found",
        )

    db.delete(inference_request)
    db.commit()
