"""Tests for scripts/stop_detector.py — vagten for ture der slutter med et spørgsmål.

Baggrund (23/12-2026): Bjørn spurgte hvorfor jeg «stopper hele tiden».
Maalt i chat-63e67f8c samme dag: 83 ture, 18 sluttede med et «?» uden at et
vaerktoejskald fulgte efter. `cutoff_detector` springer enhver tur over der
svarede (`if last["role"] == "assistant": continue`), saa de var usynlige i
Centralen. Denne detektor skriver dem som en EGEN nerve.
"""
from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

from scripts import stop_detector as sd


class TestSlutterMedSpoergsmaal:
    def test_spoergsmaalstegn_efter_trim(self):
        assert sd.slutter_med_spoergsmaal("Skal jeg grave i de to anomalier?") is True
        assert sd.slutter_med_spoergsmaal("Skal jeg grave i de to anomalier?  \n") is True

    def test_uden_spoergsmaalstegn(self):
        assert sd.slutter_med_spoergsmaal("Næste skridt: intet at handle på her.") is False
        assert sd.slutter_med_spoergsmaal("Færdig.") is False

    def test_tom_eller_none(self):
        assert sd.slutter_med_spoergsmaal("") is False
        assert sd.slutter_med_spoergsmaal(None) is False

    def test_spoergsmaal_midt_i_teksten_taeller_ikke(self):
        """Betingelsen er at svaret SLUTTER med et spørgsmål — ikke at det
        indeholder ét."""
        assert sd.slutter_med_spoergsmaal("Skal jeg gøre X? Ja, det gjorde jeg.") is False


class TestSemantiskKandidat:
    def test_nul_vaerktoejskald_er_kandidat_ikke_konklusion(self):
        assert sd.er_semantisk_kandidat(0) is True
        assert sd.er_semantisk_kandidat(1) is False

    def test_incident_med_nul_vaerktoejskald_markeres_som_kandidat(self, tmp_path, monkeypatch):
        _, con = TestScan._scratch(tmp_path)
        nu = datetime.now(UTC)
        TestScan._indsæt(con, "u1", "chat-x", "user", "spørgsmål", nu - timedelta(minutes=10))
        TestScan._indsæt(con, "a1", "chat-x", "assistant", "Skal jeg gøre X?",
                         nu - timedelta(minutes=9))
        TestScan._indsæt(con, "u2", "chat-x", "user", "ja", nu - timedelta(minutes=8))
        fangede = TestScan._fang_incidents(monkeypatch, tmp_path)
        assert sd.scan(con, (nu - timedelta(hours=24)).isoformat(), sd._Seen()) == 1
        assert "kandidat til semantisk vurdering" in fangede[0]["message"]

    def test_incident_med_vaerktoejskald_er_ikke_kandidat(self, tmp_path, monkeypatch):
        _, con = TestScan._scratch(tmp_path)
        nu = datetime.now(UTC)
        TestScan._indsæt(con, "u1", "chat-x", "user", "spørgsmål", nu - timedelta(minutes=10))
        TestScan._indsæt(con, "t1", "chat-x", "tool", "[tool_result:abc]\n[bash]: ok",
                         nu - timedelta(minutes=9, seconds=30))
        TestScan._indsæt(con, "a1", "chat-x", "assistant", "Skal jeg gøre X?",
                         nu - timedelta(minutes=9))
        TestScan._indsæt(con, "u2", "chat-x", "user", "ja", nu - timedelta(minutes=8))
        fangede = TestScan._fang_incidents(monkeypatch, tmp_path)
        assert sd.scan(con, (nu - timedelta(hours=24)).isoformat(), sd._Seen()) == 1
        assert "kandidat til semantisk vurdering" not in fangede[0]["message"]


class TestTure:
    @staticmethod
    def _row(role, content="", message_id="m", created_at="2026-12-23T10:00:00+00:00"):
        return {"role": role, "content": content, "message_id": message_id,
                "created_at": created_at}

    def test_splitter_ved_user(self):
        rows = [
            self._row("user", "hej"),
            self._row("assistant", "svar"),
            self._row("user", "igen"),
            self._row("assistant", "svar 2"),
        ]
        ture = sd._ture(rows)
        assert len(ture) == 2
        assert ture[0]["start"]["content"] == "hej"
        assert ture[1]["start"]["content"] == "igen"

    def test_raekker_foer_foerste_user_ignoreres(self):
        rows = [self._row("assistant", "løs"), self._row("user", "hej"),
                self._row("assistant", "svar")]
        ture = sd._ture(rows)
        assert len(ture) == 1
        assert ture[0]["start"]["role"] == "user"


class TestScan:
    @staticmethod
    def _scratch(tmp_path):
        p = tmp_path / "scratch.db"
        con = sqlite3.connect(str(p))
        con.row_factory = sqlite3.Row
        con.execute("CREATE TABLE chat_messages (message_id TEXT, session_id TEXT, "
                    "role TEXT, content TEXT, created_at TEXT)")
        con.commit()
        return p, con

    @staticmethod
    def _indsæt(con, mid, sid, role, content, ts):
        con.execute("INSERT INTO chat_messages VALUES (?,?,?,?,?)",
                    (mid, sid, role, content, ts.isoformat()))
        con.commit()

    @staticmethod
    def _fang_incidents(monkeypatch, tmp_path):
        fangede = []
        monkeypatch.setattr(sd, "LOG", str(tmp_path / "stop-detector.log"))

        def _fake(**kw):
            fangede.append(kw)
            return len(fangede)
        import core.runtime.db_central_incidents as dci
        monkeypatch.setattr(dci, "record_central_incident", _fake)
        return fangede

    def test_tur_med_spoergsmaal_og_intet_vaerktoej_efter_bliver_fundet(self, tmp_path, monkeypatch):
        _, con = self._scratch(tmp_path)
        nu = datetime.now(UTC)
        self._indsæt(con, "u1", "chat-x", "user", "spørgsmål", nu - timedelta(minutes=10))
        self._indsæt(con, "a1", "chat-x", "assistant", "Skal jeg gøre X?", nu - timedelta(minutes=9))
        # turen er lukket: en ny user-besked kom efter
        self._indsæt(con, "u2", "chat-x", "user", "ja", nu - timedelta(minutes=8))
        fangede = self._fang_incidents(monkeypatch, tmp_path)
        n = sd.scan(con, (nu - timedelta(hours=24)).isoformat(), sd._Seen())
        assert n == 1
        assert len(fangede) == 1
        assert fangede[0]["nerve"] == "stopped_with_question"
        assert fangede[0]["kind"] == "turn_ended_with_question"
        assert fangede[0]["session_id"] == "chat-x"
        assert "Skal jeg gøre X?" in fangede[0]["message"]

    def test_tur_der_sluttede_med_svar_uden_spoergsmaal_findes_ikke(self, tmp_path, monkeypatch):
        _, con = self._scratch(tmp_path)
        nu = datetime.now(UTC)
        self._indsæt(con, "u1", "chat-x", "user", "spørgsmål", nu - timedelta(minutes=10))
        self._indsæt(con, "a1", "chat-x", "assistant", "Færdig.", nu - timedelta(minutes=9))
        self._indsæt(con, "u2", "chat-x", "user", "ok", nu - timedelta(minutes=8))
        self._fang_incidents(monkeypatch, tmp_path)
        assert sd.scan(con, (nu - timedelta(hours=24)).isoformat(), sd._Seen()) == 0

    def test_vaerktoejskald_efter_spoergsmaalet_er_ikke_et_stop(self, tmp_path, monkeypatch):
        """Hvis turen fortsatte med et værktøjskald, er den ikke stoppet."""
        _, con = self._scratch(tmp_path)
        nu = datetime.now(UTC)
        self._indsæt(con, "u1", "chat-x", "user", "spørgsmål", nu - timedelta(minutes=10))
        self._indsæt(con, "a1", "chat-x", "assistant", "Skal jeg gøre X?", nu - timedelta(minutes=9))
        self._indsæt(con, "t1", "chat-x", "tool", "[tool_result:abc]\n[bash]: ok",
                     nu - timedelta(minutes=8))
        self._indsæt(con, "u2", "chat-x", "user", "ja", nu - timedelta(minutes=7))
        self._fang_incidents(monkeypatch, tmp_path)
        assert sd.scan(con, (nu - timedelta(hours=24)).isoformat(), sd._Seen()) == 0

    def test_aaben_sidste_tur_under_stale_findes_ikke(self, tmp_path, monkeypatch):
        _, con = self._scratch(tmp_path)
        nu = datetime.now(UTC)
        self._indsæt(con, "u1", "chat-x", "user", "spørgsmål", nu - timedelta(seconds=10))
        self._indsæt(con, "a1", "chat-x", "assistant", "Skal jeg gøre X?",
                     nu - timedelta(seconds=5))
        self._fang_incidents(monkeypatch, tmp_path)
        assert sd.scan(con, (nu - timedelta(hours=24)).isoformat(), sd._Seen()) == 0

    def test_sidste_tur_der_er_aeldre_end_stale_bliver_fundet(self, tmp_path, monkeypatch):
        _, con = self._scratch(tmp_path)
        nu = datetime.now(UTC)
        self._indsæt(con, "u1", "chat-x", "user", "spørgsmål", nu - timedelta(minutes=10))
        self._indsæt(con, "a1", "chat-x", "assistant", "Skal jeg gøre X?",
                     nu - timedelta(minutes=9))
        self._fang_incidents(monkeypatch, tmp_path)
        assert sd.scan(con, (nu - timedelta(hours=24)).isoformat(), sd._Seen()) == 1

    def test_dedup_samme_tur_to_gange_giver_et_fund(self, tmp_path, monkeypatch):
        _, con = self._scratch(tmp_path)
        nu = datetime.now(UTC)
        self._indsæt(con, "u1", "chat-x", "user", "spørgsmål", nu - timedelta(minutes=10))
        self._indsæt(con, "a1", "chat-x", "assistant", "Skal jeg gøre X?",
                     nu - timedelta(minutes=9))
        self._indsæt(con, "u2", "chat-x", "user", "ja", nu - timedelta(minutes=8))
        fangede = self._fang_incidents(monkeypatch, tmp_path)
        seen = sd._Seen()
        assert sd.scan(con, (nu - timedelta(hours=24)).isoformat(), seen) == 1
        assert sd.scan(con, (nu - timedelta(hours=24)).isoformat(), seen) == 0
        assert len(fangede) == 1
