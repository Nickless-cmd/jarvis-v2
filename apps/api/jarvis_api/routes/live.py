from __future__ import annotations

import asyncio
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from core.eventbus.bus import event_bus

router = APIRouter()
logger = logging.getLogger("uvicorn.error")

# Ping interval keeps the websocket alive during quiet periods.
# Many browsers / reverse-proxies drop idle connections after 30-60 s.
_PING_INTERVAL_S = 25
_EVENT_POLL_INTERVAL_S = 0.5
_EVENT_BATCH_SIZE = 100
_SEND_QUEUE_MAX = 500


@router.websocket("/ws")
async def websocket_stream(ws: WebSocket) -> None:
    client = getattr(ws, "client", None)
    client_label = f"{getattr(client, 'host', 'unknown')}:{getattr(client, 'port', 'unknown')}"

    # ── LEGITIMATION (15/9-2026) ─────────────────────────────────────────
    # Her stod foer bare `await ws.accept()`. Middlewaren er registreret som
    # app.middleware("http"), saa WebSockets gaar uden om den helt, og denne
    # rute streamer HELE event-bussen — indre stemme, raesonnements-
    # konklusioner, private_brain. Maalt: en forbindelse uden token gav
    # straks rigtige interne events, og Caddy videresender alle stier paa det
    # offentligt naaelige api.srvlab.dk.
    #
    # Tokenet kommer ad subprotokollen og ikke som ?token=, fordi uvicorns
    # adgangslog skriver hele stien med query — hver forbindelse ville ellers
    # laegge et gyldigt token i journalen.
    from core.runtime import ws_auth

    token, bad_om_sub = ws_auth.token_fra_handshake(ws.headers)
    krav = ws_auth.verificer(token)
    if krav is None and ws_auth.kraeves_auth():
        logger.warning("ws afvist (ingen gyldig legitimation) client=%s", client_label)
        await ws.close(code=1008, reason="auth_required")
        return

    # Bekraeft KUN en protokol klienten selv bad om — ellers afviser browseren
    # forbindelsen.
    if bad_om_sub:
        await ws.accept(subprotocol=bad_om_sub)
    else:
        await ws.accept()
    # Rollen afgør indholdet (19/9-2026): ejeren får strømmen, alle andre kun
    # metadata fra ikke-private familier. Se ws_auth.til_klient.
    ejer = ws_auth.er_ejer(krav)
    items = sorted(event_bus.recent(limit=20), key=lambda x: x["id"])
    last_seen_id = 0
    logger.info(
        "mission-control websocket connected client=%s backlog=%s",
        client_label,
        len(items),
    )
    try:
        from core.services.connections import note_ws
        note_ws("connected", client_label)
    except Exception:
        pass

    # ── ÉN SENDER (30/11-2026) ───────────────────────────────────────────
    # Event-forwarder og keepalive kaldte begge ws.send_json() paa samme
    # socket uden faelles closed-state, og ingen task laeste fra socketen —
    # klientens close-frame blev foerst opdaget naar en send fejlede
    # (1.440 "Cannot call send once a close message has been sent" paa 6 t).
    # Nu: kun _sender() skriver til socketen (alle andre lægger i koeen),
    # _receive_loop() opdager disconnect, og last_seen_id foelger KUN det der
    # faktisk er sendt. Polling bruger sin egen cursor (fetch_id).
    send_queue: asyncio.Queue = asyncio.Queue(maxsize=_SEND_QUEUE_MAX)
    fetch_id = 0
    for item in items:
        fetch_id = max(fetch_id, item["id"])
        send_queue.put_nowait((ws_auth.til_klient(item, ejer=ejer), item["id"]))

    async def _sender() -> None:
        """Eneste coroutine der skriver til socketen."""
        nonlocal last_seen_id
        while True:
            payload, event_id = await send_queue.get()
            if payload is not None:
                await ws.send_json(payload)
            # Foerst efter vellykket send (eller bevidst filtreret event).
            if event_id is not None:
                last_seen_id = max(last_seen_id, event_id)
                if payload is not None:
                    logger.debug(
                        "mission-control websocket forwarded event client=%s event_id=%s",
                        client_label,
                        event_id,
                    )

    async def _receive_loop() -> None:
        """Laes fra socketen saa klientens close opdages med det samme."""
        while True:
            message = await ws.receive()
            if message.get("type") == "websocket.disconnect":
                raise WebSocketDisconnect(message.get("code", 1000))

    async def _forward_events() -> None:
        """Poll persisted events so delivery works across multiple API workers."""
        nonlocal fetch_id
        while True:
            batch = await asyncio.to_thread(
                event_bus.recent_since_id,
                fetch_id,
                limit=_EVENT_BATCH_SIZE,
            )
            if not batch:
                await asyncio.sleep(_EVENT_POLL_INTERVAL_S)
                continue
            for item in batch:
                if item["id"] <= fetch_id:
                    continue
                fetch_id = item["id"]
                await send_queue.put((ws_auth.til_klient(item, ejer=ejer), item["id"]))

    async def _keepalive_ping() -> None:
        """Queue periodic pings so idle connections are not dropped."""
        while True:
            await asyncio.sleep(_PING_INTERVAL_S)
            await send_queue.put(({"type": "ping"}, None))

    try:
        # Run event forwarding and keepalive in parallel.
        # When either task ends (disconnect / error), cancel the other.
        async with asyncio.TaskGroup() as tg:
            tg.create_task(_sender())
            tg.create_task(_receive_loop())
            tg.create_task(_forward_events())
            tg.create_task(_keepalive_ping())
    except* WebSocketDisconnect:
        logger.info(
            "mission-control websocket disconnected client=%s last_seen_id=%s",
            client_label,
            last_seen_id,
        )
        try:
            from core.services.connections import note_ws
            note_ws("disconnected", client_label)
        except Exception:
            pass
    except* Exception as eg:
        for exc in eg.exceptions:
            if not isinstance(exc, WebSocketDisconnect):
                logger.warning(
                    "mission-control websocket error client=%s error=%s",
                    client_label,
                    exc,
                )
                try:
                    from core.services.connections import note_connection_error
                    note_connection_error(client_label, f"{type(exc).__name__}: {exc}")
                except Exception:
                    pass
    finally:
        logger.info(
            "mission-control websocket cleanup client=%s last_seen_id=%s",
            client_label,
            last_seen_id,
        )
