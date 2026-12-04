"""Mission Control routes: media-tool-laget, model-discovery, Veo-jobs og videobudget.

Egen prefix-fri APIRouter; samles i ``mission_control.py`` under ``/mc``.
Læser projektioner af sandhed direkte fra ``video_budget``, ``veo_job_store`` og
provider-discovery (ingen anden sandhed).
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.costing.video_budget import (
    get_video_budget_status,
    update_video_budget_policy,
)
from core.services import veo_job_store
from core.tools.nano_banana_tools import discover_agy_capabilities
from core.tools.veo_video_tools import discover_veo_models

router = APIRouter()


class VideoBudgetPolicyUpdate(BaseModel):
    monthly_allowance_usd: float | None = None
    timezone: str | None = None
    accumulate_unused: bool | None = None


@router.get("/media/overview")
def mc_media_overview(include_live_discovery: bool = False, limit: int = 20) -> dict[str, Any]:
    """Samlet Mission Control-visning af billed-/videoværktøjer, adgangsveje, jobs og videobudget."""
    budget = get_video_budget_status(limit=limit)
    jobs = veo_job_store.list_jobs(limit=limit)
    agy_caps = discover_agy_capabilities() if include_live_discovery else {
        "provider": "agy-cli",
        "funding_source": "included_subscription",
        "image_generation_route": "agy -p --output-format stream-json (image-generator subagent / Nano Banana)",
        "paid_fallback_enabled": False,
        "live_checked": False,
    }
    veo_caps = discover_veo_models() if include_live_discovery else {
        "provider": "gemini",
        "live_checked": False,
        "note": "Send include_live_discovery=true for live GET /v1beta/models-tjek.",
    }
    return {
        "status": "ok",
        "tools": {
            "image": [
                {"name": "nano_banana_image", "provider": "agy-cli", "funding": "included_subscription"},
                {"name": "nano_banana_image_edit", "provider": "agy-cli", "funding": "included_subscription"},
                {"name": "openrouter_image", "provider": "openrouter", "funding": "paid_api_key"},
                {"name": "openrouter_image_edit", "provider": "openrouter", "funding": "paid_api_key"},
                {"name": "pollinations_image", "provider": "pollinations", "funding": "free_or_key"},
                {"name": "comfyui_workflow", "provider": "comfyui", "funding": "local"},
                {"name": "render_mermaid", "provider": "local", "funding": "local"},
            ],
            "video": [
                {"name": "veo_video_generate", "provider": "gemini", "funding": "earmarked_video_budget"},
                {"name": "veo_video_status", "provider": "gemini", "funding": "read_only"},
                {"name": "veo_video_cancel", "provider": "gemini", "funding": "control"},
                {"name": "pollinations_video", "provider": "pollinations", "funding": "free_or_key"},
                {"name": "pollinations_video_edit", "provider": "pollinations", "funding": "free_or_key"},
                {"name": "hf_text_to_video", "provider": "huggingface", "funding": "hf_token"},
            ],
            "budget": [
                {"name": "video_budget_status", "provider": "local_ledger", "funding": "read_only"},
            ],
        },
        "providers": {
            "nano_banana_agy": agy_caps,
            "veo_gemini": veo_caps,
        },
        "video_budget": budget,
        "veo_jobs": jobs,
        "policy_invariants": {
            "hidden_paid_image_fallback": False,
            "video_budget_usable_for_images": False,
            "auto_topup_enabled": False,
            "unknown_price_blocked": True,
        },
    }


@router.get("/media/video-budget")
def mc_video_budget(limit: int = 25) -> dict[str, Any]:
    """Detaljeret videobudget-ledger til Mission Control."""
    return get_video_budget_status(limit=limit)


@router.post("/media/video-budget/policy")
def mc_video_budget_update_policy(body: VideoBudgetPolicyUpdate) -> dict[str, Any]:
    """Opdatér ejerens videobudget-politik (aldrig auto top-up)."""
    try:
        return update_video_budget_policy(
            monthly_allowance_usd=body.monthly_allowance_usd,
            timezone=body.timezone,
            accumulate_unused=body.accumulate_unused,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/media/veo/jobs")
def mc_veo_jobs(limit: int = 25, status: str | None = None) -> dict[str, Any]:
    """List persisterede Veo-videojobs med status, fejl, reservation og artifact-lineage."""
    jobs = veo_job_store.list_jobs(limit=limit, status=status)
    return {"status": "ok", "count": len(jobs), "jobs": jobs}
