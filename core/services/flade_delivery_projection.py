"""Leveranceprojektion mellem modelrunder (P2, 23/12-2026).

## Hvad den svarer på

Mellem to modelrunder havde modellen ingen samlet viden om hvad turen allerede
havde leveret: hvilke tekstblokke der var sendt, hvilke flader der var frigivet,
deres revision og om klienten havde kvitteret. Den så sin egen tekst i
historikken og `active_render_notice` KUN efter en verificeret render-fejl —
ikke et samlet billede.

Denne projektion er det kompakte, autoritative, read-only billede. Den læser
`TurnAccumulator` (blokke, frigivne flade-id'er, bindinger, terminal levering)
og den eksisterende ACK-evidens (`flade_active_recovery`) og skriver intet selv.

## Autoritet — hvad der ER sandt

* **Blokke**: `turn.arbejds_tekstblokke()` — de faktisk udsendte tekstblokke
  med `blok_id`, `phase` og `round_key`. `phase == 'final_answer'` er
  svargrænsen; `delivery == 'terminal'` er den bekræftede slutblok.
* **Flader**: `turn.render_surface_ids` — mængden gate'en frigav. Den
  **autoritative revision** kommer fra gatens binding (`flade_bindinger`), ikke
  fra ACK-evidensen: manglende ACK må ikke få en nyere flade til at se ud som
  revision 1. Mangler bindingen, er revisionen ukendt (`None`), ikke 1.
* **ACK**: `observed_render_outcomes` (per-flade, ikke-destruktiv) — det
  EKSAKTE udfald pr. flade (`rendered`, `interactive_ready` eller
  `render_failed`). `rendered` og `interactive_ready` er forskellige løfter og
  blandes ikke sammen til «bekræftet».
* **Historisk vs. aktuel ACK**: `ack_revision` er den revision klienten
  kvitterede for. `ack_current` er kun sand når `ack_revision == revision`:
  en bekræftelse af revision 1 må ALDRIG fremstå som bekræftelse af revision 3.
* **Relationer**: type, titel (formål), tilhørende tekstblok og revision læses
  fra bindingen og den frigivne bloks fence-JSON — aldrig fra fladens payload.
  Al metadata renses og afkortes før den når konteksten.
* **Kontekstbudget**: `render_text` er altid ≤ `_MAX_TEGN` tegn inkl. header,
  tællere og footer. Projektionen er et overblik, ikke en log.

## Flag

`flade_delivery_projection_v1` i `runtime_state_kv`, default FALSK (pilot).
Env `JARVIS_FLADE_DELIVERY_PROJECTION` kan overtrumfe flaget, men ALDRIG
master-kill-switchen (`flade_ui_kill_switch`), som altid har højeste prioritet
— også ved env-override og læsefejl (fail-closed).

Projektionen er `RAADGIVNING` i halen: den rider med på en runde der sker
alligevel og må aldrig være grunden til at turen fortsætter. Den fjernes når
grundlaget ikke længere gælder (flag slukket, kill-switch, tom projektion,
terminal leverancetilstand) — ingen stale awareness.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

_STATE_KEY = "flade_delivery_projection_v1"
_ENV = "JARVIS_FLADE_DELIVERY_PROJECTION"
_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off"}

MODE = "flade_delivery_projection_v1"

#: Kompakt: projektionen skal være et overblik, ikke en log.
_MAX_BLOKKE = 8
_MAX_FLADER = 8

#: Hårdt loft over hele den renderede tekst (tegn, inkl. header/footer).
_MAX_TEGN = 1200
#: Loft pr. metadata-felt så en model-skrevet titel eller type aldrig kan
#: fylde konteksten eller injicere flere linjer.
_MAX_TYPE = 24
_MAX_TITLE = 80
_MAX_ID = 48

_KONTROL = re.compile(r"[\x00-\x1f\x7f]+")
_ACK_UD_FALD = frozenset({"rendered", "interactive_ready", "render_failed"})

#: Leverancetilstande hvor turen er afgjort — awareness ville være stale.
_TERMINAL_STATUSES = frozenset({"completed", "cancelled", "failed", "interrupted"})

_FENCE_START = re.compile(r"```jarvis-ui[ \t]*\n?")


def enabled() -> bool:
    """Kill-switch har ALTID højeste prioritet; ellers env; ellers runtime-state.

    En læsefejl på kill-switch eller flag → FALSK (fail-closed): en projektion
    må aldrig kunne tændes ved en fejl, og kill-switchen må ikke kunne omgås af
    et env-override.
    """
    try:
        from core.services.flade_ui_kill_switch import is_active

        if is_active():
            return False
    except Exception:  # kill-switch kan ikke læses → fail-closed
        return False
    env = os.environ.get(_ENV)
    if env is not None:
        v = env.strip().lower()
        if v in _TRUTHY:
            return True
        if v in _FALSY:
            return False
    try:
        from core.runtime.db_core import get_runtime_state_value

        return bool(get_runtime_state_value(_STATE_KEY, False))
    except Exception:  # flaget kan ikke læses → slukket
        return False


def _rens(tekst: Any, maks: int) -> str:
    """Én linje, uden kontroltegn, højst ``maks`` tegn."""
    s = _KONTROL.sub(" ", str(tekst or ""))
    s = " ".join(s.split())
    if len(s) <= maks:
        return s
    return s[: max(0, maks - 1)].rstrip() + "…"


def _raa_blokke(turn: Any) -> list[dict[str, Any]]:
    """De rå tekstblokke fra content-projektionen. Tom liste uden protokollen."""
    try:
        raa = turn.arbejds_tekstblokke()
    except Exception:  # turen bærer ikke content-protokollen
        return []
    return [b for b in (raa or []) if isinstance(b, dict) and b.get("type") == "text"]


def _blokke(raa: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """De udsendte tekstblokke, kompakte."""
    ud: list[dict[str, Any]] = []
    for b in raa:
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


def _fence_meta(tekst: str) -> list[dict[str, str]]:
    """Type og titel pr. ``jarvis-ui``-fence i blokteksten, i rækkefølge."""
    ud: list[dict[str, str]] = []
    s = str(tekst or "")
    for m in _FENCE_START.finditer(s):
        try:
            data, _ = json.JSONDecoder().raw_decode(s[m.end():])
        except Exception:  # ugyldig JSON er ikke metadata
            ud.append({})
            continue
        if isinstance(data, dict):
            ud.append({
                "type": _rens(data.get("type"), _MAX_TYPE),
                "title": _rens(data.get("title"), _MAX_TITLE),
            })
        else:
            ud.append({})
    return ud


def _bindinger(turn: Any, raa: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """surface_id → autoritativ binding: revision, blok, rækkefølge, type/titel."""
    ud: dict[str, dict[str, Any]] = {}
    order = 0
    for b in raa:
        bindings = b.get("flade_bindinger")
        if not isinstance(bindings, list) or not bindings:
            continue
        meta = _fence_meta(b.get("text"))
        blok_id = str(b.get("blok_id") or "")
        for pos, bind in enumerate(bindings):
            if not isinstance(bind, dict):
                continue
            sid = str(bind.get("surface_id") or "")
            if not sid:
                continue
            nr = bind.get("nr")
            idx = nr if isinstance(nr, int) and 0 <= nr < len(meta) else pos
            m = meta[idx] if idx < len(meta) else {}
            rev = bind.get("revision")
            ud[sid] = {
                "revision": int(rev) if isinstance(rev, int) else None,
                "blok_id": str(bind.get("blok_id") or blok_id),
                "order": order,
                "type": m.get("type") or "",
                "title": m.get("title") or "",
            }
            order += 1
    levering = getattr(turn, "flade_bindinger_levering", None)
    if isinstance(levering, list):
        for bind in levering:
            if not isinstance(bind, dict):
                continue
            sid = str(bind.get("surface_id") or "")
            if not sid:
                continue
            rev = bind.get("revision")
            prev = ud.get(sid)
            if prev is None:
                ud[sid] = {
                    "revision": int(rev) if isinstance(rev, int) else None,
                    "blok_id": "", "order": order, "type": "", "title": "",
                }
                order += 1
            elif isinstance(rev, int) and (prev["revision"] is None or rev > prev["revision"]):
                prev["revision"] = rev
    return ud


def _flader(turn: Any, run: Any, raa: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Frigivne flader med autoritativ revision, relationer og faktisk ACK-status."""
    ids = getattr(turn, "render_surface_ids", None)
    if not isinstance(ids, set) or not ids:
        return []
    bindinger = _bindinger(turn, raa if raa is not None else _raa_blokke(turn))
    ack_map: dict[str, tuple[str, int]] = {}
    try:
        from core.services.flade_active_recovery import observed_render_outcomes

        if run is not None:
            ack_map = observed_render_outcomes(run, turn) or {}
    except Exception:  # ingen ACK-evidens læsbar → alt forbliver ukendt
        ack_map = {}
    fallbacks = getattr(turn, "render_surface_fallbacks", None)
    fallbacks = fallbacks if isinstance(fallbacks, dict) else {}
    ud: list[dict[str, Any]] = []
    for raw in ids:
        sid = str(raw)
        bind = bindinger.get(sid) or {}
        rev = bind.get("revision")
        rev = int(rev) if isinstance(rev, int) else None
        ack_out = ack_map.get(sid)
        if ack_out:
            outcome, ack_rev = ack_out
            ack = outcome if outcome in _ACK_UD_FALD else "ukendt"
            ack_revision = int(ack_rev) if isinstance(ack_rev, int) else None
        else:
            ack = "ukendt"
            ack_revision = None
        # En kvittering for en TIDLIGERE revision bekræfter ikke den aktuelle.
        ack_current = bool(ack != "ukendt" and rev is not None and ack_revision == rev)
        ud.append({
            "surface_id": sid,
            "revision": rev,
            "ack": ack,
            "ack_revision": ack_revision,
            "ack_current": ack_current,
            "fallback": sid in fallbacks,
            "block": str(bind.get("blok_id") or ""),
            "type": str(bind.get("type") or ""),
            "title": str(bind.get("title") or ""),
            "_order": int(bind.get("order") or 0),
        })
    return ud


def _begræns(entries: list[str], prioritet: list[int], maks: int) -> tuple[list[int], int]:
    """Vælg højst ``maks`` poster (vigtigst først) og returnér dem i kildens orden."""
    if len(entries) <= maks:
        return list(range(len(entries))), 0
    order = sorted(range(len(entries)), key=lambda i: (prioritet[i], -i))
    return sorted(order[:maks]), len(entries) - maks


def byg(turn: Any, run: Any = None, *, round_index: int = 0) -> dict[str, Any]:
    """Den kompakte projektion af turens hidtidige leverance. Kaster aldrig."""
    try:
        raa = _raa_blokke(turn)
        blokke = _blokke(raa)
        flader = _flader(turn, run, raa)
        # Uløste (aktuelle) fejl først, derefter seneste frigivelse og revision.
        flader.sort(key=lambda f: (
            0 if (f.get("ack") == "render_failed" and f.get("ack_current")) else 1,
            -int(f.get("_order") or 0),
            -int(f.get("revision") or 0),
        ))
        for f in flader:
            f.pop("_order", None)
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


def _flade_tekst(f: dict[str, Any]) -> str:
    rev = f.get("revision")
    rev_txt = str(rev) if isinstance(rev, int) else "?"
    ack = str(f.get("ack") or "ukendt")
    dele = [f"{_rens(f['surface_id'], _MAX_ID)} rev {rev_txt} ack={ack}"]
    ack_rev = f.get("ack_revision")
    if ack != "ukendt" and isinstance(ack_rev, int):
        if f.get("ack_current"):
            dele.append(f"ack-rev {ack_rev}")
        else:
            dele.append(f"ack-rev {ack_rev} (historisk — gælder ikke rev {rev_txt})")
    rel = []
    if f.get("type"):
        rel.append(_rens(f["type"], _MAX_TYPE))
    if f.get("title"):
        rel.append("«" + _rens(f["title"], _MAX_TITLE) + "»")
    if rel:
        dele.append("[" + ": ".join(rel) + "]")
    if f.get("block"):
        dele.append("blok " + _rens(f["block"], _MAX_ID))
    if f.get("fallback"):
        dele.append("fallback")
    return " · ".join(dele)


def render_text(proj: dict[str, Any]) -> str:
    """Kompakt tekstform til modellen, altid ≤ ``_MAX_TEGN``. Tom når intet er leveret."""
    blokke = proj.get("blocks") or []
    flader = proj.get("surfaces") or []
    if not blokke and not flader:
        return ""
    header = (f"LEVERANCEPROJEKTION — runde {int(proj.get('round') or 0)} "
              "(hvad der allerede er leveret i denne tur):")
    footer = ("ack=ukendt betyder at der ikke findes klient-evidens — ikke at "
              "fladen fejlede.")
    # Reelt kontekstbudget: header, tællere og footer reserveres først, så
    # teksten ikke kan vokse med antallet af blokke/flader.
    tilbage = max(0, _MAX_TEGN - len(header) - len(footer) - 2 - 12)

    def _linje(prefix: str, entries: list[str], prioritet: list[int], maks: int) -> str | None:
        nonlocal tilbage
        if not entries:
            return None
        valgt, udeladt = _begræns(entries, prioritet, maks)
        holdt: list[int] = []
        for i in valgt:
            pris = len(entries[i]) + (3 if holdt else 0)
            if pris <= tilbage:
                tilbage -= pris
                holdt.append(i)
            else:
                udeladt += 1
        if not holdt:
            i = valgt[0]
            entries = list(entries)
            entries[i] = _rens(entries[i], max(16, tilbage))
            holdt = [i]
            tilbage = 0
        linje = f"{prefix} ({len(entries)}): " + " · ".join(entries[i] for i in holdt)
        if udeladt > 0:
            linje += f" · … +{udeladt}"
        return linje

    linjer = [header]
    if blokke:
        entries, prio = [], []
        for i, b in enumerate(blokke):
            mark = "terminal" if b.get("terminal") else str(b.get("phase") or "commentary")
            entries.append(f"{_rens(b['blok_id'], _MAX_ID)} «{mark}» {int(b.get('chars') or 0)} tegn")
            prio.append(0 if mark in ("final_answer", "terminal") else 1)
        linje = _linje("Tekstblokke", entries, prio, _MAX_BLOKKE)
        if linje:
            linjer.append("- " + linje)
    if flader:
        entries = [_flade_tekst(f) for f in flader]
        linje = _linje("Flader", entries, list(range(len(flader))), _MAX_FLADER)
        if linje:
            linjer.append("- " + linje)
    terminal = proj.get("terminal") or {}
    if terminal.get("status") == "completed" or terminal.get("chars"):
        linjer.append(
            f"- Terminal levering: {_rens(terminal.get('status', 'work'), _MAX_TYPE)} · "
            f"{int(terminal.get('chars') or 0)} tegn "
            f"({_rens(terminal.get('source', 'runtime'), _MAX_TYPE)})"
        )
    linjer.append(footer)
    tekst = "\n".join(linjer)
    return tekst if len(tekst) <= _MAX_TEGN else tekst[:_MAX_TEGN]


def opdater_hale(tur_hale: Any, turn: Any, run: Any = None, *, round_index: int = 0) -> bool:
    """Byg projektionen og læg den på turens hale som vedvarende RAADGIVNING.

    Vedvarende med vilje: én blok pr. kilde der OPDATERES hver runde i stedet
    for at ophobes som historik (samme kontrakt som `agent_result_inbox`).
    Blokken FJERNES når grundlaget er væk (flag slukket, kill-switch, tom
    projektion, terminal leverancetilstand) — ingen stale awareness.
    Returnerer om en note blev lagt.
    """
    fjern = getattr(tur_hale, "fjern_vedvarende", None)

    def _fjern() -> None:
        if callable(fjern):
            try:
                fjern("flade_delivery_projection")
            except Exception:  # halen kan ikke fjerne → intet brud på runden
                pass

    if not enabled():
        _fjern()
        return False
    status = str(getattr(turn, "delivery_status", "") or "work")
    if status in _TERMINAL_STATUSES:
        _fjern()
        return False
    proj = byg(turn, run, round_index=round_index)
    tekst = render_text(proj)
    if not tekst:
        _fjern()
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
