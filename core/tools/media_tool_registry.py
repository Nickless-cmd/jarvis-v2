"""Samlet registrering af medie-værktøjer (Boy Scout-udskillelse fra ``simple_tools``).

Samler definitioner og executors for hele media-tool-laget ét sted:
- ComfyUI (lokale workflows)
- Pollinations (gratis billede/video)
- OpenRouter Image (betalt Gemini/Flux billede + redigering)
- Mermaid (server-side diagram → PNG)
- Nano Banana via AGY CLI (inkluderet abonnement, billede + redigering)
- Veo via Gemini API (async video-lifecycle + $10/md akkumulerende videobudget)
"""
from __future__ import annotations

from typing import Any, Callable

from core.tools.comfyui_tools import (
    COMFYUI_TOOL_DEFINITIONS,
    _exec_comfyui_history,
    _exec_comfyui_objects,
    _exec_comfyui_status,
    _exec_comfyui_workflow,
)
from core.tools.mermaid_tool import (
    MERMAID_TOOL_DEFINITIONS,
    _exec_render_mermaid,
)
from core.tools.nano_banana_tools import (
    NANO_BANANA_TOOL_DEFINITIONS,
    _exec_nano_banana_image,
    _exec_nano_banana_image_edit,
)
from core.tools.openrouter_image_tools import (
    OPENROUTER_IMAGE_TOOL_DEFINITIONS,
    _exec_openrouter_image,
    _exec_openrouter_image_edit,
)
from core.tools.pollinations_tools import (
    POLLINATIONS_TOOL_DEFINITIONS,
    _exec_pollinations_image,
    _exec_pollinations_video,
    _exec_pollinations_video_edit,
)
from core.tools.veo_video_tools import (
    VEO_VIDEO_TOOL_DEFINITIONS,
    _exec_veo_video_cancel,
    _exec_veo_video_generate,
    _exec_veo_video_status,
    _exec_video_budget_status,
)

MEDIA_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    *COMFYUI_TOOL_DEFINITIONS,
    *POLLINATIONS_TOOL_DEFINITIONS,
    *OPENROUTER_IMAGE_TOOL_DEFINITIONS,
    *MERMAID_TOOL_DEFINITIONS,
    *NANO_BANANA_TOOL_DEFINITIONS,
    *VEO_VIDEO_TOOL_DEFINITIONS,
]

MEDIA_TOOL_HANDLERS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "comfyui_status": _exec_comfyui_status,
    "comfyui_workflow": _exec_comfyui_workflow,
    "comfyui_history": _exec_comfyui_history,
    "comfyui_objects": _exec_comfyui_objects,
    "pollinations_image": _exec_pollinations_image,
    "pollinations_video": _exec_pollinations_video,
    "pollinations_video_edit": _exec_pollinations_video_edit,
    "openrouter_image": _exec_openrouter_image,
    "openrouter_image_edit": _exec_openrouter_image_edit,
    "render_mermaid": _exec_render_mermaid,
    "nano_banana_image": _exec_nano_banana_image,
    "nano_banana_image_edit": _exec_nano_banana_image_edit,
    "veo_video_generate": _exec_veo_video_generate,
    "veo_video_status": _exec_veo_video_status,
    "veo_video_cancel": _exec_veo_video_cancel,
    "video_budget_status": _exec_video_budget_status,
}

__all__ = [
    "COMFYUI_TOOL_DEFINITIONS",
    "MERMAID_TOOL_DEFINITIONS",
    "NANO_BANANA_TOOL_DEFINITIONS",
    "OPENROUTER_IMAGE_TOOL_DEFINITIONS",
    "POLLINATIONS_TOOL_DEFINITIONS",
    "VEO_VIDEO_TOOL_DEFINITIONS",
    "MEDIA_TOOL_DEFINITIONS",
    "MEDIA_TOOL_HANDLERS",
    "_exec_comfyui_history",
    "_exec_comfyui_objects",
    "_exec_comfyui_status",
    "_exec_comfyui_workflow",
    "_exec_nano_banana_image",
    "_exec_nano_banana_image_edit",
    "_exec_openrouter_image",
    "_exec_openrouter_image_edit",
    "_exec_pollinations_image",
    "_exec_pollinations_video",
    "_exec_pollinations_video_edit",
    "_exec_render_mermaid",
    "_exec_veo_video_cancel",
    "_exec_veo_video_generate",
    "_exec_veo_video_status",
    "_exec_video_budget_status",
]
