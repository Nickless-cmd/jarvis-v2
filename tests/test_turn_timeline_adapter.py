"""TTFT-måling gennem den RIGTIGE kompatibilitets-adapter (deepseek, første pas via HTTPX) mod en lokal server.

Beviser to ting: (1) stemplerne for første tanke, værktøjsfragment og svartekst sættes dér hvor produktionen faktisk læser strømmen, og (2) at
målingen ikke ændrer hvad der sendes: samme request-body og headers med og uden en tidslinje. Kun nettet er erstattet af en lokal server.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import core.services.cheap_provider_runtime as cheap
from core.runtime import state_store
from core.services import turn_timeline as tt
from core.services.cheap_provider_runtime_streaming import _iter_openai_compatible_chat_events
from core.services.run_autonomy_context import run_identity_scope

OWNER = "bjorn"
TRACE = "tt_" + "A" * 22
MESSAGES = [{"role": "system", "content": "s"}, {"role": "user", "content": "hej"}]
TOOLS = [{"type": "function", "function": {"name": "run_code", "description": "d", "parameters": {"type": "object", "properties": {}}}}]


def _sse(*chunks):
    return b"".join(b"data: " + json.dumps(c).encode() + b"\n\n" for c in chunks) + b"data: [DONE]\n\n"


def _chunk(**delta):
    return {"model": "deepseek-v4-flash", "choices": [{"index": 0, "delta": delta, "finish_reason": None}]}


STREAMS = {
    "tanke_vaerktoej_tekst": _sse(_chunk(reasoning_content="Jeg tænker"), _chunk(tool_calls=[{"index": 0, "id": "c1", "function": {"name": "run_code", "arguments": "{}"}}]),
                                  _chunk(content="Færdigt svar"),
                                  {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 7, "completion_tokens": 3}}),
    "kun_vaerktoej": _sse(_chunk(tool_calls=[{"index": 0, "id": "c1", "function": {"name": "run_code", "arguments": "{}"}}]),
                          {"choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}], "usage": {"prompt_tokens": 7, "completion_tokens": 1}}),
}


class _Server:
    def __init__(self, stream: bytes):
        self.bodies: list[bytes] = []
        self.headers: list[dict] = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                outer.bodies.append(self.rfile.read(int(self.headers.get("content-length") or 0)))
                outer.headers.append({k.lower(): v for k, v in self.headers.items() if k.lower() not in ("host", "user-agent")})
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.end_headers()
                self.wfile.write(stream)

            def log_message(self, *a):
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), H)
        self.base = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(tt, "enabled", lambda: True)
    monkeypatch.setattr(cheap, "_require_credentials", lambda profile, provider: {"api_key": "test-noegle"}, raising=False)  # pragma: allowlist secret
    monkeypatch.setattr(cheap, "provider_runtime_defaults", lambda provider: {"base_url": ""}, raising=False)
    tt._LIVE.clear()
    tt._INNER.clear()
    tt._ATT.set(None)
    tt._REQ.set(None)
    yield
    tt._LIVE.clear()
    tt._INNER.clear()
    tt._ATT.set(None)
    tt._REQ.set(None)


def _run(server, *, timeline: bool):
    if timeline:
        tl = tt.begin_request(TRACE, owner=OWNER, workspace="w", session_id="chat-1")
        tt.bind_run("visible-r1", attached=False)
    else:
        tl = None
    with run_identity_scope("visible-r1" if timeline else ""):
        events = list(_iter_openai_compatible_chat_events(provider="deepseek", model="deepseek-v4-flash", auth_profile="default",
                                                          base_url=server.base, messages=MESSAGES, tools=TOOLS))
    return tl, events


@pytest.fixture
def server(request):
    s = _Server(STREAMS[getattr(request, "param", "tanke_vaerktoej_tekst")])
    yield s
    s.close()


def test_stemplerne_saettes_der_hvor_produktionen_laeser_stroemmen(server):
    tl, events = _run(server, timeline=True)
    att = tl.attempts[0]
    m = att.marks
    assert [e["kind"] for e in events if e["kind"] in ("reasoning_delta", "delta", "tool_call")] == ["reasoning_delta", "delta", "tool_call"]
    assert m["s2"] <= m["s3_first"] <= m["s3"] <= m["s4h"] <= m["s4t"] <= m["s4f"] <= m["s4x"]  # i den orden strømmen leverer dem
    assert (att.kind, att.history_count, att.tool_count) == ("httpx", 2, 1)
    assert att.body_bytes == len(server.bodies[0])


@pytest.mark.parametrize("server", ["kun_vaerktoej"], indirect=True)
def test_en_tur_der_kun_kalder_et_vaerktoej_har_ingen_svartekst_og_stempler_ikke_s4x(server):
    tl, events = _run(server, timeline=True)
    m = tl.attempts[0].marks
    assert "s4f" in m and "s4x" not in m and "s4t" not in m
    assert [e["kind"] for e in events if e["kind"] == "delta"] == []
    doc = tl.to_doc()
    assert doc["attempts"][0]["s4x"] is None and doc["attempts"][0]["s4f"] is not None


def test_den_udsendte_request_er_byte_for_byte_den_samme_med_og_uden_maaling(server):
    _run(server, timeline=True)
    tt._LIVE.clear()
    tt._INNER.clear()
    tt._REQ.set(None)
    _run(server, timeline=False)
    assert len(server.bodies) == 2
    assert server.bodies[0] == server.bodies[1]
    assert server.headers[0] == server.headers[1]
    assert b"tt_" not in server.bodies[0] and TRACE.encode() not in b"".join(json.dumps(h).encode() for h in server.headers)  # sporid sendes aldrig til udbyderen


def test_hændelserne_fra_adapteren_er_de_samme_med_og_uden_maaling(server):
    _, with_tl = _run(server, timeline=True)
    tt._LIVE.clear()
    tt._INNER.clear()
    tt._REQ.set(None)
    _, without = _run(server, timeline=False)
    assert with_tl == without
