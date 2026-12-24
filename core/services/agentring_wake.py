"""agentring-vækning — et SMS-svar fra telefonen kan vække den session der sendte beskeden.

To dele, og de hænger sammen gennem `msg_id`:

- `send_message(text)` — sender via agentring-MCP'et OG gemmer hvem der sendte
  (session, ejer, workspace) på det `msg_id` relay'et returnerer.
- `tick_agentring_wake()` — heartbeat-daemonen. Kalder `get_replies`, gemmer
  hvert svar til disk FØRST, og booker en self-wakeup i den session der sendte
  beskeden svaret peger på (`answers_msg_id`).

To ting former designet:

- `get_replies` returnerer hvert svar ÉN gang. Derfor skrives svaret til
  `agentring_replies.jsonl` før nogen beslutning tages — en fejl efter det
  punkt må ikke spise svaret.
- Et svar uden en binding vækker INGEN. `answers_msg_id` er autorisationen:
  «ja» gælder kun dét der blev spurgt om, i den session der spurgte. Ukendt
  msg_id → logget og sprunget over, aldrig en gættet session.
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

SERVER = "agentring"
_BINDINGS = "agentring_bindings.json"
_REPLIES = "agentring_replies.jsonl"
_POLL_STATE = "agentring_poll_state.json"
_MAX_BINDINGS = 200
#: Heartbeat tikker tæt; get_replies er et hurtigt HTTP-kald, men vi behøver
#: ikke spørge oftere end dette.
_MIN_POLL_INTERVAL_S = 30.0
_WAKE_DELAY_S = 5
_SEEN_CAP = 500


def _state_dir() -> Path:
    override = os.getenv("JARVIS_AGENTRING_STATE_DIR", "").strip()
    if override:
        return Path(override)
    return Path.home() / ".jarvis-v2" / "state"


def _read_json(path: Path, default: Any) -> Any:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        # foerste koersel: filen findes ikke endnu — standardvaerdien er svaret
        return default
    except (json.JSONDecodeError, OSError):
        # korrupt eller ulaeselig tilstand: log hvorfor vi falder tilbage
        logger.warning("agentring: kunne ikke laese %s — bruger standard", path)
        return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    os.replace(tmp, path)


def _structured(res: Any) -> dict[str, Any] | None:
    """Træk det strukturerede svar ud af et MCP-resultat.

    `mcp_manager.call` returnerer MCP-resultatet hegnet af `fence_tool_result`
    (tekst foran JSON'en). Vi tager structuredContent når den findes og falder
    ellers tilbage til at parse JSON ud af content-teksten.
    """
    if not isinstance(res, dict) or res.get("status") == "error":
        return None
    sc = res.get("structuredContent")
    if isinstance(sc, dict):
        return sc
    for item in res.get("content") or []:
        text = str((item or {}).get("text") or "")
        start = text.find("{")
        if start < 0:
            continue
        try:
            data, _ = json.JSONDecoder().raw_decode(text[start:])
        except json.JSONDecodeError:
            # dette content-element er ikke JSON (fx ren tekst) — proev naeste
            continue
        if isinstance(data, dict):
            return data
    return None


def _load_bindings() -> dict[str, dict[str, Any]]:
    data = _read_json(_state_dir() / _BINDINGS, {})
    return data if isinstance(data, dict) else {}


def _save_bindings(bindings: dict[str, dict[str, Any]]) -> None:
    if len(bindings) > _MAX_BINDINGS:
        ordered = sorted(bindings.items(), key=lambda kv: str(kv[1].get("at") or ""))
        bindings = dict(ordered[-_MAX_BINDINGS:])
    _write_json(_state_dir() / _BINDINGS, bindings)


def send_message(
    text: str,
    *,
    session_id: str | None = None,
    user_id: str | None = None,
    workspace_name: str | None = None,
) -> dict[str, Any]:
    """Send en SMS-lignende besked til telefonen og bind `msg_id` til afsender-sessionen.

    Bindingen fanges fra den autentificerede kontekst når argumenterne ikke
    er givet. Kan konteksten ikke fanges, sendes beskeden alligevel — men
    uden binding, så et svar på den ikke kan vække nogen.
    """
    text = (text or "").strip()
    if not text:
        return {"status": "error", "error": "text is required"}

    from core.services import mcp_manager

    res = mcp_manager.call(SERVER, "send_message", {"text": text})
    data = _structured(res) or {}
    msg_id = str(data.get("msg_id") or "").strip()
    if not msg_id:
        return {"status": "error", "error": "intet msg_id fra agentring", "raw": res}

    scope = None
    if not (session_id and user_id and workspace_name):
        try:
            from core.services.inbox_binding import capture_authenticated_scope
            scope = capture_authenticated_scope()
        except Exception:  # self-safe: uden kontekst sendes beskeden uden binding
            scope = None

    binding = {
        "session_id": session_id or (scope.session_id if scope else ""),
        "user_id": user_id or (scope.owner_id if scope else ""),
        "workspace": workspace_name or (scope.workspace if scope else ""),
        "domain": (scope.domain if scope else ""),
        "at": datetime.now(UTC).isoformat(),
    }
    if binding["session_id"] and binding["user_id"]:
        bindings = _load_bindings()
        bindings[msg_id] = binding
        _save_bindings(bindings)
    else:
        logger.warning("agentring: sendt %s uden session-binding — et svar kan ikke vække nogen", msg_id)

    return {"status": "ok", "msg_id": msg_id, "bound": bool(binding["session_id"] and binding["user_id"])}


def _record_reply(reply: dict[str, Any]) -> None:
    path = _state_dir() / _REPLIES
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(reply, ensure_ascii=False) + "\n")


def _wake_binding(binding: dict[str, Any], reply: dict[str, Any]) -> dict[str, Any]:
    """Book en self-wakeup i sessionen der sendte beskeden."""
    from core.identity.workspace_context import reset_context, set_context
    from core.services import self_wakeup

    text = str(reply.get("text") or "").strip()
    msg_id = str(reply.get("msg_id") or "")
    answers = str(reply.get("answers_msg_id") or "")
    prompt = (
        f"[agentring SMS-svar fra telefonen] \u00ab{text}\u00bb "
        f"(svar p\u00e5 din besked {answers}, svar-id {msg_id}). "
        "L\u00e6s svaret og f\u00f8lg op hvis det kr\u00e6ver handling."
    )
    # Daemon-tr\u00e5den har ingen request-kontekst. Vi s\u00e6tter den verificerede
    # booking-kontekst for den session bindingen peger p\u00e5; capture_booking_context
    # validerer den derefter mod users/sessions i DB og afviser enhver konflikt.
    # channel="app": normalize_wakeup_channel accepterer kun {"", "app", "webchat", "desk"}.
    token = set_context(
        workspace_name=str(binding.get("workspace") or ""),
        user_id=str(binding.get("user_id") or ""),
        role="owner",
        session_id=str(binding.get("session_id") or ""),
        channel="app",
    )
    try:
        return self_wakeup.schedule_self_wakeup(
            delay_seconds=_WAKE_DELAY_S,
            prompt=prompt,
            reason="agentring-sms",
            channel="app",
            session_id=str(binding.get("session_id") or ""),
            user_id=str(binding.get("user_id") or ""),
            workspace_name=str(binding.get("workspace") or ""),
            role="owner",
        )
    finally:
        reset_context(token)

def poll_once(*, force: bool = False) -> dict[str, Any]:
    """Hent nye svar fra relay'et og væk den rette session for hvert af dem."""
    state_path = _state_dir() / _POLL_STATE
    state = _read_json(state_path, {})
    if not isinstance(state, dict):
        state = {}
    now = time.time()
    if not force:
        last = float(state.get("last_poll_at") or 0)
        if now - last < _MIN_POLL_INTERVAL_S:
            return {"status": "skipped", "reason": "throttled"}

    from core.services import mcp_manager

    res = mcp_manager.call(SERVER, "get_replies", {"wait_s": 0})
    data = _structured(res)
    state["last_poll_at"] = now
    if data is None:
        state["last_error"] = str((res or {}).get("error") or "ugyldigt svar fra agentring") if isinstance(res, dict) else "ugyldigt svar"
        _write_json(state_path, state)
        return {"status": "error", "error": state["last_error"]}

    seen = [str(x) for x in (state.get("seen") or [])]
    seen_set = set(seen)
    bindings = _load_bindings()
    woke: list[dict[str, Any]] = []
    unbound: list[str] = []
    nye = 0

    for reply in data.get("replies") or []:
        if not isinstance(reply, dict):
            continue
        msg_id = str(reply.get("msg_id") or "").strip()
        if not msg_id or msg_id in seen_set:
            continue
        nye += 1
        # Skriv til disk FØRST: get_replies leverer hvert svar kun én gang.
        _record_reply(reply)
        seen_set.add(msg_id)
        seen.append(msg_id)

        answers = str(reply.get("answers_msg_id") or "").strip()
        binding = bindings.get(answers) if answers else None
        if not binding:
            unbound.append(msg_id)
            logger.warning("agentring: svar %s peger på ukendt besked %r — vækker ingen", msg_id, answers)
            continue
        try:
            wake = _wake_binding(binding, reply)
            woke.append({"msg_id": msg_id, "session_id": binding.get("session_id"),
                         "wakeup_id": (wake or {}).get("wakeup_id") if isinstance(wake, dict) else None,
                         "status": (wake or {}).get("status") if isinstance(wake, dict) else None})
        except Exception as exc:  # self-safe: svar er gemt på disk; en fejl her må ikke spise det
            logger.warning("agentring: kunne ikke booke vækning for %s: %s", msg_id, exc)
            woke.append({"msg_id": msg_id, "status": "error", "error": str(exc)})

    state["seen"] = seen[-_SEEN_CAP:]
    state.pop("last_error", None)
    _write_json(state_path, state)
    return {"status": "ok", "nye": nye, "woke": woke, "unbound": unbound}


def tick_agentring_wake() -> dict[str, Any]:
    """Heartbeat-daemonens indgang. Fejler aldrig ud i heartbeat-tick'en."""
    try:
        return poll_once()
    except Exception as exc:  # self-safe: daemon-tick må ikke vælte heartbeat
        logger.warning("agentring_wake: tick fejlede: %s", exc)
        return {"status": "error", "error": str(exc)}
