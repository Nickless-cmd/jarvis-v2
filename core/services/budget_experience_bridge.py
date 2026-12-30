"""Fase 6: bro fra budget-awareness-målingerne til erfaring og selvvurdering.

Bag samme flag som resten af budget-awareness (``execution_budget_awareness_v1``,
default OFF → intet læses eller skrives). Broen genbruger:

* ``self_model_predictive.record_prediction`` / ``score_predictions`` (Brier,
  kalibrering) — ingen ny scoring. Eneste tilføjelse i scoreren er at den kan
  hente det rigtige måle-vindue for metric ``budget.rounds_per_run``.
* ``lessons.record_review_lessons`` → ``db_lessons`` (læses ind i [HUKOMMELSE]).

Broen kører fra den allerede wirede ``budget_awareness``-cadence-producer; den
er ikke en ny daemon og ændrer hverken loft, mandat eller concurrency-politik.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

logger = logging.getLogger(__name__)

METRIC = "budget.rounds_per_run"
LESSON_SOURCE = "budget_awareness"
LESSON_TEXT = (
    "Et run ramte sit budgetloft: planlæg færre modelrunder og værktøjskald pr. run, "
    "saml læsninger, og afslut med en verificeret levering før loftet nås."
)
_LESSON_COOLDOWN_HOURS = 24.0
_PRED_DEBOUNCE_HOURS = 6.0
_MIN_RUNS = 10  # samme minimum som scorerens _PRED_MIN_SAMPLES


def rounds_per_run_samples(start: datetime, end: datetime) -> list[float]:
    """Modelrunder pr. run for runs med runder i ``[start, end]`` (til scoring)."""
    from core.services import central_budget_awareness_surface as surface

    conn = surface._conn()
    try:
        rows = conn.execute(
            "SELECT COUNT(*) FROM visible_prompt_rounds "
            "WHERE julianday(created_at) >= julianday(?) AND julianday(created_at) <= julianday(?) "
            "GROUP BY run_id",
            (start.isoformat(), end.isoformat()),
        ).fetchall()
    finally:
        conn.close()
    return [float(r[0]) for r in rows]


def _record_prediction(surface: dict[str, Any]) -> str:
    from core.services import self_model_predictive as smp

    mr = (surface.get("points") or {}).get("model_rounds") or {}
    dep = (surface.get("points") or {}).get("budget_depletion") or {}
    rpr = mr.get("rounds_per_run")
    runs = int(mr.get("runs") or 0)
    if rpr is None or runs < _MIN_RUNS:
        return "insufficient"
    for p in reversed(smp._load_predictions()):
        if isinstance(p, dict) and p.get("metric") == METRIC:
            age = smp._age_hours(str(p.get("made_at", "")))
            if age is not None and age < _PRED_DEBOUNCE_HOURS:
                return "debounced"
            break
    # Tærsklen er det målte niveau; vi vædder på om næste uge ligger over det.
    # Ved udtømte budgetter vædder vi på mere pres, ellers på uændret/lavere.
    # Tilliden er beskeden (±0.1 max) — overmod er netop det Brier skal afsløre.
    pressured = int(dep.get("runs_at_limit") or 0) > 0
    tilt = 0.1 * min(runs / 60.0, 1.0)
    saved = smp.record_prediction(
        metric=METRIC,
        threshold=round(float(rpr), 1),
        predicted_above=pressured,
        probability=round(0.5 + tilt if pressured else 0.5 - tilt, 3),
        baseline=float(rpr),
    )
    return "recorded" if saved else "error"


def _record_lesson(surface: dict[str, Any]) -> str:
    from core.runtime import db_lessons
    from core.services import lessons

    dep = (surface.get("points") or {}).get("budget_depletion") or {}
    if int(dep.get("runs_at_limit") or 0) <= 0:
        return "no_depletion"
    # Stabil signatur (lessons bruger text[:120]); gentagne skriv inden for
    # cooldown springes over, så en 5-min cadence ikke puster evidence op.
    for row in db_lessons.list_lessons(status=None, source=LESSON_SOURCE, limit=5):
        if db_lessons.signature_key(row.get("signature") or "") != db_lessons.signature_key(LESSON_TEXT[:120]):
            continue
        last = row.get("last_at")
        try:
            age = datetime.now(UTC) - datetime.fromisoformat(str(last))
        except (TypeError, ValueError):  # ulæselig tid → behandl som frisk, skriv ikke igen
            return "deduped"
        if age < timedelta(hours=_LESSON_COOLDOWN_HOURS):
            return "deduped"
    lessons.record_review_lessons([LESSON_TEXT], LESSON_SOURCE)
    return "written"


def run_bridge(surface: dict[str, Any] | None = None) -> dict[str, str]:
    """Kør broen. Flag OFF → intet. Kaster aldrig."""
    try:
        from core.services.execution_budget_projection import awareness_enabled

        if not awareness_enabled():
            return {"status": "off"}
        if surface is None:
            from core.services.central_budget_awareness_surface import build_budget_awareness_surface

            surface = build_budget_awareness_surface()
        if not surface.get("active"):
            return {"status": "inactive"}
    except Exception as exc:  # noqa: BLE001 — broen er rådgivning; fejl må ikke vælte cadence
        logger.debug("budget_experience_bridge: forberedelse fejlede: %s", exc)
        return {"status": "error"}
    out = {"status": "ok"}
    for name, fn in (("prediction", _record_prediction), ("lesson", _record_lesson)):
        try:
            out[name] = fn(surface)
        except Exception as exc:  # noqa: BLE001 — ét led der fejler må ikke skjule det andet
            logger.debug("budget_experience_bridge: %s fejlede: %s", name, exc)
            out[name] = "error"
    return out


def _run_producer(**_: Any) -> dict[str, object]:
    return dict(run_bridge())


def register_budget_experience_producer() -> None:
    """Registrér broen som cadence-producer (ingen ny daemon; flag OFF → no-op)."""
    from core.services.internal_cadence import ProducerSpec, register_producer

    register_producer(ProducerSpec(
        name="budget_experience",
        cooldown_minutes=30,
        visible_grace_minutes=0,
        run_fn=_run_producer,
    ))


__all__ = [
    "register_budget_experience_producer","METRIC", "LESSON_SOURCE", "rounds_per_run_samples", "run_bridge"]
