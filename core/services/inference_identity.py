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


def bind(producer: str, purpose: str, *, attempt_id: str = "") -> dict[str, str]:
    """Sæt identiteten for RESTEN af denne kontekst — uden en ``with``-blok.

    Til kalde-steder der lever længere end ét kald: en hel synlig tur fordeler
    sit arbejde over flere runder og over en worker-tråd, så et ``attempt()``
    om ét kald ville efterlade de øvrige tomme. Fordi worker-tråden får sin
    kontekst via ``copy_context()``, følger identiteten med derind uden at
    tråden selv skal sætte den.

    Returnerer det satte, så kalderen kan logge hvad den bandt. Kaster aldrig:
    en manglende identitet må ikke vælte den tur den skulle spore.
    """
    sat = {
        "attempt_id": str(attempt_id or "").strip() or new_attempt_id(),
        "producer": str(producer or "").strip(),
        "purpose": str(purpose or "").strip(),
    }
    try:
        _attempt_id.set(sat["attempt_id"])
        _producer.set(sat["producer"])
        _purpose.set(sat["purpose"])
    except Exception:  # ContextVar kan være revet ned med sin kontekst; en tom identitet er ærlig, en opdigtet er ikke
        return {}
    return sat


def unbind() -> None:
    """Ryd identiteten i denne kontekst — husarbejde for en genbrugt tråd."""
    for var in (_attempt_id, _producer, _purpose, _provider_request_id):
        try:
            var.set("")
        except Exception:  # kan ikke rydde i en kontekst der er revet ned; næste kald sætter sin egen
            continue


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


# ── bro over en ÆGTE procesgrænse (fase 3, 7/12-2026) ────────────────────
#
# En ContextVar overlever et trådskift naar konteksten kopieres (se `spawn`),
# men den findes ikke i en NY PROCES. Et barn — en subprocess, en CLI-rute, en
# agent i sit eget miljoe — starter med tom kontekst, og dets inferenskald
# bliver «koerselsloese» i regnskabet. Det er samme fejlform som traadskiftet,
# bare et lag laengere ud, og den kan ikke loeses med copy_context().
#
# Miljoevariabler er den eneste baerer der findes i BAADE foraelder og barn uden
# en socket eller en fil-afhaengighed. Broen er derfor eksplicit: foraelderen
# eksporterer, barnet importerer — og et barn startet uden en foraelder-identitet
# faar en aerligt tom identitet, ikke en opdigtet.
_ENV_NAVNE: dict[str, str] = {
    "attempt_id": "JARVIS_ATTEMPT_ID",
    "producer": "JARVIS_PRODUCER",
    "purpose": "JARVIS_PURPOSE",
}


def export_env() -> dict[str, str]:
    """Skriv den aktive identitet til miljoeet, saa en subprocess kan arve den.

    Kaldes i FORAELDEREN, foer barnet startes. Returnerer det satte, saa en
    kalder kan logge hvad den bandt. Kaster aldrig: en manglende bro maa ikke
    vaelte det kald der skulle bogfoeres.
    """
    import os

    try:
        ident = current_identity()
    except Exception:  # ContextVar kan vaere revet ned med sin kontekst; tom bro er aerlig
        return {}
    sat: dict[str, str] = {}
    for felt, navn in _ENV_NAVNE.items():
        vaerdi = str(ident.get(felt) or "").strip()
        if not vaerdi:
            continue
        try:
            os.environ[navn] = vaerdi
        except Exception:  # miljoeet kan naegte skrivning; saa er der ingen bro, ikke en fejl i bogfoeringen
            continue
        sat[felt] = vaerdi
    return sat


@contextmanager
def from_env() -> Iterator[dict[str, str]]:
    """Laes identiteten fra miljoeet — i en proces der ARVEDE den.

    Bruges af en subprocess' indgang. Er der intet i miljoeet, saettes intet, og
    identiteten forbliver aerligt tom: et barn startet uden en foraelder-identitet
    hoerer ikke til et forsoeg, og det skal ikke opfindes.
    """
    import os

    var_for = {
        "attempt_id": _attempt_id,
        "producer": _producer,
        "purpose": _purpose,
    }
    laest: dict[str, str] = {}
    tokens: list[tuple[Any, Any]] = []
    for felt, navn in _ENV_NAVNE.items():
        vaerdi = str(os.environ.get(navn) or "").strip()
        if not vaerdi:
            continue
        var = var_for[felt]
        try:
            tok = var.set(vaerdi)
        except Exception:  # ContextVar kan vaere revet ned; saa baerer barnet intet, og det er aerligt
            continue
        tokens.append((var, tok))
        laest[felt] = vaerdi
    try:
        yield laest
    finally:
        for var, tok in reversed(tokens):
            try:
                var.reset(tok)
            except Exception:  # tokenet kan tilhoere en anden kontekst; noeglen er allerede sat
                pass
