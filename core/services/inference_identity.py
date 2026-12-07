"""Hvem lavede dette inferenskald, og hvorfor — båret gennem trådskift.

MÅLT 7/12-2026 (fase 2): ``costs.run_id`` er tom i 27.522 ``cheap``-rækker,
13.091 ``cheap-balanced`` og 650 ``daemon``. Den tidligere konklusion var
«kørselsløse kald». Målingen viste noget andet: ``run_autonomy_context`` er en
ContextVar, og en ContextVar arves IKKE af en ny tråd. Målt direkte:

    hovedtråd: 'visible-abc123'   barnetråd: ''

Identiteten blev altså ikke «aldrig etableret» — den gik tabt på vejen gennem
trådgrænsen. To ting følger af det, og de er grunden til dette modul:

1. En ContextVar er nok til at BÆRE identiteten i samme kontekst, men ikke til
   at OVERLEVE et trådskift. ``copy_context()`` skal med eksplicit.
2. Et manglende run-id er ikke det samme som «hører ikke til et run». Derfor
   har hvert kald sin EGEN identitet: ``attempt_id`` (intern, vi genererer den),
   ``producer`` (hvilken del af systemet) og ``purpose`` (hvorfor). Et
   selvstændigt daemon-kald får ikke et kunstigt run-id — det får sin egen
   identitet, som er sand.

``provider_request_id`` er en ANDEN ting end ``attempt_id`` og må ikke blandes
sammen. ``attempt_id`` er VORES: vi genererer den, den findes uanset om
provideren svarer. ``provider_request_id`` kommer fra providerens wire-svar og
er den eksterne sandhed — den kan vi kun FANGE, ikke opfinde. Et kald uden
provider-id er stadig fuldt sporet internt; vi ved blot ikke om provideren så
det som ét kald.

Rækkefølgen er derfor: ``attempt_id`` sættes FØR kaldet, ``provider_request_id``
skrives EFTER svaret. Ingen af dem er en gættet erstatning for den anden.
"""
from __future__ import annotations

import contextvars
import functools
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, TypeVar

_T = TypeVar("_T")

# Intern, vi ejer den. Genereres ved kaldets start.
_attempt_id: contextvars.ContextVar[str] = contextvars.ContextVar(
    "jarvis_inference_attempt_id", default="",
)
# Hvilken del af systemet der lavede kaldet: "visible_run", "routine_runner",
# "heartbeat", "daemon:brain", "cheap_balancer", ...
_producer: contextvars.ContextVar[str] = contextvars.ContextVar(
    "jarvis_inference_producer", default="",
)
# Hvorfor: "user_turn", "routine_execution", "consolidation", "titling", ...
_purpose: contextvars.ContextVar[str] = contextvars.ContextVar(
    "jarvis_inference_purpose", default="",
)
# Providerens eget id — ekstern sandhed, fanges efter svaret.
_provider_request_id: contextvars.ContextVar[str] = contextvars.ContextVar(
    "jarvis_inference_provider_request_id", default="",
)


def new_attempt_id() -> str:
    """En ny intern forsøgs-nøgle. Kollisionsfri uden at spørge nogen."""
    return f"att-{uuid.uuid4().hex}"


def current_identity() -> dict[str, str]:
    """Identiteten som den står i DENNE kontekst. Kaster aldrig.

    Tomme felter betyder «ikke sat her» — ikke «findes ikke». Det er hele
    pointen: en tom streng er ærlig, en opdigtet værdi er det ikke.
    """
    try:
        return {
            "attempt_id": _attempt_id.get(),
            "producer": _producer.get(),
            "purpose": _purpose.get(),
            "provider_request_id": _provider_request_id.get(),
        }
    except Exception:  # ContextVar kan være revet ned med sin kontekst; tom identitet er ærlig og må ikke vælte bogføringen
        return {"attempt_id": "", "producer": "", "purpose": "",
                "provider_request_id": ""}


@contextmanager
def attempt(
    producer: str,
    purpose: str,
    *,
    attempt_id: str = "",
) -> Iterator[str]:
    """Markér ét inferenskald. Yield forsøgs-nøglen så kalderen kan logge den.

    ``attempt_id`` kan gives hvis kalderen allerede har en (fx en rutines
    run-id som forsøg) — ellers genereres en ny. Nøglen nulstilles på vej ud,
    også ved en exception, så en genbrugt worker-tråd ikke bærer en fremmed
    identitet videre.
    """
    token_a = _attempt_id.set(str(attempt_id or "").strip() or new_attempt_id())
    token_p = _producer.set(str(producer or "").strip())
    token_u = _purpose.set(str(purpose or "").strip())
    token_r = _provider_request_id.set("")
    try:
        yield _attempt_id.get()
    finally:
        for var, tok in ((_provider_request_id, token_r), (_purpose, token_u),
                         (_producer, token_p), (_attempt_id, token_a)):
            try:
                var.reset(tok)
            except Exception:  # tokenet kan tilhøre en anden kontekst efter et trådskift; nøglen er allerede sat, så nulstillingen er husarbejde
                pass


def note_provider_request_id(request_id: str) -> str:
    """Gem providerens eget id på det igangværende forsøg. Returnerer det satte.

    Kaldes EFTER svaret. Kaster aldrig: et manglende provider-id må ikke vælte
    et kald der ellers lykkedes.
    """
    rid = str(request_id or "").strip()
    if not rid:
        return ""
    try:
        _provider_request_id.set(rid)
    except Exception:  # et manglende provider-id må ikke vælte et kald der ellers lykkedes; returnerer den rå streng nedenfor
        return rid
    return rid


def propagated(fn: Callable[..., _T]) -> Callable[..., _T]:
    """Bind ``fn`` til den kontekst der er aktiv NU. Kald den derefter i tråden.

    Kaldes i FORÆLDRETRÅDEN. Det er hele pointen: ``copy_context()`` inde i
    barnetråden kopierer en TOM kontekst — det var min egen første fejl, fanget
    af testen. Kopien skal tages før tråden starter.
    """
    ctx = contextvars.copy_context()

    @functools.wraps(fn)
    def _bound(*args: Any, **kwargs: Any) -> _T:
        return ctx.run(fn, *args, **kwargs)

    return _bound


def spawn(target: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """``threading.Thread`` der arver identiteten. Drop-in for den rå konstruktør.

    Konteksten kopieres HER, i den tråd der spawner — ikke i barnet. En tråd
    startet med den rå konstruktør bærer intet, og dens kald bliver
    «kørselsløse» i regnskabet: ikke fordi de er det, men fordi vi tabte dem.
    """
    import threading

    ctx = contextvars.copy_context()
    return threading.Thread(target=ctx.run, args=(target, *args), kwargs=kwargs)
