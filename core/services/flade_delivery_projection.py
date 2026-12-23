"""Leveranceprojektion mellem modelrunder (P2, 23/12-2026).

## Hvad den svarer på

Mellem to modelrunder havde modellen ingen samlet viden om hvad turen allerede
havde leveret: hvilke tekstblokke der var sendt, hvilke flader der var frigivet,
deres revision og om klienten havde kvitteret. Den så sin egen tekst i
historikken og `active_render_notice` KUN efter en verificeret render-fejl —
ikke et samlet billede.

Denne projektion er det kompakte, autoritative, read-only billede. Den læser
`TurnAccumulator` (blokke, frigivne flade-id'er, terminal levering) og den
eksisterende ACK-evidens (`flade_active_recovery`) og skriver intet selv.

## Autoritet — hvad der ER sandt

* **Blokke**: `turn.arbejds_tekstblokke()` — de faktisk udsendte tekstblokke
  med `blok_id`, `phase` og `round_key`. `phase == 'final_answer'` er
  svargrænsen; `delivery == 'terminal'` er den bekræftede slutblok.
* **Flader**: `turn.render_surface_ids` — mængden gate'en frigav. Revisionen
  er gatens oprindelige (1); den opgraderes kun når ACK-evidensen bærer en
  anden.
* **ACK**: `observed_render_confirmation` (positiv kvittering) og
  `observed_render_failure` (eksplicit fejl) — begge ikke-destruktive læsninger.
  Manglende eller cross-process evidens er `ukendt`, aldrig succes.

## Flag

`flade_delivery_projection_v1` i `runtime_state_kv`, default FALSK (pilot).
Env `JARVIS_FLADE_DELIVERY_PROJECTION` vinder. Master-kill-switchen
(`flade_ui_kill_switch`) slår den fra, fail-closed.

Projektionen er `RAADGIVNING` i halen: den rider med på en runde der sker
alligevel og må aldrig være grunden til at turen fortsætter.
"""
from __future__ import annotations

import os
from typing import Any

_STATE_KEY = "flade_delivery_projection_v1"
_ENV = "JARVIS_FLADE_DELIVERY_PROJECTION"
_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off"}

MODE = "flade_delivery_projection_v1"

#: Kompakt: projektionen skal være et overblik, ikke en log. Færre punkter
#: end loftet vises alle; flere klippes med en tæller.
_MAX_BLOKKE = 8
_MAX_FLADER = 8


def enabled() -> bool:
    """Default FALSK (pilot). Env vinder; ellers runtime-state.

    Master-kill-switchen slår den fra. Læsefejl → FALSK (fail-closed): en
    projektion må aldrig kunne tændes ved en fejl.
    """
    env = os.environ.get(_ENV)
    if env is not None:
        v = env.strip().lower()
        if v in _TRUTHY:
            return True
        if v in _FALSY:
            return False
    try:
        from core.services.flade_ui_kill_switch import is_active

        if is_active():
            return False
        from core.runtime.db_core import get_runtime_state_value

        return bool(get_runtime_state_value(_STATE_KEY, False))
    except Exception:  # flaget kan ikke læses → slukket
        return False


def _blokke(turn: Any) -> list[dict[str, Any]]:
    """De udsendte tekstblokke, kompakte. Tom liste hvis protokollen er slået fra."""
    try:
        raa = turn.arbejds_tekstblokke()
    except Exception:  # turen bærer ikke content-protokollen
        return []
    ud: list[dict[str, Any]] = []
    for b in raa or []:
        if not isinstance(b, dict) or b.get("type") != "text":
            continue
        blok_id = str(b.get("blok_id") or "")
        if not blok_id:
            continue
        ud.append({
            "blok_id": blok_id,
            "phase": str(b.get("phase") or "commentary"),
            "chars": len(str(b.get("text") or "")),
            "round": str(b.get("round_key") or ""),
            "terminal": bool(b.get("delivery") == "terminal"),
        })
    return ud


def _flader(turn: Any, run: Any) -> list[dict[str, Any]]:
    """Frigivne flader med revision og faktisk ACK-status. Read-only."""
    ids = getattr(turn, "render_surface_ids", None)
    if not isinstance(ids, set) or not ids:
        return []
    bekræftet: tuple[str, int] | None = None
    fejl: tuple[str, int] | None = None
    try:
        from core.services.flade_active_recovery import (
            observed_render_confirmation,
            observed_render_failure,
        )
        if run is not None:
            bekræftet = observed_render_confirmation(run, turn)
            fejl = observed_render_failure(run, turn)
    except Exception:  # ingen ACK-evidens læsbar → alt forbliver ukendt
        bekræftet = fejl = None
    fallbacks = getattr(turn, "render_surface_fallbacks", None)
    fallbacks = fallbacks if isinstance(fallbacks, dict) else {}
    ud: list[dict[str, Any]] = []
    for sid in sorted(str(s) for s in ids):
        revision = 1
        ack = "ukendt"
        if fejl and fejl[0] == sid:
            ack = "render_failed"
            revision = int(fejl[1] or 1)
        elif bekræftet and bekræftet[0] == sid:
            ack = "bekraeftet"
            revision = int(bekræftet[1] or 1)
        ud.append({
            "surface_id": sid,
            "revision": revision,
            "ack": ack,
            "fallback": sid in fallbacks,
        })
    return ud


def byg(turn: Any, run: Any = None, *, round_index: int = 0) -> dict[str, Any]:
    """Den kompakte projektion af turens hidtidige leverance. Kaster aldrig."""
    try:
        blokke = _blokke(turn)
        flader = _flader(turn, run)
        terminal = {
            "status": str(getattr(turn, "delivery_status", "") or "work"),
            "source": str(getattr(turn, "delivery_source", "") or "runtime"),
            "chars": len(str(getattr(turn, "delivery_text", "") or "")),
        }
        return {
            "mode": MODE,
            "round": int(round_index or 0),
            "blocks": blokke,
            "surfaces": flader,
            "terminal": terminal,
            "counts": {
                "blocks": len(blokke),
                "commentary": sum(1 for b in blokke if b["phase"] == "commentary"),
                "final_answer": sum(1 for b in blokke if b["phase"] == "final_answer"),
                "surfaces": len(flader),
            },
        }
    except Exception:  # en projektion må aldrig vælte runden den måler
        return {"mode": MODE, "round": int(round_index or 0), "blocks": [],
                "surfaces": [], "terminal": {}, "counts": {}}


def _kort_id(tekst: str) -> str:
    return str(tekst or "")


def render_text(proj: dict[str, Any]) -> str:
    """Kompakt tekstform til modellen. Tom når intet er leveret endnu."""
    blokke = proj.get("blocks") or []
    flader = proj.get("surfaces") or []
    if not blokke and not flader:
        return ""
    linjer = [f"LEVERANCEPROJEKTION — runde {int(proj.get('round') or 0)} "
              "(hvad der allerede er leveret i denne tur):"]
    if blokke:
        viste = blokke[:_MAX_BLOKKE]
        dele = []
        for b in viste:
            mark = "terminal" if b.get("terminal") else b.get("phase", "commentary")
            dele.append(f"{_kort_id(b['blok_id'])} «{mark}» {b['chars']} tegn")
        rest = len(blokke) - len(viste)
        linje = f"- Tekstblokke ({len(blokke)}): " + " · ".join(dele)
        if rest > 0:
            linje += f" · … +{rest}"
        linjer.append(linje)
    if flader:
        viste = flader[:_MAX_FLADER]
        dele = []
        for f in viste:
            dele.append(f"{f['surface_id']} (rev {f['revision']}) ack={f['ack']}")
        rest = len(flader) - len(viste)
        linje = f"- Flader ({len(flader)}): " + " · ".join(dele)
        if rest > 0:
            linje += f" · … +{rest}"
        linjer.append(linje)
    terminal = proj.get("terminal") or {}
    if terminal.get("status") == "completed" or terminal.get("chars"):
        linjer.append(
            f"- Terminal levering: {terminal.get('status', 'work')} · "
            f"{terminal.get('chars', 0)} tegn ({terminal.get('source', 'runtime')})"
        )
    linjer.append(
        "ack=ukendt betyder at der ikke findes klient-evidens — ikke at fladen "
        "fejlede. Leverede blokke kan revideres; de står i blokkene ovenfor."
    )
    return "\n".join(linjer)


def opdater_hale(tur_hale: Any, turn: Any, run: Any = None, *, round_index: int = 0) -> bool:
    """Byg projektionen og læg den på turens hale som vedvarende RAADGIVNING.

    Vedvarende med vilje: én blok pr. kilde der OPDATERES hver runde i stedet
    for at ophobes som historik (samme kontrakt som `agent_result_inbox`).
    Returnerer om noget blev lagt (False når intet er leveret endnu eller
    flaget er slukket).
    """
    if not enabled():
        return False
    proj = byg(turn, run, round_index=round_index)
    tekst = render_text(proj)
    if not tekst:
        return False
    opdater = getattr(tur_hale, "opdater_vedvarende", None)
    if callable(opdater):
        try:
            from core.services.run_trailing import RAADGIVNING

            opdater("flade_delivery_projection", aktuel_status=tekst,
                    art=RAADGIVNING)
            return True
        except Exception:  # halen kan ikke bære noten → intet brud på runden
            return False
    tilfoej = getattr(tur_hale, "tilfoej_vedvarende", None)
    if callable(tilfoej):
        try:
            tilfoej(tekst)
            return True
        except Exception:  # test-double uden opdateringskontrakten
            return False
    return False


__all__ = ["MODE", "enabled", "byg", "render_text", "opdater_hale"]
