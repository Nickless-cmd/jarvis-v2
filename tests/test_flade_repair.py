"""side-41673c3b7e: bounded flade-repair."""
from core.services import flade_repair
from core.services.flade_repair import reparer_flade

TABEL = (
    "Her er tallene.\n\n| Provider | Proben sagde | Virkeligheden |\n|---|---|---|\n"
    "| mistral | 401 | 200 |\n| gemini | 404 | 200 |\n| opencode | 403 | 200 |\n"
    "| groq | 403 | 200 |\n"
)
TALMUR = (
    "## Målingen\n\nJeg målte systemet over et døgn, og det ser således ud. "
    "Uptime: 99,9 %, Svartid: 120 ms, Fejl: 3, Kald: 4200 og Brugere: 17.\n"
)
PROSA = "Det virker fint. Jeg kiggede på guarden og den gør hvad den skal.\n"


def test_tabel_faar_tabel_flade():
    ud = reparer_flade(TABEL, scope="chat")
    assert ud.startswith(TABEL.rstrip("\n"))
    assert ud.count("```jarvis-ui") == 1
    assert '"type": "table"' in ud and '"gemini"' in ud


def test_talmur_faar_stats_flade():
    ud = reparer_flade(TALMUR, scope="chat")
    assert ud.startswith(TALMUR.rstrip("\n"))
    assert '"type": "stats"' in ud and '"Svartid"' in ud and '"120 ms"' in ud


def test_prosa_roeres_ikke():
    assert reparer_flade(PROSA, scope="chat") == PROSA


def test_ingen_dublet():
    en = reparer_flade(TABEL, scope="chat")
    assert reparer_flade(en, scope="chat") == en


def test_fail_open(monkeypatch):
    import core.tools.surface_tools as st
    monkeypatch.setattr(st, "_byg_flade_blok", lambda *a: 1 / 0)
    assert reparer_flade(TABEL, scope="chat") == TABEL


def test_code_scope_og_tomt_scope_roeres_ikke():
    assert reparer_flade(TABEL, scope="code") == TABEL
    assert reparer_flade(TALMUR, scope="code") == TALMUR
    assert reparer_flade(TABEL, scope="") == TABEL


def test_tvetydig_talmur_gaettes_ikke():
    t = ("## Målingen\n\nMistral svarede 401 mod 200 mens gemini svarede 404 mod "
         "200 og opencode svarede 403 mod 200 hvilket gav 8 tal.\n")
    assert reparer_flade(t, scope="chat") == t
