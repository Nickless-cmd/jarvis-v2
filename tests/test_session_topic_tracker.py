"""Tests for session_topic_tracker — topic accumulation + DB persist fix.

2026-06-14 (Jarvis): tests for the int() coercion + exception safety
added to session_topic_accumulate after "int too large to convert to
SQLITE INTEGER" crash in production logs.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime


class TestAccumulateHappyPath:
    """Normal topic accumulation works."""

    def test_accumulate_new_topic(self, isolated_runtime):
        from core.runtime.db import session_topic_accumulate, session_topics_for_session

        session_topic_accumulate("session-1", "cache", 1, "", datetime.now(UTC).isoformat())
        topics = session_topics_for_session("session-1")
        assert len(topics) == 1
        assert topics[0]["topic_label"] == "cache"
        assert topics[0]["mention_count"] == 1

    def test_accumulate_existing_topic_increments(self, isolated_runtime):
        from core.runtime.db import session_topic_accumulate, session_topics_for_session

        session_topic_accumulate("session-2", "memory", 1, "", datetime.now(UTC).isoformat())
        session_topic_accumulate("session-2", "memory", 2, "", datetime.now(UTC).isoformat())
        topics = session_topics_for_session("session-2")
        assert len(topics) == 1
        assert topics[0]["mention_count"] == 3

    def test_accumulate_multiple_topics(self, isolated_runtime):
        from core.runtime.db import session_topic_accumulate, session_topics_for_session

        now = datetime.now(UTC).isoformat()
        session_topic_accumulate("session-3", "cache", 1, "", now)
        session_topic_accumulate("session-3", "memory", 2, "", now)
        session_topic_accumulate("session-3", "tools", 3, "", now)
        topics = session_topics_for_session("session-3")
        assert len(topics) == 3
        # Sorted by mention_count DESC
        assert topics[0]["topic_label"] == "tools"


class TestNullMentionCount:
    """2026-06-14 fix: NULL mention_count should not crash."""

    def test_null_mention_count_coerces_to_zero(self, isolated_runtime):
        """Simulate a row where mention_count is NULL (migration edge-case)."""
        from core.runtime.db import session_topic_accumulate, session_topics_for_session, connect

        # Simulate a LEGACY row with NULL mention_count. The current schema enforces
        # NOT NULL, so we recreate the pre-migration table shape (no NOT NULL) to plant
        # the edge-case row — exactly the state Jarvis' int(x or 0) coercion defends.
        now = datetime.now(UTC).isoformat()
        with connect() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS session_topics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    topic_label TEXT NOT NULL,
                    mention_count INTEGER,
                    first_seen TEXT NOT NULL,
                    last_seen TEXT NOT NULL,
                    UNIQUE(session_id, topic_label)
                )"""
            )
            conn.execute(
                "INSERT INTO session_topics (session_id, topic_label, mention_count, first_seen, last_seen) "
                "VALUES (?, ?, ?, ?, ?)",
                ("session-null", "broken-topic", None, now, now),
            )
            conn.commit()

        # Now accumulate should NOT crash — int(None or 0) = 0
        session_topic_accumulate("session-null", "broken-topic", 1, "", now)
        topics = session_topics_for_session("session-null")
        assert len(topics) == 1
        # mention_count should now be 0 + 1 = 1
        assert topics[0]["mention_count"] == 1


class TestExceptionSafety:
    """2026-06-14 fix: wrapped in try/except, never crashes caller."""

    def test_accumulate_does_not_crash_on_db_error(self):
        """Calling with invalid session_id type should be caught by try/except."""
        from core.runtime.db import session_topic_accumulate

        # This should not raise — the try/except should swallow the DB error
        session_topic_accumulate(None, "test", 1)  # type: ignore

    def test_accumulate_with_empty_topic_label(self, isolated_runtime):
        """Empty topic labels should not crash — they just get inserted."""
        from core.runtime.db import session_topic_accumulate, session_topics_for_session

        now = datetime.now(UTC).isoformat()
        session_topic_accumulate("session-empty", "", 1, "", now)
        topics = session_topics_for_session("session-empty")
        assert len(topics) >= 1


class TestCleanup:
    """session_topic_cleanup edge cases."""

    def test_cleanup_removes_old_topics(self, isolated_runtime):
        from core.runtime.db import (
            session_topic_accumulate,
            session_topics_for_session,
            session_topic_cleanup,
        )

        now = datetime.now(UTC).isoformat()
        session_topic_accumulate("session-old", "cache", 1, "", now)
        # Cleanup with 0-day max_age should delete everything
        deleted = session_topic_cleanup(max_age_days=0)
        topics = session_topics_for_session("session-old")
        assert len(topics) == 0


class TestPersistRace:
    """Målt 20/9-2026 ved genstart: «session_topics: DB persist failed:
    dictionary changed size during iteration» (WARNING — topics tabt).

    Kaldestederne er flertrådede: `visible_runs` starter daemon-tråde til
    post-process, og `procedure_bank_pipeline` kalder `load_session_topics`,
    som *skriver* til samme store som et samtidigt run persisterer fra.
    Modul-staten havde ingen lås. `_persist_session_topics` tager nu et
    snapshot under `_STATE_LOCK`, så en samtidig skrivning ikke kan sprænge
    iterationen.
    """

    def _reset(self):
        from core.services import session_topic_tracker as stt

        stt._session_topics.clear()
        stt._session_turn_counts.clear()
        stt._TOPICS_DB_PERSISTED.clear()

    def test_samtidig_mutation_spraenger_ikke_persist(self, monkeypatch, caplog):
        """Den anden tråd skriver nye topics midt i iterationen — før kastede
        det RuntimeError, som `except Exception` slugte til en WARNING."""
        from core.services import session_topic_tracker as stt
        import core.runtime.db as db

        self._reset()
        stt._accumulate_topics("race-1", ["Alpha", "Beta"])

        calls: list[dict] = []

        def _mutating_accumulate(**kw):
            calls.append(kw)
            # Efterligner den samtidige skrivning: et nyt topic lander i
            # store mens persist-løkken kører.
            stt._session_topics["race-1"][f"ny-{len(calls)}"] = {
                "label": "Ny",
                "count": 1,
                "first_seen": "",
                "last_seen": "",
            }

        monkeypatch.setattr(db, "session_topic_set", _mutating_accumulate)

        with caplog.at_level("WARNING"):
            stt._persist_session_topics("race-1")  # må ikke kaste

        # Snapshot: de to poster der fandtes da vi tog det — ikke de nye.
        assert len(calls) == 2
        assert not any(
            "DB persist failed" in r.getMessage() for r in caplog.records
        ), [r.getMessage() for r in caplog.records]

    def test_laasen_er_reentrant(self):
        """`clear_session_topics` kalder `_persist_session_topics` under låsen.
        En almindelig Lock ville dørlåse; RLock gør det lovligt."""
        from core.services import session_topic_tracker as stt

        with stt._STATE_LOCK:
            with stt._STATE_LOCK:
                pass

    def test_clear_doer_ikke_doerlaase(self):
        from core.services import session_topic_tracker as stt

        self._reset()
        stt._accumulate_topics("race-2", ["Gamma"])
        stt.clear_session_topics("race-2")  # må ikke hænge
        assert "race-2" not in stt._session_topics


class TestLaasensResterende:
    """Efterslæb fra 69369f170 (20/9-2026). Låsen lukkede nedbrudsstedet i
    `_persist_session_topics`, men to ting stod tilbage: tælleren blev talt op
    uden lås, og `clear_session_topics` holdt låsen henover en DB-skrivning."""

    def _reset(self):
        from core.services import session_topic_tracker as stt
        stt._session_topics.clear()
        stt._session_turn_counts.clear()
        stt._TOPICS_DB_PERSISTED.clear()

    def test_tur_taelleren_taelles_op_UNDER_laasen(self):
        """AST, ikke tekstsøgning: `_STATE_LOCK` kunne stå i en kommentar.

        `d[k] += 1` er læs-ret-skriv. To tråde kan læse samme tal og skrive
        samme sum — så en tur forsvinder, og emne-udtrækket kommer for sent."""
        import ast
        import pathlib

        træ = ast.parse(pathlib.Path(
            "core/services/session_topic_tracker.py").read_text())
        fn = next((n for n in ast.walk(træ) if isinstance(n, ast.FunctionDef)
                   and n.name == "_increment_turn"), None)
        assert fn is not None, "_increment_turn er flyttet"
        # Hver berøring af tælleren skal ligge inde i et `with`.
        i_with = {id(n) for w in ast.walk(fn) if isinstance(w, ast.With)
                  for n in ast.walk(w)}
        beroeringer = [n for n in ast.walk(fn) if isinstance(n, ast.Subscript)
                       and getattr(n.value, "id", "") == "_session_turn_counts"]
        assert beroeringer, "tælleren røres ikke længere her — er den flyttet?"
        assert all(id(n) in i_with for n in beroeringer), \
            "tælleren tælles op uden låsen"

    def test_mange_traade_taber_ikke_en_tur(self):
        from core.services import session_topic_tracker as stt
        import threading

        self._reset()
        traade = [threading.Thread(target=lambda: [stt._increment_turn("s") for _ in range(500)])
                  for _ in range(8)]
        for t in traade:
            t.start()
        for t in traade:
            t.join()
        assert stt._session_turn_counts["s"] == 4000

    def test_clear_skriver_til_DB_UDEN_laasen_i_haanden(self, monkeypatch):
        """En DB-skrivning kan vente i sekunder på en optaget base (målt
        20/9-2026). Holdt vi låsen imens, ville hver anden tråd der rører
        topic-state stå og vente på den."""
        from core.services import session_topic_tracker as stt
        import core.runtime.db as db

        self._reset()
        stt._accumulate_topics("ryd-1", ["Alpha"])
        laast_under_skrivning: list[bool] = []

        def _maal(**kw):
            laast_under_skrivning.append(stt._STATE_LOCK._is_owned())

        monkeypatch.setattr(db, "session_topic_set", _maal)
        stt.clear_session_topics("ryd-1")

        assert laast_under_skrivning, "der blev ikke skrevet til DB'en"
        assert not any(laast_under_skrivning), "låsen blev holdt henover DB-skrivningen"
        assert "ryd-1" not in stt._session_topics

    def test_clear_rydder_ALT_op(self):
        from core.services import session_topic_tracker as stt

        self._reset()
        stt._accumulate_topics("ryd-2", ["Beta"])
        stt._increment_turn("ryd-2")
        stt._TOPICS_DB_PERSISTED.add("ryd-2")
        stt.clear_session_topics("ryd-2")
        assert "ryd-2" not in stt._session_topics
        assert "ryd-2" not in stt._session_turn_counts
        assert "ryd-2" not in stt._TOPICS_DB_PERSISTED


class TestIngenFordobling:
    """Målt 30/12-2026: hver persist lagde totalen til sig selv (1 → 3 → 7 → …)
    fordi `_skriv_topics` sendte den samlede count som DELTA til
    `session_topic_accumulate`. 3.400 rækker stod over 1 mio, tre som float på
    1,79e19, og «int too large to convert to SQLITE INTEGER» blev logget 1.567
    gange på én dag."""

    def _reset(self):
        from core.services import session_topic_tracker as stt

        stt._session_topics.clear()
        stt._session_turn_counts.clear()
        stt._TOPICS_DB_PERSISTED.clear()

    def test_gentagen_persist_fordobler_ikke_taellingen(self, isolated_runtime):
        """Persist → genindlæs → persist må ikke lægge totalen til sig selv."""
        from core.services import session_topic_tracker as stt
        from core.runtime.db import session_topics_for_session

        self._reset()
        stt._accumulate_topics("fordobling-1", ["Alpha"])
        stt._persist_session_topics("fordobling-1")
        foerste = session_topics_for_session("fordobling-1")[0]["mention_count"]
        assert foerste == 1

        # Genindlæs som ved en ny session, læg én til, persist igen.
        stt._session_topics.clear()
        stt.load_session_topics("fordobling-1")
        stt._accumulate_topics("fordobling-1", ["Alpha"])
        stt._persist_session_topics("fordobling-1")
        anden = session_topics_for_session("fordobling-1")[0]["mention_count"]
        assert anden == 2, f"fordoblet: {foerste} → {anden}"

    def test_accumulate_clamper_ved_int64_loftet(self, isolated_runtime):
        """En værdi over SQLite-INTEGER-loftet må ikke kaste."""
        from core.runtime.db import session_topic_accumulate, session_topics_for_session

        session_topic_accumulate("loft-1", "Alpha", 2**63 - 1)
        session_topic_accumulate("loft-1", "Alpha", 5)
        rows = session_topics_for_session("loft-1")
        assert rows[0]["mention_count"] == 2**63 - 1

    def test_set_overskriver_og_clamper(self, isolated_runtime):
        """SET sætter den eksakte værdi — og clamp'er over loftet."""
        from core.runtime.db import session_topic_set, session_topics_for_session

        session_topic_set("set-1", "Alpha", 7)
        session_topic_set("set-1", "Alpha", 3)
        assert session_topics_for_session("set-1")[0]["mention_count"] == 3

        session_topic_set("set-1", "Alpha", 10**30)
        assert session_topics_for_session("set-1")[0]["mention_count"] == 2**63 - 1
