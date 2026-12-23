"""ExecutionBudgetProjection — kompakt, flag-styret budget-awareness (fase 2).

Tilstandsløs, read-only projektion over de EKSISTERENDE autoritative mekanismer:
``execution_budget`` (``run_tilstand``, ``resterende``, ``haarde_graenser``),
rundens loft og concurrency-modus. Ingen ny tæller, ingen ny DB-tabel og ingen
ændring af lofter — ``effektiv = min(adaptiv, hård)`` er urørt.

Flag: ``execution_budget_awareness_v1`` i runtime-state. Default OFF, så
baseline (10/5/2-noten og ``round_budget_notice``) er uændret indtil A/B/C/D-
målingen i fase 5 slår den til eksplicit.

Diff-gating: noten sendes kun når tallene faktisk ændrer sig siden sidste runde
i samme run — en uændret projektion gentages ikke (DSH-princippet: fold
tilstandsløst og injicér kun ændringen).

Leverancekravet er altid med i projektionen: ved knaphed prioriteres verifikation
og eksplicit dækning frem for nye læsninger, og turen må aldrig afsluttes med
uverificerede påstande eller hule løfter. Budgetbevidsthed må ikke føre til
for tidlig afslutning.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

#: Runtime-state nøgle for kill-switch. Default OFF = uændret baseline.
_FLAG_KEY = "execution_budget_awareness_v1"

#: Hvor mange runs hvis diff-signatur huskes i processen. Et run lever minutter.
_MAKS_RUNS = 64

# run_id -> seneste sendte projektions-signatur
_sidst_sendt: dict[str, tuple[Any, ...]] = {}

#: Leverancekravet — fast tekst, aldrig et tal der kan «løbe tør».
KNAP_POLITIK = (
    "Knaphed: prioritér verifikation og eksplicit dækning frem for nye "
    "læsninger; afslut aldrig med uverificerede påstande eller hule løfter."
)


def awareness_enabled() -> bool:
    """True kun ved eksplicit tilvalg ('on'/'1'/'true'/'yes'). Default OFF.

    En læse-fejl → False: kill-switchen kræver et eksplicit tilvalg for at
    slå til, så baseline aldrig ændres af en utilsigtet fejl.
    """
    try:
        from core.runtime.db import get_runtime_state_value
        raw = get_runtime_state_value(_FLAG_KEY)
    except Exception as exc:  # noqa: BLE001 — flag-læsning er rådgivning; fejl → default OFF
        logger.debug("execution_budget_projection: flag kunne ikke læses: %s", exc)
        return False
    if raw is None:
        return False
    return str(raw).strip().lower() in {"on", "1", "true", "yes"}


def _round_key_for(run_id: str, round_index: int) -> str:
    """Ledgerens runde-nøgle for den runde noten sendes i.

    ``laeg_rundens_noter`` får 0-baseret ``round_index``; visible-loopet mintede
    rundens identitet som ``<run_id>:round:<round_index+1>`` (samme som
    ``visible_tool_exec`` binder i ContextVar og skriver i ledgeren).
    """
    from core.services.visible_round_identity import round_key
    return round_key(str(run_id), int(round_index) + 1)


def build_projection(
    *, run_id: str, round_key: str, round_index: int, max_rounds: int,
) -> dict[str, Any]:
    """Ét read-only snapshot mellem modelrunder. Kaster aldrig — fejl giver tomme felter."""
    from core.services import execution_budget as eb

    rounds_remaining = max(0, int(max_rounds) - 1 - int(round_index))

    calls_remaining = -1
    uafgjorte = 0
    dispatched = 0
    reserved = 0
    limits_available = True
    try:
        calls_remaining = int(eb.resterende(run_id, round_key))
    except Exception as exc:  # noqa: BLE001 — projektionen er rådgivning; manglende tal er ikke en fejl i turen
        logger.debug("execution_budget_projection: resterende fejlede for %s: %s", run_id, exc)
    try:
        st = eb.run_tilstand(run_id)
        uafgjorte = int(st.get("uafgjorte") or 0)
        dispatched = int(st.get("dispatched") or 0)
        reserved = int(st.get("reserved") or 0)
    except Exception as exc:  # noqa: BLE001 — projektionen er rådgivning; manglende tal er ikke en fejl i turen
        logger.debug("execution_budget_projection: run_tilstand fejlede for %s: %s", run_id, exc)

    max_concurrency = 0
    try:
        g = eb.haarde_graenser()
        limits_available = not bool(g.utilgaengelig)
        max_concurrency = int(g.max_concurrent or 0)
    except Exception as exc:  # noqa: BLE001 — projektionen er rådgivning; manglende tal er ikke en fejl i turen
        logger.debug("execution_budget_projection: haarde_graenser fejlede: %s", exc)

    concurrency_on = False
    try:
        from core.services.tool_concurrency import concurrency_mode
        concurrency_on = concurrency_mode() == "on"
    except Exception as exc:  # noqa: BLE001 — projektionen er rådgivning; manglende tal er ikke en fejl i turen
        logger.debug("execution_budget_projection: concurrency_mode fejlede: %s", exc)

    return {
        "rounds_used": int(round_index),
        "rounds_remaining": rounds_remaining,
        "max_rounds": int(max_rounds),
        "calls_remaining": calls_remaining,  # -1 = ubegrænset
        "unresolved": uafgjorte,
        "dispatched": dispatched,
        "reserved": reserved,
        "limits_available": limits_available,
        "concurrency_on": concurrency_on,
        "max_concurrency": max_concurrency,
        "on_scarcity_policy": KNAP_POLITIK,
    }


def _knap(proj: dict[str, Any]) -> bool:
    if int(proj.get("rounds_remaining") or 0) <= 5:
        return True
    calls = int(proj.get("calls_remaining") if proj.get("calls_remaining") is not None else -1)
    return 0 <= calls <= 5


def format_note(proj: dict[str, Any]) -> str:
    """Kompakt, dansk note — én linje tal, og knapheds-politikken kun når det gælder."""
    r = int(proj.get("rounds_remaining") or 0)
    c = int(proj.get("calls_remaining") if proj.get("calls_remaining") is not None else -1)
    u = int(proj.get("unresolved") or 0)
    dele = [f"{r} arbejdsrunder tilbage"]
    dele.append(f"{c} kald tilbage i runden" if c >= 0 else "kald: ubegrænset")
    if u:
        dele.append(f"{u} uafgjorte kald")
    if proj.get("concurrency_on") and int(proj.get("max_concurrency") or 0) > 0:
        dele.append(f"op til {int(proj['max_concurrency'])} samtidige")
    if not proj.get("limits_available", True):
        dele.append("budgetgrænser utilgængelige (fail-closed)")
    linje = "📊 Budget: " + " · ".join(dele)
    if _knap(proj):
        linje += "\n" + KNAP_POLITIK
    return linje


def _signatur(proj: dict[str, Any]) -> tuple[Any, ...]:
    return (
        int(proj.get("rounds_remaining") or 0),
        int(proj.get("calls_remaining") if proj.get("calls_remaining") is not None else -1),
        int(proj.get("unresolved") or 0),
        bool(proj.get("concurrency_on")),
        int(proj.get("max_concurrency") or 0),
        bool(proj.get("limits_available", True)),
    )


def note_for_round(
    *, run_id: str, round_index: int, max_rounds: int,
) -> str:
    """Noten til denne runde, eller "" når flaget er off eller tallene er uændrede.

    Diff-gated pr. run: samme signatur som sidste sendte runde → ingenting.
    Kaster aldrig: en projektion der fejler må ikke vælte turen.
    """
    if not awareness_enabled():
        return ""
    if not str(run_id or "").strip():
        return ""
    try:
        rk = _round_key_for(run_id, round_index)
        proj = build_projection(
            run_id=str(run_id), round_key=rk,
            round_index=int(round_index), max_rounds=int(max_rounds),
        )
    except Exception as exc:  # noqa: BLE001 — projektionen er rådgivning; en fejl må ikke vælte turen
        logger.warning("execution_budget_projection: kunne ikke bygges for %s: %s", run_id, exc)
        return ""
    sig = _signatur(proj)
    if _sidst_sendt.get(str(run_id)) == sig:
        return ""
    if len(_sidst_sendt) >= _MAKS_RUNS and str(run_id) not in _sidst_sendt:
        _sidst_sendt.pop(next(iter(_sidst_sendt)))
    _sidst_sendt[str(run_id)] = sig
    return format_note(proj)


__all__ = [
    "KNAP_POLITIK",
    "awareness_enabled",
    "build_projection",
    "format_note",
    "note_for_round",
]
