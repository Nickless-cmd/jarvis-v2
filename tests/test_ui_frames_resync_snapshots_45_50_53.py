"""Acceptraekke 45 (dobbelt/uordnet), 50 (stale mærket), 53 (historisk != live), + 44 i sandkassen.

Sandkasse-scriptet (`widget_dokument._live_js`) koeres RIGTIGT i node mod en minimal
window/document-stub; serveren maales gennem relay-log -> local_frame_generator ->
project_sse_stream. Ingen mocks af det der males.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import textwrap

import pytest

from core.services.widget_dokument import _live_js

node = pytest.mark.skipif(shutil.which("node") is None, reason="node mangler")

_HARNESS = """
const L = {}; const attrs = new Set(); let timers = [];
global.window = { addEventListener: (t, f) => { L.f = f }, jarvis: {} };
global.document = { addEventListener() {}, documentElement: {
  setAttribute: (k) => attrs.add(k), removeAttribute: (k) => attrs.delete(k), hasAttribute: (k) => attrs.has(k) } };
global.setTimeout = (f) => { timers.push(f); return timers.length; };
global.clearTimeout = (id) => { timers[id - 1] = null; };
const log = [];
const send = (o) => L.f({ data: Object.assign({ type: 'jarvis-live', kilde: 'system', instans: 'i', epoch: 'e1' }, o) });
const fire = () => { const t = timers.filter(Boolean); timers = []; t.forEach((f) => f()); };
%s
%s
console.log(JSON.stringify(log));
"""


def _koer(scenarie: str):
    js = _live_js("system", 20000, "i")
    kode = _HARNESS % (js, textwrap.dedent(scenarie))
    r = subprocess.run(["node", "-e", kode], capture_output=True, text=True, timeout=20)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


_SUB = "window.jarvis.live.abonner((s) => log.push([s.stale, s.revision, s.data && s.data.v]));\n"


@node
def test_45_dobbelte_og_uordnede_revisioner_anvendes_hoejst_en_gang():
    log = _koer(_SUB + """
      send({ ramme: 'data', revision: 1, data: { v: 'a' } });
      send({ ramme: 'data', revision: 1, data: { v: 'a-dup' } });   // dublet
      send({ ramme: 'data', revision: 3, data: { v: 'c' } });
      send({ ramme: 'data', revision: 2, data: { v: 'b-sen' } });   // uden for raekkefoelge
      send({ ramme: 'data', revision: 3, data: { v: 'c-dup' } });
    """)
    assert log == [[False, 1, "a"], [False, 3, "c"]]


@node
def test_45_ramme_for_anden_kilde_eller_instans_ignoreres():
    log = _koer(_SUB + """
      send({ ramme: 'data', revision: 1, data: { v: 'a' } });
      send({ ramme: 'data', revision: 9, data: { v: 'x' }, instans: 'anden' });
      send({ ramme: 'data', revision: 9, data: { v: 'x' }, kilde: 'agents' });
    """)
    assert log == [[False, 1, "a"]]


@node
def test_50_foraeldet_maerkes_og_heartbeat_for_samme_revision_goer_frisk():
    log = _koer(_SUB + """
      send({ ramme: 'data', revision: 4, data: { v: 'd' } });
      fire();                                              // 20 s uden ramme -> stale
      log.push(['attr', attrs.has('data-jarvis-stale')]);
      send({ ramme: 'heartbeat', revision: 4 });           // kilden bekraefter samme data
      log.push(['attr', attrs.has('data-jarvis-stale')]);
    """)
    assert log == [[False, 4, "d"], [True, 4, "d"], ["attr", True], [False, 4, "d"], ["attr", False]]


@node
def test_50_heartbeat_for_anden_revision_goer_ikke_gamle_data_friske():
    log = _koer(_SUB + """
      send({ ramme: 'data', revision: 4, data: { v: 'd' } });
      fire();
      send({ ramme: 'heartbeat', revision: 7 });           // vi har misset data
      log.push(['attr', attrs.has('data-jarvis-stale')]);
      send({ ramme: 'data', revision: 7, data: { v: 'g' } });  // snapshot-resync
      log.push(['attr', attrs.has('data-jarvis-stale')]);
    """)
    assert log == [[False, 4, "d"], [True, 4, "d"], ["attr", True], [False, 7, "g"], ["attr", False]]


@node
def test_44_ny_epoch_efter_servergenstart_accepterer_revision_1_igen():
    log = _koer(_SUB + """
      send({ ramme: 'data', revision: 7, data: { v: 'gammel' } });
      send({ ramme: 'data', revision: 1, data: { v: 'ny' }, epoch: 'e2' });
    """)
    assert log == [[False, 7, "gammel"], [False, 1, "ny"]]


# ── server: relay-log -> projektion ─────────────────────────────────────────

def _sse(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


def _tekst(i: int) -> str:
    return _sse("content_block_delta", {"type": "content_block_delta", "index": 0,
                                         "delta": {"type": "text_delta", "text": f"t{i}"}})


async def _hent(run: str, fra: int) -> list[str]:
    from core.services.projected_sse_output import project_sse_stream
    from core.services.run_stream_proxy import local_frame_generator
    ud = "".join([f async for f in project_sse_stream(
        local_frame_generator(run, fra), trusted_run_id=run, trusted_session_id="sess-45")])
    return [f for f in ud.split("\n\n") if f]


@pytest.fixture
def run_med_frames(isolated_runtime, monkeypatch):
    from core.services import run_event_log, tool_client_projection
    monkeypatch.setattr(tool_client_projection, "_enabled", lambda: True)
    run = "visible-" + "e" * 32
    run_event_log.create(run, "sess-45")
    for i in range(5):
        run_event_log.append(run, _tekst(i))
    run_event_log.append(run, 'event: message_stop\ndata: {"type":"message_stop"}\n\n')
    run_event_log.mark_done(run)
    return run


@pytest.mark.asyncio
async def test_45_genoptagelse_giver_praecis_halen_uden_dubletter_i_orden(run_med_frames):
    alle = await _hent(run_med_frames, 0)
    assert len(alle) == 6
    for k in range(6):
        hale = await _hent(run_med_frames, k)
        assert hale == alle[k:], f"genoptagelse fra {k} gav dubletter/hul/uorden"
    # Efter sidste ramme genudsendes intet indhold; kun en syntetisk afslutning (message_stop
    # var ikke set i denne forbindelse) lukker klienten — aldrig en tekstramme igen.
    efter = await _hent(run_med_frames, 6)
    assert not any("text_delta" in f for f in efter)
    tekster = [json.loads(f.split("data: ", 1)[1])["delta"]["text"] for f in alle[:5]]
    assert tekster == [f"t{i}" for i in range(5)]


@pytest.mark.asyncio
async def test_45_projektionen_bevarer_dubletter_og_raekkefoelge_1_til_1():
    """Serveren dedupper ikke i det skjulte: hver ramme ind = én ramme ud, i samme orden
    (klientens offset-regning `naesteVandmaerke` hviler paa det)."""
    from core.services.projected_sse_output import project_sse_stream

    async def kilde():
        for i in (2, 1, 1, 3):
            yield _tekst(i)
    ud = [f async for f in project_sse_stream(kilde(), trusted_run_id="visible-" + "f" * 32)]
    assert [json.loads(f.split("data: ", 1)[1])["delta"]["text"] for f in ud] == ["t2", "t1", "t1", "t3"]


# ── 53: historisk (replay) != live ──────────────────────────────────────────

@pytest.mark.asyncio
async def test_53_samme_flade_release_er_live_men_ikke_som_genafspilning(isolated_runtime, monkeypatch):
    from core.services import tool_client_projection
    from core.services.flade_surface_provenance import provenance
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(tool_client_projection, "_enabled", lambda: True)
    run = "visible-" + "a" * 32
    tekst = "*(en flade)*"
    surface = {"surface_id": "flade-h", "revision": 1, "block_index": 0, "start": 0, "end": len(tekst)}
    frame = _sse("system_event", {"type": "system_event", "kind": "flade_surface_release",
                                  "payload": {"run_id": run, "surfaces": [surface]}})

    async def kilde():
        yield frame

    async def koer():
        return "".join([f async for f in project_sse_stream(kilde(), trusted_run_id=run)])

    historisk = await koer()                       # ingen lokal proveniens: som et replay
    assert '"kind":"projection_omitted"' in historisk and "flade_surface_release" not in historisk

    assert provenance.remember(run, "flade-h", tekst)
    assert provenance.bind(run, run, tekst, [{"surface_id": "flade-h", "revision": 1, "start": 0, "end": len(tekst)}], [surface])
    live = await koer()                            # bundet af produceren: levende projektion
    assert "flade_surface_release" in live and "projection_omitted" not in live
