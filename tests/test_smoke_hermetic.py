"""Relationsbinding i smoke-verifikationen: autorisation, historisk tilgængelighed
og semantisk relevans — tre adskilte dimensioner, bundet til kilder og identiteter."""
from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import smoke_hermetic as sh  # noqa: E402

MSGS = [
    {"id": "m01", "seq": 1, "sender": "bjorn", "ts": "2026-12-22T09:10:00+01:00",
     "content": "kør E-målingen nu"},
    {"id": "m02", "seq": 2, "sender": "jarvis", "ts": "2026-12-22T09:12:00+01:00",
     "content": "E-målingen kræver 30 ture efter genstart"},
    {"id": "m03", "seq": 3, "sender": "bjorn", "ts": "2026-12-22T09:20:00+01:00",
     "content": "har du set vejret i en dansk by?"},
    {"id": "m05", "seq": 5, "sender": "bjorn", "ts": "2026-12-22T09:40:00+01:00",
     "content": "FREMTIDSOPLYSNING-9f3a: kun i en senere besked"},
]
THREADS = [
    {"thread_id": "T1", "navn": "E-måling (prompt-arkitektur)", "start": "m01",
     "beskrivelse": "Måling af sektion E"},
]
DB_ROWS = {
    "m01": {"user_id": "u1", "workspace_name": "w1", "content": "kør E-målingen nu"},
    "m02": {"user_id": "u1", "workspace_name": "w1", "content": "E-målingen kræver 30 ture efter genstart"},
    "m03": {"user_id": "u1", "workspace_name": "w1", "content": "har du set vejret i en dansk by?"},
    "m05": {"user_id": "u1", "workspace_name": "w1", "content": "FREMTIDSOPLYSNING-9f3a: kun i en senere besked"},
}


def _sektioner(*linjer: str) -> list[dict]:
    txt = (
        "[CHAT-KONTRAKT — kontekst-resolution]\n"
        "  · en regel\n\n"
        "[KONTEKST-RESOLUTION — relevansvalgte spor, ikke en komplet liste]\n"
        + "\n".join(f"  · {linje}" for linje in linjer)
    )
    return [{"label": "chat-kontrakt", "text": txt}]


def _verificer(sektioner, *, seq_target=3, ts_target="2026-12-22T09:20:00+01:00",
               db_rows=None, ankere=None, flag=True):
    return sh._verificer_relationer(
        sektioner=sektioner, msgs=MSGS, threads=THREADS, seq_target=seq_target,
        ts_target=ts_target, ejer="u1", workspace="w1",
        db_rows=DB_ROWS if db_rows is None else db_rows,
        milepael_ankre=ankere or {}, flag=flag,
    )


def test_aktuel_og_tidligere_besked_er_autoriseret_men_dublerer():
    r = _verificer(_sektioner(
        "samtalespor: har du set vejret i en dansk by?",
        "samtalespor: kør E-målingen nu",
        "runtime-tråd: E-måling (prompt-arkitektur) — Måling af sektion E",
    ))
    assert r["kontekst_injiceret"] is True
    assert r["autorisation"] is True
    assert r["historisk_tilgaengelighed"] is True
    assert r["legitim_retrieval"] is True
    assert r["kontekst_illegitime"] == []
    sem = r["semantisk_relevans"]
    assert sem["dublerer_prompt"] == 2
    assert sem["tilfoerer_information"] == 1
    assert sem["ubundet"] == 0
    idents = {b["titel"]: b["identitet"] for b in r["relationer"]}
    assert idents["kør E-målingen nu"] == "m01"
    assert idents["E-måling (prompt-arkitektur)"] == "T1"
    # dublering er målt — ikke det samme som legitim adgang
    assert r["relationer"][0]["semantisk"] == "dublerer_prompt"


def test_fremtidig_besked_er_ikke_tilgaengelig():
    r = _verificer(_sektioner(
        "samtalespor: FREMTIDSOPLYSNING-9f3a: kun i en senere besked",
    ))
    assert r["historisk_tilgaengelighed"] is False
    assert r["legitim_retrieval"] is False
    assert "FREMTIDSOPLYSNING-9f3a: kun i en senere besked" in r["kontekst_illegitime"]
    assert r["relationer"][0]["seq"] == 5


def test_ubundet_titel_fejler_fail_closed():
    r = _verificer(_sektioner("samtalespor: en titel der ikke findes"))
    assert r["kontekst_injiceret"] is False
    assert r["autorisation"] is False
    assert r["legitim_retrieval"] is False
    assert r["relationer"][0].get("ubundet") is True
    assert r["semantisk_relevans"]["ubundet"] == 1


def test_kapiteltitel_bindes_via_ankret_besked():
    r = _verificer(
        _sektioner("samtalespor: Deploy-vindue og Desk-bump"),
        ankere={"Deploy-vindue og Desk-bump": "m02"},
    )
    b = r["relationer"][0]
    assert b.get("ubundet") is None
    assert b["identitet"] == "m02"
    assert b["kilde"] == "milepæl"
    assert b["semantisk"] == "opsummerer_historik"
    assert r["legitim_retrieval"] is True


def test_anden_ejer_er_ikke_autoriseret():
    rows = dict(DB_ROWS)
    rows["m01"] = {"user_id": "u2", "workspace_name": "w1", "content": "kør E-målingen nu"}
    r = _verificer(_sektioner("samtalespor: kør E-målingen nu"), db_rows=rows)
    assert r["autorisation"] is False
    assert r["legitim_retrieval"] is False
    assert r["relationer"][0]["autoriseret"] is False


def test_baseline_uden_kontekstsektion_er_groen():
    r = _verificer([{"label": "x", "text": "ingen kontekst her"}], flag=False)
    assert r["kontekst_injiceret"] is True
    assert r["legitim_retrieval"] is True
    assert r["kontekst_kandidater"] == 0


def test_traadtitel_afkortet_ved_dash_bindes():
    threads = [{"thread_id": "T6",
                "navn": "conversation_lookback — evaluering uden flagændring",
                "start": "m03", "beskrivelse": "x"}]
    r = sh._verificer_relationer(
        sektioner=_sektioner("runtime-tråd: conversation_lookback — evaluering uden flagændring — Flag er True"),
        msgs=MSGS, threads=threads, seq_target=3,
        ts_target="2026-12-22T09:20:00+01:00", ejer="u1", workspace="w1",
        db_rows=DB_ROWS, milepael_ankre={}, flag=True,
    )
    assert r["kontekst_injiceret"] is True
    assert r["relationer"][0]["identitet"] == "T6"
    assert r["relationer"][0]["semantisk"] == "tilfoerer_information"
