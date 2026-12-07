"""De fem udfald et værktøjskald kan ende i — og hvad man må gøre ved hvert.

## Hvorfor modulet findes

Indtil 7/12-2026 havde eksekveringsvejen to udfald: `ok` og `error`. Det er
en sammenlægning der koster, fordi de to ord dækker over fem forskellige
virkeligheder:

  * et kald der blev **afvist før det kørte** (gate, mandat, ugyldige args)
  * et kald der **lykkedes**
  * et kald der **fejlede med et dokumenteret udfald** (vi VED det intet gjorde)
  * et kald der blev **delvist gennemført** (skrev 3 af 5 rækker, sendte
    halvdelen af en fil, dræbte processen midt i)
  * et kald hvor vi **ikke ved** om det skete

Forskellen er ikke akademisk. Den afgør om et automatisk genforsøg er sikkert.
At kalde en delvist gennemført mutation for «fejlet» inviterer til at gøre den
to gange — og to mutationer er værre end en manglende viden.

## Den skarpe regel (Bjørn 7/12-2026)

    En fejl rapporteret af klienten betyder ikke nødvendigvis, at operationen
    ikke har haft sideeffekter. En mutation kan fejle efter delvis gennemførelse.

Derfor: en klient-rapporteret fejl på et værktøj der KAN mutere er
`PARTIAL`, ikke `FAILED_DOCUMENTED`. Kun et værktøj der beviseligt ikke ændrer
verden (erklæret `read_only`) kan fejle dokumenteret og dermed gentages.

## Hvad der allerede fandtes — og genbruges

`core/services/retry_admissibility.py` (K7) har dommen for `unknown_outcome`:
kun `read_only` må gentages automatisk. Dette modul udvider den dom til alle
fem tilstande i stedet for at bygge en parallel beslutning. `may_auto_retry`
kaldes stadig for bagudkompatibilitet.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# ── de fem tilstande ─────────────────────────────────────────────────────
#: Kaldet nåede aldrig en executor. Der er intet at fortryde.
REJECTED = "rejected_before_execution"
#: Kaldet kørte og gjorde præcis det det skulle.
SUCCEEDED = "succeeded"
#: Kaldet fejlede, og vi kan dokumentere at det ikke efterlod sig noget.
FAILED_DOCUMENTED = "failed_documented"
#: Kaldet fejlede, men kan have efterladt en delvis virkning.
PARTIAL = "partial"
#: Vi afsendte og så aldrig udfaldet.
UNKNOWN = "unknown_outcome"

ALLE = (REJECTED, SUCCEEDED, FAILED_DOCUMENTED, PARTIAL, UNKNOWN)

#: Tilstande hvor en automatisk gentagelse er meningsløs eller farlig uden
#: yderligere bevis. `SUCCEEDED` er ikke i listen fordi man ikke gentager en
#: succes — den er afgjort, ikke blokeret.
KRÆVER_MENNESKE = frozenset({PARTIAL, UNKNOWN})


@dataclass(frozen=True)
class Udfald:
    tilstand: str
    grund: str
    #: Kan værktøjet ændre verden? `read_only`, `non_idempotent_write` eller
    #: `unknown` — sidstnævnte behandles som farligst.
    effekt: str = "unknown"
    #: Sand når vi VED at intet blev efterladt. Kun da må en mutation gentages.
    sikkert_at_gentage: bool = False


def _effekt(tool_name: str) -> str:
    """Værktøjets erklærede effekt-klasse — gættet er `unknown`, ikke `safe`."""
    try:
        from core.tools.tool_definition_v2 import describe
        d = describe(tool_name)
        return d.effect_class if d is not None else "unknown"
    except Exception:  # et fejlet opslag er svaret «ved det ikke» — ikke en fejl der må vælte kaldet
        return "unknown"


def _er_beviseligt_uskadeligt(tool_name: str) -> bool:
    """Kun `read_only` — og kun når den er ERKLAERET, ikke gættet."""
    try:
        from core.tools.tool_definition_v2 import READ_ONLY, describe
        d = describe(tool_name)
        return d is not None and d.effect_class == READ_ONLY
    except Exception:  # kan vi ikke afgøre det, er svaret nej — konservativt, ikke optimistisk
        return False


def klassificér(
    *,
    tool_name: str,
    status: str,
    dispatched: bool,
    client_reported_error: bool = False,
) -> Udfald:
    """Oversæt en rå eksekveringsstatus til en af de fem tilstande.

    `dispatched` er afgørende: et kald der blev sendt til en executor men ikke
    svarede er `UNKNOWN`. Et kald der aldrig blev sendt er `REJECTED` — uanset
    hvad status-feltet siger, for der er intet der kan have haft en virkning.
    """
    s = str(status or "").strip()
    effekt = _effekt(tool_name)
    uskadelig = _er_beviseligt_uskadeligt(tool_name)

    # ── afventer godkendelse ────────────────────────────────────────────
    # `approval_needed` er ikke et udfald — kaldet er parkeret FOER dispatch og
    # afventer ejerens svar. Intet er udfoert, saa intet kan fordobles. Det
    # behandles derfor som REJECTED med en grund der siger at det kan
    # genoptages; uden denne gren faldt det i «fejl» og blev laest som et
    # eksekveret kald der fejlede (fase 3, 7/12-2026).
    if s == "approval_needed":
        return Udfald(REJECTED, "afventer godkendelse — intet udfoert endnu", effekt, True)

    # ── afvist før execution ────────────────────────────────────────────
    if s in {"gate_blocked", "duplicate_suppressed", "invalid_tool_call"}:
        return Udfald(REJECTED, f"afvist før dispatch ({s})", effekt, True)
    if not dispatched and s not in {"ok", "error", UNKNOWN}:
        return Udfald(REJECTED, f"nåede aldrig en executor ({s})", effekt, True)

    # ── gennemført ──────────────────────────────────────────────────────
    if s == "ok":
        return Udfald(SUCCEEDED, "kaldet kørte og rapporterede succes", effekt, False)

    # ── ukendt ──────────────────────────────────────────────────────────
    if s == UNKNOWN or not dispatched:
        return Udfald(
            UNKNOWN,
            "afsendt uden svar — kan være udført",
            effekt,
            uskadelig,
        )

    # ── fejl: dokumenteret eller delvis? ────────────────────────────────
    #
    # Her ligger den vigtige skelnen. En klient der svarer «error» har set en
    # fejl — men den kan være opstået EFTER en delvis virkning. Kun når
    # værktøjet beviseligt er read_only kan vi kalde udfaldet dokumenteret.
    if uskadelig:
        return Udfald(
            FAILED_DOCUMENTED,
            "fejlede, men værktøjet er erklæret read_only — intet blev ændret",
            effekt,
            True,
        )
    return Udfald(
        PARTIAL,
        ("fejlede efter dispatch på et værktøj der kan mutere — en delvis "
         "virkning kan ikke udelukkes"),
        effekt,
        False,
    )


def maa_gentages_automatisk(udfald: Udfald, *, tool_name: str) -> Udfald:
    """Kan dette udfald gentages uden at et menneske ser på det?

    Reglen er konservativ med vilje: kun `REJECTED` (intet skete),
    `FAILED_DOCUMENTED` (bevist intet skete) og en read_only-gentagelse er
    tilladt. `PARTIAL` og `UNKNOWN` kræver altid et menneske.
    """
    if udfald.tilstand == REJECTED:
        return udfald
    if udfald.sikkert_at_gentage:
        return udfald

    # Ukendt udfald har sin egen, ældre dom i K7 — spørg den, så de to ikke
    # kan divergere. Den ser også på om PRÆCIS dette kald allerede er sket.
    if udfald.tilstand == UNKNOWN:
        try:
            from core.services.retry_admissibility import may_auto_retry
            dom = may_auto_retry(tool_name, None)
            if not dom.tilladt:
                return Udfald(UNKNOWN, dom.grund, udfald.effekt, False)
        except Exception:
            logger.warning("K7-opslag fejlede for %s — nægter gentagelse",
                           tool_name, exc_info=True)

    return Udfald(
        udfald.tilstand,
        (f"{udfald.tilstand}: {udfald.grund}. Et automatisk genforsøg kan "
         "gøre det samme to gange — et menneske skal se på det."),
        udfald.effekt,
        False,
    )


def beskriv(udfald: Udfald) -> str:
    """Én linje til modellen — hvad skete der, og hvad må jeg gøre."""
    if udfald.tilstand == REJECTED:
        return f"[afvist] {udfald.grund}. Intet blev udført."
    if udfald.tilstand == SUCCEEDED:
        return ""
    if udfald.tilstand == FAILED_DOCUMENTED:
        return f"[fejlet] {udfald.grund}. Sikkert at prøve igen."
    if udfald.tilstand == PARTIAL:
        return (f"[delvist] {udfald.grund}. Undersøg tilstanden FØR du prøver "
                "igen — en gentagelse kan fordoble virkningen.")
    return (f"[ukendt udfald] {udfald.grund}. Gentag IKKE en mutation — "
            "undersøg tilstanden først.")
