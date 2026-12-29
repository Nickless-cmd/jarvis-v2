"""SQLite schema for owner-scoped routine state."""
from __future__ import annotations

import sqlite3


def _ensure_tables(conn: sqlite3.Connection) -> None:
    from core.runtime import db_routines as _facade

    conn.executescript(
        f"""
        CREATE TABLE IF NOT EXISTS routines (
            routine_id TEXT PRIMARY KEY,
            owner_user_id TEXT NOT NULL,
            access_scope TEXT NOT NULL CHECK(access_scope IN ({_facade._sql_values(('user_private', 'system_owner'))})),
            created_by TEXT NOT NULL CHECK(created_by IN ('user','jarvis','system','migration')),
            name_enc BLOB NOT NULL,
            instruction_enc BLOB NOT NULL,
            capability_scope TEXT NOT NULL CHECK(capability_scope IN ('chat','code','system')),
            workspace_enc BLOB NOT NULL,
            trigger_kind TEXT NOT NULL CHECK(trigger_kind IN ('manual','schedule','interval','event','system')),
            trigger_config_enc BLOB NOT NULL,
            permission_policy_enc BLOB NOT NULL,
            delivery_policy_enc BLOB NOT NULL,
            inbox_policy_enc BLOB NOT NULL,
            retention_policy_enc BLOB NOT NULL,
            failure_policy_enc BLOB NOT NULL,
            jarvis_restart_allowed INTEGER NOT NULL DEFAULT 0 CHECK(jarvis_restart_allowed IN (0,1)),
            status TEXT NOT NULL CHECK(status IN ({_facade._sql_values(_facade._ROUTINE_STATUSES)})),
            version INTEGER NOT NULL CHECK(version >= 1),
            consecutive_failures INTEGER NOT NULL DEFAULT 0 CHECK(consecutive_failures >= 0),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            stopped_at TEXT,
            archived_at TEXT,
            deleted_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_routines_owner_status
            ON routines(owner_user_id, status, updated_at);

        CREATE TABLE IF NOT EXISTS routine_versions (
            routine_id TEXT NOT NULL REFERENCES routines(routine_id),
            version INTEGER NOT NULL CHECK(version >= 1),
            definition_snapshot_enc BLOB NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY(routine_id, version)
        );

        CREATE TABLE IF NOT EXISTS routine_runs (
            run_id TEXT PRIMARY KEY,
            routine_id TEXT NOT NULL REFERENCES routines(routine_id),
            owner_user_id TEXT NOT NULL,
            access_scope TEXT NOT NULL CHECK(access_scope IN ('user_private','system_owner')),
            idempotency_key TEXT NOT NULL,
            routine_version INTEGER NOT NULL CHECK(routine_version >= 1),
            definition_snapshot_enc BLOB NOT NULL,
            execution_context_enc BLOB NOT NULL,
            status TEXT NOT NULL CHECK(status IN ({_facade._sql_values(_facade._RUN_STATUSES)})),
            trigger_source TEXT NOT NULL,
            lease_holder TEXT,
            lease_generation INTEGER NOT NULL DEFAULT 0 CHECK(lease_generation >= 0),
            lease_expires_at TEXT,
            visible_run_id TEXT NOT NULL DEFAULT '',
            session_id TEXT NOT NULL DEFAULT '',
            provider TEXT NOT NULL DEFAULT '',
            model TEXT NOT NULL DEFAULT '',
            usage_enc BLOB,
            result_enc BLOB,
            diagnostic_code TEXT NOT NULL DEFAULT '',
            diagnostic_projection_enc BLOB,
            created_at TEXT NOT NULL,
            started_at TEXT,
            finished_at TEXT,
            updated_at TEXT NOT NULL,
            UNIQUE(routine_id, idempotency_key),
            FOREIGN KEY(routine_id, routine_version)
                REFERENCES routine_versions(routine_id, version)
        );
        CREATE INDEX IF NOT EXISTS idx_routine_runs_claim
            ON routine_runs(status, created_at);

        CREATE TABLE IF NOT EXISTS routine_run_activations (
            run_id TEXT PRIMARY KEY REFERENCES routine_runs(run_id),
            state TEXT NOT NULL,
            reason_code TEXT NOT NULL DEFAULT '',
            execution_context TEXT NOT NULL DEFAULT '',
            session_policy TEXT NOT NULL DEFAULT '',
            since TEXT NOT NULL,
            last_checked_at TEXT NOT NULL,
            next_check_at TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS routine_tool_effects (
            effect_id TEXT PRIMARY KEY,
            run_id TEXT NOT NULL REFERENCES routine_runs(run_id),
            call_id TEXT NOT NULL,
            tool_name_enc BLOB NOT NULL,
            lease_generation INTEGER NOT NULL CHECK(lease_generation >= 1),
            status TEXT NOT NULL CHECK(status IN ('dispatching','succeeded','failed','outcome_unknown')),
            started_at TEXT NOT NULL,
            finished_at TEXT,
            UNIQUE(run_id, call_id)
        );

        CREATE TABLE IF NOT EXISTS routine_run_events (
            event_id TEXT PRIMARY KEY,
            run_id TEXT NOT NULL REFERENCES routine_runs(run_id),
            seq INTEGER NOT NULL CHECK(seq >= 1),
            kind TEXT NOT NULL,
            payload_enc BLOB NOT NULL,
            terminal INTEGER NOT NULL DEFAULT 0 CHECK(terminal IN (0,1)),
            created_at TEXT NOT NULL,
            UNIQUE(run_id, seq)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_routine_run_one_terminal
            ON routine_run_events(run_id) WHERE terminal = 1;

        CREATE TABLE IF NOT EXISTS routine_deliveries (
            delivery_id TEXT PRIMARY KEY,
            run_id TEXT NOT NULL REFERENCES routine_runs(run_id),
            owner_user_id TEXT NOT NULL,
            channel TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ({_facade._sql_values(_facade._DELIVERY_STATUSES)})),
            payload_enc BLOB,
            receipt_enc BLOB,
            retry_count INTEGER NOT NULL DEFAULT 0 CHECK(retry_count >= 0),
            next_attempt_at TEXT,
            lease_holder TEXT,
            lease_generation INTEGER NOT NULL DEFAULT 0 CHECK(lease_generation >= 0),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(run_id, channel)
        );

        CREATE TABLE IF NOT EXISTS routine_legacy_links (
            legacy_link_id TEXT PRIMARY KEY,
            routine_id TEXT REFERENCES routines(routine_id),
            run_id TEXT REFERENCES routine_runs(run_id),
            source_kind TEXT NOT NULL,
            source_id TEXT NOT NULL,
            source_ref_enc BLOB NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(source_kind, source_id)
        );

        CREATE TABLE IF NOT EXISTS routine_migration_quarantine (
            quarantine_id TEXT PRIMARY KEY,
            source_kind TEXT NOT NULL,
            source_id_hash TEXT NOT NULL,
            sealed_for TEXT NOT NULL,
            source_ref_enc BLOB NOT NULL,
            evidence_enc BLOB NOT NULL,
            reason_code TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'quarantined'
                CHECK(status IN ('quarantined','reclassified','discarded')),
            created_at TEXT NOT NULL,
            resolved_at TEXT,
            UNIQUE(source_kind, source_id_hash)
        );

        CREATE TABLE IF NOT EXISTS routine_inbox_preferences (
            owner_user_id TEXT NOT NULL,
            routine_id TEXT NOT NULL DEFAULT '',
            policy_enc BLOB NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY(owner_user_id, routine_id)
        );

        CREATE TABLE IF NOT EXISTS routine_tombstones (
            routine_id TEXT PRIMARY KEY,
            owner_user_id_hash TEXT NOT NULL,
            deleted_at TEXT NOT NULL,
            reason_code TEXT NOT NULL DEFAULT 'user_deleted'
        );
        """
    )
    columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(routine_runs)")}
    booking_columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(routines)")}
    for name, definition in {
        'booking_key': "TEXT NOT NULL DEFAULT ''",
        'booking_payload_hash': "TEXT NOT NULL DEFAULT ''",
        'booking_projection_pending': 'INTEGER NOT NULL DEFAULT 0 CHECK(booking_projection_pending IN (0,1))',
    }.items():
        if name not in booking_columns:
            try:
                conn.execute(f'ALTER TABLE routines ADD COLUMN {name} {definition}')
            except sqlite3.OperationalError as exc:
                # Another API/runtime process may have added the same column
                # after our snapshot. Accept only that confirmed schema race.
                present = {str(row[1]) for row in conn.execute('PRAGMA table_info(routines)')}
                if 'duplicate column name' not in str(exc).lower() or name not in present:
                    raise
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_routines_booking_identity "
                 "ON routines(owner_user_id, booking_key) WHERE booking_key != ''")
    if "lease_expires_at" not in columns:
        conn.execute("ALTER TABLE routine_runs ADD COLUMN lease_expires_at TEXT")
    # BINDINGEN TIL DET RUN DER FAKTISK UDFOERER (11/11-2026). En rutine der
    # dispatches til en SAMTALE udfoeres ikke af routine_runner, men af et
    # visible run i en anden traad — og afregningen skete hidtil i en
    # proces-lokal closure. Den kan ikke baeres gennem indbakken (den kan ikke
    # serialiseres), og uden den requeuede reconcileren et UDLOEBET claim, saa
    # rutinen koerte IGEN. Kolonnen goer afregningen til en TILSTAND: hvem
    # udfoerte den, og hvordan endte det.
    if "visible_run_id" not in columns:
        conn.execute(
            "ALTER TABLE routine_runs ADD COLUMN visible_run_id TEXT NOT NULL DEFAULT ''"
        )
    # SAMTALEN SKAL MED (11/11-2026). `session_id` blev kun kendt i
    # dispatch-oejeblikket og stod derfor aldrig paa raekken. Uden den kan
    # reconcileren ikke skrive det samme evidence som closuren skrev, og et
    # afregnet run ville vaere fattigere end et closure-afregnet.
    if "session_id" not in columns:
        conn.execute(
            "ALTER TABLE routine_runs ADD COLUMN session_id TEXT NOT NULL DEFAULT ''"
        )

    # Older routine tables lack the column until the upgrades above have run.
    conn.execute("CREATE INDEX IF NOT EXISTS idx_routine_runs_visible ON routine_runs(visible_run_id)")
