"""Continuity-v1 inkrement 1: en digest kan forberedes uden at blive «set».

Fejlen (spec §2): wakeup_digest() rykkede sessionens mærke til nyeste hændelse,
FØR digesten var sendt. En kasseret prompt (prewarm, afvist request, nedlagt
tur) åd dermed næste anledning til at fortælle om hændelsen.

Reglen (spec §5, ChatGPT-præcisering): mærket rykker først når det forsøg der
bar teksten er afsluttet GYLDIGT, bundet til netop dét manifest, og kun gennem
hændelser der er gjort rede for (R1: intet forsvinder bag en 5-linjers grænse).
Et første delta lukker ikke en leverance (R3).
"""
from __future__ import annotations

import contextlib

import pytest

from core.services import session_wakeup as sw
from core.services import turn_spans
from core.services.visible_model_types import (
    VisibleModelDelta,
    VisibleModelResult,
    VisibleModelStreamCancelled,
    VisibleModelStreamDone,
)


class FakeBus:
    def __init__(self, events):
        self.events = list(events)

    def recent(self, limit=30):
        return self.events[-limit:]

    def recent_since_id(self, last_id, limit=200):
        return [e for e in self.events if int(e["id"]) > int(last_id)][:limit]


@pytest.fixture
def store(monkeypatch):
    state: dict = {}
    monkeypatch.setattr(sw, "load_json", lambda key, default: state.get(key, default))
    monkeypatch.setattr(sw, "save_json_strict", lambda key, value: state.__setitem__(key, value))
    monkeypatch.setattr(sw, "med_laas", lambda name: contextlib.nullcontext())
    sw._CONFIRMED.clear()
    return state


def _install_bus(monkeypatch, events):
    bus = FakeBus(events)
    monkeypatch.setattr("core.eventbus.bus.event_bus", bus)
    return bus


def _ev(i, kind="runtime.error", **payload):
    return {"id": i, "kind": kind, "created_at": f"2026-12-28T09:{i:02d}:00+00:00",
            "payload": payload or {"error": f"fejl {i}"}}


def _done(confirmed=True, finish_reason="stop", provider_finish_reason="stop"):
    """Et afsluttet forsøg. ``finish_reason`` er UI-udfaldet; kun adapterens
    ``completion_confirmed`` (providerens egen markør) kan kvittere en leverance."""
    return VisibleModelStreamDone(result=VisibleModelResult(
        text="ok", input_tokens=1, output_tokens=1, cost_usd=0.0,
        finish_reason=finish_reason, provider_finish_reason=provider_finish_reason,
        completion_confirmed=confirmed,
    ))


# ── forberedelse og kvittering ───────────────────────────────────────────────

def test_forberedelse_flytter_ikke_maerket(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1)])
    first = sw.prepare_wakeup("s1")
    assert first is not None and "runtime.error" in first.text
    assert sw.last_seen_event_id("s1") == 0
    assert store == {}


def test_kasseret_prompt_aeder_ikke_naeste_anledning(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1)])
    assert sw.prepare_wakeup("s1") is not None  # forberedt og kasseret, aldrig kvitteret
    again = sw.wakeup_digest("s1")
    assert again is not None and "runtime.error" in again


def test_bekraeftet_levering_rykker_maerket_og_ikke_to_gange(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1), _ev(2, kind="tool.invoked")])
    m = sw.prepare_wakeup("s1")
    assert sw.confirm_delivery(m) == 2
    assert sw.last_seen_event_id("s1") == 2
    assert sw.wakeup_digest("s1") is None
    assert sw.confirm_delivery(m) is None  # samme manifest er allerede kvitteret


def test_intet_manifest_er_ingen_kvittering(store):
    assert sw.confirm_delivery(None) is None


def test_fem_linjers_graensen_taber_ikke_den_sjette_art(store, monkeypatch):
    kinds = [f"runtime.k{i}_failed" for i in range(1, 7)]  # 6 forskellige arter
    _install_bus(monkeypatch, [_ev(i + 1, kind=k) for i, k in enumerate(kinds)])
    m = sw.prepare_wakeup("s1")
    shown = [k for k in kinds if k in m.text]
    assert len(shown) == 5
    assert "+1 flere hændelsesgrupper" in m.text
    sw.confirm_delivery(m)
    left = sw.wakeup_digest("s1")
    hidden = [k for k in kinds if k not in shown]
    assert left is not None and len(hidden) == 1 and hidden[0] in left
    assert not any(k in left for k in shown)


def test_hul_foer_en_daekket_haendelse_blokerer_maerket(store, monkeypatch):
    events = [_ev(1, kind="runtime.a_failed")] + [
        _ev(i, kind=f"runtime.b{i}_failed") for i in range(2, 7)
    ] + [_ev(7, kind="runtime.a_failed")]
    _install_bus(monkeypatch, events)
    m = sw.prepare_wakeup("s1")
    pos = sw.confirm_delivery(m)
    assert pos == 1  # id 2 (udeladt art) er ikke gjort rede for
    assert sw.last_seen_event_id("s1") == 1
    assert "runtime.b2_failed" in sw.wakeup_digest("s1")


def test_gentagne_forberedelser_er_idempotente(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1), _ev(2)])
    assert sw.wakeup_digest("s1") == sw.wakeup_digest("s1")
    assert store == {}


def test_hændelse_efter_forberedelsen_er_ikke_gjort_rede_for(store, monkeypatch):
    bus = _install_bus(monkeypatch, [_ev(1)])
    m = sw.prepare_wakeup("s1")
    bus.events.append(_ev(2, kind="runtime.late_failed"))  # opstår mens svaret streames
    assert sw.confirm_delivery(m) == 1
    assert "runtime.late_failed" in sw.wakeup_digest("s1")


# ── binding og inklusion ────────────────────────────────────────────────────

def test_binding_der_ikke_matcher_konteksten_kvitterer_ikke(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1)])
    m = sw.prepare_wakeup("s1")
    monkeypatch.setattr(sw, "current_binding", lambda: ("chat", "andens-bruger", "ws", "member"))
    assert sw.confirm_delivery(m) is None
    assert sw.last_seen_event_id("s1") == 0
    assert "session_wakeup_deliveries" not in store


def test_tekst_der_ikke_kom_med_i_requesten_kvitteres_ikke(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1), _ev(2, kind="tool.invoked")])
    m = sw.prepare_wakeup("s1").with_inclusion(False)
    assert m.covered == frozenset() and m.included is False
    sw.confirm_delivery(m)
    assert sw.last_seen_event_id("s1") == 0  # notable id 1 står ventende
    assert "runtime.error" in sw.wakeup_digest("s1")


def test_leveringsloggen_bærer_forsoeget_men_aldrig_teksten(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1, error="hemmelig tekst")])
    m = sw.prepare_wakeup("s1")
    sw.confirm_delivery(m, attempt_id="att-1", run_id="run-1", round_key="r0")
    (entry,) = store["session_wakeup_deliveries"]
    assert entry["manifest_id"] == m.manifest_id
    assert (entry["attempt_id"], entry["run_id"], entry["round"]) == ("att-1", "run-1", "r0")
    assert entry["event_ids"] == [1] and entry["stage"] == "response_complete"
    assert "hemmelig tekst" not in repr(entry)


# ── sømmen i stream_visible_model ───────────────────────────────────────────

def _stream_with(monkeypatch, items, manifest=None, raises=None):
    from core.services import visible_model as vm

    def fake(**_kw):
        attempt = turn_spans.current()
        assert attempt is not None
        attempt.manifest = manifest  # som _build_visible_prompt_assembly gør
        yield from items
        if raises:
            raise raises

    monkeypatch.setattr(vm, "_stream_visible_model_routed", fake)
    return vm


def _run(vm):
    return list(vm.stream_visible_model(message="x", provider="p", model="m", session_id="s1"))


def test_soem_kvitterer_ved_gyldig_afslutning(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1)])
    m = sw.prepare_wakeup("s1")
    vm = _stream_with(monkeypatch, [VisibleModelDelta(delta="hej"), _done()], manifest=m)
    _run(vm)
    assert sw.last_seen_event_id("s1") == 1


def test_foerste_delta_alene_lukker_ikke_en_leverance(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1)])
    m = sw.prepare_wakeup("s1")
    vm = _stream_with(monkeypatch, [VisibleModelDelta(delta="hej")], manifest=m,
                      raises=RuntimeError("stream brudt"))
    with pytest.raises(RuntimeError):
        _run(vm)
    assert sw.last_seen_event_id("s1") == 0
    assert sw.wakeup_digest("s1") is not None


def test_annulleret_stream_kvitterer_ikke(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1)])
    m = sw.prepare_wakeup("s1")
    vm = _stream_with(monkeypatch, [VisibleModelDelta(delta="hej")], manifest=m,
                      raises=VisibleModelStreamCancelled("afbrudt"))
    with pytest.raises(VisibleModelStreamCancelled):
        _run(vm)
    assert sw.last_seen_event_id("s1") == 0


def test_afkortet_svar_med_ui_udfald_stop_er_ikke_gyldig_afslutning(store, monkeypatch):
    """Adapteren omskriver finish_reason til «stop» efter en mislykket fortsættelse. Det er
    UI-udfaldet og må ikke kunne kvittere; kun providerens egen markør tæller."""
    _install_bus(monkeypatch, [_ev(1)])
    m = sw.prepare_wakeup("s1")
    vm = _stream_with(
        monkeypatch,
        [_done(confirmed=False, finish_reason="stop", provider_finish_reason="length")],
        manifest=m,
    )
    _run(vm)
    assert sw.last_seen_event_id("s1") == 0


def test_stream_der_blot_sluttede_er_ikke_gyldig_afslutning(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1)])
    m = sw.prepare_wakeup("s1")
    vm = _stream_with(
        monkeypatch, [_done(confirmed=False, finish_reason="", provider_finish_reason="")],
        manifest=m,
    )
    _run(vm)
    assert sw.last_seen_event_id("s1") == 0
    assert sw.wakeup_digest("s1") is not None


def test_manifest_for_en_anden_session_flytter_den_ikke(store, monkeypatch):
    """Codex' modprøve: _confirm_wakeup_for_attempt tog session_id men kontrollerede det ikke,
    så et s2-manifest i et s1-forsøg flyttede s2."""
    _install_bus(monkeypatch, [_ev(1)])
    foreign = sw.prepare_wakeup("s2")
    vm = _stream_with(monkeypatch, [_done()], manifest=foreign)
    _run(vm)  # forsøget kører på session s1
    assert sw.last_seen_event_id("s2") == 0 and sw.last_seen_event_id("s1") == 0
    assert sw.wakeup_digest("s2") is not None
    assert foreign.manifest_id not in sw._CONFIRMED


def test_forsoeg_uden_manifest_roerer_intet(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1)])
    vm = _stream_with(monkeypatch, [_done()], manifest=None)
    _run(vm)
    assert sw.last_seen_event_id("s1") == 0


def test_genbrugt_manifest_i_opfoelgningsrunde_kvitterer_kun_en_gang(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1)])
    m = sw.prepare_wakeup("s1")
    vm = _stream_with(monkeypatch, [_done()], manifest=m)
    _run(vm)
    _run(vm)  # runde 2 genbruger samme assembly via turn-cachen
    assert len(store["session_wakeup_deliveries"]) == 1


# ── ydre timing-spans meldt til Centralen (selve spans: tests/test_turn_spans.py) ──

def test_soemmen_melder_forsoeget_til_centralen_ogsaa_naar_det_fejler(store, monkeypatch):
    seen: list[dict] = []

    class FakeCentral:
        def observe(self, event, **_kw):
            seen.append(event)

    monkeypatch.setattr("core.services.central_core.central", lambda: FakeCentral())
    _install_bus(monkeypatch, [])
    vm = _stream_with(monkeypatch, [], raises=RuntimeError("udbyder nede"))
    with pytest.raises(RuntimeError):
        _run(vm)
    (event,) = seen
    assert event["cluster"] == "stream" and event["nerve"] == "turn_spans"
    assert event["outcome"] == "error" and event["session_id"] == "s1"
    assert event["total_ms"] >= 0 and "dispatch_split" in event["missing"]


# ── R1: emner og paginering ─────────────────────────────────────────────────

def test_to_emner_af_samme_type_forbliver_to_linjer(store, monkeypatch):
    """Før blev to `incident.opened` for emnerne A og B til én linje med «B ×2»."""
    _install_bus(monkeypatch, [
        _ev(1, kind="incident.opened", subject="A"),
        _ev(2, kind="incident.opened", subject="B"),
    ])
    text = sw.prepare_wakeup("s1").text
    assert "incident.opened (A)" in text and "incident.opened (B)" in text
    assert "×2" not in text


def test_gentagelser_af_samme_emne_slaas_stadig_sammen(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(i, kind="incident.opened", subject="A") for i in (1, 2, 3)])
    text = sw.prepare_wakeup("s1").text
    assert text.count("incident.opened (A)") == 1 and "(×3)" in text


def test_over_200_haendelser_og_otte_grupper_taber_intet(store, monkeypatch):
    """Alle ID'er skal kunne regnes for: pagination gennem flere digests, intet tabt."""
    kinds = [f"runtime.k{i}_failed" for i in range(8)]
    events = [_ev(i, kind=kinds[i % 8]) for i in range(2, 452)]  # 450 hændelser, 8 grupper
    _install_bus(monkeypatch, events)
    store["session_wakeup_marks"] = {"s1": 1}  # ikke første tur: sporet bruger 200-vinduet
    seen: set[int] = set()
    for _ in range(80):
        m = sw.prepare_wakeup("s1")
        if m is None:
            break
        seen |= set(m.covered)
        sw.confirm_delivery(m)
    else:
        raise AssertionError("pagineringen terminerede ikke")
    assert seen == {e["id"] for e in events}
    assert sw.last_seen_event_id("s1") == 451


# ── R2/R3: to forsøg på samme session ───────────────────────────────────────

def test_forsoeg_a_e1_og_b_e1_e2_kun_a_lykkes_e2_bliver_staaende(store, monkeypatch):
    bus = _install_bus(monkeypatch, [_ev(1)])
    a = sw.prepare_wakeup("s1")                        # A ser e1
    bus.events.append(_ev(2, kind="runtime.k2_failed"))
    b = sw.prepare_wakeup("s1")                        # B ser e1 og e2 (afbrydes senere)
    assert a.covered == {1} and b.covered == {1, 2}
    assert sw.confirm_delivery(a) == 1                 # kun A afsluttes gyldigt
    assert sw.last_seen_event_id("s1") == 1
    assert "runtime.k2_failed" in sw.wakeup_digest("s1")  # e2 skal stadig kunne hentes


def test_forsoeg_b_lykkes_foerst_og_det_gamle_forsoeg_a_ruller_intet_tilbage(store, monkeypatch):
    bus = _install_bus(monkeypatch, [_ev(1)])
    a = sw.prepare_wakeup("s1")
    bus.events.append(_ev(2, kind="runtime.k2_failed"))
    b = sw.prepare_wakeup("s1")
    assert sw.confirm_delivery(b) == 2
    assert sw.confirm_delivery(a) == 2                 # sent svar fra det gamle forsøg: ingen regression
    assert sw.last_seen_event_id("s1") == 2 and sw.wakeup_digest("s1") is None


# ── ende-til-ende gennem den rigtige assembly ───────────────────────────────

def test_rigtig_assembly_baerer_manifestet_til_det_forsoeg_der_sender_den(store, monkeypatch):
    """Ingen falske manifester: den rigtige prompt_contract-assembly, den rigtige
    _build_visible_prompt_assembly og den rigtige wrapper. Kun hændelseskilden er stubbet."""
    from core.services import visible_model as vm

    monkeypatch.setattr(sw, "_fetch_since", lambda last_id: [
        e for e in [_ev(7, error="rigtig fejl nr. 7")] if e["id"] > last_id
    ])
    asm_attempt, token = turn_spans.begin()
    try:
        assembly = vm._build_visible_prompt_assembly(
            provider="deepseek", model="deepseek-v4-flash",
            user_message="hej", session_id="s-int",
        )
    finally:
        turn_spans.release(token)

    manifest = assembly.continuity_manifest
    assert manifest is not None and manifest.included is True
    assert manifest.text in assembly.text and "rigtig fejl nr. 7" in assembly.text
    assert manifest.covered == frozenset({7})
    assert asm_attempt.manifest is manifest          # forsøget bærer netop denne assemblys manifest
    assert asm_attempt.builds == 1 and asm_attempt.build_total > 0

    # Prewarm/preview: assemblyen er bygget, men intet forsøg har afsluttet → intet kvitteret.
    assert sw.last_seen_event_id("s-int") == 0
