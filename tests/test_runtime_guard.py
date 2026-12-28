"""Vagt: runtime-vagten skal rejse runtime — og AFVISE at gøre det når den ikke skal.

BAGGRUND (målt 18/10-2026): `jarvis-runtime` lå død i 55 minutter fordi begge
units har `Restart=on-failure`, og en pæn SIGTERM (exit 0) derfor aldrig rejses
igen. `/health` på 8080 svarede `ok` hele tiden, så intet så det.

## Hvorfor halvdelen af testene handler om at holde igen

En vagt der genstarter for meget er værre end ingen vagt: den skjuler årsagen,
brænder CPU og gør en planlagt genstart til en kamp. Derfor testes de fire
tilstande hver for sig, og særligt den farlige: **systemd siger «inactive», men
porten svarer** — så er det en anden proces på porten, og et «start» ville
fejle på portkollision eller give to processer der slås om den.

Telefonen må ALDRIG nås herfra: `send_notification` patches i alle tests der
kan nå et varsel.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from core.services import runtime_guard as rg

_real_report = rg._rapportér_hængt_restart
_real_laes_systemd_status = rg.laes_systemd_status
_real_laes_systemd_oom_journal = rg.laes_systemd_oom_journal
_real_laes_kernel_oom_journal = rg.laes_kernel_oom_journal
_real_publicer_oom_event = rg._publicer_oom_event
_real_laes_anon_bytes = rg.laes_anon_bytes
_real_aktiv_tur = rg._aktiv_tur


def test_guard_incident_records_measured_interval(tmp_path, monkeypatch):
    from core.runtime import db_core, db_central_incidents

    path = tmp_path / "heartbeat.sqlite"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE heartbeat_runtime_ticks (started_at TEXT)")
        conn.execute("INSERT INTO heartbeat_runtime_ticks VALUES (?)", ("2026-12-14T02:54:31+00:00",))
    monkeypatch.setattr(db_core, "connect", lambda: sqlite3.connect(path))
    incidents = []
    monkeypatch.setattr(db_central_incidents, "record_central_incident",
                        lambda **kwargs: incidents.append(kwargs) or 1)
    _real_report(detected_at=datetime(2026, 12, 14, 3, 10, tzinfo=UTC),
                 recovered_at=datetime(2026, 12, 14, 3, 13, 10, tzinfo=UTC), health_after=True)
    assert incidents[0]["nerve"] == "guard_restart"
    assert "18.65 min" in incidents[0]["message"]


@pytest.fixture(autouse=True)
def _isolér(tmp_path, monkeypatch):
    """Ingen test må skrive i den ægte log/state-fil eller ramme hostens systemd/DB."""
    monkeypatch.setattr(rg, "_LOG_STI", tmp_path / "guard.log")
    monkeypatch.setattr(rg, "_STATE_STI", tmp_path / "state.json")
    monkeypatch.setattr(rg, "_rapportér_hængt_restart", lambda **kwargs: None)
    monkeypatch.setattr(rg, "laes_anon_bytes", lambda *a, **k: None)
    monkeypatch.setattr(rg, "_registrér_memgenstart", lambda **kwargs: None)
    monkeypatch.setattr(
        rg,
        "laes_systemd_status",
        lambda *a, **k: {
            "result": "success",
            "n_restarts": 0,
            "exec_main_status": 0,
            "invocation_id": "test-inv-0",
        },
    )
    monkeypatch.setattr(
        rg,
        "laes_systemd_oom_journal",
        lambda *a, **k: {
            "oom_fundet": False,
            "oom_linjer": [],
            "seneste_unit_result": "",
            "oom_invocation_id": "",
            "oom_tid": "",
            "memory_peak_linje": "",
            "cursor": k.get("siden_cursor", ""),
        },
    )
    monkeypatch.setattr(rg, "laes_kernel_oom_journal", lambda *a, **k: [])
    monkeypatch.setattr(rg, "_publicer_oom_event", lambda *a, **k: True)
    return tmp_path


@pytest.fixture
def varsler(monkeypatch):
    """Fanger varsler i stedet for at sende dem."""
    sendt: list[dict] = []

    class _Fake:
        @staticmethod
        def send_notification(besked, title=None, priority="default", tags=None):
            sendt.append({"besked": besked, "titel": title})
            return {"status": "ok"}

    monkeypatch.setitem(
        __import__("sys").modules, "core.services.ntfy_gateway", _Fake
    )
    return sendt


# --------------------------------------------------------------------------
# Beslutningsmatrix — fire tilstande, ikke to
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("aktiv", "sund", "forventet"),
    [
        ("active", True, "ok"),          # sund: rør den ikke
        ("inactive", False, "start"),    # død: rejs den
        ("active", False, "restart"),    # hængt: proces kører, svarer ikke
        ("failed", False, "start"),      # systemd gav op: rejs den
    ],
)
def test_beslutningsmatrix(aktiv, sund, forventet):
    assert rg.beslut(aktiv, sund) == forventet


def test_inaktiv_men_porten_svarer_er_blind_ikke_start():
    """Den farlige række: en ANDEN proces holder porten. Vi må ikke starte."""
    assert rg.beslut("inactive", True) == "blind"


@pytest.mark.parametrize("tilstand", ["activating", "deactivating", "reloading"])
def test_planlagt_overgang_er_ikke_en_fejl(tilstand):
    """En genstart af runtime tager ~6 s; et minut-interval rammer vinduet."""
    assert rg.beslut(tilstand, False) == "vent"


def test_ukendt_tilstand_er_blindhed_ikke_doed():
    """Kan vi ikke læse systemd, ved vi ikke om den er død — så gætter vi ikke."""
    assert rg.beslut("unknown", False) == "blind"


# --------------------------------------------------------------------------
# Vagten skal HOLDE IGEN
# --------------------------------------------------------------------------


def test_sund_runtime_bliver_ikke_genstartet(monkeypatch, varsler):
    """Den vigtigste afvisning: en rask runtime skal stå urørt."""
    monkeypatch.setattr(rg, "systemd_tilstand", lambda *a, **k: "active")
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: True)

    def _kaldt(*a, **k):  # pragma: no cover - må aldrig rammes
        raise AssertionError("sund runtime blev genstartet")

    monkeypatch.setattr(rg, "_rejs", _kaldt)
    resultat = rg.tjek_og_rejs()

    assert resultat["handling"] == "ok"
    assert resultat["udfoert"] is False
    assert varsler == [], "en sund runtime må ikke give en notifikation"


def test_planlagt_overgang_rorer_intet(monkeypatch, varsler):
    monkeypatch.setattr(rg, "systemd_tilstand", lambda *a, **k: "activating")
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: False)
    monkeypatch.setattr(
        rg, "_rejs", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ramt"))
    )

    resultat = rg.tjek_og_rejs()
    assert resultat["handling"] == "vent"
    assert varsler == []


def test_tor_kørsel_observerer_uden_at_handle(monkeypatch, varsler):
    monkeypatch.setattr(rg, "systemd_tilstand", lambda *a, **k: "inactive")
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: False)
    monkeypatch.setattr(
        rg, "_rejs", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ramt"))
    )

    resultat = rg.tjek_og_rejs(tør_handle=False)
    assert resultat["handling"] == "start"
    assert resultat["udfoert"] is False
    assert varsler == []


# --------------------------------------------------------------------------
# Rate-limit: vagten må ikke blive problemet
# --------------------------------------------------------------------------


def test_tre_forsoeg_uden_virkning_stopper_den(monkeypatch, varsler):
    """En genstart-loop skjuler årsagen. Efter 3 forsøg melder den og stopper."""
    nu = datetime.now(UTC)
    rg._skriv_state({"forsøg": [(nu - timedelta(minutes=m)).isoformat() for m in (2, 5, 9)]})

    monkeypatch.setattr(rg, "systemd_tilstand", lambda *a, **k: "inactive")
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: False)
    monkeypatch.setattr(
        rg, "_rejs", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ramt"))
    )

    resultat = rg.tjek_og_rejs()
    assert resultat["udfoert"] is False
    assert "rate-limit" in resultat["detalje"]
    assert len(varsler) == 1, "den skal melde at den giver op"


def test_gamle_forsoeg_taeller_ikke_med(monkeypatch, varsler):
    """Forsøg uden for vinduet skal ikke straffe en ny, urelateret fejl."""
    gammel = (datetime.now(UTC) - timedelta(minutes=90)).isoformat()
    rg._skriv_state({"forsøg": [gammel, gammel, gammel]})

    monkeypatch.setattr(rg, "systemd_tilstand", lambda *a, **k: "inactive")
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: False)
    monkeypatch.setattr(rg, "_rejs", lambda *a, **k: (True, "systemctl start ok"))
    monkeypatch.setattr(rg, "START_VENT_SEKUNDER", 1)

    resultat = rg.tjek_og_rejs()
    assert resultat["udfoert"] is True, "gamle forsøg må ikke blokere en ny fejl"


def test_sund_tilstand_rydder_rate_limit(monkeypatch, varsler):
    rg._skriv_state({"forsøg": [datetime.now(UTC).isoformat()]})
    monkeypatch.setattr(rg, "systemd_tilstand", lambda *a, **k: "active")
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: True)

    rg.tjek_og_rejs()
    assert rg._laes_state().get("forsøg") == []


# --------------------------------------------------------------------------
# Varsler: cooldown, og telefoner må ikke ringe i ring
# --------------------------------------------------------------------------


def test_varsel_cooldown_hindrer_spam(monkeypatch, varsler):
    state = {"varsel_rejst": datetime.now(UTC).isoformat()}
    sendt = rg._varsl("igen", "titel", state=state, noegle="rejst")
    assert sendt is False, "to varsler inden for 15 min er spam"
    assert varsler == []


def test_varsel_sendes_naar_cooldown_er_udloebet(monkeypatch, varsler):
    state = {"varsel_rejst": (datetime.now(UTC) - timedelta(minutes=30)).isoformat()}
    sendt = rg._varsl("runtime rejst", "titel", state=state, noegle="rejst")
    assert sendt is True
    assert len(varsler) == 1
    assert "varsel_rejst" in state


# --------------------------------------------------------------------------
# Rejs-stien: «systemctl returnerede 0» er ikke bevis på at den lever
# --------------------------------------------------------------------------


def test_hang_restart_reports_to_central_after_action(monkeypatch, varsler):
    monkeypatch.setattr(rg, "systemd_tilstand", lambda: "active")
    readings = iter([False, True])
    monkeypatch.setattr(rg, "probe_health", lambda: next(readings))
    monkeypatch.setattr(rg, "_rejs", lambda *_: (True, "restart ok"))
    monkeypatch.setattr("time.sleep", lambda _: None)
    incidents = []
    monkeypatch.setattr(rg, "_rapportér_hængt_restart", lambda **kw: incidents.append(kw))
    result = rg.tjek_og_rejs()
    assert result["udfoert"] and result["sund_efter"]
    assert len(incidents) == 1 and incidents[0]["health_after"] is True


def test_rejst_men_port_svarer_ikke_varsler_sandheden(monkeypatch, varsler):
    """Hele dagens lære: exit 0 fra systemctl betyder ikke at hjertet slår."""
    monkeypatch.setattr(rg, "systemd_tilstand", lambda *a, **k: "inactive")
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: False)
    monkeypatch.setattr(rg, "_rejs", lambda *a, **k: (True, "systemctl start ok"))
    monkeypatch.setattr(rg, "START_VENT_SEKUNDER", 1)

    resultat = rg.tjek_og_rejs()
    assert resultat["udfoert"] is True
    assert resultat["sund_efter"] is False
    assert len(varsler) == 1
    assert "svarer stadig ikke" in varsler[0]["besked"]


def test_rejst_og_svarer_varsler_kort(monkeypatch, varsler):
    monkeypatch.setattr(rg, "systemd_tilstand", lambda *a, **k: "inactive")
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: False)
    monkeypatch.setattr(rg, "_rejs", lambda *a, **k: (True, "systemctl start ok"))
    monkeypatch.setattr(rg, "START_VENT_SEKUNDER", 1)

    # Efter rejs svarer porten.
    kald = {"n": 0}

    def _probe(*a, **k):
        kald["n"] += 1
        return kald["n"] > 1

    monkeypatch.setattr(rg, "probe_health", _probe)

    resultat = rg.tjek_og_rejs()
    assert resultat["sund_efter"] is True
    assert "rejste den" in varsler[0]["besked"]


def test_mislykket_rejs_varsler_fejlen(monkeypatch, varsler):
    monkeypatch.setattr(rg, "systemd_tilstand", lambda *a, **k: "inactive")
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: False)
    monkeypatch.setattr(rg, "_rejs", lambda *a, **k: (False, "Interactive authentication required"))

    resultat = rg.tjek_og_rejs()
    assert resultat["udfoert"] is False
    assert "kunne ikke rejse" in varsler[0]["besked"]


# --------------------------------------------------------------------------
# Loggen må aldrig være tavs
# --------------------------------------------------------------------------


def test_hver_koersel_skriver_en_linje_ogsaa_naar_sund(monkeypatch, varsler, tmp_path):
    """En 0-byte log kan ikke skelne «aldrig kørt» fra «dræbt undervejs»."""
    monkeypatch.setattr(rg, "systemd_tilstand", lambda *a, **k: "active")
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: True)

    rg.tjek_og_rejs()

    log = (tmp_path / "guard.log").read_text(encoding="utf-8")
    assert "-> ok" in log, "en rask kørsel skal STADIG skrive en linje"


def test_main_crasher_ikke_naar_alt_gaar_galt(monkeypatch, varsler):
    """Vagten selv må aldrig efterlade os blinde med en traceback."""
    monkeypatch.setattr(
        rg, "tjek_og_rejs", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
    )
    assert rg.main() == 0


# --------------------------------------------------------------------------
# probe_health: netværksfejl er NEJ, ikke «ved det ikke»
# --------------------------------------------------------------------------


def test_probe_health_fejl_betyder_ikke_sund(monkeypatch):
    import urllib.error

    def _kast(*a, **k):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(rg.urllib.request, "urlopen", _kast)
    assert rg.probe_health() is False


# --------------------------------------------------------------------------
# OOM-detektor: skeln oom-kill fra success/signal, fang skjult restart, varsl + event
# --------------------------------------------------------------------------


def test_result_oom_kill_giver_anden_loglinje_end_success_og_signal(monkeypatch, varsler, tmp_path):
    """Kernekrav: Result=oom-kill skal give en anden loglinje end Result=success og Result=signal."""
    monkeypatch.setattr(rg, "systemd_tilstand", lambda *a, **k: "active")
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: True)

    events: list[dict] = []
    monkeypatch.setattr(rg, "_publicer_oom_event", lambda oom, **k: events.append(oom) or True)

    def _koer_med(result_vaerdi: str, exec_status: int) -> tuple[str, dict]:
        log_sti = tmp_path / f"guard_{result_vaerdi}.log"
        state_sti = tmp_path / f"state_{result_vaerdi}.json"
        monkeypatch.setattr(rg, "_LOG_STI", log_sti)
        monkeypatch.setattr(rg, "_STATE_STI", state_sti)
        monkeypatch.setattr(
            rg,
            "laes_systemd_status",
            lambda *a, **k: {
                "result": result_vaerdi,
                "n_restarts": 1 if result_vaerdi != "success" else 0,
                "exec_main_status": exec_status,
                "invocation_id": f"inv-{result_vaerdi}",
            },
        )
        res = rg.tjek_og_rejs()
        return log_sti.read_text(encoding="utf-8"), res

    log_success, res_success = _koer_med("success", 0)
    log_signal, res_signal = _koer_med("signal", 15)
    log_oom, res_oom = _koer_med("oom-kill", 9)

    # Strip tidsstempel-præfiks (YYYY-MM-DD HH:MM:SS ) før sammenligning.
    def _uden_tid(tekst: str) -> list[str]:
        return [linje[20:] for linje in tekst.strip().splitlines()]

    linjer_success = _uden_tid(log_success)
    linjer_signal = _uden_tid(log_signal)
    linjer_oom = _uden_tid(log_oom)

    assert linjer_oom != linjer_success
    assert linjer_oom != linjer_signal
    assert linjer_signal != linjer_success

    assert any("result=success" in l for l in linjer_success)
    assert not any("OOM-KILL" in l for l in linjer_success)
    assert res_success["oom_detekteret"] is False

    assert any("result=signal" in l for l in linjer_signal)
    assert not any("OOM-KILL" in l for l in linjer_signal)
    assert res_signal["oom_detekteret"] is False

    assert any("OOM-KILL DETEKTERET" in l and "result=oom-kill" in l for l in linjer_oom)
    assert any("result=oom-kill" in l and "(OOM-KILL DETEKTERET)" in l for l in linjer_oom)
    assert res_oom["oom_detekteret"] is True
    assert res_oom["systemd_result"] == "oom-kill"
    assert res_oom["oom_event_skrevet"] is True
    assert res_oom["oom_varslet"] is True
    assert len(events) == 1
    assert events[0]["effektiv_result"] == "oom-kill"
    assert len(varsler) == 1
    assert "OOM-kill" in varsler[0]["titel"]


def test_oom_detekteres_selvom_systemd_nulstillede_result_efter_genstart(monkeypatch, varsler, tmp_path):
    """Det virkelige 19/12-scenarie: systemd nåede at genstarte (Result=success), men NRestarts+journal viser OOM."""
    rg._skriv_state({"sidste_n_restarts": 1, "journal_cursor": "cursor-1"})
    monkeypatch.setattr(rg, "systemd_tilstand", lambda *a, **k: "active")
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: True)
    monkeypatch.setattr(
        rg,
        "laes_systemd_status",
        lambda *a, **k: {
            "result": "success",
            "n_restarts": 2,
            "exec_main_status": 0,
            "invocation_id": "ny-inv-efter-restart",
        },
    )
    monkeypatch.setattr(
        rg,
        "laes_systemd_oom_journal",
        lambda *a, **k: {
            "oom_fundet": True,
            "oom_linjer": [
                "jarvis-runtime.service: The kernel OOM killer killed some processes in this unit.",
                "jarvis-runtime.service: Failed with result 'oom-kill'.",
            ],
            "seneste_unit_result": "oom-kill",
            "oom_invocation_id": "cb8b823362594fa296976a97e46522c1",
            "oom_tid": "2026-12-19T02:01:43.893449+00:00",
            "memory_peak_linje": "jarvis-runtime.service: Consumed 1h 36min CPU, 7G memory peak, 1G memory swap peak.",
            "cursor": "cursor-2",
        },
    )
    events: list[dict] = []
    monkeypatch.setattr(rg, "_publicer_oom_event", lambda oom, **k: events.append(oom) or True)

    res = rg.tjek_og_rejs()

    assert res["handling"] == "ok"
    assert res["oom_detekteret"] is True
    assert res["systemd_result"] == "oom-kill"
    assert res["oom"]["raw_result"] == "success"
    assert res["oom"]["kilde"] == "nrestarts_delta+systemd_journal"
    assert res["oom"]["n_restarts_delta"] == 1
    assert res["oom_event_skrevet"] is True
    assert res["varslet"] is True
    assert len(events) == 1
    assert len(varsler) == 1
    assert "7G memory peak" in varsler[0]["besked"]

    log = (tmp_path / "guard.log").read_text(encoding="utf-8")
    assert "OOM-KILL DETEKTERET" in log
    assert "result=oom-kill" in log
    assert "systemctl_result=success" in log
    assert "n_restarts=2(+1)" in log
    assert "7G memory peak" in log

    state = rg._laes_state()
    assert state["sidste_n_restarts"] == 2
    assert state["journal_cursor"] == "cursor-2"
    assert state["oom_kills_observeret"] == 1


def test_oom_detekteres_via_nrestarts_delta_og_kernel_journal(monkeypatch, varsler):
    """Selv hvis systemd-journalen intet har, fanger NRestarts-delta + journalctl -k OOM-killet."""
    rg._skriv_state({"sidste_n_restarts": 0})
    monkeypatch.setattr(rg, "systemd_tilstand", lambda *a, **k: "active")
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: True)
    monkeypatch.setattr(
        rg,
        "laes_systemd_status",
        lambda *a, **k: {
            "result": "success",
            "n_restarts": 1,
            "exec_main_status": 0,
            "invocation_id": "inv-efter-kernel-oom",
        },
    )
    monkeypatch.setattr(
        rg,
        "laes_kernel_oom_journal",
        lambda *a, **k: [
            "2026-12-19T03:01:43+0100 host kernel: oom-kill:constraint=CONSTRAINT_MEMCG,task=uvicorn,pid=91726"
        ],
    )
    events: list[dict] = []
    monkeypatch.setattr(rg, "_publicer_oom_event", lambda oom, **k: events.append(oom) or True)

    res = rg.tjek_og_rejs()

    assert res["oom_detekteret"] is True
    assert res["oom"]["kilde"] == "nrestarts_delta+kernel_journal"
    assert len(events) == 1
    assert len(varsler) == 1
    assert "CONSTRAINT_MEMCG" in varsler[0]["besked"]


def test_oom_varsel_cooldown_og_event_dedup(monkeypatch, varsler):
    """Samme OOM-hændelse må ikke dobbelttælles; ny OOM-hændelse tælles men respekterer ntfy-cooldown."""
    nu = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(rg, "_nu", lambda: nu)
    monkeypatch.setattr(rg, "systemd_tilstand", lambda *a, **k: "active")
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: True)

    status = {
        "result": "oom-kill",
        "n_restarts": 1,
        "exec_main_status": 9,
        "invocation_id": "inv-oom-1",
    }
    monkeypatch.setattr(rg, "laes_systemd_status", lambda *a, **k: dict(status))
    events: list[dict] = []
    monkeypatch.setattr(rg, "_publicer_oom_event", lambda oom, **k: events.append(oom) or True)

    # 1. kørsel: ny OOM -> event + varsel.
    r1 = rg.tjek_og_rejs()
    assert r1["oom_event_skrevet"] is True
    assert r1["oom_varslet"] is True
    assert len(events) == 1
    assert len(varsler) == 1

    # 2. kørsel (1 min senere, samme OOM-tilstand): dedup på event + cooldown på varsel.
    nu = nu + timedelta(minutes=1)
    r2 = rg.tjek_og_rejs()
    assert r2["oom_detekteret"] is True
    assert r2["oom_event_skrevet"] is False
    assert r2["oom_varslet"] is False
    assert len(events) == 1
    assert len(varsler) == 1

    # 3. kørsel (2 min senere, NY OOM-hændelse): nyt event tælles, men cooldown beskytter telefonen.
    nu = nu + timedelta(minutes=2)
    status["n_restarts"] = 2
    status["invocation_id"] = "inv-oom-2"
    r3 = rg.tjek_og_rejs()
    assert r3["oom_event_skrevet"] is True
    assert r3["oom_varslet"] is False
    assert len(events) == 2
    assert len(varsler) == 1

    # 4. kørsel (efter 15 min cooldown, endnu en OOM): både event og nyt varsel.
    nu = nu + timedelta(minutes=20)
    status["n_restarts"] = 3
    status["invocation_id"] = "inv-oom-3"
    r4 = rg.tjek_og_rejs()
    assert r4["oom_event_skrevet"] is True
    assert r4["oom_varslet"] is True
    assert len(events) == 3
    assert len(varsler) == 2


def test_signal_restart_giver_ikke_falsk_oom(monkeypatch, varsler, tmp_path):
    """En restart efter SIGTERM/signal må ikke udløse OOM-alarm, men skal skelnes fra success."""
    rg._skriv_state({"sidste_n_restarts": 0})
    monkeypatch.setattr(rg, "systemd_tilstand", lambda *a, **k: "active")
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: True)
    monkeypatch.setattr(
        rg,
        "laes_systemd_status",
        lambda *a, **k: {
            "result": "success",
            "n_restarts": 1,
            "exec_main_status": 0,
            "invocation_id": "inv-efter-signal",
        },
    )
    monkeypatch.setattr(
        rg,
        "laes_systemd_oom_journal",
        lambda *a, **k: {
            "oom_fundet": False,
            "oom_linjer": [],
            "seneste_unit_result": "signal",
            "oom_invocation_id": "",
            "oom_tid": "",
            "memory_peak_linje": "",
            "cursor": "c-sig",
        },
    )
    events: list[dict] = []
    monkeypatch.setattr(rg, "_publicer_oom_event", lambda oom, **k: events.append(oom) or True)

    res = rg.tjek_og_rejs()

    assert res["oom_detekteret"] is False
    assert res["systemd_result"] == "signal"
    assert events == []
    assert varsler == []
    log = (tmp_path / "guard.log").read_text(encoding="utf-8")
    assert "result=signal" in log
    assert "OOM-KILL" not in log


def test_laes_systemd_status_parser_systemctl_show(monkeypatch):
    import subprocess

    kaldt: list[list[str]] = []

    def _fake_run(cmd, **kwargs):
        kaldt.append(cmd)
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout="InvocationID=abc123\nResult=oom-kill\nNRestarts=2\nExecMainStatus=9\n",  # pragma: allowlist secret
            stderr="",
        )

    monkeypatch.setattr(rg.subprocess, "run", _fake_run)
    st = _real_laes_systemd_status("jarvis-runtime")

    assert kaldt[0][:3] == ["systemctl", "show", "jarvis-runtime"]
    assert "Result" in kaldt[0]
    assert "NRestarts" in kaldt[0]
    assert "ExecMainStatus" in kaldt[0]
    assert st == {
        "result": "oom-kill",
        "n_restarts": 2,
        "exec_main_status": 9,
        "invocation_id": "abc123",
    }


def test_laes_systemd_oom_journal_parser_rigtig_json_og_cursor_fallback(monkeypatch):
    import subprocess

    kaldt: list[list[str]] = []
    entries = [
        {
            "__REALTIME_TIMESTAMP": "1797645703428096",
            "MESSAGE": "jarvis-runtime.service: The kernel OOM killer killed some processes in this unit.",
            "MESSAGE_ID": "fe6faa94e7774663a0da52717891d8ef",
            "INVOCATION_ID": "cb8b823362594fa296976a97e46522c1",
            "__CURSOR": "cur-a",
        },
        {
            "__REALTIME_TIMESTAMP": "1797645703893449",
            "MESSAGE": "jarvis-runtime.service: Failed with result 'oom-kill'.",
            "UNIT_RESULT": "oom-kill",
            "INVOCATION_ID": "cb8b823362594fa296976a97e46522c1",
            "__CURSOR": "cur-b",
        },
        {
            "__REALTIME_TIMESTAMP": "1797645703893716",
            "MESSAGE": "jarvis-runtime.service: Consumed 1h CPU, 7G memory peak, 1G memory swap peak.",
            "INVOCATION_ID": "cb8b823362594fa296976a97e46522c1",
            "__CURSOR": "cur-c",
        },
    ]

    def _fake_run(cmd, **kwargs):
        kaldt.append(cmd)
        if any(a.startswith("--after-cursor=") for a in cmd):
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="cursor not found")
        return subprocess.CompletedProcess(
            cmd, 0, stdout="\n".join(json.dumps(e) for e in entries) + "\n", stderr=""
        )

    monkeypatch.setattr(rg.subprocess, "run", _fake_run)
    fund = _real_laes_systemd_oom_journal("jarvis-runtime", siden_cursor="foraeldet-cursor")

    assert len(kaldt) == 2, "forældet cursor skal falde tilbage til --since"
    assert fund["oom_fundet"] is True
    assert fund["seneste_unit_result"] == "oom-kill"
    assert fund["oom_invocation_id"] == "cb8b823362594fa296976a97e46522c1"
    assert fund["cursor"] == "cur-c"
    assert "7G memory peak" in fund["memory_peak_linje"]
    assert len(fund["oom_linjer"]) == 2


def test_laes_kernel_oom_journal_filtrerer_oom_linjer(monkeypatch):
    import subprocess

    stdout = "\n".join([
        "2026-12-19T03:01:40+0100 host kernel: eth0: link up",
        "2026-12-19T03:01:43+0100 host kernel: oom-kill:constraint=CONSTRAINT_MEMCG,task=uvicorn,pid=91726",
        "2026-12-19T03:01:43+0100 host kernel: Out of memory: Killed process 91726 (uvicorn) anon-rss:5300932kB",
    ])
    monkeypatch.setattr(
        rg.subprocess,
        "run",
        lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr=""),
    )
    linjer = _real_laes_kernel_oom_journal()
    assert len(linjer) == 2
    assert "CONSTRAINT_MEMCG" in linjer[0]
    assert "anon-rss:5300932kB" in linjer[1]


def test_publicer_oom_event_skriver_til_eventbus_og_flusher(monkeypatch):
    from core.eventbus.events import Event

    publiceret: list[tuple[str, dict]] = []
    flushed: list[float] = []

    class _FakeBus:
        def publish(self, kind: str, payload: dict):
            # Validerer også at event-kind accepteres af ALLOWED_EVENT_FAMILIES.
            Event.create(kind=kind, payload=payload)
            publiceret.append((kind, payload))
            return 42

        def flush(self, timeout: float = 10.0):
            flushed.append(timeout)

    import core.eventbus.bus as bus_mod

    monkeypatch.setattr(bus_mod, "event_bus", _FakeBus())
    oom = rg.vurder_oom(
        {"result": "oom-kill", "n_restarts": 2, "exec_main_status": 9, "invocation_id": "inv-9"}
    )
    ok = _real_publicer_oom_event(oom)

    assert ok is True
    assert len(publiceret) == 1
    assert publiceret[0][0] == "runtime.oom_kill_detected"
    assert publiceret[0][1]["result"] == "oom-kill"
    assert publiceret[0][1]["n_restarts"] == 2
    assert publiceret[0][1]["exec_main_status"] == 9
    assert flushed == [5.0]


# --------------------------------------------------------------------------
# Forebyggende genstart: anon nærmer sig cgroup-loftet
# --------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _ingen_tur_som_standard(monkeypatch):
    """Hermetisk: uden dette ville de gamle memtryk-tests afhaenge af om en rigtig tur lever paa maskinen."""
    monkeypatch.setattr(rg, "_aktiv_tur", lambda: "")


def _sund_runtime(monkeypatch):
    monkeypatch.setattr(rg, "systemd_tilstand", lambda *a, **k: "active")
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: True)


def test_memtryk_under_taerskel_genstarter_ikke(monkeypatch, varsler):
    """Normal drift (0,8-3,1 GiB anon) må ikke udløse en genstart."""
    _sund_runtime(monkeypatch)
    monkeypatch.setattr(rg, "laes_anon_bytes", lambda *a, **k: 3 * 1024**3)
    monkeypatch.setattr(
        rg, "_rejs", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ramt"))
    )

    resultat = rg.tjek_og_rejs()

    assert resultat["memtryk"]["genstartet"] is False
    assert resultat["memtryk"]["anon_bytes"] == 3 * 1024**3
    assert varsler == []


def test_memtryk_over_taerskel_genstarter_forebyggende(monkeypatch, varsler):
    """4,5 GiB anon er under kærnens drabspunkt (~5,05) men over loftet."""
    _sund_runtime(monkeypatch)
    monkeypatch.setattr(rg, "laes_anon_bytes", lambda *a, **k: int(4.5 * 1024**3))
    kaldt: list = []
    monkeypatch.setattr(
        rg, "_rejs", lambda *a, **k: (kaldt.append(a), (True, "systemctl restart ok"))[1]
    )
    monkeypatch.setattr("time.sleep", lambda _: None)

    resultat = rg.tjek_og_rejs()

    assert kaldt == [("restart",)]
    assert resultat["memtryk"]["genstartet"] is True
    assert resultat["memtryk"]["sund_efter"] is True
    assert "forebyggende" in varsler[0]["titel"].lower()
    assert "4.5 GB" in varsler[0]["besked"]


def _forbyd_rejs(monkeypatch):
    monkeypatch.setattr(rg, "_rejs", lambda *a, **k: (_ for _ in ()).throw(AssertionError("genstartede midt i en tur")))


@pytest.mark.parametrize("tur", ["visible-abc123def456", "?"])
def test_memtryk_venter_paa_idle_mellem_taerskel_og_haardt_loft(monkeypatch, varsler, tur):
    """24/12-2026: vagten genstartede runtime ved 4 GiB uden at se om en tur lever. En levende (eller ukendt) tur
    udskyder genstarten, og ingen varsel ringer, for der er ikke sket noget."""
    _sund_runtime(monkeypatch)
    monkeypatch.setattr(rg, "laes_anon_bytes", lambda *a, **k: int(4.4 * 1024**3))
    monkeypatch.setattr(rg, "_aktiv_tur", lambda: tur)
    _forbyd_rejs(monkeypatch)

    m = rg.tjek_og_rejs()["memtryk"]

    assert (m["genstartet"], m.get("udskudt"), m.get("tur")) == (False, True, tur)
    assert varsler == []


def test_preventive_restart_never_interrupts_active_work_at_high_pressure(monkeypatch, varsler):
    _sund_runtime(monkeypatch)
    monkeypatch.setattr(rg, "laes_anon_bytes", lambda: int(4.95 * 1024**3))
    monkeypatch.setattr(rg, "_aktiv_tur", lambda: "autonomous-test")
    _forbyd_rejs(monkeypatch)
    m = rg.tjek_og_rejs()["memtryk"]
    assert m["hoejt_tryk"] and m["udskudt"] and not m["genstartet"]


def test_autonomous_journal_blocks_restart_even_when_latest_slot_is_empty(monkeypatch):
    from core.services import in_flight_runs
    monkeypatch.setattr(in_flight_runs, "levende_koersler", lambda: [{"run_id": "autonomous-live"}])
    assert _real_aktiv_tur() == "autonomous-live"


def test_unhealthy_warming_service_does_not_restart_twice(monkeypatch, varsler):
    _sund_runtime(monkeypatch)
    monkeypatch.setattr(rg, "probe_health", lambda *a, **k: False)
    monkeypatch.setattr(rg, "_laes_state", lambda: {"mem_genstart": rg._nu().isoformat()})
    _forbyd_rejs(monkeypatch)
    assert rg.tjek_og_rejs()["handling"] == "vent"
    monkeypatch.setattr(rg, "_laes_state", lambda: {
        "mem_genstart": (rg._nu() - rg.timedelta(seconds=121)).isoformat()})
    assert rg.tjek_og_rejs(tør_handle=False)["handling"] == "restart"


def test_taersklen_er_4_3_gib_og_under_haardt_loft():
    """Målt 24/12-2026: spidser 4,01 GiB anon i normaldrift, så 4 GiB fyredes på normaldrift."""
    assert rg.MEM_ANON_TAERSKEL == int(4.3 * 1024**3)
    assert rg.MEM_ANON_TAERSKEL < rg.MEM_ANON_HAARDT_LOFT
    assert rg.MEM_ANON_TAERSKEL > int(4.01 * 1024**3)


def test_memtryk_genstarter_straks_naar_ingen_tur_lever(monkeypatch, varsler):
    _sund_runtime(monkeypatch)
    monkeypatch.setattr(rg, "laes_anon_bytes", lambda *a, **k: int(4.4 * 1024**3))
    monkeypatch.setattr(rg, "_aktiv_tur", lambda: "")
    kaldt: list = []
    monkeypatch.setattr(rg, "_rejs", lambda *a, **k: (kaldt.append(a), (True, "ok"))[1])
    monkeypatch.setattr("time.sleep", lambda _: None)

    assert rg.tjek_og_rejs()["memtryk"]["genstartet"] is True and kaldt == [("restart",)]


def test_aktiv_tur_siger_ukendt_naar_tilstanden_ikke_kan_laeses(monkeypatch):
    import core.services.visible_runs_sections.run_control_state as rcs
    monkeypatch.setattr(rcs, "_get_active_visible_run_state", lambda: (_ for _ in ()).throw(RuntimeError("db nede")))
    assert _real_aktiv_tur() == "?"


def test_memtryk_cooldown_hindrer_genstart_loop(monkeypatch, varsler):
    """Fejler genstarten, må vagten ikke genstarte hvert minut i ring."""
    _sund_runtime(monkeypatch)
    nu = datetime.now(UTC)
    rg._skriv_state({"mem_genstart": (nu - timedelta(minutes=2)).isoformat()})
    monkeypatch.setattr(rg, "laes_anon_bytes", lambda *a, **k: 5 * 1024**3)
    monkeypatch.setattr(
        rg, "_rejs", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ramt"))
    )

    resultat = rg.tjek_og_rejs()

    assert resultat["memtryk"]["genstartet"] is False
    assert resultat["memtryk"]["cooldown"] is True
    assert varsler == []


def test_memtryk_mislykket_genstart_varsler(monkeypatch, varsler):
    _sund_runtime(monkeypatch)
    monkeypatch.setattr(rg, "laes_anon_bytes", lambda *a, **k: 5 * 1024**3)
    monkeypatch.setattr(rg, "_rejs", lambda *a, **k: (False, "Interactive authentication required"))

    resultat = rg.tjek_og_rejs()

    assert resultat["memtryk"]["genstartet"] is False
    assert "kunne ikke genstarte" in varsler[0]["besked"]


def test_laes_anon_bytes_laeser_memory_stat(monkeypatch, tmp_path):
    """Parseren skal læse `anon` — ikke `file`, som er page cache."""
    cg = tmp_path / "system.slice" / "jarvis-runtime.service"
    cg.mkdir(parents=True)
    (cg / "memory.stat").write_text(
        "anon 4294967296\nfile 9999999999\n", encoding="utf-8"
    )

    class _Svar:
        stdout = "/system.slice/jarvis-runtime.service\n"

    monkeypatch.setattr(rg, "_CGROUP_ROOT", tmp_path)
    monkeypatch.setattr(rg.subprocess, "run", lambda *a, **k: _Svar())
    monkeypatch.setattr(rg, "laes_anon_bytes", _real_laes_anon_bytes)
    assert rg.laes_anon_bytes() == 4294967296


def test_laes_anon_bytes_none_naar_cgroup_mangler(monkeypatch):
    class _Tom:
        stdout = ""

    monkeypatch.setattr(rg.subprocess, "run", lambda *a, **k: _Tom())
    monkeypatch.setattr(rg, "laes_anon_bytes", _real_laes_anon_bytes)
    assert rg.laes_anon_bytes() is None


def _opstart(monkeypatch, *, aktiv="active", pid="42", sub="running", start="100000000"):
    import subprocess

    def show(cmd, **kwargs):
        assert cmd[:3] == ["systemctl", "show", "jarvis-runtime"]
        props = {"Result": "success", "NRestarts": "2", "InvocationID": "synthetic",
                 "ExecMainStatus": "0", "ActiveState": aktiv, "SubState": sub,
                 "MainPID": pid, "ExecMainStartTimestampMonotonic": start}
        return subprocess.CompletedProcess(
            cmd, 0, stdout="".join(f"{key}={value}\n" for key, value in props.items() if key in cmd)
        )

    calls = []
    monkeypatch.setattr(rg.subprocess, "run", show)
    monkeypatch.setattr(rg, "laes_systemd_status", _real_laes_systemd_status)
    monkeypatch.setattr(rg, "systemd_tilstand", lambda: aktiv)
    monkeypatch.setattr(rg, "monotonic_ns", lambda: 102_000_000_000, raising=False)
    monkeypatch.setattr(rg, "probe_health", lambda: False)
    monkeypatch.setattr(rg, "_rejs", lambda action: calls.append(action) or (False, "synthetic"))
    return calls


def test_normal_opstart_afventer_port_uden_at_forbruge_forsoeg(monkeypatch, varsler, tmp_path):
    calls = _opstart(monkeypatch)
    rg._skriv_state({"forsøg": [rg._nu().isoformat()]})
    res = rg.tjek_og_rejs()
    assert res["handling"] == "vent" and not res["sund"] and not res["udfoert"]
    assert res["n_restarts"] == 2 and rg._laes_state()["sidste_n_restarts"] == 2
    assert len(rg._laes_state()["forsøg"]) == 1
    assert "opstart" in (tmp_path / "guard.log").read_text()
    monkeypatch.setattr(rg, "probe_health", lambda: True)
    assert rg.tjek_og_rejs()["handling"] == "ok"
    assert rg._laes_state()["forsøg"] == []
    assert calls == [] and varsler == []


def test_opstartsfrist_taelles_fra_processens_start(monkeypatch, varsler):
    calls = _opstart(monkeypatch)
    end_ns = (100 + rg.START_VENT_SEKUNDER) * 1_000_000_000
    monkeypatch.setattr(rg, "monotonic_ns", lambda: end_ns - 1)
    assert rg.tjek_og_rejs(tør_handle=False)["handling"] == "vent"
    assert not rg._STATE_STI.exists()
    monkeypatch.setattr(rg, "monotonic_ns", lambda: end_ns)
    assert rg.tjek_og_rejs()["handling"] == "restart"
    assert calls == ["restart"] and len(rg._laes_state()["forsøg"]) == 1


@pytest.mark.parametrize(("props", "expected"), [
    ({"aktiv": "inactive"}, "start"), ({"aktiv": "failed"}, "start"),
    ({"sub": "exited"}, "restart"), ({"pid": "0"}, "restart"),
    ({"start": ""}, "restart"), ({"start": "n/a"}, "restart"),
    ({"start": "0"}, "restart"), ({"start": "103000000"}, "restart"),
])
def test_opstart_kraever_aktiv_proces_og_gyldig_tid(monkeypatch, varsler, props, expected):
    calls = _opstart(monkeypatch, **props)
    assert rg.tjek_og_rejs()["handling"] == expected
    assert calls == [expected]


def test_langsom_journal_aendrer_ikke_alder_ved_fejlet_probe(monkeypatch, varsler):
    calls = _opstart(monkeypatch)

    def journal(**kwargs):
        monkeypatch.setattr(rg, "monotonic_ns", lambda: 130_000_000_000)
        return {"cursor": "synthetic-cursor", "oom_fundet": False}

    monkeypatch.setattr(rg, "laes_systemd_oom_journal", journal)
    assert rg.tjek_og_rejs()["handling"] == "vent"
    assert rg._laes_state()["journal_cursor"] == "synthetic-cursor"
    assert calls == []
    assert rg.tjek_og_rejs()["handling"] == "restart"
    assert calls == ["restart"]
