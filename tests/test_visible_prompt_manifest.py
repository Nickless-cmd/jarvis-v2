"""Regressionstest for det deduplicerede sektions-lager (2/12-2026).

Værnet er ikke at funktionerne findes — det er at de tre egenskaber der gør
lageret værd at have holder:

1. **Deduplicering**: samme sektionstekst gemmes ÉN gang, uanset hvor mange
   ture den indgår i. Ellers er lageret bare fuld persistens med ekstra trin.
2. **Rækkefølgen er manifestets, ikke tabellens**: rekonstruktion skal give
   sektionerne i den rækkefølge de blev sendt, ikke i sha-sorteret orden.
3. **Fravalg kan skelnes fra tom**: en tur der ikke er registreret giver
   ``None``, ikke ``""``. Det er præcis den forskel flade-log-fejlen kostede.
"""
from __future__ import annotations

import pytest


@pytest.fixture()
def lager(tmp_path, monkeypatch):
    """Egen DB pr. test — den levende database må aldrig røres af en test."""
    import sqlite3

    from core.services import visible_prompt_manifest as m

    db = tmp_path / "test.db"
    conn = sqlite3.connect(str(db))
    m.ensure_manifest_tables(conn)
    conn.commit()

    monkeypatch.setattr(m, "_conn", lambda: conn)
    monkeypatch.setattr(m, "_ENSURED", {str(db)})
    yield m, conn
    conn.close()


def test_samme_sektion_gemmes_en_gang(lager):
    m, conn = lager
    tekst = "# Identitet\n\nJeg er Jarvis."
    m.gem_sektioner([("identitet", tekst)])
    m.gem_sektioner([("identitet", tekst)])  # samme tekst, anden tur

    antal = conn.execute("SELECT COUNT(*) FROM visible_prompt_sections").fetchone()[0]
    assert antal == 1, "samme sektionstekst skal dedupliceres paa tvaers af ture"


def test_rekonstruktion_foelger_manifestets_raekkefoelge(lager):
    m, conn = lager
    # Bevidst valgt saa sha-sortering ville give en ANDEN raekkefoelge.
    a = "# Zeta\n\nz"
    b = "# Alfa\n\na"
    man = m.gem_sektioner([("zeta", a), ("alfa", b)])
    assert m.gem_tur(run_id="r1", session_id="s", provider="p", model="m",
                     manifest=man, total_chars=20)

    tekst = m.rekonstruer("r1")
    assert tekst is not None
    assert tekst.index("Zeta") < tekst.index("Alfa"), (
        "rekonstruktionen skal foelge manifestets raekkefoelge, ikke sha-sortering")


def test_ukendt_tur_er_none_ikke_tom(lager):
    m, _ = lager
    assert m.rekonstruer("findes-ikke") is None, (
        "en ikke-registreret tur maa ikke se ud som en tom tur")


def test_runde_og_tur_er_adskilte_stoerrelser(lager):
    m, conn = lager
    man = m.gem_sektioner([("a", "# A\n\na")])
    m.gem_tur(run_id="r2", session_id="s", provider="deepseek", model="v4",
              manifest=man, total_chars=100)
    m.gem_runde(run_id="r2", round_num=1, provider="deepseek", model="v4",
                prompt_chars=0, section_count=0)
    m.gem_runde(run_id="r2", round_num=2, provider="deepseek", model="v4",
                prompt_chars=0, section_count=0)

    assert conn.execute("SELECT COUNT(*) FROM visible_prompt_turns").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM visible_prompt_rounds").fetchone()[0] == 2


def test_tom_sektionsliste_skriver_intet(lager):
    m, conn = lager
    assert m.gem_sektioner([]) == []
    assert conn.execute("SELECT COUNT(*) FROM visible_prompt_sections").fetchone()[0] == 0


def test_kun_synlige_ture_skrives(lager):
    """Autonome koersler gaar gennem SAMME loekke som synlige (maalt 2/12-2026:
    27 af 46 runder var autonome). Uden prefix-vaernet dominerer de lageret,
    og panelet svarer paa et spoergsmaal ingen stillede: «hvad byggede en
    autonom turs svar paa?».

    Vaernet sidder i de to kaldesteder, ikke i tabellerne — derfor maales det
    her som en egenskab ved kaldestederne: en autonom tur maa ikke naa frem.
    """
    import inspect

    from core.services import prompt_contract, visible_runs

    pc = inspect.getsource(prompt_contract)
    vr = inspect.getsource(visible_runs)

    assert 'startswith("visible-")' in pc, (
        "prompt_contract mangler prefix-vaernet: autonome ture skrives til lageret")
    assert 'startswith("visible-")' in vr, (
        "visible_runs mangler prefix-vaernet: autonome runder skrives til lageret")
