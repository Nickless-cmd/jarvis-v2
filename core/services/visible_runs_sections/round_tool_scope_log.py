"""Observe the actual tools of each visible tool round."""
from __future__ import annotations

import json
import logging

logger = logging.getLogger("uvicorn.error")


def _log_round_tool_scope(
    run_id: str, round_num: int, run_scope: str, tool_defs,
) -> None:
    """Log hvilket tool-scope den agentiske runde FAKTISK koerte med.

    Maalt 20/12-2026: 4 af 8 runs skiftede ``tools_sha`` mellem runderne —
    chat-katalog (51 vaerktoejer) ↔ code-katalog (68). Telemetrien viser HVAD
    der blev sendt, ikke hvilket scope der var sat. Denne linje baerer begge:
    runnets eget scope (``pump_tool_scope``) og det ContextVar'en i
    worker-traaden faktisk holder (``current_tool_scope()``). ``tools_sha``
    beregnes som i ``cache_telemetry``, saa linjen kan matches mod
    telemetrien.

    Self-safe: en log-linje maa aldrig vaelte en tur.
    """
    try:
        import hashlib as _hl

        from core.tools.tool_scoping import current_tool_scope as _cur
        text = json.dumps(tool_defs or [], sort_keys=True, ensure_ascii=False)
        sha = _hl.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]
        logger.info(
            "agentic-round-tool-scope run_id=%s round=%d run_scope=%s "
            "thread_scope=%s tools=%d tools_sha=%s",
            run_id, round_num, run_scope or "", _cur() or "",
            len(tool_defs or []), sha,
        )
    except Exception:
        logger.debug("tool-scope-log fejlede", exc_info=True)
