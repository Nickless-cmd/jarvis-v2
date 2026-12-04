"""side-41673c3b7e: bounded flade-repair."""
import ast
import pathlib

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


def test_scope_falder_tilbage_til_contextvar():
    """Uden eksplicit scope læses den kørende contextvar — ikke en tom streng.

    Kaldestedet sender `scope=None` når `run.tool_scope` er tom; dén vej skal
    virke, ellers bliver repairen død af et felt der aldrig blev sat.
    """
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

    token = set_tool_scope("chat")
    try:
        ud = reparer_flade(TABEL, scope=None)
    finally:
        reset_tool_scope(token)
    assert '"type": "table"' in ud


# ── monteringen ──────────────────────────────────────────────────────────────
# Repairen skal kaldes på den FÆLLES udgang (`_stream_visible_run`), ikke i
# `_finalize_second_pass_visible_text`: den funktion er `skipped` for langt de
# fleste runs, og præcis den fejl blev begået med flade-guarden (24/10) og
# pseudo-overskriften (4/11). Kaldestedet aflæses fra AST'en — en grep efter en
# streng i en 7.900-linjers fil kan ikke se hvilken funktion den står i.

_KILDE = pathlib.Path(__file__).resolve().parents[1] / "core/services/visible_runs.py"


def _kaldesteder() -> list[tuple[str, int]]:
    tree = ast.parse(_KILDE.read_text(encoding="utf-8"))
    funktioner = [
        n for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]

    def omslutter(linje: int) -> str:
        kandidater = [
            f for f in funktioner
            if f.lineno <= linje <= (f.end_lineno or f.lineno)
        ]
        if not kandidater:
            return ""
        return max(kandidater, key=lambda f: f.lineno).name

    ud = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        navn = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
        if navn in {"reparer_flade", "_reparer_flade"}:
            ud.append((omslutter(node.lineno), node.lineno))
    return ud


def test_repairen_er_kaldt_paa_den_faelles_udgang():
    steder = _kaldesteder()
    assert len(steder) == 1, f"forventede ét kaldested, fandt {steder}"
    funktion, _ = steder[0]
    assert funktion == "_stream_visible_run"


def test_repairen_er_ikke_i_second_pass_grenen():
    steder = _kaldesteder()
    assert all(f != "_finalize_second_pass_visible_text" for f, _ in steder)
