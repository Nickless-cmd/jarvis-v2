"""Small durable cache for read-only agentic tool results.

Interrupted runs often resume by asking for the same files/searches again.
This cache lets retry-intent turns reuse deterministic read-only tool
results without redoing the same work immediately.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.runtime.state_store import load_json, save_json

_STATE_KEY = "agentic_tool_result_cache"
_MAX_RECORDS = 200
_RESULT_LIMIT = 12000
_CACHEABLE_TOOLS = frozenset({
    "read_file",
    "read_tool_result",
    "search_memory",
    "recall_memories",
    "find_files",
    "list_plans",
    "todo_list",
    "decision_list",
})


def _load() -> dict[str, dict[str, Any]]:
    raw = load_json(_STATE_KEY, {})
    if not isinstance(raw, dict):
        return {}
    return {str(k): v for k, v in raw.items() if isinstance(v, dict)}


def _save(records: dict[str, dict[str, Any]]) -> None:
    if len(records) > _MAX_RECORDS:
        ordered = sorted(records.items(), key=lambda i: str(i[1].get("stored_at") or ""), reverse=True)
        records = dict(ordered[:_MAX_RECORDS])
    save_json(_STATE_KEY, records)


def _file_fingerprint(arguments: dict[str, Any]) -> dict[str, Any] | None:
    path = str(arguments.get("path") or "").strip()
    if not path:
        return None
    try:
        p = Path(path)
        stat = p.stat()
        return {"path": str(p), "mtime_ns": stat.st_mtime_ns, "size": stat.st_size}
    except Exception:
        return {"path": path, "missing": True}


def _signature(tool_name: str, arguments: dict[str, Any]) -> str:
    clean_args = {
        str(k): v for k, v in dict(arguments or {}).items()
        if not str(k).startswith("_runtime_")
    }
    # G2 (Bjoern 9/12-2026): principalen SKAL ind i noeglen. Uden den kunne et
    # svar gemt for én principal serveres for en anden — og for
    # `read_tool_result` betoed det at autorisation, revocation og udloeb blev
    # omgaaet i op til _MAX_AGE_SECONDS. Autorisation skal haandhaeves ved
    # CACHE-HIT, ikke kun ved det foerste kald.
    payload = {
        "tool_name": str(tool_name),
        "arguments": clean_args,
        "principal": _principal_key(),
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def _principal_key() -> str:
    """Den principal svaret blev produceret FOR — laest ved hvert kald.

    Bruger og workspace er det der afgoer adgang i referencekontrakten, saa de
    er det der afgoer om et cachet svar maa genbruges. Kan principalen ikke
    fastslaas, giver noeglen en tom markering: saa rammer to ukendte principaler
    hinandens poster, hvilket er praecis den gamle adfaerd — men kun for
    kald uden identitet, hvor der ikke er noget at laekke imellem.
    """
    try:
        from core.services.reference_contract import _runtime_identity

        live = _runtime_identity()
    except Exception:  # noqa: BLE001 — en manglende principal maa ikke kaste her
        return ""
    return "|".join(
        str(live.get(k) or "") for k in ("user_id", "workspace_id", "agent_id")
    )


# Hvor længe et cachet svar må genbruges.
#
# Uden et loft blev et svar fra 1/10-2026 serveret 3/10: `decision_list` uden
# argumenter ramte sin egen nøgle `{arguments: {}}` og returnerede 7 aktive
# beslutninger, mens tabellen havde 24. Friskheds-tjekket (fil-fingeraftryk)
# findes KUN for read_file, så alle andre cachede værktøjer — search_memory,
# recall_memories, find_files, list_plans, todo_list — blev serveret på
# ubestemt tid. Cache'ens eget formål er «retry-intent turns» og «interrupted
# runs often resume»: et minut-horisont, ikke et døgn.
_MAX_AGE_SECONDS = 15 * 60


def _is_stale(rec: dict[str, Any]) -> bool:
    """True hvis posten er ældre end _MAX_AGE_SECONDS — eller uden brugbart tidsstempel."""
    stored = str(rec.get("stored_at") or "")
    if not stored:
        return True
    try:
        ts = datetime.fromisoformat(stored)
    except (TypeError, ValueError):  # ulaeseligt tidsstempel — kan ikke dateres
        return True
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return (datetime.now(UTC) - ts).total_seconds() > _MAX_AGE_SECONDS


def get_cached_result(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any] | None:
    if tool_name not in _CACHEABLE_TOOLS:
        return None
    records = _load()
    rec = records.get(_signature(tool_name, arguments))
    if not rec:
        return None
    if _is_stale(rec):
        return None
    if tool_name == "read_file" and rec.get("file_fingerprint") != _file_fingerprint(arguments):
        return None
    return dict(rec)


def store_result(
    *,
    tool_name: str,
    arguments: dict[str, Any],
    result_text: str,
    status: str,
) -> None:
    if tool_name not in _CACHEABLE_TOOLS or status != "ok" or not result_text:
        return
    records = _load()
    records[_signature(tool_name, arguments)] = {
        "tool_name": str(tool_name),
        "arguments": {
            str(k): v for k, v in dict(arguments or {}).items()
            if not str(k).startswith("_runtime_")
        },
        "result_text": str(result_text)[:_RESULT_LIMIT],
        "status": "ok",
        "file_fingerprint": _file_fingerprint(arguments) if tool_name == "read_file" else None,
        "stored_at": datetime.now(UTC).isoformat(),
    }
    _save(records)




def build_agentic_tool_cache_surface() -> dict[str, Any]:
    """Mission Control-surface: hvad ligger der i cachen, og hvad er forældet?

    READ-ONLY. VIGTIGT OM HVAD DEN IKKE VED: cachen taeller ikke hits —
    `get_cached_result` skriver intet naar den rammer. Surface'en viser derfor
    indhold (poster, friskhed, pr. vaerktoej), IKKE en hit-rate, og siger det.
    """
    base = {"mode": "agentic-tool-cache", "hit_rate": "ikke maalt — cachen registrerer ikke hits"}
    try:
        records = _load()
    except Exception as exc:  # surface skal melde aarsagen, ikke kaste ind i MC
        return {**base, "active": False, "reason": f"{type(exc).__name__}: {exc}"[:300],
                "signals": {}, "summary": "cache ulaeselig"}
    if not records:
        return {**base, "active": False, "reason": "ingen poster (tom eller ulaeselig fil)",
                "signals": {"records": 0}, "summary": "cachen er tom"}
    stale = sum(1 for r in records.values() if _is_stale(r))
    per_tool: dict[str, int] = {}
    for r in records.values():
        n = str(r.get("tool_name") or "?")
        per_tool[n] = per_tool.get(n, 0) + 1
    stamps = sorted(str(r.get("stored_at") or "") for r in records.values() if r.get("stored_at"))
    return {
        **base, "active": True,
        "signals": {"records": len(records), "fresh": len(records) - stale, "stale": stale,
                    "max_age_seconds": _MAX_AGE_SECONDS, "capacity": _MAX_RECORDS,
                    "per_tool": dict(sorted(per_tool.items())),
                    "result_chars": sum(len(str(r.get("result_text") or "")) for r in records.values()),
                    "newest_stored_at": stamps[-1] if stamps else None,
                    "oldest_stored_at": stamps[0] if stamps else None},
        "summary": f"{len(records)} poster ({len(records) - stale} friske, {stale} forældede) af {_MAX_RECORDS}; hits måles ikke",
    }
