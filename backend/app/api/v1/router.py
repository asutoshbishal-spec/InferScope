from fastapi import APIRouter

from app.api.v1.benchmarks import router as benchmarks_router
from app.api.v1.health import router as health_router
from app.api.v1.inference import router as inference_router
from app.api.v1.settings import router as settings_router
from app.api.v1.telemetry import router as telemetry_router
from app.api.v1.traces import router as traces_router

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(health_router)
api_router.include_router(inference_router)
api_router.include_router(benchmarks_router)
api_router.include_router(settings_router)
api_router.include_router(telemetry_router)
api_router.include_router(traces_router)
