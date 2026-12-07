"""De fem udfald — og hvorfor «fejlet» ikke er ét af dem (7/12-2026).

Bjørn: «En fejl rapporteret af klienten betyder ikke nødvendigvis, at
operationen ikke har haft sideeffekter. En mutation kan fejle efter delvis
gennemførelse.»

Testene her låser den skelnen. Den er ikke kosmetisk: den afgør om et
automatisk genforsøg kan fordoble en virkning.

## Målt 7/12-2026 — hvorfor nogle tests monkeypatcher

Værktøjsregistrets effekt-klasse er erklæret for meget få værktøjer. Målt på
de faktisk kaldte: `read_file` er `unknown`, `edit_file` er `unknown`, `bash`
er `unknown`. Kun `write_file` og `operator_bash` er `non_idempotent_write`,
og NUL er erklæret `read_only`.

Konsekvensen er konservativ og korrekt — alt bliver `PARTIAL` — men den gør
også `FAILED_DOCUMENTED`-grenen tom i drift. Testene der dækker den gren
monkeypatcher derfor klassifikationen i stedet for at påstå at et bestemt
værktøj er read_only. En test der antager en klassifikation der ikke findes
måler sin egen antagelse, ikke produktet.
"""
from __future__ import annotations

import pytest

from core.services import execution_outcome as eo


# ── afvist før execution ─────────────────────────────────────────────────
@pytest.mark.parametrize("status", ["gate_blocked", "duplicate_suppressed",
                                    "invalid_tool_call"])
def test_afvist_foer_execution_er_altid_sikkert_at_gentage(status):
    u = eo.klassificér(tool_name="write_file", status=status, dispatched=False)
    assert u.tilstand == eo.REJECTED
    assert u.sikkert_at_gentage is True, (
        "et kald der aldrig nåede en executor har intet at fortryde"
    )


def test_ikke_dispatch_uden_ok_er_afvist():
    u = eo.klassificér(tool_name="write_file", status="", dispatched=False)
    assert u.tilstand == eo.REJECTED
    assert u.sikkert_at_gentage is True


# ── gennemført ───────────────────────────────────────────────────────────
def test_ok_er_gennemfoert():
    u = eo.klassificér(tool_name="write_file", status="ok", dispatched=True)
    assert u.tilstand == eo.SUCCEEDED


# ── ukendt ───────────────────────────────────────────────────────────────
def test_dispatch_uden_svar_er_ukendt_og_ikke_sikkert():
    u = eo.klassificér(tool_name="write_file", status="unknown_outcome",
                       dispatched=True)
    assert u.tilstand == eo.UNKNOWN
    assert u.sikkert_at_gentage is False


def test_ukendt_udfald_paa_read_only_maa_gentages(monkeypatch):
    """K7's oprindelige dom: et læseværktøj kan ikke fordoble noget.

    Klassifikationen monkeypatches fordi INTET værktøj er erklæret read_only
    i dag (målt 7/12-2026). Uden patchen ville testen måle registret, ikke
    reglen.
    """
    monkeypatch.setattr(eo, "_er_beviseligt_uskadeligt", lambda _n: True)
    u = eo.klassificér(tool_name="et_laesevaerktoej", status="unknown_outcome",
                       dispatched=True)
    assert u.tilstand == eo.UNKNOWN
    assert u.sikkert_at_gentage is True


# ── fejl: dokumenteret vs. delvis — kernen i rettelsen ───────────────────
def test_fejl_paa_muterende_vaerktoej_er_delvis_ikke_fejlet():
    """Den vigtigste test i filen.

    Klienten svarede «error» på en skrivning. Indtil 7/12 blev det behandlet
    som et KENDT udfald, hvilket inviterer til et retry oven på en mulig
    mutation. Skrivningen kan være halvt gennemført.
    """
    u = eo.klassificér(tool_name="write_file", status="error", dispatched=True,
                       client_reported_error=True)
    assert u.tilstand == eo.PARTIAL, (
        "en fejl efter dispatch på et muterende værktøj må ikke kaldes "
        "dokumenteret — virkningen kan være delvis"
    )
    assert u.sikkert_at_gentage is False


def test_fejl_paa_erklaeret_read_only_er_dokumenteret(monkeypatch):
    monkeypatch.setattr(eo, "_er_beviseligt_uskadeligt", lambda _n: True)
    u = eo.klassificér(tool_name="et_laesevaerktoej", status="error",
                       dispatched=True, client_reported_error=True)
    assert u.tilstand == eo.FAILED_DOCUMENTED
    assert u.sikkert_at_gentage is True


def test_ukendt_effektklasse_behandles_som_farligst():
    """458 af 466 værktøjer har `unknown` effekt. «Ved det ikke» må ikke
    betyde «sikkert»."""
    u = eo.klassificér(tool_name="et_vaerktoej_uden_definition",
                       status="error", dispatched=True,
                       client_reported_error=True)
    assert u.tilstand == eo.PARTIAL
    assert u.sikkert_at_gentage is False


def test_maalt_at_intet_vaerktoej_er_read_only_i_dag():
    """Fakta-test: registret erklærer nul read_only (målt 7/12-2026).

    Den fastholder den konservative virkelighed, så ingen senere læser tror
    at FAILED_DOCUMENTED-grenen er aktiv i drift.
    """
    from core.tools.tool_definition_v2 import describe
    assert describe("read_file") is not None
    assert describe("read_file").effect_class != "read_only", (
        "read_file er nu erklæret read_only — opdater testen og dermed "
        "forventningen til hvor mange fejl der kan gentages sikkert"
    )


# ── retry-dommen ─────────────────────────────────────────────────────────
def test_delvis_maa_aldrig_gentages_automatisk():
    u = eo.klassificér(tool_name="write_file", status="error", dispatched=True)
    dom = eo.maa_gentages_automatisk(u, tool_name="write_file")
    assert dom.sikkert_at_gentage is False
    assert "menneske" in dom.grund


def test_ukendt_maa_aldrig_gentages_automatisk_uden_bevis():
    u = eo.klassificér(tool_name="gmail_send", status="unknown_outcome",
                       dispatched=True)
    dom = eo.maa_gentages_automatisk(u, tool_name="gmail_send")
    assert dom.sikkert_at_gentage is False


def test_afvist_forbliver_tilladt_gennem_dommen():
    u = eo.klassificér(tool_name="write_file", status="gate_blocked",
                       dispatched=False)
    dom = eo.maa_gentages_automatisk(u, tool_name="write_file")
    assert dom.sikkert_at_gentage is True


# ── beskrivelsen til modellen ────────────────────────────────────────────
def test_beskrivelse_advarer_ved_delvis_og_ukendt():
    delvis = eo.klassificér(tool_name="write_file", status="error",
                            dispatched=True)
    tekst = eo.beskriv(delvis)
    assert "delvist" in tekst.lower()
    assert "undersøg" in tekst.lower()

    ukendt = eo.klassificér(tool_name="write_file", status="unknown_outcome",
                            dispatched=True)
    tekst_u = eo.beskriv(ukendt)
    assert "ukendt" in tekst_u.lower()
    assert "gentag ikke" in tekst_u.lower()


def test_alle_fem_tilstande_er_forskellige():
    assert len(set(eo.ALLE)) == 5
    assert set(eo.ALLE) == {
        eo.REJECTED, eo.SUCCEEDED, eo.FAILED_DOCUMENTED, eo.PARTIAL, eo.UNKNOWN
    }
