"""Varige approvals til agenters handlinger (agent-contract-v1 F4a, spec 8.2).

Naar en agent vil udfoere en handling der kraever godkendelse, stopper den FOER vaerktoejskaldet og her
oprettes en varig approval: ``approval_id``, autentificeret ejer, oprindelsessession, parent-/agent-/
assignment-/run-id, target, det konkrete vaerktoej, normaliserede argumenter (sikker visning), en
digest af netop dette kald, risikoklasse og udloebstid.

Reglerne, som tabellen haandhaever (ikke en prompt):

* Kun et MENNESKE kan afgoere (``actor_kind == "human"``), og kun assignmentets ejer eller platformens
  ejer. Jarvis, en agent, en model eller et andet barn kan det aldrig - et forsoeg afvises og auditeres.
* En beslutning bindes til DEN ene ``approval_id`` og kaldets noejagtige digest. Er argumenterne
  aendret siden anmodningen, passer digesten ikke, og der skal bruges en NY approval.
* Den bruges HOEJST EN GANG: ``consume`` er en atomisk overgang ``approved -> consumed`` paa digest.
* Afslag, udloeb og annullering er endelige; samme handling (samme digest) kan ikke anmodes igen i
  samme assignment - heller ikke via et andet vaerktoej eller en anden klient, fordi digesten dækker
  vaerktoej + argumenter + target.
* Alt ligger i DB, saa en genstart rekonstruerer ventende approvals uden at genudfoere noget.

Inde i en BEGIN IMMEDIATE bruges KUN den medgivne ``conn`` - ``connect()`` ruller en aaben
transaktion tilbage hvis den kaldes igen paa traaden.
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from core.runtime.db_agent_contract import ContractError, _conn, _now_iso, _require, _row
from core.runtime.db_agent_integration_alias import IntegrationAlias, registered_owner

logger = logging.getLogger(__name__)

APPROVAL_TTL = timedelta(hours=48)               # §12.3: menneskelig approval højst 48 timer
SAFE_VIEW_LIMIT = 2000
HUMAN = "human"

PENDING, APPROVED, DENIED, EXPIRED, CONSUMED, CANCELLED = (
    "pending", "approved", "denied", "expired", "consumed", "cancelled")
FINAL = (DENIED, EXPIRED, CONSUMED, CANCELLED)


def ensure_approval_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_approvals (
            approval_id TEXT PRIMARY KEY,
            kind TEXT NOT NULL DEFAULT 'tool_call',
            owner_user_id TEXT NOT NULL,
            origin_session_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            assignment_id TEXT NOT NULL,
            run_id TEXT NOT NULL DEFAULT '',
            parent_agent_id TEXT NOT NULL DEFAULT '',
            parent_run_id TEXT NOT NULL DEFAULT '',
            target TEXT NOT NULL DEFAULT 'runtime-container',
            tool_name TEXT NOT NULL,
            arguments_json TEXT NOT NULL DEFAULT '{}',
            safe_view TEXT NOT NULL DEFAULT '',
            args_digest TEXT NOT NULL,
            risk_class TEXT NOT NULL DEFAULT 'write',
            requested_by TEXT NOT NULL DEFAULT 'agent',
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            decided_at TEXT NOT NULL DEFAULT '',
            decided_by TEXT NOT NULL DEFAULT '',
            decision_note TEXT NOT NULL DEFAULT '',
            consumed_at TEXT NOT NULL DEFAULT '',
            announced_at TEXT NOT NULL DEFAULT '',
            wake_task_id TEXT NOT NULL DEFAULT ''
        )
        """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_approvals_owner "
                 "ON agent_approvals(owner_user_id, status, origin_session_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_approvals_assignment "
                 "ON agent_approvals(assignment_id, args_digest)")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_checkpoints (
            checkpoint_id TEXT PRIMARY KEY,
            assignment_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            owner_user_id TEXT NOT NULL,
            run_id TEXT NOT NULL,
            approval_id TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'parked',
            created_at TEXT NOT NULL,
            resumed_at TEXT NOT NULL DEFAULT ''
        )
        """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_checkpoints_assignment "
                 "ON agent_checkpoints(assignment_id, status)")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_integration_reviews (
            review_id TEXT PRIMARY KEY,
            builder_assignment_id TEXT NOT NULL,
            reviewer_assignment_id TEXT NOT NULL,
            diff_sha256 TEXT NOT NULL,
            verdict TEXT NOT NULL,
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
        """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_integration_reviews_builder "
                 "ON agent_integration_reviews(builder_assignment_id, diff_sha256)")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_review_basis (
            reviewer_assignment_id TEXT PRIMARY KEY,
            builder_assignment_id TEXT NOT NULL,
            builder_run_id TEXT NOT NULL DEFAULT '',
            diff_sha256 TEXT NOT NULL,
            requirements_sha256 TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
        """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_review_basis_builder "
                 "ON agent_review_basis(builder_assignment_id, diff_sha256)")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_approval_audit (
            audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
            approval_id TEXT NOT NULL,
            event TEXT NOT NULL,
            actor TEXT NOT NULL DEFAULT '',
            detail TEXT NOT NULL DEFAULT '',
            at TEXT NOT NULL
        )
        """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_approval_audit_by_approval "
                 "ON agent_approval_audit(approval_id, event)")


def freeze_review_basis(*, reviewer_assignment_id: str, builder_assignment_id: str,
                        builder_run_id: str = "", diff_sha256: str, requirements_sha256: str = "") -> dict[str, Any]:
    """Bind en reviewers kommende dom til den revision den FAKTISK fik udleveret (F05, 14/12-2026).

    ``record_review`` harhede den NUVÆRENDE worktree ved domsregistrering. Ændrede worktree'en
    sig mellem udleveringen og dommen, blev dommen bundet til en revision revieweren aldrig
    så — og integrationen kunne godkendes på den. Her fryses hashen i DISPATCH-øjeblikket.
    """
    conn = _conn()
    conn.execute(
        "INSERT OR REPLACE INTO agent_review_basis "
        "(reviewer_assignment_id, builder_assignment_id, builder_run_id, diff_sha256, "
        "requirements_sha256, created_at) VALUES (?,?,?,?,?,?)",
        (reviewer_assignment_id, builder_assignment_id, builder_run_id, diff_sha256,
         requirements_sha256, _now_iso()))
    conn.commit()
    return {"status": "ok", "reviewer_assignment_id": reviewer_assignment_id, "diff_sha256": diff_sha256}


def get_review_basis(*, reviewer_assignment_id: str) -> dict[str, Any] | None:
    """Den frosne revision en reviewer fik udleveret, eller None (legacy uden dokumenteret binding)."""
    r = _conn().execute("SELECT * FROM agent_review_basis WHERE reviewer_assignment_id=?",
                        (reviewer_assignment_id,)).fetchone()
    return dict(r) if r is not None else None


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _audit(conn: sqlite3.Connection, approval_id: str, event: str, actor: str = "", detail: str = "") -> None:
    conn.execute("INSERT INTO agent_approval_audit (approval_id, event, actor, detail, at) VALUES (?,?,?,?,?)",
                 (approval_id, event, actor, detail[:300], _now_iso()))


def normalize_arguments(arguments: dict[str, Any] | None) -> dict[str, Any]:
    """Kaldets argumenter UDEN serverens egne ``_runtime_*``-felter (de er ikke en del af handlingen)."""
    return {k: v for k, v in (arguments or {}).items() if not str(k).startswith("_")}


def invocation_digest(*, tool_name: str, arguments: dict[str, Any] | None, target: str,
                      assignment_id: str) -> str:
    """Digest af netop dette kald: vaerktoej + normaliserede argumenter + target + assignment."""
    blob = json.dumps({"tool": tool_name, "args": normalize_arguments(arguments), "target": target,
                       "assignment": assignment_id}, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def safe_view(tool_name: str, arguments: dict[str, Any] | None) -> str:
    """Hvad et menneske ser i kortet: redigerede (hemmeligheder) og afkortede argumenter."""
    try:
        from core.services.secret_redaction import redact
    except Exception:
        logger.warning("secret_redaction utilgaengelig - sikker visning udelades", exc_info=True)
        return f"{tool_name}(<argumenter skjult>)"
    text = json.dumps(normalize_arguments(arguments), ensure_ascii=False, sort_keys=True, default=str)
    return redact(f"{tool_name}({text})")[:SAFE_VIEW_LIMIT]


def _row_or_none(conn: sqlite3.Connection, approval_id: str) -> dict[str, Any] | None:
    return _row(conn.execute("SELECT * FROM agent_approvals WHERE approval_id=?", (approval_id,)).fetchone())


def get(*, approval_id: str) -> dict[str, Any] | None:
    return _row_or_none(_conn(), approval_id)


def get_for_owner(*, owner_user_id: str, approval_id: str) -> dict[str, Any] | None:
    r = get(approval_id=approval_id)
    return r if r and r["owner_user_id"] == owner_user_id else None


def request(*, owner_user_id: str, origin_session_id: str, assignment_id: str, tool_name: str,
            arguments: dict[str, Any] | None, run_id: str = "", risk_class: str = "write",
            requested_by: str = "agent", kind: str = "tool_call", ttl: timedelta = APPROVAL_TTL,
            now: datetime | None = None, _integration_alias: IntegrationAlias | None = None) -> dict[str, Any]:
    """Opret (eller genfind) en ventende approval. Idempotent paa (assignment, digest): samme kald giver
    samme post. Et tidligere AFSLAG for samme digest afviser anmodningen (``POLICY_DENIED``)."""
    owner = _require(owner_user_id, "owner_user_id")
    session = _require(origin_session_id, "origin_session_id")
    t = now or datetime.now(UTC)
    conn = _conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        if _integration_alias is not None:
            if (kind, tool_name, requested_by, risk_class) != ("integration", "integrate_worktree", "jarvis", "integration"):
                raise ContractError("INVALID_SCOPE", "ejeralias gaelder kun en integrationsanmodning")
            owner = registered_owner(conn, _integration_alias, owner, session, assignment_id)
        a = conn.execute("SELECT agent_id, parent_agent_id, parent_run_id, target, owner_user_id, "
                         "origin_session_id, status FROM agent_assignments WHERE assignment_id=?",
                         (assignment_id,)).fetchone()
        if a is None or a["owner_user_id"] != owner or a["origin_session_id"] != session:
            raise ContractError("INVALID_SCOPE", "assignment tilhoerer ikke ejer/session")
        if a["status"] in ("completed", "failed", "cancelled", "timed_out") and kind not in (
            "integration",
            "integration_recovery",
            "baseline_authorization",
        ):
            raise ContractError("INVALID_TRANSITION", "assignmentet er afsluttet")
        digest = invocation_digest(tool_name=tool_name, arguments=arguments, target=a["target"],
                                   assignment_id=assignment_id)
        prior = conn.execute("SELECT * FROM agent_approvals WHERE assignment_id=? AND args_digest=? "
                             "ORDER BY created_at DESC", (assignment_id, digest)).fetchall()
        for p in prior:
            if p["status"] == DENIED:
                _audit(conn, p["approval_id"], "re-request refused", "system", "samme handling blev afvist")
                conn.commit()
                raise ContractError("POLICY_DENIED", "samme handling er afvist for dette assignment")
        for p in prior:
            if p["status"] in (PENDING, APPROVED) and _parse(p["expires_at"]) > t:
                conn.rollback()
                return dict(p)
        aid = f"appr-{uuid.uuid4().hex[:16]}"
        conn.execute(
            "INSERT INTO agent_approvals (approval_id, kind, owner_user_id, origin_session_id, agent_id, "
            "assignment_id, run_id, parent_agent_id, parent_run_id, target, tool_name, arguments_json, "
            "safe_view, args_digest, risk_class, requested_by, status, created_at, expires_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'pending', ?, ?)",
            (aid, kind, owner, session, a["agent_id"], assignment_id, run_id, a["parent_agent_id"],
             a["parent_run_id"], a["target"], tool_name,
             json.dumps(normalize_arguments(arguments), ensure_ascii=False, default=str),
             safe_view(tool_name, arguments), digest, risk_class, requested_by, _iso(t), _iso(t + ttl)))
        _audit(conn, aid, "requested", requested_by, f"{tool_name} {digest[:12]}")
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return get(approval_id=aid) or {}


def _authorized(actor_user_id: str, owner_user_id: str) -> bool:
    if actor_user_id and actor_user_id == owner_user_id:
        return True
    try:
        from core.identity.owner_resolver import owner_user_id as platform_owner
        po = str(platform_owner() or "").strip()
        return bool(po) and actor_user_id == po
    except Exception:
        logger.warning("platformens ejer kunne ikke afgoeres - kun assignmentets ejer maa afgoere", exc_info=True)
        return False


def decide(*, approval_id: str, decision: str, actor_user_id: str, actor_kind: str, digest: str,
           note: str = "", now: datetime | None = None, actor_session_id: str = "") -> dict[str, Any]:
    """Afgoer EN approval. ``approve``/``deny``. Atomisk: to samtidige afgoerelser giver én vinder.

    ``actor_session_id`` (14/10-2026) er den session anmodningen kom fra. Er den oplyst og ikke den
    approvalen blev foedt i (``origin_session_id``), afvises afgoerelsen: en godkendelse der svarer paa
    noget i EN session maa ikke kunne trykkes fra en ANDEN. Er den tom, baeres identiteten alene af
    ``actor_user_id``, som allerede er tjekket mod ejeren nedenfor.
    """
    if decision not in ("approve", "deny"):
        raise ContractError("INVALID_TRANSITION", decision)
    t = now or datetime.now(UTC)
    conn = _conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        r = _row_or_none(conn, approval_id)
        if r is None:
            raise ContractError("INVALID_SCOPE", "ukendt approval")
        if actor_kind != HUMAN:
            _audit(conn, approval_id, "refused: ikke et menneske", f"{actor_kind}:{actor_user_id}")
            conn.commit()
            raise ContractError("POLICY_DENIED", "kun et menneske kan afgoere en approval")
        if not _authorized(str(actor_user_id or "").strip(), r["owner_user_id"]):
            _audit(conn, approval_id, "refused: uautoriseret", f"{actor_kind}:{actor_user_id}")
            conn.commit()
            raise ContractError("POLICY_DENIED", "aktoeren maa ikke afgoere denne approval")
        oplyst = str(actor_session_id or "").strip()
        if oplyst and oplyst != str(r["origin_session_id"] or "").strip():
            _audit(conn, approval_id, "refused: forkert session", f"{actor_kind}:{actor_user_id}:{oplyst}")
            conn.commit()
            raise ContractError("POLICY_DENIED", "approvalen tilhoerer en anden session")
        if r["status"] == PENDING and _parse(r["expires_at"]) <= t:
            conn.execute("UPDATE agent_approvals SET status='expired' WHERE approval_id=? AND status='pending'",
                         (approval_id,))
            _audit(conn, approval_id, "expired", "system", "udloebet foer afgoerelse")
            conn.commit()
            raise ContractError("EXPIRED", "approval er udloebet")
        if r["status"] != PENDING:
            conn.rollback()
            raise ContractError("INVALID_TRANSITION", f"approval er {r['status']}")
        if not digest or digest != r["args_digest"]:
            _audit(conn, approval_id, "refused: digest passer ikke", f"human:{actor_user_id}")
            conn.commit()
            raise ContractError("INVALID_SCOPE", "digest passer ikke - handlingen er aendret, ny approval kraeves")
        new = APPROVED if decision == "approve" else DENIED
        conn.execute("UPDATE agent_approvals SET status=?, decided_at=?, decided_by=?, decision_note=? "
                     "WHERE approval_id=? AND status='pending'", (new, _iso(t), actor_user_id, note[:300], approval_id))
        _audit(conn, approval_id, new, f"human:{actor_user_id}", note)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return get(approval_id=approval_id) or {}


#: Vaerdien i ``parent_agent_id`` naar JARVIS selv startede agenten (maalt 14/10-2026: alle
#: levende assignments og approvals baerer den). Det er den eneste parent der maa afgoeres
#: uden et menneske imellem.
PARENT = "jarvis"

#: Den ENE ``kind`` Jarvis maa afgoere. ``integration`` er udeladt MED VILJE - se nedenfor.
PARENT_KINDS: Final[frozenset[str]] = frozenset({"tool_call"})


def decide_as_parent(*, approval_id: str, decision: str, digest: str, note: str = "",
                     now: datetime | None = None) -> dict[str, Any]:
    """Afgoer en approval for en agent JARVIS selv har startet - uden et menneske imellem.

    ## Hvorfor vejen findes (14/10-2026)

    ``decide`` kraever ``actor_kind == "human"``, og DET KRAV BESTAAR: Jarvis maa ikke godkende
    sine EGNE handlinger, og en model maa ikke godkende noget som helst. Men en agent han selv
    har startet er ikke hans egen handling - den er hans uddelegering, inden for hans egen
    politik. Uden denne vej gik hver uddelegering i staa bag en totrinskode.

    ## Graensen - to krav, begge noedvendige

    * ``parent_agent_id == PARENT``: agenten blev startet af Jarvis. En agent startet af en
      anden agent, eller en legacy-agent uden parent, falder udenfor.
    * ``kind in PARENT_KINDS``: agentens EGET vaerktoejskald. ``kind == "integration"`` er en
      aendring af HUSETS kode - den er ikke agentens handling, og den kraever stadig Bjorns
      haand. Det er praecis den graense ``test_jarvis_cannot_approve_his_own_integration_request``
      vogter, og den staar.

    ## Hvem kan kalde den

    Service-laget, som kun Jarvis' eget vaerktoejssaet naar. Den er ikke i en agents
    vaerktoejer: en agent kan ikke fjerne sin egen bremse ved at kalde den her - og selv hvis
    den naaede frem, ville ``kind``-kravet begraense den til agentens eget vaerktoejskald,
    ikke til husets kode.

    ## Hvad den IKKE arver fra ``decide``

    Ingen ``actor_user_id`` og intet ejerskabskrav: Jarvis er ikke en bruger, og det er hele
    pointen. Autorisationen er ``parent_agent_id``, ikke en identitet i ``users``.
    """
    if decision not in ("approve", "deny"):
        raise ContractError("INVALID_TRANSITION", decision)
    t = now or datetime.now(UTC)
    conn = _conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        r = _row_or_none(conn, approval_id)
        if r is None:
            raise ContractError("INVALID_SCOPE", "ukendt approval")
        parent = str(r.get("parent_agent_id") or "").strip()
        kind = str(r.get("kind") or "").strip()
        if parent != PARENT:
            _audit(conn, approval_id, "refused: ikke Jarvis' agent", f"parent={parent or '(tom)'}")
            conn.commit()
            raise ContractError("POLICY_DENIED", "agenten blev ikke startet af Jarvis")
        if kind not in PARENT_KINDS:
            _audit(conn, approval_id, "refused: husets kode kraever mennesket", f"kind={kind}")
            conn.commit()
            raise ContractError("POLICY_DENIED", "en aendring af husets kode kraever Bjorns godkendelse")
        if r["status"] == PENDING and _parse(r["expires_at"]) <= t:
            conn.execute("UPDATE agent_approvals SET status='expired' WHERE approval_id=? AND status='pending'",
                         (approval_id,))
            _audit(conn, approval_id, "expired", "system", "udloebet foer afgoerelse")
            conn.commit()
            raise ContractError("EXPIRED", "approval er udloebet")
        if r["status"] != PENDING:
            conn.rollback()
            raise ContractError("INVALID_TRANSITION", f"approval er {r['status']}")
        if not digest or digest != r["args_digest"]:
            _audit(conn, approval_id, "refused: digest passer ikke", f"parent:{PARENT}")
            conn.commit()
            raise ContractError("INVALID_SCOPE", "digest passer ikke - handlingen er aendret, ny approval kraeves")
        new = APPROVED if decision == "approve" else DENIED
        conn.execute("UPDATE agent_approvals SET status=?, decided_at=?, decided_by=?, decision_note=? "
                     "WHERE approval_id=? AND status='pending'", (new, _iso(t), PARENT, note[:300], approval_id))
        _audit(conn, approval_id, new, f"parent:{PARENT}", note)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return get(approval_id=approval_id) or {}


def decide_by_policy(*, approval_id: str, digest: str, policy: str, evidence: str,
                     review_id: str = "", now: datetime | None = None) -> dict[str, Any]:
    """Approve ONE ``integration`` approval under the standing owner policy — not as the owner.

    The preconditions (mandate, independent review on this diff, green tests, no
    protected paths) are verified by ``agent_integration_policy`` BEFORE this is
    called; this function enforces what only the store can enforce atomically:
    parent is Jarvis, kind is integration, digest matches, still pending, the tested review is still the latest positive
    verdict on that diff, and NO
    other integration for the same repo is approved-but-unconsumed or in flight.
    ``decided_by`` is ``policy:...`` and never an owner id; the audit trail
    carries the evidence line.
    """
    t = now or datetime.now(UTC)
    conn = _conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        r = _row_or_none(conn, approval_id)
        if r is None:
            raise ContractError("INVALID_SCOPE", "ukendt approval")
        if str(r.get("kind") or "") != "integration":
            _audit(conn, approval_id, "refused: politik gælder kun integration", f"kind={r.get('kind')}")
            conn.commit()
            raise ContractError("POLICY_DENIED", "politikken gælder kun integration")
        if str(r.get("parent_agent_id") or "") != PARENT:
            _audit(conn, approval_id, "refused: ikke Jarvis' agent", f"parent={r.get('parent_agent_id')}")
            conn.commit()
            raise ContractError("POLICY_DENIED", "agenten blev ikke startet af Jarvis")
        if r["status"] == PENDING and _parse(r["expires_at"]) <= t:
            conn.execute("UPDATE agent_approvals SET status='expired' WHERE approval_id=? AND status='pending'",
                         (approval_id,))
            _audit(conn, approval_id, "expired", "system", "udloebet foer afgoerelse")
            conn.commit()
            raise ContractError("EXPIRED", "approval er udloebet")
        if r["status"] != PENDING:
            conn.rollback()
            raise ContractError("INVALID_TRANSITION", f"approval er {r['status']}")
        if not digest or digest != r["args_digest"]:
            _audit(conn, approval_id, "refused: digest passer ikke", f"policy:{policy}")
            conn.commit()
            raise ContractError("INVALID_SCOPE", "digest passer ikke - handlingen er aendret, ny approval kraeves")
        try:
            repo = json.loads(r["arguments_json"]).get("repo")
        except ValueError:
            repo = None
        for o in conn.execute(
                "SELECT approval_id, status, arguments_json FROM agent_approvals WHERE kind='integration' "
                "AND approval_id<>? AND (status='approved' OR (status='consumed' AND NOT EXISTS ("
                "SELECT 1 FROM agent_approval_audit x WHERE x.approval_id=agent_approvals.approval_id "
                "AND x.event IN ('integrated','failed'))))", (approval_id,)).fetchall():
            try:
                same = json.loads(o["arguments_json"]).get("repo") == repo
            except ValueError:
                same = True  # unreadable => assume overlap, fail closed
            if same:
                _audit(conn, approval_id, "refused: parallel integration", o["approval_id"])
                conn.commit()
                raise ContractError("POLICY_DENIED", f"en anden integration er i gang ({o['approval_id']})")
        # Recheck after the tests, under the same write lock as the decision.
        latest = conn.execute(
            "SELECT review_id, verdict FROM agent_integration_reviews "
            "WHERE builder_assignment_id=? AND diff_sha256=? "
            "ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (r["assignment_id"], json.loads(r["arguments_json"]).get("diff_sha256")),
        ).fetchone()
        if not review_id or not latest or latest["review_id"] != review_id or latest["verdict"] != "approved":
            _audit(conn, approval_id, "refused: review changed", f"policy:{policy}")
            conn.commit()
            raise ContractError("REVIEW_CHANGED", "reviewet er ændret eller mangler — vurder igen")
        conn.execute("UPDATE agent_approvals SET status=?, decided_at=?, decided_by=?, decision_note=? "
                     "WHERE approval_id=? AND status='pending'",
                     (APPROVED, _iso(t), f"policy:{policy}"[:120], evidence[:300], approval_id))
        _audit(conn, approval_id, APPROVED, f"policy:{policy}", evidence)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return get(approval_id=approval_id) or {}


def consume(*, approval_id: str, digest: str, now: datetime | None = None) -> bool:
    """Brug en godkendt approval. Atomisk ``approved -> consumed`` paa digest og foer udloeb - HOEJST EN
    gang. ``False`` hvis den allerede er brugt, udloebet, afvist eller digesten ikke passer."""
    t = now or datetime.now(UTC)
    conn = _conn()
    cur = conn.execute("UPDATE agent_approvals SET status='consumed', consumed_at=? WHERE approval_id=? "
                       "AND status='approved' AND args_digest=? AND expires_at > ?",
                       (_iso(t), approval_id, digest, _iso(t)))
    won = cur.rowcount == 1
    _audit(conn, approval_id, "consumed" if won else "consume refused", "runtime", digest[:12])
    conn.commit()
    return won


TERMINAL_EVENTS = ("integrated", "failed")


def record_terminal(*, approval_id: str, event: str, detail: str = "") -> bool:
    """Skriv den TERMINALE audit-post for en forbrugt approval (``integrated`` / ``failed``).

    Skriver aldrig i ``agent_approvals`` (autorisationen roeres ikke) og kun for en approval der er
    ``consumed``; hoejst én terminal post pr. approval. ``True`` hvis posten blev skrevet."""
    if event not in TERMINAL_EVENTS:
        raise ValueError(f"ukendt terminal event: {event}")
    conn = _conn()
    row = conn.execute("SELECT status FROM agent_approvals WHERE approval_id=?", (approval_id,)).fetchone()
    if row is None or row["status"] != "consumed":
        return False
    if conn.execute("SELECT 1 FROM agent_approval_audit WHERE approval_id=? AND event IN ('integrated','failed')",
                    (approval_id,)).fetchone():
        return False
    _audit(conn, approval_id, event, "runtime", detail)
    conn.commit()
    return True


def consumed_without_terminal(*, kind: str = "integration") -> list[dict[str, Any]]:
    """Forbrugte approvals uden ``integrated``/``failed`` - en tavs udeblivelse gjort synlig."""
    rows = _conn().execute(
        "SELECT a.approval_id, a.assignment_id, a.consumed_at FROM agent_approvals a WHERE a.status='consumed' "
        "AND a.kind=? AND NOT EXISTS (SELECT 1 FROM agent_approval_audit x WHERE x.approval_id=a.approval_id "
        "AND x.event IN ('integrated','failed')) ORDER BY a.consumed_at", (kind,)).fetchall()
    return [dict(r) for r in rows]


def expire_due(*, now: datetime | None = None) -> list[str]:
    """Udloeb ventende og ubrugte godkendte approvals der har overskredet fristen."""
    t = now or datetime.now(UTC)
    conn = _conn()
    due = [r["approval_id"] for r in conn.execute(
        "SELECT approval_id FROM agent_approvals WHERE status IN ('pending','approved') AND expires_at <= ?",
        (_iso(t),)).fetchall()]
    for aid in due:
        conn.execute("UPDATE agent_approvals SET status='expired' WHERE approval_id=? AND status IN "
                     "('pending','approved')", (aid,))
        _audit(conn, aid, "expired", "system", "frist overskredet")
    conn.commit()
    return due


def cancel_for_assignment(*, assignment_id: str, reason: str) -> list[str]:
    """Annuller ventende/ubrugte approvals for et assignment der er endt."""
    conn = _conn()
    ids = [r["approval_id"] for r in conn.execute(
        "SELECT approval_id FROM agent_approvals WHERE assignment_id=? AND status IN ('pending','approved')",
        (assignment_id,)).fetchall()]
    for aid in ids:
        conn.execute("UPDATE agent_approvals SET status='cancelled' WHERE approval_id=? AND status IN "
                     "('pending','approved')", (aid,))
        _audit(conn, aid, "cancelled", "system", reason)
    conn.commit()
    return ids


def list_for_owner(*, owner_user_id: str, status: str = "", origin_session_id: str = "",
                   limit: int = 50) -> list[dict[str, Any]]:
    """Ejerens approvals (aldrig en andens)."""
    owner = _require(owner_user_id, "owner_user_id")
    q, args = "SELECT * FROM agent_approvals WHERE owner_user_id=?", [owner]
    if status:
        q += " AND status=?"
        args.append(status)
    if origin_session_id:
        q += " AND origin_session_id=?"
        args.append(origin_session_id)
    q += " ORDER BY created_at DESC LIMIT ?"
    args.append(max(1, min(int(limit), 200)))
    return [_row(r) for r in _conn().execute(q, args).fetchall()]


def unannounced_pending(*, owner_user_id: str, origin_session_id: str) -> list[dict[str, Any]]:
    owner = _require(owner_user_id, "owner_user_id")
    session = _require(origin_session_id, "origin_session_id")
    return [_row(r) for r in _conn().execute(
        "SELECT * FROM agent_approvals WHERE owner_user_id=? AND origin_session_id=? AND status='pending' "
        "AND announced_at='' ORDER BY created_at", (owner, session)).fetchall()]


def claim_announcements(*, owner_user_id: str, origin_session_id: str) -> list[dict[str, Any]]:
    """Atomisk: markér ventende, endnu ikke omtalte approvals som omtalt og returnér dem. Hver approval
    omtales for parenten PRAECIS én gang (ellers ville den fylde hver runde)."""
    owner = _require(owner_user_id, "owner_user_id")
    session = _require(origin_session_id, "origin_session_id")
    conn = _conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        rows = conn.execute("SELECT * FROM agent_approvals WHERE owner_user_id=? AND origin_session_id=? "
                            "AND status='pending' AND announced_at='' ORDER BY created_at",
                            (owner, session)).fetchall()
        now = _now_iso()
        for r in rows:
            conn.execute("UPDATE agent_approvals SET announced_at=? WHERE approval_id=?", (now, r["approval_id"]))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return [dict(r) for r in rows]


def audit_trail(*, approval_id: str) -> list[dict[str, Any]]:
    return [_row(r) for r in _conn().execute(
        "SELECT event, actor, detail, at FROM agent_approval_audit WHERE approval_id=? ORDER BY audit_id",
        (approval_id,)).fetchall()]


# --- checkpoint: et parkeret barn kan genoptages praecis dér -------------------------------------------

def save_checkpoint(*, assignment_id: str, run_id: str, approval_id: str, payload: dict[str, Any]) -> str:
    """Gem barnets loekketilstand. Hoejst én parkeret checkpoint pr. assignment."""
    conn = _conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        a = conn.execute("SELECT agent_id, owner_user_id FROM agent_assignments WHERE assignment_id=?",
                         (assignment_id,)).fetchone()
        if a is None:
            raise ContractError("INVALID_SCOPE", "ukendt assignment")
        if conn.execute("SELECT 1 FROM agent_checkpoints WHERE assignment_id=? AND status='parked'",
                        (assignment_id,)).fetchone():
            raise ContractError("INVALID_TRANSITION", "assignmentet har allerede en parkeret checkpoint")
        cid = f"ckpt-{uuid.uuid4().hex[:16]}"
        conn.execute("INSERT INTO agent_checkpoints (checkpoint_id, assignment_id, agent_id, owner_user_id, "
                     "run_id, approval_id, payload_json, created_at) VALUES (?,?,?,?,?,?,?,?)",
                     (cid, assignment_id, a["agent_id"], a["owner_user_id"], run_id, approval_id,
                      json.dumps(payload, ensure_ascii=False, default=str), _now_iso()))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return cid


def parked_checkpoint(*, assignment_id: str) -> dict[str, Any] | None:
    r = _conn().execute("SELECT * FROM agent_checkpoints WHERE assignment_id=? AND status='parked'",
                        (assignment_id,)).fetchone()
    return _row(r)


def take_checkpoint(*, assignment_id: str) -> dict[str, Any] | None:
    """Atomisk ``parked -> resumed``: HOEJST EN genoptagelse pr. checkpoint. Returnerer
    ``{"payload", "approval_id", "run_id"}`` eller ``None``."""
    conn = _conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        r = conn.execute("SELECT * FROM agent_checkpoints WHERE assignment_id=? AND status='parked'",
                         (assignment_id,)).fetchone()
        if r is None:
            conn.rollback()
            return None
        conn.execute("UPDATE agent_checkpoints SET status='resumed', resumed_at=? WHERE checkpoint_id=?",
                     (_now_iso(), r["checkpoint_id"]))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return {"payload": json.loads(r["payload_json"]), "approval_id": r["approval_id"], "run_id": r["run_id"],
            "checkpoint_id": r["checkpoint_id"]}


def decided_parked() -> list[dict[str, Any]]:
    """Parkerede checkpoints hvis approval er afgjort (godkendt, afslaaet, udloebet eller annulleret) -
    de skal genoptages. Bruges af supervisoren, saa en beslutning ikke gaar tabt ved en genstart."""
    rows = _conn().execute(
        "SELECT c.assignment_id, c.agent_id, c.approval_id, a.status AS approval_status FROM agent_checkpoints c "
        "JOIN agent_approvals a ON a.approval_id = c.approval_id WHERE c.status='parked' "
        "AND a.status IN ('approved','denied','expired','cancelled')").fetchall()
    return [dict(r) for r in rows]
