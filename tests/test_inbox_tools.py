"""De tre indbakke-vaerktoejer — Opgave 5 (rev3-kontrakten).

Et vaerktoejsnavn bor **fem** steder: skema, eksekutor, dispatch, desk og mobil.
Målt 2/10-2026 ramte jeg tre af de fem i foerste forsoeg, og en AST-sletning
efterlod en tom indre dict — gyldig Python, så compileall tav.

Rev3: beslutninger kræver autentificeret scope OG en bundet raekke. Fixturen
`world` (tests/inbox_admission_support.py) seeder users-raekkerne og laver
bundne poster gennem `register()`. `canonical_owner` patches til identitet,
som de oevrige rev3-tests goer.
"""
from __future__ import annotations

import json
import pathlib

import pytest

from tests.inbox_admission_support import world, register

BJORN = "owner"
NAVNE = ("inbox", "inbox_ack", "inbox_done", "inbox_drop")


@pytest.fixture
def inbox(world, monkeypatch):
    """Autentificeret owner-scope + bundne poster i den isolerede runtime."""
    from core.identity.workspace_context import set_context, reset_context
    from core.services import inbox_binding
    from core.tools import inbox_tools

    from core.services import inbox_source_adapters, inbox_state

    monkeypatch.setattr(inbox_binding, "canonical_owner", lambda v: str(v or "").strip())
    actual_adapter = inbox_source_adapters.adapter
    monkeypatch.setattr(inbox_source_adapters, "adapter",
        lambda kind: None if kind == "self_wakeup" else actual_adapter(kind))
    monkeypatch.setattr(inbox_state, "_luk_kilden", lambda row: {"status": "ok"})
    token = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=world[3])
    yield world, inbox_tools
    reset_context(token)


def _post(world, kind="self_wakeup", source="src-1", occurrence="1", sid=None):
    """Én bundet post i owner-hjemmet."""
    auth = world[-1](kind, sid=sid or world[3], source=source, occurrence=occurrence)
    return register(world, auth)["post"]


# ── Alle fem lag ────────────────────────────────────────────────────────────

def test_alle_tre_staar_i_SKEMAET_med_intakt_indre_dict():
    from core.tools.simple_tools_definitions import TOOL_DEFINITIONS
    navne = [d["function"]["name"] for d in TOOL_DEFINITIONS
             if isinstance(d.get("function"), dict) and d["function"].get("name")]
    for n in NAVNE:
        assert n in navne, f"{n} mangler i skemaet"
    assert all(isinstance(d.get("function"), dict) and d["function"].get("name")
               for d in TOOL_DEFINITIONS), "et skema har mistet sin indre dict"


def test_alle_tre_staar_i_DISPATCH():
    from core.tools.simple_tools import _TOOL_HANDLERS
    for n in NAVNE:
        assert n in _TOOL_HANDLERS, f"{n} har skema men ingen eksekutor"
        assert callable(_TOOL_HANDLERS[n])


def test_alle_tre_SENDES_altid_til_modellen():
    from core.tools.copilot_tool_pruning import TIER_1_PRIORITY
    for n in NAVNE:
        assert n in TIER_1_PRIORITY, f"{n} sendes ikke — naegtelsen er uden udvej"


def test_alle_tre_er_i_SCOPE_for_baade_chat_og_code():
    from core.tools.tool_scoping import (
        CHAT_MODE_TOOLS_BASE, CODE_MODE_TOOLS_BASE, OWNER_ONLY_TOOLS)
    for n in NAVNE:
        assert n in CHAT_MODE_TOOLS_BASE, f"{n} strippes i chat mode"
        assert n in CODE_MODE_TOOLS_BASE, f"{n} strippes i code mode"
        assert n not in OWNER_ONLY_TOOLS, f"{n} er owner-only"


def test_desk_OG_mobil_har_en_etikette_til_hver():
    desk = pathlib.Path("apps/jarvis-desk/src/lib/toolRegistry.ts").read_text()
    for n in NAVNE:
        assert f"{n}:" in desk, f"desk mangler en etikette til {n}"
    mobil = pathlib.Path("apps/mobile/src/lib/krop.ts").read_text()
    assert "'inbox'" in mobil, "mobilen kender ikke inbox"


# ── Et tomt kald giver en TYPET fejl, ikke en undtagelse ────────────────────

def test_et_TOMT_kald_giver_en_typet_fejl(inbox):
    world, tools = inbox
    assert tools._exec_inbox_done({})["status"] == "error"
    assert tools._exec_inbox_done(None)["status"] == "error"
    assert tools._exec_inbox_drop({"id": "x"})["status"] == "error"
    assert tools._exec_inbox_drop({"reason": "y"})["status"] == "error"


def test_UDEN_autentificeret_bruger_svares_typet(inbox):
    from core.identity import workspace_context as wc
    world, tools = inbox
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(wc, "current_user_id", lambda: "")
        for fn, a in ((tools._exec_inbox, {}),
                      (tools._exec_inbox_done, {"id": "x"}),
                      (tools._exec_inbox_drop, {"id": "x", "reason": "y"})):
            r = fn(a)
            assert r["status"] == "error" and "bruger" in r["error"]


def test_vaerktoejerne_tager_IKKE_et_bruger_id_som_parameter(inbox):
    world, tools = inbox
    for d in tools.INBOX_TOOL_DEFINITIONS:
        felter = set((d["function"].get("parameters") or {}).get("properties") or {})
        for forbudt in ("bruger_id", "user_id", "bruger", "user"):
            assert forbudt not in felter, f"{d['function']['name']} tager {forbudt}"


# ── Adfærd ──────────────────────────────────────────────────────────────────

def test_inbox_viser_poster_som_TEKST_uden_payload(inbox):
    world, tools = inbox
    post = _post(world, source="job-bglj7")
    r = tools._exec_inbox({})
    assert r["status"] == "ok"
    assert post["kilde_id"] in r["tekst"]
    assert "indbakke" not in r, "den rå struktur er tilbage i svaret"


def test_en_TOM_indbakke_siger_det_frem_for_seks_tomme_overskrifter(inbox):
    world, tools = inbox
    r = tools._exec_inbox({})
    assert r["status"] == "ok"
    assert r["tekst"] == "Indbakken er tom."
    for titel in ("VENTER PAA DIG", "I GANG", "PAA VEJ", "PLANLAGTE"):
        assert titel not in r["tekst"]


def test_inbox_returnerer_TEKST_og_INTET_payload(inbox):
    world, tools = inbox
    lang = ("noget jeg selv har lovet " * 12).strip()
    post = _post(world, source="dec_lang")
    r = tools._exec_inbox({})
    raa = json.dumps(r, ensure_ascii=False)
    assert "indbakke" not in r, "den rå struktur er tilbage i svaret"
    assert lang not in raa, "den FULDE beskrivelse stod i vaerktoejssvaret"
    assert post["kilde_id"] in r["tekst"], "posten forsvandt helt"


def test_inbox_done_paa_et_UKENDT_id_er_en_FEJL_ikke_et_ok(inbox):
    world, tools = inbox
    r = tools._exec_inbox_done({"id": "findes-ikke"})
    assert r["status"] == "error"
    assert r["id"] == "findes-ikke"


def test_inbox_done_lukker_posten_og_inbox_falder(inbox):
    world, tools = inbox
    post = _post(world, source="job-1")
    assert tools._exec_inbox_done({"id": post["kilde_id"]})["status"] == "ok"
    r = tools._exec_inbox({})
    assert r["antal_venter_paa_dig"] == 0
    assert world[1].hent(bruger_id=BJORN, kilde_id=post["kilde_id"])["status"] == \
        world[1].STATUS_DONE


def test_inbox_drop_kraever_en_grund_og_gemmer_den(inbox):
    world, tools = inbox
    post = _post(world, source="job-2")
    assert tools._exec_inbox_drop({"id": post["kilde_id"], "reason": "   "})["status"] \
        == "error"
    assert tools._exec_inbox_drop(
        {"id": post["kilde_id"], "reason": "ikke relevant"})["status"] == "ok"
    assert world[1].hent(bruger_id=BJORN,
                         kilde_id=post["kilde_id"])["afgjort_grund"] == "ikke relevant"


def test_en_ANDEN_brugers_post_kan_ikke_lukkes(inbox):
    world, tools = inbox
    # rev3: posten ligger i `other`-hjemmet, ikke i owner-scope -> ikke synlig
    world[1].opret_eller_hent(bruger_id="other", kildetype="job",
        kilde_id="job-andens", verificeret_ejer="other",
        kraever_handling=True, beskrivelse="andens post")
    assert tools._exec_inbox_done({"id": "job-andens"})["status"] == "error"
    assert world[1].hent(bruger_id="other",
                         kilde_id="job-andens")["status"] == world[1].STATUS_AABEN


def test_en_AUTONOM_koersel_kan_ikke_afvise_principalens_bloker(inbox):
    from core.services import run_autonomy_context as rac
    world, tools = inbox
    post = _post(world, source="flag-bjorn")
    world[1].opret_eller_hent(bruger_id=BJORN, kildetype="flag",
        kilde_id=post["kilde_id"], verificeret_ejer=BJORN,
        kraever_handling=True, beskrivelse="Bjoern kraever dette", bloker=True)
    token = rac.set_autonomous(True)
    try:
        r = tools._exec_inbox_drop({"id": post["kilde_id"], "reason": "orker ikke"})
        assert r["status"] == "error", "en autonom koersel ophaevede bloker"
    finally:
        rac.reset_autonomous(token)


def test_en_SYNLIG_tur_kan_stadig_afvise_bloker(inbox):
    world, tools = inbox
    post = _post(world, source="flag-bjorn")
    assert tools._exec_inbox_drop(
        {"id": post["kilde_id"], "reason": "jeg ombestemte mig"})["status"] == "ok"
    assert world[1].hent(bruger_id=BJORN,
                         kilde_id=post["kilde_id"])["status"] == world[1].STATUS_DROP
