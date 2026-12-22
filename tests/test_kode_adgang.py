"""Reglen «code mode kræver tilføjet enhed» — fejl-adfærden (19/9-2026).

Selve reglen er dækket i test_db_devices; her det der kun hører til
`kode_adgang`: at den lukker når registret fejler mens reglen er TÆNDT.
"""
from __future__ import annotations

import core.identity.owner_resolver as orr
import core.identity.workspace_context as wc
from core.identity import kode_adgang as ka
from core.runtime import db_devices as dd


def test_registret_fejler_mens_reglen_er_taendt_saa_lukker_den(monkeypatch):
    # Reglen gælder kun ejeren (31/10-2026), så testen sigter eksplicit på
    # ejerens id. Uden det ville "u1" være et medlem — og et medlem slipper
    # korrekt igennem uden at registret spørges, hvilket er en anden adfærd
    # end den denne test måler.
    monkeypatch.setattr(dd, "kraev_aktivt", lambda: True)
    monkeypatch.setattr(wc, "current_user_id", lambda: "u1")
    monkeypatch.setattr(wc, "current_token_enhed", lambda: ("enh-x", ""))
    monkeypatch.setattr(orr, "owner_user_id", lambda: "u1")
    def boom(*a, **k):
        raise RuntimeError("databasen hikker")
    monkeypatch.setattr(dd, "maa_bruge_kode", boom)
    assert ka.kode_tilladt() is False


def test_slukket_regel_rører_ikke_registret(monkeypatch):
    monkeypatch.setattr(dd, "kraev_aktivt", lambda: False)
    def boom(*a, **k):
        raise AssertionError("må ikke kaldes")
    monkeypatch.setattr(dd, "maa_bruge_kode", boom)
    assert ka.kode_tilladt() is True


def test_internt_kald_roerer_ikke_et_utilgaengeligt_register(monkeypatch):
    monkeypatch.setattr(wc, "current_user_id", lambda: "")

    def boom():
        raise RuntimeError("stale test-database")

    monkeypatch.setattr(dd, "kraev_aktivt", boom)
    assert ka.kode_tilladt() is True


def test_forklaringen_siger_hvor_man_tilfoejer_enheden():
    assert "Enheder" in ka.KODE_NAEGTET and "totrinskode" in ka.KODE_NAEGTET


# --- Remote Control som telefonens autorisation (22/12-2026) -------------------------------

import ast
from pathlib import Path

import core.services.chat_sessions as cs


def _regel_tændt_ejer_ukendt_enhed(monkeypatch, *, delte=()):
    """Ejeren spørger med et token uden registreret enhed (en telefon der aldrig blev parret)."""
    monkeypatch.setattr(dd, "kraev_aktivt", lambda: True)
    monkeypatch.setattr(wc, "current_user_id", lambda: "ejer")
    monkeypatch.setattr(wc, "current_token_enhed", lambda: ("", ""))
    monkeypatch.setattr(orr, "owner_user_id", lambda: "ejer")
    monkeypatch.setattr(dd, "maa_bruge_kode", lambda *a, **k: False)
    monkeypatch.setattr(cs, "session_remote_visible", lambda sid: sid in delte)


def test_delt_session_aabner_code_mode_i_netop_den_session(monkeypatch):
    # MUTATION: lad `_session_er_delt` returnere False → den delte session afvises → fejler.
    _regel_tændt_ejer_ukendt_enhed(monkeypatch, delte={"s-delt"})
    assert ka.kode_tilladt("s-delt") is True


def test_en_anden_session_er_stadig_lukket(monkeypatch):
    _regel_tændt_ejer_ukendt_enhed(monkeypatch, delte={"s-delt"})
    assert ka.kode_tilladt("s-privat") is False


def test_uden_session_id_gaelder_reglen_som_foer(monkeypatch):
    # MUTATION: lad kode_tilladt() uden id slippe igennem hvis NOGEN session er delt → fejler.
    _regel_tændt_ejer_ukendt_enhed(monkeypatch, delte={"s-delt"})
    assert ka.kode_tilladt() is False
    assert ka.kode_tilladt("") is False
    assert ka.kode_tilladt(None) is False


def test_session_opslaget_fejler_mens_reglen_er_taendt_saa_lukker_den(monkeypatch):
    _regel_tændt_ejer_ukendt_enhed(monkeypatch, delte={"s-delt"})
    def boom(sid):
        raise RuntimeError("databasen hikker")
    monkeypatch.setattr(cs, "session_remote_visible", boom)
    assert ka.kode_tilladt("s-delt") is False


def test_registreret_enhed_er_uaendret_og_spoerger_ikke_sessionen(monkeypatch):
    _regel_tændt_ejer_ukendt_enhed(monkeypatch)
    monkeypatch.setattr(dd, "maa_bruge_kode", lambda *a, **k: True)
    def boom(sid):
        raise AssertionError("sessionen skal ikke slås op for en registreret enhed")
    monkeypatch.setattr(cs, "session_remote_visible", boom)
    assert ka.kode_tilladt("s-hvad-som-helst") is True


import pytest


@pytest.mark.parametrize("hvem,regel,bruger,app_id,desk,ventet", [
    ("registreret desk", True, "ejer", "desk-1", True, True),
    ("telefon/ukendt token", True, "ejer", "", False, False),
    ("en computer der ikke er desk", True, "ejer", "cli-1", False, False),
    ("slukket regel", False, "ejer", "", False, True),
    ("medlem", True, "medlem", "", False, True),
    ("internt kald uden bruger", True, "", "", False, True),
])
def test_hvem_maa_dele_en_session(monkeypatch, hvem, regel, bruger, app_id, desk, ventet):
    # MUTATION: returnér altid True i maa_dele_session → telefonen kan dele sin egen session → fejler.
    monkeypatch.setattr(dd, "kraev_aktivt", lambda: regel)
    monkeypatch.setattr(wc, "current_user_id", lambda: bruger)
    monkeypatch.setattr(wc, "current_token_enhed", lambda: ("", app_id))
    monkeypatch.setattr(orr, "owner_user_id", lambda: "ejer")
    monkeypatch.setattr(dd, "er_betroet_desk", lambda u, a: desk and a == "desk-1")
    assert ka.maa_dele_session() is ventet, hvem


def test_registret_fejler_saa_maa_ingen_dele(monkeypatch):
    monkeypatch.setattr(dd, "kraev_aktivt", lambda: True)
    monkeypatch.setattr(wc, "current_user_id", lambda: "ejer")
    monkeypatch.setattr(wc, "current_token_enhed", lambda: ("", "desk-1"))
    monkeypatch.setattr(orr, "owner_user_id", lambda: "ejer")
    def boom(*a, **k):
        raise RuntimeError("databasen hikker")
    monkeypatch.setattr(dd, "er_betroet_desk", boom)
    assert ka.maa_dele_session() is False


def _kalder(fil: str, navn: str):
    træ = ast.parse((Path(__file__).resolve().parent.parent / fil).read_text(encoding="utf-8"))
    return [n for n in ast.walk(træ) if isinstance(n, ast.Call)
            and (getattr(n.func, "id", None) == navn or getattr(n.func, "attr", None) == navn)]


def test_stream_ruten_spoerger_paa_sessionen():
    # Uden session_id ville en delt session aldrig åbne code mode for telefonen.
    kald = _kalder("apps/api/jarvis_api/routes/chat_stream_v2.py", "kode_tilladt")
    assert kald and all(len(k.args) == 1 for k in kald)


def test_deling_kraever_en_klient_der_selv_maa():
    kald = _kalder("apps/api/jarvis_api/routes/chat_session_routes.py", "maa_dele_session")
    assert kald, "PUT remote-visible skal bede maa_dele_session om lov"
