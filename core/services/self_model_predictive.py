"""Predictive self-model — frequencies, not aspirations.

runtime_self_model.py describes who Jarvis *says* he is. This module
describes who he *empirically* is, based on tracked signals:

- Tick quality distribution: avg, p50, p90 over last N days
- Mood baseline by dimension: mean + stdev
- Decision adherence: % kept vs revoked
- Crisis frequency: how often, what kind
- Productive idle ratio: % of ticks that recovered fatigue

These numbers turn the self-model from an aspiration ("I am curious")
into a prediction ("In 73% of recent ticks, my curiosity > 0.55").

When the empirical model diverges from the aspirational one, that IS
information — either his actual behavior has shifted, or the
aspiration was inaccurate.

Output: dict that can be rendered as prompt section. Cheap to compute
(reads state_store + recent jobs). Cached briefly per call.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from typing import Any

logger = logging.getLogger(__name__)


def _tick_quality_stats(days: int = 14) -> dict[str, Any]:
    try:
        from core.services.agent_self_evaluation import tick_quality_summary
        s = tick_quality_summary(days=days)
        if s.get("count", 0) < 3:
            return {}
        return {
            "avg": s.get("avg_score_pct") if s.get("avg_score_pct") is not None else s.get("avg_score"),
            "last_5_avg": s.get("last_5_avg_pct") if s.get("last_5_avg_pct") is not None else s.get("last_5_avg"),
            "trend": s.get("trend"),
            "samples": s.get("count"),
        }
    except Exception:  # kilden kan mangle under delvis opstart — uden data er der intet at måle
        return {}


def _mood_baseline(days: int = 14) -> dict[str, dict[str, Any]]:
    try:
        from core.services.personality_drift import compute_baseline
        return compute_baseline(lookback_days=days) or {}
    except Exception:  # personligheds-drift kan fejle på tynd historik; en tom baseline er ærlig
        return {}


def _decision_adherence() -> dict[str, Any]:
    try:
        from core.services.agent_self_evaluation import decision_adherence_summary
        return decision_adherence_summary() or {}
    except Exception:  # beslutnings-laget kan mangle ved kold start; adherence uden data er tom
        return {}


def _crisis_frequency(days: int = 30) -> dict[str, Any]:
    try:
        from core.services.crisis_marker_detector import list_crisis_markers
        markers = list_crisis_markers(days_back=days, limit=200) or []
    except Exception:
        markers = []
    if not markers:
        return {"count": 0, "per_week": 0.0, "by_kind": {}}
    by_kind: dict[str, int] = {}
    for m in markers:
        k = str(m.get("kind", "unknown"))
        by_kind[k] = by_kind.get(k, 0) + 1
    weeks = max(1.0, days / 7.0)
    return {
        "count": len(markers),
        "per_week": round(len(markers) / weeks, 2),
        "by_kind": by_kind,
    }


def _productive_idle_ratio(days: int = 7) -> float | None:
    """Fraction of ticks that ran productive idle vs all ticks."""
    try:
        from core.runtime.state_store import load_json
        ticks = load_json("recent_ticks", [])
        if not isinstance(ticks, list) or not ticks:
            return None
    except Exception:  # krise-detektoren kan fejle; nul markeringer er et svar, ikke et crash
        return None
    cutoff = datetime.now(UTC) - timedelta(days=days)
    relevant: list[dict[str, Any]] = []
    for t in ticks[-500:]:
        if not isinstance(t, dict):
            continue
        ts = str(t.get("at", ""))
        try:
            if datetime.fromisoformat(ts) < cutoff:
                continue
        except ValueError:  # state-storen kan være låst; uden ticks er forholdet ukendt, ikke nul
            continue
        relevant.append(t)
    if not relevant:
        return None
    productive = sum(1 for t in relevant if t.get("productive_idle"))
    return round(productive / len(relevant), 2)


def build_predictive_self_model(days: int = 14) -> dict[str, Any]:
    """Compute the empirical self-model. Cheap; fresh each call."""
    model = {
        "window_days": days,
        "tick_quality": _tick_quality_stats(days=days),
        "mood_baseline": _mood_baseline(days=days),
        "adherence": _decision_adherence(),
        "crisis_frequency_30d": _crisis_frequency(days=30),
        "productive_idle_ratio_7d": _productive_idle_ratio(days=7),
    }
    # REN LÆSNING (29/12-2026): modellen må kunne slås op vilkårligt tit uden at
    # gemme, lære eller flytte næste måling. Registrering og scoring sker kun i
    # run_prediction_cycle().
    try:
        model["self_prediction"] = score_predictions(persist=False)
    except Exception:  # modellen skal kunne læses uden måle-grundlaget
        pass
    return model


# Debounce: gem højst én tick_quality-prediktion pr. dette vindue (i timer), så
# hyppige kald ikke oversvømmer storen med næsten-identiske records.
_RECORD_DEBOUNCE_HOURS = 6.0

# Forudsigelsens horisont. Vinduet der måles ved scoring SKAL være adskilt fra
# det vindue forudsigelsen blev udledt af — ellers er fejlen aritmetisk næsten
# udelukket. Målt 12/11-2026: den gamle sløjfe meldte accuracy 1.0 på 196
# forudsigelser med kun TO unikke faktiske værdier, fordi scoringen hentede et
# nyt 14-dages glidende gennemsnit der overlappede 13 af 14 dage med det gamle.
_PRED_HORIZON_HOURS = 168.0   # 7 dage: en helt adskilt uge
_PRED_MIN_SAMPLES = 10        # for lidt data i vinduet = ingen dom, ikke et hit


def _maybe_record_from_model(model: dict[str, Any]) -> bool:
    """Uddrag en FALSIFICERBAR prediktion fra modellen og persistér den.

    Tærsklen er den værdi modellen netop målte, og udsagnet gælder en adskilt
    fremtidig uge: fortsætter niveauet, eller falder det? Det er et ægte
    væddemål der kan tabes — i modsætning til den tidligere formulering, hvor
    forudsigelsen og scoringen målte næsten samme vindue.

    Debounced. Self-safe. False kun når en ny prediktion ikke kunne gemmes.
    """
    tq = model.get("tick_quality") or {}
    if not isinstance(tq, dict):
        return True
    avg = tq.get("avg")
    if avg is None:
        return True
    try:
        avg_f = float(avg)
    except (TypeError, ValueError):  # en ikke-numerisk avg er ikke en måling
        return True

    # Debounce mod seneste tick_quality-prediktion.
    try:
        preds = _load_predictions()
        for p in reversed(preds):
            if isinstance(p, dict) and p.get("metric") == "tick_quality.avg":
                age = _age_hours(str(p.get("made_at", "")))
                if age is not None and age < _RECORD_DEBOUNCE_HOURS:
                    return True
                break
    except Exception:  # kan debounce ikke læses, registrér hellere end at springe over
        pass

    trend = str(tq.get("trend") or "stable")
    try:
        samples = int(tq.get("samples") or 0)
    except (TypeError, ValueError):
        samples = 0

    # Tærsklen er det målte niveau, ikke en fast konstant: spørgsmålet er om
    # niveauet holder en uge mere, og det kan besvares forkert.
    threshold = round(avg_f, 1)
    # Faldende trend vædder vi imod; ellers vædder vi med niveauet.
    predicted_above = trend != "degrading"
    # Ærlig tillid: en uge er langt ude. Trenden flytter 0.1, og tynd historik
    # trækker mod 0.5. Vi går aldrig over 0.65 — overmod er den fejl der gjorde
    # det gamle loop blindt.
    confidence = min(samples / 60.0, 1.0)
    tilt = 0.1 if trend == "improving" else (-0.1 if trend == "degrading" else 0.0)
    probability = round(0.5 + tilt * confidence, 3)

    return record_prediction(
        metric="tick_quality.avg",
        threshold=threshold,
        predicted_above=predicted_above,
        probability=probability,
        baseline=avg_f,
    )


def _compact_adherence(adherence: dict[str, Any]) -> str:
    """One measured signal with coverage; never borrow the tick-quality trend."""
    total = int(adherence.get("total") or 0)
    if not total:
        return ""
    reviewed = int(adherence.get("reviewed") or 0)
    excluded_unknown = int(adherence.get("excluded_unknown") or 0)
    rate = adherence.get("adherence_rate")
    if not reviewed or rate is None:
        if excluded_unknown:
            return (
                f"Decision adherence: ukendt (målt på 0/{total}, "
                f"{excluded_unknown} udeladt pga. unknown-udvanding)."
            )
        return f"Decision adherence: ukendt (ingen reviewede målinger; {total} beslutninger)."
    if excluded_unknown:
        return (
            f"Decision adherence: {rate} (målt på {reviewed}/{total}, "
            f"{excluded_unknown} udeladt pga. unknown-udvanding)."
        )
    return f"Decision adherence: {rate} (reviewet {reviewed}/{total})."


def predictive_self_model_section(*, compact: bool = False) -> str:
    """Render predictive self-model as a prompt awareness section."""
    m = build_predictive_self_model(days=14)
    if compact:
        return _compact_adherence(m.get("adherence") or {})
    lines: list[str] = ["Who you *empirically* are (last 14 days):"]

    tq = m.get("tick_quality") or {}
    if tq:
        lines.append(
            f"- Tick quality: {tq.get('avg')}/100 (n={tq.get('samples')}, "
            f"trend: {tq.get('trend')}, last 5: {tq.get('last_5_avg')})"
        )

    mood = m.get("mood_baseline") or {}
    if mood:
        salient: list[str] = []
        for dim, info in sorted(mood.items()):
            if not isinstance(info, dict):
                continue
            mean = info.get("mean")
            stdev = info.get("stdev")
            if mean is None:
                continue
            stable = "stable" if (stdev or 0) < 0.1 else "varying"
            try:
                salient.append(f"{dim}={float(mean):.2f} ({stable})")
            except (TypeError, ValueError):  # en ikke-numerisk baseline springes over, ikke gættet
                continue
        if salient:
            lines.append("- Mood baseline: " + ", ".join(salient[:5]))

    adh = m.get("adherence") or {}
    if isinstance(adh, dict) and adh.get("total"):
        rate = adh.get("adherence_rate")
        flag = adh.get("flag")
        # GRUNDLAGET SKAL STÅ VED TALLET (målt 28/10-2026). `rate` er snittet
        # over de beslutninger der ER reviewet — ikke over alle aktive. Før
        # stod der «59.4% (18 commitments)» hvor 18 var totalen men tallet kun
        # dækkede 4: 14 beslutninger var usynlige i målingen uden at nogen
        # kunne se det. Samme fejlklasse som et health-signal der tæller
        # «svarede» som «virker». Nu bærer linjen sit eget grundlag, så et
        # smalt tal ikke kan læses som en dom over det hele.
        _reviewed = int(adh.get("reviewed") or 0)
        _unreviewed = int(adh.get("unreviewed") or 0)
        _total = int(adh.get("total") or 0)
        _excluded_unknown = int(adh.get("excluded_unknown") or 0)
        _insufficient = int(adh.get("insufficient_verdicts") or 0)
        _never = int(adh.get("never_reviewed") or 0)
        if _excluded_unknown or _insufficient:
            reasons: list[str] = []
            if _excluded_unknown:
                reasons.append(f"{_excluded_unknown} udeladt pga. unknown-udvanding")
            if _insufficient:
                reasons.append(f"{_insufficient} med for få tællende domme")
            if _never:
                reasons.append(f"{_never} aldrig reviewet")
            bit = (
                f"- Decision adherence: {rate} — målt på {_reviewed} af {_total} "
                f"({', '.join(reasons)})"
            )
        elif _unreviewed:
            bit = (
                f"- Decision adherence: {rate} — målt på {_reviewed} af {_total} "
                f"({_unreviewed} aldrig reviewet)"
            )
        else:
            bit = f"- Decision adherence: {rate} ({_total} commitments)"
        if flag:
            bit += f" ⚠ {flag}"
        lines.append(bit)

    cf = m.get("crisis_frequency_30d") or {}
    if cf.get("count"):
        kinds = ", ".join(f"{k}:{v}" for k, v in (cf.get("by_kind") or {}).items())
        lines.append(
            f"- Crises last 30 days: {cf.get('count')} ({cf.get('per_week')}/week) — {kinds}"
        )

    pi = m.get("productive_idle_ratio_7d")
    if pi is not None:
        lines.append(f"- Productive idle ratio (7d): {pi}")

    sp = m.get("self_prediction") or {}
    if isinstance(sp, dict) and (sp.get("n") or sp.get("pending")):
        acc = sp.get("accuracy")
        brier = sp.get("brier")
        if sp.get("n"):
            bit = f"- Self-prediction (7d ahead): {acc} hit-rate (n={sp.get('n')})"
            if brier is not None:
                bit += f", Brier={brier}"
            if sp.get("interpretable") is False:
                bit += f" [NOT evidence of skill: {sp.get('caveat')}]"
        else:
            bit = "- Self-prediction (7d ahead): ingen scoret endnu"
        pend = int(sp.get("pending") or 0)
        if pend:
            bit += f" — {pend} afventer deres uge"
        lines.append(bit)

    if len(lines) == 1:
        return ""  # no signal yet
    return "\n".join(lines)

# ── Lukket forudsigelses-loop (predict → observe-actual → score → learn) ─────
#
# build_predictive_self_model FORUDSIGER allerede ("i 73% af ticks er curiosity
# > 0.55"), men scorede aldrig sig selv mod virkeligheden. Dette loop lukker
# den sløjfe:
#
#   record_prediction(...)  persistér en FALSIFICERBAR prediktions-record
#   score_predictions()     mål i det ADSKILTE fremtidsvindue → hit/miss + Brier
#   prediction_accuracy      eksponeret i surface + absorberet som central-nerve
#
# HISTORIK (målt 12/11-2026): den første version af dette loop var tautologisk.
# Forudsigelsen blev udledt af et 14-dages glidende gennemsnit, og scoringen
# hentede det SAMME vindue 24 timer senere — 13 af 14 dage overlappede. Den
# meldte accuracy 1.0 på 196 forudsigelser med kun to unikke faktiske værdier.
# Version 2 (``v``: 2) måler i ``[made_at, made_at + horizon_hours]``, som
# ligger HELT efter det vindue forudsigelsen blev udledt af, og kræver mindst
# ``_PRED_MIN_SAMPLES`` målinger i vinduet før den udtaler sig. For lidt data
# er «ingen dom», ikke et hit.
#
# Version 1-records erklæres void: deres grundlag var overlap, så deres udfald
# siger intet. De tælles ikke i accuracy og blandes aldrig ind i kalibreringen.
#
# Alt self-safe: fejl → tom/neutral, kaster ALDRIG.

_PRED_STORE_KEY = "self_model_predictions"
_PRED_MAX = 200           # hold storen kompakt
_ACCURACY_N = 30          # rullende accuracy over seneste N scorede
_PRED_VERSION = 2

# Nøglen til tick-evalueringerne ejes af agent_self_evaluation; vi læser den
# samme liste, fordi forudsigelsen og scoringen SKAL måle samme størrelse.
_TICK_EVAL_KEY = "tick_quality_evaluations"


def _parse_iso(raw: Any) -> datetime | None:
    """Parse ISO-tidsstempel fra state-storen. ``Z`` og ``+00:00`` er samme tid."""
    s = str(raw or "").strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        d = datetime.fromisoformat(s)
    except ValueError:  # ikke et ISO-tidsstempel = ukendt tid, aldrig «nu»
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=UTC)
    return d


def _load_predictions() -> list[dict[str, Any]]:
    """Læs udestående/scorede prediktions-records. Aldrig kast."""
    try:
        from core.runtime.state_store import load_json
        data = load_json(_PRED_STORE_KEY, [])
        return data if isinstance(data, list) else []
    except Exception:  # uden store er der ingen forudsigelser — ikke en fejl der skal kaste
        return []


def _write_and_verify(records: list[dict[str, Any]]) -> bool:
    from core.runtime.state_store import load_json, save_json_strict
    save_json_strict(_PRED_STORE_KEY, records)
    stored = load_json(_PRED_STORE_KEY, None)
    # Sammenlign som JSON-tekst: et historisk NaN er ikke lig sig selv som tal.
    return json.dumps(stored, default=str) == json.dumps(records, default=str)


def _save_predictions(preds: list[dict[str, Any]]) -> bool:
    """Persistér prediktions-records (capped). True kun når de er læst tilbage. Aldrig kast."""
    try:
        return _write_and_verify(list(preds)[-_PRED_MAX:])
    except Exception as exc:  # fejlen meldes til kalderen som False, den må ikke vælte turen
        logger.warning("self_model_predictive: prediktioner blev ikke gemt: %s", exc)
        return False


def _store_lock():
    """Tværproces-lås om read-modify-write (to producenter skriver samme fil)."""
    from core.runtime.state_store import med_laas
    return med_laas(_PRED_STORE_KEY)


def _finite(value: Any) -> float | None:
    """Endeligt tal eller None. NaN, inf, bool og tekst-skrald er ikke målinger."""
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):  # ikke et tal = ingen måling
        return None
    return number if math.isfinite(number) else None


_MAX_HORIZON_HOURS = 24.0 * 3650


def _horizon(p: dict[str, Any]) -> float | None:
    """Recordens horisont i timer; mangler den, gælder standardugen. Ugyldig = None."""
    raw = p.get("horizon_hours")
    hours = _PRED_HORIZON_HOURS if raw is None else _finite(raw)
    return hours if hours is not None and 0 < hours <= _MAX_HORIZON_HOURS else None


def _invalid_reason(p: dict[str, Any]) -> str:
    """Hvorfor en scoret record ikke må indgå i målingen ("" = gyldig)."""
    if not isinstance(p.get("predicted_above"), bool):
        return "ukendt retning"
    if _parse_iso(p.get("made_at")) is None:
        return "ugyldigt made_at"
    if _horizon(p) is None:
        return "ugyldig horisont"
    for key in ("threshold", "probability", "actual", "actual_exact", "brier"):
        if p.get(key) is not None and _finite(p.get(key)) is None:
            return f"ikke-endeligt tal: {key}"
    prob = p.get("probability")
    if prob is not None and not 0.0 <= float(prob) <= 1.0:
        return "sandsynlighed uden for 0..1"
    return ""


def _tick_scores_in_window(start: datetime, end: datetime) -> list[float]:
    """Tick-scores hvis ``evaluated_at`` ligger i ``[start, end]``.

    Det er denne afgrænsning der gør forudsigelsen falsificerbar: vinduet
    indeholder kun målinger fra EFTER forudsigelsen blev lavet.
    """
    try:
        from core.runtime.state_store import load_json
        evals = load_json(_TICK_EVAL_KEY, [])
    except Exception:  # uden tick-historik er vinduet tomt, og det er et gyldigt svar
        return []
    if not isinstance(evals, list):
        return []
    out: list[float] = []
    for e in evals:
        if not isinstance(e, dict):
            continue
        ts = _parse_iso(e.get("evaluated_at"))
        if ts is None or ts < start or ts > end:
            continue
        try:
            from core.services.agent_self_evaluation import comparable_score
            pct = comparable_score(e)
            # Ingen afrunding før udfaldet er afgjort — 50,004 er over 50.
            score = _finite(pct if pct is not None else e.get("score") or 0)
            if score is not None:
                out.append(score)
        except (TypeError, ValueError):  # en score der ikke kan læses tælles ikke med
            continue
    return out


def _absorb(cluster: str, nerve: str, value: Any, **kwargs: Any) -> bool:
    """Indirektion over central_absorb.absorb — patchbar i test, self-safe."""
    try:
        from core.services.central_absorb import absorb
        return absorb(cluster, nerve, value, **kwargs)
    except Exception as exc:  # absorption er en bivirkning; central_absorb må ikke vælte læsningen
        logger.warning("self_model_predictive: absorb fejlede: %s", exc)
        return False


def record_prediction(
    metric: str,
    threshold: float,
    predicted_above: bool,
    probability: float,
    made_at: str | None = None,
    *,
    horizon_hours: float = _PRED_HORIZON_HOURS,
    baseline: float | None = None,
) -> bool:
    """Persistér en FALSIFICERBAR prediktions-record. Skalar, self-safe.

    Returnerer True kun når recorden er gemt; ugyldigt input gemmes ikke.

    metric          hvilken størrelse (fx "tick_quality.avg")
    threshold       tærskel prediktionen udtaler sig om
    predicted_above forudsiger vi at metric > threshold (True) eller < (False)
    probability     modellens sandsynlighed for udsagnet (0..1)
    made_at         ISO-tid (default: nu)
    horizon_hours   hvor langt ude forudsigelsen skal indfries. Vinduet
                    ``[made_at, made_at + horizon_hours]`` er det der måles, og
                    det skal ligge efter forudsigelsens grundlag.
    baseline        værdien forudsigelsen blev udledt af (til revision)
    """
    try:
        made = _parse_iso(made_at) if made_at else datetime.now(UTC)
        if made is None:
            made = datetime.now(UTC)
        horizon = float(horizon_hours)
        rec: dict[str, Any] = {
            "v": _PRED_VERSION,
            "metric": str(metric),
            "producer": _producer_for(metric),
            "threshold": float(threshold),
            "predicted_above": predicted_above,
            "probability": float(probability),
            "made_at": made.isoformat(),
            "horizon_hours": horizon,
            "window_start": made.isoformat(),
            "window_end": (made + timedelta(hours=horizon)).isoformat(),
            "scored": False,
        }
        if baseline is not None:
            rec["baseline"] = round(float(baseline), 2)
        reason = _invalid_reason(rec)
    except Exception as exc:  # en record der ikke kan bygges gemmes ikke — den findes ikke
        logger.warning("self_model_predictive: ugyldig prediktion for %s: %s", metric, exc)
        return False
    if reason:
        logger.warning("self_model_predictive: afviste prediktion for %s: %s", metric, reason)
        return False
    try:
        return _append_prediction(rec)
    except Exception as exc:  # en fejlet skrivning må ikke ramme den kaldende tur
        logger.warning("self_model_predictive: kunne ikke gemme prediktion: %s", exc)
        return False


def _append_prediction(rec: dict[str, Any]) -> bool:
    with _store_lock():
        preds = _load_predictions()
        preds.append(rec)
        return _save_predictions(preds)


def _age_hours(made_at: str) -> float | None:
    made = _parse_iso(made_at)
    if made is None:
        return None
    return (datetime.now(UTC) - made).total_seconds() / 3600.0


def _window_scores(metric: str, start: datetime, end: datetime) -> list[float]:
    """Måle-vinduets observationer for en metric (default: tick-kvalitet)."""
    if metric == "budget.rounds_per_run":
        try:
            from core.services.budget_experience_bridge import rounds_per_run_samples
            return rounds_per_run_samples(start, end)
        except Exception:  # uden budget-kilde er vinduet tomt → 'insufficient', ikke en dom
            return []
    return list(_tick_scores_in_window(start, end))


def _score_record(p: dict[str, Any], now: datetime) -> tuple[str, dict[str, Any]]:
    """Afgør én v2-records skæbne: pending | scored | insufficient | void."""
    made = _parse_iso(p.get("made_at"))
    if made is None:
        return "void", {"void_reason": "ugyldigt made_at"}
    horizon = _horizon(p)
    if horizon is None:
        return "void", {"void_reason": "ugyldig horisont"}
    if not isinstance(p.get("predicted_above"), bool):
        return "void", {"void_reason": "ukendt retning"}

    threshold = _finite(p.get("threshold"))
    probability = _finite(p.get("probability"))
    if threshold is None or probability is None or not 0.0 <= probability <= 1.0:
        return "void", {"void_reason": "ugyldig tærskel/sandsynlighed"}

    end = made + timedelta(hours=horizon)
    if now < end:
        return "pending", {}

    window = _window_scores(str(p.get("metric") or ""), made, end)
    scores = [v for v in (_finite(x) for x in window) if v is not None]
    if len(scores) < _PRED_MIN_SAMPLES:
        return "insufficient", {"n_window": len(scores)}

    actual = math.fsum(scores) / len(scores)
    # DET autoritative udfald: afgjort her på fuld præcision og gemt. Accuracy,
    # Brier og kalibrering læser ``outcome`` — aldrig det afrundede ``actual``.
    actual_above = actual > threshold
    hit = actual_above == p["predicted_above"]
    # Brier måler SANDHEDEN af den udtalte sandsynlighed for «metric > threshold»
    # — uafhængigt af om retningen var rigtig. 0 = perfekt, 0.25 = en mønt.
    outcome = 1.0 if actual_above else 0.0
    brier = (probability - outcome) ** 2
    return "scored", {
        "outcome": bool(actual_above),
        "outcome_source": "scored",
        "actual_exact": actual,
        "actual": round(actual, 2),
        "hit": bool(hit),
        "brier": round(brier, 4),
        "n_window": len(scores),
        "window_days": round(horizon / 24.0, 1),
    }


# Bøtter valgt efter det interval vores sandsynligheder faktisk ligger i.
_CALIBRATION_EDGES = (0.0, 0.4, 0.5, 0.6, 1.01)
# Under så mange udfald i HVER klasse kan en hit-rate ikke skelnes fra en
# klassifikator der altid svarer det samme.
_MIN_PER_CLASS = 5
_HEADLINE_METRIC = "tick_quality.avg"
_PRODUCERS = {
    "tick_quality.avg": "self_model_predictive",
    "budget.rounds_per_run": "budget_experience_bridge",
}


def _producer_for(metric: Any) -> str:
    return _PRODUCERS.get(str(metric), "unknown")


def _authoritative_outcome(p: dict[str, Any]) -> bool | None:
    """Var «metric > threshold» sandt? ``None`` = kan ikke afgøres.

    Nye records bærer ``outcome``. Ældre rekonstrueres kun fra det der blev
    afgjort på fuld præcision (``hit``+``predicted_above``, ``brier``+
    ``probability``); modsiger evidensen sig selv, er udfaldet ukendt. Det
    afrundede ``actual`` kan kun modsige — eller afgøre når det ligger klart
    væk fra tærsklen.
    """
    if "outcome" in p:
        value = p.get("outcome")
        return value if isinstance(value, bool) else None
    claims: set[bool] = set()
    hit, above = p.get("hit"), p.get("predicted_above")
    if isinstance(hit, bool) and isinstance(above, bool):
        claims.add(above if hit else not above)
    try:
        prob, brier = float(p.get("probability")), float(p.get("brier"))
    except (TypeError, ValueError):  # uden brier er den evidens blot fraværende
        pass
    else:
        fits = [o for o in (True, False) if abs(round((prob - o) ** 2, 4) - brier) < 1e-9]
        if not fits:
            return None
        if len(fits) == 1:  # p=0,5 giver samme brier for begge og siger intet
            claims.add(fits[0])
    try:
        diff = float(p.get("actual")) - float(p.get("threshold"))
    except (TypeError, ValueError):
        diff = None
    if len(claims) > 1:
        return None
    if claims:
        outcome = claims.pop()
        # ``actual`` er afrundet til 2 decimaler: ±0,005 er ikke en modsigelse.
        if diff is not None and ((outcome and diff < -0.005) or (not outcome and diff > 0.005)):
            return None
        return outcome
    if diff is None or abs(diff) <= 0.005:
        return None
    return diff > 0


def _calibration(scored: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Kalibrering: passerer den udtalte sandsynlighed med virkeligheden?

    For hver bøtte: hvor mange, hvad sagde vi i gennemsnit, og hvor ofte var
    udsagnet faktisk sandt. Predicted 0.6 og observed 0.2 er overmod — den
    slags selvindsigt giver en hit-rate ikke.
    """
    out: list[dict[str, Any]] = []
    for lo, hi in zip(_CALIBRATION_EDGES, _CALIBRATION_EDGES[1:]):
        bucket: list[tuple[float, float]] = []
        for p in scored:
            outcome = _authoritative_outcome(p)
            try:
                prob = float(p.get("probability"))
            except (TypeError, ValueError):  # uden sandsynlighed er der intet at kalibrere
                continue
            if outcome is not None and lo <= prob < hi:
                bucket.append((prob, 1.0 if outcome else 0.0))
        if not bucket:
            continue
        n = len(bucket)
        out.append({
            "bin": f"{lo:.2f}-{min(hi, 1.0):.2f}",
            "n": n,
            "predicted": round(sum(b[0] for b in bucket) / n, 3),
            "observed": round(sum(b[1] for b in bucket) / n, 3),
        })
    return out


def _overlap(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Hvor meget deler de målte vinduer? 30 records er ikke 30 uafhængige prøver."""
    windows: list[tuple[datetime, datetime]] = []
    for p in records:
        made = _parse_iso(p.get("made_at"))
        hours = _horizon(p)
        if made is None or hours is None:
            continue
        windows.append((made, made + timedelta(hours=hours)))
    windows.sort()
    independent = 0
    free_from: datetime | None = None
    for start, end in sorted(windows, key=lambda w: w[1]):
        if free_from is None or start >= free_from:
            independent += 1
            free_from = end
    shares = [
        max(0.0, (min(a[1], b[1]) - b[0]).total_seconds()) / (b[1] - b[0]).total_seconds()
        for a, b in zip(windows, windows[1:]) if b[1] > b[0]
    ]
    return {
        "windows": len(windows),
        "independent_windows": independent,
        "mean_overlap_with_previous": round(sum(shares) / len(shares), 3) if shares else None,
        "span_start": windows[0][0].isoformat() if windows else None,
        "span_end": max(w[1] for w in windows).isoformat() if windows else None,
    }


def _ratio(a: float, b: float) -> float | None:
    return round(a / b, 3) if b else None


def _evaluate(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Rullende målegrundlag for ÉN metric. Udefineret er ``None``, aldrig 0 eller 1."""
    invalid: dict[str, int] = {}
    valid: list[dict[str, Any]] = []
    for record in records:
        why = _invalid_reason(record)
        if why:
            invalid[why] = invalid.get(why, 0) + 1
        else:
            valid.append(record)
    pairs = [(p, _authoritative_outcome(p)) for p in valid]
    known = [(p, o) for p, o in pairs if o is not None][-_ACCURACY_N:]
    n = len(known)
    cm = {"tp": 0, "fp": 0, "tn": 0, "fn": 0}
    briers: list[float] = []
    for p, outcome in known:
        said = p["predicted_above"]
        cm[("t" if said == outcome else "f") + ("p" if said else "n")] += 1
        try:
            briers.append((float(p.get("probability")) - float(outcome)) ** 2)
        except (TypeError, ValueError):  # uden sandsynlighed har recorden ingen brier
            continue
    positive = cm["tp"] + cm["fn"]
    negative = cm["tn"] + cm["fp"]
    rate = positive / n if n else None
    accuracy = _ratio(cm["tp"] + cm["tn"], n)
    recall = _ratio(cm["tp"], positive)
    specificity = _ratio(cm["tn"], negative)
    margins = (cm["tp"] + cm["fp"]) * positive * negative * (cm["tn"] + cm["fn"])
    majority = round(max(positive, negative) / n, 3) if n else None
    overlap = _overlap([p for p, _ in known])
    sufficient = min(positive, negative) >= _MIN_PER_CLASS
    reasons: list[str] = []
    if not n:
        reasons.append("ingen afgjorte udfald")
    elif not sufficient:
        reasons.append(
            f"for lidt variation ({positive} positive / {negative} negative udfald)"
        )
    if n and accuracy <= majority:
        reasons.append(f"ikke bedre end konstant klassifikator ({majority})")
    interpretable = sufficient and not reasons
    if n and overlap["independent_windows"] < n:
        reasons.append(
            f"overlappende vinduer: {overlap['independent_windows']} uafhængige af {n}"
        )
    return {
        "n": n,
        "invalid_records": sum(invalid.values()),
        "invalid_reasons": invalid,
        "unknown_outcomes": len(pairs) - sum(1 for _, o in pairs if o is not None),
        "accuracy": accuracy,
        "brier": round(sum(briers) / len(briers), 4) if briers else None,
        "class_distribution": {
            "positive": positive, "negative": negative,
            "positive_rate": round(rate, 3) if rate is not None else None,
        },
        "confusion_matrix": cm,
        "precision": _ratio(cm["tp"], cm["tp"] + cm["fp"]),
        "recall": recall,
        "specificity": specificity,
        "balanced_accuracy": (
            round((recall + specificity) / 2, 3)
            if recall is not None and specificity is not None else None
        ),
        "mcc": (
            round((cm["tp"] * cm["tn"] - cm["fp"] * cm["fn"]) / math.sqrt(margins), 3)
            if margins else None
        ),
        # Baselines er beregnet på de samme udfald (bagklogt) — en streng målestok.
        "baselines": {
            "always_positive_accuracy": _ratio(positive, n),
            "always_negative_accuracy": _ratio(negative, n),
            "majority_accuracy": majority,
            "base_rate_brier": round(rate * (1 - rate), 4) if rate is not None else None,
            "coin_brier": 0.25,
        },
        "sufficient_variation": sufficient,
        "interpretable": interpretable,
        "caveat": "; ".join(reasons),
        "overlap": overlap,
        "calibration": _calibration([p for p, _ in known]),
    }


def score_predictions(min_age_hours: float = 24.0, *, persist: bool = True) -> dict[str, Any]:
    """Scor modne forudsigelser i deres eget adskilte fremtidsvindue.

    ``min_age_hours`` er bevaret for eksisterende kaldere, men er ikke
    autoritativ: for v2-records afgør ``made_at + horizon_hours`` hvornår en
    forudsigelse er moden. En forudsigelse der gælder en uge kan ikke scores
    efter et døgn.

    Returnerer accuracy (ramte vi retningen), Brier (hvor skarp sandsynligheden
    var) og kalibreringsbøtter. Begge er None når intet endnu er scoret.
    ``persist=False`` beregner samme resultat uden at gemme scoringer.
    Kan de ikke gemmes, er ``save_failed`` True, ``scored`` 0, og tallene
    gælder kun det der faktisk står i storen.

    Topniveauets tal gælder KUN ``tick_quality.avg``; hver metric/producent står
    for sig i ``by_metric``. ``scored`` er nye scoringer i dette kald, mens
    ``n``/``accuracy``/``brier`` er det samlede rullende grundlag.
    """
    with _store_lock() if persist else nullcontext():
        try:
            preds = _load_predictions()
        except Exception:
            preds = []
        if not isinstance(preds, list):
            preds = []

        now = datetime.now(UTC)
        newly_scored = 0
        new_by_metric: dict[str, int] = {}
        annotated = 0
        newly_void = 0
        pending = 0
        insufficient = 0

        for p in preds:
            try:
                if not isinstance(p, dict):
                    continue
                # v1 blev scoret mod næsten samme vindue som det den forudsagde ud
                # fra. Uanset om den gamle kørsel kaldte det et hit, er udfaldet
                # meningsløst — den erklæres void, også når den allerede står som
                # scoret, så historikken ikke kan læses som præcision.
                try:
                    version = int(p.get("v") or 1)
                except (TypeError, ValueError):
                    version = 1
                if version < _PRED_VERSION:
                    if not p.get("void"):
                        p["void"] = True
                        p["void_reason"] = (
                            "v1: forudsigelse og scoring delte vindue (tautologisk)"
                        )
                        newly_void += 1
                    continue
                if p.get("scored"):
                    if not p.get("void") and _invalid_reason(p):
                        continue  # isoleres i _evaluate; historikken omskrives ikke
                    # Additivt: ældre udfald stemples én gang; intet overskrives.
                    if "outcome" not in p and not p.get("void"):
                        outcome_value = _authoritative_outcome(p)
                        p["outcome"] = outcome_value
                        p["outcome_source"] = (
                            "unknown" if outcome_value is None else "reconstructed"
                        )
                        annotated += 1
                    continue
                outcome, detail = _score_record(p, now)
                if outcome == "pending":
                    pending += 1
                    continue
                if outcome == "insufficient":
                    insufficient += 1
                    continue
                p["scored"] = True
                if outcome != "void":
                    p["learned"] = False  # kvitteres af cyklussen når læringen er modtaget
                p["scored_at"] = now.isoformat()
                if outcome == "void":
                    p["void"] = True
                    p["void_reason"] = detail.get("void_reason", "")
                    newly_void += 1
                else:
                    p.update(detail)
                    newly_scored += 1
                    metric = str(p.get("metric") or "")
                    new_by_metric[metric] = new_by_metric.get(metric, 0) + 1
            except Exception as exc:  # skør enkelt-record forgifter aldrig hele scoringen
                logger.warning("self_model_predictive: record kunne ikke scores: %s", exc)
                continue

        save_failed = False
        if persist and (newly_scored or newly_void or annotated):
            save_failed = not _save_predictions(preds)
    if save_failed:
        # Intet blev kvitteret: meld kun det der allerede er varigt gemt.
        preds = _load_predictions()
        newly_scored, newly_void, new_by_metric = 0, 0, {}

    scored_v2: dict[str, list[dict[str, Any]]] = {}
    last_scored_at = ""
    legacy = 0
    for p in preds:
        try:
            if not isinstance(p, dict):
                continue
            current = int(p.get("v") or 1) >= _PRED_VERSION
            if p.get("void"):
                legacy += 0 if current else 1
            elif p.get("scored") and current:
                scored_v2.setdefault(str(p.get("metric") or ""), []).append(p)
                # Kun GEMTE scoringer: en forhåndsvisning har intet tidspunkt endnu.
                if persist or p.get("scored_at") != now.isoformat():
                    last_scored_at = max(last_scored_at, str(p.get("scored_at") or ""))
        except (TypeError, ValueError, OverflowError):  # skør enkelt-record holdes ude
            continue

    by_metric: dict[str, dict[str, Any]] = {}
    for metric, records in scored_v2.items():
        by_metric[metric] = {
            "producer": _producer_for(metric),
            "newly_scored": new_by_metric.get(metric, 0),
            **_evaluate(records),
        }
    head = by_metric.get(_HEADLINE_METRIC) or _evaluate([])
    return {
        "headline_metric": _HEADLINE_METRIC,
        "scored": newly_scored,
        "persisted": persist and not save_failed,
        "save_failed": save_failed,
        "accuracy": head["accuracy"],
        "n": head["n"],
        "brier": head["brier"],
        "calibration": head["calibration"],
        "interpretable": head["interpretable"],
        "caveat": head["caveat"],
        "by_metric": by_metric,
        "last_scored_at": last_scored_at or None,
        "void": newly_void,
        "legacy_excluded": legacy,
        "pending": pending,
        "insufficient": insufficient,
    }


def _unlearned() -> dict[str, list[str]]:
    """Gemte scoringer uden modtaget læring, pr. metric (identificeret ved ``made_at``)."""
    out: dict[str, list[str]] = {}
    for p in _load_predictions():
        if isinstance(p, dict) and p.get("learned") is False and not p.get("void"):
            out.setdefault(str(p.get("metric") or ""), []).append(str(p.get("made_at")))
    return out


def _mark_learned(metric: str, made_ats: list[str]) -> bool:
    with _store_lock():
        preds = _load_predictions()
        for p in preds:
            if (isinstance(p, dict) and p.get("learned") is False
                    and str(p.get("metric") or "") == metric and str(p.get("made_at")) in made_ats):
                p["learned"] = True
        return _save_predictions(preds)


def _learn_metric(metric: str, made_ats: list[str], stats: dict[str, Any]) -> bool:
    """Aflevér ÉN metrics nye udfald. Tallene er den metrics egne, aldrig en andens."""
    suffix = "" if metric == _HEADLINE_METRIC else f":{metric}"
    digest = hashlib.sha256("|".join([metric, *sorted(made_ats)]).encode()).hexdigest()[:24]
    delivered = _absorb(
        "self",
        f"prediction_accuracy{suffix}",
        {
            "metric": metric,
            "accuracy": stats.get("accuracy"),
            "n": stats.get("n"),
            "brier": stats.get("brier"),
            "interpretable": stats.get("interpretable"),
            "newly_scored": len(made_ats),
        },
        learn_key=f"self:prediction_accuracy{suffix}",
        learn_id=digest,
        flag_if=lambda v: (v.get("n") or 0) >= 5 and (
            (v.get("accuracy") is not None and v["accuracy"] < 0.4)
            or (v.get("brier") is not None and v["brier"] > 0.28)
        ),
        flag_reason="lav forudsigelses-præcision",
    )
    return bool(delivered) and _mark_learned(metric, made_ats)


def run_prediction_cycle(**_: Any) -> dict[str, object]:
    """Den ENE kontrollerede skrivevej: registrér → scor → gem → lær.

    Kører fra cadence-laget. Læring sker pr. metric og kun for scoringer der er
    verificeret gemt. En læring der ikke blev modtaget, prøves igen næste gang;
    en modtaget gentages ikke. Fejlet skrivning eller levering melder ``error``.
    """
    model = build_predictive_self_model(days=14)
    recorded = _maybe_record_from_model(model)
    result = score_predictions(persist=True)
    if result.get("save_failed"):
        return {"status": "error", "error": "scoringer blev ikke gemt", "newly_scored": 0}
    by_metric = result.get("by_metric") or {}
    failed: list[str] = []
    for metric, made_ats in _unlearned().items():
        if not _learn_metric(metric, made_ats, by_metric.get(metric) or {}):
            failed.append(metric)
    out: dict[str, object] = {
        "status": "ok",
        "newly_scored": int(result.get("scored") or 0),
        "newly_by_metric": {
            m: v["newly_scored"] for m, v in by_metric.items() if v.get("newly_scored")
        },
    }
    if failed:
        out.update(status="error", error=f"læring ikke kvitteret: {', '.join(sorted(failed))}")
    elif not recorded:
        out.update(status="error", error="ny prediktion blev ikke gemt")
    return out


def register_self_model_prediction_producer() -> None:
    """Registrér skrivevejen som cadence-producer (ingen ny daemon)."""
    from core.services.internal_cadence import ProducerSpec, register_producer

    register_producer(ProducerSpec(
        name="self_model_prediction",
        cooldown_minutes=30,
        visible_grace_minutes=0,
        run_fn=run_prediction_cycle,
    ))


def build_self_model_predictive_surface() -> dict[str, object]:
    """Mission Control surface — read-only meta-projection.

    Added during 2026-05-13 coverage push (system_cartographer dark-edge
    closure). Reports module presence so the cartographer registers it as
    observed. Specific state-readers added as the module evolves.

    2026-12-29: ren læsning. Scoring, persistens og læring ligger i
    ``run_prediction_cycle``; her vises kun hvad målegrundlaget siger.

    2026-11-12: loopet blev gjort falsificerbart. Fladen eksponerer nu også
    ``prediction_brier`` og ``prediction_calibration``, fordi en hit-rate
    alene ikke kan skelne «jeg gætter rigtigt» fra «jeg gætter sikkert».
    Self-safe: fejl → neutral.
    """
    surface: dict[str, object] = {
        "active": True,
        "mode": "self_model_predictive",
        "summary": "Module loaded; entry points available.",
        "authority": "derived-read-only",
    }
    try:
        acc = score_predictions(persist=False)
    except Exception:  # fladen skal kunne svare selv om grundlaget ikke kan læses
        acc = {"scored": 0, "accuracy": None, "n": 0}

    surface["prediction_accuracy"] = acc
    surface["prediction_brier"] = acc.get("brier")
    surface["prediction_calibration"] = acc.get("calibration") or []
    surface["prediction_by_metric"] = acc.get("by_metric") or {}
    surface["prediction_interpretable"] = bool(acc.get("interpretable"))
    # Forfaldne men endnu ikke gemte scoringer: vokser tallet, kører cyklussen ikke.
    surface["prediction_due_unscored"] = int(acc.get("scored") or 0)
    surface["summary"] = (
        f"hit-rate {acc.get('accuracy')} (n={acc.get('n')})"
        + (f" — {acc.get('caveat')}" if acc.get("caveat") else "")
    )
    return surface
