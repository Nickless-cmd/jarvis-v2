"""Direct-message delivery; gateway state remains owned by discord_gateway."""
from __future__ import annotations

import asyncio
import logging
import time

logger = logging.getLogger("uvicorn.error")

def _gateway():
    from core.services import discord_gateway
    return discord_gateway


def _validate_send_path(path: str) -> tuple[bool, str]:
    from core.services.attachment_service import validate_send_path
    return validate_send_path(path)


def _normaliser_stier(file_path: str | list[str] | tuple[str, ...] | None) -> list[str]:
    """Én sti eller en liste af stier → altid en liste. Tom liste = ingen fil.

    Findes fordi Discord tillader op til 10 vedhæftninger i ÉN besked, mens
    kaldestederne historisk bar én streng. Normaliseringen ligger ét sted, så
    `file_path` (streng) og `file_paths` (liste) kan leve side om side uden
    at hver indgang skal huske reglen.
    """
    if not file_path:
        return []
    if isinstance(file_path, (list, tuple)):
        return [str(p).strip() for p in file_path if str(p).strip()]
    return [str(file_path).strip()]


def _open_dm_and_send(
    recipient_discord_id: int,
    text: str,
    timeout: float,
    max_retries: int = 3,
    retry_delay: float = 5.0,
    file_path: str = "",
) -> dict[str, object]:
    """Open DM channel with a Discord user and queue a message. Gateway-process only.

    Retries up to `max_retries` times with `retry_delay` seconds between attempts.
    Transient Discord API errors (rate-limit, network blip, timeout) are retried;
    permanent errors (not-connected, unknown user) are NOT retried.
    """
    first_attempt_ts = time.monotonic()

    for attempt in range(1, max_retries + 1):
        # ── Connection check (not retried — if gateway is down, waiting won't help) ──
        if not _gateway()._status["connected"] or _gateway()._client is None or _gateway()._loop is None:
            if attempt == 1:
                return {"status": "error", "reason": "discord-not-connected"}
            # Subsequent attempts: gateway may have reconnected, so retry once
            time.sleep(retry_delay)
            continue

        # ── Remaining timeout for this attempt ──
        elapsed = time.monotonic() - first_attempt_ts
        remaining_timeout = max(timeout - elapsed, timeout / 2)

        async def _open() -> int:
            user = await _gateway()._client.fetch_user(recipient_discord_id)
            dm_channel = await user.create_dm()
            return dm_channel.id

        try:
            future = asyncio.run_coroutine_threadsafe(_open(), _gateway()._loop)
            channel_id = future.result(timeout=remaining_timeout)
            if file_path:
                # DM med fil(er): stierne valideres af send_discord_file —
                # samme graense som kanal-afsendelsen — og laegges i samme
                # outbound-koe. channel.send(files=...) virker paa en DM-kanal
                # praecis som paa en guild-kanal; mekanikken fandtes, det var
                # kun vejen hertil der manglede (maalt 27/9-2026).
                #
                # wait=True: vi venter til Discord HAR taget imod, saa «sent»
                # betyder leveret. Foer ventede vi ikke, og kaldet kunne melde
                # succes om en besked der aldrig naaede frem (maalt 28/9-2026).
                res = _gateway().send_discord_file(channel_id, text, file_path, wait=True)
                if res.get("status") != "sent":
                    return {
                        "status": "error",
                        "reason": f"file-send-rejected: {res.get('reason')}",
                    }
                logger.info(
                    "discord_gateway: DM med fil til %d sendt (channel=%d)",
                    recipient_discord_id, channel_id,
                )
                return {
                    "status": "sent",
                    "channel_id": channel_id,
                    "with_file": True,
                    "files": int(res.get("files") or len(_gateway()._normaliser_stier(file_path))),
                }
            _gateway().send_discord_message(channel_id, text)
            if attempt > 1:
                logger.info(
                    "discord_gateway: DM to %d succeeded on attempt %d",
                    recipient_discord_id, attempt,
                )
            return {"status": "sent", "channel_id": channel_id}
        except Exception as exc:
            reason = str(exc)
            # ── Distinguish permanent from transient errors ──
            exc_lower = reason.lower()
            is_transient = any(
                marker in exc_lower
                for marker in [
                    "timeout", "rate limit", "rate_limit",
                    "429", "500", "502", "503", "504",
                    "temporary", "try again", "connection",
                    "reset", "refused", "broken pipe",
                    "http exception", "gateway timeout",
                    "unknown error",
                ]
            )
            if not is_transient:
                # Permanent error: don't retry
                return {"status": "error", "reason": reason}

            if attempt < max_retries:
                delay = retry_delay * attempt  # linear backoff: 5s, 10s, 15s
                logger.warning(
                    "discord_gateway: DM to %d attempt %d/%d failed (%s) — retrying in %.0fs",
                    recipient_discord_id, attempt, max_retries, reason, delay,
                )
                time.sleep(delay)
            else:
                logger.error(
                    "discord_gateway: DM to %d failed after %d attempts: %s",
                    recipient_discord_id, max_retries, reason,
                )
                return {"status": "error", "reason": f"DM failed after {max_retries} attempts: {reason}"}

    return {"status": "error", "reason": "DM failed — unexpected retry exhaustion"}


def send_dm_to_owner(
    text: str,
    timeout: float = 10.0,
    file_path: str | list[str] = "",
) -> dict[str, object]:
    """Send a DM directly to the owner via owner_discord_id.

    ## Testmiljøet må ALDRIG nå hans telefon

    Bjørn fik to alarmer 12/9-2026 kl. 22:36 og 22:45: «⚠️ Self-repair failed:
    X — Action: control_daemon → test failure». Ingen af delene var ægte.
    `tests/test_self_repair_integration.py` opretter et mønster med `name="X"`,
    og fejl-stien kalder `_notify_owner_async` → hertil. Der stod ingen
    tilsvarende række i `self_repair_attempts` overhovedet; beskeden kom fra en
    testkørsel.

    Vagten sidder HER og ikke hos den enkelte kalder, fordi der er fem af dem
    (self_repair_engine, process_watcher, restart_self_tools,
    simple_tools_native, og gatewayen selv). En vagt pr. kalder ville skulle
    huskes hver gang der kommer en sjette. Denne skal huskes én gang.

    Samme markør som `central_timeseries` allerede bruger.
    """
    import os
    if "PYTEST_CURRENT_TEST" in os.environ:
        logger.info("discord: DM til ejeren DROPPET (testmiljø): %s", str(text)[:80])
        return {"status": "skipped", "reason": "pytest"}
    if not _gateway()._is_gateway_owner():
        return _gateway()._dispatch_to_runtime(
            "send_dm_to_owner",
            {
                "text": str(text),
                "timeout": float(timeout),
                # Altid en liste over ledningen — `str(file_path)` ville gøre
                # en liste til teksten "['a', 'b']" og tabe begge filer.
                "file_paths": _gateway()._normaliser_stier(file_path),
            },
        )
    from core.services.discord_config import load_discord_config
    cfg = load_discord_config()
    if not cfg:
        return {"status": "error", "reason": "discord-not-configured"}
    return _gateway()._open_dm_and_send(
        int(cfg["owner_discord_id"]), text, timeout, file_path=file_path,
    )


def send_dm_to_user(
    recipient_discord_id: str,
    text: str,
    timeout: float = 10.0,
    file_path: str | list[str] = "",
) -> dict[str, object]:
    """DM a known Discord user by ID.

    Recipient must be registered in users.json (privacy boundary — Jarvis
    must not be able to DM arbitrary Discord users he somehow learns the
    ID of). Returns {status:'sent', channel_id, recipient_name} on success.
    """
    if not _gateway()._is_gateway_owner():
        return _gateway()._dispatch_to_runtime(
            "send_dm_to_user",
            {
                "recipient_discord_id": str(recipient_discord_id),
                "text": str(text),
                "timeout": float(timeout),
                # Liste over ledningen — se send_dm_to_owner.
                "file_paths": _gateway()._normaliser_stier(file_path),
            },
        )

    from core.identity.users import load_users
    users = load_users()
    recipient = next(
        (u for u in users if str(u.discord_id) == str(recipient_discord_id)),
        None,
    )
    if recipient is None:
        return {
            "status": "error",
            "reason": (
                f"unknown-recipient: discord_id {recipient_discord_id} is not "
                f"in users.json — refusing to DM unknown user"
            ),
        }

    result = _gateway()._open_dm_and_send(
        int(recipient_discord_id), text, timeout, file_path=file_path,
    )
    if result.get("status") == "sent":
        result["recipient_name"] = recipient.name
    return result


