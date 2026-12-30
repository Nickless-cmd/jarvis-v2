"""Tests for core.runtime.db_cognitive_utility — session_topics' DB-lag.

Målt 30/12-2026: «Python int too large to convert to SQLite INTEGER» blev
logget 1.567 gange på én dag. Roden var at `_skriv_topics` sendte den samlede
tælling som DELTA til `session_topic_accumulate`, som lægger argumentet til den
gemte værdi — så hver persist fordoblede tallet (1 → 3 → 7 → … → 2^n−1).
`session_topic_set` sætter den eksakte værdi; begge clamper ved int64-loftet.
"""
from __future__ import annotations

_SQLITE_INT_MAX = 2**63 - 1


class TestSessionTopicSet:
    """SET overskriver — den lægger ikke til."""

    def test_set_overskriver_den_gemte_vaerdi(self, isolated_runtime):
        from core.runtime.db import session_topic_set, session_topics_for_session

        session_topic_set("set-1", "Alpha", 7)
        session_topic_set("set-1", "Alpha", 3)
        rows = session_topics_for_session("set-1")
        assert len(rows) == 1
        assert rows[0]["mention_count"] == 3

    def test_set_indsætter_ny_raekke(self, isolated_runtime):
        from core.runtime.db import session_topic_set, session_topics_for_session

        session_topic_set("set-2", "Beta", 2, "2026-01-01", "2026-01-02")
        rows = session_topics_for_session("set-2")
        assert rows[0]["mention_count"] == 2
        assert rows[0]["first_seen"] == "2026-01-01"
        assert rows[0]["last_seen"] == "2026-01-02"

    def test_set_clamper_over_int64_loftet(self, isolated_runtime):
        from core.runtime.db import session_topic_set, session_topics_for_session

        session_topic_set("set-3", "Alpha", 10**30)
        assert session_topics_for_session("set-3")[0]["mention_count"] == _SQLITE_INT_MAX

    def test_set_er_eksporteret_ud_ad_db(self):
        from core.runtime import db, db_cognitive, db_cognitive_utility

        assert db.session_topic_set is db_cognitive_utility.session_topic_set
        assert db_cognitive.session_topic_set is db_cognitive_utility.session_topic_set


class TestAccumulateClamp:
    """accumulate lægger til — men må aldrig overskride int64-loftet."""

    def test_accumulate_clamper_ved_loftet(self, isolated_runtime):
        from core.runtime.db import session_topic_accumulate, session_topics_for_session

        session_topic_accumulate("acc-1", "Alpha", _SQLITE_INT_MAX)
        session_topic_accumulate("acc-1", "Alpha", 5)
        assert session_topics_for_session("acc-1")[0]["mention_count"] == _SQLITE_INT_MAX

    def test_accumulate_laegger_delta_til(self, isolated_runtime):
        from core.runtime.db import session_topic_accumulate, session_topics_for_session

        session_topic_accumulate("acc-2", "Alpha", 1)
        session_topic_accumulate("acc-2", "Alpha", 2)
        assert session_topics_for_session("acc-2")[0]["mention_count"] == 3
