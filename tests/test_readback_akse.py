"""Readback-aksen: blev filen læst tilbage på SAMME sti, i SAMME kørsel?"""
from __future__ import annotations

from core.services.verification_gate_telemetry import _readback_rate


def _ev(tool: str, run_id: str, path: str | None = None, ts: str = "2026-12-12T10:00:00+00:00"):
    p: dict = {"tool": tool, "run_id": run_id, "status": "ok"}
    if path is not None:
        p["path"] = path
    return (ts, p)


def test_samme_sti_taeller():
    evs = [
        _ev("write_file", "visible-a", "/x/a.py", "2026-12-12T10:00:00+00:00"),
        _ev("read_file", "visible-a", "/x/a.py", "2026-12-12T10:00:05+00:00"),
    ]
    r = _readback_rate(evs)
    assert r["with_path"] == 1
    assert r["read_back"] == 1
    assert r["rate"] == 1.0


def test_anden_sti_taeller_ikke():
    evs = [
        _ev("write_file", "visible-a", "/x/a.py", "2026-12-12T10:00:00+00:00"),
        _ev("read_file", "visible-a", "/x/b.py", "2026-12-12T10:00:05+00:00"),
    ]
    r = _readback_rate(evs)
    assert r["read_back"] == 0
    assert r["rate"] == 0.0


def test_anden_koersel_taeller_ikke():
    evs = [
        _ev("write_file", "visible-a", "/x/a.py", "2026-12-12T10:00:00+00:00"),
        _ev("read_file", "visible-b", "/x/a.py", "2026-12-12T10:00:05+00:00"),
    ]
    assert _readback_rate(evs)["read_back"] == 0


def test_laesning_foer_mutationen_taeller_ikke():
    evs = [
        _ev("read_file", "visible-a", "/x/a.py", "2026-12-12T10:00:00+00:00"),
        _ev("write_file", "visible-a", "/x/a.py", "2026-12-12T10:00:05+00:00"),
    ]
    assert _readback_rate(evs)["read_back"] == 0


def test_relativ_og_absolut_sti_matches():
    evs = [
        _ev("edit_file", "autonomous-a", "/repo/core/x.py", "2026-12-12T10:00:00+00:00"),
        _ev("verify_file_contains", "autonomous-a", "core/x.py", "2026-12-12T10:00:09+00:00"),
    ]
    assert _readback_rate(evs)["read_back"] == 1


def test_strata_holdes_adsilt():
    evs = [
        _ev("write_file", "visible-a", "/x/a.py", "2026-12-12T10:00:00+00:00"),
        _ev("read_file", "visible-a", "/x/a.py", "2026-12-12T10:00:05+00:00"),
        _ev("write_file", "autonomous-b", "/x/b.py", "2026-12-12T10:01:00+00:00"),
    ]
    r = _readback_rate(evs)
    assert r["by_stratum"]["visible"] == {"with_path": 1, "read_back": 1}
    assert r["by_stratum"]["autonomous"] == {"with_path": 1, "read_back": 0}


def test_ingen_maalbare_giver_none_ikke_nul():
    assert _readback_rate([])["rate"] is None
    r = _readback_rate([_ev("write_file", "visible-a", None)])
    assert r["mutations"] == 1
    assert r["with_path"] == 0
    assert r["rate"] is None


# ── Nævneren og vinduet (13/12-2026) ────────────────────────────────────────
# Målt i den levende base: 270 af 1.602 "mutationer" var blokerede eller fejlede
# forsøg der aldrig skrev en fil. De hører ikke i nævneren.

def _ev_status(tool: str, run_id: str, path: str, status: str, ts: str = "2026-12-12T10:00:00+00:00"):
    return (ts, {"tool": tool, "run_id": run_id, "status": status, "path": path})


def test_blokeret_forsoeg_er_ikke_en_mutation():
    evs = [
        _ev_status("edit_file", "visible-a", "/x/a.py", "guard_blocked"),
        _ev("read_file", "visible-a", "/x/a.py", "2026-12-12T10:00:05+00:00"),
    ]
    r = _readback_rate(evs)
    assert r["mutations"] == 0
    assert r["with_path"] == 0
    assert r["attempts_blocked"] == 1
    assert r["rate"] is None


def test_gennemfoert_skrivning_efter_blokeret_forsoeg_taeller():
    evs = [
        _ev_status("edit_file", "visible-a", "/x/a.py", "guard_blocked"),
        _ev_status("edit_file", "visible-a", "/x/a.py", "ok", "2026-12-12T10:00:02+00:00"),
        _ev("read_file", "visible-a", "/x/a.py", "2026-12-12T10:00:09+00:00"),
    ]
    r = _readback_rate(evs)
    assert r["mutations"] == 1
    assert r["attempts_blocked"] == 1
    assert r["read_back"] == 1
    assert r["rate"] == 1.0


def test_laesning_i_anden_koersel_inden_for_vinduet_taeller_i_window_tier():
    evs = [
        _ev("write_file", "visible-a", "/x/a.py", "2026-12-12T10:00:00+00:00"),
        _ev("read_file", "visible-b", "/x/a.py", "2026-12-12T10:30:00+00:00"),
    ]
    r = _readback_rate(evs)
    assert r["read_back"] == 0, "samme-kørsel-tier er uændret streng"
    assert r["read_back_window"] == 1
    assert r["rate_window"] == 1.0


def test_laesning_efter_vinduet_taeller_ikke_i_window_tier():
    evs = [
        _ev("write_file", "visible-a", "/x/a.py", "2026-12-12T10:00:00+00:00"),
        _ev("read_file", "visible-b", "/x/a.py", "2026-12-12T11:30:00+00:00"),
    ]
    r = _readback_rate(evs)
    assert r["read_back_window"] == 0
    assert r["rate_window"] == 0.0


# ── Test-kanalen: verifikation der ikke går gennem read_file ────────────────
# Målt 13/12-2026 på 1.344 gennemførte skrivninger i syv døgn: 577 blev aldrig
# genlæst på stien, men 395 af dem (68,5 %) havde en pytest-kørsel i SAMME run
# inden 60 min. Aksen så kun read_file/verify_file_contains og kaldte dem
# uverificerede. Test-kanalen er en PROXY — den beviser at ændringen gik ind i
# en verifikationsløkke, ikke at netop den fil blev assertet — og derfor er den
# sin egen tier, aldrig «dækningen» alene.


def _sh(run_id: str, command: str, ts: str, status: str = "ok"):
    return (ts, {"tool": "bash", "run_id": run_id, "status": status, "command": command})


def test_pytest_i_samme_koersel_taeller_som_verifikation():
    evs = [
        _ev("write_file", "visible-a", "/x/a.py", "2026-12-12T10:00:00+00:00"),
        _sh("visible-a", "pytest tests/test_a.py -q", "2026-12-12T10:00:20+00:00"),
    ]
    r = _readback_rate(evs)
    assert r["read_back_window"] == 0, "ingen read_file — den strenge tier er urørt"
    assert r["read_back_by_test_run"] == 1
    assert r["verified_any"] == 1
    assert r["residual"] == 0
    assert r["rate_with_test"] == 1.0


def test_pytest_i_andet_koersel_taeller_ikke():
    evs = [
        _ev("write_file", "visible-a", "/x/a.py", "2026-12-12T10:00:00+00:00"),
        _sh("visible-b", "pytest tests/test_a.py -q", "2026-12-12T10:00:20+00:00"),
    ]
    r = _readback_rate(evs)
    assert r["read_back_by_test_run"] == 0
    assert r["residual"] == 1
    assert r["rate_residual"] == 1.0


def test_pytest_efter_vinduet_taeller_ikke():
    evs = [
        _ev("write_file", "visible-a", "/x/a.py", "2026-12-12T10:00:00+00:00"),
        _sh("visible-a", "pytest tests/test_a.py -q", "2026-12-12T11:30:00+00:00"),
    ]
    r = _readback_rate(evs)
    assert r["read_back_by_test_run"] == 0
    assert r["residual"] == 1


def test_union_ikke_sum_naar_begge_kanaler_rammer_samme_mutation():
    """En mutation verificeret to gange er ÉN verificeret mutation."""
    evs = [
        _ev("write_file", "visible-a", "/x/a.py", "2026-12-12T10:00:00+00:00"),
        _ev("read_file", "visible-a", "/x/a.py", "2026-12-12T10:00:05+00:00"),
        _sh("visible-a", "pytest -q", "2026-12-12T10:00:20+00:00"),
    ]
    r = _readback_rate(evs)
    assert r["read_back_window"] == 1
    assert r["read_back_by_test_run"] == 1
    assert r["verified_any"] == 1, "union — ikke summen af de to kanaler"
    assert r["residual"] == 0


def test_blokeret_forsoeg_er_ikke_en_mutation_i_nogen_kanal():
    evs = [
        ("2026-12-12T10:00:00+00:00", {"tool": "write_file", "run_id": "visible-a", "status": "guard_blocked", "path": "/x/a.py"}),
        _sh("visible-a", "pytest -q", "2026-12-12T10:00:20+00:00"),
    ]
    r = _readback_rate(evs)
    assert r["with_path"] == 0
    assert r["attempts_blocked"] == 1
    assert r["rate_with_test"] is None, "ingen målbar mutation = «ikke målt», ikke 0 %"


# ── Slutversionen, ikke mellemtilstanden (13/12-2026) ───────────────────────
# Målt i drift: de 44,5 % tæller HVER skrivning, også de mellemliggende i en
# redigeringsløkke. På de 464 filer der blev skrevet i vinduet havde kun 61
# (13,1 %) deres SIDSTE skrivning læst tilbage inden 60 min. En readback af en
# mellemtilstand er ikke en verifikation af resultatet — den korrelerer endda
# negativt med omskrivning (87,8 % mod 39,4 %). Derfor måles slutversionen
# særskilt, og den brede tier må ikke kaldes «dækningen» alene.
from core.services.verification_gate_telemetry import _final_state_rate


def _w(path, ts, run="run-a", status="ok"):
    return (ts, {"tool": "write_file", "path": path, "run_id": run, "status": status})


def _r(path, ts, run="run-a"):
    return (ts, {"tool": "read_file", "path": path, "run_id": run, "status": "ok"})


def _t(ts, run="run-a"):
    return (ts, {"tool": "bash_session_run", "run_id": run, "status": "ok",
                 "command": "pytest tests/ -q"})


def test_final_state_taeller_kun_sidste_skrivning():
    """Læst efter første skrivning, men IKKE efter den sidste → ikke verificeret."""
    evs = [
        _w("/x/a.py", "2026-12-12T10:00:00+00:00"),
        _r("/x/a.py", "2026-12-12T10:05:00+00:00"),
        _w("/x/a.py", "2026-12-12T10:10:00+00:00"),
    ]
    r = _final_state_rate(evs)
    assert r["files"] == 1
    assert r["read_back"] == 0, "mellemtilstanden blev læst — slutversionen blev ikke"
    assert r["rate_final"] == 0.0


def test_final_state_laest_efter_sidste_skrivning():
    evs = [
        _w("/x/a.py", "2026-12-12T10:00:00+00:00"),
        _w("/x/a.py", "2026-12-12T10:10:00+00:00"),
        _r("/x/a.py", "2026-12-12T10:12:00+00:00"),
    ]
    r = _final_state_rate(evs)
    assert r["files"] == 1 and r["read_back"] == 1
    assert r["rate_final"] == 1.0


def test_final_state_union_med_testkoersel():
    """En pytest i samme run efter sidste skrivning tæller i unionen, ikke i read_back."""
    evs = [
        _w("/x/a.py", "2026-12-12T10:00:00+00:00"),
        _t("2026-12-12T10:20:00+00:00"),
    ]
    r = _final_state_rate(evs)
    assert r["read_back"] == 0
    assert r["by_test_run"] == 1
    assert r["verified_any"] == 1
    assert r["rate_final"] == 0.0 and r["rate_final_any"] == 1.0


def test_final_state_blokeret_forsoeg_er_ikke_en_fil():
    """Et guard-blokeret forsøg skrev ingen fil — der er ingen slutversion at måle."""
    evs = [_w("/x/a.py", "2026-12-12T10:00:00+00:00", status="guard_blocked")]
    r = _final_state_rate(evs)
    assert r["files"] == 0
    assert r["rate_final"] is None, "ingen filer = ikke målt, ikke 0 %"


def test_final_state_ude_for_vinduet_taeller_ikke():
    evs = [
        _w("/x/a.py", "2026-12-12T10:00:00+00:00"),
        _r("/x/a.py", "2026-12-12T12:30:00+00:00"),  # 150 min senere
    ]
    r = _final_state_rate(evs, window_minutes=60)
    assert r["read_back"] == 0
