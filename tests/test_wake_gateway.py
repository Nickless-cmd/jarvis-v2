"""Én vækker: kilder SIGNALERER via gatewayen, indbakken VURDERER og vækker.

Bjørn 11/11-2026: «kun en vækker (inbox) og de andre sender signalet til
inbox'en, den vurderer signalet og vækker.»
"""
from __future__ import annotations

import ast
import logging
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import pytest

from core.runtime import db_inbox

BRUGER = "bjorn"


@pytest.fixture
def inbox_db(monkeypatch, tmp_path):
    sti = tmp_path / "gw.db"

    @contextmanager
    def _connect():
        k = sqlite3.connect(sti)
        k.row_factory = sqlite3.Row
        try:
            yield k
            k.commit()
        finally:
            k.close()

    monkeypatch.setattr(db_inbox, "connect", _connect)
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    return sti


@pytest.fixture
def waker(monkeypatch):
    """Waker med en optaget-tæller i stedet for et rigtigt run."""
    from core.services import inbox_idle_waker as w

    starter: list[dict] = []
    monkeypatch.setattr(w, "_maal_session", lambda post: "chat-1")
    monkeypatch.setattr(w, "_session_er_aktiv", lambda session_id: False)
    monkeypatch.setattr(w, "_noget_koerer", lambda: False)
    monkeypatch.setattr(
        w, "_start_run",
        lambda tekst, *, session_id, user_id, task_id="", permission_session="",
        origin="", max_tool_calls=0, max_seconds=0.0, tool_scope="",
        kilde_id="", kildetype="": starter.append(
            {"tekst": tekst, "session": session_id, "task_id": task_id,
             "permission_session": permission_session, "origin": origin,
             "max_tool_calls": max_tool_calls, "max_seconds": max_seconds,
             "tool_scope": tool_scope, "kilde_id": kilde_id,
             "kildetype": kildetype}) or True)
    w.starter = starter  # type: ignore[attr-defined]
    return w


def _anmod(**kw):
    from core.services.wake_gateway import anmod_om_vaekning

    # `test-kilde` staar IKKE paa forbudslisten, saa den maa vaekke samtalen.
    # Det er med vilje: forbudslisten er negativ (se `CHAT_FORBUDTE_KILDER`),
    # saa en ukendt kilde ikke bliver slukket ved et uheld. Afvisningen testes
    # i `test_forbudt_kilde_faar_ingen_samtale`.
    kw.setdefault("kilde", "test-kilde")
    kw.setdefault("sag", "sag-1")
    kw.setdefault("tekst", "gør noget")
    kw.setdefault("bruger_id", BRUGER)
    return anmod_om_vaekning(**kw)


# ── gatewayen starter ikke selv et run ──────────────────────────────────────

def test_gateway_registers_verified_home_without_start(world, monkeypatch):
    monkeypatch.setattr('core.services.visible_autonomous_run.start_autonomous_run',
                        lambda *a, **k: pytest.fail('registration started a model'))
    result = register(world, world[-1]())
    assert result['status'] == 'queued'
    assert result['post']['session_id'] == world[3]
    assert result['post']['admitted_run_id'] == ''


def test_source_namespaces_do_not_collapse_same_display_case(world):
    first = register(world, world[-1]('nexus'))
    second = register(world, world[-1]('side_task'))
    assert first['kilde_id'] != second['kilde_id']
    assert first['status'] == second['status'] == 'queued'
    assert register(world, world[-1]('side_task'))['status'] == 'deduped'


def test_forbudt_kilde_faar_ingen_samtale(inbox_db, waker):
    """CHAT-GRAENSEN i gatewayen, 26/11-2026.

    Alle vaekningskilder gaar gennem `anmod_om_vaekning`. Foer spurgte ingen af
    dem om HVEM der maatte give en post en samtale-adresse — adressen blev blot
    givet videre. Maalt i drift: `origin='side_tasks'` havde vaekket en
    chat-session 7 gange.

    Posten skrives stadig (den kan ses i indbakken), men uden en samtale-adresse
    returnerer `_maal_session` tom, og saa venter den i stedet for at starte et
    run midt i en samtale.
    """
    from core.services.wake_gateway import maa_vaekke_chat

    _anmod(kilde="side_tasks", sag="forbudt-1", session_id="chat-bjoern")
    waker.vaek_paa_aabne_poster(bruger_id=BRUGER)

    assert waker.starter == [], (
        "en side-opgave fik lov at vaekke en samtale — praecis det Bjorn forbod"
    )
    assert maa_vaekke_chat("side_tasks") is False
    assert maa_vaekke_chat("living_executive") is False


def test_unknown_source_parks_even_with_real_owner_and_session(world):
    result = _anmod(bruger_id='owner', session_id=world[3], importance='critical')
    assert result['status'] == 'parked'
    assert result['grund'] == 'unknown_source'
    assert result['post']['session_id'] == ''


def test_waker_uses_verified_home_and_durable_text(world, monkeypatch):
    from core.services import inbox_idle_waker as w
    post = register(world, world[-1]())['post']
    seen = record_admitted_starts(monkeypatch)
    assert w.vaek_paa_aabne_poster(bruger_id='owner')['vaekket'] == 1
    assert seen[0]['text'] == post['beskrivelse']
    assert seen[0]['session_id'] == world[3]


def test_budget_reaches_admitted_start(world, monkeypatch):
    from core.services import inbox_idle_waker as w
    register(world, world[-1](), max_tool_calls=7, max_seconds=23)
    seen = record_admitted_starts(monkeypatch)
    assert w.vaek_paa_aabne_poster(bruger_id='owner')['vaekket'] == 1
    assert (seen[0]['max_tool_calls'], seen[0]['max_seconds']) == (7, 23)
    assert seen[0]['tool_scope'] == 'code'


def test_task_is_preserved_but_permissions_cannot_come_from_another_home(world, monkeypatch):
    from core.services import inbox_idle_waker as w
    auth = world[-1]()
    assert register(world, auth, permission_session=world[4])['status'] == 'rejected'
    register(world, auth, task_id='task-origin', permission_session=world[3])
    seen = record_admitted_starts(monkeypatch)
    assert w.vaek_paa_aabne_poster(bruger_id='owner')['vaekket'] == 1
    assert seen[0]['task_id'] == 'task-origin'
    assert seen[0]['permission_session'] == world[3]


# ── indbakkens vurdering gælder stadig ──────────────────────────────────────

def test_post_der_ikke_kraever_handling_vaekker_ikke(inbox_db, waker):
    db_inbox.opret_eller_hent(
        bruger_id=BRUGER, kildetype="info", kilde_id="i-1",
        verificeret_ejer=db_inbox.EJER_JARVIS, kraever_handling=False,
        beskrivelse="bare info")
    assert waker.kandidater(BRUGER) == []
    assert waker.vaek_paa_aabne_poster(bruger_id=BRUGER)["vaekket"] == 0
    assert waker.starter == []


def test_post_uden_verificeret_ejer_vaekker_ikke(inbox_db, waker):
    db_inbox.opret_eller_hent(
        bruger_id=BRUGER, kildetype="vaekning", kilde_id="vaek-ukendt",
        verificeret_ejer=db_inbox.EJER_UKENDT, kraever_handling=False,
        beskrivelse="hvem er jeg")
    assert waker.kandidater(BRUGER) == []
    assert waker.vaek_paa_aabne_poster(bruger_id=BRUGER)["vaekket"] == 0
    assert waker.starter == []


def test_exact_home_busy_queues_without_a_second_turn(world, monkeypatch):
    from core.services import inbox_idle_waker as w
    register(world, world[-1]())
    seen = record_admitted_starts(monkeypatch)
    monkeypatch.setattr(w, '_session_er_aktiv', lambda _: True)
    assert w.vaek_paa_aabne_poster(bruger_id='owner')['vaekket'] == 0
    assert not seen


# ── self-safe og SYNLIG ─────────────────────────────────────────────────────

def test_gateway_storage_failure_is_typed_and_logged(world, monkeypatch, caplog):
    def fail(**_):
        raise OSError('fixture storage unavailable')
    monkeypatch.setattr('core.runtime.db_inbox_admission.register_occurrence', fail)
    result = register(world, world[-1]())
    assert result['status'] == 'rejected' and result['grund'] == 'authority_unavailable'
    assert 'registration failed' in caplog.text


@pytest.mark.parametrize("felt,grund", [
    ({"kilde": ""}, "mangler_kilde"),
    ({"sag": "  "}, "mangler_sag"),
    ({"tekst": ""}, "mangler_tekst"),
])
def test_afviser_med_grund(inbox_db, felt, grund):
    kv = _anmod(**felt)
    assert kv["status"] == "rejected" and kv["grund"] == grund, kv


# ── vagten: der findes kun ÉN vej til et run ────────────────────────────────

REPO = Path(__file__).resolve().parents[1]
STARTERE = {"start_autonomous_run", "start_autonomous_stream_run"}

#: Filer der må NÆVNE en run-starter. Hver har en kategori:
#:   infra   — definerer/re-eksporterer starteren
#:   waker   — den ENESTE vækker (indbakken)
#:   kanal   — svar på et menneskes besked (ikke en vækning)
#:   arbejde — baggrundsarbejde uden en modtager: et run der materialiserer
#:             noget for SYSTEMET, ikke en besked til et menneske. Det hører
#:             ikke i wake_gateway, fordi der ikke findes nogen at vække.
#:   gaeld   — en rigtig vækning der endnu kalder direkte og SKAL migreres
#: Listen må kun blive kortere. Et nyt kaldested uden om gatewayen fejler her.
TILLADT: dict[str, str] = {
    "core/services/visible_autonomous_run.py": "infra",
    "core/services/autonomous_stream_run.py": "infra",
    "core/services/visible_runs.py": "infra",
    "core/services/inbox_idle_waker.py": "waker",
    # Tilføjet 22/11-2026, og det gør listen længere — med vilje, fordi
    # kategorien er ny og ikke gæld. curriculum-focus-handleren startede
    # 20/11 et autonomt run (origin ``work``) for at indfri et læringsmål:
    # et run for systemets skyld, ikke en vækning af et menneske. Det er
    # præcis sondringen der blev målt 12/11 — rutiner og arbejde er autonome
    # sessioner, ikke vækninger. Uden denne linje fejlede vagten på en
    # kørsel der gør det rigtige.
    "core/services/task_worker.py": "arbejde",
    "core/services/discord_gateway.py": "kanal",
    "core/services/telegram_gateway.py": "kanal",
    "apps/api/jarvis_api/routes/plugins.py": "kanal",
    "core/services/dreaming_session.py": "gaeld",
    "core/services/routine_trigger_adapters.py": "gaeld",
    "core/services/session_spawn.py": "gaeld",
    "core/services/visible_runs_memory.py": "gaeld",
}


def _filer_der_naevner_en_starter() -> set[str]:
    fundet: set[str] = set()
    for rod in ("core", "apps"):
        for sti in (REPO / rod).rglob("*.py"):
            try:
                træ = ast.parse(sti.read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError):
                continue
            for node in ast.walk(træ):
                navn = None
                if isinstance(node, ast.Name):
                    navn = node.id
                elif isinstance(node, ast.Attribute):
                    navn = node.attr
                elif isinstance(node, ast.alias):
                    navn = node.name
                if navn in STARTERE:
                    fundet.add(sti.relative_to(REPO).as_posix())
                    break
    return fundet


def test_ingen_nye_kaldesteder_uden_om_gatewayen():
    ukendte = _filer_der_naevner_en_starter() - set(TILLADT)
    assert not ukendte, (
        f"Nyt kaldested for en run-starter: {sorted(ukendte)}. Vækninger skal "
        "gå via core.services.wake_gateway.anmod_om_vaekning — kun "
        "inbox_idle_waker må starte et run. Er det et kanal-svar, tilføj det "
        "til TILLADT med kategori 'kanal' og en begrundelse i findings-filen."
    )


def test_tilladt_listen_er_ikke_forældet():
    """Migreres en kilde, skal den ud af listen — ellers er vagten løs."""
    forældede = {f for f, k in TILLADT.items() if k in ("gaeld", "kanal", "waker")} \
        - _filer_der_naevner_en_starter()
    assert not forældede, f"Fjern fra TILLADT (kalder ikke længere): {sorted(forældede)}"


def test_der_findes_kun_en_definition_af_nogen_taler_nu():
    """`_active_turn_blocks` defineres ÉT sted; alle andre importerer den."""
    defs = []
    for sti in (REPO / "core").rglob("*.py"):
        træ = ast.parse(sti.read_text(encoding="utf-8"))
        for node in ast.walk(træ):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                    and node.name == "_active_turn_blocks":
                defs.append(sti.relative_to(REPO).as_posix())
    assert defs == ["core/services/wakeup_dispatcher.py"], defs


def test_gatewayen_selv_naevner_aldrig_en_starter():
    fundet = _filer_der_naevner_en_starter()
    assert "core/services/wake_gateway.py" not in fundet


def test_wakeup_id_fra_vaekning_er_en_RUNDTUR_med_byggeren():
    """Afkodningen skal ligge hos den der BYGGER id'et.

    Fejlen 12/11-2026 var ikke et forkert format — det var at laeseren af
    posten havde sin EGEN afkodning og kun kendte `kildetype='wakeup'`, mens
    den post der faktisk blev vaekket hed `vaekning`. En rundtur-test binder de
    to ender sammen: bygger `vaekning_kilde_id` et id som
    `wakeup_id_fra_vaekning` ikke kan laese tilbage, er de drevet fra
    hinanden — og det kan ingen af dem se alene.
    """
    from core.services import wake_gateway as g

    bygget = g.vaekning_kilde_id("wakeup:wake-abc123")
    assert bygget == "vaek-wakeup:wake-abc123"
    assert g.wakeup_id_fra_vaekning(bygget) == "wake-abc123"

    # En sag der IKKE er en vaekning maa ikke blive til en vaekning.
    assert g.wakeup_id_fra_vaekning("vaek-baggrundsjob_vagt-1") == ""
    assert g.wakeup_id_fra_vaekning("vaek-wakeup:") == ""
    assert g.wakeup_id_fra_vaekning("wake-abc123") == ""
    assert g.wakeup_id_fra_vaekning("") == ""

from tests.inbox_admission_support import world, register, record_admitted_starts
