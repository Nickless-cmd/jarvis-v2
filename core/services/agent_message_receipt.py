"""En besked til et barn maa ikke fryse foraelderens tur — Fase 6.

`send_message_to_agent(auto_execute=True)` koerte barnet INLINE og gav
foraelderen hele svaret tilbage. Det faelder to kriterier paa én gang:
kvitteringen, og «foraelderen kan fortsaette mens et accepteret barn koerer».

MAALT 10/9-2026 over 929 aegte agent-koersler:

    median   6,0 s
    p90     36,8 s
    max    430,5 s   (7 minutter)
    over 60 s: 68 koersler

Det tal afgoer formen. En kvittering paa HVER besked ville vaere daarligere
for det almindelige tilfaelde — foraelderen skulle polle efter et
seks-sekunders job. Men halen er hvor det goer ondt: 68 gange stod turen
stille i over et minut.

Derfor: VENT KORT, KVITTÉR DEREFTER. Naar barnet svarer inden for
taalmodigheden, faar foraelderen svaret med det samme, som foer. Naar det ikke
goer, faar han en kvittering der siger hvordan han henter resultatet — og
barnet arbejder videre i stedet for at blive kasseret.

BARNET BAERER FORAELDERENS KONTEKST MED. En almindelig traad mister alle
ContextVars, og to af dem peger i den farlige retning: tomt vaerktoejs-scope
betyder «unbound legacy» (ser alt), og tabt autonomi fjerner sandkasse-kravet
for bash. `copy_context()` bevarer dem, og `uden_foraeldrens_godkendelse()`
rydder praecis det ene der ikke maa arves — samme regel som naar barnet koerer
inline (fase 5).
"""
from __future__ import annotations

import contextvars
import logging
import threading
from typing import Any

logger = logging.getLogger("uvicorn.error")

# Hvor laenge foraelderen venter foer han faar en kvittering i stedet for et
# svar. 20 s ligger mellem median (6 s) og p90 (37 s): det almindelige svar
# naar frem, halen bliver til en kvittering.
TAALMODIGHED_S = 20.0


def _completion_besked(agent_id: str, resultat: dict[str, Any],
                       vurdering: str = "") -> str:
    """Den tekst der leveres naar baggrundsbarnet lander."""
    status = str(resultat.get("status") or "completed")
    svar = ""
    for msg in reversed(resultat.get("messages") or []):
        if str(msg.get("direction") or "") == "agent->jarvis":
            kind = str(msg.get("kind") or "")
            if kind in ("result", "") and not svar:
                svar = str(msg.get("content") or "")[:300]
                break
    return (
        f"Baggrunds-agent {agent_id} er faerdig (status={status}). "
        + (f"{vurdering} " if vurdering else "")
        + f"Svar-uddrag: {svar[:200] if svar else '(tomt)'}... "
        f"Hent det fulde resultat med get_agent(agent_id='{agent_id}')."
    )


def _foraelder_session(agent_id: str) -> str:
    """Den samtale der startede barnet, fra barnets egen kontekst — eller ""."""
    try:
        import json
        from core.runtime.db_agent_runtime import get_agent_registry_entry
        agent = get_agent_registry_entry(agent_id) or {}
        ctx = agent.get("context_json") or agent.get("context") or {}
        if isinstance(ctx, str):
            ctx = json.loads(ctx or "{}")
        return str((ctx or {}).get("parent_session_id") or "").strip()
    except Exception:
        logger.debug("kunne ikke læse forælder-session for %s", agent_id, exc_info=True)
        return ""


def _book_completion_wakeup(agent_id: str, resultat: dict[str, Any],
                            vurdering: str = "") -> None:
    """LEVER baggrundsbarnets sene svar med det samme — uden 60-sekunders-gulvet.

    Kaldes fra baggrundstraadens finally-blok naar forælderen allerede har
    faaet en kvittering (forsent.is_set()). Uden dette er et sent-faerdigt
    baggrundsbarn tavst — forælderen skulle polle med get_agent.

    OMLAGT 17/9-2026 (Bjørn): «det burde være en baggrunds opgave fra start til
    slut». Foer bookede vi en `schedule_self_wakeup(delay_seconds=60)` — men
    `self_wakeup._MIN_DELAY_SECONDS` er 60, og `wakeup_dispatch` poller kun
    hvert minut. Svaret kunne derfor tidligst lande 1-2 minutter efter barnet
    var færdigt. Nu leverer vi direkte ad samme vej som wakeup-dispatcheren:
    er forælderen midt i en tur, lægges beskeden i sessionen straks (intet
    konkurrerende run); er forælderen fri, startes et autonomt run der kan
    handle paa den.
    """
    besked = _completion_besked(agent_id, resultat, vurdering)
    try:
        from core.services.wakeup_dispatcher import _active_turn_blocks
        from core.identity.owner_resolver import resolve_owner_app_session

        # Svaret går tilbage til den samtale der SENDTE barnet afsted. Før
        # spurgte vi `resolve_owner_app_session()`, og 17/9-2026 landede en
        # scouts svar i «auto-autonomous-20260917» mens Bjørn ventede i
        # desk-chatten — for ham så det ud som om Jarvis aldrig gik videre.
        # Barnet bærer sin herkomst (`parent_session_id`, Fase 5); ejerens
        # app-session er kun et faldback for et barn uden.
        session = _foraelder_session(agent_id)
        if not session:
            try:
                session = str(resolve_owner_app_session() or "")
            except Exception:
                session = ""

        if _active_turn_blocks(session):
            # Midt i en tur kan vi ikke starte et run, saa resultatet leveres
            # ind i sessionen. 2/10-2026: urgent=True er fjernet, og det er
            # IKKE en forsinkelse af resultatet — koeen flushes netop naar
            # Jarvis' tur er faerdig (`source == "visible-run"`), altsaa i det
            # oejeblik han er fri. Det er bedre timing end at skrive midt i
            # saetningen, og intet kan blive liggende: der er ogsaa et
            # fallback-flush for poster der bliver for gamle.
            from core.services.notification_bridge import (
                delivery_succeeded,
                send_session_notification,
            )
            svar = send_session_notification(
                besked,
                source="agent-completion",
                importance=("high" if str(resultat.get("status") or "").lower()
                            in {"ok", "completed", "success"} else "critical"),
                dedupe_key=f"agent-completion:{agent_id}",
            )
            if not delivery_succeeded(svar):
                logger.warning("completion-levering afvist for %s: %s", agent_id, svar)
            else:
                logger.info("completion leveret i aktiv tur for %s (%s)",
                            agent_id, svar.get("status"))
        else:
            # VÆKNINGEN GÅR GENNEM GATEWAYEN (11/11-2026, Bjørn: «der skal kun
            # være en vækker»). Kilden siger «barnet er færdigt»; indbakken
            # vurderer om der kan vækkes nu. Før startede vi runnet selv her —
            # det var ét af 11 steder med hver sin beslutning om det samme.
            #
            # `queued` og `deduped` er BEGGE afleveringer: dedup betyder at en
            # anden kilde allerede har bedt om samme sag, og posten venter.
            from core.services import agent_completion_inbox_adapter as _adapter
            from core.services.wake_gateway import anmod_om_vaekning

            # Scope afgøres af adapterens durable evidens (forælder-session →
            # ejerens silo); kalderens `session` sendes IKKE med, så en
            # app-session-faldback ikke kan give `binding_mismatch`.
            kv = anmod_om_vaekning(
                kilde="agent_completion",
                sag=f"agent:{agent_id}",
                tekst=besked,
                source_kind="agent_completion",
                source_id=agent_id,
                occurrence_id=_adapter.build_occurrence(agent_id),
                importance=("high" if str(resultat.get("status") or "").lower()
                            in {"ok", "completed", "success"} else "critical"),
            )
            if str(kv.get("status") or "") not in {"queued", "deduped"}:
                # En afvisning er en ægte fejl, ikke en stille no-op. Vi rejser
                # den så nødvejen nedenfor tager over — barnets svar må ikke
                # blive tavst fordi indbakken ikke kunne modtage det.
                raise RuntimeError(
                    f"wake_gateway afviste: {kv.get('grund') or 'ukendt'}"
                )
            logger.info("completion afleveret til indbakken for %s (%s)",
                        agent_id, kv.get("status"))
    except Exception:
        logger.warning("kunne ikke levere completion for %s", agent_id, exc_info=True)
        # Sidste udvej: en vækning er bedre end tavshed — ogsaa selv om den
        # tidligst lander efter et minut.
        try:
            from core.services.self_wakeup import schedule_self_wakeup
            schedule_self_wakeup(delay_seconds=60, prompt=besked,
                                 reason=f"agent-completion:{agent_id}")
        except Exception:
            logger.warning("fallback-wakeup fejlede ogsaa for %s", agent_id,
                           exc_info=True)


def send_med_kvittering(*, agent_id: str, content: str,
                        role: str = "user",
                        kind: str = "jarvis-message",
                        execution_mode: str = "solo-task",
                        taalmodighed_s: float = TAALMODIGHED_S) -> dict[str, Any]:
    """Send beskeden, vent kort, og giv enten svaret eller en kvittering."""
    from core.services.agent_runtime import send_message_to_agent

    # Beskeden landes og agenten saettes i koe UDEN at koere den. Det er den
    # del der skal vaere sket foer vi kvitterer: en kvittering paa noget der
    # ikke er accepteret ville vaere en loegn.
    try:
        send_message_to_agent(agent_id=agent_id, content=content, role=role,
                              kind=kind, auto_execute=False)
    except Exception as exc:
        return {"status": "error", "error": str(exc), "agent_id": agent_id}

    def _udfoer() -> dict[str, Any]:
        from core.services.agent_runtime import execute_agent_task
        return execute_agent_task(agent_id=agent_id, execution_mode=execution_mode) or {}

    return _koer_med_taalmodighed(agent_id, _udfoer, taalmodighed_s)


def _koer_med_taalmodighed(agent_id: str, udfoer, taalmodighed_s: float,
                           efterbehandling: Any = None) -> dict[str, Any]:
    """Kør barnet i en tråd med forælderens kontekst; svar eller kvittér.

    Fælles for `send_med_kvittering` og `spawn_med_kvittering`.

    LÅSEN (17/9-2026): uden den kunne barnet blive færdigt i øjeblikket mellem
    at forælderens ventetid udløb og at «for sent» blev sat. Så sprang
    `finally` vækningen over, forælderen fik en kvittering — og hørte aldrig
    at barnet var færdigt. Nu afgøres «nåede det frem?» og «skal der vækkes?»
    under samme lås, så præcis én af dem sker.
    """
    resultat: dict[str, Any] = {}
    laas = threading.Lock()
    tilstand = {"faerdig": False, "forsent": False}
    faerdig = threading.Event()
    kontekst = contextvars.copy_context()

    def _koer() -> None:
        from core.services.child_authority import uden_foraeldrens_godkendelse
        try:
            with uden_foraeldrens_godkendelse():
                resultat.update(udfoer() or {})
        except Exception as exc:
            # En traad der doer stille efterlader et barn der ser ud til at
            # arbejde for altid.
            logger.warning("barn %s: koerslen fejlede i baggrunden", agent_id,
                           exc_info=True)
            resultat.update({"status": "failed", "error": str(exc)})
            try:
                from core.services.child_failure_signal import note_child_ended
                note_child_ended(agent_id, status="failed",
                                 error="koerslen fejlede i baggrunden")
            except Exception:
                pass
        finally:
            with laas:
                tilstand["faerdig"] = True
                vaek = tilstand["forsent"]
            faerdig.set()
            if vaek:
                # Kun for et SENT svar: det inline-svar gennemgår kalderen selv.
                vurdering = ""
                if efterbehandling is not None:
                    try:
                        vurdering = str(efterbehandling(dict(resultat)) or "")
                    except Exception as exc:
                        logger.warning("barn %s: efterbehandling fejlede", agent_id,
                                       exc_info=True)
                        vurdering = (f"Efterbehandlingen af svaret fejlede ({exc}) — "
                                     "efterprøv resultatet selv.")
                _book_completion_wakeup(agent_id, resultat, vurdering)

    try:
        t = threading.Thread(target=lambda: kontekst.run(_koer),
                             name=f"agent-{str(agent_id)[:12]}", daemon=True)
        t.start()
    except Exception as exc:
        # Kunne vi ikke starte en traad, er det bedre at koere inline end at
        # tabe barnet helt.
        logger.warning("barn %s: kunne ikke starte baggrundstraad — koerer "
                       "inline", agent_id, exc_info=True)
        try:
            return dict(udfoer() or {})
        except Exception:
            return {"status": "error", "error": str(exc), "agent_id": agent_id}

    faerdig.wait(timeout=max(0.0, float(taalmodighed_s)))
    with laas:
        if tilstand["faerdig"]:
            return dict(resultat)
        tilstand["forsent"] = True
    return kvittering(agent_id, taalmodighed_s=taalmodighed_s)


def kvittering(agent_id: str, *, taalmodighed_s: float = TAALMODIGHED_S) -> dict[str, Any]:
    """Hvad der er ACCEPTERET — ikke hvad der blev svaret.

    Den siger ogsaa HVORDAN resultatet hentes. En kvittering der ikke goer
    det, forudsaetter at laeseren kender huset.
    """
    return {
        "status": "accepted",
        "agent_id": agent_id,
        "accepted": True,
        "ventede_sekunder": round(float(taalmodighed_s), 1),
        "hent_resultat": (
            f"Barnet arbejder videre og svarer ikke her. Hent resultatet med "
            f"get_agent(agent_id='{agent_id}') naar du er klar. Du kan roligt "
            "lave andet imens — det bliver ikke kasseret."
        ),
    }


def spawn_med_kvittering(*, taalmodighed_s: float = TAALMODIGHED_S,
                         efterbehandling: Any = None,
                         **spawn_kwargs) -> dict[str, Any]:
    """Spawn en agent, vent kort, returner enten resultat eller kvittering.

    Samme moenster som ``send_med_kvittering``, men for at SPAWNE nye agenter
    i stedet for at sende beskeder til eksisterende. Bruges af explore for at
    undgaa at blokere foraelderens tur paa langsomme research-agenter.

    Maalt 17/9-2026 over 201 explore-koersler:
        median  14,8 s
        p90     51,7 s
        max    430,5 s
        over 60 s: 15 koersler

    Med ``taalmodighed_s=60`` holder ~93% af koerslerne sig inline (186 af
    201); halen bliver asynkron med completion-signal.
    """
    from core.services.agent_runtime import spawn_agent_task, execute_agent_task

    spawn_kwargs["auto_execute"] = False
    try:
        spawn_result = spawn_agent_task(**spawn_kwargs)
    except Exception as exc:
        return {"status": "error", "error": str(exc)}

    agent_id = str(spawn_result.get("agent_id") or "")
    if not agent_id:
        return {"status": "error", "error": "spawn returnerede ingen agent_id",
                "spawn_result": spawn_result}

    def _udfoer() -> dict[str, Any]:
        return execute_agent_task(agent_id=agent_id) or {}

    svar = _koer_med_taalmodighed(agent_id, _udfoer, taalmodighed_s, efterbehandling)
    # Kalderen (explore) skal kunne se model og udbyder, også i en kvittering.
    for felt in ("provider", "model"):
        if felt not in svar and spawn_result.get(felt):
            svar[felt] = spawn_result[felt]
    return svar
