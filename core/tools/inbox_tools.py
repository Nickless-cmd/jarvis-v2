"""De tre indbakke-værktøjer: `inbox`, `inbox_done`, `inbox_drop`.

Opgave 5 i `docs/superpowers/specs/2026-10-03-indbakke-som-kontrolflade-design.md`.

## Hvorfor en egen fil, og ikke i `simple_tools_definitions.py`

Et værktøjsnavn bor **fem** steder: skema, eksekutor, dispatch, desk og mobil.
Målt 2/10-2026 ramte jeg tre af de fem i første forsøg. Og en AST-sletning af et
skema i den store definitions-fil ramte den INDRE dict og efterlod
`{'type': 'function'}` — gyldig Python, så `compileall` tav, og først
`test_browser_tools` fangede det.

Huset har allerede et mønster der undgår begge: servicemodulet ejer sit eget
`*_TOOL_DEFINITIONS` og sine `_exec_*`, og `simple_tools.py` importerer dem.
`self_wakeup` gør det, og så gør indbakken det også. Det holder
definitions-filen fra at vokse og samler de tre navne ét sted hvor de kan læses
sammen.

Filerne over 2.000 linjer (`simple_tools_definitions.py` 3.675,
`simple_tools_native.py` 3.240) røres derfor slet ikke. `simple_tools.py`
(2.264) får en import, tre dispatch-linjer og tre eksport-navne — under
Boy Scout-reglens tærskel på 20 linjer, og ingen logik-ændring.

## Færre værktøjer, ikke flere

Han har otte listnings/bogførings-værktøjer i dag. Indbakken skal **reducere**
det han kalder, ikke lægge et niende ovenpå: `inbox` erstatter i praksis
`list_self_wakeups`, `list_agents` og `bash_session_list` som *det han kalder*.

De gamle `list_*` fjernes IKKE her. De er billige, de virker
(`list_self_wakeups`: 59 kald, 0 fejl), og at fjerne et værktøj rører de samme
fem steder. En oprydning hører i sit eget spor.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

INBOX_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "inbox",
            "description": (
                "Laes din scope-afgraensede indbakke (skriver intet og "
                "kvitterer intet). Standard view='overview' giver kortfattede "
                "optellinger, friskhed, kildedaekning og begraensede "
                "hoejdepunkter. Brug view='items' med valgfri kind/attention/"
                "limit/cursor til sideopdeling, eller view='detail' med id for "
                "en enkelt post. Aldrig vilkaarlig ejer/session/workspace."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "view": {
                        "type": "string",
                        "enum": ["overview", "items", "detail"],
                        "description": "Visning: overview (standard), items, eller detail.",
                    },
                    "kind": {
                        "type": "string",
                        "enum": [
                            "all", "routine", "wakeup", "reminder", "nexus",
                            "side_task", "agent_result", "system_notice",
                            "proactive_attention", "midway", "initiative",
                        ],
                        "description": "Filtrer paa kildetype (standard: all).",
                    },
                    "attention": {
                        "type": "string",
                        "enum": [
                            "all", "due", "upcoming", "active",
                            "waiting", "blocked", "terminal",
                        ],
                        "description": "Filtrer paa opmaerksomhedsstatus (standard: all).",
                    },
                    "id": {
                        "type": "string",
                        "description": "Post-id eller navnerums-id (kun til view='detail').",
                    },
                    "limit": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 50,
                        "description": "Antal poster per side (1..50, standard 20).",
                    },
                    "cursor": {
                        "type": "string",
                        "description": "Uigennemsigtig side-cursor fra tidligere items-kald.",
                    },
                },
                "required": [],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inbox_done",
            "description": (
                "Kvittér en ALLEREDE UDFOERT opgave i indbakken. For en fyret "
                "vaekning kalder den mark_wakeup_consumed; for et job eller en "
                "agent kontrollerer den terminalt udfald foerst. Den markerer "
                "IKKE en endnu ikke fyret vaekning som brugt. Dette er den ene "
                "af to maader en blokerende post frigives — et blik paa `inbox` "
                "frigiver ikke. Er posten en `side-`-opgave, kraever lukningen "
                "et `bevis` for hvad der faktisk blev gjort. Et projiceret agentresultat "
                "(asg-…) kvitteres med inbox_ack og afventer derefter bevis fra kilden."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "string",
                           "description": "Postens id, praecis som `inbox` viste "
                                          "det (f.eks. wake-49b89a51de)."},
                    "bevis": {"type": "string",
                              "description": "Kraves for en side-opgave: hvad der "
                                             "faktisk blev gjort (commit, fil eller "
                                             "maalt resultat)."},
                },
                "required": ["id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inbox_drop",
            "description": (
                "Afvis en aaben indbakke-post med begrundelse. Den stopper IKKE "
                "et koerende job eller en agent — annullering er en selvstaendig "
                "handling med egne tilladelser. Begrundelsen er obligatorisk: en "
                "afvisning uden grund kan ikke efterproeves bagefter."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "Postens id."},
                    "reason": {"type": "string",
                               "description": "Hvorfor den ikke skal goeres."},
                },
                "required": ["id", "reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inbox_ack",
            "description": (
                "Kvittér modtagelse i den aktuelle session. For agentresultater bruges "
                "assignment-id alene. For CI-svar bruges postens inbox-id alene. "
                "For ack-id ved fejl eller Nexus med svarpligt skal "
                "du også vælge action. Kvittering lukker aldrig posten, foretager ingen "
                "genkørsel og sender intet svar. Læsning kvitterer ikke."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {
                        "type": "string",
                        "description": "Det nøjagtige id fra inbox eller værnet (asg-…, inbox-… eller ack-…).",
                    },
                    "action": {
                        "type": "string", "enum": ["investigate", "retry", "answer", "needs_owner"],
                        "description": "Kun for ack-id. Undersøg, planlæg nyt forsøg, besvar Nexus eller afvent ejer.",
                    },
                },
                "required": ["id"],
                "additionalProperties": False,
            },
        },
    },
]


def _bruger() -> str:
    """Den autentificerede bruger. Tom streng når ingen er bundet.

    Værktøjerne tager IKKE et bruger-id som parameter. Kunne modellen vælge
    bruger, var hele bruger-afgrænsningen et flag kalderen styrer — præcis den
    fejlform `registrer_kilde` er bygget imod.
    """
    # ÉN definition, i `inbox_state.laese_bruger`. Min foerste udgave her
    # faldt tilbage paa workspacet UDEN at kraeve owner-rollen, og standarden
    # er «bjorn» — saa en tabt ContextVar i en anden brugers session gav
    # adgang til Bjoerns indbakke.
    try:
        from core.services.inbox_state import laese_bruger
        return laese_bruger()
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_tools: kunne ikke laese bruger-konteksten: %s", exc)
        return ""


#: Sektionerne i visningen — ÉN liste, delt af teksten og af skemaets
#: beskrivelse. To lister drev fra hinanden: skemaet sagde «Seks sektioner»
#: længe efter der var otte, og nævnte «hvad der gentager sig» — en sektion der
#: ikke findes i visningen (`Kilder.gentagende` er `lambda _b: []` og har
#: aldrig haft en kilde). Beskrivelsen er det modellen læser FØR den kalder, så
#: et forkert tal der er ikke kosmetik.
_SEKTIONER: tuple[tuple[str, str], ...] = (
    ("VAKTE DENNE TUR", "vakte"),
    ("VENTER PAA DIG", "venter_paa_dig"),
    ("I GANG", "i_gang"),
    ("SIDEOPGAVER", "sideopgaver"),
    # Beslutnings-posterne fik deres egen sektion 5/10-2026. De gater ikke,
    # så de hører ikke under «VENTER PÅ DIG» — men de bliver i VISNINGEN,
    # fordi sektionen er det eneste sted alle beslutnings-id'er står
    # (gaten navngiver kun de 12 værste). Se `inbox_view._UDEN_LOFT`.
    ("BESLUTNINGER", "beslutninger"),
    # Genstarter (25/10-2026) — se `inbox_view.genstarter`. De gater ikke;
    # de er det eneste sted jeg kan se at en genstart faktisk skete.
    ("GENSTARTET", "genstarter"),
    # Husets orientering (1/12-2026) — `run_closure`, `background_attention`
    # m.fl. De kan ikke gate, og de stod før under «VENTER PAA DIG» alene
    # fordi ejeren ikke var Bjørn. Se `inbox_view.orientering`.
    ("TIL ORIENTERING", "orientering"),
    ("PAA VEJ", "paa_vej"),
    ("PLANLAGTE", "planlagte"),
    ("VENTER PAA BJOERN", "venter_paa_bjorn"),
)


def _tekst(v: dict[str, Any]) -> str:
    """Visningen som ÉN tekst. Tomme sektioner udelades helt.

    En overskrift med nul linjer er støj: den fylder i prompten og siger
    ingenting. Og rækkefølgen er fast — «VENTER PÅ DIG» øverst efter «VAKTE»,
    fordi det er den eneste sektion der kan blokere.
    """
    ud: list[str] = []
    for titel, noegle in _SEKTIONER:
        poster = list(v.get(noegle) or [])
        if not poster:
            continue
        ud.append(f"{titel} ({len(poster)})" if len(poster) > 1 else titel)
        ud += [f"  {p.get('linje') or p.get('id')}" for p in poster]
        if v.get(f"{noegle}_skjult"):
            ud.append(f"  +{v[f'{noegle}_skjult']} mere")
    tal = int(v.get("backlog_tal") or 0)
    handling = int(v.get("backlog_handling_tal") or 0)
    if tal:
        ud.append(
            f"\nBacklog: {tal} kendte fund · {handling} kræver handling "
            "→ GET /central/candidates")
    if v.get("status") == "unknown" or v.get("unknown"):
        grund = str(v.get("reason") or v.get("error") or "ukendt").strip()
        ud.append(f"Indbakke-status: ukendt ({grund}).")
    elif v.get("incomplete") or v.get("partial") or v.get("missing_sources"):
        mangler = ", ".join(str(s) for s in (v.get("missing_sources") or ()))
        note = f"Daekning: ufuldstaendig (ukendte kilder: {mangler})" if mangler else "Daekning: ufuldstaendig"
        ud.append(note)
    tekst = "\n".join(ud) if ud else "Indbakken er tom."
    return tekst if len(tekst) <= 3500 else tekst[:3497] + "..."


def _strip_runtime(arguments: dict[str, Any] | None) -> dict[str, Any] | None:
    """Fjern runtime-injicerede `_runtime_*`-selectors; de er ikke bruger-input."""
    if not isinstance(arguments, dict):
        return arguments
    return {k: v for k, v in arguments.items() if not str(k).startswith("_runtime_")}


def _exec_inbox(arguments: dict[str, Any] | None = None, **_kw) -> dict[str, Any]:
    """Scope-afgraenset indbakke-laesning (overview/items/detail). Skriver intet."""
    bruger = _bruger()
    if not bruger:
        # Typet fejl, ikke en undtagelse, og ALDRIG en liste over alle brugere.
        return {"status": "error", "error": "ingen autentificeret bruger"}
    from core.services.inbox_query import query_inbox
    return query_inbox(bruger, arguments=_strip_runtime(arguments))


def _exec_inbox_done(arguments: dict[str, Any] | None = None, **_kw) -> dict[str, Any]:
    a = arguments or {}
    post_id = str(a.get("id") or "").strip()
    if not post_id:
        return {"status": "error", "error": "id kraeves"}
    bruger = _bruger()
    if not bruger:
        return {"status": "error", "error": "ingen autentificeret bruger"}
    from core.services.inbox_state import done
    r = done(bruger, post_id, bevis=str(a.get("bevis") or ""))
    # `ukendt` er IKKE en succes. Et «ok» paa et id der ikke findes ville
    # frigive gaten uden at lukke noget — husets hyppigste fejlform.
    if r.get("status") == "ukendt":
        return {"status": "error", "error": f"ingen aaben post med id {post_id}",
                "id": post_id}
    if r.get("status") != "ok":
        return {"status": "error", "error": str(r.get("error") or "decision denied"),
                "code": str(r.get("reason") or "DECISION_DENIED"), "id": post_id}
    return {"status": "ok", "id": post_id, "type": str(r.get("type") or "")}


def _blokeret_for_autonom(post_id: str, bruger: str) -> str:
    """Grund til at NÆGTE en autonom afvisning — ellers tom streng.

    `bloker` er principalens eksplicitte KRÆVE (4/10-2026): huset kan
    informere, Jarvis kan binde sig selv, og Bjørn kan kræve — men kun ved en
    eksplicit handling. Uden dette værn kunne en kørsel UDEN VIDNER ophæve
    netop den kræve, og så var den ikke en kræve.

    Egne poster må altid lukkes: det er «det du selv har lovet kommer tilbage
    til dig», og gaten ville ellers være en fælde uden udgang. `inbox_done`
    er heller ikke ramt — den kræver et terminalt udfald.

    Fald-retningen er NÆGT: at afvise er irreversibelt, posten kan altid
    lukkes senere, og `done`-vejen er stadig åben. En fejlende læsning må
    ikke åbne hullet.
    """
    try:
        from core.services.run_autonomy_context import is_autonomous
        autonom = is_autonomous()
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_tools: kunne ikke laese autonomi-flaget: %s", exc)
        return ("en autonom koersel kan ikke afvise en post naar "
                "autonomi-flaget ikke kan laeses")
    if not autonom:
        return ""
    try:
        from core.runtime import db_inbox
        post = db_inbox.hent(bruger_id=bruger, kilde_id=post_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_tools: kunne ikke afgoere bloker for %s: %s",
                       post_id, exc)
        return ("en autonom koersel kan ikke afvise en post naar dens "
                "bloker-status ikke kan laeses")
    if post and post.get("bloker"):
        return ("posten er markeret `bloker` af principalen — kun en synlig "
                "tur kan afvise den (eller `inbox_done` hvis den ER udfoert)")
    return ""


def _exec_inbox_drop(arguments: dict[str, Any] | None = None, **_kw) -> dict[str, Any]:
    a = arguments or {}
    post_id = str(a.get("id") or "").strip()
    grund = str(a.get("reason") or "").strip()
    if not post_id:
        return {"status": "error", "error": "id kraeves"}
    if not grund:
        return {"status": "error", "error": "reason kraeves — en afvisning uden "
                                            "grund kan ikke efterproeves"}
    bruger = _bruger()
    if not bruger:
        return {"status": "error", "error": "ingen autentificeret bruger"}
    naegt = _blokeret_for_autonom(post_id, bruger)
    if naegt:
        return {"status": "error", "error": naegt, "id": post_id}
    from core.services.inbox_state import drop
    r = drop(bruger, post_id, grund)
    if r.get("status") == "ukendt":
        return {"status": "error", "error": f"ingen aaben post med id {post_id}",
                "id": post_id}
    if r.get("status") != "ok":
        return {"status": "error", "error": str(r.get("error") or "decision denied"),
                "code": str(r.get("reason") or "DECISION_DENIED"), "id": post_id}
    return {"status": "ok", "id": post_id, "type": str(r.get("type") or "")}


def _exec_inbox_ack(arguments: dict[str, Any] | None = None, **_kw) -> dict[str, Any]:
    a = _strip_runtime(arguments) or {}
    if not isinstance(a, dict) or not isinstance(a.get("id"), str):
        return {"status": "error", "code": "INVALID_ARGUMENT", "error": "id kræves"}
    follow_up = a["id"].strip().startswith("ack-")
    valid = {"id", "action"} if follow_up else {"id"}
    extra = [k for k in a if k not in valid]
    if extra:
        return {"status": "error", "code": "INVALID_ARGUMENT",
                "error": f"ukendte parametre: {', '.join(sorted(extra))}"}
    asg_id = str(a.get("id") or "").strip()
    if not asg_id:
        return {"status": "error", "code": "INVALID_ARGUMENT", "error": "id kraeves"}
    if follow_up:
        from core.services.inbox_attention import acknowledge
        return acknowledge(asg_id, a.get("action"))
    if asg_id.startswith("inbox-"):
        from core.runtime.db_inbox_decisions import acknowledge_ci_result
        return acknowledge_ci_result(_bruger(), asg_id)
    from core.services.agent_result_inbox_adapter import acknowledge_agent_result
    r = acknowledge_agent_result(asg_id)
    if r.get("status") != "ok":
        return {
            "status": "error",
            "code": str(r.get("code") or "ACK_DENIED"),
            "error": str(r.get("error") or "kunne ikke kvittere agent-resultat"),
            "id": asg_id,
        }
    return {
        "status": "ok",
        "id": asg_id,
        "acknowledged": True, "settled": False,
        "replayed": bool(r.get("replayed", False)),
        "message_id": str(r.get("message_id") or ""),
    }


__all__ = [
    "INBOX_TOOL_DEFINITIONS", "_exec_inbox", "_exec_inbox_ack",
    "_exec_inbox_done", "_exec_inbox_drop",
]
