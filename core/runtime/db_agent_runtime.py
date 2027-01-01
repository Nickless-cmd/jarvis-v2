"""Persistence for Jarvis' agent + council runtime cluster.

Split out of core/runtime/db.py per the boy-scout rule. Owns the schema for
the seven agent/council tables (agent_registry, agent_runs, agent_messages,
agent_tool_calls, agent_schedules, council_sessions, council_members) via the
lazily-invoked `_ensure_agent_runtime_tables`, plus all CRUD and the private
row-mapper helpers for the cluster. The ensure-function is called lazily by the
CRUD functions themselves (never by init_db), so the cluster is self-contained.
"""
from __future__ import annotations

import json
import sqlite3

from core.runtime.db_core import connect, _now_iso


def _ensure_agent_runtime_tables(conn: sqlite3.Connection) -> None:
    # Migrations for columns added after initial schema
    for col, col_type in [("max_turns", "INTEGER NOT NULL DEFAULT 0"),
                          ("turns_completed", "INTEGER NOT NULL DEFAULT 0"),
                          # Hvilken PROCES koerer agenten. Uden dette kan
                          # `recover_crashed_agents()` ikke skelne en
                          # foraeldreloes fra en agent der lever i den anden
                          # proces — og begge units koerer samme app.
                          ("runtime_owner", "TEXT NOT NULL DEFAULT ''")]:
        try:
            conn.execute(f"ALTER TABLE agent_registry ADD COLUMN {col} {col_type}")
        except sqlite3.OperationalError:
            pass  # column already exists

    # Raadssessioner skal ogsaa kunne sige HVEM der koerer runden. Uden det kan
    # opstarts-afregningen ikke skelne et raad hvis proces doede fra ét den
    # ANDEN proces deliberer paa lige nu. Alder duer ikke her: runder tager
    # 5-17 minutter (maalt), modsat jobs der topper paa 47 s.
    try:
        conn.execute("ALTER TABLE council_sessions ADD COLUMN "
                     "runtime_owner TEXT NOT NULL DEFAULT ''")
    except sqlite3.OperationalError:
        pass

    # Fase 9: hvad GJALDT der for koerslen. Foer havde agent_runs 19 kolonner
    # og ikke ét politik-felt — ingen koersel kunne bagefter sige hvilke
    # vaerktoejer den saa eller om bash var i sandkasse.
    # 27/10-2026: `_agent_run_row_to_dict` laeser fire kolonner som denne
    # funktion IKKE oprettede. Den LEVENDE base havde dem (lagt til med ALTER
    # andre steder), men en FRISK base gjorde ikke — og saa kastede
    # `row["artifact_path"]` IndexError, ikke KeyError. Schema-drift: en frisk
    # base skal kunne koere praecis den samme kode som den levende.
    for _c, _t in [("policy_hash", "TEXT NOT NULL DEFAULT ''"),
                   ("policy_json", "TEXT NOT NULL DEFAULT ''"),
                   ("assignment_id", "TEXT NOT NULL DEFAULT ''"),
                   ("artifact_path", "TEXT NOT NULL DEFAULT ''"),
                   ("error_code", "TEXT NOT NULL DEFAULT ''"),
                   ("error_phase", "TEXT NOT NULL DEFAULT ''")]:
        try:
            conn.execute(f"ALTER TABLE agent_runs ADD COLUMN {_c} {_t}")
        except sqlite3.OperationalError:  # kolonnen findes allerede — det forventede udfald
            pass

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_registry (
            agent_id TEXT PRIMARY KEY,
            parent_agent_id TEXT NOT NULL DEFAULT '',
            owner_agent_id TEXT NOT NULL DEFAULT 'jarvis',
            council_id TEXT NOT NULL DEFAULT '',
            kind TEXT NOT NULL DEFAULT 'subagent',
            role TEXT NOT NULL DEFAULT '',
            goal TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'planned',
            lane TEXT NOT NULL DEFAULT 'cheap',
            provider TEXT NOT NULL DEFAULT '',
            model TEXT NOT NULL DEFAULT '',
            system_prompt TEXT NOT NULL DEFAULT '',
            system_prompt_version TEXT NOT NULL DEFAULT 'v1',
            tool_policy TEXT NOT NULL DEFAULT 'none',
            allowed_tools_json TEXT NOT NULL DEFAULT '[]',
            persistent INTEGER NOT NULL DEFAULT 0,
            ttl_seconds INTEGER NOT NULL DEFAULT 0,
            schedule_json TEXT NOT NULL DEFAULT '{}',
            next_wake_at TEXT NOT NULL DEFAULT '',
            budget_tokens INTEGER NOT NULL DEFAULT 0,
            tokens_burned INTEGER NOT NULL DEFAULT 0,
            failure_count INTEGER NOT NULL DEFAULT 0,
            last_error TEXT NOT NULL DEFAULT '',
            context_json TEXT NOT NULL DEFAULT '{}',
            result_contract_json TEXT NOT NULL DEFAULT '{}',
            max_turns INTEGER NOT NULL DEFAULT 0,
            turns_completed INTEGER NOT NULL DEFAULT 0,
            runtime_owner TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            completed_at TEXT NOT NULL DEFAULT '',
            expired_at TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_agent_registry_status_updated
        ON agent_registry(status, updated_at DESC)
        """
    )
    # Indbakkens samlede oversigt læser de seneste agenter på tværs af status.
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_agent_registry_recent "
        "ON agent_registry(updated_at DESC, created_at DESC)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_runs (
            run_id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued',
            execution_mode TEXT NOT NULL DEFAULT 'solo-task',
            provider TEXT NOT NULL DEFAULT '',
            model TEXT NOT NULL DEFAULT '',
            input_summary TEXT NOT NULL DEFAULT '',
            output_summary TEXT NOT NULL DEFAULT '',
            input_payload_json TEXT NOT NULL DEFAULT '{}',
            output_payload_json TEXT NOT NULL DEFAULT '{}',
            started_at TEXT NOT NULL DEFAULT '',
            finished_at TEXT NOT NULL DEFAULT '',
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            cost_usd REAL NOT NULL DEFAULT 0,
            provider_status TEXT NOT NULL DEFAULT '',
            failure_reason TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_agent_runs_agent_created
        ON agent_runs(agent_id, created_at DESC)
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_messages (
            message_id TEXT PRIMARY KEY,
            thread_id TEXT NOT NULL DEFAULT '',
            run_id TEXT NOT NULL DEFAULT '',
            council_id TEXT NOT NULL DEFAULT '',
            agent_id TEXT NOT NULL DEFAULT '',
            peer_agent_id TEXT NOT NULL DEFAULT '',
            direction TEXT NOT NULL DEFAULT 'agent->jarvis',
            role TEXT NOT NULL DEFAULT 'assistant',
            content TEXT NOT NULL DEFAULT '',
            kind TEXT NOT NULL DEFAULT 'message',
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_agent_messages_thread_created
        ON agent_messages(thread_id, created_at ASC)
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_tool_calls (
            tool_call_id TEXT PRIMARY KEY,
            run_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            tool_name TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued',
            arguments_json TEXT NOT NULL DEFAULT '{}',
            result_preview TEXT NOT NULL DEFAULT '',
            started_at TEXT NOT NULL DEFAULT '',
            finished_at TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_agent_tool_calls_run_created
        ON agent_tool_calls(run_id, created_at DESC)
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_schedules (
            schedule_id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            schedule_kind TEXT NOT NULL DEFAULT 'manual',
            schedule_expr TEXT NOT NULL DEFAULT '',
            next_fire_at TEXT NOT NULL DEFAULT '',
            last_fire_at TEXT NOT NULL DEFAULT '',
            missed_run_policy TEXT NOT NULL DEFAULT 'fire-once',
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS council_sessions (
            council_id TEXT PRIMARY KEY,
            owner_agent_id TEXT NOT NULL DEFAULT 'jarvis',
            topic TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'forming',
            mode TEXT NOT NULL DEFAULT 'council',
            summary TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            finished_at TEXT NOT NULL DEFAULT '',
            runtime_owner TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS council_members (
            council_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT '',
            position_summary TEXT NOT NULL DEFAULT '',
            vote TEXT NOT NULL DEFAULT '',
            confidence TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            PRIMARY KEY (council_id, agent_id)
        )
        """
    )

    # 27/10-2026: kolonnerne tilfoejes IGEN her — efter tabellerne er oprettet.
    # Foerste pass (oeverst i funktionen) rammer kun en base hvor `agent_runs`
    # allerede findes; paa en FRISK base fejler hver ALTER med «no such table»
    # og bliver slugt, og saa oprettede CREATE TABLE kun de 19 oprindelige
    # kolonner. Resultatet var schema-drift: den LEVENDE base havde
    # `artifact_path`, en frisk gjorde ikke, og projiceringen kastede
    # IndexError. Maalt 27/10-2026.
    for _c, _t in [("policy_hash", "TEXT NOT NULL DEFAULT ''"),
                   ("policy_json", "TEXT NOT NULL DEFAULT ''"),
                   ("assignment_id", "TEXT NOT NULL DEFAULT ''"),
                   ("artifact_path", "TEXT NOT NULL DEFAULT ''"),
                   ("error_code", "TEXT NOT NULL DEFAULT ''"),
                   ("error_phase", "TEXT NOT NULL DEFAULT ''")]:
        try:
            conn.execute(f"ALTER TABLE agent_runs ADD COLUMN {_c} {_t}")
        except sqlite3.OperationalError:  # kolonnen findes allerede — det forventede udfald
            pass


def create_agent_registry_entry(
    *,
    agent_id: str,
    parent_agent_id: str = "",
    owner_agent_id: str = "jarvis",
    council_id: str = "",
    kind: str = "subagent",
    role: str = "",
    goal: str = "",
    status: str = "planned",
    lane: str = "cheap",
    provider: str = "",
    model: str = "",
    system_prompt: str = "",
    system_prompt_version: str = "v1",
    tool_policy: str = "none",
    allowed_tools_json: str = "[]",
    persistent: bool = False,
    ttl_seconds: int = 0,
    schedule_json: str = "{}",
    next_wake_at: str = "",
    budget_tokens: int = 0,
    tokens_burned: int = 0,
    max_turns: int = 0,
    turns_completed: int = 0,
    failure_count: int = 0,
    last_error: str = "",
    context_json: str = "{}",
    result_contract_json: str = "{}",
) -> dict[str, object]:
    """Insert a new row into agent_registry and return the stored entry as a dict.

    Ensures the cluster tables exist, writes one registry row (created_at/updated_at
    set to now), and re-reads it. Returns the row dict, or {} if the re-read fails.
    """
    now = _now_iso()
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        conn.execute(
            """
            INSERT INTO agent_registry (
                agent_id, parent_agent_id, owner_agent_id, council_id, kind, role, goal,
                status, lane, provider, model, system_prompt, system_prompt_version,
                tool_policy, allowed_tools_json, persistent, ttl_seconds, schedule_json,
                next_wake_at, budget_tokens, tokens_burned, max_turns, turns_completed,
                failure_count, last_error,
                context_json, result_contract_json, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                agent_id,
                parent_agent_id,
                owner_agent_id,
                council_id,
                kind,
                role,
                goal,
                status,
                lane,
                provider,
                model,
                system_prompt,
                system_prompt_version,
                tool_policy,
                allowed_tools_json,
                1 if persistent else 0,
                int(ttl_seconds),
                schedule_json,
                next_wake_at,
                int(budget_tokens),
                int(tokens_burned),
                int(max_turns),
                int(turns_completed),
                int(failure_count),
                last_error,
                context_json,
                result_contract_json,
                now,
                now,
            ),
        )
        conn.commit()
    return get_agent_registry_entry(agent_id) or {}


def get_agent_registry_entry(agent_id: str) -> dict[str, object] | None:
    """Return the agent_registry row for agent_id as a dict, or None if not found."""
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        row = conn.execute(
            "SELECT * FROM agent_registry WHERE agent_id = ? LIMIT 1",
            (agent_id,),
        ).fetchone()
    if row is None:
        return None
    return _agent_registry_row_to_dict(row)


def update_agent_registry_entry(
    agent_id: str,
    *,
    status: str | None = None,
    next_wake_at: str | None = None,
    schedule_json: str | None = None,
    tokens_burned_delta: int = 0,
    max_turns: int | None = None,
    turns_completed_delta: int = 0,
    failure_increment: int = 0,
    last_error: str | None = None,
    completed_at: str | None = None,
    expired_at: str | None = None,
) -> dict[str, object] | None:
    """Patch selected columns of one agent_registry row and return the updated dict.

    Only the non-None keyword args are written (updated_at is always bumped).
    tokens_burned_delta and failure_increment are applied as relative increments.
    Returns the re-read row dict, or None if agent_id does not exist.
    """
    fields: list[str] = ["updated_at = ?"]
    values: list[object] = [_now_iso()]
    if status is not None:
        fields.append("status = ?")
        values.append(status)
        # Stempl HVILKEN PROCES der koerer agenten, saa opstarts-fejningen
        # kan skelne en foraeldreloes fra en agent der lever i den ANDEN
        # proces — begge units koerer samme app. Terminal status rydder
        # maerket, saa en faerdig agent ikke slaeber en doed pid med sig.
        try:
            from core.services.process_identity import denne_proces
            fields.append("runtime_owner = ?")
            values.append(denne_proces()
                          if status in ("starting", "active", "blocked")
                          else "")
        except Exception:  # noqa: BLE001 — en ulaeselig proces-ejer maa ikke vaelte opdateringen
            pass
    if next_wake_at is not None:
        fields.append("next_wake_at = ?")
        values.append(next_wake_at)
    if schedule_json is not None:
        fields.append("schedule_json = ?")
        values.append(schedule_json)
    if tokens_burned_delta:
        fields.append("tokens_burned = tokens_burned + ?")
        values.append(int(tokens_burned_delta))
    if max_turns is not None:
        fields.append("max_turns = ?")
        values.append(int(max_turns))
    if turns_completed_delta:
        fields.append("turns_completed = turns_completed + ?")
        values.append(int(turns_completed_delta))
    if failure_increment:
        fields.append("failure_count = failure_count + ?")
        values.append(int(failure_increment))
    if last_error is not None:
        fields.append("last_error = ?")
        values.append(last_error)
    if completed_at is not None:
        fields.append("completed_at = ?")
        values.append(completed_at)
    if expired_at is not None:
        fields.append("expired_at = ?")
        values.append(expired_at)
    values.append(agent_id)
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        conn.execute(
            f"UPDATE agent_registry SET {', '.join(fields)} WHERE agent_id = ?",
            tuple(values),
        )
        conn.commit()
    if status is not None:
        try:  # agent-contract-v1 (A2): terminal status fastlægger assignmentets udfald
            from core.runtime.db_agent_contract import settle_agent_status
            settle_agent_status(agent_id=agent_id, registry_status=status)
        except Exception:
            import logging
            logging.getLogger(__name__).warning(
                "settle_agent_status fejlede for %s", agent_id, exc_info=True)
    if tokens_burned_delta:
        try:
            from core.services.agent_budget import reconcile_agent_consumption
            reconcile_agent_consumption(agent_id)
        except Exception:
            import logging
            logging.getLogger(__name__).warning(
                "sen agentbudget-afregning fejlede for %s", agent_id, exc_info=True)
    return get_agent_registry_entry(agent_id)


def list_agent_registry_entries(
    *,
    status: str = "",
    include_completed: bool = True,
    limit: int = 100,
    read_only: bool = False,
    job_fields: bool = False,
) -> list[dict[str, object]]:
    """Return agent_registry rows as dicts, newest-updated first, capped at limit.

    Optionally filters by exact status; when include_completed is False, rows in
    status completed/cancelled/expired are excluded. Returns [] when none match.
    job_fields reads only the text columns consumed by the scout job list.
    """
    columns = ("agent_id, role, tool_policy, goal, status, created_at, updated_at, completed_at"
               if job_fields else "*")
    query = [f"SELECT {columns} FROM agent_registry WHERE 1=1"]
    params: list[object] = []
    if status:
        query.append("AND status = ?")
        params.append(status)
    if not include_completed:
        query.append("AND status NOT IN ('completed', 'cancelled', 'expired')")
    query.append("ORDER BY updated_at DESC, created_at DESC LIMIT ?")
    params.append(int(limit))
    with connect() as conn:
        if read_only:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='agent_registry'").fetchone():
                return []
        else:
            _ensure_agent_runtime_tables(conn)
        rows = conn.execute("\n".join(query), tuple(params)).fetchall()
    if job_fields:
        return [{key: str(row[key]) for key in row.keys()} for row in rows]
    return [_agent_registry_row_to_dict(row) for row in rows]


def create_agent_run(
    *,
    run_id: str,
    agent_id: str,
    status: str = "queued",
    execution_mode: str = "solo-task",
    provider: str = "",
    model: str = "",
    input_summary: str = "",
    output_summary: str = "",
    input_payload_json: str = "{}",
    output_payload_json: str = "{}",
    started_at: str = "",
    finished_at: str = "",
    input_tokens: int = 0,
    output_tokens: int = 0,
    cost_usd: float = 0.0,
    provider_status: str = "",
    failure_reason: str = "",
) -> dict[str, object]:
    """Insert a new row into agent_runs and return the stored run as a dict.

    Ensures cluster tables exist, writes one run row (created_at/updated_at = now),
    and re-reads it. Returns the row dict, or {} if the re-read fails.
    """
    now = _now_iso()
    # Fase 9: tag politikken HER, hvor koerslen opstaar. Ét sted ejer den, saa
    # ingen kalder kan glemme den — og oejebliksbilledet er af den ambiente
    # tilstand, som er praecis det der gaelder naar koerslen begynder.
    _pol: dict = {}
    _pol_hash = ""
    try:
        from core.services.effective_policy import snapshot
        _pol = snapshot()
        _pol_hash = str(_pol.get("policy_hash") or "")
    except Exception:  # noqa: BLE001 — et manglende politik-snapshot maa ikke blokere skrivningen
        pass
    import json as _json
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        conn.execute(
            """
            INSERT INTO agent_runs (
                run_id, agent_id, status, execution_mode, provider, model,
                input_summary, output_summary, input_payload_json, output_payload_json,
                started_at, finished_at, input_tokens, output_tokens, cost_usd,
                provider_status, failure_reason, created_at, updated_at,
                policy_hash, policy_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                status=excluded.status, execution_mode=excluded.execution_mode,
                provider=excluded.provider, model=excluded.model,
                input_summary=excluded.input_summary,
                input_payload_json=excluded.input_payload_json,
                started_at=excluded.started_at, updated_at=excluded.updated_at,
                policy_hash=excluded.policy_hash, policy_json=excluded.policy_json
            """,
            (
                run_id,
                agent_id,
                status,
                execution_mode,
                provider,
                model,
                input_summary,
                output_summary,
                input_payload_json,
                output_payload_json,
                started_at,
                finished_at,
                int(input_tokens),
                int(output_tokens),
                float(cost_usd),
                provider_status,
                failure_reason,
                now,
                now,
                _pol_hash,
                _json.dumps(_pol, ensure_ascii=False) if _pol else "",
            ),
        )
        conn.commit()
    try:  # agent-contract-v1 (A2): bind runnet til agentens åbne assignment
        from core.runtime.db_agent_contract import adopt_run
        adopt_run(agent_id=agent_id, run_id=run_id)
    except Exception:
        import logging
        logging.getLogger(__name__).warning("adopt_run fejlede for %s", run_id, exc_info=True)
    return get_agent_run(run_id) or {}


def get_agent_run(run_id: str) -> dict[str, object] | None:
    """Return the agent_runs row for run_id as a dict, or None if not found."""
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        row = conn.execute(
            "SELECT * FROM agent_runs WHERE run_id = ? LIMIT 1",
            (run_id,),
        ).fetchone()
    if row is None:
        return None
    return _agent_run_row_to_dict(row)


def persisted_usage(run_id: str) -> dict[str, float]:
    """De tokens der ALLEREDE staar paa runnet — H4, 7/12-2026.

    ``over_budget`` skriver de akkumulerede tal efter hver runde, saa de findes paa
    disken FOER runnet slutter. Fejl-stien brugte dem ikke: et run der kastede blev
    bogfoert med 0/0, og ``cumulative_usage`` saa intet forbrug — budgettet var
    blindt for praecis de runs der var fejlet. ``WorkerError`` baerer kun ``code``
    og ``detail`` (``agent_worker_runner.py:50``), saa tallene kan ikke baeres
    gennem undtagelsen; de skal laeses der hvor de allerede er skrevet.

    Skriver aldrig, og en ulaeselig raekke svarer nuller — kaldestedet falder da
    tilbage til det resultat det selv har.
    """
    _tom = {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
    try:
        with connect() as conn:
            row = conn.execute(
                "SELECT input_tokens, output_tokens, cost_usd FROM agent_runs "
                "WHERE run_id = ? LIMIT 1", (run_id,)).fetchone()
    except Exception:  # noqa: BLE001 — en ulaeselig raekke svarer nuller, saa kaldestedet falder tilbage
        return dict(_tom)
    if row is None:
        return dict(_tom)
    return {
        "input_tokens": int(row["input_tokens"] or 0),
        "output_tokens": int(row["output_tokens"] or 0),
        "cost_usd": float(row["cost_usd"] or 0.0),
    }


def bump_agent_run_usage(
    run_id: str,
    *,
    input_tokens: int,
    output_tokens: int,
    cost_usd: float,
) -> dict[str, object] | None:
    """Skriv forbruget MONOTONT — en lavere sum maa aldrig overskrive en hoejere.

    ``_persist_usage`` og ``over_budget`` skriver begge den AKKUMULEREDE sum, ikke et
    delta. Maalt 7/12-2026: to IO-instanser paa samme run-id, hvor den anden starter
    paa nul, skrev 7/9 over en raekke der stod paa 92/308. Forbruget forsvandt dermed
    fra ``cumulative_usage`` — den sum budget-porten laeser — og budgettet blev blindt
    for det igen, praecis den fejl de to skrivesteder blev bygget til at fjerne.

    Der findes ingen situation hvor et run har BRUGT faerre tokens end det der allerede
    er bogfoert, saa skrivningen er monoton pr. kolonne. Den ligger i SQL (``MAX``) og
    ikke i Python, fordi en laes-saa-skriv i to trin har et vindue hvor to instanser
    begge laeser den gamle vaerdi og den sidste vinder.

    Returnerer den re-læste raekke, eller ``None`` hvis run_id ikke findes.
    """
    try:
        with connect() as conn:
            _ensure_agent_runtime_tables(conn)
            conn.execute(
                "UPDATE agent_runs SET "
                "input_tokens  = MAX(COALESCE(input_tokens, 0), ?), "
                "output_tokens = MAX(COALESCE(output_tokens, 0), ?), "
                "cost_usd      = MAX(COALESCE(cost_usd, 0.0), ?), "
                "updated_at    = ? "
                "WHERE run_id = ?",
                (int(input_tokens), int(output_tokens), float(cost_usd),
                 _now_iso(), run_id),
            )
            conn.commit()
    except Exception:  # noqa: BLE001 — en manglende skrivning maa ikke vaelte turen
        import logging
        logging.getLogger(__name__).debug(
            "kunne ikke bumpe forbrug for %s", run_id, exc_info=True)
        return None
    return get_agent_run(run_id)


_LATE_TERMINAL_RUN_STATUSES = frozenset({"failed", "cancelled", "timed_out"})


def _terminal_outcome_for_run(run_id: str) -> dict[str, object] | None:
    """Assignmentets terminale udfald for runnet — ellers None (intet assignment,
    ikke terminalt, eller ulæseligt). Skriver aldrig; fejler aldrig højlydt."""
    try:
        with connect() as conn:
            row = conn.execute(
                "SELECT a.status AS status, a.outcome_json AS outcome_json "
                "FROM agent_runs r JOIN agent_assignments a ON a.assignment_id = r.assignment_id "
                "WHERE r.run_id = ? LIMIT 1", (run_id,)).fetchone()
        if row is None or not row["outcome_json"]:
            return None
        from core.runtime.db_agent_contract import ASSIGNMENT_TERMINAL
        if row["status"] not in ASSIGNMENT_TERMINAL:
            return None
        outcome = json.loads(row["outcome_json"])
        if str(outcome.get("status") or "") not in _LATE_TERMINAL_RUN_STATUSES:
            return None
        return outcome
    except Exception:  # noqa: BLE001 — et ulaeseligt udfald betyder «intet udfald», som foer
        return None


def update_agent_run(
    run_id: str,
    *,
    status: str | None = None,
    output_summary: str | None = None,
    output_payload_json: str | None = None,
    started_at: str | None = None,
    finished_at: str | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    cost_usd: float | None = None,
    provider_status: str | None = None,
    failure_reason: str | None = None,
    error_code: str | None = None,
    error_phase: str | None = None,
    artifact_path: str | None = None,
) -> dict[str, object] | None:
    """Patch selected columns of one agent_runs row and return the updated dict.

    Only the non-None keyword args are written (updated_at is always bumped).
    Returns the re-read row dict, or None if run_id does not exist.

    26/10-2026: `error_code` og `error_phase` tilfoejet. Maalt paa
    `asg-b0e20bf925564962`: outbox'en fik `AGENT_INCOMPLETE`/`delivery` af
    `settle_agent_status`, men `agent_runs`-raekken blev skrevet af spawn'ens
    exception-handler, som hverken kendte eller kunne skrive de to felter. Samme
    koersel stod derfor med to sandheder: outbox'en sagde "leverance", raekken
    sagde ingenting. Fasen er det spor den naeste mig soeger i — den skal staa
    samme sted som fejlen.
    """
    # 24/11-2026: assignmentets terminale udfald (= result.json) er den ENE terminale
    # sandhed. Maalt paa `run-6380f18859a141ab`: annullering lukkede assignmentet og
    # skrev result.json (cancelled/CANCELLED/recovery) FOER workerens fejlhandler
    # naaede hertil; dens sene skrivning (failed/CLI_BACKEND_FAILED/execution)
    # efterlod rækken og artefakten uenige. Et sent terminalt run-write under et
    # allerede terminalt assignment afledes derfor fra udfaldet; den observerede
    # aarsag bevares i `failure_reason`.
    if status in _LATE_TERMINAL_RUN_STATUSES:
        _udfald = _terminal_outcome_for_run(run_id)
        if _udfald:
            status = str(_udfald.get("status") or status)
            error_code = str(_udfald.get("error_code") or "")
            error_phase = str(_udfald.get("error_phase") or "")
    fields = ["updated_at = ?"]
    values: list[object] = [_now_iso()]
    for name, value in (
        ("status", status),
        ("output_summary", output_summary),
        ("output_payload_json", output_payload_json),
        ("started_at", started_at),
        ("finished_at", finished_at),
        ("input_tokens", input_tokens),
        ("output_tokens", output_tokens),
        ("cost_usd", cost_usd),
        ("provider_status", provider_status),
        ("failure_reason", failure_reason),
        ("error_code", error_code),
        ("error_phase", error_phase),
        ("artifact_path", artifact_path),
    ):
        if value is None:
            continue
        fields.append(f"{name} = ?")
        values.append(value)
    values.append(run_id)
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        conn.execute(
            f"UPDATE agent_runs SET {', '.join(fields)} WHERE run_id = ?",
            tuple(values),
        )
        conn.commit()
    return get_agent_run(run_id)


def list_agent_runs(*, agent_id: str = "", limit: int = 50) -> list[dict[str, object]]:
    """Return agent_runs rows as dicts, newest-created first, capped at limit.

    Optionally filters to a single agent_id. Returns [] when none match.
    """
    query = ["SELECT * FROM agent_runs WHERE 1=1"]
    params: list[object] = []
    if agent_id:
        query.append("AND agent_id = ?")
        params.append(agent_id)
    query.append("ORDER BY created_at DESC LIMIT ?")
    params.append(int(limit))
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        rows = conn.execute("\n".join(query), tuple(params)).fetchall()
    return [_agent_run_row_to_dict(row) for row in rows]


def create_agent_message(
    *,
    message_id: str,
    thread_id: str,
    run_id: str = "",
    council_id: str = "",
    agent_id: str = "",
    peer_agent_id: str = "",
    direction: str = "agent->jarvis",
    role: str = "assistant",
    content: str = "",
    kind: str = "message",
) -> dict[str, object]:
    """Insert a new row into agent_messages and return the stored message as a dict.

    Ensures cluster tables exist, writes one message row (created_at = now), and
    re-reads it. Returns the row dict, or {} if the re-read fails.
    """
    now = _now_iso()
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        conn.execute(
            """
            INSERT INTO agent_messages (
                message_id, thread_id, run_id, council_id, agent_id, peer_agent_id,
                direction, role, content, kind, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                message_id,
                thread_id,
                run_id,
                council_id,
                agent_id,
                peer_agent_id,
                direction,
                role,
                content,
                kind,
                now,
            ),
        )
        conn.commit()
    return get_agent_message(message_id) or {}


def get_agent_message(message_id: str) -> dict[str, object] | None:
    """Return the agent_messages row for message_id as a dict, or None if not found."""
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        row = conn.execute(
            "SELECT * FROM agent_messages WHERE message_id = ? LIMIT 1",
            (message_id,),
        ).fetchone()
    if row is None:
        return None
    return _agent_message_row_to_dict(row)


def list_agent_messages(
    *,
    thread_id: str = "",
    run_id: str = "",
    council_id: str = "",
    agent_id: str = "",
    limit: int = 200,
    tail: bool = False,
    since: str = "",
    kinds: tuple[str, ...] = (),
) -> list[dict[str, object]]:
    """Return agent_messages rows as dicts, oldest-created first, capped at limit.

    `since` keeps rows with created_at >= since (inclusive, so a tie on the
    timestamp is never lost - the caller dedups by message_id). `kinds` keeps
    only those message kinds.

    `tail=True` keeps the NEWEST `limit` rows instead of the oldest — still
    returned oldest-first. Prompt building needs the tail; display callers
    want the head, so the default is unchanged.

    Optionally filters by any combination of thread_id, run_id, council_id and
    agent_id (each applied only when non-empty). Returns [] when none match.
    """
    query = ["SELECT * FROM agent_messages WHERE 1=1"]
    params: list[object] = []
    if thread_id:
        query.append("AND thread_id = ?")
        params.append(thread_id)
    if run_id:
        query.append("AND run_id = ?")
        params.append(run_id)
    if council_id:
        query.append("AND council_id = ?")
        params.append(council_id)
    if agent_id:
        query.append("AND agent_id = ?")
        params.append(agent_id)
    if since:
        query.append("AND created_at >= ?")
        params.append(since)
    if kinds:
        query.append("AND kind IN (%s)" % ",".join("?" * len(kinds)))
        params.extend(kinds)
    # `tail=True` vaelger de NYESTE `limit` beskeder — men leverer dem stadig
    # aeldst-foerst, saa kalderen ser en samtale, ikke en baglaens liste.
    # Uden det mistede en lang traad praecis det nyeste: prompt-byggeren bad om
    # 40 og fik de 40 AELDSTE, saa barnet svarede paa forgangen kontekst.
    query.append("ORDER BY created_at %s LIMIT ?" % ("DESC" if tail else "ASC"))
    params.append(int(limit))
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        rows = conn.execute("\n".join(query), tuple(params)).fetchall()
    ud = [_agent_message_row_to_dict(row) for row in rows]
    return list(reversed(ud)) if tail else ud


def create_agent_tool_call(
    *,
    tool_call_id: str,
    run_id: str,
    agent_id: str,
    tool_name: str,
    status: str = "queued",
    arguments_json: str = "{}",
    result_preview: str = "",
    started_at: str = "",
    finished_at: str = "",
) -> dict[str, object]:
    """Insert a new row into agent_tool_calls and return the stored call as a dict.

    Ensures cluster tables exist, writes one tool-call row (created_at = now), and
    re-reads it. Returns the row dict, or {} if the re-read fails.
    """
    now = _now_iso()
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        conn.execute(
            """
            INSERT INTO agent_tool_calls (
                tool_call_id, run_id, agent_id, tool_name, status, arguments_json,
                result_preview, started_at, finished_at, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(tool_call_id) DO UPDATE SET
                status=excluded.status, result_preview=excluded.result_preview,
                finished_at=excluded.finished_at, arguments_json=excluded.arguments_json
            """,
            (
                tool_call_id,
                run_id,
                agent_id,
                tool_name,
                status,
                arguments_json,
                result_preview,
                started_at,
                finished_at,
                now,
            ),
        )
        conn.commit()
    return get_agent_tool_call(tool_call_id) or {}


def get_agent_tool_call(tool_call_id: str) -> dict[str, object] | None:
    """Return the agent_tool_calls row for tool_call_id as a dict, or None if not found."""
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        row = conn.execute(
            "SELECT * FROM agent_tool_calls WHERE tool_call_id = ? LIMIT 1",
            (tool_call_id,),
        ).fetchone()
    if row is None:
        return None
    return _agent_tool_call_row_to_dict(row)


def list_agent_tool_calls(*, run_id: str = "", agent_id: str = "", limit: int = 100) -> list[dict[str, object]]:
    """Return agent_tool_calls rows as dicts, newest-created first, capped at limit.

    Optionally filters by run_id and/or agent_id (each applied only when non-empty).
    Returns [] when none match.
    """
    query = ["SELECT * FROM agent_tool_calls WHERE 1=1"]
    params: list[object] = []
    if run_id:
        query.append("AND run_id = ?")
        params.append(run_id)
    if agent_id:
        query.append("AND agent_id = ?")
        params.append(agent_id)
    query.append("ORDER BY created_at DESC LIMIT ?")
    params.append(int(limit))
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        rows = conn.execute("\n".join(query), tuple(params)).fetchall()
    return [_agent_tool_call_row_to_dict(row) for row in rows]


def create_agent_schedule(
    *,
    schedule_id: str,
    agent_id: str,
    schedule_kind: str = "manual",
    schedule_expr: str = "",
    next_fire_at: str = "",
    last_fire_at: str = "",
    missed_run_policy: str = "fire-once",
    active: bool = True,
) -> dict[str, object]:
    """Upsert a row in agent_schedules by schedule_id and return the stored dict.

    On schedule_id conflict, updates the existing row's schedule fields and
    updated_at (an upsert, not a duplicate insert). Returns the stored row dict,
    or {} if the re-read fails.
    """
    now = _now_iso()
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        conn.execute(
            """
            INSERT INTO agent_schedules (
                schedule_id, agent_id, schedule_kind, schedule_expr, next_fire_at,
                last_fire_at, missed_run_policy, active, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(schedule_id) DO UPDATE SET
                agent_id = excluded.agent_id,
                schedule_kind = excluded.schedule_kind,
                schedule_expr = excluded.schedule_expr,
                next_fire_at = excluded.next_fire_at,
                last_fire_at = excluded.last_fire_at,
                missed_run_policy = excluded.missed_run_policy,
                active = excluded.active,
                updated_at = excluded.updated_at
            """,
            (
                schedule_id,
                agent_id,
                schedule_kind,
                schedule_expr,
                next_fire_at,
                last_fire_at,
                missed_run_policy,
                1 if active else 0,
                now,
                now,
            ),
        )
        conn.commit()
    return get_agent_schedule(schedule_id) or {}


def get_agent_schedule(schedule_id: str) -> dict[str, object] | None:
    """Return the agent_schedules row for schedule_id as a dict, or None if not found."""
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        row = conn.execute(
            "SELECT * FROM agent_schedules WHERE schedule_id = ? LIMIT 1",
            (schedule_id,),
        ).fetchone()
    if row is None:
        return None
    return _agent_schedule_row_to_dict(row)


def update_agent_schedule(
    schedule_id: str,
    *,
    schedule_expr: str | None = None,
    next_fire_at: str | None = None,
    last_fire_at: str | None = None,
    active: bool | None = None,
) -> dict[str, object] | None:
    """Patch selected columns of one agent_schedules row and return the updated dict.

    Only the non-None keyword args are written (updated_at is always bumped; the
    active bool is stored as 0/1). Returns the re-read row dict, or None if the
    schedule_id does not exist.
    """
    fields = ["updated_at = ?"]
    values: list[object] = [_now_iso()]
    for name, value in (
        ("schedule_expr", schedule_expr),
        ("next_fire_at", next_fire_at),
        ("last_fire_at", last_fire_at),
    ):
        if value is None:
            continue
        fields.append(f"{name} = ?")
        values.append(value)
    if active is not None:
        fields.append("active = ?")
        values.append(1 if active else 0)
    values.append(schedule_id)
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        conn.execute(
            f"UPDATE agent_schedules SET {', '.join(fields)} WHERE schedule_id = ?",
            tuple(values),
        )
        conn.commit()
    return get_agent_schedule(schedule_id)


def list_agent_schedules(*, agent_id: str = "", active_only: bool = False, due_before: str = "", limit: int = 100) -> list[dict[str, object]]:
    """Return agent_schedules rows as dicts, ordered by next_fire_at then created_at.

    Optionally filters by agent_id, to active schedules only, and to those whose
    next_fire_at is set and at or before due_before. Capped at limit; returns []
    when none match.
    """
    query = ["SELECT * FROM agent_schedules WHERE 1=1"]
    params: list[object] = []
    if agent_id:
        query.append("AND agent_id = ?")
        params.append(agent_id)
    if active_only:
        query.append("AND active = 1")
    if due_before:
        query.append("AND next_fire_at != '' AND next_fire_at <= ?")
        params.append(due_before)
    query.append("ORDER BY next_fire_at ASC, created_at ASC LIMIT ?")
    params.append(int(limit))
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        rows = conn.execute("\n".join(query), tuple(params)).fetchall()
    return [_agent_schedule_row_to_dict(row) for row in rows]


def create_council_session(
    *,
    council_id: str,
    owner_agent_id: str = "jarvis",
    topic: str = "",
    status: str = "forming",
    mode: str = "council",
    summary: str = "",
) -> dict[str, object]:
    """Insert a new row into council_sessions and return the stored session as a dict.

    Ensures cluster tables exist, writes one session row (created_at/updated_at =
    now), and re-reads it (via get_council_session, so the result includes an empty
    members list). Returns the row dict, or {} if the re-read fails.
    """
    now = _now_iso()
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        conn.execute(
            """
            INSERT INTO council_sessions (
                council_id, owner_agent_id, topic, status, mode, summary,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (council_id, owner_agent_id, topic, status, mode, summary, now, now),
        )
        conn.commit()
    return get_council_session(council_id) or {}


def get_council_session(council_id: str) -> dict[str, object] | None:
    """Return the council_sessions row for council_id as a dict, or None if not found.

    The returned dict carries an extra "members" key holding the council's member
    rows (from list_council_members).
    """
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        row = conn.execute(
            "SELECT * FROM council_sessions WHERE council_id = ? LIMIT 1",
            (council_id,),
        ).fetchone()
    if row is None:
        return None
    session = _council_session_row_to_dict(row)
    session["members"] = list_council_members(council_id=council_id)
    return session


def update_council_session(
    council_id: str,
    *,
    status: str | None = None,
    summary: str | None = None,
    finished_at: str | None = None,
) -> dict[str, object] | None:
    """Patch selected columns of one council_sessions row and return the updated dict.

    Only the non-None keyword args (status/summary/finished_at) are written;
    updated_at is always bumped. Returns the re-read session dict (with members),
    or None if council_id does not exist.
    """
    fields = ["updated_at = ?"]
    values: list[object] = [_now_iso()]
    if status is not None:
        fields.append("status = ?")
        values.append(status)
        # Stempl hvilken PROCES der deliberer. Terminal status rydder maerket.
        try:
            from core.services.process_identity import denne_proces
            fields.append("runtime_owner = ?")
            values.append(denne_proces()
                          if status in ("forming", "deliberating", "reporting")
                          else "")
        except Exception:
            pass
    if summary is not None:
        fields.append("summary = ?")
        values.append(summary)
    if finished_at is not None:
        fields.append("finished_at = ?")
        values.append(finished_at)
    values.append(council_id)
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        conn.execute(
            f"UPDATE council_sessions SET {', '.join(fields)} WHERE council_id = ?",
            tuple(values),
        )
        conn.commit()
    return get_council_session(council_id)


def list_council_sessions(limit: int = 50, *,
                          statuses: tuple[str, ...] | None = None) -> list[dict[str, object]]:
    """Return council_sessions rows as dicts, newest-updated first, capped at limit.

    `statuses` filtrerer i SQL, ikke i Python. Det er ikke kosmetik: de aabne
    raad er de AELDSTE, saa «hent 500 nyeste og filtrer» gav NUL — loftet
    skjulte praecis det man ledte efter. (Maalt 10/9-2026: 174 aabne, alle
    uden for de 500 nyeste.)

    Each session dict is augmented with a "members" list of its member rows.
    Returns [] when there are no sessions.
    """
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        rows = conn.execute(
            "SELECT * FROM council_sessions "
            + (("WHERE status IN (%s) " % ",".join("?" * len(statuses)))
               if statuses else "")
            + "ORDER BY updated_at DESC, created_at DESC LIMIT ?",
            (tuple(statuses or ()) + (int(limit),)),
        ).fetchall()
    sessions = [_council_session_row_to_dict(row) for row in rows]
    for item in sessions:
        item["members"] = list_council_members(council_id=str(item["council_id"]))
    return sessions


def add_council_member(
    *,
    council_id: str,
    agent_id: str,
    role: str,
    position_summary: str = "",
    vote: str = "",
    confidence: str = "",
) -> dict[str, object]:
    """Upsert a council member by (council_id, agent_id) and return the stored dict.

    On conflict of the composite key, updates the member's role/position/vote/
    confidence rather than inserting a duplicate. Returns the stored member row
    dict, or {} if the re-read fails.
    """
    now = _now_iso()
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        conn.execute(
            """
            INSERT INTO council_members (
                council_id, agent_id, role, position_summary, vote, confidence, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(council_id, agent_id) DO UPDATE SET
                role = excluded.role,
                position_summary = excluded.position_summary,
                vote = excluded.vote,
                confidence = excluded.confidence
            """,
            (council_id, agent_id, role, position_summary, vote, confidence, now),
        )
        conn.commit()
    return get_council_member(council_id=council_id, agent_id=agent_id) or {}


def update_council_member(
    *,
    council_id: str,
    agent_id: str,
    position_summary: str | None = None,
    vote: str | None = None,
    confidence: str | None = None,
) -> dict[str, object] | None:
    """Patch a council member's position/vote/confidence by (council_id, agent_id).

    Only the non-None keyword args are written; with nothing to update it just
    re-reads and returns the current member. Returns the member dict, or None if
    the (council_id, agent_id) pair does not exist.
    """
    fields = []
    values: list[object] = []
    for name, value in (
        ("position_summary", position_summary),
        ("vote", vote),
        ("confidence", confidence),
    ):
        if value is None:
            continue
        fields.append(f"{name} = ?")
        values.append(value)
    if not fields:
        return get_council_member(council_id=council_id, agent_id=agent_id)
    values.extend([council_id, agent_id])
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        conn.execute(
            f"UPDATE council_members SET {', '.join(fields)} WHERE council_id = ? AND agent_id = ?",
            tuple(values),
        )
        conn.commit()
    return get_council_member(council_id=council_id, agent_id=agent_id)


def get_council_member(*, council_id: str, agent_id: str) -> dict[str, object] | None:
    """Return the council_members row for (council_id, agent_id) as a dict, or None."""
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        row = conn.execute(
            "SELECT * FROM council_members WHERE council_id = ? AND agent_id = ? LIMIT 1",
            (council_id, agent_id),
        ).fetchone()
    if row is None:
        return None
    return _council_member_row_to_dict(row)


def list_council_members(*, council_id: str) -> list[dict[str, object]]:
    """Return all council_members rows for council_id as dicts, oldest-created first.

    Returns [] when the council has no members.
    """
    with connect() as conn:
        _ensure_agent_runtime_tables(conn)
        rows = conn.execute(
            "SELECT * FROM council_members WHERE council_id = ? ORDER BY created_at ASC",
            (council_id,),
        ).fetchall()
    return [_council_member_row_to_dict(row) for row in rows]


def _agent_registry_row_to_dict(row: sqlite3.Row) -> dict[str, object]:
    return {
        "agent_id": str(row["agent_id"]),
        "parent_agent_id": str(row["parent_agent_id"]),
        "owner_agent_id": str(row["owner_agent_id"]),
        "council_id": str(row["council_id"]),
        "kind": str(row["kind"]),
        "role": str(row["role"]),
        "goal": str(row["goal"]),
        "status": str(row["status"]),
        "lane": str(row["lane"]),
        "provider": str(row["provider"]),
        "model": str(row["model"]),
        "system_prompt": str(row["system_prompt"]),
        "system_prompt_version": str(row["system_prompt_version"]),
        "tool_policy": str(row["tool_policy"]),
        "allowed_tools_json": str(row["allowed_tools_json"]),
        "persistent": bool(row["persistent"]),
        "ttl_seconds": int(row["ttl_seconds"]),
        "schedule_json": str(row["schedule_json"]),
        "next_wake_at": str(row["next_wake_at"]),
        "budget_tokens": int(row["budget_tokens"]),
        "tokens_burned": int(row["tokens_burned"]),
        "max_turns": int(row["max_turns"]),
        "turns_completed": int(row["turns_completed"]),
        # Uden denne linje findes kolonnen, men INGEN kan laese den —
        # samme fejl som `kind` i godkendelses-broen.
        "runtime_owner": str(row["runtime_owner"] or ""),
        # agent-contract-v1: kolonnerne findes først når kontrakt-skemaet er sikret.
        "owner_user_id": (str(row["owner_user_id"]) if "owner_user_id" in row.keys()
                          else "legacy_unscoped"),
        "owner_session_id": (str(row["owner_session_id"])
                             if "owner_session_id" in row.keys() else ""),
        "failure_count": int(row["failure_count"]),
        "last_error": str(row["last_error"]),
        "context_json": str(row["context_json"]),
        "result_contract_json": str(row["result_contract_json"]),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
        "completed_at": str(row["completed_at"]),
        "expired_at": str(row["expired_at"]),
    }


def _json_or_empty(raa: object) -> dict:
    import json as _json
    try:
        v = _json.loads(str(raa or "") or "{}")
        return v if isinstance(v, dict) else {}
    except Exception:  # noqa: BLE001 — ugyldig JSON er «ingen data», ikke en fejl der skal op
        return {}


def _agent_run_row_to_dict(row: sqlite3.Row) -> dict[str, object]:
    return {
        "run_id": str(row["run_id"]),
        "agent_id": str(row["agent_id"]),
        "status": str(row["status"]),
        "execution_mode": str(row["execution_mode"]),
        "provider": str(row["provider"]),
        "model": str(row["model"]),
        "input_summary": str(row["input_summary"]),
        "output_summary": str(row["output_summary"]),
        "input_payload_json": str(row["input_payload_json"]),
        "output_payload_json": str(row["output_payload_json"]),
        "started_at": str(row["started_at"]),
        "finished_at": str(row["finished_at"]),
        "input_tokens": int(row["input_tokens"]),
        "output_tokens": int(row["output_tokens"]),
        "cost_usd": float(row["cost_usd"]),
        "provider_status": str(row["provider_status"]),
        "failure_reason": str(row["failure_reason"]),
        # Tredje gang i dag: en ALTER uden denne linje giver en kolonne INGEN
        # kan laese. Se `kind` i godkendelses-broen og `runtime_owner`.
        "policy_hash": str(row["policy_hash"] or ""),
        # 27/10-2026: FJERDE gang — samme fejlform, samme fil. `artifact_path` er
        # den kolonne der peger paa selve leverancen, og `error_code`/`error_phase`
        # er dem der siger HVORFOR en koersel fejlede. Alle tre fandtes i
        # schemaet, blev skrevet til DB — og faldt derefter ud her, fordi denne
        # projektion er den ENESTE vej fra raekken til en flade. Maalt:
        # `artifact_path` var tom i 1613 af 1613 raekker, og `error_code` kunne
        # ikke ses paa nogen koersel der blev laest gennem dict'en. En kolonne
        # der ikke projiceres er en kolonne ingen kan laese.
        "artifact_path": str(row["artifact_path"] or ""),
        "error_code": str(row["error_code"] or ""),
        "error_phase": str(row["error_phase"] or ""),
        "assignment_id": str(row["assignment_id"] or ""),
        "policy": _json_or_empty(row["policy_json"]),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


def _agent_message_row_to_dict(row: sqlite3.Row) -> dict[str, object]:
    return {
        "message_id": str(row["message_id"]),
        "thread_id": str(row["thread_id"]),
        "run_id": str(row["run_id"]),
        "council_id": str(row["council_id"]),
        "agent_id": str(row["agent_id"]),
        "peer_agent_id": str(row["peer_agent_id"]),
        "direction": str(row["direction"]),
        "role": str(row["role"]),
        "content": str(row["content"]),
        "kind": str(row["kind"]),
        "created_at": str(row["created_at"]),
    }


def _agent_tool_call_row_to_dict(row: sqlite3.Row) -> dict[str, object]:
    return {
        "tool_call_id": str(row["tool_call_id"]),
        "run_id": str(row["run_id"]),
        "agent_id": str(row["agent_id"]),
        "tool_name": str(row["tool_name"]),
        "status": str(row["status"]),
        "arguments_json": str(row["arguments_json"]),
        "result_preview": str(row["result_preview"]),
        "started_at": str(row["started_at"]),
        "finished_at": str(row["finished_at"]),
        "created_at": str(row["created_at"]),
    }


def _agent_schedule_row_to_dict(row: sqlite3.Row) -> dict[str, object]:
    return {
        "schedule_id": str(row["schedule_id"]),
        "agent_id": str(row["agent_id"]),
        "schedule_kind": str(row["schedule_kind"]),
        "schedule_expr": str(row["schedule_expr"]),
        "next_fire_at": str(row["next_fire_at"]),
        "last_fire_at": str(row["last_fire_at"]),
        "missed_run_policy": str(row["missed_run_policy"]),
        "active": bool(row["active"]),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


def _council_session_row_to_dict(row: sqlite3.Row) -> dict[str, object]:
    return {
        "council_id": str(row["council_id"]),
        "owner_agent_id": str(row["owner_agent_id"]),
        "topic": str(row["topic"]),
        "status": str(row["status"]),
        "mode": str(row["mode"]),
        "summary": str(row["summary"]),
        # Uden denne linje findes kolonnen og INGEN kan laese den. Samme fejl
        # som `kind` i godkendelses-broen og `runtime_owner` paa agenter.
        "runtime_owner": str(row["runtime_owner"] or ""),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
        "finished_at": str(row["finished_at"]),
    }


def _council_member_row_to_dict(row: sqlite3.Row) -> dict[str, object]:
    return {
        "council_id": str(row["council_id"]),
        "agent_id": str(row["agent_id"]),
        "role": str(row["role"]),
        "position_summary": str(row["position_summary"]),
        "vote": str(row["vote"]),
        "confidence": str(row["confidence"]),
        "created_at": str(row["created_at"]),
    }
