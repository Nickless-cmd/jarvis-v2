"""MODEL_FAILOVER 14/12-2026: agent-modelkaldets timeout blev tabt i openai-compat-stien.

`_execute_openai_compatible_chat` tog `timeout`, men `_http_json` (urllib-grenen) havde
ingen timeout-parameter, saa alle agentkald doede efter hardcodede 30 s.
"""
from core.services import cheap_provider_runtime_adapters as A


def test_http_json_honours_timeout(monkeypatch):
    seen = {}

    class R:
        headers = {}
        def read(self): return b"{}"
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_urlopen(req, timeout=None):
        seen["t"] = timeout
        return R()

    monkeypatch.setattr(A.urllib_request, "urlopen", fake_urlopen)
    A._http_json("http://x/y", provider="p", payload={}, timeout=120)
    assert seen["t"] == 120.0
    A._http_json("http://x/y", provider="p", payload={})
    assert seen["t"] == float(A._DEFAULT_TIMEOUT_SECONDS)


def test_agent_timeout_is_longer_than_default():
    from core.services.non_visible_lane_execution import AGENT_MODEL_TIMEOUT_SECONDS
    assert AGENT_MODEL_TIMEOUT_SECONDS > A._DEFAULT_TIMEOUT_SECONDS
