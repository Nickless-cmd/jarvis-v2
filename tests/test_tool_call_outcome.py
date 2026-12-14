"""Værktøjskaldets udfald er TRE tilstande, ikke to — kontrakten og dens aftagere.

MAALT 6/12-2026, før denne kontrakt: begge skrivesteder spurgte
``"error" if is_error else "ok"``. Et kald der ALDRIG fik et resultat har
intet ``is_error``, så manglende evidens blev bogført som observeret succes.
``agent_runtime_base`` hardcodede endda ``status="ok"`` uanset hvad
værktøjet svarede.

Kontrakten i ``core/services/tool_call_outcome.py`` siger:

    ok       observeret succes
    error    observeret fejl
    unknown  utilstrækkelig evidens til at afgøre udfaldet

``unknown`` må hverken tælle som succes eller automatisk afvise en leverance.

SKÆRPET 6/12-2026 efter review. Tre fejl var ægte:

1. ``{}``, ``{status: "weird"}``, ``{exit_code: null}`` og ugyldig JSON faldt
   alle igennem til ``ok`` — alt ulæseligt så ud som observeret succes.
2. ``is_error=False`` returnerede ``ok`` FØR payloaden blev læst, så en
   adapter der hardcoder ``False`` kunne overtrumfe et ``status: "error"``
   der stod lige ved siden af. MAALT: 17 rækker med ``MANDATE_DENIED`` stod
   som ``ok`` i produktionen.
3. ``completed``/``done`` stod i succes-mængden. De betyder AFLUTTET, ikke
   LYKKEDES — Codex' dom ligger i ``exit_code``, ikke i status-strengen.

Bar tekst uden envelope er nu ``unknown``: indhold er ikke en dom.
"""
from __future__ import annotations

import json

import pytest


# ── klassificeringen ────────────────────────────────────────────────────────

def test_intet_resultat_er_unknown_ikke_ok():
    """Kaldet fik aldrig svar. Det er den fejl kontrakten findes for."""
    from core.services.tool_call_outcome import UNKNOWN, classify

    assert classify(None) == UNKNOWN
    assert classify("") == UNKNOWN
    assert classify("   ") == UNKNOWN


def test_observeret_fejl_er_error():
    from core.services.tool_call_outcome import ERROR, classify

    assert classify('{"status": "error", "error": "nope"}') == ERROR
    assert classify('{"status": "denied"}') == ERROR
    assert classify('{"status": "failed"}') == ERROR
    assert classify('{"exit_code": 1}') == ERROR
    assert classify('{"exit_code": 127, "stderr": "not found"}') == ERROR
    assert classify('{"timed_out": true}') == ERROR
    assert classify('{"error": "boom"}') == ERROR


def test_observeret_succes_er_ok():
    from core.services.tool_call_outcome import OK, classify

    assert classify('{"status": "ok", "result": "done"}') == OK
    assert classify('{"exit_code": 0}') == OK


def test_exit_kode_nul_er_ikke_en_fejl():
    """``exit_code: 0`` er det STÆRKESTE succes-signal der findes."""
    from core.services.tool_call_outcome import OK, classify

    assert classify('{"exit_code": 0, "output": "hej"}') == OK


def test_exit_kode_null_er_ikke_en_fejl_men_heller_ikke_bevis():
    """Codex sender ``exit_code: null`` mens kaldet kører. ``null`` er ikke 0
    og ikke en fejl — den er fraværende, og fravær må ikke læses som succes.

    RETTET 6/12-2026: denne test hed det rigtige i navnet og det modsatte i
    assertionen — den godkendte ``ok``."""
    from core.services.tool_call_outcome import UNKNOWN, classify

    assert classify('{"exit_code": null, "output": "delvist"}') == UNKNOWN
    assert classify('{"exit_code": null}') == UNKNOWN
    # ``completed`` er AFLUTTET, ikke LYKKEDES. Uden en exit-kode er der
    # ingen dom — også når status-strengen lyder beroligende.
    assert classify('{"exit_code": null, "status": "completed"}') == UNKNOWN


def test_exit_kode_af_forkert_type_er_ikke_nul():
    """En bool eller en fraktionel float er ikke en exit-kode.

    ``int(False) == 0`` og ``int(0.5) == 0``, så begge blev læst som «kommandoen
    lykkedes» — en typefejl der ser ud som en dom. Målt 6/12-2026 efter review:
    ``{"exit_code": false}`` og ``{"exit_code": 0.5}`` gav begge ``ok``.
    """
    from core.services.tool_call_outcome import ERROR, OK, UNKNOWN, classify

    assert classify('{"exit_code": false}') == UNKNOWN
    assert classify('{"exit_code": 0.5}') == UNKNOWN
    assert classify('{"exit": false}') == UNKNOWN
    # En HEL float er numerisk en kode og må ikke afvises af type-forsigtighed.
    assert classify('{"exit_code": 0.0}') == OK
    assert classify('{"exit_code": 2.0}') == ERROR
    # En bool er ikke en kode, uanset hvilken vej den peger.
    assert classify('{"exit_code": true}') == UNKNOWN
    # Tekst-nul er stadig et heltal i tekstform.
    assert classify('{"exit_code": "0"}') == OK
    assert classify('{"exit_code": "abc"}') == UNKNOWN


def test_adapterens_egen_dom_vejer_tungest():
    """Adapterens observerede fejl vinder — men en hardcodet ``False`` må
    ikke overtrumfe fejl-eviden der står i payloaden."""
    from core.services.tool_call_outcome import ERROR, OK, classify

    # Adapteren siger fejl — så er det fejl, uanset hvad preview'en ligner.
    assert classify('{"status": "ok"}', is_error=True) == ERROR
    # Adapteren siger succes, og payloaden modsiger det ikke.
    assert classify('{"status": "ok"}', is_error=False) == OK
    assert classify("bar tekst uden dom", is_error=False) == OK, (
        "en adapter der SELV observerede succes er den envelope der mangler "
        "for bar tekst")
    # Adapteren siger False, men payloaden siger error. Fejl-eviden vinder:
    # det var præcis her de 17 MANDATE_DENIED-rækker blev ``ok``.
    assert classify('{"status": "error"}', is_error=False) == ERROR
    assert classify('{"status": "denied"}', is_error=False) == ERROR
    assert classify('{"exit_code": 1}', is_error=False) == ERROR
    # Adapteren VED det ikke — så læses resultatet.
    assert classify('{"status": "error"}', is_error=None) == ERROR
    assert classify(None, is_error=None) == "unknown"


def test_ukendt_status_streng_er_ikke_succes():
    """En status vi ikke kender må ikke glide igennem som ok. Den er netop
    hvad ``unknown`` findes for at kunne sige højt.

    RETTET 6/12-2026: testen hed det rigtige og asserterede det modsatte —
    ``{"status": "weird"}`` blev godkendt som ``ok``."""
    from core.services.tool_call_outcome import UNKNOWN, classify

    assert classify("") == UNKNOWN
    assert classify('{"status": "weird"}') == UNKNOWN
    assert classify('{"status": "in_progress"}') == UNKNOWN


def test_tomt_objekt_og_ugyldig_json_er_ikke_succes():
    """``{}`` bærer ingen dom, og et afkortet JSON-objekt er fravær af
    evidens — ikke evidens for succes."""
    from core.services.tool_call_outcome import UNKNOWN, classify

    assert classify("{}") == UNKNOWN
    assert classify("{}", is_error=None) == UNKNOWN
    assert classify('{"text": "indhold uden dom"}') == UNKNOWN
    assert classify("{ugyldig json") == UNKNOWN


def test_bar_tekst_er_ikke_succes_uden_envelope():
    """GPT's krav: ikke-tom tekst er ikke i sig selv bevis.

    MAALT 6/12-2026: 687 af 800 produktionsrækker er bar tekst (``OK``,
    ``112 lines, 4622 bytes``). De er IKKE omskrevet historisk — men et nyt
    kald uden en envelope der bekræfter udfaldet er ``unknown``, ikke ``ok``.
    """
    from core.services.tool_call_outcome import UNKNOWN, classify

    assert classify("README.md er på 148 linjer.") == UNKNOWN
    assert classify("OK") == UNKNOWN
    assert classify("Command exited with code 0.") == UNKNOWN, (
        "en exit-kode i en TEKST er en keyword-gate, ikke en envelope")


def test_afsluttet_er_ikke_lykkedes():
    """``completed``/``done`` beskriver livscyklus. Dommen er exit-koden."""
    from core.services.tool_call_outcome import ERROR, UNKNOWN, classify

    assert classify('{"status": "completed"}') == UNKNOWN
    assert classify('{"status": "done"}') == UNKNOWN
    assert classify('{"status": "completed", "exit_code": 1}') == ERROR
    assert classify('{"status": "completed", "exit_code": 0}') == "ok"


def test_adapterens_dom_naas_gennem_en_livscyklus_status():
    """AGY sender ``outcome.status = step.state = "DONE"`` — og DET er ikke en dom.

    Målt 6/12-2026: ``classify({"status": "DONE", …}, is_error=False)`` gav
    ``unknown``, fordi livscyklus-grenen returnerede FØR adapterens egen dom
    blev læst (step 3). Et observeret vellykket AGY-kald blev dermed ikke-ok i
    DB. En livscyklus-streng må ikke skygge for en dom der faktisk findes.
    """
    from core.services.tool_call_outcome import OK, UNKNOWN, classify

    # Den MÅLTE AGY-envelope for et vellykket værktøjskald (agy 1.5.25).
    agy_succes = {"status": "DONE",
                  "output": "Command exited with code 0.\n\nCommand output:\nTEST123"}
    assert classify(agy_succes, is_error=False) == OK
    # Uden adapterens dom er livscyklus stadig ikke et udfald.
    assert classify(agy_succes) == UNKNOWN
    # Og en observeret nul-exit er en dom i sig selv, uanset status-strengen.
    assert classify({"status": "DONE", "exit_code": 0}) == OK


def test_fejlet_mcp_kald_er_error():
    """Et MCP-kald der fejlede bærer fejlen i sit eget felt."""
    from core.services.tool_call_outcome import ERROR, classify

    assert classify(json.dumps({
        "status": "error", "error": "mcp server unreachable",
        "server": "nexus"})) == ERROR


def test_livscyklus_er_ikke_udfald():
    from core.services.tool_call_outcome import (
        LIFECYCLE, OUTCOMES, is_indeterminate, is_success,
    )

    assert not (LIFECYCLE & set(OUTCOMES)), "livscyklus må ikke blande sig med udfald"
    assert is_success("running") is False
    assert is_indeterminate("running") is True
    assert is_indeterminate("queued") is True
    assert is_success("unknown") is False, "unknown er ikke succes"
    assert is_indeterminate("unknown") is True


# ── opgørelsen ──────────────────────────────────────────────────────────────

def test_summarize_taeller_ikke_i_gang_som_succes():
    from core.services.tool_call_outcome import summarize

    rows = [
        {"status": "ok"},
        {"status": "ok"},
        {"status": "error"},
        {"status": "unknown"},
        {"status": "running"},
        {"status": "queued"},
        {"status": "en-streng-vi-ikke-kender"},
    ]
    ud = summarize(rows)
    assert ud["ok"] == 2, "et kald i gang er IKKE et bevis på succes"
    assert ud["error"] == 1
    assert ud["unknown"] == 2, "en ukendt streng er ukendt, ikke ok"
    assert ud["i_gang"] == 2


def test_summarize_paa_tom_liste():
    from core.services.tool_call_outcome import summarize

    assert summarize([]) == {"ok": 0, "error": 0, "unknown": 0, "i_gang": 0}


# ── skrivestederne: kontrakten skal faktisk bruges ─────────────────────────

def test_cli_bogfoeringen_bruger_kontrakten():
    """Et kald uden resultat må ikke længere skrives som ``ok``."""
    import inspect

    from core.services import agent_cli_backend as b

    kilde = inspect.getsource(b._bogfoer_cli_vaerktoejskald)
    assert "classify(" in kilde, (
        "CLI-bogføringen klassificerer ikke udfaldet — et kald uden resultat "
        "bliver igen skrevet som ok")
    assert 'status="error" if' not in kilde, (
        "den gamle to-tilstands-form er tilbage: tomt resultat bliver ok")


def test_agent_loop_bogfoeringen_hardcoder_ikke_ok():
    """``status="ok"`` uanset udfald var den anden halvdel af fejlen."""
    import inspect

    from core.services import agent_runtime_base as b

    kilde = inspect.getsource(b._bogfoer_vaerktoejskald)
    # Kommentarer strippes FOERST: forklaringen på fejlen citerer netop den
    # streng testen forbyder, og en vagt der greper rå kildetekst fælder sin
    # egen dokumentation. (Samme mønster nabo-testen har været igennem.)
    kode = "\n".join(ln for ln in kilde.splitlines()
                     if not ln.strip().startswith("#"))
    assert "classify(" in kode, "agent-loop-bogføringen klassificerer ikke udfaldet"
    assert 'status="ok"' not in kode, "status er hardcodet til ok igen"


# ── skrivestien ende-til-ende: rigtige rækker, rigtige statusser ───────────

def _kald(monkeypatch, tmp_path, svar, *, tool_use_id="toolu_1"):
    """Kør den ægte ``_bogfoer_cli_vaerktoejskald`` mod en isoleret database.

    ``connect`` patches i det modul der EJER bindingen (``db_agent_runtime``),
    ikke via ``DB_PATH``: modulet har bundet funktionen ved import, så en
    sti-patch rammer ikke og testen ville skrive i produktion. Forbindelsen
    sætter ``row_factory`` som produktionens ``connect`` gør — uden det fejler
    genlæsningen, og ``create_agent_tool_call`` sluger fejlen og returnerer
    ``{}``, så testen måler intet.
    """
    import sqlite3

    import core.runtime.db_agent_runtime as rt

    db_sti = tmp_path / "t.db"

    def _connect():
        c = sqlite3.connect(db_sti)
        c.row_factory = sqlite3.Row
        return c

    monkeypatch.setattr(rt, "connect", _connect)

    from core.services.agent_cli_backend import _bogfoer_cli_vaerktoejskald

    tool_uses = [{"id": tool_use_id, "name": "Read", "input": {"file_path": "/x"}}]
    tool_results = [] if svar is None else [{
        "tool_use_id": tool_use_id,
        "preview": svar.get("preview", ""),
        "is_error": svar.get("is_error", False),
    }]
    n = _bogfoer_cli_vaerktoejskald(
        {"agent_id": "agent-x"}, "run-x", tool_uses, tool_results)
    assert n == 1

    rows = rt.list_agent_tool_calls(run_id="run-x", limit=10)
    assert len(rows) == 1
    return rows[0]


def test_ende_til_ende_kald_uden_resultat_bliver_unknown(monkeypatch, tmp_path):
    """Den ægte fejl: værktøjet blev kaldt, men der kom intet svar tilbage."""
    rad = _kald(monkeypatch, tmp_path, None)
    assert rad["status"] == "unknown", (
        "et kald uden resultat blev skrevet som noget andet end unknown — "
        "manglende evidens ser igen ud som en dom")


def test_ende_til_ende_fejl_er_error(monkeypatch, tmp_path):
    rad = _kald(monkeypatch, tmp_path,
                {"preview": "permission denied", "is_error": True})
    assert rad["status"] == "error"


def test_ende_til_ende_succes_er_ok(monkeypatch, tmp_path):
    rad = _kald(monkeypatch, tmp_path, {"preview": "148 linjer", "is_error": False})
    assert rad["status"] == "ok"


def test_ende_til_ende_fejl_i_payloaden_vinder_over_adapterens_false(
        monkeypatch, tmp_path):
    """Målt fejl: adapteren sagde ``is_error=False`` mens resultatet sagde
    ``denied``. Rækken blev ``ok``. Nu vinder payloadens fejl-eviden."""
    rad = _kald(monkeypatch, tmp_path, {
        "preview": json.dumps({"status": "denied", "code": "MANDATE_DENIED"}),
        "is_error": False})
    assert rad["status"] == "error", (
        "en mekanisk afvist handling blev igen bogført som gennemført")


# ── læserne må ikke behandle unknown som succes ────────────────────────────

def test_frontendens_bekraeftelse_kraever_ok():
    """``bekræftet()`` i rækkevisningen bygger en diff af argumenterne når
    kaldet er bekræftet. Et ``unknown`` må aldrig bekræfte noget."""
    from pathlib import Path

    kilde = Path("apps/jarvis-desk/src/components/rich/raekkeKroppe.tsx").read_text()
    blok = kilde[kilde.index("function bekræftet("):]
    blok = blok[:blok.index("\n}")]
    assert "=== 'ok'" in blok, (
        "bekræftet() sammenligner ikke med 'ok' — et unknown- eller "
        "running-kald ville blive behandlet som bekræftet")


def test_fladen_taeller_udfald_og_viser_dem():
    """API'et og Desk skal kunne se fordelingen, ikke kun antallet."""
    from core.services import agent_runtime_surfaces as s

    kilde = __import__("inspect").getsource(s.enrich_agent_surface)
    assert "summarize(" in kilde, "fladen opgør ikke udfaldene"
    assert "tool_call_outcomes" in kilde, "fladen eksponerer ikke opgørelsen"
