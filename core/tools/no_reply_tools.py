"""no_reply — det terminale udfald: turen slutter med stilhed og et spor.

## Hvad værktøjet er

Et typet værktøjskald modellen kan bruge i en **allerede startet** synlig tur
for at afslutte den uden at skrive et svar. Det er ikke en tom besked og ikke
en fejl — det er «der er intet at svare på, og det ved du».

Spec: `docs/specs/2026-12-10-skip-reply-v2-no-reply-design.md` (del B).
Skip-grenen i `chat_stream_v2.py` dækker den **pre-run** beslutning, hvor der
endnu ikke findes et run. Dette værktøj dækker den **in-run** beslutning, hvor
turen allerede kører og har et reelt `run_id`.

## Reglen den arver — og ikke må omgå

`spring_er_garanteret` (Bjørn 10/12-2026) siger: stilhed uden et landede spor
er et hul, ikke en gestus. Brugeren kan ikke skelne «Jarvis valgte stilhed»
fra «Jarvis var der ikke». Derfor kalder dette værktøj **den samme regel** som
pre-run-grenen i stedet for at opfinde en ny: tier den ikke, returnerer den en
fejl, og turen fortsætter som et normalt svar.

Konsekvens, som er tilsigtet og ikke en mangel: en bruger der har slået
reaktioner fra kan ikke få stilhed. De får et svar i stedet. Det er den
ærlige udveksling.

## Validering sker server-side

Modellen kan ikke tie ved at påstå det. Værktøjet slår selv den nyeste
brugerbesked op i sessionen, registrerer reaktionen på den, og spørger
`spring_er_garanteret` om sporet faktisk landede. Fejler noget, returneres
`status: "error"` — og en fejl er fail-closed: turen svarer.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

#: Hvorfor turen tier. Ukendt værdi er et ugyldigt kald (fail-closed).
GYLDIGE_GRUNDE = frozenset({"acknowledgement", "already_answered", "nothing_to_add"})


def _nyeste_brugerbesked(session_id: str) -> str:
    """Den persisterede brugerbesked turen svarer på — eller "" hvis ingen.

    Reaktionen skal sættes på den besked brugeren faktisk skrev. Vi slår den op
    frem for at lade modellen opgive et id: et model-opgivet id kunne pege på en
    anden samtales besked, og `registrer_jarvis_reaktion` ville så afvise den
    alligevel. Ét opslag, én sandhed.
    """
    sid = str(session_id or "").strip()
    if not sid:
        return ""
    try:
        from core.runtime.db import connect
        with connect() as conn:
            row = conn.execute(
                "SELECT message_id FROM chat_messages "
                "WHERE session_id = ? AND role = 'user' "
                "ORDER BY id DESC LIMIT 1",
                (sid,),
            ).fetchone()
        if row is None:
            return ""
        return str(row["message_id"] or "")
    except Exception:  # et læsefejl må ikke blive til en tavs stilhed
        logger.warning("no_reply: kunne ikke slå nyeste brugerbesked op", exc_info=True)
        return ""


def _uafsluttet(session_id: str) -> str:
    """Er der noget uafsluttet i denne session? ``""`` = nej.

    Spec'en (2026-12-10, del B) kræver at ALLE fire betingelser holder, og den
    fjerde er «ingen uafsluttet opgave eller approval». Den var ikke målt: den
    første udgave tjekkede tekst, batch-størrelse og sporet, men ikke om nogen
    sad og ventede. Uden dette kunne turen tie mens Bjørn havde et
    godkendelseskort liggende — og stilhed dér er ikke en gestus, det er at
    efterlade ham.

    Læsefejl er fail-closed: kan vi ikke afgøre om noget er uafsluttet, svarer
    turen. Samme linje som `_nyeste_brugerbesked` vælger.
    """
    # 1) Ventende godkendelseskort i denne session. Kortet fjernes fra disken
    #    når det afgøres, så tilstedeværelse ER «venter på svar». `godkendelser_nu`
    #    læser disken, ikke processens kopi — de to processer deler kortene.
    try:
        from core.services.visible_runs import godkendelser_nu
        for _kort in (godkendelser_nu() or {}).values():
            if isinstance(_kort, dict) and str(_kort.get("session_id") or "") == session_id:
                return "ventende_approval"
    except Exception:
        logger.warning("no_reply: kunne ikke læse godkendelseskort", exc_info=True)
        return "ukendt_tilstand"

    # 2) Åbne side-opgaver i denne session. `list_open` er samme sandhed som
    #    promptens huskeliste læser, så de to kan ikke blive uenige om hvad
    #    «åben» betyder.
    try:
        from core.services.side_tasks import list_open
        for _rec in (list_open() or []):
            if isinstance(_rec, dict) and str(_rec.get("session_id") or "") == session_id:
                return "aaben_opgave"
    except Exception:
        logger.warning("no_reply: kunne ikke læse åbne opgaver", exc_info=True)
        return "ukendt_tilstand"

    return ""


def _exec_no_reply(args: dict[str, Any]) -> dict[str, Any]:
    reason = str(args.get("reason") or "").strip()
    if reason not in GYLDIGE_GRUNDE:
        return {
            "status": "error",
            "error": "ugyldig_grund",
            "message": (
                "reason skal være en af: " + ", ".join(sorted(GYLDIGE_GRUNDE))
                + ". Turen fortsætter som et normalt svar."
            ),
        }

    reaktion = str(args.get("reaction") or "").strip()
    if reaktion:
        from core.services.message_feedback import SUPPORTED_REACTIONS
        if reaktion not in SUPPORTED_REACTIONS:
            return {
                "status": "error",
                "error": "ugyldig_reaktion",
                "message": "reaction skal være ét understøttet emoji eller tom.",
            }

    session_id = str(args.get("_runtime_session_id") or "").strip()
    if not session_id:
        return {
            "status": "error",
            "error": "ingen_session",
            "message": "no_reply kræver en kørende synlig tur med en session.",
        }

    # Fjerde betingelse (spec 2026-12-10): intet uafsluttet mellem jer.
    _aaben = _uafsluttet(session_id)
    if _aaben:
        return {
            "status": "error",
            "error": _aaben,
            "message": (
                "Der er noget uafsluttet i denne session — et ventende "
                "godkendelseskort eller en åben opgave. Svar normalt i stedet "
                "for at tie." if _aaben != "ukendt_tilstand" else
                "Tilstanden kunne ikke afgøres. Svar normalt i stedet for at tie."
            ),
        }

    # Kun den synlige tur må vælge stilhed. En autonom kørsel har ingen bruger
    # der kan se sporet, så stilhed dér er per definition uden vidne.
    user_id = str(args.get("_runtime_user_id") or "").strip()

    from core.services.reply_decision import reaktion_er_tillaadt, spring_er_garanteret

    reaktioner_tillaadt = reaktion_er_tillaadt(user_id) if user_id else False
    besked_id = _nyeste_brugerbesked(session_id)

    registreret = False
    if reaktion and reaktioner_tillaadt and besked_id:
        try:
            from core.services.message_feedback import registrer_jarvis_reaktion
            reg = registrer_jarvis_reaktion(
                message_id=besked_id,
                session_id=session_id,
                scope_user_id=user_id,
                reaction=reaktion,
            )
            registreret = str((reg or {}).get("status") or "") == "ok"
            if not registreret:
                logger.warning(
                    "no_reply: reaktion ikke registreret (%s) — tier ikke uden spor",
                    str((reg or {}).get("error") or "ukendt fejl")[:200],
                )
        except Exception:
            logger.warning("no_reply: reaktion kunne ikke registreres", exc_info=True)

    if not spring_er_garanteret(
        reaktion, reaktioner_tillaadt=reaktioner_tillaadt, registreret=registreret,
    ):
        return {
            "status": "error",
            "error": "intet_spor",
            "message": (
                "Stilhed kræver et landede spor (en registreret reaktion). "
                "Der landede intet — svar i stedet for at tie."
            ),
        }

    return {
        "status": "ok",
        "kind": "no_reply",
        "tie": True,
        "reason": reason,
        "reaction": reaktion,
        "reaction_registered": registreret,
        "message_id": besked_id,
        "session_id": session_id,
        "instructions_to_jarvis": (
            "Turen slutter her. Skriv ingen tekst og kald intet mere — "
            "runtime lukker turen uden en assistent-boble."
        ),
    }


NO_REPLY_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "no_reply",
            "description": (
                "Afslut turen med stilhed — kun når der reelt ikke er noget at "
                "svare på. Brug den når beskeden kun kvitterer for noget du "
                "allerede har leveret ('modtaget', 'tak', 'noteret', en ren "
                "emoji), uden spørgsmål, opgave, beslutning eller ny "
                "information — og uden noget uafsluttet mellem jer.\n\n"
                "BRUG DEN IKKE når: beskeden indeholder et spørgsmål (også et "
                "der ligner en kvittering), bærer en opgave eller beslutning, "
                "indeholder ny information eller en vedhæftning, eller når du "
                "er i tvivl. I tvivl svarer du. I code mode betyder en åben "
                "opgave handling, ikke stilhed.\n\n"
                "Stilhed kræver et spor: angiv ét emoji i `reaction`, så "
                "brugeren kan se at du så beskeden. Er reaktioner slået fra "
                "for brugeren, afvises kaldet og du skal svare normalt i "
                "stedet — det er med vilje, ikke en fejl.\n\n"
                "Kaldet er terminalt: skriv ingen tekst ved siden af det, og "
                "kald intet efter det."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {
                        "type": "string",
                        "enum": sorted(GYLDIGE_GRUNDE),
                        "description": (
                            "Hvorfor turen tier: acknowledgement (ren "
                            "kvittering), already_answered (svaret er allerede "
                            "givet), nothing_to_add (intet nyt at tilføje)."
                        ),
                    },
                    "reaction": {
                        "type": "string",
                        "description": (
                            "Ét emoji fra det understøttede repertoire — sporet "
                            "der gør stilheden synlig. Tom betyder ingen "
                            "reaktion, og så afvises kaldet: stilhed uden spor "
                            "er ikke tilladt."
                        ),
                    },
                },
                "required": ["reason", "reaction"],
            },
        },
    },
]


NO_REPLY_TOOL_HANDLERS: dict[str, Any] = {
    "no_reply": _exec_no_reply,
}
