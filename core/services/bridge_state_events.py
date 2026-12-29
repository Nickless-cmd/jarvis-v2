"""Verificerede tilstandsskift for desk-broen: channel.bridge_offline og channel.bridge_recovered.

Kun registret selv udsender dem, og kun når det HAR SET en forbindelse forsvinde eller vende tilbage. Cacheudløb og
læsefejl er ingen forbindelse og giver aldrig offline eller recovered; en proces uden historik gætter ikke en
«recovered» ved første forbindelse.

Hver hændelse hører til ÉN forbindelse og bærer dens generation (registrets ``reg_seq``), så en forsinket oprydning fra
en ældre generation kan genkendes og aldrig lukker eller åbner den nyere. Emnet er et uigennemsigtigt navn pr.
(ejer, klient) med et tilfældigt salt pr. proces: det afslører hverken ejer-id eller klient-id i den delte visning, og
to ejere med samme klientnavn deler aldrig en episode. Prisen er at emnet skifter ved en genstart af processen.

Publicering blokerer aldrig registret (Codex' review af 1b3e1ac16): ``publish_*`` lægger kun hændelsen i en afgrænset kø
uden at vente, og en enkelt arbejdstråd udsender dem i den RÆKKEFØLGE de blev lagt (registret lægger dem mens det holder sin
lås, så rækkefølgen er den registret afgjorde). Er køen fuld, tabes hændelsen med en advarsel: bridge-måling og -episoder er
observation, og en langsom bus må ikke gøre en registrering langsom.
"""
from __future__ import annotations

import hashlib
import logging
import queue
import secrets
import threading
import time
from typing import Any

logger = logging.getLogger(__name__)

_NONCE = secrets.token_hex(8)  # pr. proces; se modulets docstring
QUEUE_MAX = 256

_QUEUE: queue.Queue[tuple[str, dict[str, Any]]] = queue.Queue(maxsize=QUEUE_MAX)
_worker: threading.Thread | None = None
_worker_lock = threading.Lock()


def subject_for(user_key: str, client_key: str) -> str:
    digest = hashlib.sha256(f"{_NONCE}|{user_key}|{client_key}".encode("utf-8")).hexdigest()[:10]
    return f"bridge-{digest}"


def publish_offline(*, user_key: str, client_key: str, generation: int, reason: str) -> None:
    _submit("channel.bridge_offline", {
        "subject": subject_for(user_key, client_key), "generation": int(generation), "reason": str(reason),
    })


def publish_recovered(*, user_key: str, client_key: str, generation: int, previous_generation: int) -> None:
    _submit("channel.bridge_recovered", {
        "subject": subject_for(user_key, client_key), "generation": int(generation),
        "previous_generation": int(previous_generation),
    })


def _submit(kind: str, payload: dict[str, Any]) -> None:
    """Læg hændelsen i køen UDEN at vente. Kaster aldrig: en fuld kø taber hændelsen og siger det."""
    try:
        _ensure_worker()
        _QUEUE.put_nowait((kind, payload))
    except queue.Full:
        logger.warning("bridge_state_events: køen er fuld, %s tabt", kind)
    except Exception as exc:  # observation må aldrig vælte registret
        logger.warning("bridge_state_events: kunne ikke lægge %s i køen (%s)", kind, exc)


def _ensure_worker() -> None:
    global _worker
    if _worker is not None and _worker.is_alive():
        return
    with _worker_lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_run, name="bridge-state-events", daemon=True)
            _worker.start()


def _run() -> None:
    while True:
        kind, payload = _QUEUE.get()
        try:
            _emit(kind, payload)
        except Exception as exc:  # _emit fanger selv; dette er det yderste værn så arbejdstråden aldrig dør
            logger.warning("bridge_state_events: udsendelse af %s fejlede (%s)", kind, exc)
        finally:
            _QUEUE.task_done()


def flush(timeout: float = 5.0) -> bool:
    """Vent til alt der er lagt i køen er udsendt (prøver og nedlukning). Sand hvis køen blev tom inden fristen."""
    deadline = time.monotonic() + timeout
    while _QUEUE.unfinished_tasks:
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.005)
    return True


def _emit(kind: str, payload: dict[str, Any]) -> None:
    """Læg hændelsen på bussen. Aldrig en fejl tilbage: tilstandsskift er observation, ikke kontrol."""
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish(kind, payload)
    except Exception as exc:  # bussen er nede: registret skal stadig kunne registrere og afregistrere
        logger.warning("bridge_state_events: kunne ikke udsende %s (%s)", kind, exc)
