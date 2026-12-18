"""Persistens-registret skal AFVISE et uregistreret format.

Hullet er målt på mig selv: jeg indførte `device_presence.json` — et nyt
varigt format med en håndskrevet «ignorér ukendte felter»-regel — uden at
registrere det nogen steder. Der var intet sted at registrere det.
"""
import json

import pytest

import scripts.verify_persistens as v


def _opsaet(tmp_path, monkeypatch, kode: str, register: dict):
    (tmp_path / "core").mkdir(parents=True, exist_ok=True)
    (tmp_path / "core" / "m.py").write_text(kode, encoding="utf-8")
    reg = tmp_path / "register.json"
    reg.write_text(json.dumps({"formater": register}), encoding="utf-8")
    monkeypatch.setattr(v, "ROD", tmp_path)
    monkeypatch.setattr(v, "REGISTER", reg)
    monkeypatch.setattr(v, "OMRAADER", ("core",))


_SKRIV = 'save_json("min_nye_ting", {"a": 1})\n'


def test_et_uregistreret_format_afvises(tmp_path, monkeypatch, capsys):
    _opsaet(tmp_path, monkeypatch, _SKRIV, {})
    assert v.main([]) == 1
    assert "min_nye_ting" in capsys.readouterr().out


def test_et_registreret_format_gaar_igennem(tmp_path, monkeypatch):
    _opsaet(tmp_path, monkeypatch, _SKRIV,
            {"min_nye_ting": {"ejer": "core/m.py", "beskrivelse": "x",
                              "registreret": "2026-09-20"}})
    assert v.main([]) == 0


def test_et_format_ingen_roerer_laengere_meldes(tmp_path, monkeypatch, capsys):
    """Data kan stadig ligge på disken. Det skal nogen tage stilling til."""
    _opsaet(tmp_path, monkeypatch, "x = 1\n",
            {"glemt": {"ejer": "core/m.py", "beskrivelse": "x",
                       "registreret": "2026-01-01"}})
    assert v.main([]) == 1
    ud = capsys.readouterr().out
    assert "VÆK" in ud and "ryddes" in ud


_TABEL = "flade_late_tickets"


def _sql_register():
    return {_TABEL: {"ejer": "core/m.py", "beskrivelse": "x",
                     "registreret": "2026-12-16"}}


@pytest.mark.parametrize("kode", [
    'c.execute("CREATE TABLE IF NOT EXISTS flade_late_tickets (id TEXT)")\n',
    'c.execute("SELECT 1 FROM flade_late_tickets")\n',
    'c.execute("select 1 from users u join flade_late_tickets t on 1")\n',
    'c.executemany("INSERT OR IGNORE INTO flade_late_tickets VALUES (?)", [])\n',
    'c.execute("UPDATE flade_late_tickets SET a=1")\n',
    'c.execute("ALTER TABLE flade_late_tickets ADD COLUMN a")\n',
    'c.executescript("-- note\\nDELETE FROM main.flade_late_tickets;")\n',
    'c.execute(\'SELECT 1 FROM "flade_late_tickets"\')\n',
    'SQL = "DELETE FROM flade_late_tickets"\ndef f(c):\n    c.execute(SQL)\n',
    'def f(c, w):\n    c.execute("DELETE FROM flade_late_tickets WHERE " + w)\n',
    'def f(c, w):\n    c.execute(f"DELETE FROM flade_late_tickets WHERE {w}")\n',
])
def test_en_tabel_i_en_koert_sql_operation_er_i_brug(tmp_path, monkeypatch, kode):
    """Tabeller i rå SQL er usynlige for nøgle-scanningen (målt 16/12-2026)."""
    _opsaet(tmp_path, monkeypatch, kode, _sql_register())
    assert v.afvigelser() == ([], [])


@pytest.mark.parametrize("kode", [
    'c.execute("DROP TABLE IF EXISTS flade_late_tickets")\n',
    'c.execute("DROP TABLE main.flade_late_tickets")\n',
    'c.execute("DROP INDEX IF EXISTS flade_late_tickets")\n',
    '# SELECT 1 FROM flade_late_tickets\nx = 1\n',
    '"""DELETE FROM flade_late_tickets"""\n',
    'def f():\n    """SELECT 1 FROM flade_late_tickets"""\n',
    'SQL = "SELECT 1 FROM flade_late_tickets"\n',
    'log("SELECT 1 FROM flade_late_tickets")\n',
    'c.execute("SELECT 1 FROM flade_late_tickets_old")\n',
    'c.execute("SELECT 1 FROM old_flade_late_tickets")\n',
    'c.execute("SELECT 1 FROM flade_late_tickets.andet")\n',
    'c.execute(f"SELECT 1 FROM flade_late_tickets{suffix}")\n',
    'c.execute("SELECT flade_late_tickets FROM andet")\n',
    'c.execute("SELECT 1 -- FROM flade_late_tickets")\n',
    'c.execute("SELECT 1 /* FROM flade_late_tickets */")\n',
    'c.execute("SELECT \'FROM flade_late_tickets\'")\n',
    'c.execute("SELECT 1 FROM sqlite_master WHERE name=\'flade_late_tickets\'")\n',
    'c.execute("SELECT 1", ("FROM flade_late_tickets",))\n',
    'SQL = "SELECT 1 FROM flade_late_tickets"\ndef f(c, SQL):\n    c.execute(SQL)\n',
    'def a():\n    q = "SELECT 1 FROM flade_late_tickets"\ndef b(c, q):\n    c.execute(q)\n',
])
def test_omtale_uden_en_sql_operation_skjuler_ikke_en_vaek_tabel(tmp_path, monkeypatch, kode):
    _opsaet(tmp_path, monkeypatch, kode, _sql_register())
    assert v.afvigelser() == ([], [_TABEL])


def test_noeglen_findes_ogsaa_gennem_en_modul_konstant(tmp_path, monkeypatch):
    """`save_json(_NAVN, …)` er den form vores moduler faktisk bruger."""
    _opsaet(tmp_path, monkeypatch,
            '_NAVN = "via_konstant"\nsave_json(_NAVN, {})\n', {})
    assert "via_konstant" in v.noegler_i_traeet()


def test_ogsaa_en_LAESER_taeller_som_et_format(tmp_path, monkeypatch):
    """Et format der kun læses, er stadig et format vi har på disken."""
    _opsaet(tmp_path, monkeypatch, 'load_json("kun_laest", {})\n', {})
    assert "kun_laest" in v.noegler_i_traeet()


def test_beskrivelsen_hentes_fra_ejerens_docstring(tmp_path, monkeypatch):
    """En UDFYLD-plads bliver aldrig udfyldt. Modulets egen tekst er ægte."""
    _opsaet(tmp_path, monkeypatch, '"""Hvad den her gør.\n\nmere."""\n'
                                   'save_json("x", {})\n', {})
    assert v._modulbeskrivelse("core/m.py") == "Hvad den her gør."


def test_manglende_beskrivelser_er_efterslaeb_og_blokerer_ikke(tmp_path, monkeypatch, capsys):
    _opsaet(tmp_path, monkeypatch, _SKRIV,
            {"min_nye_ting": {"ejer": "core/m.py", "registreret": "2026-09-20",
                              "beskrivelse": "UDFYLD: core/m.py har ingen docstring"}})
    assert v.main([]) == 0
    assert "efterslæb" in capsys.readouterr().out


def test_repoets_eget_register_er_komplet():
    nye, forsvundne = v.afvigelser()
    assert nye == [] and forsvundne == []


# --- JSONL: append-only-filer skrives ikke gennem save_json -------------
# Målt 2/12-2026: `flade_log.jsonl` og `visible_svar_dublet_log.jsonl` var
# usynlige for detektoren, mens testen meldte grønt. Den så kun
# `save_json`/`load_json` og sprang alt andet over.

def test_en_jsonl_fil_aabnet_til_skrivning_er_et_format(tmp_path, monkeypatch):
    _opsaet(tmp_path, monkeypatch,
            'from pathlib import Path\n'
            '_LOG = Path("/tmp") / "min_log.jsonl"\n'
            'with _LOG.open("a", encoding="utf-8") as fh:\n'
            '    fh.write("x")\n', {})
    assert "min_log.jsonl" in v.noegler_i_traeet()


def test_en_jsonl_fil_aabnet_til_laesning_er_ikke_et_skriveformat(tmp_path, monkeypatch):
    """`open("rb")` skriver intet — den må ikke tælle som ejer."""
    _opsaet(tmp_path, monkeypatch,
            'from pathlib import Path\n'
            '_LOG = Path("/tmp") / "kun_laest.jsonl"\n'
            'with _LOG.open("rb") as fh:\n'
            '    fh.read()\n', {})
    assert "kun_laest.jsonl" not in v.noegler_i_traeet()


def test_en_uregistreret_jsonl_fil_AFVISES(tmp_path, monkeypatch, capsys):
    """Kernen i rettelsen: en JSONL-fil uden registrering skal fejle."""
    _opsaet(tmp_path, monkeypatch,
            'from pathlib import Path\n'
            '_LOG = Path("/tmp") / "ny_log.jsonl"\n'
            'with _LOG.open("a", encoding="utf-8") as fh:\n'
            '    fh.write("x")\n', {})
    assert v.main([]) == 1
    assert "ny_log.jsonl" in capsys.readouterr().out


def test_den_annoterede_form_findes_ogsaa(tmp_path, monkeypatch):
    """`_LOG: Path = STATE_DIR / "x.jsonl"` er formen modulerne bruger."""
    _opsaet(tmp_path, monkeypatch,
            'from pathlib import Path\n'
            'STATE_DIR = Path("/tmp")\n'
            '_LOG: Path = STATE_DIR / "annot_log.jsonl"\n'
            'with _LOG.open("a", encoding="utf-8") as fh:\n'
            '    fh.write("x")\n', {})
    assert "annot_log.jsonl" in v.noegler_i_traeet()
