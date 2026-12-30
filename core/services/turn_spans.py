"""Ydre timing-spans for ét modelforsøg (Continuity-v1 §9.2) og forsøgets bærer.

Hvorfor: 25/12-rapporten målte to kørsler på 121 s og 81 s i den YDRE build,
mens de indre assembly-tællere kun viste ca. 200 ms. De indre tal kan ikke
forklare tid der ligger uden om dem. Dette modul måler selve forsøget udefra,
i ét ur (``time.monotonic``), og rapporterer hvad der IKKE er målt som
``missing`` og ``residual_ms`` frem for at lade hullet se ud som en måling.

Spans er disjunkte og tælles ikke dobbelt:

    queue_to_build          forsøget starter → første assembly-build begynder
    build                   summen af assembly-builds i forsøget
    build_to_first_event    sidste build slutter → første event fra stream
    first_event_to_text     første event → første ikke-tomme tekst-delta
    text_to_end             første tekst → afslutning af forsøget
    residual_ms             alt det ovenstående ikke dækker (huller mellem builds m.m.)

``build_to_first_event`` er udbyder-ventetid INKLUSIVE serialisering og
afsendelse: adapterne har ingen fælles dispatch-hook, og den opdeling hører til
en senere måling pr. adapter. Det står i ``missing`` som ``dispatch_split``.

Samme genstand bærer wake-up-manifestet fra assembly til levering, så
kvitteringen er bundet til det forsøg der faktisk sendte teksten.
"""
from __future__ import annotations

import contextvars
import logging
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Iterator

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class TurnAttempt:
    started: float = field(default_factory=lambda: time.monotonic())
    manifest: Any = None  # session_wakeup.WakeupManifest fra den assembly der blev brugt
    builds: int = 0
    build_total: float = 0.0
    build_started: float | None = None
    build_ended: float | None = None
    first_event: float | None = None
    first_text: float | None = None
    ended: float | None = None


_CURRENT: contextvars.ContextVar[TurnAttempt | None] = contextvars.ContextVar(
    "jarvis_turn_attempt", default=None,
)


def begin() -> tuple[TurnAttempt, contextvars.Token]:
    attempt = TurnAttempt()
    try:  # TTFT-målingens S1: arbejdstråden starter det første modelforsøg (no-op uden en tidslinje)
        from core.services import turn_timeline
        turn_timeline.on_model_attempt_begin()
    except Exception:
        logger.debug("turn_spans: TTFT-tidslinjen kunne ikke notere forsøgets start", exc_info=True)
    return attempt, _CURRENT.set(attempt)


def release(token: contextvars.Token) -> None:
    try:
        _CURRENT.reset(token)
    except ValueError:  # færdiggjort i en anden kontekst end den der satte den
        _CURRENT.set(None)


def current() -> TurnAttempt | None:
    return _CURRENT.get()


@contextmanager
def build_span() -> Iterator[None]:
    """Mål én assembly-build på det aktuelle forsøg. No-op uden forsøg."""
    attempt = _CURRENT.get()
    if attempt is None:
        yield
        return
    t0 = time.monotonic()
    if attempt.build_started is None:
        attempt.build_started = t0
    try:
        yield
    finally:
        t1 = time.monotonic()
        attempt.builds += 1
        attempt.build_total += t1 - t0
        attempt.build_ended = t1
        try:  # samme interval til TTFT-tidslinjen (monotone sekunder; omregnes dér til ms efter S0)
            from core.services import turn_timeline
            turn_timeline.on_build(t0, t1)
        except Exception:
            logger.debug("turn_spans: TTFT-tidslinjen kunne ikke notere en build", exc_info=True)


def note_event(attempt: TurnAttempt, *, has_text: bool) -> None:
    now = time.monotonic()
    if attempt.first_event is None:
        attempt.first_event = now
    if has_text and attempt.first_text is None:
        attempt.first_text = now


def _flatten_text(obj: Any) -> str:
    """Al tekst i en request-struktur (beskeder, indholdsblokke), nøgler udeladt."""
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        return "\n".join(_flatten_text(v) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return "\n".join(_flatten_text(v) for v in obj)
    return ""


def note_request(request: Any) -> None:
    """Mål om forsøgets wake-up-tekst FAKTISK står i den færdige request.

    Kaldes dér hvor beskedlisten er endelig (efter tail-indsættelse, vindues-trim og
    profil-tilpasning), ikke på assemblyens tekst: build_chat_mode_dynamic_tail,
    trim og serialisering kan fjerne eller omskrive halen. Kan kun NEDGRADERE
    inklusionen — en tekst der er udeladt én gang bliver ikke «med» igen, og
    ``covered`` er allerede tømt. No-op uden forsøg, manifest eller tekst."""
    attempt = _CURRENT.get()
    manifest = getattr(attempt, "manifest", None)
    text = getattr(manifest, "text", None)
    if attempt is None or not text or not manifest.included:
        return
    if text not in _flatten_text(request):
        attempt.manifest = manifest.with_inclusion(False)


def _ms(seconds: float) -> int:
    return int(round(seconds * 1000))


def spans_ms(attempt: TurnAttempt) -> dict[str, Any]:
    """Spans, total, residual og navnene på det der ikke kunne måles."""
    end = attempt.ended if attempt.ended is not None else time.monotonic()
    spans: dict[str, int] = {}
    missing: list[str] = ["dispatch_split"]

    if attempt.build_started is not None:
        spans["queue_to_build"] = _ms(attempt.build_started - attempt.started)
        spans["build"] = _ms(attempt.build_total)
    else:
        missing += ["queue_to_build", "build"]

    if attempt.first_event is not None and attempt.build_ended is not None:
        spans["build_to_first_event"] = max(0, _ms(attempt.first_event - attempt.build_ended))
    else:
        missing.append("build_to_first_event")

    if attempt.first_event is not None and attempt.first_text is not None:
        spans["first_event_to_text"] = max(0, _ms(attempt.first_text - attempt.first_event))
    else:
        missing.append("first_event_to_text")

    if attempt.first_text is not None:
        spans["text_to_end"] = max(0, _ms(end - attempt.first_text))
    else:
        missing.append("text_to_end")

    total = _ms(end - attempt.started)
    residual = max(0, total - sum(spans.values()))
    return {"total_ms": total, "spans_ms": spans, "residual_ms": residual, "missing": missing}


def finish(attempt: TurnAttempt, *, outcome: str, session_id: str | None) -> dict[str, Any]:
    """Luk forsøget og meld det til Centralen. Kaster aldrig."""
    attempt.ended = time.monotonic()
    report = spans_ms(attempt)
    report["outcome"] = outcome
    try:
        from core.services.central_core import central
        from core.services.inference_identity import current_identity
        from core.services.run_autonomy_context import current_round_key, current_run_id

        central().observe({
            "cluster": "stream",
            "nerve": "turn_spans",
            "run_id": current_run_id() or "",
            "session_id": str(session_id or ""),
            "attempt_id": current_identity().get("attempt_id", ""),
            "round": current_round_key() or "",
            **report,
        })
    except Exception:  # måling må aldrig forstyrre svaret; rapporten returneres stadig
        logger.debug("turn_spans: central observe failed", exc_info=True)
    return report
