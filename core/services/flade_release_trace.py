"""Første brudte invariant i release-kæden — målt LIVE pr. delta og pr. run (24/12-2026).

## Hvorfor

Under den kontrollerede Desk-tur (§16) gav kun 1 af 5 interaktive ture et ACK-tilbud, og årsagen kunne kun gættes ud fra den persisterede slutstekst
(`docs/specs/2026-12-23-intelligent-ui-v2-kortlaegning.md` §17.2–17.3, §17.9 punkt 3). Genafspilning af persisteret tekst er diagnostik og
ikke en reproduktion af streamen: delta-grænser, eventrækkefølge, terminalmarkører, run-binding og provenance forsvinder. Her logges derfor
den første brudte invariant mens streamen kører, med run, delta-indeks og invariantens navn.

## Kæden (rækkefølgen er kontrakten)

1. ``flag_fra``                — `flade_render_ack_pilot` er slukket
2. ``gate_afventer_fence``     — deltaet bærer en `jarvis-ui`-markør, men gaten har endnu ikke frigivet (fencen er sandsynligvis åben)
3. ``gate_degraderet``         — gaten degraderede fladen i stedet for at frigive den
4. ``gate_ingen_release``      — hverken release eller degradering (kun når den foregående markør-tilstand ikke forklarer det)
5. ``markoer_ikke_ren``        — answer-markør i deltaet (`_marker_clean` falsk)
6. ``ikke_svartekst``          — deltaet blev ikke udsendt som svartekst (`_emitted[3]` falsk)
7. ``mapping_tom``             — `map_terminal_release` gav intet
8. ``provenance_bind_afvist``  — `registry.bind` afviste
9. ``release_udsendt``         — ramme udsendt (kæden er ubrudt indtil wrapperen)

Wrapperen (`flade_ack_stream`) tager derefter over med sine egne, allerede loggede afvisninger. Intet her ændrer streamens udfald.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

_MARKOER = "jarvis-ui"
#: Pr. run: antal deltaer set, antal kandidat-deltaer, første brudte stadie, om en release blev udsendt. Afgrænset (ældste glemmes).
_RUNS: dict[str, dict] = {}
_MAX_RUNS = 256


def _selvsikker(fallback):
    """Måling i streamens varme sti må aldrig kunne vælte et svar: enhver undtagelse bliver ``fallback``."""
    def dekorator(fn):
        def indpakket(*a, **k):
            try:
                return fn(*a, **k)
            except Exception:  # noqa: BLE001
                logger.debug("flade_release_trace.%s fejlede", fn.__name__, exc_info=True)
                return fallback
        indpakket.__name__ = fn.__name__
        indpakket.__doc__ = fn.__doc__
        return indpakket
    return dekorator


def kandidat(kilde: object, payload: object) -> bool:
    """Er dette delta en mulig flade-leverance? (fence-markør eller gate-metadata)."""
    p = payload if isinstance(payload, dict) else {}
    return _MARKOER in str(kilde or "") or bool(p.get("flade_release")) or bool(p.get("flade_degradation"))


def foerste_brudte(*, flag: bool, kilde: object, payload: object, marker_clean: bool, emitted: object, bind_grund: str, mapped: bool) -> str:
    """Navnet på den første brudte invariant i kæden for ét kandidat-delta (se modulets docstring). Ren funktion; kaster aldrig."""
    try:
        p = payload if isinstance(payload, dict) else {}
        har_release, har_deg = bool(p.get("flade_release")), bool(p.get("flade_degradation"))
        if not flag:
            return "flag_fra"
        if not har_release:
            if har_deg:
                return "gate_degraderet"
            return "gate_afventer_fence" if _MARKOER in str(kilde or "") else "gate_ingen_release"
        if not marker_clean:
            return "markoer_ikke_ren"
        if not (emitted and len(emitted) > 3 and emitted[3]):
            return "ikke_svartekst"
        if bind_grund:
            return bind_grund
        return "release_udsendt" if mapped else "mapping_tom"
    except Exception:  # måling må aldrig ændre streamen
        return "ukendt_fejl_i_maalingen"


@_selvsikker(None)
def noter_kandidat(*, run: str, producer_run: str = "", stadie: str, delta: int, **detalje: object) -> None:
    """Journal + Centralen (samme observe-kanal som `flade_ack_stream._note_render_ack`). Self-safe."""
    tilstand = _RUNS.setdefault(run, {"deltaer": 0, "kandidater": 0, "foerste_brudte": "", "udsendt": False})
    if len(_RUNS) > _MAX_RUNS:
        for k in list(_RUNS)[: _MAX_RUNS // 2]:
            _RUNS.pop(k, None)
    tilstand["kandidater"] += 1
    if stadie == "release_udsendt":
        tilstand["udsendt"] = True
    elif not tilstand["foerste_brudte"] and stadie != "gate_afventer_fence":
        tilstand["foerste_brudte"] = stadie
    tekst = " ".join(f"{n}={v}" for n, v in detalje.items() if isinstance(v, (str, int, float, bool)))
    logger.info("render-ack: release-spor stadie=%s run=%s producer_run=%s delta=%s %s", stadie, run, producer_run, delta, tekst)
    _observe(run, "release-spor", stadie, producer_run=producer_run, delta=delta, **detalje)


@_selvsikker(0)
def taell_delta(run: str) -> int:
    """Delta-indeks pr. run (1-baseret). Kaldes for HVERT tekst-delta, så indekset kan sammenholdes med kandidat-deltaer."""
    tilstand = _RUNS.setdefault(run, {"deltaer": 0, "kandidater": 0, "foerste_brudte": "", "udsendt": False})
    tilstand["deltaer"] += 1
    return tilstand["deltaer"]


@_selvsikker(None)
def afslut(run: str) -> None:
    """Opsummering ved run-slut: kandidater, om en release blev udsendt, og den første brudte invariant. Kun for runs med kandidater."""
    tilstand = _RUNS.pop(run, None)
    if not tilstand or not tilstand["kandidater"]:
        return
    stadie = "release_udsendt" if tilstand["udsendt"] else (tilstand["foerste_brudte"] or "gate_afventer_fence_uden_release")
    logger.info("render-ack: release-spor slut run=%s deltaer=%s kandidater=%s udsendt=%s foerste_brudte=%s",
                run, tilstand["deltaer"], tilstand["kandidater"], tilstand["udsendt"], tilstand["foerste_brudte"] or "-")
    _observe(run, "release-spor-slut", stadie, deltaer=tilstand["deltaer"], kandidater=tilstand["kandidater"],
             udsendt=tilstand["udsendt"], foerste_brudte=tilstand["foerste_brudte"] or "-")


def _observe(run: str, event: str, grund: str, **detalje: object) -> None:
    try:
        from core.services.central_core import central
        central().observe({
            "cluster": "flade_ack", "nerve": "render_ack", "run_id": run, "event": event, "reason": grund,
            **{n: v for n, v in detalje.items() if isinstance(v, (str, int, float, bool))},
        })
    except Exception as exc:  # observe-fejl må ikke ændre streamens udfald
        logger.debug("release-spor: Centralen-observe fejlede for %s=%s: %s", event, grund, exc)


@_selvsikker(None)
def noter_gate_ud(run: str, text: object, surfaces: object, degradations: object) -> None:
    """Hvad gaten FAKTISK afgav for et tekststykke (kun når stykket bærer markøren eller gaten afgav noget): ``surfaces``/``degradations`` pr. kald.
    Skiller «gaten frigav intet» fra «gaten frigav, men feltet forsvandt nedstrøms» (24/12-2026, Desk-tur: hooken i SSE-laget så aldrig et release)."""
    t = str(text or "")
    n_s, n_d = len(surfaces or ()), len(degradations or ())
    if _MARKOER in t or n_s or n_d:
        logger.info("render-ack: gate-ud run=%s surfaces=%s degradations=%s tegn=%s markoer=%s", run, n_s, n_d, len(t), _MARKOER in t)


@_selvsikker(None)
def noter_fjernet(run: str, sted: str, *, pending_foer: bool, pending_efter: bool, dele: int, uaendret: bool, detalje: str = "") -> None:
    """Et nedstrøms lag fjernede ``flade_release`` fra et delta (proveniens kan ikke bevares). ``sted`` = lifecycle | wire."""
    logger.info("render-ack: release-fjernet sted=%s run=%s pending_foer=%s pending_efter=%s dele=%s uaendret=%s %s",
                sted, run, pending_foer, pending_efter, dele, uaendret, detalje)
