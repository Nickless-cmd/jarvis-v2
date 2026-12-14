"""Leverance-dommens udfald: afvis, fortsæt eller anmod om integration.

Udskilt fra ``agent_runtime_spawn.py`` (Boy Scout-reglen: filen var over 2000
linjer, og denne enhed — dommens handling og fortsættelsesloftet — er den der
rettes her). ``agent_runtime_spawn`` re-eksporterer navnene, så eksisterende
importer virker uændret.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


#: Hvor mange gange en ``partial``-dom må sende den samme agent tilbage.
#: Loftet findes fordi dommeren er et model-kald: svarer den ``partial`` på
#: hvert forsøg, ville fortsættelsen ellers køre i ring på Jarvis' kvote.
_MAX_DELIVERY_CONTINUATIONS = 2


def _delivery_continue(agent_id: str, result: dict[str, object]) -> tuple[str, str, str]:
    """Send agenten tilbage med dommerens feedback som ny opgave.

    Genbruger ``followup_agent``: den opretter et nyt assignment og et nyt run
    på samme agent-id, provisionerer worktreen og bærer idempotency-nøglen.
    En egen gen-dispatch ville være endnu et system ved siden af det der
    allerede ejer spørgsmålet — samme fejl som den lokale lease.

    Returnerer tomme strenge når fortsættelsen blev sat i gang: runnet er
    afsluttet korrekt, og det nye run bærer arbejdet videre. Er loftet nået
    eller kunne fortsættelsen ikke oprettes, lukkes runnet som ``declined``
    — et arbejde der ikke bliver færdigt er ikke en succes.
    """
    feedback = str(result.get("delivery_reason") or "").strip()
    try:
        from core.runtime.db_agent_contract import open_assignment_for_agent
        from core.runtime.db_agent_runtime import get_agent_registry_entry
        from core.services import agent_contract_service as _svc

        asg = open_assignment_for_agent(agent_id)
        if not asg:
            return "declined", "DELIVERY_NOT_SOLVED", "delivery"
        # Tællingen læses af assignment-sporet, ikke af en tæller vi selv
        # holder: `agent_registry` har ingen kolonne til den, og et genstartet
        # run skal se de forsøg der allerede er brugt. `operation` er den
        # kolonne fortsættelsen selv skriver i, så sporet er selvbeskrivende.
        agent = get_agent_registry_entry(agent_id) or {}
        forsøgt = _fortsaettelser_brugt(
            owner_user_id=str(asg.get("owner_user_id") or ""),
            origin_session_id=str(asg.get("origin_session_id") or ""),
            agent_id=agent_id,
            assignment_id=str(asg.get("assignment_id") or ""),
        )
        if forsøgt >= _MAX_DELIVERY_CONTINUATIONS:
            logger.info(
                "leverance-dommen bad om fortsaettelse for %s, men loftet er "
                "naaet (%s/%s) — runnet lukkes som ikke loest",
                agent_id, forsøgt, _MAX_DELIVERY_CONTINUATIONS)
            return "declined", "DELIVERY_NOT_SOLVED", "delivery"

        # RESTERENDE budget, ikke loftet. (6/12-2026) Foerste version sendte
        # agentens `budget_tokens` videre, saa to fortsaettelser gav tre gange
        # den kvote opgaven var tildelt — og en `partial`-dom kunne dermed
        # fordyre en koersel uden at nogen havde besluttet det. Et opbrugt
        # budget lukker som ikke-loest: en fortsaettelse uden kvote ville
        # starte et run der ikke kan fuldfoere.
        loft = int(agent.get("budget_tokens") or 0)
        brugt = int(agent.get("tokens_burned") or 0)
        resterende = max(0, loft - brugt) if loft > 0 else 0
        if loft > 0 and resterende <= 0:
            logger.info(
                "leverance-dommen bad om fortsaettelse for %s, men budgettet er "
                "opbrugt (%s/%s) — runnet lukkes som ikke loest",
                agent_id, brugt, loft)
            return "declined", "DELIVERY_NOT_SOLVED", "delivery"

        oprindeligt = str(asg.get("goal") or "").strip()
        maal = oprindeligt
        if feedback:
            maal = (
                f"{oprindeligt}\n\n"
                f"En tidligere leverance paa denne opgave blev vurderet som "
                f"mangelfuld: {feedback}\n"
                f"Færdiggør de krav der mangler. Byg paa det arbejde der "
                f"allerede ligger i worktreen frem for at starte forfra."
            ).strip()
        svar = _svc.followup_agent(
            owner_user_id=str(asg.get("owner_user_id") or ""),
            origin_session_id=str(asg.get("origin_session_id") or ""),
            parent_run_id=str(asg.get("parent_run_id") or ""),
            agent_id=agent_id,
            goal=maal,
            expected_result=str(asg.get("expected_result") or ""),
            budget_tokens=resterende,
            # Nøglen gør et gentaget kald idempotent: samme dom må ikke give
            # to fortsættelser af samme run.
            idempotency_key=f"delivery-continue:{asg.get('assignment_id')}:{forsøgt + 1}",
            operation="delivery_continue",
        )
        if str(svar.get("status") or "") == "error":
            if str(svar.get("error_code") or "") == "IDEMPOTENCY_CONFLICT":
                # (7/12-2026, review R4) Nøglen er assignment + løbenummer, så en
                # konflikt betyder at DENNE fortsættelse allerede findes — digesten
                # rummer det resterende budget, som kan have rykket sig mellem to
                # udløsninger. At lukke runnet her ville erklære et arbejde ikke
                # løst, mens dets fortsættelse kører.
                logger.info("leverance-dommen bad om fortsaettelse for %s, som allerede "
                            "er oprettet — intet at gøre", agent_id)
                return "", "", ""
            logger.warning(
                "leverance-dommen bad om fortsaettelse for %s, men followup "
                "blev afvist: %s", agent_id, svar.get("error_code"))
            return "declined", "DELIVERY_NOT_SOLVED", "delivery"
        return "", "", ""
    except Exception:
        logger.warning(
            "leverance-dommen bad om fortsaettelse for %s, men den kunne ikke "
            "oprettes — runnet lukkes som ikke loest", agent_id, exc_info=True)
        return "declined", "DELIVERY_NOT_SOLVED", "delivery"


_FORTSAETTELSE_NOEGLE = "delivery-continue:"


def _fortsaettelser_brugt(*, owner_user_id: str, origin_session_id: str, agent_id: str,
                          assignment_id: str = "") -> int:
    """Hvor mange fortsættelser dommen allerede har udløst for DENNE opgave.

    (7/12-2026, review R4) Tidligere talte loftet alle ``delivery_continue``-
    assignments for (ejer, session, agent). En genbrugt agent arvede dermed de
    forsøg en TIDLIGERE opgave havde brugt, og kunne få sin første ``partial``
    lukket som ikke løst. Nu følges kæden: en fortsættelses idempotency-nøgle er
    ``delivery-continue:<assignment der blev fortsat>:<løbenummer>``, så dybden er
    antallet af led fra det dømte assignment op til den oprindelige opgave. Rækker
    hos en anden ejer eller i en anden session kan ikke forlænge kæden.

    Uden ``assignment_id`` tælles pr. agent som før — det kan kun give et HØJERE
    tal, altså den konservative retning.

    KASTER ved en læsefejl. Før gav en fejl ``0`` = «ingen brugt», så en fejl åbnede
    loftet (og docstringen lovede det modsatte). Kalderen fanger undtagelsen og
    lukker runnet som ikke løst: en ulæselig tæller må ikke give flere forsøg.
    """
    from core.runtime.db_core import connect

    with connect() as conn:
        if not assignment_id:
            row = conn.execute(
                "SELECT COUNT(*) FROM agent_assignments WHERE owner_user_id=? "
                "AND origin_session_id=? AND agent_id=? AND operation=?",
                (owner_user_id, origin_session_id, agent_id, "delivery_continue"),
            ).fetchone()
            return int(row[0]) if row else 0
        dybde = 0
        aktuel = assignment_id
        # Loft på løkken: kæden kan ikke være længere end loftet + 1, og en cyklus
        # i data må ikke kunne hænge dommen.
        while dybde <= _MAX_DELIVERY_CONTINUATIONS:
            row = conn.execute(
                "SELECT operation, idempotency_key FROM agent_assignments "
                "WHERE assignment_id=? AND owner_user_id=? AND origin_session_id=?",
                (aktuel, owner_user_id, origin_session_id),
            ).fetchone()
            if not row:
                break
            operation, noegle = str(row[0] or ""), str(row[1] or "")
            if operation != "delivery_continue" or not noegle.startswith(_FORTSAETTELSE_NOEGLE):
                break
            forrige = noegle[len(_FORTSAETTELSE_NOEGLE):].rsplit(":", 1)[0]
            if not forrige:
                break
            dybde += 1
            aktuel = forrige
        return dybde


def _delivery_verdict_outcome(agent_id: str, result: dict[str, object]) -> tuple[str, str, str]:
    """Omsæt leverance-dommen til et run-udfald — og udfør dens handling.

    (6/12-2026) Fase E's ``delivery_action`` blev sat på resultatet, men havde
    ingen produktionsforbruger: dommen var ren information på et run der gik
    videre uanset hvad. Det er præcis fejlformen ved ``resume_deferred``.

      reject      -> runnet lukkes som ``declined`` (leverancen er ikke løst)
      integrate   -> den EKSISTERENDE integrationskontrol anmodes
      investigate -> Centralen får et signal Jarvis kan se
      continue    -> agenten sendes tilbage med feedbacken som ny opgave

    ``continue`` var indtil 6/12-2026 kun et felt i payloaden: feedbacken
    fandtes, men agenten blev aldrig sendt tilbage, så en mangelfuld leverance
    var i praksis en fejlet agent. Den genbruger ``followup_agent`` — nyt
    assignment, nyt run, samme agent-id — frem for at opfinde en gen-dispatch.

    Loftet er ikke kosmetik: en dommer der svarer ``partial`` på hvert forsøg
    ville ellers sende den samme agent i ring på Jarvis' kvote. Efter
    ``_MAX_DELIVERY_CONTINUATIONS`` forsøg lukkes runnet som ``declined`` med
    ``DELIVERY_NOT_SOLVED`` — samme udfald som ``reject``, for et arbejde der
    ikke bliver færdigt er ikke en succes uanset hvor mange gange det prøves.

    Kaster aldrig: en dom der fejler må ikke vælte et run der ellers sluttede.
    Returnerer ``(status, error_code, error_phase)`` — tomme strenge betyder
    «dommen ændrer ikke udfaldet».
    """
    action = str(result.get("delivery_action") or "")
    if action == "reject":
        return "declined", "DELIVERY_NOT_SOLVED", "delivery"
    if action == "continue":
        return _delivery_continue(agent_id, result)
    if action == "integrate":
        try:
            from core.runtime.db_agent_contract import open_assignment_for_agent
            from core.services import agent_integration as _ai
            asg = open_assignment_for_agent(agent_id)
            if asg:
                _ai.request_integration(
                    owner_user_id=str(asg.get("owner_user_id") or ""),
                    origin_session_id=str(asg.get("origin_session_id") or ""),
                    assignment_id=str(asg.get("assignment_id") or ""),
                )
        except Exception:
            logger.warning(
                "leverance-dommen bad om integration for %s, men anmodningen "
                "kunne ikke oprettes — dommen er stadig baaret ud", agent_id, exc_info=True)
    elif action == "investigate":
        try:
            from core.services.central_core import central as _central
            _central().observe({
                "cluster": "agent", "nerve": "delivery_unverifiable",
                "agent_id": str(agent_id or ""),
                "verdict": str(result.get("delivery_verdict") or ""),
                "reason": str(result.get("delivery_reason") or "")[:160],
            })
        except Exception:
            logger.debug("kunne ikke sende leverance-signal til Centralen", exc_info=True)
    return "", "", ""
