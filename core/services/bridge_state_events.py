"""Verificerede tilstandsskift for desk-broen: channel.bridge_offline, _recovered og _online.

Kun registret selv udsender dem, og kun når det HAR SET en forbindelse forsvinde, vende tilbage eller blive forbundet.
Cacheudløb og læsefejl er ingen forbindelse og giver aldrig offline eller recovered. ``bridge_online`` betyder «set
forbundet», ikke «var væk»: den udsendes ved en forbindelse uden kendt historik i denne proces og er den eneste måde en ny
proces kan lukke en offline-episode den gamle proces efterlod åben. Uden en åben episode gør den intet.

Hver hændelse hører til ÉN forbindelse og bærer dens generation, så en forsinket oprydning fra en ældre generation kan
genkendes og aldrig lukker eller åbner den nyere.

Stabil identitet (Bjørn, efter Codex' review af 1b3e1ac16): emnet og generationen skal overleve en genstart.
 - Emnet er et uigennemsigtigt navn pr. (ejer, klient): sha256 af et PERSISTENT, privat salt pr. installation, så det
   afslører hverken ejer- eller klient-id i den delte visning og er det samme før og efter en genstart.
 - Generationen er ``boot * GENERATION_SPAN + registreringsnummer``. ``boot`` er en tæller i samme private fil, aldrig
   lavere end forrige boot + 1 og aldrig lavere end uret (så den både tåler et ur der er stillet tilbage og følger et der
   er foran). En ny proces' første registrering slår dermed altid den gamle proces' sidste.
 - Kan filen ikke læses eller skrives, bruges en proceslokal identitet med en advarsel: registret må aldrig gå ned af
   det, men emnet er så ikke stabilt, og det siges højt.

Publicering blokerer aldrig registret (Codex' review af 1b3e1ac16): ``publish_*`` lægger kun hændelsen i en afgrænset kø
uden at vente, og en enkelt arbejdstråd udsender dem i den RÆKKEFØLGE de blev lagt (registret lægger dem mens det holder sin
lås, så rækkefølgen er den registret afgjorde). Er køen fuld, tabes hændelsen med en advarsel: bridge-måling og -episoder er
observation, og en langsom bus må ikke gøre en registrering langsom.
"""
from __future__ import annotations

import hashlib
import logging
import queue
import re
import secrets
import threading
import time
from typing import Any

logger = logging.getLogger(__name__)

IDENTITY_KEY = "bridge_identity"
#: Plads til registreringsnumre pr. proces i en generation. 10^6 registreringer pr. proces rækker langt; det er under 2^53.
GENERATION_SPAN = 1_000_000
QUEUE_MAX = 256

_IDENTITY: dict[str, Any] | None = None
_identity_lock = threading.Lock()
_SALT_RE = re.compile(r"^[0-9a-f]{32}$")

_QUEUE: queue.Queue[tuple[str, dict[str, Any]]] = queue.Queue(maxsize=QUEUE_MAX)
_worker: threading.Thread | None = None
_worker_lock = threading.Lock()


# ── identitet ───────────────────────────────────────────────────────────────

def _identity() -> dict[str, Any]:
    global _IDENTITY
    if _IDENTITY is not None:
        return _IDENTITY
    with _identity_lock:
        if _IDENTITY is None:
            _IDENTITY = _load_or_create_identity()
        return _IDENTITY


def _load_or_create_identity() -> dict[str, Any]:
    """Læs saltet og boot-tælleren, hæv tælleren og gem — under en fil-lås, så to processer aldrig får samme boot."""
    from core.runtime import state_store

    try:
        with state_store.med_laas(IDENTITY_KEY):
            data = state_store.load_json_private_strict(IDENTITY_KEY, None)
            salt = data.get("salt") if isinstance(data, dict) else None
            previous = data.get("boot") if isinstance(data, dict) else None
            if not (isinstance(salt, str) and _SALT_RE.match(salt)):
                salt = secrets.token_hex(16)   # manglende eller ugyldigt: et nyt (emnet skifter kun den ene gang)
            prior = previous if isinstance(previous, int) and not isinstance(previous, bool) and previous >= 0 else 0
            boot = max(prior + 1, int(time.time()))
            state_store.save_json_private(IDENTITY_KEY, {"salt": salt, "boot": boot})
            return {"salt": salt, "boot": boot}
    except Exception as exc:  # ulæselig/uskrivbar state: registret går ikke ned, men emnet er ikke stabilt, og det siges
        logger.warning(
            "bridge_state_events: identiteten kunne ikke læses eller gemmes (%s); bruger en proceslokal identitet, "
            "så offline-emner kan ikke lukkes på tværs af en genstart", exc)
        return {"salt": secrets.token_hex(16), "boot": int(time.time())}


def subject_for(user_key: str, client_key: str) -> str:
    digest = hashlib.sha256(f"{_identity()['salt']}|{user_key}|{client_key}".encode("utf-8")).hexdigest()[:10]
    return f"bridge-{digest}"


def generation_base() -> int:
    """Denne proces' generations-grundtal. Kald det UDEN for registrets lås første gang: det kan røre disken."""
    return int(_identity()["boot"]) * GENERATION_SPAN


def generation_for(base: int, reg_seq: int) -> int:
    """Generationen for registreringsnummer ``reg_seq``. Klemmes, så den aldrig bølger ind i næste proces' tal."""
    return base + min(max(int(reg_seq), 0), GENERATION_SPAN - 1)


# ── hændelser ───────────────────────────────────────────────────────────────

def publish_offline(*, user_key: str, client_key: str, generation: int, reason: str) -> None:
    _submit("channel.bridge_offline", {
        "subject": subject_for(user_key, client_key), "generation": int(generation), "reason": str(reason),
    })


def publish_recovered(*, user_key: str, client_key: str, generation: int, previous_generation: int) -> None:
    _submit("channel.bridge_recovered", {
        "subject": subject_for(user_key, client_key), "generation": int(generation),
        "previous_generation": int(previous_generation),
    })


def publish_online(*, user_key: str, client_key: str, generation: int) -> None:
    _submit("channel.bridge_online", {"subject": subject_for(user_key, client_key), "generation": int(generation)})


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
