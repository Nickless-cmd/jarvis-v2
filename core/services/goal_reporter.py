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
from typing import Any

logger = logging.getLogger(__name__)

# Målets egne kriterier, ordret fra beskrivelsen:
#   "Tick-kvalitet skal op over 75. R2 heed-rate over 80%."
# R2-tærsklen gælder nu dækningen: andelen af advarsler der blev verificeret.
TICK_TARGET = 75.0
COVERAGE_TARGET = 80.0

# Målet findes på titel-fragment frem for et hardcodet id, så en genskabelse af
# målet ikke gør rapportøren tavs uden at nogen opdager det.
GOAL_TITLE_FRAGMENT = "Bevis pålidelighed"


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


def _find_goal(*, title_fragment: str) -> dict[str, Any] | None:
    """Slå det aktive mål op hvis titel indeholder fragmentet."""
    from core.runtime.db_goals import list_goals

    for g in list_goals(status="active", limit=100):
        if title_fragment.lower() in str(g.get("title") or "").lower():
            return g
    return None


def collect_metrics(*, days: int = 7) -> dict[str, Any]:
    """Læs tallene. Et manglende tal bliver None.

    Adherence hører ikke til dette måls kriterier, men måles med her fordi det
    mål der bar det (trust-målet) blev lukket 28/9. Tallet skal ikke forsvinde
    sammen med målet.
    """
    tick_score: float | None = None
    adherence: float | None = None
    summary: dict[str, Any] = {}
    coverage_error: str | None = None

    try:
        from core.services.agent_self_evaluation import (
            decision_adherence_summary,
            tick_quality_summary,
        )

        tick_score = (tick_quality_summary(days=days) or {}).get("avg_score")
        adherence = (decision_adherence_summary() or {}).get("score")
    except Exception as exc:  # pragma: no cover — defensiv, kilden er ekstern
        logger.warning("goal_reporter: selv-evaluering kunne ikke læses: %s", exc)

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
    if measurable_total:
        coverage_rate: float | None = summary.get("heed_rate")
        coverage_axis: str | None = "heed"
    elif readback.get("rate_window", readback.get("rate")) is not None:
        coverage_rate = readback.get("rate_window", readback.get("rate"))
        coverage_axis = (
            "readback_60m" if readback.get("rate_window") is not None else "readback"
        )
    else:
        coverage_rate = None
        coverage_axis = None

    return {
        "tick_score": tick_score,
        "coverage_rate": coverage_rate,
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


def compute_progress(*, tick_score: float | None, coverage_rate: float | None) -> dict[str, Any]:
    """progress_pct + de enkelte kriterier. Svageste led bestemmer.

    `coverage_rate` kommer som 0..1 fra udfaldsaksen og ganges op til procent.
    Er den None, er progress_pct None: tick-kvalitet alene må ikke bære målet.
    """
    parts: list[dict[str, Any]] = [
        {
            "name": "tick-kvalitet",
            "measured": None if tick_score is None else round(float(tick_score), 1),
            "target": TICK_TARGET,
            "unit": "/100",
        },
        {
            "name": "dækning",
            "measured": None if coverage_rate is None else round(float(coverage_rate) * 100, 1),
            "target": COVERAGE_TARGET,
            "unit": "%",
        },
    ]

    fulfilments: list[float] = []
    for p in parts:
        f = _criterion_fulfilment(p["measured"], p["target"])
        p["fulfilment"] = f
        if f is not None:
            fulfilments.append(f)

    progress = (
        None if coverage_rate is None else round(100 * min(fulfilments))
    )
    measured_parts = [p for p in parts if p["fulfilment"] is not None]
    weakest = (
        min(measured_parts, key=lambda p: p["fulfilment"])["name"]
        if measured_parts
        else None
    )
    return {"progress_pct": progress, "parts": parts, "weakest": weakest}


def _format_note(metrics: dict[str, Any], progress: dict[str, Any]) -> str:
    """Én kort note til update-loggen — tallene, ikke fortællingen om dem."""
    days = metrics.get("window_days", 7)
    lines = [f"Ugentlig måling (vindue {days} d):"]
    measurable = metrics.get("coverage_measurable")
    for p in progress["parts"]:
        if p["measured"] is None:
            basis = ""
            if p["name"] == "dækning":
                basis = f" — {measurable or 0} målbare advarsler i vinduet"
                if not measurable:
                    basis += " (targets mangler)"
            lines.append(
                f"- {p['name']}: ingen måling{basis} (mål ≥{p['target']:g}{p['unit']})"
            )
            continue
        ok = "✓" if p["measured"] >= p["target"] else "✗"
        basis = ""
        if p["name"] == "dækning" and measurable:
            basis = (
                f" — {metrics.get('coverage_heeded')}/{measurable} "
                f"målbare advarsler heedet"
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
    adh = metrics.get("adherence")
    if adh is not None:
        lines.append(f"- decision-adherence: {adh:g}% (følger ikke målets kriterier)")
    if progress["progress_pct"] is not None and progress.get("weakest"):
        lines.append(
            f"→ {progress['progress_pct']}% — sat af det svageste led: {progress['weakest']}"
        )
    if progress["progress_pct"] is None:
        lines.append("→ ingen ny score: dækning ikke målt, procenten står uændret")
    return "\n".join(lines)


def report_goal_metrics(
    *,
    days: int = 7,
    dry_run: bool = False,
    goal_title_fragment: str = GOAL_TITLE_FRAGMENT,
) -> dict[str, Any]:
    """Mål, skriv til målet, returnér hvad der skete. Aldrig stille."""
    metrics = collect_metrics(days=days)
    progress = compute_progress(
        tick_score=metrics["tick_score"], coverage_rate=metrics["coverage_rate"]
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
