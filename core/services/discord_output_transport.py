"""Discord outbound queue and streaming transport; gateway owns mutable state."""
from __future__ import annotations

import asyncio
import logging
import queue
import time
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger("uvicorn.error")

def _gateway():
    from core.services import discord_gateway
    return discord_gateway


async def _typing_loop(channel_id: int) -> None:
    """Keep showing 'typing...' indicator until the outbound message is sent."""
    tick = 0
    while True:
        with _gateway()._typing_lock:
            if channel_id not in _gateway()._typing_channels:
                break
        try:
            if _gateway()._client:
                await _gateway()._client.http.send_typing(channel_id)
                if tick == 0:
                    try:
                        from core.eventbus.bus import event_bus as _ebus_t
                        _ebus_t.publish("discord.typing_started", {"channel_id": str(channel_id)})
                    except Exception:
                        pass
        except Exception as e:
            try:
                from core.eventbus.bus import event_bus as _ebus_t
                _ebus_t.publish("discord.typing_error", {"channel_id": str(channel_id), "error": str(e)})
            except Exception:
                pass
        tick += 1
        await asyncio.sleep(8)


async def _stream_run_to_discord(channel_id: int, session_id: str, scoped: Any = None) -> None:
    """Send beskeden ved første tekst og redigér den mens runnet streamer.

    Ingen «…»-placeholder: indtil den første tekst lander bærer typing-
    indikatoren livstegnet. Live-teksten læses fra run_follow-bufferen (samme
    proces). Den ENDELIGE tekst ejes af _eventbus_subscriber_loop: streameren
    laver kun preview, så en halv formateret sluttekst aldrig står i kanalen.
    """
    if not _gateway()._client:
        return
    # Neither streaming frames nor their event names establish that the text
    # has been classified for this audience. Do not release scoped previews.
    if scoped is not None:
        return
    state: dict[str, Any] = {
        "message": None,
        "accumulated": "",
        "last_edit": 0.0,
        "last_edit_len": 0,
        "last_rendered": "",
        "finished": False,
        "stopped": False,
        "stopped_at": 0.0,
        "run_done": False,
        "channel_id": int(channel_id),
        "scoped": scoped,
    }
    with _gateway()._stream_lock:
        _gateway()._stream_state[session_id] = state
    try:
        from core.services.run_follow import snapshot_from

        channel = _gateway()._client.get_channel(channel_id)
        if channel is None:
            channel = await _gateway()._client.fetch_channel(channel_id)
        if channel is None:
            return
        idx = 0
        started = time.monotonic()
        while True:
            with _gateway()._stream_lock:
                if state["finished"]:
                    break
            frames, done, idx = snapshot_from(session_id, idx)
            chunk = _gateway()._extract_text_deltas(frames)
            if chunk:
                state["accumulated"] += chunk
            now = time.monotonic()
            acc = state["accumulated"]
            if acc:
                preview = _gateway()._wrap_tables_for_discord(_gateway()._tail_window(acc, _gateway()._STREAM_MAX_CHARS))
                preview = _gateway()._downgrade_unsupported_for_discord(preview)
                preview = _gateway()._stabilize_stream_preview(preview)
                if preview != state["last_rendered"]:
                    if state["message"] is None:
                        # Første rigtige tekst: send beskeden nu. Indtil da bar
                        # typing-indikatoren livstegnet — ingen «…»-besked.
                        try:
                            state["message"] = await channel.send(preview)
                            state["last_rendered"] = preview
                            state["last_edit"] = now
                            state["last_edit_len"] = len(acc)
                            with _gateway()._typing_lock:
                                _gateway()._typing_channels.discard(channel_id)
                        except Exception:
                            logger.debug("discord stream: first send failed", exc_info=True)
                    # Redigér kun når teksten er VOKSET meningsfuldt siden
                    # sidst. Hele beskeden gensendes ved hver edit, så mange
                    # små hop koster både rate-limit-budget og læserens
                    # tålmodighed — færre og større hop læses glattere.
                    elif (
                        (now - state["last_edit"]) >= _gateway()._STREAM_EDIT_INTERVAL_S
                        and (len(acc) - state["last_edit_len"]) >= _gateway()._STREAM_MIN_GROWTH_CHARS
                    ):
                        try:
                            await state["message"].edit(content=preview)
                            state["last_rendered"] = preview
                            state["last_edit"] = now
                            state["last_edit_len"] = len(acc)
                        except Exception:
                            logger.debug("discord stream: edit failed (rate-limit?)", exc_info=True)
            if done or (now - started) > _gateway()._STREAM_MAX_S:
                # done = runnet er afsluttet → finalize-kaldet er lige på vej.
                state["run_done"] = bool(done)
                break
            await asyncio.sleep(_gateway()._STREAM_POLL_S)
    except Exception:
        logger.debug("discord stream: preview aborted", exc_info=True)
    finally:
        state["stopped"] = True
        state["stopped_at"] = time.monotonic()
        # Ryd kun når ingen kan tage over. `finished` = finalize har overtaget.
        # `run_done` = end_follow skete FØR completed-eventet (visible_runs
        # kalder end_follow først), så finalize kommer lige efter — lod vi
        # staten ryge her, ville finalize sende svaret som en DUBLET i stedet
        # for at redigere beskeden. Efterladte states ryges af _sweep.
        if not state["finished"] and not state["run_done"]:
            with _gateway()._stream_lock:
                if _gateway()._stream_state.get(session_id) is state:
                    _gateway()._stream_state.pop(session_id, None)


def _sweep_stale_streams() -> None:
    """Ryd streamer-states der blev efterladt uden et finalize-kald.

    Streameren lader sin state stå ved run-slut, så finalize kan redigere
    beskeden i stedet for at sende en dublet. Kommer finalize aldrig (run dør
    uden completed-event), rydder vi her. Kaldes fra _send_outbound_loop.
    """
    now = time.monotonic()
    with _gateway()._stream_lock:
        stale = [
            sid
            for sid, st in _gateway()._stream_state.items()
            if st.get("stopped") and (now - float(st.get("stopped_at") or now)) > _gateway()._STREAM_STATE_TTL_S
        ]
        for sid in stale:
            _gateway()._stream_state.pop(sid, None)


async def _apply_edit_intent(item: dict) -> None:
    """Redigér streamerens besked til den ENDELIGE tekst.

    Kaldes fra _send_outbound_loop (asyncio-loop'en). Ingen besked at redigere
    → fald tilbage til normal send, så et svar aldrig tabes.
    """
    session_id = str(item.get("edit_session") or "")
    channel_id = int(item.get("channel_id") or 0)
    text = str(item.get("text") or "")
    scoped = item.get("scoped")
    if scoped is not None:
        from core.services import discord_scoped_output
        if not discord_scoped_output.valid(scoped):
            return
        text = discord_scoped_output.UNAVAILABLE
    with _gateway()._stream_lock:
        st = _gateway()._stream_state.get(session_id)
        if scoped is not None and (not st or st.get('scoped') is not scoped):
            return
        _gateway()._stream_state.pop(session_id, None)
    msg = (st or {}).get("message")
    if msg is None:
        if text:
            if scoped is None:
                _gateway().send_discord_message(channel_id, text)
            else:
                _gateway()._outbound_queue.put_nowait({'channel_id': channel_id, 'text': text, 'scoped': scoped})
        return
    text = _gateway()._wrap_tables_for_discord(text)
    text = _gateway()._downgrade_unsupported_for_discord(text)
    with _gateway()._typing_lock:
        _gateway()._typing_channels.discard(channel_id)
    logger.info("discord_outbound: edit final channel=%s len=%d", channel_id, len(text))
    try:
        chunks = _gateway()._split_message(text, 1900)
        if scoped is not None and not discord_scoped_output.valid(scoped):
            return
        await msg.edit(content=chunks[0])
        for chunk in chunks[1:]:
            if scoped is not None and not discord_scoped_output.valid(scoped):
                return
            await msg.channel.send(chunk)
        _gateway()._status["message_count"] += 1
        _gateway()._status["last_message_at"] = datetime.now(UTC).isoformat()
        _gateway()._persist_status()
        from core.eventbus.bus import event_bus
        event_bus.publish("discord.message_sent", {
            "channel_id": str(channel_id),
            "length": len(text),
        })
    except Exception as exc:
        logger.warning("discord_gateway: edit failed channel=%s: %s", channel_id, exc)


def _finalize_stream_or_send(session_id: str, channel_id: int, content: str, scoped: Any = None) -> None:
    """Ved run-slut: redigér streamerens besked til den endelige tekst, eller
    send en ny besked hvis streameren aldrig fik tekst at vise.

    Kaldes fra _eventbus_subscriber_loop (egen tråd). Streameren stoppes først
    (finished + vent på stopped), så et sent første-send eller en sen edit ikke
    kan dublere eller overskrive slutteksten.
    """
    if scoped is not None:
        from core.services import discord_scoped_output
        if not discord_scoped_output.valid(scoped):
            return
        content = discord_scoped_output.UNAVAILABLE
    with _gateway()._stream_lock:
        st = _gateway()._stream_state.get(session_id)
        if scoped is not None and st and st.get('scoped') is not scoped:
            st = None
    if st is not None:
        st["finished"] = True
        deadline = time.monotonic() + 3.0
        while not st.get("stopped") and time.monotonic() < deadline:
            time.sleep(0.05)
        if st.get("message") is not None:
            logger.info("discord_sub: finalizing stream channel=%s len=%d", channel_id, len(content))
            _gateway()._outbound_queue.put_nowait({
                "edit_session": session_id,
                "channel_id": int(channel_id),
                "text": content,
                **({'scoped': scoped} if scoped is not None else {}),
            })
            return
        # Streameren fik aldrig tekst at vise (kort run / fejl) → normal send.
        with _gateway()._stream_lock:
            if _gateway()._stream_state.get(session_id) is st:
                _gateway()._stream_state.pop(session_id, None)
        logger.info("discord_sub: streamer had no text — flushing channel=%s len=%d", channel_id, len(content))
        if scoped is None:
            _gateway().send_discord_message(channel_id, content)
        else:
            _gateway()._outbound_queue.put_nowait({'channel_id': channel_id, 'text': content, 'scoped': scoped})
        return
    if scoped is None:
        with _gateway()._stream_lock:
            _gateway()._stream_state.pop(session_id, None)
    logger.info("discord_sub: flushing to channel=%s len=%d", channel_id, len(content))
    if scoped is None:
        _gateway().send_discord_message(channel_id, content)
    else:
        _gateway()._outbound_queue.put_nowait({'channel_id': channel_id, 'text': content, 'scoped': scoped})


async def _send_outbound_loop() -> None:
    """Asyncio coroutine that drains the outbound queue and sends to Discord."""
    while _gateway()._thread_running:
        try:
            item = _gateway()._outbound_queue.get_nowait()
        except queue.Empty:
            _gateway()._sweep_stale_streams()
            await asyncio.sleep(0.2)
            continue

        # Support both old tuple format (channel_id, text) and new dict format
        if isinstance(item, tuple):
            channel_id, text = item
            stier: list[str] = []
            ack = None
            svar = None
        else:
            channel_id = item["channel_id"]
            text = item.get("text", "")
            # file_paths (liste, ny form) eller file_path (streng, ældre
            # kø-element). Begge bæres, så en besked der blev lagt i køen før
            # denne ændring ikke taber sin vedhæftning undervejs.
            stier = item.get("file_paths") or _gateway()._normaliser_stier(item.get("file_path"))
            ack = item.get("ack")
            svar = item.get("svar")

        scoped = None if isinstance(item, tuple) else item.get('scoped')
        if scoped is not None:
            from core.services import discord_scoped_output
            if stier or not discord_scoped_output.valid(scoped) or str(channel_id) != scoped.dm.channel_id:
                continue
            text = discord_scoped_output.UNAVAILABLE

        # Typing-intent: tænd «skriver…» uden at sende en besked. Bruges ved
        # run-start i stedet for de gamle tekst-linjer, der fyldte kanalen.
        # Lægges i køen frem for at kalde _typing_loop direkte, fordi kaldet
        # kommer fra en anden tråd end gatewayens event-loop.
        if not isinstance(item, tuple) and item.get("typing"):
            with _gateway()._typing_lock:
                if channel_id not in _gateway()._typing_channels:
                    _gateway()._typing_channels.add(channel_id)
                    asyncio.ensure_future(_gateway()._typing_loop(channel_id))
            continue

        # Edit-intent: streameren har sendt beskeden — redigér den til den
        # ENDELIGE tekst (ejet af _eventbus_subscriber_loop) i stedet for at
        # sende en ny besked.
        if not isinstance(item, tuple) and item.get("edit_session"):
            await _gateway()._apply_edit_intent(item)
            continue

        # Discord tegner ikke GFM-tabeller — pak dem i kode-fences. Kun
        # Discord; normalizeren og desk/webchat er urørt.
        if text:
            text = _gateway()._wrap_tables_for_discord(text)
            text = _gateway()._downgrade_unsupported_for_discord(text)

        # Stop typing indicator before sending
        with _gateway()._typing_lock:
            _gateway()._typing_channels.discard(channel_id)
        logger.info("discord_outbound: dequeued channel=%s len=%d files=%d", channel_id, len(text), len(stier))
        try:
            if _gateway()._client:
                channel = _gateway()._client.get_channel(channel_id)
                logger.info("discord_outbound: get_channel=%s", channel)
                if channel is None:
                    channel = await _gateway()._client.fetch_channel(channel_id)
                    logger.info("discord_outbound: fetch_channel=%s", channel)
                if stier:
                    import discord as _discord_lib
                    # Én besked, op til 10 filer — Discord's eget loft. Tre
                    # billeder følger med samme besked i stedet for tre.
                    filer = [_discord_lib.File(p) for p in stier]
                    if scoped is not None and not discord_scoped_output.valid(scoped):
                        continue
                    await channel.send(content=text or None, files=filer)
                else:
                    for chunk in _gateway()._split_message(text, 1900):
                        if scoped is not None and not discord_scoped_output.valid(scoped):
                            break
                        await channel.send(chunk)
                logger.info("discord_outbound: sent ok to channel=%s", channel_id)
                if svar is not None:
                    svar.update({
                        "status": "sent",
                        "channel_id": channel_id,
                        "files": len(stier),
                    })
                _gateway()._status["message_count"] += 1
                _gateway()._status["last_message_at"] = datetime.now(UTC).isoformat()
                _gateway()._persist_status()
                from core.eventbus.bus import event_bus
                event_bus.publish("discord.message_sent", {
                    "channel_id": str(channel_id),
                    "length": len(text),
                })
            else:
                logger.warning("discord_outbound: _client is None, dropping message")
                if svar is not None:
                    svar.update({"status": "error", "reason": "discord-not-connected"})
        except Exception as exc:
            logger.warning("discord_gateway: failed to send to channel %s: %s", channel_id, exc)
            if svar is not None:
                svar.update({"status": "error", "reason": f"send-failed: {exc}"})
        finally:
            # Ack SKAL sættes uanset vej. Ellers hænger et `wait=True`-kald til
            # dets timeout og melder fejl om en besked der faktisk kom af sted
            # — eller værre: en tavs drop bliver aldrig rapporteret.
            if ack is not None:
                ack.set()


