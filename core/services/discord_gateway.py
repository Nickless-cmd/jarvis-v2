"""Discord gateway — runs discord.py in a dedicated daemon thread.

Completely isolated from FastAPI's asyncio loop. Inbound messages trigger
start_autonomous_run() which writes the response to the session; an eventbus
subscriber picks up channel.chat_message_appended events for Discord sessions
and routes them back to Discord.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import queue
import threading
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger("uvicorn.error")

# Runtime process URL — where the gateway actually runs. API process
# dispatches send intents here via HTTP because _outbound_queue is
# module-local and can't cross process boundaries.
_RUNTIME_DISPATCH_URL = os.environ.get(
    "JARVIS_RUNTIME_URL", "http://127.0.0.1:8011"
).rstrip("/")

# ── State ──────────────────────────────────────────────────────────────

_client: Any = None          # discord.Client instance
_loop: asyncio.AbstractEventLoop | None = None
_thread: threading.Thread | None = None
_thread_running: bool = False
_outbound_task: Any = None   # strong ref til _send_outbound_loop-task (må ikke GC'es → "Task destroyed but pending")

_outbound_queue: queue.Queue = queue.Queue()  # (channel_id: int, text: str)

# Sessions owned by Discord: {session_id → discord_channel_id}
_discord_sessions: dict[str, int] = {}
_discord_sessions_lock = threading.Lock()

# ── Streaming (message-edit) ───────────────────────────────────────────
# Bjørn 26/9-2026: Discord føltes langsommere end desk, fordi svaret blev
# bufferet og dumpet FØRST når kørslen var færdig — tre prikker og ingen tekst.
# Løsningen er Discords egen teknik: send beskeden så snart den første tekst
# lander, og redigér den mens resten kommer ind.
#
# Ingen «…»-placeholder: indtil den første tekst bærer typing-indikatoren
# («Jarvis skriver…») livstegnet. Bjørn 26/9: en besked der kun stod «…» var
# det ene skår i den ellers perfekte kanal.
#
# Live-teksten læses fra run_follow-bufferen, der ligger i SAMME proces som
# gatewayen (jarvis-runtime, JARVIS_ENABLE_RUNTIME_SERVICES=1) for Discord-runs
# → ingen HTTP nødvendig. Den ENDELIGE tekst ejes fortsat af
# _eventbus_subscriber_loop; streameren laver kun preview.
#
# Discord-rate-limit: 5 redigeringer pr. 5 sek. pr. kanal → hold ~1,6 s mellem.
_STREAM_EDIT_INTERVAL_S = 1.6
_STREAM_POLL_S = 0.6
_STREAM_MAX_S = 900.0        # absolut loft på én preview-session
_STREAM_MAX_CHARS = 1900     # Discord-beskedloft minus margin
_STREAM_STATE_TTL_S = 120.0  # efterladt streamer-state uden finalize ryges her
# Mindste vækst (tegn) siden sidste edit før vi redigerer igen. Hele beskeden
# gensendes ved hver edit, så mange små hop koster både rate-limit-budget og
# læserens tålmodighed. Færre og større hop læses markant glattere.
_STREAM_MIN_GROWTH_CHARS = 80

# session_id → {"message", "accumulated", "last_edit", "finished", "stopped", "channel_id"}
_stream_state: dict[str, dict] = {}
_stream_lock = threading.Lock()


#: Bjørns Discord-DM-kanal. Verificeret live 27/11-2026: en besked fra
#: hans discord-id 1246415163603816499 ankom i netop denne kanal
#: (`discord on_message: … (owner=True) in channel 1474048593219555461`).
#: Der findes INGEN tabel der binder en session til en kanal — målt
#: 27/11-2026: nul tabeller har en udfyldt `channel_id`-kolonne, så
#: `_resolve_channel_for_session`'s DB-gren rammer altid undtagelsen.
#: Kanalen kendes derfor kun som denne konstant eller fra
#: `_discord_sessions`, som fyldes af `on_message` og tømmes ved genstart.
OWNER_DM_CHANNEL_ID = 1474048593219555461


def resolve_owner_dm_channel() -> int | None:
    """Ejerens DM-kanal uden at kræve et session_id.

    `_discord_sessions` er den eneste kilde til faktiske channel_ids, men
    den fyldes kun når en besked ankommer og tømmes ved hver genstart.
    Er den tom, findes kanalen stadig — den er blot ikke set siden start.
    Heartbeat læste kun dict'en og sendte derfor hvert ping til webchat,
    selv når ejer-DM'en var fuldt brugbar (målt 27/11-2026: 493 gange).

    Returnerer None hvis Discord ikke er konfigureret.
    """
    try:
        from core.services.discord_config import load_discord_config
        if not load_discord_config():
            return None
    except Exception as exc:
        logger.debug("resolve_owner_dm_channel: config-opslag fejlede: %s", exc)
        return None
    return OWNER_DM_CHANNEL_ID


def get_discord_channel_for_session(session_id: str) -> int | None:
    """Lookup which Discord channel (if any) ejer denne session.

    Returnerer channel_id hvis sessionen blev oprettet via Discord-DM/channel,
    ellers None. Bruges af visible_runs.py til at sende tool-progress status
    tilbage til Discord under lange agentic loops.

    Opslag-strategi (2026-06-11 fix efter Bjørn observation: in-memory
    dict tabt efter restart):
      1. Tjek in-memory _discord_sessions først (hurtigst)
      2. Hvis ikke fundet: tjek chat_sessions.title for "Discord" præfiks.
         Hvis ja → returnér owner-DM channel ID (fallback for kendte
         Discord-bound sessioner, samme strategi som _resolve_channel_
         for_session bruger til closure-gate notifikationer)
      3. Ellers: None (sessionen er ikke Discord-bound, send intet)
    """
    if not session_id:
        return None
    sid = str(session_id)

    # 1. In-memory lookup (hurtigst)
    with _discord_sessions_lock:
        cached = _discord_sessions.get(sid)
        if cached:
            return cached

    # 2. DB-fallback: er det en Discord-titled session?
    try:
        from core.runtime.db import connect
        with connect() as conn:
            row = conn.execute(
                "SELECT title FROM chat_sessions WHERE session_id = ?",
                (sid,),
            ).fetchone()
        if row:
            title = str(row[0] if not isinstance(row, dict) else row.get("title") or "")
            if title.startswith("Discord") or "Discord DM" in title:
                # Owner DM channel — samme fallback som
                # _resolve_channel_for_session bruger. Hardcoded fordi
                # Bjørn er eneste Discord-bruger der får DM med Jarvis
                # i den nuværende deployment.
                # Cache i in-memory dict så næste opslag er hurtigt.
                owner_dm = OWNER_DM_CHANNEL_ID
                with _discord_sessions_lock:
                    _discord_sessions[sid] = owner_dm
                return owner_dm
    except Exception as exc:
        logger.debug("get_discord_channel_for_session db-lookup fejl: %s", exc)

    return None

# Channels currently typing: cleared when outbound message is sent
_typing_channels: set[int] = set()
_typing_lock = threading.Lock()

# Rate limiting for non-owner users: {user_id → last_response_time}
_user_last_response: dict[int, float] = {}
_RATE_LIMIT_SECONDS = 10.0

# Status tracking
_status: dict[str, Any] = {
    "connected": False,
    "guild_name": None,
    "last_message_at": None,
    "message_count": 0,
    "connect_error": None,
}

# Eventbus subscriber thread
_sub_thread: threading.Thread | None = None
_sub_running: bool = False

# Deduplication: track recently-processed Discord message IDs.
# Prevents double-processing from reconnect re-delivery or Intents.all() quirks.
_seen_message_ids: set[str] = set()
_seen_message_ids_lock = threading.Lock()
_SEEN_MESSAGE_IDS_MAX = 200

# Cross-process status sharing: the gateway owns a module-level `_status`
# dict, but tools in other processes (jarvis-api) can't see it. We mirror
# status to runtime_state_kv so any reader sees the same truth.
_STATUS_KV_KEY = "discord_gateway.status"
_STATUS_STALE_AFTER = 120.0  # seconds before persisted state is suspect
_STATUS_HB_INTERVAL = 30.0   # seconds between heartbeat refreshes

_hb_thread: threading.Thread | None = None
_hb_running: bool = False


def _persist_status() -> None:
    """Mirror current _status to runtime_state_kv for cross-process readers."""
    try:
        from core.runtime.db import set_runtime_state_value
        set_runtime_state_value(_STATUS_KV_KEY, {
            "connected": _status["connected"],
            "guild_name": _status["guild_name"],
            "last_message_at": _status["last_message_at"],
            "message_count": _status["message_count"],
            "connect_error": _status["connect_error"],
            "active_discord_sessions": len(_discord_sessions),
            "updated_at": datetime.now(UTC).isoformat(),
        })
    except Exception as exc:
        logger.debug("discord_gateway: persist_status failed: %s", exc)


def _status_heartbeat_loop() -> None:
    """Refresh persisted status every _STATUS_HB_INTERVAL seconds.

    Without this, a silent crash (no `connected=False` write) would leave a
    stale 'connected=True' in the KV forever. The heartbeat's fresh timestamp
    lets readers detect staleness.
    """
    while _hb_running:
        _persist_status()
        for _ in range(int(_STATUS_HB_INTERVAL * 10)):
            if not _hb_running:
                return
            time.sleep(0.1)


def get_discord_status() -> dict[str, Any]:
    """Return current gateway status.

    Reads from runtime_state_kv so processes that don't own the gateway
    (jarvis-api) still see the correct state. Falls back to module-local
    state only when nothing has been persisted yet.
    """
    try:
        from core.runtime.db import get_runtime_state_value
        persisted = get_runtime_state_value(_STATUS_KV_KEY, None)
    except Exception:
        persisted = None

    if isinstance(persisted, dict) and persisted.get("updated_at"):
        stale = True
        try:
            updated = datetime.fromisoformat(str(persisted["updated_at"]))
            age = (datetime.now(UTC) - updated).total_seconds()
            stale = age > _STATUS_STALE_AFTER
        except Exception:
            pass
        out = {
            "connected": bool(persisted.get("connected")) and not stale,
            "guild_name": persisted.get("guild_name"),
            "last_message_at": persisted.get("last_message_at"),
            "message_count": int(persisted.get("message_count") or 0),
            "connect_error": persisted.get("connect_error"),
            "active_discord_sessions": int(persisted.get("active_discord_sessions") or 0),
            "stale": stale,
        }
        return out

    return {
        "connected": _status["connected"],
        "guild_name": _status["guild_name"],
        "last_message_at": _status["last_message_at"],
        "message_count": _status["message_count"],
        "connect_error": _status["connect_error"],
        "active_discord_sessions": len(_discord_sessions),
        "stale": False,
    }


def _is_gateway_owner() -> bool:
    """True if the discord client thread is running in this process."""
    return _thread is not None and _thread.is_alive()


def _dispatch_to_runtime(action: str, args: dict) -> dict:
    """Forward a send intent to the runtime process via internal HTTP."""
    url = f"{_RUNTIME_DISPATCH_URL}/api/internal/discord/dispatch"
    payload = json.dumps({"action": action, "args": args}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:200]
        return {"status": "error", "reason": f"runtime-http-{exc.code}: {detail}"}
    except Exception as exc:
        return {"status": "error", "reason": f"runtime-dispatch-failed: {exc}"}


def send_discord_message(channel_id: int, text: str) -> None:
    """Thread-safe: queue a message to be sent to a Discord channel.

    Runs locally if this process owns the gateway; otherwise dispatches
    to the runtime process via internal HTTP.
    """
    from core.services.discord_dm_authority import bound_session
    if bound_session():
        logger.info('direct Discord send withheld pending scoped release')
        return
    # Communication guard — backstop: scrub hård afslutnings-fraser
    # (godnat/sov godt) før de når Bjørn. Bløde fraser røres ikke.
    try:
        from core.services.communication_guard import guard_channel_text
        scrubbed = guard_channel_text(text, "discord")
        if text and not scrubbed.strip():
            return  # hele beskeden var en afslutnings-frase → send ingenting
        text = scrubbed
    except Exception:
        pass
    if _is_gateway_owner():
        _outbound_queue.put_nowait((channel_id, text))
        return
    result = _dispatch_to_runtime(
        "send_message", {"channel_id": int(channel_id), "text": str(text)}
    )
    if result.get("status") == "error":
        logger.warning(
            "discord_gateway: cross-process send failed: %s", result.get("reason")
        )


def start_discord_typing(channel_id: int) -> None:
    """Tænd «Jarvis skriver…» og hold den kørende indtil næste besked sendes.

    Erstatter tekst-progress-linjerne i Discord-kanalen. De gav Bjørn besked
    om at Jarvis var i live, men efterlod én besked pr. værktøjsrunde — rod
    uden værdi (målt 26/9-2026: ét svar gav otte «Runde N»-linjer ovenover
    selve teksten). Typing-indikatoren siger det samme uden at skrive i
    kanalen, og `_typing_loop` fornyer den hvert 8. sek, så den dækker hele
    kørslen — også de 3+ min hvor første LLM-kald tænker.

    Thread-safe. Lægges i outbound-køen når denne proces ejer gatewayen, så
    `_send_outbound_loop` kan starte loop'en i dens egen event-loop (kalderen
    kører i en anden tråd). Ellers dispatches intentet til runtime-processen.
    """
    if _is_gateway_owner():
        _outbound_queue.put_nowait({"channel_id": int(channel_id), "typing": True})
        return
    _dispatch_to_runtime("start_typing", {"channel_id": int(channel_id)})


def _download_attachment(attachment: Any, session_id: str) -> dict:
    """Download a single discord.Attachment via attachment_service."""
    from core.services.attachment_service import download_and_store
    return download_and_store(
        url=attachment.url,
        filename=attachment.filename,
        mime_type=attachment.content_type or "",
        size_bytes=attachment.size,
        session_id=session_id,
        channel_type="discord",
    )


def _build_attachment_prefix(attachments: list, session_id: str) -> str:
    """Build content prefix lines for all attachments in a Discord message."""
    if not attachments:
        return ""
    lines = []
    for att in attachments:
        result = _download_attachment(att, session_id)
        if result["status"] == "ok":
            aid = result["attachment_id"]
            mime = att.content_type or "?"
            size_kb = round(att.size / 1024, 1)
            lines.append(
                f"[Fil modtaget: {att.filename} ({mime}, {size_kb} KB) — id: {aid}]"
            )
        else:
            reason = result.get("reason", "ukendt fejl")
            lines.append(f"[Fil kunne ikke hentes: {att.filename} — {reason}]")
    return "\n".join(lines) + "\n"


from core.services.discord_direct_message import (
    _validate_send_path, _normaliser_stier, _open_dm_and_send,
    send_dm_to_owner, send_dm_to_user,
)


def send_discord_file(
    channel_id: int,
    text: str,
    file_path: str | list[str],
    *,
    wait: bool = False,
    timeout: float = 15.0,
) -> dict:
    """Queue a file send to a Discord channel. Validates path(s) first.

    `file_path` er ÉN sti eller en LISTE af stier — Discord tillader op til 10
    vedhæftninger pr. besked, så tre billeder kan følge med samme besked i
    stedet for tre separate (målt 28/9-2026: Bjørn spurgte netop om det).

    `wait=True` venter til kø-forbrugeren har sendt, og returnerer Discord's
    svar i stedet for «queued». Uden den meldte `_open_dm_and_send` «sent» om
    en besked der kun var lagt i kø — et udfald vi ikke havde verificeret.
    """
    from core.services.discord_dm_authority import bound_session
    if bound_session():
        return {'status': 'error', 'reason': 'scoped-output-unavailable'}
    stier = _normaliser_stier(file_path)
    if not stier:
        return {"status": "error", "reason": "no-file-path"}
    if len(stier) > 10:
        return {
            "status": "error",
            "reason": f"for-mange-filer: {len(stier)} (Discord tillader 10 pr. besked)",
        }
    if _is_gateway_owner():
        for p in stier:
            ok, err = _validate_send_path(p)
            if not ok:
                return {"status": "error", "reason": err}
        item: dict[str, Any] = {
            "channel_id": channel_id,
            "text": text,
            "file_paths": stier,
        }
        if wait:
            # Ack: kø-forbrugeren sætter eventet når `channel.send` er vendt
            # tilbage (eller fejlet). Uden den kunne værktøjet melde «sendt»
            # om noget der stadig lå i køen — eller blev droppet i stilhed.
            ack = threading.Event()
            svar: dict[str, Any] = {}
            item["ack"] = ack
            item["svar"] = svar
            _outbound_queue.put_nowait(item)
            if ack.wait(timeout):
                return svar
            return {
                "status": "error",
                "reason": f"send-timeout: Discord svarede ikke inden for {timeout:.0f}s",
            }
        _outbound_queue.put_nowait(item)
        return {"status": "queued", "channel_id": channel_id, "file_paths": stier}
    return _dispatch_to_runtime(
        "send_file",
        {"channel_id": int(channel_id), "text": str(text), "file_paths": stier},
    )


from core.services.discord_sessions import _get_or_create_discord_session


from core.services.discord_text import (
    _FENCE_LINE_RE, _THEMATIC_BREAK_RE, _ATX_DEEP_RE, _DISCORD_RULE,
    _is_table_row, _is_table_separator, _wrap_tables_for_discord,
    _downgrade_unsupported_for_discord, _split_message, _extract_text_deltas,
    _tail_window, _strip_fenced, _stabilize_stream_preview,
)


from core.services.discord_output_transport import (
    _typing_loop, _stream_run_to_discord, _sweep_stale_streams,
    _apply_edit_intent, _finalize_stream_or_send, _send_outbound_loop,
)


async def _run_client(config: dict) -> None:
    """Main coroutine: set up discord client and run until stopped."""
    import discord

    try:
        from core.services.discord_dm_attachments import recover
        if not await asyncio.to_thread(recover):
            logger.warning('discord DM attachment recovery incomplete')
    except Exception:
        logger.warning('discord DM attachment recovery unavailable')

    global _client

    intents = discord.Intents.all()

    _client = discord.Client(intents=intents)
    bot_token = config["bot_token"]
    guild_id = int(config["guild_id"])
    allowed_channel_ids = {int(c) for c in config.get("allowed_channel_ids", [])}
    owner_discord_id = str(config["owner_discord_id"])

    @_client.event
    async def on_ready() -> None:
        _status["connected"] = True
        _status["connect_error"] = None
        guild = _client.get_guild(guild_id)
        _status["guild_name"] = guild.name if guild else str(guild_id)
        _persist_status()
        logger.info(
            "discord_gateway: connected as %s to guild %s",
            _client.user,
            _status["guild_name"],
        )
        from core.eventbus.bus import event_bus
        event_bus.publish("discord.connected", {
            "guild_id": str(guild_id),
            "guild_name": _status["guild_name"],
        })

    @_client.event
    async def on_message(message: Any) -> None:
        try:
            from core.eventbus.bus import event_bus as _ebus
            _ebus.publish("discord.message_any", {
                "author": str(getattr(message.author, "id", "?")),
                "channel": str(getattr(message.channel, "id", "?")),
            })
        except Exception:
            pass
        try:
            import discord as _discord
            # Ignore our own messages
            if message.author == _client.user:
                return
            # Deduplicate by Discord message ID (guards against reconnect re-delivery)
            msg_id = str(getattr(message, "id", "") or "")
            if msg_id:
                with _seen_message_ids_lock:
                    if msg_id in _seen_message_ids:
                        logger.info("discord on_message: skipping duplicate message_id=%s", msg_id)
                        return
                    _seen_message_ids.add(msg_id)
                    # Trim set to avoid unbounded growth
                    if len(_seen_message_ids) > _SEEN_MESSAGE_IDS_MAX:
                        _seen_message_ids.discard(next(iter(_seen_message_ids)))
            # Determine channel type
            is_dm = isinstance(message.channel, _discord.DMChannel)
            ch_id = getattr(message.channel, "id", "?")
            guild_id_actual = getattr(getattr(message, "guild", None), "id", None)
            content_raw = message.content or ""
            # Diagnostic event — shows every check value
            try:
                from core.eventbus.bus import event_bus as _ebus2
                _ebus2.publish("discord.debug_check", {
                    "author": str(getattr(message.author, "id", "?")),
                    "is_dm": is_dm,
                    "guild_actual": str(guild_id_actual),
                    "guild_expected": str(guild_id),
                    "channel": str(ch_id),
                    "channel_allowed": str(ch_id in allowed_channel_ids) if not is_dm else "n/a",
                    "owner_match": str(message.author.id) == owner_discord_id,
                    "content_len": len(content_raw),
                    "owner_discord_id": owner_discord_id,
                })
            except Exception:
                pass
            # For guild messages: only respond in allowed channels
            if not is_dm:
                if message.guild is None or message.guild.id != guild_id:
                    return
                if message.channel.id not in allowed_channel_ids:
                    return
                # Don't barge in when the user is talking to a different bot.
                # If the message @-mentions another bot AND not us, the human
                # is addressing them — stay out. Mentioning no bots OR us
                # explicitly OR a mix that includes us → we participate.
                try:
                    mentioned = list(message.mentions or [])
                    other_bots_mentioned = [
                        u for u in mentioned
                        if getattr(u, "bot", False) and u.id != _client.user.id
                    ]
                    we_are_mentioned = _client.user in mentioned
                    if other_bots_mentioned and not we_are_mentioned:
                        logger.info(
                            "discord on_message: skipping — another bot mentioned (%s) not us",
                            ",".join(str(u) for u in other_bots_mentioned),
                        )
                        return
                except Exception:
                    pass
            # User resolution — lookup in users.json (multi-user support).
            # Owner via owner_discord_id is always allowed. Other registered
            # users (role=member) are allowed in DM. Unknown users: accepted
            # only in public channels (routed to shared 'public' workspace),
            # never in DM.
            author_id_str = str(message.author.id)
            is_owner_id_match = author_id_str == owner_discord_id

            try:
                from core.identity.users import find_user_by_discord_id
                registered_user = find_user_by_discord_id(author_id_str)
            except Exception:
                registered_user = None

            # DM policy: owner + any registered member allowed; unknown rejected
            if is_dm and not is_owner_id_match and registered_user is None:
                return

            scoped_dm = None
            from core.services.attachment_authorization import pilot_enabled as _attachment_pilot_enabled
            from core.services.discord_dm_authority import pilot_enabled as _discord_dm_pilot_enabled
            if is_dm and _attachment_pilot_enabled() and _discord_dm_pilot_enabled():
                try:
                    from core.services.discord_dm_authority import reserve_dm_session
                    recipient = getattr(message.channel, 'recipient', None)
                    if str(getattr(recipient, 'id', '')) != author_id_str:
                        raise ValueError('DM recipient does not match sender')
                    if message.attachments:
                        # Ingestion needs an ownership fence at the eventual DB
                        # write, after the potentially slow remote download.
                        send_discord_message(message.channel.id, 'Vedhæftninger kan endnu ikke bruges sikkert i denne samtale.')
                        return
                    scoped_dm = reserve_dm_session(bot_id=str(_client.user.id), channel_id=str(message.channel.id), author_id=author_id_str)
                except Exception:
                    logger.warning('discord on_message: DM identity cannot be verified')
                    send_discord_message(message.channel.id, 'Denne samtale kan ikke verificeres sikkert.')
                    return

            is_owner = (scoped_dm.role == 'owner') if scoped_dm else (is_owner_id_match or (
                registered_user is not None and registered_user.role == "owner"
            ))

            # Rate limit non-owner users
            if not is_owner:
                now = time.monotonic()
                last = _user_last_response.get(message.author.id, 0.0)
                if now - last < _RATE_LIMIT_SECONDS:
                    return
                _user_last_response[message.author.id] = now

            # Extract file attachments and build content prefix
            attachment_prefix = ""
            try:
                if message.attachments:
                    _att_session = scoped_dm.session_id if scoped_dm else _get_or_create_discord_session(
                        message.channel.id, is_dm, owner_discord_id, author_id=author_id_str,
                    )
                    attachment_prefix = _build_attachment_prefix(
                        list(message.attachments), session_id=_att_session
                    )
            except Exception as _att_exc:
                logger.warning("discord on_message: attachment handling failed: %s", _att_exc)

            content = (attachment_prefix + content_raw).strip()
            if not content:
                try:
                    from core.eventbus.bus import event_bus as _ebus3
                    _ebus3.publish("discord.debug_empty_content", {
                        "author": str(getattr(message.author, "id", "?")),
                        "channel": str(ch_id),
                        "is_dm": is_dm,
                    })
                except Exception:
                    pass
                return

            channel_id = message.channel.id
            logger.info("discord on_message: handling message from %s (owner=%s) in channel %s", message.author.id, is_owner, channel_id)
            session_id = scoped_dm.session_id if scoped_dm else _get_or_create_discord_session(
                channel_id, is_dm, owner_discord_id, author_id=author_id_str,
            )

            # Register this session so the eventbus listener knows to route responses here
            with _discord_sessions_lock:
                _discord_sessions[session_id] = channel_id

            # Owner-override (§6.3): `!override <kode>` / `!revoke-override`.
            # Verificeres mod owners TOTP-seed; aktiverer owner-kontrol for DENNE
            # session uden normal beskedhåndtering. Thin wire — logikken er ren i
            # override_command. Best-effort: fejl må aldrig spærre normal chat.
            try:
                from core.services.override_command import handle_override_command
                from core.identity.users import get_owner, get_totp_seed
                _owner = get_owner()
                _seed = get_totp_seed(discord_id=_owner.discord_id) if _owner else ""
                _ov = handle_override_command(content_raw, session_id=session_id, owner_seed=_seed)
                if _ov is not None:
                    send_discord_message(channel_id, str(_ov.get("reply") or ""))
                    return
            except Exception:
                logger.exception("discord on_message: override-handler fejlede")

            # Resolve workspace + display BEFORE persisting so the inbound
            # user message gets stamped with the correct user_id and workspace
            # (otherwise the worker thread sets context too late, the row gets
            # empty user_id, and the model can't tell speakers apart).
            # Rolle bindes EKSPLICIT (sikkerhed): uden dette var alle discord-
            # brugere unbound→owner. Owner→owner; registreret bruger→sin rolle;
            # ukendt (offentlig kanal)→guest (mest restriktiv). Override kan
            # elevere en member-session via effective_role (§6.0).
            if is_owner_id_match:
                user_role = "owner"
            elif registered_user is not None:
                user_role = str(getattr(registered_user, "role", "member") or "member").lower()
            else:
                user_role = "guest"

            if registered_user is not None:
                workspace_name = registered_user.workspace
                user_display = registered_user.name
            elif is_owner_id_match:
                # Owner is not in users.json (unlikely but defensive). Look up
                # the owner record to get the correct workspace; fall back to
                # "bjorn" rather than "default" so we never recreate the old
                # workspaces/default/ directory.
                try:
                    from core.identity.users import get_owner
                    _owner = get_owner()
                    workspace_name = _owner.workspace if _owner else "bjorn"
                    user_display = _owner.name if _owner else "Bjørn"
                except Exception:
                    workspace_name = "bjorn"
                    user_display = "Bjørn"
            else:
                workspace_name = "public"
                user_display = str(getattr(message.author, "name", author_id_str))

            if scoped_dm:
                # The verified canonical snapshot, not the legacy owner ID or
                # an earlier registry lookup, determines effective scope.
                user_role = scoped_dm.role
                workspace_name = scoped_dm.workspace

            # Persist user message with explicit speaker identity
            if scoped_dm:
                from core.services.discord_dm_authority import validate as _validate_dm
                if not _validate_dm(scoped_dm):
                    send_discord_message(channel_id, 'Denne samtale kan ikke verificeres sikkert.')
                    return
            from core.services.chat_sessions import append_chat_message
            _user_msg = append_chat_message(
                session_id=session_id,
                role="user",
                content=content,
                user_id=author_id_str,
                workspace_name=workspace_name,
            )

            # Skip-reply (Bjørn 2026-12-09: svar kun når der er noget at
            # svare på): en ren kvittering starter INTET run. Beskeden er
            # allerede persisteret ovenfor, så historikken mister intet.
            # Beslutningen er deterministisk og fail-closed — ved tvivl
            # svares der. Kører FØR session-annonce, typing og run-start,
            # så en sprunget tur ikke efterlader en aktiv session uden run.
            # Override-gaten ovenfor kører først, så `!override` rammes aldrig.
            # V2 (del A): beslutningen kræver en medsendt kontekst — uden
            # den svares der altid. Konteksten samles her, EFTER at
            # brugerbeskeden er persisteret (se samle_svar_kontekst).
            # RETTET efter GPT's PR #29-review (P1): konteksten forankres
            # på den præcise persisterede message_id.
            _besked_id = str(_user_msg.get("id") or "")
            try:
                from core.services.reply_decision import decide_reply, samle_svar_kontekst
                _beslutning = decide_reply(
                    content, has_attachments=bool(message.attachments),
                    context=lambda: samle_svar_kontekst(session_id, message_id=_besked_id),
                )
            except Exception:
                _beslutning = None
            if _beslutning is not None and not _beslutning.reply:
                _reaktion = str(_beslutning.reaction or "")
                # Reaktionen er GARANTIEN, ikke pynten (Bjørn 10/12-2026):
                # tier jeg uden at der landede et spor, kan brugeren ikke se
                # forskel på «Jarvis valgte stilhed» og «Jarvis var der
                # ikke». Discord sætter derfor reaktionen NATIVT på beskeden
                # (message.add_reaction) — det kræver ingen Discord-id →
                # Jarvis user_id-mapping og rører ingen præference-række.
                # Den tidligere helt droppede reaktion var ikke et fravalg af
                # gestussen, men et fravær af den — og det er netop hullet.
                # Landede reaktionen ikke, svares der i stedet (samme regel
                # som API-stien, se spring_er_garanteret).
                _registreret = False
                if _reaktion:
                    try:
                        await message.add_reaction(_reaktion)
                        _registreret = True
                    except Exception:
                        logger.warning(
                            "discord on_message: reaktion kunne ikke sættes på beskeden",
                            exc_info=True,
                        )
                from core.services.reply_decision import spring_er_garanteret

                if spring_er_garanteret(
                    _reaktion, reaktioner_tillaadt=True, registreret=_registreret
                ):
                    logger.info(
                        "discord on_message: springer svar over (%s) session=%s",
                        _beslutning.reason, session_id,
                    )
                    return
                logger.warning(
                    "discord on_message: reaktion ikke landet — svarer i stedet "
                    "for at tie uden spor (reason=%s)",
                    _beslutning.reason,
                )

            # Spor B (16. jun): annoncér brugerbeskeden som channel.chat_message_appended,
            # så session_inbox ser Discord-sessionen som AKTIV (ellers springer daemon-
            # notifikationer køen over og afbryder midt i et run) + så de kognitive pollere
            # (theory_of_mind/metacognition/affect) ser Discord-brugerne. Echo-subscriber'en
            # springer den over (source != visible-run, role != assistant).
            _announce_user_message_appended(session_id, _user_msg)

            # Publish received event
            from core.eventbus.bus import event_bus
            event_bus.publish("discord.message_received", {
                "channel_id": str(channel_id),
                "user_id": str(message.author.id),
                "is_owner": is_owner,
                "is_dm": is_dm,
            })

            # Start typing indicator
            with _typing_lock:
                _typing_channels.add(channel_id)
            asyncio.ensure_future(_typing_loop(channel_id))

            # workspace_name + user_display already resolved above before persist

            # Trigger autonomous run with workspace context bound
            from core.services import discord_scoped_output as _scoped_output
            _output_ticket = _scoped_output.begin(scoped_dm) if scoped_dm else None

            def _run_in_context(
                _content: str, _session_id: str, _user_id: str,
                _workspace: str, _display: str, _role: str, _dm: Any,
            ) -> None:
                from core.identity.workspace_context import set_context, reset_context
                from core.services.visible_runs import start_autonomous_run
                token = set_context(
                    workspace_name=_workspace,
                    user_id=_user_id,
                    user_display_name=_display,
                    role=_role,
                    session_id=_session_id,  # → effective_role kan slå override op
                )
                _dm_token = None
                try:
                    if _dm:
                        from core.services import discord_dm_authority as _dm_authority
                        from core.services.attachment_authorization import current_verified_principal
                        _dm_token = _dm_authority.bind(_dm)
                        if current_verified_principal() != _dm.principal:
                            return
                        def _on_started(*, visible_run_id: str, session_id: str) -> None:
                            if session_id != _session_id or not _scoped_output.start(_output_ticket, visible_run_id):
                                return
                        start_autonomous_run(_content, session_id=_session_id, follow=True, force_user_id=_dm.principal, started_callback=_on_started)
                    else:
                        start_autonomous_run(_content, session_id=_session_id, follow=True)
                finally:
                    if _dm_token is not None:
                        _dm_authority.reset(_dm_token)
                    reset_context(token)

            # Nulstil follow-buffer FØR tråden og streameren startes.
            # Uden dette kan streameren nå at læse gamle frames fra den
            # forrige run — Bjørn 26/9: "forrige besked vises under streamen
            # og opdateres til nyt svar efter få sekunder". Race mellem
            # thread-start (begin_follow inde i tråden) og streamerens
            # første snapshot_from(idx=0).
            try:
                from core.services.run_follow import begin_follow
                if not scoped_dm:
                    begin_follow(session_id, "")
            except Exception:
                logger.debug("discord on_message: begin_follow pre-flush failed", exc_info=True)
            threading.Thread(
                target=_run_in_context,
                args=(content, session_id, author_id_str, workspace_name, user_display, user_role, scoped_dm),
                daemon=True,
                name=f"discord-run-{session_id[-8:]}",
            ).start()
            # Streaming (message-edit): follow=True tee'er runnets v2-frames til
            # run_follow-bufferen; streameren sender beskeden ved første tekst og
            # redigerer den mens svaret vokser — i stedet for tre prikker og
            # ingenting.
            try:
                if not scoped_dm:
                    asyncio.ensure_future(_stream_run_to_discord(channel_id, session_id))
            except Exception:
                logger.debug("discord on_message: stream start failed", exc_info=True)
            logger.info(
                "discord on_message: run started session=%s user=%s workspace=%s",
                session_id, user_display, workspace_name,
            )
        except Exception as exc:
            logger.error("discord on_message: unhandled error: %s", exc, exc_info=True)
            try:
                import traceback
                from core.eventbus.bus import event_bus as _ebus_err
                _ebus_err.publish("discord.error", {
                    "error": str(exc),
                    "traceback": traceback.format_exc()[-500:],
                })
            except Exception:
                pass

    # Run outbound loop alongside the client. HOLD en stærk modul-reference (6. jul): uden
    # den kan Python GC'e den ventende task → "Task was destroyed but it is pending" (fyrede
    # 20×/dag). Cancel en evt. tidligere loop (reconnect kalder _run_client igen) så vi ikke
    # ophober forældreløse outbound-loops.
    global _outbound_task
    if _outbound_task is not None and not _outbound_task.done():
        _outbound_task.cancel()
    _outbound_task = asyncio.ensure_future(_send_outbound_loop())
    try:
        await _client.start(bot_token)
    except Exception as exc:
        _status["connected"] = False
        _status["connect_error"] = str(exc)
        _persist_status()
        logger.error("discord_gateway: client error: %s", exc)


def _discord_thread_func(config: dict) -> None:
    """Entry point for the daemon thread."""
    global _loop, _thread_running
    _loop = asyncio.new_event_loop()
    asyncio.set_event_loop(_loop)
    _thread_running = True
    try:
        _loop.run_until_complete(_run_client(config))
    except Exception as exc:
        logger.error("discord_gateway: thread error: %s", exc)
    finally:
        _thread_running = False
        _status["connected"] = False
        _persist_status()
        _loop.close()
        _loop = None


def _announce_user_message_appended(session_id: str, message: dict) -> None:
    """Udsend channel.chat_message_appended for en Discord-brugerbesked (Spor B).

    session_inbox.is_session_active() + de kognitive pollere (theory_of_mind/
    metacognition/affect_modulation) læser denne event fra events-tabellen. Discord
    udsendte den aldrig for brugerbeskeder → sessionen så inaktiv ud → daemon-
    notifikationer sprang køen over og afbrød midt i runs. Samme form som visible_runs;
    source="discord-gateway" + role="user" gør at den udgående echo-subscriber
    (kræver source=visible-run, role=assistant) springer den over. Fail-soft."""
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish("channel.chat_message_appended", {
            "session_id": session_id,
            "message": message,
            "source": "discord-gateway",
        })
    except Exception:
        pass


def _eventbus_subscriber_loop() -> None:
    """Background thread: watch eventbus for assistant responses in Discord sessions.

    Buffers the latest assistant message per session and only delivers it when
    the run is fully complete (memory.visible_run_postprocess_completed). This
    prevents intermediate agentic-loop messages (between tool calls) from being
    sent as separate Discord messages.
    """
    from core.eventbus.bus import event_bus
    sub = event_bus.subscribe()
    # Separate run IDs prevent an older completion flushing a newer result.
    _pending: dict[tuple[str, str], tuple[int, str, Any]] = {}
    try:
        while _sub_running:
            try:
                item = sub.get(timeout=1.0)
            except queue.Empty:
                continue
            if item is None:
                break
            if not isinstance(item, dict):
                continue
            kind = item.get("kind", "")
            payload = item.get("payload") or {}

            # Buffer latest assistant message from visible runs
            if kind == "channel.chat_message_appended":
                session_id = str(payload.get("session_id") or "")
                with _discord_sessions_lock:
                    channel_id = _discord_sessions.get(session_id)
                if channel_id is None:
                    continue
                from core.services import discord_scoped_output
                run_id = str(payload.get('run_id') or '')
                scoped = None
                if discord_scoped_output.is_scoped_session(session_id):
                    scoped = discord_scoped_output.current(session_id, run_id)
                    if scoped is None or str(channel_id) != scoped.dm.channel_id or not discord_scoped_output.valid(scoped):
                        continue
                source = str(payload.get("source") or "")
                if scoped and source != 'visible-run':
                    continue
                if source and source != "visible-run":
                    continue
                if scoped is not None:
                    # Completion itself triggers the neutral terminal; do not
                    # buffer unclassified content or stale superseded runs.
                    continue
                msg = payload.get("message") or {}
                if str(msg.get("role") or "") != "assistant":
                    continue
                content = str(msg.get("content") or "").strip()
                if content:
                    logger.info("discord_sub: buffering reply session=%s channel=%s len=%d", session_id[:12], channel_id, len(content))
                    _pending[(session_id, run_id if scoped else '')] = (channel_id, content, scoped)

            # Flush buffer when run is fully complete (before memory postprocess)
            elif kind in (
                "runtime.autonomous_run_completed",
                "runtime.autonomous_run_interrupted",
                "runtime.autonomous_run_failed",
                "memory.visible_run_postprocess_completed",
            ):
                session_id = str(payload.get("session_id") or "")
                from core.services import discord_scoped_output
                run_id = str(payload.get('run_id') or '')
                scoped_session = discord_scoped_output.is_scoped_session(session_id)
                if kind == 'runtime.autonomous_run_failed' and not scoped_session:
                    continue
                pending = _pending.pop((session_id, run_id if scoped_session else ''), None)
                if scoped_session:
                    ticket = discord_scoped_output.current(session_id, run_id)
                    if ticket is None or not discord_scoped_output.valid(ticket):
                        continue
                    with _discord_sessions_lock:
                        channel_id = _discord_sessions.get(session_id)
                    if str(channel_id or '') != ticket.dm.channel_id or not discord_scoped_output.claim_terminal(ticket):
                        continue
                    _finalize_stream_or_send(session_id, int(channel_id), discord_scoped_output.UNAVAILABLE, ticket)
                    continue
                if pending:
                    channel_id, content, scoped = pending
                    _finalize_stream_or_send(session_id, int(channel_id), content, scoped)
                else:
                    logger.debug("discord_sub: %s sid=%s — no pending", kind.split(".")[-1], session_id[:12])

            # 13/10-2026 (Jarvis): run-closure-gatens to beskeder er FLYTTET ud
            # af Discord og ind i indbakken. Bjørn: «run-closure-gate skal ikk
            # sende til min discord. Den bør lande i din inbox i dine og mine
            # sessioner.»
            #
            # Grenene her sendte `runtime.run_ended_silent` og
            # `runtime.run_left_unstaged_changes` til en Discord-kanal — og
            # `_resolve_channel_for_session` faldt tilbage til owner-DM'en, så
            # selv et nat-run uden Discord-session endte i hans DM. Gaten
            # registrerer dem nu selv i indbakken (`run_closure_gate.
            # _registrer_i_indbakken`), hvor de står i både autonome kørsler og
            # hans egne samtaler uden en kanal-binding. Eventerne publiceres
            # stadig — de er telemetri; kun leveringen er flyttet.

    finally:
        logger.warning("discord_sub: subscriber loop exited")
        event_bus.unsubscribe(sub)


def _resolve_channel_for_session(session_id: str) -> str | None:
    """Look up the Discord channel that originated a given session.

    The in-flight registry tracks which channel a session was bound to.
    Falls back to the owner-DM channel if specific lookup fails — that
    matches the existing send_discord_dm tool's behaviour (everything
    routes to Bjørn anyway, see MEMORY.md "Discord DM — known limits").
    """
    try:
        from core.runtime.db import connect
        with connect() as conn:
            row = conn.execute(
                "SELECT channel_id FROM chat_sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        if row and row[0]:
            return str(row[0])
    except Exception:
        pass
    # Fallback til ejer-DM'en. `chat_sessions` har ingen `channel_id`-kolonne
    # (målt 27/11-2026), så DB-grenen ovenfor rammer altid undtagelsen — denne
    # linje er i praksis den eneste vej igennem.
    return str(OWNER_DM_CHANNEL_ID)


def start_discord_gateway() -> None:
    """Start gateway if config exists. Safe to call unconditionally."""
    global _thread, _sub_thread, _sub_running, _hb_thread, _hb_running

    from core.services.discord_config import load_discord_config
    config = load_discord_config()
    if not config or not config.get("enabled", True):
        logger.info("discord_gateway: not configured, skipping")
        return

    if (_thread and _thread.is_alive()) or (_sub_thread and _sub_thread.is_alive()):
        logger.info("discord_gateway: already running")
        return

    # Start eventbus subscriber thread
    _sub_running = True
    _sub_thread = threading.Thread(
        target=_eventbus_subscriber_loop,
        daemon=True,
        name="discord-sub",
    )
    _sub_thread.start()

    # Start discord client thread
    _thread = threading.Thread(
        target=_discord_thread_func,
        args=(config,),
        daemon=True,
        name="discord-gateway",
    )
    _thread.start()

    # Start status heartbeat so other processes can see liveness
    _hb_running = True
    _hb_thread = threading.Thread(
        target=_status_heartbeat_loop,
        daemon=True,
        name="discord-status-hb",
    )
    _hb_thread.start()

    logger.info("discord_gateway: started")


def stop_discord_gateway() -> None:
    """Stop the gateway gracefully."""
    global _sub_running, _thread_running, _hb_running
    _sub_running = False
    _thread_running = False
    _hb_running = False
    if _loop and _client:
        try:
            asyncio.run_coroutine_threadsafe(_client.close(), _loop)
        except Exception:
            pass
    _status["connected"] = False
    _persist_status()
    logger.info("discord_gateway: stopped")
