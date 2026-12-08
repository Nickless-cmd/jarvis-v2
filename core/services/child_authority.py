"""Et barn maa ikke laane foraeldrens autoritet — Fase 5.

«child authority/profile/tool scope is frozen before publication, cannot
import ambient parent authority.»

## Hvad der faktisk arves — maalt 10/9-2026

`spawn_agent_task` kalder `execute_agent_task` INLINE (linje 322): ingen traad,
ingen `contextvars.copy_context()`. Barnet koerer altsaa i foraeldrens kontekst
og ser alle fire ambiente ContextVars.

Kun ÉN af dem er en autoritet barnet ikke maa arve:

  `owner_approval`   ET MENNESKE sagde ja til DEN HER handling. Det ja gaelder
                     kaldet, ikke alt hvad kaldet maatte finde paa at starte.
                     Ryddes.
  `run_autonomy`     Et barn af en uovervaaget koersel ER uovervaaget. At rydde
                     det ville give barnet en frihed foraeldren ikke havde —
                     stik modsat af hensigten. Bevares.
  `workspace_trust`  Barnets vaerktoejs-scope hviler paa den; explore mod en
                     workstation ville holde op med at virke. Bevares.
  `tool_scoping`     Samme. Bevares.

## Er det udnytteligt i dag? Nej — og det er ikke pointen

`owner_approval` saettes kun under ét godkendt vaerktoejskald og nulstilles i
`finally`, og ingen af de nitten godkendelses-kraevende vaerktoejer spawner
agenter. Vinduet findes altsaa ikke lige nu.

Men invarianten skal holde naar det naeste vaerktoej tilfoejes, ikke kun i dag.
En arv der er utilsigtet men harmloes, bliver farlig i det oejeblik nogen
kobler de to ting sammen — og saa vil ingen huske at kigge her.
"""
from __future__ import annotations

import contextlib
import contextvars
from dataclasses import dataclass
from typing import Any, Iterator, Mapping


@contextlib.contextmanager
def uden_foraeldrens_vaerktoejsscope() -> Iterator[None]:
    """Koer barnet uden foraeldrens INTERAKTIVE vaerktoejsscope.

    MAALT 11/11-2026 — og det retter en fejl i denne fils egen tabel.

    Tabellen ovenfor siger «tool_scoping ... Bevares», med begrundelsen at
    barnets vaerktoejsscope hviler paa den. Det er forkert for kontraktagenter:
    deres vaerktoejer kommer fra `allowed_tools_json` (agentens EGEN politik),
    og scopet er en FLADE-begreb — `chat` og `code` beskriver hvilken fane
    mennesket sidder i, ikke hvad agenten maa.

    Maalt konsekvens foer rettelsen: `_build_agent_tools_payload()` med en
    researcher-politik gav

        scope=''      10 vaerktoejer (inkl. web_search)
        scope='chat'   6
        scope='code'   4  — praecis read_file, search, find_files, agent_note

    En agent dispatchet fra code mode fik altsaa fire laese-vaerktoejer i
    stedet for sine ti, kunne ikke soege paa nettet, meldte det aerligt — og
    blev bogfoert som `AGENT_INCOMPLETE`. 31 af 38 agentfejl laa i
    `delivery`-fasen. Agenten havde ret; vi tog fejl.

    Nulstilles til "" (owner/unbound = ingen flade-filtrering). Det er ikke en
    udvidelse af barnets rettigheder: `_build_agent_tools_payload(allowed)`
    skaerer stadig mod politikkens liste, saa barnet kan aldrig faa mere end
    sin egen politik giver det. Invarianten er at barnets autoritet kommer fra
    POLITIKKEN, ikke fra den flade der tilfaeldigt dispatchede det.
    """
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope
    token = set_tool_scope("")
    try:
        yield
    finally:
        reset_tool_scope(token)


@contextlib.contextmanager
def uden_foraeldrens_godkendelse() -> Iterator[None]:
    """Koer barnets arbejde UDEN foraeldrens ejer-godkendelse.

    Nulstilles i `finally`, saa foraeldrens eget kald beholder sin godkendelse
    naar barnet er faerdigt. Kaster aldrig af sig selv.
    """
    token = None
    try:
        from core.tools.owner_approval import _ejer_godkendt
        token = _ejer_godkendt.set(False)
    except Exception:
        token = None
    try:
        yield
    finally:
        if token is not None:
            try:
                from core.tools.owner_approval import _ejer_godkendt
                _ejer_godkendt.reset(token)
            except Exception:  # noqa: BLE001 — reset af en ContextVar kan ikke
                # fejle meningsfuldt; at kaste her ville skjule barnets resultat
                pass

# ── De tre myndighedsklasser (Bjoern 8/12-2026) ───────────────────────────
#
#   OWNER      myndighed givet af EJEREN selv. Den baeres af et menneskes
#              principal — aldrig af en agent.
#   DELEGATED  myndighed delegeret af en anden AI inden for dens EKSISTERENDE
#              mandat. En agent kan aldrig delegere mere end den selv har.
#   INTERNAL   resultatlagring som konsekvens af en allerede autoriseret
#              operation. Ikke en ny myndighed, og maa derfor ikke kraeve en ny
#              ejergodkendelse.
#
# Skaellet er ikke kosmetisk: uden det blev »agent« og »ejer« samme rolle, og
# en manglende identitet faldt tilbage til ejerprivilegier — praecis det Bjoern
# forbod.

OWNER = "owner"
DELEGATED = "delegated"
INTERNAL = "internal"

_MYNDIGHED_RANG = {INTERNAL: 0, DELEGATED: 1, OWNER: 2}


@dataclass(frozen=True)
class AgentIdentity:
    """Barnets identitet, baaret gennem dets assignment — ikke givet af kalderen."""

    agent_id: str
    authority: str = DELEGATED
    assignment_id: str | None = None
    parent_agent_id: str | None = None
    session_id: str | None = None
    # Det BEVISTE foraeldermandat — ikke en paastand. DELEGATED er en KLASSE,
    # ikke en selvstaendig autorisation: uden et mandat der kan verificeres i
    # `session_mandate` har agenten nul delegerbar myndighed (Bjoern 8/12-2026).
    mandate_id: str | None = None

    def __post_init__(self) -> None:
        if not str(self.agent_id or "").strip():
            raise ValueError("AgentIdentity kraever et agent_id")
        if self.authority not in _MYNDIGHED_RANG:
            raise ValueError(f"ukendt myndighedsklasse: {self.authority!r}")


_current_agent: contextvars.ContextVar[AgentIdentity | None] = contextvars.ContextVar(
    "child_authority_identity", default=None
)


def current_agent_identity() -> AgentIdentity | None:
    """Barnets identitet i dette scope — ``None`` uden for en agent-koersel."""
    return _current_agent.get()


@contextlib.contextmanager
def agent_identity_scope(identity: AgentIdentity | None) -> Iterator[AgentIdentity | None]:
    """Saet barnets identitet for blokken og nulstil den i ``finally``.

    Nulstillingen er ikke pynt: barnet koerer INLINE i foraeldrens kontekst, saa
    uden den ville foraelderen efterfoelgende baere barnets identitet.
    """
    token = _current_agent.set(identity)
    try:
        yield identity
    finally:
        _current_agent.reset(token)


def identitet_for_agent(agent_id: str, activation: Mapping[str, Any] | None = None) -> AgentIdentity:
    """Byg barnets identitet fra REGISTERET og aktiveringen.

    Aldrig fra et argument nogen kan saette: identiteten skal kunne bevises, ikke
    paastaaes. En agent faar DELEGATED — ogsaa naar foraelderen er ukendt. OWNER
    er forbeholdt et menneskes principal, saa en agent kan ikke arve den ved at
    mangle data.
    """
    from core.runtime.db_agent_runtime import get_agent_registry_entry

    entry = get_agent_registry_entry(agent_id) or {}
    act = dict(activation or {})
    parent = str(entry.get("parent_agent_id") or "").strip() or None
    session_id = str(entry.get("owner_session_id") or "").strip() or None
    # Mandatet hentes fra det SAMME lager som `_require_mandate` laeser, saa
    # der aldrig opstaar en parallel myndighed. Er der intet aktivt mandat,
    # staar `mandate_id` tom — og saa giver `may_delegate` nul delegerbar
    # myndighed (Bjoern 8/12-2026).
    mandate_id = None
    if session_id:
        try:
            from core.services import session_mandate as _sm

            for _rec in _sm.active(session_id):
                _mid = str(_rec.get("mandate_id") or "").strip()
                if _mid:
                    mandate_id = _mid
                    break
        except Exception:
            mandate_id = None
    return AgentIdentity(
        agent_id=str(agent_id),
        authority=DELEGATED,
        assignment_id=str(act.get("assignment_id") or "").strip() or None,
        parent_agent_id=parent,
        session_id=session_id,
        mandate_id=mandate_id,
    )


def _execution_er_autoriseret() -> bool:
    """Staar vi inde i en konkret, allerede autoriseret execution?

    To beviser taeller, og kun dem:

    1. `tool_execution_trace` har en aktiv execution-binding. Den saettes naar
       et kald dispatches gennem gateway'en og nulstilles i `finally`, saa den
       kan ikke opstaa uden for en handling der faktisk blev sat i gang.
    2. Et menneske har godkendt præcis denne handling (`er_ejer_godkendt`).

    Et mandat i lageret er derimod IKKE et bevis her: det siger at nogen
    engang gav en bred tilladelse, ikke at den her handling er autoriseret.
    Kan ingen af de to laeses, er svaret nej — den lukkede retning.
    """
    try:
        from core.services import tool_execution_trace as _tx

        if _tx._CURRENT_EXECUTION.get() is not None:
            return True
    except Exception:  # noqa: BLE001 — kan bindingen ikke laeses, er der intet bevis
        pass
    try:
        from core.tools.owner_approval import er_ejer_godkendt

        return bool(er_ejer_godkendt())
    except Exception:  # noqa: BLE001 — ukendt ejer-tilstand er ikke en godkendelse
        return False


def may_delegate(
    parent: AgentIdentity | None, *, authority: str, capability: str = "",
) -> bool:
    """En AI maa ikke delegere mere myndighed, end den selv har.

    Uden identitet er svaret nej til alt over INTERNAL — en manglende identitet
    maa aldrig give hoejere myndighed end en bevist en.

    DELEGATED er en KLASSE, ikke en autorisation (Bjoern 8/12-2026). Et
    ``mandate_id`` er derfor ikke bevis i sig selv: lageret skal bekraefte at
    mandatet er ægte, aktivt og i scope (``verify_valid``), og — naar en
    kapabilitet er oplyst — at det faktisk dækker den (``verify_coverage``).
    Ellers ville en vilkaarlig streng i feltet vaere delegerbar myndighed.
    INTERNAL er undtaget: det er lagring som konsekvens af en autoriseret
    execution, ikke en ny myndighed.
    """
    if authority not in _MYNDIGHED_RANG:
        return False
    if parent is None:
        # Uden identitet er INTERNAL den eneste klasse der kan komme paa tale —
        # men kun naar vi staar inde i en konkret, allerede autoriseret
        # execution. Ellers ville en vilkaarlig kalder uden identitet kunne
        # lagre resultater uden nogen autorisation overhovedet.
        return authority == INTERNAL and _execution_er_autoriseret()
    if _MYNDIGHED_RANG[authority] > _MYNDIGHED_RANG[parent.authority]:
        return False
    if authority == INTERNAL:
        # INTERNAL er lagring som konsekvens af en ALLEREDE autoriseret
        # execution — ikke en selvstaendig myndighed (Bjoern 9/12-2026).
        # Bindingen er det KONKRETE bevis: `tool_execution_trace` saetter sin
        # ContextVar naar et kald dispatches gennem gateway'en, saa den kan
        # ikke opstaa uden for en execution. «Der findes et mandat et sted» er
        # derimod ikke en binding til noget bestemt — det var den svaghed der
        # gjorde et hvilket som helst gyldigt mandat til en gratis
        # lagringsindgang, uanset hvilken handling der faktisk blev udfoert.
        return _execution_er_autoriseret()
    mandate_id = str(parent.mandate_id or "").strip()
    if not mandate_id:
        return False
    try:
        from core.services import session_mandate as _sm

        session_id = str(parent.session_id or "")
        ok, _why = _sm.verify_valid(mandate_id, session_id=session_id)
        if not ok:
            return False
        # Et mandat UDEN maskinlaesbar daekning daekker ingen gate — det er
        # selve definitionen i ``grant()``. Uden dette tjek ville et tomt
        # ``covers`` give delegerbar myndighed for ENHVER kapabilitet saa
        # laenge blot mandatet var gyldigt (uafhaengigt review 9/12-2026).
        if not _sm.covers_for(mandate_id):
            return False
        # Et gyldigt mandat giver ikke GENEREL myndighed (Bjoern 9/12-2026):
        # delegering skal navngive den konkrete kapabilitet og bevises daekket.
        # Uden kapabilitet er der intet at daekke, og svaret er nej.
        if not str(capability or "").strip():
            return False
        covered, _why = _sm.verify_coverage(
            mandate_id, capability, session_id=session_id
        )
        return covered
    except Exception:  # noqa: BLE001 — enhver fejl i mandat-opslaget er et
        # manglende bevis, og et manglende bevis er nej. Undtagelsen maa ikke
        # boble op og goere kaldestedet ansvarligt for at huske at sige nej.
        return False

