"""Fastlås tool-sættet pr. session, så prompt-præfikset holder (2026-09-05).

Målt på Bjørns konto: 14 ture i træk fik hver sit nye præfiks-sha, og præfikset
er 80-100.000 tegn. Årsagen er tool-routeren: den vælger en ny delmængde ud fra
hver besked — journalen for 4. september viser 58, 59, 61, 80, 81, 82, 83, 84,
85, 86, 87 og 88 værktøjer på forskellige ture. Tools-arrayet ligger LIGE EFTER
systembeskeden i DeepSeeks template, så et nyt sæt bryder cachen præcis dér, og
hele historikken bagefter (op til 160k tokens) betales fuldt hver eneste tur.

Symptomet i hovedbogen er umiskendeligt: `cache_hit_tokens` fryser på 6.400-8.320
— nøjagtig systembeskedens længde — mens `cache_miss_tokens` vokser lineært med
samtalen: 13k → 38k → 50k → 76k den 4. september.

Inden i ÉN tur var tools allerede byte-stabile (fixet 30/6), og dér måles 86 %
hit. Det er kun på tværs af ture at sættet skifter.

Løsningen er ikke at droppe routeren — færre værktøjer giver bedre fokus — men
at lade den bestemme ÉN gang pr. session i stedet for hver tur:

* første tur i en session router som før, og sættet gemmes;
* efterfølgende ture genbruger det, så præfikset er byte-identisk;
* `load_more_tools` udvider låsen, så tilføjelser holder ved til næste tur i
  stedet for at forsvinde;
* låsen nulstilles ved compaction, hvor historikken alligevel skrives om og
  cachen brydes — så routeren får frisk indflydelse uden at koste noget ekstra.

Kill-switch: `settings.session_tool_pin_enabled = False` → routeren kører pr.
tur igen, præcis som før.
"""
from __future__ import annotations

import logging
from typing import Any, Iterable

from core.tools.tool_scoping import CHAT_SENSE_TOOLS

logger = logging.getLogger(__name__)

_KEY_PREFIX = "session_tool_pin:"
_MAX_NAMES = 400

# B0 (26/12-2026, fase 0B, Bjørn): session-pin garanterede 0/4
# fladeværktøjer. Routeren vælger dem i 100 % af multi-round runs, men det
# faktiske wire-sæt post-pin var umålt — tilbud på papiret er ikke tilbud
# på wire. `vaelg_flade` er indgangen til kataloget og garanteres derfor i
# CHAT-scope alene. `vis_widget` garanteres bevidst IKKE: den fejler i
# 34,8 % af produktionskald (fase 0B) og skal forstås først. Garantien
# gælder inden for scopets katalog: `_intersect_allowed` skærer stadig mod
# `allowed_names`, så et navn uden for det autoriserede katalog aldrig
# slipper igennem garantien.
CHAT_GARANTEREDE: tuple[str, ...] = ("vaelg_flade", *CHAT_SENSE_TOOLS)


def _er_chat_scope(session_id: str) -> bool:
    """Er sessionen i chat-scope? Self-safe: tvivl → False (ingen garanti).

    To kilder, begge eksisterende: den ambient ContextVar (sættes kun få
    steder) og det gemte session-scope (`session_tool_scope`, ét scope pr.
    session siden 16/11-2026). Den gemte værdi er den bærende: den sættes
    af ruten før turen bygger sit værktøjssæt og er sticky, så garantien
    er den samme fra tur til tur og præfikset holder.
    """
    try:
        from core.tools.tool_scoping import current_tool_scope
        ctx = str(current_tool_scope() or "").strip().lower()
        if ctx:
            # Eksplicit ambient scope vinder over gemt session-scope: en
            # code-tur i en chat-session (dual-scope/prewarm) er ikke chat.
            return ctx == "chat"
    except Exception as exc:
        logger.debug("session_tool_pin: ambient scope kunne ikke laeses: %s", exc)
    try:
        from core.services.session_tool_scope import _read
        return _read(str(session_id or "")) == "chat"
    except Exception as exc:
        logger.debug("session_tool_pin: gemt scope kunne ikke laeses: %s", exc)
        return False


def pin_enabled() -> bool:
    """Er låsen slået til? Fail-safe: enhver fejl → til (den nye adfærd)."""
    try:
        from core.runtime.settings import load_settings
        return bool(getattr(load_settings(), "session_tool_pin_enabled", True))
    except Exception:
        return True


def _key(session_id: str) -> str:
    return f"{_KEY_PREFIX}{str(session_id or '').strip()}"


def _compact_epoch(session_id: str) -> int:
    """Compaction-markøren for sessionen. Skifter den, er historikken skrevet
    om og cachen brudt alligevel — så må routeren gerne vælge forfra."""
    try:
        from core.context.tool_result_lifecycle import latest_compact_marker_id
        return int(latest_compact_marker_id(str(session_id or "")) or 0)
    except Exception:
        return 0


def _state_get(session_id: str) -> dict[str, Any]:
    try:
        from core.runtime.db import get_runtime_state_value
        raw = get_runtime_state_value(_key(session_id), None)
        return dict(raw) if isinstance(raw, dict) else {}
    except Exception:
        return {}


def _state_set(session_id: str, payload: dict[str, Any]) -> None:
    try:
        from core.runtime.db import set_runtime_state_value
        set_runtime_state_value(_key(session_id), payload)
    except Exception as exc:
        logger.debug("session_tool_pin: kunne ikke gemme laas: %s", exc)


def get_pinned(session_id: str) -> list[str]:
    """Det låste sæt for sessionen — tom liste når intet er låst, eller når
    compaction har flyttet epoken siden låsen blev sat."""
    sid = str(session_id or "").strip()
    if not sid or not pin_enabled():
        return []
    state = _state_get(sid)
    names = [str(n) for n in (state.get("names") or []) if str(n).strip()]
    if not names:
        return []
    if int(state.get("epoch") or 0) != _compact_epoch(sid):
        return []
    return names


def pin(session_id: str, names: list[str]) -> list[str]:
    """Lås sættet for sessionen. Returnerer det låste sæt."""
    sid = str(session_id or "").strip()
    clean = sorted({str(n).strip() for n in (names or []) if str(n).strip()})[:_MAX_NAMES]
    if not sid or not clean or not pin_enabled():
        return clean
    _state_set(sid, {"names": clean, "epoch": _compact_epoch(sid)})
    return clean


def extend(session_id: str, names: list[str]) -> list[str]:
    """Udvid låsen (load_more_tools). Tilføjelser holder ved til næste tur."""
    sid = str(session_id or "").strip()
    extra = {str(n).strip() for n in (names or []) if str(n).strip()}
    if not sid or not extra or not pin_enabled():
        return get_pinned(sid)
    current = set(get_pinned(sid))
    if not current:
        return []           # intet låst endnu — næste tur låser hele sættet
    if extra <= current:
        return sorted(current)
    return pin(sid, sorted(current | extra))


def clear(session_id: str) -> None:
    _state_set(str(session_id or "").strip(), {})


def _med_garanterede(navne: list[str], *, chat_scope: bool = False) -> list[str]:
    """Foren med de vaerktoejer der ALTID skal kunne kaldes — og sorter.

    `REQUIRED_LAZY_TOOL_NAMES` er listen hvis formaal er «maa altid overleve
    kappen»; `SAFETY_FLOOR` er de vaerktoejer hvis fravaer er en
    adfaerdsregression; `OPERATIONAL_CORE_TOOL_NAMES` er den operationelle
    indbakke-/planlaegningskerne. Alle er KONSTANTE, saa arrayet er stadig
    byte-stabilt fra tur til tur — og sorteringen er ikke kosmetik:
    raekkefoelgen ER cache-noeglen, saa samme saet i to raekkefoelger er to
    praefikser.

    Garantien gaelder INDEN FOR scopets katalog — ikke ud over det. Det her er
    navne, ikke definitioner; arrayet materialiseres af `turens_vaerktoejer`,
    som kun kan sende hvad kataloget (eller pruneren) har. Maalt 16/11-2026:
    23 af de garanterede ligger uden for chat-kataloget og 31 uden for
    code-kataloget (bl.a. `load_more_tools`). De hentes bevidst IKKE fra det
    fulde katalog: scope er et politik-filter (for non-owner er det
    `permission_engine`), og code-arrayet ville vokse fra 34 til 65 og bryde
    cachen. I stedet navngiver `uleverbare_garanterede` dem, og
    `turens_vaerktoejer` melder dem hoejt i stedet for at tabe dem lydloest.

    Self-sikker: kan listerne ikke importeres, returneres navnene uaendret.
    En forening der kaster ville braekke hvert vaerktoejskald.

    ``chat_scope`` (B0): i chat-scope forenes ogsaa ``CHAT_GARANTEREDE``
    (`vaelg_flade` og sanserne). Uden for chat-scope er saettet byte-identisk med foer,
    saa Code-arrayet aendres ikke af garantien.
    """
    chat_ekstra = set(CHAT_GARANTEREDE) if chat_scope else set()
    op_core: set[str] = set()
    try:
        from core.tools.operational_core_tools import OPERATIONAL_CORE_TOOL_NAMES
        op_core = set(OPERATIONAL_CORE_TOOL_NAMES)
    except Exception as exc:  # en forening maa ikke braekke tool-stien
        logger.debug("session_tool_pin: kunne ikke hente operational core: %s", exc)
    try:
        from core.tools.copilot_tool_pruning import (
            REQUIRED_LAZY_TOOL_NAMES,
            SAFETY_FLOOR,
        )
    except Exception as exc:  # en forening maa ikke braekke tool-stien
        logger.debug("session_tool_pin: kunne ikke hente de garanterede: %s", exc)
        return sorted(set(navne) | op_core | chat_ekstra)
    try:
        from core.tools.copilot_tool_pruning import agent_contract_pinned
        agent = set(agent_contract_pinned())
    except Exception as exc:  # samme regel: en forening maa ikke braekke tool-stien
        logger.debug("session_tool_pin: kunne ikke hente agent-vaerktoejerne: %s", exc)
        agent = set()
    return sorted(
        set(navne)
        | set(REQUIRED_LAZY_TOOL_NAMES)
        | set(SAFETY_FLOOR)
        | op_core
        | agent
        | chat_ekstra
    )


def uleverbare_garanterede(leverbare: set[str], *, chat_scope: bool = False) -> list[str]:
    """De garanterede navne som `leverbare` (katalog + prunerens egne) IKKE har.

    Ren funktion: det er de navne `_med_garanterede` lover, men som intet array
    bygget af det katalog kan baere. Tom liste = garantien holder fuldt ud.
    """
    return sorted(set(_med_garanterede([], chat_scope=chat_scope)) - set(leverbare))


def _intersect_allowed(names: list[str], allowed_set: set[str] | None) -> list[str]:
    if allowed_set is None:
        return names
    return sorted({n for n in names if n in allowed_set})


def resolve(
    session_id: str,
    selected_names: list[str],
    extra_required: tuple[str, ...] = (),
    *,
    allowed_names: Iterable[str] | None = None,
) -> tuple[list[str], str]:
    """Hvilke værktøjer skal denne tur sende?

    Returnerer (navne, kilde) hvor kilde er "pinned" (genbrugt, præfiks holder),
    "pinned-new" (denne tur låste sættet) eller "router" (låsen er slået fra).
    Self-safe: enhver fejl → routerens eget valg, som før.

    ``extra_required`` er værktøjer der er nødvendige netop fordi prompten
    nævner dem — i praksis ``skill_invoke`` når et skill matcher (2/10-2026).
    De flettes ind i LÅSEN, ikke kun i svaret, så arrayet står stille fra næste
    tur af. Uden det nåede den betingede pin kun første pas, og de agentiske
    runder — hvor arbejdet sker — havde intet skill-værktøj overhovedet.

    ``allowed_names`` (valgfrit) er den faktiske autoriserede katalog-mængde.
    Når angivet, skæres både returværdien og forældede låse strengt mod denne
    mængde, så et rettighedsskift aldrig fastholder forbudte gamle navne.
    """
    sid = str(session_id or "").strip()
    allowed_set = (
        {str(n).strip() for n in allowed_names if str(n).strip()}
        if allowed_names is not None
        else None
    )
    # Kill-switch slaar ogsaa B0-garantien fra: pin_enabled=False er gammel
    # adfaerd, routerens raa valg uden garanti.
    chat_scope = bool(sid) and pin_enabled() and _er_chat_scope(sid)
    picked = [str(n).strip() for n in (selected_names or []) if str(n).strip()]
    ekstra = [str(n).strip() for n in (extra_required or []) if str(n).strip()]
    if allowed_set is not None:
        picked = [n for n in picked if n in allowed_set]
        ekstra = [n for n in ekstra if n in allowed_set]

    if not sid or not pin_enabled():
        if allowed_set is None:
            return picked, "router"
        return _intersect_allowed(_med_garanterede([*picked, *ekstra], chat_scope=chat_scope), allowed_set), "router"

    if not picked and not ekstra:
        if allowed_set is None:
            return [], "router"
        try:
            existing = get_pinned(sid)
            if existing:
                valid_existing = [n for n in existing if n in allowed_set]
                if valid_existing:
                    if len(valid_existing) != len(existing):
                        pin(sid, valid_existing)
                    return _intersect_allowed(_med_garanterede(valid_existing, chat_scope=chat_scope), allowed_set), "pinned"
                clear(sid)
        except Exception as exc:
            logger.debug("session_tool_pin: resolve(tom) faldt tilbage: %s", exc)
        return _intersect_allowed(_med_garanterede([], chat_scope=chat_scope), allowed_set), "router"

    try:
        existing = get_pinned(sid)
        if existing:
            # ── Laasen maa ikke laase de KRAEVEDE ude (30/9-2026) ──────────
            #
            # `existing` blev sat én gang og returneres derefter i stedet for
            # routerens valg. Alt der bliver noedvendigt SENERE naaede derfor
            # aldrig frem — laasen nulstilles foerst ved compaction.
            if allowed_set is not None:
                valid_existing = [n for n in existing if n in allowed_set]
                dropped_forbidden = len(valid_existing) != len(existing)
                if not valid_existing:
                    pin(sid, [*picked, *ekstra])
                    return (
                        _intersect_allowed(_med_garanterede([*picked, *ekstra], chat_scope=chat_scope), allowed_set),
                        "pinned-new",
                    )
                if dropped_forbidden or (ekstra and not set(ekstra) <= set(valid_existing)):
                    updated = pin(sid, [*valid_existing, *ekstra])
                    return _intersect_allowed(_med_garanterede(updated, chat_scope=chat_scope), allowed_set), "pinned"
                return _intersect_allowed(_med_garanterede(valid_existing, chat_scope=chat_scope), allowed_set), "pinned"
            if ekstra and not set(ekstra) <= set(existing):
                return _med_garanterede(pin(sid, [*existing, *ekstra]), chat_scope=chat_scope), "pinned"
            return _med_garanterede(existing, chat_scope=chat_scope), "pinned"
        # FOERSTE tur i sessionen. Foreningen skal ogsaa gaelde HER: uden den
        # var de garanterede vaerktoejer fravaerende praecis paa den tur der
        # laaser saettet — og saa manglede de i hele sessionens levetid.
        # Det er samtidig aabneren, som baerer ~35 % af al cache-miss.
        pin(sid, [*picked, *ekstra])
        return _intersect_allowed(_med_garanterede([*picked, *ekstra], chat_scope=chat_scope), allowed_set), "pinned-new"
    except Exception as exc:
        logger.debug("session_tool_pin: resolve faldt tilbage til routeren: %s", exc)
        if allowed_set is not None:
            return _intersect_allowed(_med_garanterede([*picked, *ekstra], chat_scope=chat_scope), allowed_set), "router"
        return picked, "router"


def build_session_tool_pin_surface(session_id: str = "") -> dict[str, Any]:
    names = get_pinned(session_id) if session_id else []
    return {
        "active": bool(names),
        "enabled": pin_enabled(),
        "count": len(names),
        "summary": (
            f"{len(names)} vaerktoejer laast for sessionen"
            if names else "intet laast (routeren vaelger)"
        ),
    }
