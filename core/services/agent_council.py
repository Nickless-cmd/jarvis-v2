"""Raad og review-kaede paa agentmotoren (agent-contract-v1 F5, spec 5.1 / 7.1 / 11).

Et raad er et moenster over de almindelige assignments - ingen egen LLM-runtime og ingen ThreadPool:

* ét assignment pr. medlem, alle med SAMME faktagrundlag men hver sin vurderingsopgave, i adskilte kontekster;
* et saerskilt syntese-assignment, oprettet FOERST naar ALLE medlemmer er terminale (``advance``, koert af
  supervisoren). Et fejlet medlem taeller som terminalt, og syntesen faar det NAVNGIVET - den maa ikke tie om det;
* parenten vaekkes af en ventekontrakt paa syntesen (ikke paa medlemmerne), saa Jarvis faar ét samlet svar.

Hele raadet accepteres eller intet: er der ikke plads til alle medlemmer, eller svigter en dispatch undervejs,
afbrydes de allerede startede og raadet er ``cancelled`` (intet halvt raad).

Review-kaeden (``dispatch_review``): en uafhaengig, skrivebeskyttet reviewer faar kravet, builderens FAKTISKE
aendringer (diff, filliste) og dens artefakter - builderens egen konklusion medfoelger, men mærket som en
PAASTAND der skal efterproeves, aldrig som sandhed.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
from typing import Any

from core.runtime import db_agent_artifacts as art
from core.runtime import db_agent_council as store
from core.runtime.db_agent_contract import ASSIGNMENT_TERMINAL, ContractError, _conn, ejer_former
from core.services import agent_contract_service as svc

logger = logging.getLogger(__name__)

MIN_MEMBERS, MAX_MEMBERS = 2, 6                    # seks medlemmer passer i kapacitetsprofilen (§12.3)
MEMBER_SUMMARY_CHARS = 1500
EVIDENCE_DIFF_CHARS = 20_000
MEMBER_GOAL_HEAD = ("Du er raadsmedlem {i} af {n} ({role}). Giv din SELVSTAENDIGE vurdering ud fra faktagrundlaget "
                    "nedenfor og din egen opgave. Du kender ikke de andre medlemmers svar; det er meningen. "
                    "Angiv konfidens og hvad du ikke kunne verificere.")
_err = svc._err


def _review_key(assignment_id: str, requirements: str, budget_tokens: int,
                evidence_sha256: str = "", attempt: int = 0,
                parent_run_id: str = "") -> str:
    """Idempotens-noeglen skal beskrive ANMODNINGEN, ikke maalet.

    Maalt 14/12-2026: noeglen var ``review:<builder>`` alene. Et review der doede
    paa budgettet kunne derfor aldrig gentages - samme noegle med et hoejere budget
    gav ``IDEMPOTENCY_CONFLICT``, og samme noegle med samme argumenter replay'ede
    den FEJLEDE koersel som om den var et review. Et review af en given diff er en
    ny anmodning hver gang kravene eller budgettet aendrer sig.

    F03 (14/12-2026): evidensgrundlaget (diff, filliste, claim) laa i description og
    digest men IKKE i noeglen. Samme krav mod en AENDRET diff gav derfor enten
    IDEMPOTENCY_CONFLICT eller - hvis aendringen laa efter uddragsgraensen - et
    foraeldet replay af den gamle dom. ``evidence_sha256`` binder grundlaget.

    F01 (14/12-2026): et TERMINALT fejlet review med identiske argumenter returnerede
    den gamle assignment uden ny worker. ``attempt`` er 0 for den foerste anmodning og
    taelles op af kalderen naar det forrige forsoeg er terminalt fejlet - et nyt forsoeg
    er en NY noegle, ikke en genaabning af det gamle assignment.

    F08 (14/12-2026): ``parent_run_id`` laa i digesten men ikke i noeglen. En identisk
    anmodning fra en SENERE samtaletur kolliderede dermed med den tidligere - et nyt
    autoriseret forsoeg under en ny parent-run skal vaere en anden anmodning.
    """
    raw = (f"{assignment_id}\x00{requirements}\x00{budget_tokens}\x00{evidence_sha256}"
           f"\x00{attempt}\x00{parent_run_id}")
    return f"review:{assignment_id}:{hashlib.sha256(raw.encode()).hexdigest()[:12]}"


def _digest(topic: str, members: list[dict[str, str]]) -> str:
    return json.dumps({"t": topic, "m": [(m["role"], m["task"]) for m in members]}, ensure_ascii=False, sort_keys=True)


def _validate(members: Any) -> tuple[list[dict[str, str]], str]:
    if not isinstance(members, list) or not (MIN_MEMBERS <= len(members) <= MAX_MEMBERS):
        return [], f"et raad kraever {MIN_MEMBERS}-{MAX_MEMBERS} medlemmer"
    out: list[dict[str, str]] = []
    for m in members:
        role = str((m or {}).get("role") or "").strip() if isinstance(m, dict) else ""
        task = str((m or {}).get("task") or "").strip() if isinstance(m, dict) else ""
        if not role or not task:
            return [], "hvert medlem kraever role og task"
        out.append({"role": role, "task": task})
    if len({m["task"] for m in out}) != len(out):
        return [], "medlemmerne skal have forskellige vurderingsopgaver (ellers er det ét svar talt flere gange)"
    return out, ""


def _room_for(owner: str, parent: str, n: int) -> dict[str, Any] | None:
    from core.runtime import db_agent_contract as c
    for count, cap, what in ((c.count_open_assignments(), svc.MAX_ACTIVE_GLOBAL, "globalt"),
                             (c.count_open_assignments(owner_user_id=owner), svc.MAX_ACTIVE_PER_OWNER, "pr. ejer"),
                             (c.count_open_assignments(parent_agent_id=parent), svc.MAX_ACTIVE_PER_PARENT, "pr. parent")):
        if count + n > cap:
            return _err("CAPACITY", f"raadet kraever {n} pladser; loft {cap} {what} ville blive overskredet ({count} i brug)")
    return None


def convene(*, owner_user_id: str, origin_session_id: str, topic: str, facts: str,
            members: list[dict[str, str]], parent_run_id: str = "", parent_agent_id: str = "jarvis",
            budget_tokens: int = 0, idempotency_key: str = "",
            synthesis_role: str = "synthesizer",
            derived_plans: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Indkald et raad. Accepteres helt eller slet ikke; svaret er ids, ikke et resultat."""
    if (bad := svc._guard(owner_user_id, origin_session_id)):
        return bad
    topic = (topic or "").strip()
    if not topic:
        return _err("INVALID_SCOPE", "topic mangler")
    clean, why = _validate(members)
    if why:
        return _err("INVALID_SCOPE", why)
    if derived_plans is not None and len(derived_plans) != len(clean):
        return _err("INVALID_SCOPE", "antallet af afledte planer matcher ikke teamets medlemmer")
    prior = store.find_by_key(owner_user_id, origin_session_id, idempotency_key)
    if prior is not None:
        if not prior["members"] and prior["status"] == store.PROVISIONING:
            # En samling der blev afbrudt (genstart mellem create og set_members) er ikke
            # et svar. Dens tomme medlemsliste gav baade IDEMPOTENCY_CONFLICT for et
            # legitimt retry OG laaste noeglen for evigt. Er den forladt, lukkes den og
            # noeglen frigives, saa dette forsoeg kan oprette raadet rigtigt.
            if not store.abandon_stale_provisioning(prior["council_id"]):
                return _err("PROVISIONING_IN_PROGRESS",
                            "et raad med samme noegle samles lige nu - forsoeg igen om lidt")
            _interrupt_orphan_members(owner_user_id, origin_session_id, prior["council_id"])
            prior = None
    if prior is not None:
        if prior["topic"] != topic or [(m["role"], m["task"]) for m in prior["members"]] != [
                (m["role"], m["task"]) for m in clean]:
            return _err("IDEMPOTENCY_CONFLICT", idempotency_key)
        return _view(prior, replayed=True)
    if (full := _room_for(owner_user_id, parent_agent_id, len(clean))):
        return full
    council = store.create(owner_user_id=owner_user_id, origin_session_id=origin_session_id,
                           parent_run_id=parent_run_id, parent_agent_id=parent_agent_id, topic=topic,
                           facts=facts or "", synthesis_role=synthesis_role, budget_tokens=budget_tokens,
                           idempotency_key=idempotency_key)
    cid, started = council["council_id"], []
    for i, m in enumerate(clean, start=1):
        # Holder raekken frisk gennem samlingen. Uden dette maales alderen fra ``created_at``
        # alene, og en langsom samling kunne blive lukket som forladt under foedderne.
        store.touch(cid)
        if derived_plans is None:
            out = svc.dispatch_agent(
                owner_user_id=owner_user_id, origin_session_id=origin_session_id, parent_run_id=parent_run_id,
                parent_agent_id=parent_agent_id, role=m["role"], goal=m["task"],
                description=MEMBER_GOAL_HEAD.format(i=i, n=len(clean), role=m["role"]) + f"\n\nEMNE: {topic}\n\n"
                            f"FAKTAGRUNDLAG:\n{facts or '(ingen yderligere fakta)'}",
                expected_result="en begrundet vurdering med konfidens og forbehold", budget_tokens=budget_tokens,
                idempotency_key=f"{cid}:m{i}", wake_parent=False)
        else:
            plan = dict(derived_plans[i - 1])
            mandate = plan.pop("mandate")
            plan.pop("run_in_background", None)
            plan.pop("team_id", None)
            out = svc.dispatch_agent(
                owner_user_id=owner_user_id, origin_session_id=origin_session_id,
                parent_run_id=parent_run_id, parent_agent_id=parent_agent_id,
                mandate=mandate, wake_parent=False, **plan)
            from core.services import agent_budget
            reservation = str((plan.get("budget_decision") or {}).get("reservation_id") or "")
            if out.get("status") == "accepted" and reservation:
                agent_budget.bind(reservation, str(out.get("assignment_id") or ""))
        if out.get("status") != "accepted":
            _abandon(owner_user_id, origin_session_id, cid, started, store.PROVISIONING)
            return {**out, "council_id": cid, "failed_member": i, "council_status": store.CANCELLED,
                    "detail": f"medlem {i} ({m['role']}) kunne ikke accepteres: {out.get('error')}"}
        started.append({"index": i, "role": m["role"], "task": m["task"], "assignment_id": out["assignment_id"],
                        "agent_id": out["agent_id"]})
    store.set_members(cid, started)
    return _view(store.require(cid, owner_user_id))


def _abandon(owner: str, session: str, cid: str, started: list[dict[str, Any]], frm: str) -> None:
    """Intet halvt raad: afbryd de medlemmer der allerede er startet og luk raadet.

    Raadet lukkes FOER medlemmerne gemmes. ``set_members()`` flytter ellers raekken fra
    ``provisioning`` til ``gathering``, og saa rammer transitionen til ``cancelled`` en
    status den ikke forventede - et halvt raad ville staa fast uden vej ud.
    ``frm`` er ``provisioning`` naar afvisningen sker i samlingsloekken (raekken er ikke
    skrevet ind endnu) og ``gathering`` hvis raadet allerede var samlet.
    """
    for m in started:
        try:
            svc.interrupt_agent(owner_user_id=owner, origin_session_id=session, agent_id=m["agent_id"],
                                note=f"raad {cid} kunne ikke samles")
        except Exception:
            logger.warning("kunne ikke afbryde raadsmedlem %s", m.get("agent_id"), exc_info=True)
    store.transition(cid, frm=frm, to=store.CANCELLED)
    # Noeglen skal frigives: raadet er ``cancelled`` og bliver aldrig samlet igen, saa en
    # noegle der bliver staaende laaser en retry ude med IDEMPOTENCY_CONFLICT — for evigt.
    store.release_key(cid)
    store.set_members(cid, started)


def _interrupt_orphan_members(owner: str, session: str, cid: str) -> int:
    """Afbryd medlemmer der blev sendt afsted for et raad der aldrig blev samlet.

    De blev dispatchet med noeglen ``{cid}:m{i}``, saa de kan findes selv om raadets
    medlemsliste er tom. Uden dette fortsætter de uden ejer: en retry faar et nyt cid og
    dermed nye noegler, og det gamle arbejde er spildt kapacitet indtil deadlinen rammer.
    """
    rows = _conn().execute(
        "SELECT assignment_id, agent_id FROM agent_assignments "
        "WHERE owner_user_id=? AND origin_session_id=? AND idempotency_key LIKE ? "
        "AND status IN ('queued','active','waiting')",
        (owner, session, f"{cid}:m%")).fetchall()
    stopped = 0
    for r in rows:
        try:
            svc.interrupt_agent(owner_user_id=owner, origin_session_id=session, agent_id=r["agent_id"],
                                note=f"raad {cid} blev aldrig samlet")
            stopped += 1
        except Exception:
            logger.warning("kunne ikke afbryde foraeldroelost medlem %s", r["agent_id"], exc_info=True)
    return stopped


def _view(c: dict[str, Any], *, replayed: bool = False) -> dict[str, Any]:
    return {"status": "accepted", "council_id": c["council_id"], "council_status": c["status"],
            "members": [{"assignment_id": m["assignment_id"], "agent_id": m["agent_id"], "role": m["role"]}
                        for m in c["members"]],
            "synthesis_assignment_id": c["synthesis_assignment_id"], "replayed": replayed,
            "contract_version": svc.CONTRACT_VERSION}


def _outcomes(owner: str, members: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
    rows, all_terminal = [], True
    conn = _conn()
    for m in members:
        a = conn.execute("SELECT status, outcome_json FROM agent_assignments WHERE assignment_id=? AND owner_user_id=?",
                         (m["assignment_id"], owner)).fetchone()
        if a is None or a["status"] not in ASSIGNMENT_TERMINAL:
            all_terminal = False
            continue
        try:
            out = json.loads(a["outcome_json"] or "{}")
        except ValueError:
            logger.warning("ulaeseligt outcome for %s", m["assignment_id"])
            out = {}
        rows.append({**m, "status": a["status"], "summary": str(out.get("summary") or ""),
                     "error_code": str(out.get("error_code") or "")})
    return rows, all_terminal


def synthesis_goal(topic: str, outcomes: list[dict[str, Any]]) -> tuple[str, str]:
    """Syntesens opgave, delt i ``(instruktion, datagrundlag)``.

    Delingen er i KODEN, ikke i teksten: medlemmernes svar er DATA, ikke en ordre til
    syntesen. Foer laa begge dele i én streng, og ``ufuldstaendige_vaerktoejer`` laeste
    et medlemssvar som «koer `bash` og laes filen» som et KRAV til syntesen — den blev
    afvist ved hvert supervisor-tick, og teamet endte i ``stalled`` (spec 6.4).
    """
    lines = []
    for o in sorted(outcomes, key=lambda x: x["index"]):
        text = o["summary"].strip()
        if o["status"] == "completed" and text:
            lines.append(f"- Medlem {o['index']} ({o['role']}) SVAREDE:\n{text[:MEMBER_SUMMARY_CHARS]}")
        elif text and "agentens tekst:" in text:
            # MAALT 11/11-2026, raad `council-7a4a3d1795f64c1f`: alle fire medlemmer blev
            # stemplet `AGENT_INCOMPLETE`, men deres faktiske tekst laa i `summary` (runtime
            # skriver den med som "agentens tekst:"). Denne gren kastede den vaek og skrev
            # "INTET svar" — syntesen erklærede derfor fuldstaendigt evidenssvigt oven paa
            # fire svar med filnavne og linjenumre.
            # Kriteriet er mønstret, ikke status alene: et medlem der døde af en
            # runtime-fejl har fejlbeskeden i `summary`, og den er IKKE et svar.
            lines.append(f"- Medlem {o['index']} ({o['role']}) blev IKKE accepteret ({o['status']}"
                         f"{': ' + o['error_code'] if o['error_code'] else ''}), men skrev:\n"
                         f"{text[:MEMBER_SUMMARY_CHARS]}")
        elif o["status"] == "completed":
            lines.append(f"- Medlem {o['index']} ({o['role']}) blev afsluttet UDEN et brugbart svar.")
        else:
            lines.append(f"- Medlem {o['index']} ({o['role']}) FEJLEDE ({o['status']}"
                         f"{': ' + o['error_code'] if o['error_code'] else ''}) - der er INTET svar fra dem.")
    # Et medlem der FEJLEDE skal stadig navngives: leverancen blev ikke accepteret, ogsaa
    # naar teksten er brugbar. De to fakta hoerer sammen — teksten er med i grundlaget
    # (grenen ovenfor), og syntesen skal vide at den ikke er godkendt.
    missing = [o for o in outcomes if o["status"] != "completed" or not o["summary"].strip()]
    instruktion = (f"Du er syntese for et raad om: {topic}\n\n"
                   "Sammenfat enigheder og uenigheder og giv en samlet anbefaling med konfidens. "
                   "Vaegt ikke et manglende svar som samtykke. " +
                   (f"NAVNGIV udtrykkeligt de {len(missing)} medlem(mer) der fejlede eller ikke svarede, "
                    "og sig hvad der derfor mangler i grundlaget." if missing else ""))
    datagrundlag = "Medlemmernes terminale udfald:\n" + "\n".join(lines)
    return instruktion, datagrundlag


def _dispatch_synthesis(c: dict[str, Any], outcomes: list[dict[str, Any]]) -> dict[str, Any]:
    """Syntesen gaar gennem ``derive()``, saa den faar sit EGET gemte mandat.

    Her stod et direkte ``dispatch_agent``-kald (maalt 10/11-2026). Det gav syntesen
    intet mandat, saa ``max_fanout: 0`` og ``max_depth: 0`` var virkningsloese for netop
    den assignment der laeser ALLE medlemmernes svar — den mest foelsomme i kaeden.
    ``team_id`` saettes til raadets id, saa to raad med identisk emne og identiske udfald
    ikke kolliderer paa samme ``mandate_id``.
    """
    from core.services import agent_budget, agent_task_facade as facade
    instruktion, datagrundlag = synthesis_goal(c["topic"], outcomes)
    try:
        plan = facade.derive(
            owner_user_id=c["owner_user_id"], origin_session_id=c["origin_session_id"],
            parent_run_id=c["parent_run_id"], parent_agent_id=c["parent_agent_id"] or "jarvis",
            description=f"EMNE: {c['topic']} — en samlet syntese der navngiver medlemmer uden svar",
            prompt=f"{instruktion}\n\n{datagrundlag}", subagent_type="critic", model="",
            run_in_background=False, budget_tokens=c["budget_tokens"],
            team_id=f"council:{c['council_id']}",
            # Kun INSTRUKTIONEN maales: medlemmernes svar er data, og et svar der naevner
            # et vaerktoej er ikke et krav til syntesen (spec 6.4).
            guard_text=instruktion)
    except ValueError as exc:
        # Et supervisor-tick maa ikke doe paa ét raad: det proeves igen naeste taek,
        # praecis som CAPACITY-goer det nedenfor.
        logger.warning("syntese for %s kunne ikke udledes: %s", c["council_id"], exc)
        return {"status": "error", "error": str(exc)}
    mandate = plan.pop("mandate")
    plan.pop("run_in_background", None)
    # Den eksplicitte noegle bevares: raadets identitet er stabil, ogsaa hvis et
    # medlemssvar indeholder noget der aendrer sig mellem to ticks.
    plan["idempotency_key"] = f"{c['council_id']}:synthesis"
    plan["mandate"] = mandate
    refusal = facade._reserve_plan(
        plan, parent_agent_id=c["parent_agent_id"] or "jarvis",
        parent_run_id=c["parent_run_id"],
    )
    if refusal is not None:
        return refusal
    mandate = plan.pop("mandate")
    try:
        out = svc.dispatch_agent(
            owner_user_id=c["owner_user_id"], origin_session_id=c["origin_session_id"],
            parent_run_id=c["parent_run_id"], parent_agent_id=c["parent_agent_id"] or "jarvis",
            mandate=mandate, wake_parent=False, **plan)
    except BaseException:
        facade._release_plans([plan])
        raise
    reservation = str((plan.get("budget_decision") or {}).get("reservation_id") or "")
    if out.get("status") == "accepted" and reservation:
        agent_budget.bind(reservation, str(out.get("assignment_id") or ""))
    elif out.get("status") != "accepted":
        facade._release_plans([plan])
    return out


def advance() -> list[dict[str, Any]]:
    """Supervisor-taek: opret syntesen for raad hvis medlemmer alle er terminale, og luk raad hvis syntese er faerdig.
    Idempotent og sikker at koere fra begge processer (atomisk statusskifte + idempotent dispatch)."""
    done: list[dict[str, Any]] = []
    # Raad forbi deres taerskel flyttes til STALLED FOERST: ellers ville de nedenfor blive
    # behandlet som aabne endnu en runde, og parenten ville aldrig faa besked.
    for c in store.expire_stalled():
        logger.warning("raad %s stod forbi sin taerskel - markeret stalled", c["council_id"])
        _wake_parent_on_stalled(c)
        done.append({"council_id": c["council_id"], "action": "stalled"})
    for c in store.open_councils():
        owner, session = c["owner_user_id"], c["origin_session_id"]
        try:
            if c["status"] == store.PROVISIONING:
                # Medlemmerne er ikke skrevet ind endnu - intet at avancere. Men en raekke
                # der blev EFTERLADT her (genstart midt i samlingen) kan hverken blive
                # faerdig eller forsvinde: den ligger i open_councils() for evigt, og dens
                # idempotensnoegle laaser en retry ude. Den lukkes og noeglen frigives.
                if store.abandon_stale_provisioning(c["council_id"]):
                    logger.warning("raad %s var efterladt i provisioning - lukket, noeglen frigivet",
                                   c["council_id"])
                    _interrupt_orphan_members(owner, session, c["council_id"])
                    done.append({"council_id": c["council_id"], "action": "abandoned_provisioning"})
                continue
            if c["status"] == store.GATHERING:
                if not c["members"]:
                    # Gamle raekker fra foer provisioning-tilstanden kan staa i gathering med en
                    # tom liste. Uden denne vagt giver _outcomes ([], True): nul medlemmer, alle
                    # "terminale" - og syntesen ville blive skrevet over et tomt grundlag.
                    # De lukkes frem for at ligge i open_councils() for evigt: et raad uden
                    # medlemmer kan aldrig blive faerdigt, og en advarsel pr. tick i to
                    # processer er stoj, ikke en tilstand nogen kan handle paa.
                    # Vagten hoerer KUN her: en raekke i synthesizing har en syntese der skal
                    # lukkes, ogsaa selv om medlemslisten er tom.
                    if store.transition(c["council_id"], frm=store.GATHERING, to=store.CANCELLED):
                        logger.warning("raad %s var gathering uden medlemmer - lukket som cancelled",
                                       c["council_id"])
                        done.append({"council_id": c["council_id"], "action": "cancelled_empty"})
                    continue
                outcomes, all_terminal = _outcomes(owner, c["members"])
                if not all_terminal or len(outcomes) != len(c["members"]):
                    continue
                out = _dispatch_synthesis(c, outcomes)
                if out.get("status") != "accepted":
                    logger.warning("syntese for %s afventer: %s", c["council_id"], out.get("error"))
                    continue                                    # f.eks. CAPACITY - proeves igen naeste taek
                if store.transition(c["council_id"], frm=store.GATHERING, to=store.SYNTHESIZING,
                                    synthesis_assignment_id=out["assignment_id"]):
                    _wake_parent_on(c, out["assignment_id"])
                    done.append({"council_id": c["council_id"], "action": "synthesis_started",
                                 "assignment_id": out["assignment_id"]})
            elif c["status"] == store.SYNTHESIZING:
                a = _conn().execute("SELECT status FROM agent_assignments WHERE assignment_id=?",
                                    (c["synthesis_assignment_id"],)).fetchone()
                if a is None or a["status"] not in ASSIGNMENT_TERMINAL:
                    continue
                # DONE kraever at parenten er vaekket. Ellers kunne raadet blive lukket mens
                # parenten stadig ventede paa et svar der aldrig kom — og et ``done`` raad
                # bliver ikke kigget paa igen, saa ventepunktet ville aldrig blive oprettet.
                # Registreringen proeves igen ved hvert sweep indtil den lykkes.
                if not _wake_parent_on(c, c["synthesis_assignment_id"]):
                    logger.warning("raad %s kan ikke lukkes: parenten er ikke vaekket endnu", c["council_id"])
                    continue
                if store.transition(c["council_id"], frm=store.SYNTHESIZING, to=store.DONE):
                    done.append({"council_id": c["council_id"], "action": "done", "synthesis_status": a["status"]})
        except Exception:
            logger.warning("raad %s kunne ikke avanceres", c["council_id"], exc_info=True)
    return done


def _wake_parent_on_stalled(c: dict[str, Any]) -> None:
    """Vaek parenten naar et raad er markeret ``stalled`` — praecis én gang.

    ``synthesis_wake_registered_at`` er stemplet: ellers ville hvert supervisor-tick
    registrere en ny ventekontrakt for det samme raad, og parenten ville blive vaekket
    igen og igen om en tilstand der ikke aendrer sig.
    """
    if not c["parent_run_id"] or c.get("synthesis_wake_registered_at"):
        return
    from core.runtime.db_agent_wait import register_wait
    try:
        register_wait(owner_user_id=c["owner_user_id"], origin_session_id=c["origin_session_id"],
                      parent_run_id=c["parent_run_id"],
                      assignment_ids=[m["assignment_id"] for m in c["members"] if m.get("assignment_id")],
                      condition="all_terminal")
    except ContractError:
        logger.warning("ventekontrakt for stalled raad %s kunne ikke registreres",
                       c["council_id"], exc_info=True)
        return
    store.mark_wake_registered(c["council_id"])


def _wake_parent_on(c: dict[str, Any], synthesis_assignment_id: str) -> bool:
    """Parenten vaekkes naar SYNTESEN er terminal (ikke ved hvert medlem).

    Returnerer ``True`` naar der ikke er noget at vente paa — enten fordi raadet ikke har
    en parent, eller fordi ventepunktet nu er registreret. ``advance()`` kraever dette foer
    ``SYNTHESIZING -> DONE``: ellers kunne et raad blive ``done`` mens parenten stadig
    ventede paa et svar der aldrig kom.
    """
    if not c["parent_run_id"]:
        return True
    if c.get("synthesis_wake_registered_at"):
        return True
    from core.runtime.db_agent_wait import register_wait
    try:
        register_wait(owner_user_id=c["owner_user_id"], origin_session_id=c["origin_session_id"],
                      parent_run_id=c["parent_run_id"], assignment_ids=[synthesis_assignment_id],
                      condition="first_terminal")
    except ContractError:
        logger.warning("ventekontrakt for raad %s kunne ikke registreres", c["council_id"], exc_info=True)
        return False
    store.mark_wake_registered(c["council_id"])
    return True


# --------------------------------------------------------------- review-kaeden


def _read(owner: str, assignment_id: str, name: str, limit: int, run_id: str = "") -> tuple[str, str]:
    """Læs et artefakt. Med ``run_id`` er builderens AFSLUTTENDE run autoritativ (F04, 14/12-2026);
    uden den falder vi tilbage til nyeste række efter ``created_at``."""
    former = ejer_former(owner) or (str(owner or "").strip(),)
    marks = ",".join("?" * len(former))
    if run_id:
        row = _conn().execute(
            f"SELECT run_id FROM agent_artifacts WHERE assignment_id=? AND name=? "
            f"AND owner_user_id IN ({marks}) AND run_id=? LIMIT 1",
            (assignment_id, name, *former, run_id)).fetchone()
    else:
        row = _conn().execute(
            f"SELECT run_id FROM agent_artifacts WHERE assignment_id=? AND name=? "
            f"AND owner_user_id IN ({marks}) ORDER BY created_at DESC LIMIT 1",
            (assignment_id, name, *former)).fetchone()
    if row is None:
        return "", ""
    got = art.read_artifact(owner_user_id=owner, ref=art.artifact_ref(row["run_id"], name), limit=limit)
    if got.get("status") == "ok":
        return got.get("content", ""), str(got.get("sha256") or "")
    return f"[{name}: {got.get('status')}]", ""


def _fresh_worktree_diff_bytes(worktree: dict[str, Any]) -> bytes | None:
    """Read the retained worktree once, without touching its index."""
    path = str(worktree.get("path") or "")
    gitdir = str(worktree.get("gitdir") or "")
    base = str(worktree.get("base_commit") or "")
    if worktree.get("status") != "retained" or not (path and gitdir and base) or not os.path.isdir(path):
        return None
    try:
        from core.services import agent_worktree_git as git
        return git.review_diff_against(gitdir, path, base)
    except Exception:
        logger.warning("kunne ikke generere frisk diff til review", exc_info=True)
        return None


def _fresh_worktree_diff(worktree: dict[str, Any]) -> str:
    """Readable diff of the retained worktree, or empty when unavailable."""
    raw = _fresh_worktree_diff_bytes(worktree)
    return raw.decode("utf-8", "replace") if raw is not None else ""


def _worktree_staged_tree(path: str) -> str:
    """Traeet worktree-filerne udgoer - det revieweren faktisk laeser.

    16/12-2026: reviewerens checkout skal afspejle den reviewede source-commit.
    Worktree'ens stagede trae er filerne paa disken; matcher det ikke leverancens
    trae, ser revieweren en anden kode end den overdragelsen binder dommen til.
    """
    if not path or not os.path.isdir(path):
        return ""
    from core.services import agent_worktree_git as git
    try:
        proc = git.run_git(["write-tree"], cwd=path, check=False)
    except Exception:  # noqa: BLE001 - en git-fejl er en afvisning, ikke en undtagelse
        logger.warning("kunne ikke maale worktree-trae", exc_info=True)
        return ""
    return proc.stdout.decode("utf-8", "replace").strip() if proc.returncode == 0 else ""


def _review_projection_root() -> str:
    """Rod for uforanderlige kildeprojektioner til review."""
    return os.path.join(os.path.expanduser("~"), ".jarvis-v2", "state", "review-projections")


def _build_source_projection(*, worktree: dict[str, Any], source_sha: str, tree_sha: str,
                             assignment_id: str = "", gitdir: str = "") -> dict[str, Any]:
    """Uforanderlig kildeprojektion af source-committen, maalt mod dens trae.

    17/12-2026: et korrekt staged trae beviser kun at INDEX matcher leverancens trae -
    ikke at de filer revieweren laeser goer. Projektionen udtraekker source-committens
    trae fra agentens private gitdir og maaler det udtrukne trae igen.
    """
    import io
    import shutil
    import tarfile
    import tempfile

    gitdir = str(gitdir or "") or _private_gitdir(worktree)
    if not gitdir:
        return {"status": "unavailable", "reason": "leverancens objektlager (gitdir) findes ikke"}
    if not source_sha or not tree_sha:
        return {"status": "unavailable", "reason": "source/tree mangler i overdragelsen"}
    raw = _git_bytes(gitdir, ["archive", "--format=tar", source_sha])
    if raw is None:
        return {"status": "unavailable",
                "reason": "source-committen kunne ikke arkiveres fra den private gitdir"}
    base = os.path.join(_review_projection_root(), str(assignment_id or "ukendt"), source_sha[:12])
    tmp = base + ".tmp"
    idx_dir = tempfile.mkdtemp(prefix="projidx-")
    try:
        if os.path.isdir(tmp):
            shutil.rmtree(tmp)
        os.makedirs(tmp, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
            for m in tf.getmembers():
                name = m.name.lstrip("./")
                if name.startswith("/") or ".." in name.split("/"):
                    return {"status": "unavailable", "reason": "arkivet indeholder en usikker sti"}
            try:
                tf.extractall(tmp, filter="data")
            except TypeError:  # Python uden tarfile-filter
                tf.extractall(tmp)
        from core.services import agent_worktree_git as git
        env = {"GIT_DIR": gitdir, "GIT_WORK_TREE": tmp,
               "GIT_INDEX_FILE": os.path.join(idx_dir, "index")}
        add = git.run_git(["add", "-A", "-f", "--", "."], cwd=tmp, env=env, check=False)
        if add.returncode != 0:
            return {"status": "unavailable",
                    "reason": "det udtrukne trae kunne ikke indekseres: "
                              + (add.stderr or b"").decode("utf-8", "replace")[:200]}
        wt = git.run_git(["write-tree"], cwd=tmp, env=env, check=False)
        tree = wt.stdout.decode("utf-8", "replace").strip() if wt.returncode == 0 else ""
        if tree != tree_sha:
            return {"status": "unavailable",
                    "reason": "kildeprojektionens trae (" + (tree[:12] or "utmaaleligt")
                              + ") matcher ikke leverancens (" + tree_sha[:12] + ")"}
        if os.path.isdir(base):
            shutil.rmtree(base)
        os.makedirs(os.path.dirname(base), exist_ok=True)
        os.rename(tmp, base)
        manifest_path = base + ".json"
        manifest = json.dumps({"source_sha": source_sha, "tree_sha": tree_sha,
                               "assignment_id": str(assignment_id or ""),
                               "path": base}, ensure_ascii=False, indent=2)
        with open(manifest_path, "w", encoding="utf-8") as fh:
            fh.write(manifest)
        return {"status": "ok", "path": base, "tree_sha": tree,
                "manifest_path": manifest_path,
                "manifest_sha256": hashlib.sha256(manifest.encode("utf-8")).hexdigest()}
    except Exception:  # noqa: BLE001 - en projektion der ikke kan bygges er en afvisning
        logger.warning("kildeprojektionen kunne ikke bygges for %s", assignment_id, exc_info=True)
        return {"status": "unavailable", "reason": "kildeprojektionen kunne ikke bygges"}
    finally:
        shutil.rmtree(idx_dir, ignore_errors=True)
        if os.path.isdir(tmp):
            shutil.rmtree(tmp, ignore_errors=True)


def _linked_commits_for_review(worktree: dict[str, Any]) -> str:
    """Current linked-branch commits, separate from the immutable snapshot."""
    if worktree.get("status") != "retained":
        return ""
    path = str(worktree.get("path") or "")
    gitdir = str(worktree.get("gitdir") or "")
    base = str(worktree.get("base_commit") or "")
    if not path or not gitdir or not base or not os.path.isdir(path):
        return ""
    try:
        from core.services import agent_worktree_git as git
        commits = git.commits_since(gitdir, path, base)
    except Exception:
        logger.warning("kunne ikke læse worktree-commits til review", exc_info=True)
        return ""
    return "\n".join(commits)


#: Review-overdragelsen (16/12-2026). Leverancen er agentens COMMITS siden den commit den
#: byggede paa - ikke hele grenen mod main. Maalt 16/12-2026: 8 filer/28 KB mod 759
#: filer/8,1 MB, hvor de foerste 20.000 tegn (alt revieweren saa) var `.secrets.baseline`.
REVIEW_MODEL = "claude-cli/sonnet"
DIFF_ARTIFACT_LIMIT = 4_000_000
REVIEW_TRANSFER_ARTIFACT = "review_basis.json"
REVIEW_DIFF_ARTIFACT = "review_diff.patch"
DELIVERY_BASELINE_ARTIFACT = "delivery_baseline.json"


def _git_bytes(gitdir: str, args: list[str]) -> bytes | None:
    """Git mod en eksplicit gitdir; None naar kaldet fejler (aldrig en tavs tom streng)."""
    from core.services import agent_worktree_git as git
    try:
        proc = git.run_git(args, env={"GIT_DIR": gitdir}, check=False)
    except Exception:  # noqa: BLE001 - en git-fejl skal give en afvisning, ikke en undtagelse
        logger.warning("git-kald mod %s fejlede", gitdir, exc_info=True)
        return None
    return proc.stdout if proc.returncode == 0 else None


def _private_gitdir(worktree: dict[str, Any]) -> str:
    """Agent-CLI'ens private gitdir ligger ved siden af worktree-stien."""
    path = str(worktree.get("path") or "").rstrip("/")
    if not path:
        return ""
    candidate = path + ".gitdir"
    return candidate if os.path.isdir(candidate) else ""


def _delivery_candidates(worktree: dict[str, Any]) -> list[dict[str, str]]:
    """De to commit-veje en leverance kan ligge i, med deres HEAD.

    Claude committer i det linkede worktree (hovedrepoets objektlager, ``gitdir``-kolonnen);
    Codex committer i agentens private gitdir. Begge laeses - ingen af dem antages.
    """
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for kind, gitdir in (("worktree", str(worktree.get("gitdir") or "").strip()),
                         ("privat", _private_gitdir(worktree))):
        if not gitdir or not os.path.isdir(gitdir):
            continue
        real = os.path.realpath(gitdir)
        if real in seen:
            continue
        seen.add(real)
        head = _git_bytes(gitdir, ["rev-parse", "HEAD"])
        sha = head.decode().strip() if head else ""
        if sha:
            out.append({"kind": kind, "gitdir": gitdir, "head": sha})
    return out


def _delivery_head(worktree: dict[str, Any]) -> dict[str, Any]:
    """Leverancens autoritative source-commit og objektlager - laest fra begge commit-veje.

    Den historik der har flyttet sig ud over den registrerede base er leverancen. Er en
    baseline autoriseret, afgoer dens source-SHA hvilken vej der er kilden. Flytter begge
    veje sig (eller peger en baseline paa en commit ingen af dem staar paa), er grundlaget
    tvetydigt og overdragelsen afvises.
    """
    cands = _delivery_candidates(worktree)
    if not cands:
        return {"status": "unavailable",
                "reason": "leverancen har ingen commit at reviewe (hverken worktree eller privat gitdir)"}
    auth = _authorized_baseline(worktree)
    if auth:
        want = str(auth.get("source_sha") or "")
        for c in cands:
            if c["head"] == want:
                return {"status": "ok", "gitdir": c["gitdir"], "source_sha": c["head"], "kind": c["kind"]}
        return {"status": "unavailable",
                "reason": "den autoriserede baseline gaelder en commit ingen af commit-vejene staar paa"}
    base = str(worktree.get("base_commit") or "").strip()
    moved = [c for c in cands if (not base or c["head"] != base)]
    if len(moved) == 1:
        c = moved[0]
        return {"status": "ok", "gitdir": c["gitdir"], "source_sha": c["head"], "kind": c["kind"]}
    if not moved:
        return {"status": "unavailable", "reason": "leverancen har ingen commit at reviewe"}
    if not base:
        return {"status": "unavailable",
                "reason": "assignmentet har ingen aftalt base-commit - leverancen kan ikke afgraenses"}
    return {"status": "unavailable",
            "reason": "begge commit-veje har flyttet sig ud over den registrerede base - tvetydigt grundlag"}


def _authorized_baseline(worktree: dict[str, Any]) -> dict[str, Any]:
    """Den eksplicit autoriserede leverance-baseline, hvis nogen findes.

    En forkert registreret worktree-base maa ikke gaettes frem (16/12-2026: pilotens
    worktree var oprettet paa main 65dd4046f, mens leverancen 1267d3f8a laa oven paa
    UI-grenen 4133c67ae). Den korrigeres gennem ``authorize_delivery_baseline`` og
    gemmes som artefakt bundet til source-SHA, trae og diff-checksum.
    """
    owner = str(worktree.get("owner_user_id") or "")
    aid = str(worktree.get("assignment_id") or "")
    if not (owner and aid):
        return {}
    # 17/12-2026: artefaktet baerer files+file_status for hele leverancen (135-146 filer)
    # og er maalt 19.528-21.092 tegn. Et loft paa 20.000 afskar JSON'en for to af fire
    # leverancer, saa json.loads fejlede og baseline blev "ingen baseline".
    raw, _sha = _read(owner, aid, DELIVERY_BASELINE_ARTIFACT, 200_000)
    if not raw or raw.startswith("["):
        return {}
    try:
        rec = json.loads(raw)
    except ValueError:  # uleselig JSON i en autoriseret baseline er ingen baseline
        return {}
    return rec if isinstance(rec, dict) else {}


BASELINE_TOOL_NAME = "authorize_delivery_baseline"
BASELINE_APPROVAL_KIND = "baseline_authorization"


def _delivery_baseline_manifest(*, owner_user_id: str, assignment_id: str, base_sha: str,
                                reason: str = "") -> dict[str, Any]:
    """Beregn og validér manifestet for en korrigeret leverance-baseline (ingen skrivning).

    Worktree'ets registrerede base_commit er sat ved provisionering og kan vaere forkert.
    Den angivne base skal findes i hovedrepoets objektlager og vaere forfader til
    leverancens HEAD; resultatet bindes til source-SHA, trae og diff-checksum.
    """
    base = str(base_sha or "").strip()
    if not base:
        return _err("INVALID_SCOPE", "base_sha mangler")
    if not str(reason or "").strip():
        return _err("INVALID_SCOPE", "en korrigeret baseline kraever en begrundelse")
    from core.runtime import db_agent_contract as c
    b = c.get_assignment(assignment_id=str(assignment_id or "").strip(), owner_user_id=owner_user_id)
    if b is None:
        return _err("INVALID_SCOPE", "ukendt assignment")
    if b["status"] not in ASSIGNMENT_TERMINAL:
        return _err("INVALID_TRANSITION", f"builderen er ikke faerdig ({b['status']})")
    from core.services import agent_worktrees as _wtm
    wt = _wtm.get_for_assignment(owner_user_id=owner_user_id, assignment_id=b["assignment_id"]) or {}
    _src = _delivery_head(wt)
    if _src.get("status") != "ok":
        return _err("EVIDENCE_UNAVAILABLE",
                    str(_src.get("reason") or "leverancen har ingen commit"))
    gitdir = str(_src["gitdir"])
    source = str(_src["source_sha"])
    repo = str(wt.get("repo_path") or "")
    repo_gitdir = os.path.join(repo, ".git") if repo and os.path.isdir(os.path.join(repo, ".git")) else repo
    if _git_bytes(repo_gitdir, ["cat-file", "-t", base]) is None:
        return _err("INVALID_SCOPE", "den angivne base findes ikke i hovedrepoets objektlager")
    if _git_bytes(gitdir, ["merge-base", "--is-ancestor", base, source]) is None:
        return _err("INVALID_SCOPE", "den angivne base er ikke forfader til leverancen")
    raw = _git_bytes(gitdir, ["diff", "--binary", "--no-ext-diff", f"{base}..{source}"])
    if raw is None or not raw.strip():
        return _err("EVIDENCE_UNAVAILABLE", "leverancens diff kunne ikke genereres eller er tom")
    tree = (_git_bytes(gitdir, ["rev-parse", f"{source}^{{tree}}"]) or b"").decode().strip()
    names = (_git_bytes(gitdir, ["diff", "--name-status", "--no-renames", f"{base}..{source}"])
             or b"").decode("utf-8", "replace")
    file_status = []
    for line in names.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        file_status.append({"status": parts[0].strip()[:1], "path": parts[-1]})
    try:
        outcome = json.loads(b["outcome_json"] or "{}")
    except ValueError:
        outcome = {}
    run_id = str(outcome.get("last_run_id") or "")
    agent_id = str(b.get("agent_id") or "")
    if not (run_id and agent_id):
        return _err("EVIDENCE_UNAVAILABLE", "builderens afsluttende run er ukendt")
    return {"status": "ok", "manifest": {
        "assignment_id": b["assignment_id"], "base_sha": base, "source_sha": source,
        "tree_sha": tree, "diff_sha256": hashlib.sha256(raw).hexdigest(),
        "files": [f["path"] for f in file_status], "file_status": file_status,
        "reason": str(reason)[:500]}, "run_id": run_id, "agent_id": agent_id}


def request_delivery_baseline(*, owner_user_id: str, origin_session_id: str, assignment_id: str,
                              base_sha: str, reason: str = "") -> dict[str, Any]:
    """Anmod om BJØRNS autorisation af en korrigeret leverance-baseline (approval-kort i Desk).

    Et owner-id er ikke en autorisation (16/12/2026): korrektionen gaar gennem det samme
    approval-flow som integrationen. Artefaktet skrives foerst naar et MENNESKE har
    godkendt kortet (``execute_baseline_authorization``).
    """
    m = _delivery_baseline_manifest(owner_user_id=owner_user_id, assignment_id=assignment_id,
                                    base_sha=base_sha, reason=reason)
    if m.get("status") != "ok":
        return m
    from core.runtime import db_agent_approvals as appr
    try:
        r = appr.request(owner_user_id=owner_user_id, origin_session_id=origin_session_id,
                         assignment_id=str(assignment_id or "").strip(),
                         tool_name=BASELINE_TOOL_NAME, arguments=m["manifest"],
                         kind=BASELINE_APPROVAL_KIND, requested_by="jarvis", risk_class="integration")
    except ContractError as exc:  # en afvist anmodning er et svar til kalderen, ikke en fejl
        return _err(exc.code, exc.detail)
    return {"status": "approval_requested", "approval": svc.approval_view(r),
            "note": "Venter paa brugerens godkendelse i Desk. Du kan ikke godkende den selv."}


def execute_baseline_authorization(approval: dict[str, Any]) -> dict[str, Any]:
    """Skriv baseline-artefaktet for en approval et MENNESKE har godkendt.

    Leverancen efterproeves igen mod den godkendte baseline: er trae eller diff-checksum
    en anden nu, skrives intet og approvalen er brugt forgaeves.
    """
    if approval.get("kind") != BASELINE_APPROVAL_KIND or approval.get("tool_name") != BASELINE_TOOL_NAME:
        return {"status": "ignored"}
    from core.runtime import db_agent_approvals as appr
    try:
        args = json.loads(approval.get("arguments_json") or "{}")
    except (TypeError, ValueError):  # ulaeselige argumenter er en afvisning, ikke en undtagelse
        return {"status": "failed", "reason": "argumenterne kunne ikke laeses"}
    m = _delivery_baseline_manifest(owner_user_id=approval["owner_user_id"],
                                    assignment_id=approval["assignment_id"],
                                    base_sha=str(args.get("base_sha") or ""),
                                    reason=str(args.get("reason") or ""))
    if m.get("status") != "ok":
        return {"status": "failed", "reason": str(m.get("error") or m.get("code") or "manifestet kunne ikke beregnes")}
    now = m["manifest"]
    for key in ("source_sha", "tree_sha", "diff_sha256", "files"):
        if now.get(key) != args.get(key):
            return {"status": "failed", "reason": "leverancen matcher ikke den godkendte baseline"}
    if not appr.consume(approval_id=approval["approval_id"], digest=approval["args_digest"]):
        return {"status": "not_consumed"}
    manifest = {**now, "authorized_by": str(approval.get("decided_by") or approval["owner_user_id"])}
    try:
        art.write_artifact(agent_id=m["agent_id"], run_id=m["run_id"], name=DELIVERY_BASELINE_ARTIFACT,
                           data=json.dumps(manifest, ensure_ascii=False, indent=2),
                           assignment_id=approval["assignment_id"], owner_user_id=approval["owner_user_id"])
    except Exception:  # noqa: BLE001 - en ikke-gemt baseline er en afvisning
        logger.warning("den autoriserede baseline kunne ikke gemmes for %s", approval["assignment_id"], exc_info=True)
        return {"status": "failed", "reason": "den autoriserede baseline kunne ikke gemmes"}
    return {"status": "ok", **manifest}

def review_transfer(*, worktree: dict[str, Any], requirements: str) -> dict[str, Any]:
    """Bind leverancens komplette diff til source-SHA, base-SHA, tree-id og checksum.

    ``status == "ok"`` er forudsaetningen for at sende et review. En manglende, tom eller
    ikke-verificerbar diff er en AFVISNING foer modelkaldet - ikke en advarsel i prompten.
    """
    _src = _delivery_head(worktree)
    if _src.get("status") != "ok":
        return {"status": "unavailable",
                "reason": str(_src.get("reason") or "leverancen har ingen commit at reviewe")}
    gitdir = str(_src["gitdir"])
    source = str(_src["source_sha"])
    repo = str(worktree.get("repo_path") or "")
    repo_gitdir = os.path.join(repo, ".git") if repo and os.path.isdir(os.path.join(repo, ".git")) else repo
    # 16/12-2026: at en commit FINDES i objektlageret er ikke det samme som at den er
    # assignmentets AFTALTE grundlag. Worktree'et bærer sin base_commit fra oprettelsen;
    # den skal være en forfader til source, ellers er leverancen ikke til at afgraense.
    # En forkert registreret base maa ikke gaettes frem: den korrigeres gennem
    # ``authorize_delivery_baseline`` og laeses herfra som det autoritative grundlag.
    auth = _authorized_baseline(worktree)
    if auth:
        if str(auth.get("source_sha") or "") != source:
            return {"status": "unavailable",
                    "reason": "den autoriserede baseline gaelder en anden commit end leverancens HEAD"}
        agreed = str(auth.get("base_sha") or "").strip()
    else:
        agreed = str(worktree.get("base_commit") or "").strip()
    if not agreed:
        return {"status": "unavailable",
                "reason": "assignmentet har ingen aftalt base-commit - leverancen kan ikke afgraenses"}
    if _git_bytes(repo_gitdir, ["cat-file", "-t", agreed]) is None:
        return {"status": "unavailable",
                "reason": "den aftalte base-commit findes ikke i hovedrepoet"}
    if _git_bytes(gitdir, ["merge-base", "--is-ancestor", agreed, source]) is None:
        return {"status": "unavailable",
                "reason": "den aftalte base-commit er ikke forfader til leverancen - tvetydigt grundlag"}
    base = agreed
    raw = _git_bytes(gitdir, ["diff", "--binary", "--no-ext-diff", f"{base}..{source}"])
    if raw is None:
        return {"status": "unavailable", "reason": "git kunne ikke generere leverancens diff"}
    if not raw.strip():
        return {"status": "unavailable", "reason": "leverancens diff er tom"}
    tree = (_git_bytes(gitdir, ["rev-parse", f"{source}^{{tree}}"]) or b"").decode().strip()
    names = (_git_bytes(gitdir, ["diff", "--name-status", "--no-renames", f"{base}..{source}"])
             or b"").decode("utf-8", "replace")
    file_status = []
    for line in names.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        file_status.append({"status": parts[0].strip()[:1], "path": parts[-1]})
    diff_sha = hashlib.sha256(raw).hexdigest()
    if auth:
        if str(auth.get("tree_sha") or "") != tree:
            return {"status": "unavailable",
                    "reason": "leverancen matcher ikke den autoriserede baseline (trae)"}
        if str(auth.get("diff_sha256") or "") != diff_sha:
            return {"status": "unavailable",
                    "reason": "leverancen matcher ikke den autoriserede baseline (diff-checksum)"}
    return {"status": "ok", "gitdir": gitdir, "source_sha": source, "base_sha": base,
            "tree_sha": tree, "diff": raw, "diff_sha256": diff_sha,
            "files": [f["path"] for f in file_status], "file_status": file_status,
            "source_kind": str(_src.get("kind") or ""),
            "baseline_authorized": bool(auth),
            "requirements_sha256": hashlib.sha256(requirements.encode("utf-8")).hexdigest()}


def _store_review_transfer(*, owner_user_id: str, assignment_id: str, agent_id: str,
                           run_id: str, transfer: dict[str, Any]) -> dict[str, str]:
    """Gem den komplette diff og dens manifest som artefakter. Fejl her er en afvisning."""
    manifest = {k: transfer[k] for k in ("source_sha", "base_sha", "tree_sha", "diff_sha256",
                                         "files", "requirements_sha256")}
    manifest["diff_chars"] = len(transfer["diff"])
    manifest["builder_assignment_id"] = assignment_id
    manifest["builder_run_id"] = run_id
    manifest["source_gitdir"] = str(transfer.get("gitdir") or "")
    manifest["source_kind"] = str(transfer.get("source_kind") or "")
    try:
        if run_id and agent_id:
            diff_rec = art.write_artifact(agent_id=agent_id, run_id=run_id, name=REVIEW_DIFF_ARTIFACT,
                                          data=transfer["diff"], assignment_id=assignment_id,
                                          owner_user_id=owner_user_id)
            rec = art.write_artifact(agent_id=agent_id, run_id=run_id, name=REVIEW_TRANSFER_ARTIFACT,
                                     data=json.dumps(manifest, ensure_ascii=False, indent=2),
                                     assignment_id=assignment_id, owner_user_id=owner_user_id)
            path = str(rec.get("path") or "")
            diff_path = str(diff_rec.get("path") or "")
            if not path or not os.path.isfile(path) or not diff_path or not os.path.isfile(diff_path):
                logger.warning("review-overdragelsen blev ikke skrevet til disk for %s", assignment_id)
                return {}
            # 16/12-2026: verificér den FAKTISKE diff-fil paa disk - en reference er ikke bevis.
            try:
                with open(diff_path, "rb") as fh:
                    on_disk = fh.read()
            except OSError:
                logger.warning("review-diff-artefaktet kunne ikke laeses for %s", assignment_id)
                return {}
            if hashlib.sha256(on_disk).hexdigest() != str(transfer.get("diff_sha256") or ""):
                logger.warning("review-diff-artefaktets checksum matcher ikke overdragelsen for %s", assignment_id)
                return {}
            return {"path": path, "diff_path": diff_path, "diff_sha256": transfer["diff_sha256"],
                    "ref": art.artifact_ref(run_id, REVIEW_TRANSFER_ARTIFACT),
                    "diff_ref": art.artifact_ref(run_id, REVIEW_DIFF_ARTIFACT)}
    except Exception:  # noqa: BLE001 - en ikke-gemt overdragelse maa ikke blive et review
        logger.warning("review-overdragelsen kunne ikke gemmes for %s", assignment_id, exc_info=True)
    return {}


def _sandbox_read_probe(provider: str, *, root: str, path: str, want_sha256: str) -> dict[str, Any]:
    """Efterprøv at LÆSE ``path`` inde i ruttens FAKTISKE sandkasse og sammenlign sha256.

    (16/12/2026) Executable, værktøjsliste og værten os.access er ikke bevis: sandkassen
    kan nægte læsningen alligevel. Vi koerer den samme indpakning ruten bruger —
    codex' ``sandbox`` eller agys ``bwrap`` — med ``sha256sum`` og sammenligner med
    overdragelsens checksum. Ruter uden en ekstern sandkasse at efterprøve i afvises.
    """
    import subprocess

    from core.services.agent_cli_backend import resolve_executable

    exe = resolve_executable(provider)
    if not exe:
        return {"ok": False, "reason": f"CLI-executable for {provider} findes ikke"}
    sha_bin = "/usr/bin/sha256sum"
    if provider == "codex-cli":
        cmd = [exe, "sandbox", "--", sha_bin, path]
    elif provider == "agy-cli":
        from core.services.agent_cli_agy import _writable_state_dirs, bwrap_executable
        bw = bwrap_executable()
        if not bw:
            return {"ok": False, "reason": "bwrap findes ikke - agy-sandkassen kan ikke efterproeves"}
        wrapped = [bw, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp"]
        for d in _writable_state_dirs():
            wrapped += ["--bind", d, d]
        cmd = [*wrapped, "--chdir", root or "/", sha_bin, path]
    elif provider == "claude-cli":
        # 24/12-2026: claude-cli koeres uden ekstern indpakning (se agent_cli_backend:
        # ``--tools`` + ``--permission-mode plan``); dens Read/Bash-vaerktoejer laeser som
        # samme OS-bruger i samme cwd. Den faktiske laeseadgang ER derfor værtens - og
        # den efterproeves ved at koere sha256sum som den bruger i reviewerens cwd.
        # Uden dette var review-vejen doed naar codex og agy var kvote-tomme.
        cmd = [sha_bin, path]
    else:
        return {"ok": False,
                "reason": f"ruten {provider} har ingen ekstern sandkasse at efterproeve laesningen i"}
    try:
        proc = subprocess.run(cmd, cwd=root or None, capture_output=True, text=True, timeout=120)
    except Exception as exc:  # noqa: BLE001 - en probe der ikke kan koeres er en afvisning
        return {"ok": False, "reason": f"sandkasse-proben kunne ikke koeres: {type(exc).__name__}"}
    out = (proc.stdout or "").strip().split()
    got = out[0] if out else ""
    if proc.returncode != 0 or got != want_sha256:
        return {"ok": False, "reason": f"sandkassen kunne ikke laese den gemte diff (exit {proc.returncode})"}
    return {"ok": True}


def _reviewer_access_preflight(*, worktree: dict[str, Any], transfer_refs: dict[str, str],
                               diff_afkortet: bool, model: str,
                               owner_user_id: str = "", origin_session_id: str = "",
                               projection: dict[str, Any] | None = None) -> dict[str, Any]:
    """Kan revieweren FAKTISK naa materialet gennem sin KONKRETE rutes autoriserede vaerktoejer?

    Ruten afgoeres af ``model`` med samme ``cli_route`` som facaden bruger:
    * CLI-ruter (claude-cli/codex-cli/agy-cli) koerer som samme OS-bruger paa vaerten med
      builderens bevarede worktree som cwd; laesning er tilladt i deres read-only sandkasse.
    * Agent-puljen koerer i en worker hvis filvaerktoejer er bundet til sessionens
      workspace-rod (mandatet); en sti uden for roden afvises mekanisk (MANDATE_DENIED).

    Derudover verificeres den FAKTISKE diff-artefakt: fil, stoerrelse og checksum mod
    overdragelsen. En manglende adgang er en afvisning foer modelkaldet - ikke en advarsel.
    """
    from core.services.agent_cli_backend import cli_route, _cli_tools_for_policy, resolve_executable
    from core.services.agent_runtime_base import tools_for_policy

    route = cli_route(model)
    if route:
        provider = route[0]
        cli_tools = [t.strip() for t in _cli_tools_for_policy("read-only-runtime").split(",") if t.strip()]
        if not (set(cli_tools) & {"Read", "Bash"}):
            return {"status": "unavailable", "reason": f"CLI-ruten {provider} har ingen laesevaerktoejer"}
        if not resolve_executable(provider):
            return {"status": "unavailable", "reason": f"CLI-executable for {provider} findes ikke"}
        rute_navn = provider

        def kan_laese(p: str) -> bool:
            return bool(p) and os.path.exists(p) and os.access(p, os.R_OK)
    else:
        rolle_vaerktoejer = set(tools_for_policy("read-only-runtime"))
        if not (rolle_vaerktoejer & {"read_file", "search", "find_files"}):
            return {"status": "unavailable", "reason": "reviewer-rollen har ingen laesevaerktoejer"}
        roots: list[str] = []
        if owner_user_id and origin_session_id:
            try:
                from core.services import agent_task_facade as _facade
                _, ws = _facade._session_scope(owner_user_id, origin_session_id)
                ws = os.path.realpath(ws) if ws else ""
                roots = [ws] if ws else []
            except Exception:  # noqa: BLE001 - ukendt rod er ingen adgang
                logger.warning("kunne ikke afgoere reviewerens workspace-rod", exc_info=True)
        rute_navn = "agent-puljen"

        def kan_laese(p: str) -> bool:
            if not p or not roots:
                return False
            rp = os.path.realpath(p)
            return any(rp == r or rp.startswith(r.rstrip("/") + "/") for r in roots)

    path = str(worktree.get("path") or "")
    if not path or not os.path.isdir(path):
        if diff_afkortet:
            return {"status": "unavailable",
                    "reason": "worktree-stien findes ikke og diffen er afkortet - resten er utilgaengeligt"}
    elif not diff_afkortet and not os.access(path, os.R_OK | os.X_OK):
        return {"status": "unavailable", "reason": "worktree-stien er ikke laesbar for revieweren"}
    if diff_afkortet:
        if path and os.path.isdir(path) and not kan_laese(path):
            return {"status": "unavailable",
                    "reason": f"worktree-stien ligger uden for det reviewerens rute ({rute_navn}) kan laese"}
        diff_path = str(transfer_refs.get("diff_path") or "")
        if not diff_path or not os.path.isfile(diff_path):
            return {"status": "unavailable",
                    "reason": "den komplette diff er ikke gemt paa disk - en afkortet prompt kan ikke baere en dom"}
        try:
            with open(diff_path, "rb") as fh:
                on_disk = fh.read()
        except OSError:  # ulaeselig fil er en afvisning, ikke en undtagelse
            return {"status": "unavailable", "reason": "den gemte diff kunne ikke laeses"}
        if hashlib.sha256(on_disk).hexdigest() != str(transfer_refs.get("diff_sha256") or ""):
            return {"status": "unavailable", "reason": "den gemte diff matcher ikke overdragelsens checksum"}
        if route:
            _probe = _sandbox_read_probe(route[0], root=path or "/", path=diff_path,
                                         want_sha256=str(transfer_refs.get("diff_sha256") or ""))
            if not _probe.get("ok"):
                return {"status": "unavailable",
                        "reason": f"den gemte diff kan ikke laeses gennem {route[0]}-sandkassen: "
                                  + str(_probe.get("reason") or "ukendt")}
        elif not kan_laese(diff_path):
            return {"status": "unavailable",
                    "reason": f"den gemte diff ligger uden for det reviewerens rute ({rute_navn}) kan laese"}
    if projection:
        pj_path = str(projection.get("path") or "")
        if not pj_path or not os.path.isdir(pj_path):
            return {"status": "unavailable", "reason": "kildeprojektionen findes ikke paa disken"}
        if not kan_laese(pj_path):
            return {"status": "unavailable",
                    "reason": f"kildeprojektionen ligger uden for det reviewerens rute ({rute_navn}) kan laese"}
        if route:
            mpath = str(projection.get("manifest_path") or "")
            _probe = _sandbox_read_probe(route[0], root=pj_path, path=mpath,
                                         want_sha256=str(projection.get("manifest_sha256") or ""))
            if not _probe.get("ok"):
                return {"status": "unavailable",
                        "reason": f"kildeprojektionen kan ikke laeses gennem {route[0]}-sandkassen: "
                                  + str(_probe.get("reason") or "ukendt")}
    return {"status": "ok"}

def dispatch_review(*, owner_user_id: str, origin_session_id: str, builder_assignment_id: str, requirements: str,
                    parent_run_id: str = "", budget_tokens: int = 0, idempotency_key: str = "",
                    parent_agent_id: str = "jarvis", model: str = "") -> dict[str, Any]:
    """Start en uafhaengig reviewer af en builders FAERDIGE arbejde."""
    if (bad := svc._guard(owner_user_id, origin_session_id)):
        return bad
    requirements = (requirements or "").strip()
    if not requirements:
        return _err("INVALID_SCOPE", "kravene til reviewen mangler")
    # 16/12-2026: model="" overlod routing til agent-puljen. For platformsejeren er
    # ruten nu et bevidst valg; andre ejere kan ikke bruge owner-only-ruter og faar puljen.
    if not str(model or "").strip():
        from core.services.agent_model_policy import is_platform_owner
        if is_platform_owner(owner_user_id):
            model = REVIEW_MODEL
    from core.runtime import db_agent_contract as c
    b = c.get_assignment(assignment_id=(builder_assignment_id or "").strip(), owner_user_id=owner_user_id)
    # 24/12-2026: adgangskontrollen er ejer-opslaget (get_assignment filtrerer paa ejerens
    # former). En selv-vaekning koerer i en ANDEN session end den interaktive tur der
    # startede builderen; at kraeve identisk origin_session_id afviste derfor ejerens eget
    # arbejde. En anden ejers assignment er stadig usynligt (b is None).
    if b is None:
        return _err("INVALID_SCOPE", "ukendt builder-assignment")
    if b["status"] not in ASSIGNMENT_TERMINAL:
        return _err("INVALID_TRANSITION", f"builderen er ikke faerdig ({b['status']})")
    try:
        _outcome = json.loads(b["outcome_json"] or "{}")
    except ValueError:
        logger.warning("ulaeseligt outcome for builder %s", b["assignment_id"])
        _outcome = {}
    # F04 (14/12-2026): diff, filliste og claim skal komme fra builderens AFSLUTTENDE run,
    # ikke fra den nyeste artefakt-række efter created_at (kan være et tidligere forsøg).
    _run = str(_outcome.get("last_run_id") or "")
    claim = str(_outcome.get("summary") or "")
    # Krav 11 (14/12-2026): revieweren faar et UDDRAG af diffen, men evidens-hashen skal
    # daekke HELE artefaktet - ellers er en aendring efter uddragsgraensen usynlig for
    # noeglen og den gamle dom replay'es paa et aendret arbejde.
    _changes_full, _changes_sha = _read(owner_user_id, b["assignment_id"], "changes.json", 4_000_000, run_id=_run)
    changes = _changes_full[:6000]
    evidence = [f"KRAV TIL ARBEJDET:\n{requirements}"]
    # Revieweren skal kunne LÆSE koden, ikke lede efter den. Uden denne sti fik den
    # kun diffen som tekst og brugte sit budget på `find / -iname "*jarvis*"` og
    # `cd /repo` — målt 14/12-2026: fem reviewere, ca. 426.000 tokens, nul reviews
    # i `agent_integration_reviews`. Stien er builderens bevarede worktree, som
    # stadig ligger på disken efter `snapshot_for_assignment` satte den til retained.
    from core.services import agent_worktrees as _wtm
    _wt = _wtm.get_for_assignment(owner_user_id=owner_user_id,
                                  assignment_id=b["assignment_id"]) or {}
    _wt_path = str(_wt.get("path") or "")
    # 16/12-2026: overdragelsen er leverancens EGEN commit-range, ikke hele grenen mod
    # worktree-basen. Findes den ikke, bruges artefakt-diffen - og grundlaget siges hoejt.
    _transfer = review_transfer(worktree=_wt, requirements=requirements)
    if _transfer.get("status") == "ok":
        _diff_full = _transfer["diff"].decode("utf-8", "replace")
        _diff_sha = str(_transfer.get("diff_sha256") or "")
        _transfer_refs = _store_review_transfer(
            owner_user_id=owner_user_id, assignment_id=b["assignment_id"],
            agent_id=str(b.get("agent_id") or ""), run_id=_run, transfer=_transfer)
        if not _transfer_refs:
            return _err("EVIDENCE_UNAVAILABLE",
                        "review-overdragelsen kunne ikke gemmes holdbart - intet review sendes")
        _leverance_note = ("LEVERANCEN: commit " + _transfer["source_sha"] + " oven paa "
                           + _transfer["base_sha"] + " (tree " + _transfer["tree_sha"] + ", "
                           + str(len(_transfer["files"])) + " filer).")
    else:
        # 16/12-2026: en leverance med commits i agentens private gitdir maa ikke falde
        # tilbage til worktree-/artefakt-diffen (pilot: 759 filer / 8,1 MB). Kan den
        # autoritative baseline ikke etableres, er svaret en AFVISNING.
        if _private_gitdir(_wt) or _delivery_head(_wt).get("status") == "ok":
            return _err("EVIDENCE_UNAVAILABLE",
                        "leverancen har commits i en commit-vej (worktree eller privat gitdir), men "
                        "dens autoritative baseline kunne ikke etableres ("
                        + str(_transfer.get("reason") or "ukendt")
                        + ") - en forkert registreret baseline skal korrigeres gennem en eksplicit, "
                          "autoriseret overdragelse; intet review sendes")
        _diff_full, _diff_sha = _read(owner_user_id, b["assignment_id"], "diff.patch",
                                      DIFF_ARTIFACT_LIMIT, run_id=_run)
        # Frisk diff fra worktreet mod base, naar commit-grundlaget ikke findes (0-byte
        # diff.patch, 11/12-2026). Den kan ikke afgraenses til leverancen og er derfor
        # kun naestbedste: commit-range-overdragelsen ovenfor vinder altid.
        _fresh_bytes = _fresh_worktree_diff_bytes(_wt)
        _fresh = _fresh_bytes.decode("utf-8", "replace") if _fresh_bytes is not None else ""
        if _fresh:
            _diff_full = _fresh
            _diff_sha = hashlib.sha256(_fresh_bytes).hexdigest()
        if not _diff_full.strip():
            return _err("EVIDENCE_UNAVAILABLE",
                        "review-overdragelsen kan ikke etableres: "
                        + str(_transfer.get("reason") or "ukendt") + ", og intet diff-artefakt findes")
        _transfer_refs = {}
        _leverance_note = ("LEVERANCEN: intet commit-grundlag ("
                           + str(_transfer.get("reason") or "ukendt")
                           + ") - grundlaget er builderens diff-artefakt alene, uden verificeret "
                           "base/source/tree.")
    diff = _diff_full[:EVIDENCE_DIFF_CHARS]
    _diff_afkortet = len(_diff_full) > EVIDENCE_DIFF_CHARS
    # 16/12-2026: en gemt artefakt-referanse er IKKE bevis for at revieweren kan laese
    # den. Preflight spoerger den konkrete rutes autoriserede vaerktoejer: kan den naa
    # worktree-stien og den gemte diff? Ellers afvises foer modelkaldet - en afkortet
    # prompt maa ikke kunne ende i en godkendelse af materiale revieweren ikke saa.
    # 17/12-2026: revieweren skal laese en uforanderlig kildeprojektion af den FAKTISKE
    # source-commit - et korrekt staged trae beviser kun at index matcher traeet.
    _proj: dict[str, Any] = {}
    if _transfer.get("status") == "ok" and str(_transfer.get("gitdir") or ""):
        _proj = _build_source_projection(
            worktree=_wt, source_sha=str(_transfer.get("source_sha") or ""),
            tree_sha=str(_transfer.get("tree_sha") or ""),
            assignment_id=str(b["assignment_id"] or ""),
            gitdir=str(_transfer.get("gitdir") or ""))
        if _proj.get("status") != "ok":
            return _err("EVIDENCE_UNAVAILABLE",
                        "kildeprojektionen af source-committen kunne ikke etableres: "
                        + str(_proj.get("reason") or "ukendt") + " - intet review sendes")
    _adgang = _reviewer_access_preflight(worktree=_wt, transfer_refs=_transfer_refs,
                                         diff_afkortet=_diff_afkortet, model=model,
                                         owner_user_id=owner_user_id,
                                         origin_session_id=origin_session_id,
                                         projection=_proj or None)
    if _adgang.get("status") != "ok":
        return _err("EVIDENCE_UNAVAILABLE",
                    "revieweren kan ikke tilgaa materialet gennem sin rutes vaerktoejer: "
                    + str(_adgang.get("reason") or "ukendt"))
    # 16/12-2026: reviewerens checkout skal afspejle den reviewede source-commit.
    # Worktree-filerne er det revieweren laeser; matcher deres trae ikke leverancens,
    # ser revieweren en anden kode end den overdragelsen binder dommen til.
    if not _proj and _transfer.get("status") == "ok" and _wt_path and os.path.isdir(_wt_path):
        _wt_tree = _worktree_staged_tree(_wt_path)
        _want_tree = str(_transfer.get("tree_sha") or "")
        if not _wt_tree or _wt_tree != _want_tree:
            return _err("EVIDENCE_UNAVAILABLE",
                        "reviewerens checkout afspejler ikke leverancens source-commit "
                        f"({_wt_tree[:12] or 'utmaaleligt'} mod {_want_tree[:12]}) - "
                        "intet review sendes")
    _grundlag_sha = str(_wt.get("base_commit") or "")
    if _transfer.get("status") == "ok":
        _grundlag_sha = str(_transfer.get("source_sha") or _grundlag_sha)
    if _proj.get("status") == "ok":
        evidence.append(
            "KODEN LIGGER HER (uforanderlig kildeprojektion af source-commit "
            f"{_grundlag_sha[:12]}, træ {str(_proj.get('tree_sha') or '')[:12]} — læs filer "
            "direkte på denne sti):\n"
            f"{_proj['path']}\n"
            "Projektionen er udtrukket fra agentens private gitdir, og dens træ er målt igen "
            "mod leverancens. Led IKKE efter repository'et — det er allerede fundet.")
    elif _wt_path and os.path.isdir(_wt_path):
        evidence.append(
            "KODEN LIGGER HER (builderens worktree, læs filer direkte på denne sti):\n"
            f"{_wt_path}\n"
            "Led IKKE efter repository'et — det er allerede fundet, og et søg på / eller /repo "
            "finder det ikke. Grundlag: "
            f"{_grundlag_sha[:12]}.")
    else:
        evidence.append(
            "KODEN: builderens worktree findes ikke længere på disken "
            f"(status: {str(_wt.get('status') or 'intet worktree')}). Efterprøv derfor mod "
            "diffen nedenfor alene, og skriv eksplicit hvis en påstand ikke kan afgøres uden filerne.")
    if _diff_afkortet:
        evidence.append(
            "DIFFEN ER AFKORTET: nedenfor staar " + f"{EVIDENCE_DIFF_CHARS} af {len(_diff_full)} tegn. "
            "Uddraget er ORIENTERING og kan ikke alene baere en godkendelse af en stoerre aendring. "
            "Den komplette diff ligger i artefaktet "
            + str(_transfer_refs.get("diff_ref") or "diff.patch")
            + " (sha256 " + _diff_sha + ") og paa "
            + str(_transfer_refs.get("diff_path") or _transfer_refs.get("path") or "builderens artefakt-mappe") + ".")
    evidence.append(_leverance_note + "\nFAKTISKE AENDRINGER (diff):\n"
                    + (diff or "(ingen diff - arbejdet kan ikke efterproeves)"))
    if changes:
        evidence.append(f"AENDREDE FILER OG COMMITS:\n{changes}")
    # Older snapshots counted only the private gitdir. Preserve that artifact,
    # but show the independently observed linked-branch history with its source.
    linked_commits = _linked_commits_for_review(_wt)
    if linked_commits:
        evidence.append("NUVAERENDE COMMITS I BUILDERENS WORKTREE (observeret ved review; "
                        "ikke en erstatning for snapshot):\n" + linked_commits[:6000])
    evidence.append("BUILDERENS EGEN KONKLUSION - en PAASTAND du skal efterproeve mod diffen, ikke sandhed:\n"
                    + (claim[:MEMBER_SUMMARY_CHARS] or "(ingen)"))
    # F03 (14/12-2026): evidensgrundlaget bindes i noeglen. Samme krav mod en aendret
    # diff er en ANDEN anmodning - ikke et replay af den gamle dom.
    _evidence_parts = [_diff_full, _changes_full, claim]
    if _diff_sha:
        _evidence_parts.append(_diff_sha)
    if _changes_sha:
        _evidence_parts.append(_changes_sha)
    if linked_commits:
        _evidence_parts.append(linked_commits)
    _evidence_sha = hashlib.sha256("\x00".join(_evidence_parts).encode("utf-8")).hexdigest()
    # F01 (14/12-2026): et terminalt FEJLET review med identiske argumenter returnerede
    # den gamle assignment uden ny worker. Er det forrige forsoeg terminalt fejlet,
    # taelles et nyt forsoeg op - en ny noegle, ikke en genaabning af det gamle.
    _attempt = 0
    if not idempotency_key:
        _prev = c.find_assignment_by_key(
            owner_user_id=owner_user_id, origin_session_id=origin_session_id,
            operation="dispatch",
            idempotency_key=_review_key(b["assignment_id"], requirements, budget_tokens,
                                        _evidence_sha, 0, parent_run_id))
        # Krav 6 (14/12-2026): kun et AFBRUDT forsoeg (failed/timed_out) maa proeves igen.
        # En bevidst annulleret eller afslaaet review maa ikke genstartes af sig selv.
        while _prev is not None and _prev["status"] in ("failed", "timed_out"):
            _attempt += 1
            _prev = c.find_assignment_by_key(
                owner_user_id=owner_user_id, origin_session_id=origin_session_id,
                operation="dispatch",
                idempotency_key=_review_key(b["assignment_id"], requirements, budget_tokens,
                                            _evidence_sha, _attempt, parent_run_id))
    # F06 (14/12-2026): reviewet kaldte dispatch_agent direkte og gik dermed uden om
    # facadens derive/_reserve_plan - intet afledt mandat og ingen autoritativ atomisk
    # parent-budgetreservation. Runtime-regnskab er ikke admission. Samme moenster som
    # _dispatch_synthesis, men rollen forbliver "reviewer": facaden mapper reviewer ->
    # critic, og integrationen kraever reviewer.
    from core.services import agent_task_facade as facade
    _key = idempotency_key or _review_key(
        b["assignment_id"], requirements, budget_tokens, _evidence_sha, _attempt, parent_run_id)
    _goal = ("Gennemgaa builderens arbejde UAFHAENGIGT: opfylder de faktiske aendringer kravet? Afvis paastande "
             "diffen ikke daekker, og list konkrete mangler. Afslut med dommen paa sin egen linje: "
             "DOM: <approved|changes_requested|rejected|blocked|insufficient_evidence>.")
    try:
        plan = facade.derive(
            owner_user_id=owner_user_id, origin_session_id=origin_session_id,
            parent_run_id=parent_run_id, parent_agent_id=parent_agent_id,
            description="\n\n".join(evidence), prompt=_goal, subagent_type="reviewer",
            model=model, run_in_background=False, budget_tokens=budget_tokens,
            # F01 (14/12-2026): forsoegs-nummeret skal ind i canonical, ellers udleder
            # derive() samme mandate_id for forsoeg 2 som for forsoeg 1 og rammer UNIQUE.
            # Krav 11 (14/12-2026): evidens-hashen skal ogsaa ind i team_id - ellers
            # udleder derive() samme mandate_id for et nyt grundlag og rammer UNIQUE.
            team_id=f"review:{b['assignment_id']}:{_evidence_sha[:16]}:{_attempt}",
            guard_text=_goal)
    except ValueError as exc:  # ugyldig scope fra derive() - afvisningen gaar til kalderen, ikke i loggen
        return _err("INVALID_SCOPE", str(exc))
    mandate = plan.pop("mandate")
    plan.pop("run_in_background", None)
    plan["idempotency_key"] = _key
    plan["mandate"] = mandate
    plan["role"] = "reviewer"
    plan["expected_result"] = ("dom med konkrete fund pr. krav — skriv dommen paa sin egen linje: "
                               "DOM: approved|changes_requested|rejected|blocked|insufficient_evidence")
    refusal = facade._reserve_plan(
        plan, parent_agent_id=parent_agent_id, parent_run_id=parent_run_id)
    if refusal is not None:
        return refusal
    mandate = plan.pop("mandate")
    try:
        out = svc.dispatch_agent(
            owner_user_id=owner_user_id, origin_session_id=origin_session_id,
            parent_run_id=parent_run_id, parent_agent_id=parent_agent_id,
            mandate=mandate, wake_parent=False, **plan)
    except BaseException:
        facade._release_plans([plan])
        raise
    if out.get("status") == "accepted":
        out["reviews_assignment_id"] = b["assignment_id"]
        out["evidence"] = {"diff_chars": len(diff), "has_changes": bool(changes), "builder_claim_included": bool(claim)}
        # F05 (14/12-2026): bind the reviewer's coming verdict to the revision it is
        # handed NOW. record_review used to hash the CURRENT worktree at verdict time,
        # so a reviewer that read D1 could have its verdict recorded against D2.
        from core.runtime import db_agent_approvals as _appr
        try:
            if not _diff_sha:
                raise ValueError("ingen diff at binde reviewet til")
            _hash = _diff_sha
            _appr.freeze_review_basis(
                reviewer_assignment_id=str(out.get("assignment_id") or ""),
                builder_assignment_id=b["assignment_id"], builder_run_id=_run,
                diff_sha256=_hash,
                requirements_sha256=hashlib.sha256(requirements.encode("utf-8")).hexdigest())
        except Exception:  # noqa: BLE001 — uden frosset basis afviser record_review (fail-closed)
            logger.warning("review-basis kunne ikke fryses for %s", out.get("assignment_id"), exc_info=True)
    return out
