"""Goal reporter — fører systemets egne målinger tilbage til målet der bad om dem.

Baggrund (28/9-2026): to prio-100-mål stod urørt siden maj og juli — begge på
`progress_pct = 0`, med `updated_at` identisk med `created_at`. Ikke fordi
målingerne manglede: tick-kvalitet, heed-rate og decision-adherence regnes
allerede, flere steder i kodebasen. Men ingen af dem blev ført tilbage til det
mål der bad om dem.

Et mål der altid står på 0% ser neutralt ud og siger ingenting. Et mål der står
på 45% siger præcis hvad der halter. Rapportøren er den ledning.

Den læser de tre tal, skriver dem som én goal-update, og sætter `progress_pct`
efter målets EGNE kriterier. Er ét kriterium ikke opfyldt, er det det svageste
led der bestemmer — ikke gennemsnittet. Målet er ikke i mål før begge er det.

R2-kriteriet vejes på MÅL-aksen (`get_telemetry_summary`: heed_rate =
heeded/measurable over advarsler der bærer et `targets`), ikke på
tids-aksen. `measure_outcome_axis` matcher kun på tid (1:1) og rapporteres
derfor som «reaktion» ved siden af — den tæller ikke i scoren.

Er heed-raten ikke målbar (measurable_total == 0), måles kriteriet i stedet på
readback-aksen — samme spørgsmål, stillet til de hændelser der bærer en sti.
Uden den fallback stod målet fast: målt 13/12-2026 havde gaten nul målbare
advarsler i hvert vindue, mens readback-aksen målte 21,8 %. Hvilken akse der
gav tallet bæres videre som `coverage_axis`, så noten kan sige det.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

logger = logging.getLogger(__name__)

# Reporterens kanoniske sammenligningsvindue er de seneste syv døgn for både
# tick og dækning, svarende til den ugentlige reporterkadence. Andre vinduer
# kan undersøges eksplicit, men må ikke præsenteres som den ugentlige måling.
DEFAULT_WINDOW_DAYS = 7
# Tærsklerne scorer målets kriterier. Det GÆLDENDE krav er det scorerne her
# måler (se SCORING_AXES): tick-kvalitet ≥ TICK_TARGET og dækning ≥
# COVERAGE_TARGET. Målets DB-beskrivelse (oprettet 15/5-2026) lyder historisk
# "Tick-kvalitet skal op over 75. R2 heed-rate over 80%. Ingen lovniger uden
# opfølgning." — "heed-rate" i den tekst er en pensioneret akse (60-sekunders
# vinduet, afløst 10/12-2026 af c53c4cfc1) og er IKKE et gældende krav.
# «Ingen løfter uden opfølgning» er derimod stadig et reelt krav; det har kun
# ingen akse endnu (nærmeste instrument: HOLLOW_TARGET) og må ikke slettes for
# at få teksten til at passe til det målbare.
# Skifter en akse eller tærskel, skifter scoring_axes_fingerprint(), og
# testen der pinner REVIEWED_AXES_FINGERPRINT fejler, til målteksten er
# gennemgået og konstanten opdateret bevidst.
TICK_TARGET = 75.0
COVERAGE_TARGET = 80.0
# Tredje akse (side-5793a8d040): andelen af løfte-vagtens tvungne runder der
# endte med NUL værktøjskald. Omvendt retning — lavere er bedre. Sammenlignelig
# baseline er 25/265 tvungne runder (9,4 %, 4-11/12); 30/273 medtog også
# ikke-tvungne. Målet er sat til 5 % som første ambition.
HOLLOW_TARGET = 5.0
ADHERENCE_TARGET = 80.0
# Selv-prediktion: hit-raten tæller først ved n >= modulets egen flag-grænse
# (self_model_predictive.PRED_FLAG_MIN_N); kravet er modulets egen lav-grænse (40 %).
PREDICTION_TARGET = 40.0
PREDICTION_MIN_N = 5

# Målet findes på titel-fragment frem for et hardcodet id, så en genskabelse af
# målet ikke gør rapportøren tavs uden at nogen opdager det.
GOAL_TITLE_FRAGMENT = "Bevis pålidelighed"

# Instrumentets egen kriterieliste: (kriterium, akse, tærskel). Kilden til hvad
# målteksten må love om de scorede led.
SCORING_AXES: tuple[tuple[str, str, float], ...] = (
    ("tick-kvalitet", "tick_score", TICK_TARGET),
    ("dækning", "coverage(heed→readback)", COVERAGE_TARGET),
    ("tomme løfter", "hollow_promise", HOLLOW_TARGET),
    ("adherence", "decision_adherence", ADHERENCE_TARGET),
    ("selv-prediktion", "self_prediction", PREDICTION_TARGET),
)
# Aksen/tærsklerne målteksten sidst blev gennemgået mod. Opdatér KUN efter at
# have læst goal.description igennem (db_goals.update_goal_fields).
REVIEWED_AXES_FINGERPRINT = (
    "tick-kvalitet:tick_score:75|dækning:coverage(heed→readback):80|"
    "tomme løfter:hollow_promise:5|adherence:decision_adherence:80|"
    "selv-prediktion:self_prediction:40"
)
# Begreber målteksten ikke må kræve som gældende, fordi aksen er pensioneret.
RETIRED_AXIS_TERMS: tuple[str, ...] = ("heed-rate", "heed_rate", "heedrate")


def scoring_axes_fingerprint() -> str:
    """Stabil streng over (kriterium, akse, tærskel) — ændres ved akseskift."""
    return "|".join(f"{n}:{a}:{t:g}" for n, a, t in SCORING_AXES)


def description_drift(description: str | None) -> list[str]:
    """Pensionerede akse-begreber som beskrivelsen stadig kræver. Tom = ingen drift."""
    text = (description or "").lower()
    return [t for t in RETIRED_AXIS_TERMS if t in text]


def _criterion_fulfilment(measured: float | None, target: float) -> float | None:
    """Hvor stor en del af kriteriet er opfyldt — kappet ved 1.0.

    None betyder "ingen måling", ikke "opfyldt". Kalderen skal kunne skelne
    mellem *målt og god* og *ikke målt* — ellers ville et tavst instrument
    ligne en fuldført opgave.
    """
    if measured is None:
        return None
    try:
        return min(1.0, max(0.0, float(measured) / float(target)))
    except (TypeError, ValueError):  # ikke et tal — behandles som «ingen måling»
        return None


def measure_hollow_promise_axis(*, days: int = DEFAULT_WINDOW_DAYS) -> dict[str, Any]:
    """Andel tvungne løfte-runder (forced=1) der endte uløst med tool_calls=0.

    Kun events med forced=1 tæller — i både tæller og nævner — så aksen ikke
    kan opfyldes af støj fra ikke-tvungne runder. Rate er None uden data.
    """
    import json as _json
    from datetime import UTC, datetime, timedelta

    out: dict[str, Any] = {"rate": None, "empty": 0, "forced": 0, "error": None}
    cutoff = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    try:
        from core.runtime.db import connect

        with connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM events WHERE kind = "
                "'runtime.hollow_promise_outcome' AND created_at >= ?",
                (cutoff,),
            ).fetchall()
    except Exception as exc:
        out["error"] = str(exc) or exc.__class__.__name__
        return out
    for (payload_json,) in rows:
        try:
            payload = _json.loads(payload_json or "{}")
        except (ValueError, TypeError):  # ikke-JSON payload kan ikke bære en dom — springes over
            continue
        if not isinstance(payload, dict) or not payload.get("forced"):
            continue
        out["forced"] += 1
        if not payload.get("resolved") and int(payload.get("tool_calls") or 0) == 0:
            out["empty"] += 1
    if out["forced"]:
        out["rate"] = out["empty"] / out["forced"]
    return out


def _find_goal(*, title_fragment: str) -> dict[str, Any] | None:
    """Slå det aktive mål op hvis titel indeholder fragmentet."""
    from core.runtime.db_goals import list_goals

    for g in list_goals(status="active", limit=100):
        if title_fragment.lower() in str(g.get("title") or "").lower():
            return g
    return None


def measure_dedup_heed_axis(*, days: int = DEFAULT_WINDOW_DAYS) -> dict[str, Any]:
    """Heed-dækning dedupliceret pr. (dag, mål), med run-adskillelse.

    Et mål tælles højst én gang pr. døgn i nævner og tæller (målt 23/12-2026:
    rå 8/25 = 32 % mod 2/11 = 18 %, fordi gentagne læsninger af samme fil blev
    talt som selvstændige beslutninger). Et heed tæller kun når det kom fra et
    ANDET run end det der producerede anbefalingen. Forvarmning og flader
    uden et producent-run udelades. Mangler kun heedets id, er det uverificerbart.
    """
    from core.services import verification_gate_telemetry as vgt
    from core.services.verification_surface_attribution import surface_producer

    cutoff = datetime.now(UTC) - timedelta(hours=days * 24)
    # (dag, mål) -> "heeded" | "unverifiable" | "same_run" | "open"
    rank = {"open": 0, "same_run": 1, "unverifiable": 2, "heeded": 3}
    cells: dict[tuple[str, str], str] = {}
    excluded_surfaces = 0
    for s in vgt._load().get("surfaces", []):
        try:
            s_at = datetime.fromisoformat(str(s.get("at", "")))
        except ValueError:
            # Post uden gyldig tidsstempel kan ikke placeres i et døgn — springes over.
            continue
        if s_at < cutoff:
            continue
        targets = vgt._measurable_targets(s.get("targets"))
        if not targets:
            continue
        produced = surface_producer(s)
        if not produced:
            excluded_surfaces += 1
            continue
        state = "open"
        if s.get("heeded_by"):
            heeder = str(s.get("heeded_run_id") or "").strip()
            if not heeder:
                state = "unverifiable"
            elif produced == heeder:
                state = "same_run"
            else:
                state = "heeded"
        day = s_at.date().isoformat()
        for t in {vgt._norm_target(t) for t in targets}:
            key = (day, t)
            if key not in cells or rank[state] > rank[cells[key]]:
                cells[key] = state
    measurable = len(cells)
    heeded = sum(v == "heeded" for v in cells.values())
    return {
        "measurable": measurable,
        "excluded_surfaces": excluded_surfaces,
        "heeded": heeded,
        "same_run": sum(v == "same_run" for v in cells.values()),
        "unverifiable": sum(v == "unverifiable" for v in cells.values()),
        "rate": round(heeded / measurable, 3) if measurable else None,
    }


def collect_metrics(*, days: int = DEFAULT_WINDOW_DAYS) -> dict[str, Any]:
    """Læs tallene. Et manglende tal bliver None.

    Adherence og selv-prediktion er selvstændige akser i målets score.
    """
    tick_score: float | None = None
    adherence: float | None = None
    prediction_accuracy: float | None = None
    prediction_n = 0
    summary: dict[str, Any] = {}
    coverage_error: str | None = None

    try:
        from core.services.agent_self_evaluation import (
            decision_adherence_summary,
            tick_quality_summary,
        )

        from core.services.agent_self_evaluation import summary_level

        # % af rubrikkens max uden nyhed — sammenligner ikke rubrik 1- og 2-tal
        tick_score = summary_level(tick_quality_summary(days=days) or {}, "avg")
        adherence = (decision_adherence_summary() or {}).get("score")
    except Exception as exc:  # pragma: no cover — defensiv, kilden er ekstern
        logger.warning("goal_reporter: selv-evaluering kunne ikke læses: %s", exc)

    try:
        from core.services.self_model_predictive import score_predictions

        # Metrics and dry runs must not persist prediction scoring as a side effect.
        _pred = score_predictions(persist=False) or {}
        prediction_accuracy = _pred.get("accuracy")
        prediction_n = int(_pred.get("n") or 0)
    except Exception as exc:  # pragma: no cover — defensiv, kilden er ekstern
        logger.warning("goal_reporter: selv-prediktion kunne ikke læses: %s", exc)

    # Dækningen dømmes på MÅL-aksen: heed_rate = heeded/measurable, hvor begge
    # tæller advarsler der bærer et `targets`. Er measurable_total == 0, findes
    # der ingen målbar advarsel, og raten er None — ikke 0 og ikke 1.
    # (13/12-2026: kilden var før udfaldsaksen, som matcher på TID 1:1 og derfor
    # målte reaktion, ikke kontrol.)
    try:
        from core.services.verification_gate_telemetry import get_telemetry_summary

        summary = get_telemetry_summary(hours=days * 24) or {}
    except Exception as exc:  # pragma: no cover — defensiv, kilden er ekstern
        coverage_error = str(exc) or exc.__class__.__name__
        logger.warning("goal_reporter: telemetri kunne ikke læses: %s", exc)

    # Tids-aksen er nu SEKUNDÆR: den siger om der kom et verify-kald i nærheden,
    # ikke om det gjaldt advarslen. Den rapporteres som «reaktion», aldrig som
    # dækning. Ingen try her: den håndterer selv db- og importfejl
    # (rate=None + error), og alt andet skal larme hos kalderen.
    from core.services.verification_gate_telemetry import measure_outcome_axis

    outcome = measure_outcome_axis(hours=days * 24)

    # Readback-aksen maaler det kriteriet hedder, paa de haendelser der baerer
    # en sti. Den taeler IKKE i scoren — den rapporteres ved siden af, fordi
    # gatens egen naevner bestaar af bash-mutationer uden maal (maalt 12/12).
    from core.services.verification_gate_telemetry import measure_readback_axis

    readback = measure_readback_axis(hours=days * 24)

    # Daekningen skal kunne antage en vaerdi, ellers staar maalet fast for evigt.
    # Gatens heed-rate kraever advarsler der baerer et `targets`, og den pulje er
    # tom pr. konstruktion: fil-mutationer ankommer selv-verificerede, og
    # bash-mutationer baerer ikke en sti (maalt 13/12-2026: measurable_total = 0
    # i hvert vindue, 0 af 465 surfaces med targets). Er heed-raten ikke
    # maalbar, maales kriteriet paa readback-aksen — den stiller praecis det
    # spoergsmaal kriteriet hedder, paa de haendelser der baerer en sti.
    measurable_total = summary.get("measurable_total") or 0
    raw_rate: float | None = summary.get("heed_rate")
    dedup: dict[str, Any] = {}
    try:
        dedup = measure_dedup_heed_axis(days=days)
    except Exception as exc:  # pragma: no cover — defensiv, kilden er ekstern
        logger.warning("goal_reporter: dedup-dækning kunne ikke måles: %s", exc)
    if measurable_total:
        # Dedup-raten bærer scoren; den rå rate beholdes som eget felt.
        # Rå diagnostik må ikke give kredit, når alle flader blev udeladt.
        coverage_rate: float | None = (
            dedup["rate"] if dedup.get("measurable") or dedup.get("excluded_surfaces") else raw_rate
        )
        coverage_axis: str | None = "heed"
    elif readback.get("rate_window", readback.get("rate")) is not None:
        coverage_rate = readback.get("rate_window", readback.get("rate"))
        coverage_axis = (
            "readback_60m" if readback.get("rate_window") is not None else "readback"
        )
    else:
        coverage_rate = None
        coverage_axis = None

    hollow = measure_hollow_promise_axis(days=days)

    return {
        "tick_score": tick_score,
        "hollow_rate": hollow["rate"],
        "hollow_empty": hollow["empty"],
        "hollow_forced": hollow["forced"],
        "coverage_rate": coverage_rate,
        "coverage_rate_raw": raw_rate,
        "coverage_dedup_measurable": dedup.get("measurable"),
        "coverage_excluded_surfaces": dedup.get("excluded_surfaces"),
        "coverage_dedup_heeded": dedup.get("heeded"),
        "coverage_dedup_same_run": dedup.get("same_run"),
        "coverage_dedup_unverifiable": dedup.get("unverifiable"),
        "coverage_axis": coverage_axis,
        "coverage_measurable": summary.get("measurable_total"),
        "coverage_heeded": summary.get("heeded_total"),
        "coverage_error": coverage_error,
        "reaction_rate": outcome["rate"],
        "reaction_verified": outcome["verified"],
        "reaction_surfaces": outcome["surfaces"],
        "reaction_error": outcome.get("error"),
        "reaction_60s_rate": summary.get("reaction_60s_rate"),
        "adherence": adherence,
        "prediction_accuracy": prediction_accuracy,
        "prediction_n": prediction_n,
        "readback_rate": readback["rate"],
        "readback_hits": readback["read_back"],
        "readback_mutations": readback["with_path"],
        "readback_error": readback.get("error"),
        "readback_rate_strict": readback.get("rate"),
        "readback_window_hits": readback.get("read_back_window"),
        "readback_window_minutes": readback.get("window_minutes", 60),
        "readback_attempts_blocked": readback.get("attempts_blocked"),
        "readback_by_test_run": readback.get("read_back_by_test_run"),
        "readback_verified_any": readback.get("verified_any"),
        "readback_residual": readback.get("residual"),
        "readback_rate_with_test": readback.get("rate_with_test"),
        "readback_rate_residual": readback.get("rate_residual"),
        "window_days": days,
    }


def compute_progress(
    *,
    tick_score: float | None,
    coverage_rate: float | None,
    hollow_rate: float | None = None,
    adherence: float | None = None,
    prediction_accuracy: float | None = None,
    prediction_n: int = 0,
    window_days: int = DEFAULT_WINDOW_DAYS,
) -> dict[str, Any]:
    """progress_pct + de enkelte kriterier. Svageste MÅLTE led bestemmer.

    `coverage_rate` er 0..1 og ganges op til procent; `adherence` er allerede
    0..100; `prediction_accuracy` er 0..1 og tæller kun ved n >= PREDICTION_MIN_N.

    `hollow_rate` (0..1, valgfri) er tredje akse: andel tomme løfter. Lavere er
    bedre, så opfyldelsen er target/målt (kappet ved 1). None = umålt: leddet står
    i `parts` med measured=None og i `unmeasured` (tavst instrument ≠ opfyldt akse).

    Et led uden måling trækker ikke hele scoren til None — de målte led afgør,
    og None-leddene står i `unmeasured`. Tick-kvalitet alene bærer aldrig
    målet, og manglende tick-kvalitet, adherence eller dækning kapper scoren
    ved 99, så et umålt krav ikke kan afslutte målet.
    """
    pred_counts = prediction_accuracy is not None and int(prediction_n or 0) >= PREDICTION_MIN_N
    parts: list[dict[str, Any]] = [
        {
            "name": "tick-kvalitet",
            "measured": None if tick_score is None else round(float(tick_score), 1),
            "target": TICK_TARGET,
            "unit": "/100",
            "window_days": window_days,
        },
        {
            "name": "dækning",
            "measured": None if coverage_rate is None else round(float(coverage_rate) * 100, 1),
            "target": COVERAGE_TARGET,
            "unit": "%",
            "window_days": window_days,
        },
    ]

    parts.append({
        "name": "tomme løfter",
        "measured": None if hollow_rate is None else round(float(hollow_rate) * 100, 1),
        "target": HOLLOW_TARGET,
        "unit": "%",
        "lower_is_better": True,
        "window_days": window_days,
    })

    parts.extend([
        {
            "name": "adherence",
            "measured": None if adherence is None else round(float(adherence), 1),
            "target": ADHERENCE_TARGET,
            "unit": "%",
            "window_days": window_days,
        },
        {
            "name": "selv-prediktion",
            "measured": round(float(prediction_accuracy) * 100, 1) if pred_counts else None,
            "target": PREDICTION_TARGET,
            "unit": "%",
            "n": int(prediction_n or 0),
            "min_n": PREDICTION_MIN_N,
            "window_days": window_days,
        },
    ])

    fulfilments: list[float] = []
    for p in parts:
        if p.get("lower_is_better"):
            m = p["measured"]
            if m is None:
                f = None
            else:
                f = 1.0 if m <= p["target"] else p["target"] / m
        else:
            f = _criterion_fulfilment(p["measured"], p["target"])
        p["fulfilment"] = f
        if f is not None:
            fulfilments.append(f)

    cov_or_adh = coverage_rate is not None or adherence is not None
    progress: int | None = round(100 * min(fulfilments)) if fulfilments and cov_or_adh else None
    if progress is not None and (tick_score is None or adherence is None or coverage_rate is None):
        progress = min(progress, 99)
    # Selv-prediktionen er et valgfrit led: ikke-målt tæller ikke som mangel.
    unmeasured = [
        p["name"] for p in parts if p["fulfilment"] is None and p["name"] != "selv-prediktion"
    ]
    measured_parts = [p for p in parts if p["fulfilment"] is not None]
    weakest = (
        min(measured_parts, key=lambda p: p["fulfilment"])["name"]
        if measured_parts
        else None
    )
    return {
        "progress_pct": progress,
        "parts": parts,
        "weakest": weakest,
        "unmeasured": unmeasured,
    }


def _format_note(metrics: dict[str, Any], progress: dict[str, Any]) -> str:
    """Én kort note til update-loggen — tallene, ikke fortællingen om dem."""
    days = metrics.get("window_days", DEFAULT_WINDOW_DAYS)
    if days == DEFAULT_WINDOW_DAYS:
        lines = [f"Ugentlig måling (rullende vindue {days} d):"]
    else:
        lines = [f"Måling (rullende vindue {days} d; standard {DEFAULT_WINDOW_DAYS} d):"]
    measurable = metrics.get("coverage_measurable")
    for p in progress["parts"]:
        if p["measured"] is None:
            basis = ""
            if p["name"] == "dækning":
                basis = f" — {measurable or 0} målbare advarsler i vinduet"
                if not measurable:
                    basis += " (targets mangler)"
            if p["name"] == "selv-prediktion":
                basis = f" — n={p.get('n', 0)} < {p.get('min_n', PREDICTION_MIN_N)}, tæller ikke"
            lines.append(
                f"- {p['name']}: ingen måling{basis} (mål ≥{p['target']:g}{p['unit']})"
            )
            continue
        if p.get("lower_is_better"):
            ok = "✓" if p["measured"] <= p["target"] else "✗"
            lines.append(
                f"- {p['name']}: {p['measured']:g}{p['unit']} (mål ≤{p['target']:g}"
                f"{p['unit']}) {ok} — {metrics.get('hollow_empty')}/"
                f"{metrics.get('hollow_forced')} tvungne runder uden værktøjskald"
            )
            continue
        ok = "✓" if p["measured"] >= p["target"] else "✗"
        basis = ""
        if p["name"] == "dækning" and measurable:
            basis = (
                f" — {metrics.get('coverage_heeded')}/{measurable} "
                f"målbare advarsler heedet"
            )
            if metrics.get("coverage_dedup_measurable"):
                basis += (
                    f"; dedup pr. (dag, mål): {metrics.get('coverage_dedup_heeded')}/"
                    f"{metrics['coverage_dedup_measurable']}"
                    f" (rå {(metrics.get('coverage_rate_raw') or 0) * 100:.1f}%, "
                    f"{metrics.get('coverage_dedup_unverifiable') or 0} ikke-verificerbare)"
                )
        elif p["name"] == "dækning" and metrics.get("coverage_axis") == "readback_60m":
            basis = (
                f" — readback inden for {metrics.get('readback_window_minutes', 60)} min: "
                f"{metrics.get('readback_window_hits')}/{metrics.get('readback_mutations')} "
                f"gennemførte skrivninger; samme kørsel "
                f"{(metrics.get('readback_rate_strict') or 0) * 100:.1f}%; "
                f"{metrics.get('readback_attempts_blocked') or 0} blokerede forsøg er ikke talt med"
            )
            # To kanaler mere maales, men de bærer IKKE scoren: en pytest-koersel
            # i samme run er en proxy (den beviser at ændringen gik ind i en
            # verifikationsloekke, ikke at filen blev assertet). Naar residualet
            # er det handlede tal, skal det staa i noten — ikke i procenten.
            _wt = metrics.get("readback_rate_with_test")
            _res = metrics.get("readback_residual")
            _resr = metrics.get("readback_rate_residual")
            if _wt is not None:
                _res_txt = "—" if _resr is None else f"{_resr * 100:.1f}%"
                basis += (
                    f"; med test-kanalen {_wt * 100:.1f}%"
                    f"; residual {_res} skrivninger ({_res_txt})"
                    " — proxien tæller ikke i scoren"
                )
        elif p["name"] == "dækning" and metrics.get("coverage_axis") == "readback":
            basis = (
                f" — målt på readback-aksen (samme kørsel): "
                f"{metrics.get('readback_hits')}/{metrics.get('readback_mutations')} "
                f"filmutationer, fordi gaten har 0 målbare advarsler"
            )
        lines.append(
            f"- {p['name']}: {p['measured']:g}{p['unit']} "
            f"(mål ≥{p['target']:g}{p['unit']}) {ok}{basis}"
        )
    if metrics.get("coverage_error"):
        lines.append(f"- dækningsmåling fejlede: {metrics['coverage_error']}")
    rb = metrics.get("readback_rate")
    if rb is not None and metrics.get("coverage_axis") not in ("readback", "readback_60m"):
        lines.append(
            f"- sti-match readback: {rb * 100:.1f}% "
            f"({metrics.get('readback_hits')}/{metrics.get('readback_mutations')} "
            f"filmutationer, mål ≥{COVERAGE_TARGET:g}%) — tæller ikke i scoren"
        )
    reaction = metrics.get("reaction_rate")
    surfaces = metrics.get("reaction_surfaces")
    if reaction is not None:
        lines.append(
            f"- reaktion (tids-matched 1:1): {reaction * 100:.1f}% "
            f"({metrics.get('reaction_verified')}/{surfaces} advarsler) "
            f"— tæller ikke, matcher ikke på mål"
        )
    elif surfaces is not None:
        lines.append(
            f"- reaktion (tids-matched 1:1): 0 af {surfaces} advarsler "
            f"— tæller ikke, matcher ikke på mål"
        )
    if metrics.get("reaction_error"):
        lines.append(f"- reaktionsmåling fejlede: {metrics['reaction_error']}")
    latency = metrics.get("reaction_60s_rate")
    if latency is not None:
        lines.append(f"- latens ≤60 s: {latency * 100:.1f}% (tæller ikke)")
    if progress["progress_pct"] is not None and progress.get("weakest"):
        lines.append(
            f"→ {progress['progress_pct']}% — sat af det svageste led: {progress['weakest']}"
        )
    if progress.get("unmeasured") and progress["progress_pct"] is not None:
        lines.append(
            "→ regnet over målte led; ikke målt: " + ", ".join(progress["unmeasured"])
        )
    if progress["progress_pct"] is None:
        lines.append(
            "→ ingen ny score: hverken dækning eller adherence målt, "
            "procenten står uændret"
        )
    return "\n".join(lines)


def report_goal_metrics(
    *,
    days: int = DEFAULT_WINDOW_DAYS,
    dry_run: bool = False,
    goal_title_fragment: str = GOAL_TITLE_FRAGMENT,
) -> dict[str, Any]:
    """Mål, skriv til målet, returnér hvad der skete. Aldrig stille."""
    metrics = collect_metrics(days=days)
    progress = compute_progress(
        tick_score=metrics["tick_score"],
        coverage_rate=metrics["coverage_rate"],
        hollow_rate=metrics.get("hollow_rate"),
        adherence=metrics.get("adherence"),
        prediction_accuracy=metrics.get("prediction_accuracy"),
        prediction_n=metrics.get("prediction_n") or 0,
        window_days=metrics.get("window_days", days),
    )
    note = _format_note(metrics, progress)

    goal = _find_goal(title_fragment=goal_title_fragment)
    if goal is None:
        return {
            "status": "error",
            "error": f"intet aktivt mål matcher '{goal_title_fragment}'",
            "metrics": metrics,
            "progress": progress,
            "note": note,
        }

    goal_measured = goal.get("progress_measured", 1) not in (0, False)
    # Et mål i tilstanden «ikke målt» har intet tal at regne et delta fra.
    current = int(goal.get("progress_pct") or 0) if goal_measured else 0
    shown_from = current if goal_measured else None
    new = progress["progress_pct"]
    axis = metrics.get("coverage_axis")

    from core.runtime.db_goals import _last_axis

    prev_axis = _last_axis(goal["goal_id"])
    # Akse-skift (målt 13/12-2026): 20 → 27 → 55 → 56 på 65 minutter kom fra tre
    # omdefineringer af nævneren, ikke fra ændret adfærd. Et delta hen over et
    # skift er derfor ikke et fremskridt: tallet sættes absolut, og springet
    # navngives i noten, så loggen ikke påstår en bevægelse der ikke skete.
    axis_skift = bool(prev_axis and axis and prev_axis != axis)

    delta = None if new is None or axis_skift else new - current
    absolute = new if axis_skift else None
    if axis_skift:
        note = (
            f"AKSE SKIFTET: {prev_axis} → {axis}. Springet {current}% → {new}% er en "
            "omdefineret nævner, ikke adfærd — derfor intet delta.\n" + note
        )

    if dry_run:
        return {
            "status": "ok",
            "dry_run": True,
            "goal_id": goal["goal_id"],
            "from_progress": shown_from,
            "to_progress": new,
            "note": note,
            "metrics": metrics,
            "axis": axis,
            "prev_axis": prev_axis,
            "axis_skift": axis_skift,
        }

    from core.runtime.db_goals import append_goal_update

    updated = append_goal_update(
        goal_id=goal["goal_id"],
        note=note,
        progress_delta=delta,
        absolute_progress=absolute,
        measured=new is not None,
        axis=axis,
        source="goal_reporter",
    )
    return {
        "status": "ok",
        "goal_id": goal["goal_id"],
        "from_progress": shown_from,
        "to_progress": new,
        "delta": delta,
        "note": note,
        "metrics": metrics,
        "progress_pct_after": (updated or {}).get("progress_pct"),
        "progress_measured_after": (updated or {}).get("progress_measured"),
        "axis": axis,
        "prev_axis": prev_axis,
        "axis_skift": axis_skift,
    }
