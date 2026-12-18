"""Acceptraekke 5 (fallback ved ikke-understoettet klient, to-proces-proxy) og 44 (hul-scenarie)."""
from __future__ import annotations

import json
import re

import pytest

from core.services.run_stream_locator import RunStreamLocation

_MARKER = '*(en flade kunne ikke vises — dataene passede ikke sammen)*'


def _sse(name: str, data: dict) -> str:
    return f'event: {name}\ndata: {json.dumps(data)}\n\n'


# ── Raekke 5: to-proces-proxy ────────────────────────────────────────────────

async def _proxy_med_header(monkeypatch, header):
    """Koer proxy_owner_stream mod en simuleret ejer-proces og returner (svar, set_headers)."""
    import httpx
    from core.services import jarvisx_bridge, run_stream_proxy

    set_headers: list[httpx.Headers] = []

    def handler(request: httpx.Request) -> httpx.Response:
        set_headers.append(request.headers)
        async def body():
            yield b'event: ping\ndata: {"type":"ping"}\n\n'
        from core.services.ui_catalog_version import response_headers
        return httpx.Response(200, headers={"content-type": "text/event-stream", **response_headers(request)}, content=body())

    transport = httpx.MockTransport(handler)
    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=transport, **kw))
    monkeypatch.setattr(jarvisx_bridge, "internal_dispatch_token", lambda: "tok")
    monkeypatch.setattr(jarvisx_bridge, "_port_for_process", lambda _r: 8011)
    loc = RunStreamLocation("run-x", "sess-x", "running", "runtime", False, "running")
    resp = await run_stream_proxy.proxy_owner_stream(loc, 0, client_catalog=header)
    body = [c async for c in resp.body_iterator]
    return resp, set_headers, body


@pytest.mark.asyncio
@pytest.mark.parametrize("header,forventet", [("99", "99"), ("1", "1"), ("", ""), (" 1 ", "1")])
async def test_proxy_videresender_klientens_katalogversion_til_ejeren(monkeypatch, header, forventet):
    resp, set_headers, body = await _proxy_med_header(monkeypatch, header)
    assert resp.status_code == 200
    assert set_headers[0]["x-jarvis-ui-catalog"] == forventet
    from core.services.ui_catalog_version import MODE_HEADER, SUPPORTED_HEADER, mode_for
    assert resp.headers[MODE_HEADER] == mode_for(forventet)
    assert resp.headers[SUPPORTED_HEADER] == "1"
    assert body


@pytest.mark.asyncio
@pytest.mark.parametrize("header", ["æøå-2", "1\x00", "x" * 500])
async def test_proxy_giver_ikke_503_for_ulaeselig_katalogheader(monkeypatch, header):
    """Foer: httpx kunne ikke sende vaerdien -> 503 i stedet for tekst-fallback."""
    from core.services.ui_catalog_version import mode_for
    resp, set_headers, _ = await _proxy_med_header(monkeypatch, header)
    assert resp.status_code == 200
    sendt = set_headers[0]["x-jarvis-ui-catalog"]
    assert mode_for(sendt) == "text"
    assert resp.headers["X-Jarvis-UI-Catalog-Mode"] == "text"


@pytest.mark.asyncio
async def test_ejeren_leverer_tekst_for_kort_naar_proxyen_bar_ukendt_version(monkeypatch):
    """Ende til ende: proxy-header -> intern route -> projektion giver tekst, ikke kort."""
    from types import SimpleNamespace
    from apps.api.jarvis_api.routes import internal_run_stream as route
    from core.services import run_event_log, tool_client_projection

    monkeypatch.setattr(tool_client_projection, "_enabled", lambda: True)
    monkeypatch.setattr(route, "internal_dispatch_token", lambda: "tok")
    seen = {}

    async def frames(*_):
        yield 'event: ping\ndata: {"type":"ping"}\n\n'
    monkeypatch.setattr(route, "local_frame_generator", frames)
    monkeypatch.setattr(run_event_log, "session_for_run", lambda _r: "sess-x")
    import core.services.projected_sse_output as pso
    real = pso.project_sse_stream

    def spy(source, **kw):
        seen.update(kw)
        return real(source, **kw)
    monkeypatch.setattr(pso, "project_sse_stream", spy)

    resp, set_headers, _ = await _proxy_med_header(monkeypatch, "99")
    request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"),
                              headers={route._INTERNAL_TOKEN_HEADER: "tok",
                                       "X-Jarvis-UI-Catalog": set_headers[0]["x-jarvis-ui-catalog"]})
    out = await route.internal_run_stream(request, "run-x", 0)
    [c async for c in out.body_iterator]
    assert seen["client_catalog"] == "99"
    from core.services.ui_catalog_version import mode_for
    assert mode_for(seen["client_catalog"]) == "text"


# ── Raekke 44: hul-scenariet fra serveren ───────────────────────────────────
# Maalt: (a) serveren stempler altid revision 1 pr. flade (flade_surface_provenance.bind
# afviser revision != 1), saa et revisionstal-hul opstaar ikke serverside; (b) en patch
# der genspilles fra relay-loggen kan ikke bevise sin proveniens og erstattes af
# projection_omitted; (c) en position rullet ud af ringen giver relay_gap. Det er de hul
# serveren faktisk emitterer efter en tabt patch; testene fastlaaser dem ende til ende
# (relay-log -> local_frame_generator -> project_sse_stream), og at message_stop naar frem.

def _rettelse(run: str, sid: str) -> str:
    surface = {"surface_id": sid, "revision": 1, "block_index": 0, "start": 0, "end": len(_MARKER)}
    from core.services.flade_surface_provenance import provenance
    assert provenance.remember(run, sid, _MARKER)
    assert provenance.bind(run, run, _MARKER,
                           [{"surface_id": sid, "revision": 1, "start": 0, "end": len(_MARKER)}], [surface])
    return _sse("system_event", {"type": "system_event", "kind": "scan_correction", "payload": {
        "run_id": run, **surface, "block_id": "blk_hul", "previous": _MARKER,
        "corrected": '```jarvis-ui\n{"type":"stats","title":"T","items":[]}\n```',
        "reason": "server_validation"}})


async def _abonner(run: str, from_idx: int) -> str:
    from core.services.projected_sse_output import project_sse_stream
    from core.services.run_stream_proxy import local_frame_generator
    return "".join([f async for f in project_sse_stream(
        local_frame_generator(run, from_idx), trusted_run_id=run, trusted_session_id="sess-hul")])


@pytest.fixture
def run_med_to_rettelser(isolated_runtime, monkeypatch):
    from core.services import run_event_log, tool_client_projection
    monkeypatch.setattr(tool_client_projection, "_enabled", lambda: True)
    run = "visible-" + "d" * 32
    run_event_log.create(run, "sess-hul")
    run_event_log.append(run, _rettelse(run, "flade-a"))   # idx 0
    run_event_log.append(run, _rettelse(run, "flade-b"))   # idx 1
    run_event_log.append(run, 'event: message_stop\ndata: {"type":"message_stop"}\n\n')
    run_event_log.mark_done(run)
    return run


@pytest.mark.asyncio
async def test_genafspillet_patch_leveres_ikke_som_patch_men_som_markoer(run_med_to_rettelser):
    ud = await _abonner(run_med_to_rettelser, 0)
    assert "scan_correction" not in ud and "jarvis-ui" not in ud
    assert ud.count('"kind":"projection_omitted"') == 2
    assert ud.rstrip().endswith('"message_stop"}')


@pytest.mark.asyncio
async def test_genoptagelse_efter_tabt_patch_springer_den_over(run_med_to_rettelser):
    """Klienten mistede patch 0; kun det efter positionen udsendes (her ét hul-marker + stop)."""
    ud = await _abonner(run_med_to_rettelser, 1)
    assert ud.count('"kind":"projection_omitted"') == 1
    assert "message_stop" in ud


@pytest.mark.asyncio
async def test_ring_udrulning_emitterer_relay_gap_med_resume_idx(run_med_to_rettelser):
    from core.services import run_event_log
    run_event_log._RUNS[run_med_to_rettelser]["base"] = 5  # klientens position er rullet ud
    ud = await _abonner(run_med_to_rettelser, 0)
    assert '"kind": "relay_gap"' in ud and '"resume_idx": 5' in ud
    assert ud.index("relay_gap") < ud.index("message_stop")
