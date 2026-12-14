from functools import lru_cache

from fastapi import APIRouter

from apps.api.jarvis_api.schemas.health import HealthResponse
from core.context.compact_ground_truth import get_current_git_sha
from core.runtime.settings import load_settings

router = APIRouter()


@lru_cache(maxsize=1)
def _running_commit() -> str:
    """Commit-SHA læst én gang (første kald) — undgår subprocess per poll."""
    try:
        return get_current_git_sha() or ""
    except Exception:  # /health maa ikke fejle paa git — tom SHA er et gyldigt svar
        return ""


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    settings = load_settings()
    return HealthResponse(
        ok=True,
        app=settings.app_name,
        environment=settings.environment,
        commit=_running_commit(),
    )
