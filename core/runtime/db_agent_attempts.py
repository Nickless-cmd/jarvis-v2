"""Failover som nyt synligt runforsoeg (agent-contract-v1 G, spec 7.1 og 6).

Svigter modellen foer nogen effektfuld handling, proever runtime den naeste tilladte kandidat. Det er et NYT
``agent_runs``-forsoeg i SAMME assignment (``attempt_no`` + 1), og det svigtede forsoeg faar sin egen
fejlpost (``error_phase='model'``, ``error_code='MODEL_FAILOVER'``) - saa et fejlet foerste forsoeg ikke
forsvinder bag et senere.

Et failover er IKKE et udfald: assignmentet forbliver aabent, der skrives ingen terminalbesked (praecis én pr.
assignment, ``commit_terminal_outcome``) og ingen ventekontrakt evalueres, saa parenten ikke vaekkes for tidligt.
Alt sker i ÉN ``BEGIN IMMEDIATE``: fejlpost, nyt run, rute-forsoeg, registeropdatering og prompt-snapshot.
Er arbejderens lease udloebet eller overtaget (fencing-token), skrives intet og ``LEASE_LOST`` rejses.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from datetime import UTC, datetime
from typing import Any

from dataclasses import dataclass

from core.runtime.db_agent_contract import (
    ASSIGNMENT_OPEN, ContractError, _conn, _now_iso, _row)

logger = logging.getLogger(__name__)

FAILOVER_CODE = "MODEL_FAILOVER"
BUDGET_CODE = "BUDGET_EXHAUSTED"
_RUN_OPEN = ("queued", "starting", "running", "active")

#: Husets faelles etikette for «vi ved det ikke» — samme streng som
#: ``close_derive.UNKNOWN``, ``tool_call_outcome.UNKNOWN`` og
#: ``run_event_log.EJERSKAB_UNKNOWN``.
#:
#: Fravaer af evidens er ikke evidens for en modelfejl. En fejlpost der paastaar
#: det modsatte sender den naeste efterforsker det forkerte sted — og det var
#: praecis hvad der skete 9/12-2026, hvor 5 koersler med aarsagen «agenten blev
#: annulleret» stod som ``MODEL_FAILOVER``.
UNKNOWN_CODE = "UNKNOWN"
UNKNOWN_PHASE = "unknown"


@dataclass(frozen=True)
class Fejlaarsag:
    """Fire adskilte svar paa «hvad gik galt» — de maa ikke klemmes i én etikette.

    ``kode``      den OBSERVEREDE fejlaarsag, struktureret hvor kilden har en kode
    ``fase``      det ANSVARLIGE systemlag (execution / recovery / provider / cancelled / …)
    ``genstart``  BESLUTNINGEN om arbejdet maa genoptages gennem failover

    Den fjerde akse — run- og providerstatus — saettes af
    :func:`begin_failover_attempt`, ikke her: en annulleret koersel har en
    annulleret provider, ikke en fejlet en.
    """

    kode: str
    fase: str
    genstart: bool


#: Koder der IKKE maa genoptages gennem failover. Alt andet maa: et modelkald der
#: ikke kunne gennemfoeres er netop hvad failover findes til.
#:
#: ``CANCELLED`` er den vigtigste. En eksplicit annullering fra ejer eller bruger
#: er et tilsigtet stop; at aabne et nyt forsoeg ville genoplive arbejde nogen
#: netop har stoppet. ``OUTCOME_UNKNOWN`` maa heller ikke gentages — en mulig
#: effekt maa ikke udfoeres to gange (samme regel som
#: ``retry_runtime.FARLIGT_AT_GENTAGE``). ``WORKTREE_UNAVAILABLE`` er en
#: miljoefejl som en anden model ikke loeser.
_GENSTART_IKKE = frozenset({
    "CANCELLED", "APPROVAL_PENDING", "LEASE_LOST", "OUTCOME_UNKNOWN",
    "WORKTREE_UNAVAILABLE", UNKNOWN_CODE,
})

#: Fritekst-fallback naar kalderen ikke har en struktureret kode. Raekkefoelgen er
#: den observerede aarsag foer den generiske etikette — samme moenster som
#: ``partial_delivery_error``.
_AARSAG_TEKST = (
    ("agenten blev annulleret", "CANCELLED", "cancelled"),
    ("cancelled", "CANCELLED", "cancelled"),
    ("circuit breaker", "CIRCUIT_OPEN", "provider"),
    ("worktree", "WORKTREE_UNAVAILABLE", "execution"),
)


def klassificer(reason: str, *, kode: str = "", modelkald: bool = False) -> Fejlaarsag:
    """Observeret aarsag -> (kode, fase, genstart).

    ``kode`` er kildens STRUKTUREREDE fejlkode naar den findes
    (``WorkerError.code``). Den foretraekkes frem for substring-soegning i
    beskrivelsen: en tekst kan naevne «cancelled» i en bisætning uden at kaldet
    blev annulleret.

    ``modelkald`` siger om vi VED at det var et modelkald der svigtede (kalderen
    kom fra ``ModelCallFailed``). Er den sand og intet andet kan siges, er
    ``MODEL_FAILOVER``/``model`` den aerlige etikette. Er den falsk, er svaret
    ``UNKNOWN`` — vi maa ikke opfinde en model som skyldner.
    """
    from core.runtime.db_agent_contract import worker_error_kode

    struktur = str(kode or "").strip()
    if struktur:
        w_kode, w_fase = worker_error_kode(struktur)
        if w_kode:
            return Fejlaarsag(w_kode, w_fase, w_kode not in _GENSTART_IKKE)
    tekst = str(reason or "").lower()
    for praefiks, k, f in _AARSAG_TEKST:
        if praefiks in tekst:
            return Fejlaarsag(k, f, k not in _GENSTART_IKKE)
    if modelkald:
        return Fejlaarsag(FAILOVER_CODE, "model", True)
    return Fejlaarsag(UNKNOWN_CODE, UNKNOWN_PHASE, False)


def aarsag_klassifikation(reason: str, *, kode: str = "",
                          modelkald: bool = False) -> tuple[str, str]:
    """(error_code, error_phase) for det SVIGTEDE forsoeg — tynd wrapper om :func:`klassificer`."""
    a = klassificer(reason, kode=kode, modelkald=modelkald)
    return a.kode, a.fase


def cumulative_usage(assignment_id: str) -> dict[str, Any]:
    """Samlet forbrug for et assignment paa tvaers af ALLE dets forsoeg — H4, 7/12-2026.

    ``agent_runs`` baerer ``input_tokens``/``output_tokens``/``cost_usd`` per forsoeg, men
    intet summerede dem: ``begin_failover_attempt`` aabnede forsoeg N+1 med det FULDE loft,
    saa et job kunne bruge sit budget én gang pr. modelskift. Maalt i drift 7/12-2026:
    79 assignments havde mere end ét forsoeg, og mindst seks havde overskredet deres eget
    ``budget_json.tokens`` — ét med 9 forsoeg og 1.127.399 tokens mod et loft paa 20.000.

    Summen er den logiske job-identitets regnskab: den overlever failover, fordi den ikke
    bor paa forsoeget men paa assignmentet.
    """
    row = _conn().execute(
        "SELECT COALESCE(SUM(input_tokens),0) AS i, COALESCE(SUM(output_tokens),0) AS o, "
        "COALESCE(SUM(cost_usd),0.0) AS c, COUNT(*) AS n, COALESCE(MAX(attempt_no),0) AS a "
        "FROM agent_runs WHERE assignment_id=?", (assignment_id,)).fetchone()
    i, o = int(row["i"]), int(row["o"])
    return {"tokens": i + o, "input_tokens": i, "output_tokens": o,
            "cost_usd": float(row["c"]), "attempts": int(row["n"]),
            "last_attempt_no": int(row["a"])}


def retry_admission(assignment_id: str) -> dict[str, Any]:
    """Skal endnu et forsoeg i samme assignment vaere tilladt? — H4, 7/12-2026.

    Svarer ``{"admission": "allow"|"deny", "reason", "usage", "budget"}``. Loftet er det
    assignmentet ALLEREDE fik tildelt (``budget_json.tokens``) — der opfindes ingen nye
    graenser her; et manglende eller ikke-talende loft betyder ``allow``, saa fravaeret af
    en politik ikke bliver en tavs spaerring.

    En afvisning er ikke «jobbet fejlede»: det er et admissions-svar, og grunden baerer de
    faktiske tal saa den kan ses efter.
    """
    a = _conn().execute("SELECT budget_json FROM agent_assignments WHERE assignment_id=?",
                        (assignment_id,)).fetchone()
    usage = cumulative_usage(assignment_id)
    budget: dict[str, Any] = {}
    if a is not None and str(a["budget_json"] or "").strip():
        try:
            parsed = json.loads(a["budget_json"])
            budget = parsed if isinstance(parsed, dict) else {}
        except (ValueError, TypeError):
            budget = {}
    limit = budget.get("tokens")
    if isinstance(limit, (int, float)) and not isinstance(limit, bool) and int(limit) > 0:
        if usage["tokens"] >= int(limit):
            return {"admission": "deny",
                    "reason": (f"budget_exhausted: {usage['tokens']} tokens brugt over "
                               f"{usage['attempts']} forsoeg >= loft {int(limit)}"),
                    "usage": usage, "budget": budget}
    return {"admission": "allow", "reason": "", "usage": usage, "budget": budget}


def assignment_budget(assignment_id: str) -> dict[str, Any]:
    """Er loftet naaet NU, mens det koerende forsoeg stadig arbejder? — H4, 7/12-2026.

    ``retry_admission`` svarer paa «maa der startes endnu et forsoeg». Det her er det andet
    spoergsmaal: et enkelt forsoeg kunne bruge hele loftet og mere til, fordi budgettet var
    en port ved modelskift og ikke en loebende graense. Den genbruger praecis samme
    lofts-laesning og samme regnskab — kun spoergsmaalet er et andet, saa der ikke findes
    to steder der kan mene noget forskelligt om hvad loftet er.
    """
    adm = retry_admission(assignment_id)
    return {"over": adm["admission"] == "deny",
            "limit": (adm["budget"] or {}).get("tokens"),
            "usage": adm["usage"], "reason": adm["reason"]}


def _fence(conn: sqlite3.Connection, assignment_id: str) -> None:
    """Den koerende traads lease skal stadig vaere den gaeldende - tjekket INDE i transaktionen."""
    from core.runtime.db_agent_lease import _parse, _scope

    sc = _scope.get()
    if sc is None:
        return                              # ingen lease i scope (legacy / test) - intet at fence mod
    if sc["lost"].is_set() or sc["assignment_id"] != assignment_id:
        raise ContractError("LEASE_LOST", f"workerens lease for {assignment_id} er ikke gaeldende")
    row = conn.execute("SELECT fencing_token, state, lease_until FROM agent_leases WHERE assignment_id=?",
                       (assignment_id,)).fetchone()
    if not (row and row["state"] == "held" and row["fencing_token"] == sc["token"]
            and _parse(row["lease_until"]) > datetime.now(UTC)):
        sc["lost"].set()
        raise ContractError("LEASE_LOST", f"workerens lease for {assignment_id} er udloebet eller overtaget")


#: Run- og providerstatus naar arbejdet IKKE genstartes. Fjerde akse, holdt adskilt fra
#: aarsagen: en annulleret koersel har en ANNULLERET provider — ikke en fejlet en.
#: ``not_called`` betyder at provideren aldrig kom til at arbejde (miljoefejl, ukendt aarsag).
_LUK_UDEN_GENSTART: dict[str, tuple[str, str]] = {
    "CANCELLED": ("cancelled", "cancelled"),
    "APPROVAL_PENDING": ("waiting", "parked"),
    "LEASE_LOST": ("failed", "rejected"),
    "OUTCOME_UNKNOWN": ("failed", "unknown"),
    "WORKTREE_UNAVAILABLE": ("failed", "not_called"),
    UNKNOWN_CODE: ("failed", "not_called"),
}


def _luk_uden_genstart(*, from_run_id: str, aarsag: Fejlaarsag, reason: str) -> None:
    """Luk forsoeget med den OBSERVEREDE aarsag — og opret INTET successor-run.

    Fire akser, adskilt: aarsagen er ``aarsag.kode``, laget er ``aarsag.fase``, beslutningen
    er «intet genstart», og run/provider-status beskriver hvad der faktisk skete. Der skrives
    ingen artefakt: et forsoeg der ikke svigtede paa modellen skal ikke have et
    ``failed_attempt``-manifest der paastaar det.
    """
    status, provider = _LUK_UDEN_GENSTART.get(aarsag.kode, ("failed", "not_called"))
    now = _now_iso()
    conn = _conn()
    cur = conn.execute(
        "UPDATE agent_runs SET status=?, failure_reason=?, error_phase=?, error_code=?, "
        "provider_status=?, finished_at=?, updated_at=? WHERE run_id=?",
        (status, str(reason or "")[:300], aarsag.fase, aarsag.kode, provider, now, now, from_run_id))
    if cur.rowcount == 0:
        raise ContractError("INVALID_SCOPE", f"runnet {from_run_id} findes ikke")
    conn.commit()


def begin_failover_attempt(*, from_run_id: str, decision: dict[str, Any], reason: str,
                           kode: str = "", modelkald: bool = True) -> dict[str, Any]:
    """Luk det svigtede forsoeg med en fejlpost og aabn det naeste (nyt ``run_id``, ``attempt_no`` + 1).

    ``decision`` er rutebeslutningen for det nye forsoeg (``provider``/``model``/``route_source``).
    ``kode`` er kildens strukturerede fejlkode naar den findes (``WorkerError.code``).

    ``modelkald`` er som udgangspunkt SAND, fordi funktionen ER model-failover-stien: dens
    eneste produktionskalder kommer fra ``except ModelCallFailed``, saa vi VED at det var et
    modelkald der svigtede. Det er ikke det samme som «en ukendt aarsag» — en aarsag vi ikke
    kan genkende bliver ``UNKNOWN`` naar ``modelkald`` er falsk, og en ukendt aarsag
    genstarter ikke arbejdet.

    Genstartes arbejdet ikke (en annullering, en mistet lease, en ukendt aarsag), lukkes
    forsoeget med den observerede aarsag og ``ContractError`` rejses — der oprettes INTET
    successor-run. Returnerer ``{"run_id", "attempt_no", "failed_run_id", "assignment_id",
    "route_attempt"}``."""
    from core.runtime import db_agent_route as route

    # De fire akser: aarsagen og laget kommer fra `klassificer`, BESLUTNINGEN eksekveres
    # her, og run-/providerstatus saettes af den vej der vaelges.
    aarsag = klassificer(reason, kode=kode, modelkald=modelkald)

    # Strukturen tjekkes FOER beslutningen, saa et afsluttet assignment giver
    # INVALID_TRANSITION og ikke «ukendt aarsag». Transaktionen nedenfor gentjekker det
    # samme under laas — dette er kun raekkefoelgen, ikke sandheden.
    _chk = _conn().execute(
        "SELECT r.status AS rstatus, r.assignment_id AS aid, a.status AS astatus "
        "FROM agent_runs r LEFT JOIN agent_assignments a ON a.assignment_id = r.assignment_id "
        "WHERE r.run_id=?", (from_run_id,)).fetchone()
    if _chk is None or not _chk["aid"]:
        raise ContractError("INVALID_SCOPE", "runnet findes ikke eller har intet assignment")
    if _chk["astatus"] not in ASSIGNMENT_OPEN:
        raise ContractError("INVALID_TRANSITION", f"assignmentet er {_chk['astatus'] or 'ukendt'}")
    if _chk["rstatus"] not in _RUN_OPEN:
        raise ContractError("INVALID_TRANSITION", f"{from_run_id} er allerede afsluttet eller afloest")
    if not aarsag.genstart:
        _luk_uden_genstart(from_run_id=from_run_id, aarsag=aarsag, reason=reason)
        raise ContractError(aarsag.kode,
                            f"arbejdet genstartes ikke gennem failover: {str(reason or '')[:200]}")

    # H4 (7/12-2026): et nyt forsoeg maa ikke faa det FULDE budget igen. Tjekket ligger FOER
    # transaktionen, saa en afvisning efterlader praecis den tilstand den kom fra — samme
    # kontrakt som LEASE_LOST: intet skiftede.
    _pre = _conn().execute("SELECT assignment_id FROM agent_runs WHERE run_id=?", (from_run_id,)).fetchone()
    if _pre is not None and _pre["assignment_id"]:
        _adm = retry_admission(str(_pre["assignment_id"]))
        if _adm["admission"] == "deny":
            raise ContractError(BUDGET_CODE, str(_adm["reason"]))

    conn = _conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        old = conn.execute("SELECT * FROM agent_runs WHERE run_id=?", (from_run_id,)).fetchone()
        if old is None or not old["assignment_id"]:
            raise ContractError("INVALID_SCOPE", "runnet findes ikke eller har intet assignment")
        aid = old["assignment_id"]
        a = conn.execute("SELECT status, owner_user_id FROM agent_assignments WHERE assignment_id=?",
                         (aid,)).fetchone()
        if a is None or a["status"] not in ASSIGNMENT_OPEN:
            raise ContractError("INVALID_TRANSITION", f"assignmentet er {a['status'] if a else 'ukendt'}")
        _fence(conn, aid)
        last = conn.execute("SELECT run_id, attempt_no FROM agent_runs WHERE assignment_id=? "
                            "ORDER BY attempt_no DESC LIMIT 1", (aid,)).fetchone()
        if last["run_id"] != from_run_id or old["status"] not in _RUN_OPEN:
            raise ContractError("INVALID_TRANSITION", f"{from_run_id} er allerede afsluttet eller afloest")
        now = _now_iso()
        new_id = f"run-{uuid.uuid4().hex[:16]}"
        attempt_no = int(last["attempt_no"]) + 1
        conn.execute("UPDATE agent_runs SET status='failed', failure_reason=?, error_phase=?, "
                     "error_code=?, provider_status='failed', finished_at=?, updated_at=? WHERE run_id=?",
                     (str(reason or "")[:300], aarsag.fase, aarsag.kode, now, now, from_run_id))
        conn.execute(
            "INSERT INTO agent_runs (run_id, agent_id, status, execution_mode, provider, model, "
            "input_summary, input_payload_json, started_at, created_at, updated_at, assignment_id, "
            "owner_user_id, attempt_no, policy_hash, policy_json) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (new_id, old["agent_id"], "running", old["execution_mode"], decision["provider"],
             decision["model"], old["input_summary"], old["input_payload_json"], now, now, now, aid,
             a["owner_user_id"], attempt_no, old["policy_hash"], old["policy_json"]))
        conn.execute(
            "INSERT OR REPLACE INTO agent_run_prompts (run_id, assignment_id, agent_id, owner_user_id, "
            "delegation_version, role_version, layer_digests_json, effective_text, provider, model, "
            "tool_names_json, tool_schema_sha256, created_at) "
            "SELECT ?, assignment_id, agent_id, owner_user_id, delegation_version, role_version, "
            "layer_digests_json, effective_text, ?, ?, tool_names_json, tool_schema_sha256, ? "
            "FROM agent_run_prompts WHERE run_id=?", (new_id, decision["provider"], decision["model"],
                                                      now, from_run_id))
        n = conn.execute("SELECT COALESCE(MAX(attempt),0)+1 FROM agent_route_decisions WHERE assignment_id=?",
                         (aid,)).fetchone()[0]
        route.record_decision(assignment_id=aid, agent_id=old["agent_id"], owner_user_id=a["owner_user_id"],
                              decision=dict(decision, run_id=new_id, failed_run_id=from_run_id),
                              attempt=int(n), conn=conn)
        conn.execute("UPDATE agent_registry SET provider=?, model=? WHERE agent_id=?",
                     (decision["provider"], decision["model"], old["agent_id"]))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    _write_failed_attempt_artifact(agent_id=old["agent_id"], run_id=from_run_id, assignment_id=aid,
                                   owner=a["owner_user_id"], reason=reason, successor=new_id,
                                   attempt_no=int(last["attempt_no"]), kode=aarsag.kode,
                                   fase=aarsag.fase)
    return {"run_id": new_id, "attempt_no": attempt_no, "failed_run_id": from_run_id,
            "assignment_id": aid, "route_attempt": int(n)}


def _write_failed_attempt_artifact(*, agent_id: str, run_id: str, assignment_id: str, owner: str,
                                   reason: str, successor: str, attempt_no: int,
                                   kode: str = FAILOVER_CODE, fase: str = "model") -> None:
    """``result.json`` for det svigtede forsoeg, saa manifestet viser det. Bedste indsats: en manglende
    artefakt aendrer aldrig failoveret - DB-fejlposten ovenfor er sandheden.

    ``kode``/``fase`` kommer fra :func:`aarsag_klassifikation`, saa artefakten siger det SAMME som
    DB-fejlposten. Ellers ville de to kilder pege paa hver sin aarsag.
    """
    import json

    try:
        from core.runtime import db_agent_artifacts as art
        art.write_artifact(
            agent_id=agent_id, run_id=run_id, name="result.json", assignment_id=assignment_id,
            owner_user_id=owner,
            data=json.dumps({"status": "failed_attempt", "attempt_no": attempt_no, "run_id": run_id,
                             "error_phase": fase, "error_code": kode, "reason": reason[:300],
                             "successor_run_id": successor, "terminal": False},
                            ensure_ascii=False, indent=2))
    except Exception:
        logger.warning("artefakt for svigtet forsoeg %s kunne ikke gemmes", run_id, exc_info=True)


def live_run_id(run_id: str) -> str:
    """Foelg failover-kaeden fra ``run_id`` til det forsoeg der koerer nu. Et run der ikke er afloest af et
    failover (ogsaa et der er afsluttet af andre grunde) returneres uaendret."""
    rid = str(run_id or "")
    if not rid:
        return rid
    conn = _conn()
    for _ in range(16):                                    # kaeden er kort; loftet beskytter mod en cyklus
        row = conn.execute("SELECT assignment_id, attempt_no, error_code FROM agent_runs WHERE run_id=?",
                           (rid,)).fetchone()
        if row is None or not row["assignment_id"] or row["error_code"] != FAILOVER_CODE:
            return rid
        nxt = conn.execute("SELECT run_id FROM agent_runs WHERE assignment_id=? AND attempt_no=?",
                           (row["assignment_id"], int(row["attempt_no"]) + 1)).fetchone()
        if nxt is None:
            return rid
        rid = nxt["run_id"]
    return rid


def attempts_for_assignment(assignment_id: str) -> list[dict[str, Any]]:
    rows = _conn().execute("SELECT run_id, attempt_no, status, provider, model, error_phase, error_code, "
                           "failure_reason FROM agent_runs WHERE assignment_id=? ORDER BY attempt_no",
                           (assignment_id,)).fetchall()
    return [_row(r) for r in rows]
