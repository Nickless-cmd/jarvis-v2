"""Kvotegate for coding-lanens codex-cli-gren.

2026-12-14: fundet under kvotedækningstjek 12/12 — ``_execute_lane`` spawnede
``codex exec`` uden preflight. Testene låser kontrakten: gaten kaldes med
backend="codex" før spawnen, blokerer ved ``allow=False`` med
``failure_kind="quota_exhausted"``, og de API-baserede branches
(phase1-runtime/openai/openrouter) rammes aldrig af gaten.
"""

from core.services import non_visible_lane_execution as lane


def _truth(provider: str) -> dict[str, object]:
    return {
        "lane": "coding",
        "can_execute": True,
        "status": "ready",
        "target": {
            "provider": provider,
            "model": "gpt-5.1-codex" if provider == "codex-cli" else "test-model",
            "source": "test",
        },
    }


def test_codex_cli_blokeres_ved_100_pct(monkeypatch):
    kald: list[str] = []
    spawns: list[str] = []

    def fake_preflight(backend: str) -> dict[str, object]:
        kald.append(backend)
        return {
            "allow": False,
            "reason": "100% af 5-timers-vinduet",
            "resets_at": "om 3 timer",
        }

    def fail_spawn(**_kwargs: object) -> dict[str, object]:
        spawns.append("codex")
        raise AssertionError("codex exec må ikke spawnes når kvoten er blokeret")

    monkeypatch.setattr("core.services.dispatch_quota.quota_preflight", fake_preflight)
    monkeypatch.setattr(lane, "_execute_codex_cli", fail_spawn)

    result = lane._execute_lane(message="hej", truth=_truth("codex-cli"))

    assert kald == ["codex"], "gaten kaldes præcis én gang med backend='codex'"
    assert spawns == [], "ingen subprocess når gaten blokerer"
    assert result["status"] == "error"
    assert result["failure_kind"] == "quota_exhausted"
    assert str(result["error"]).startswith("quota_exhausted:")
    assert result["resets_at"] == "om 3 timer"


def test_codex_cli_klører_gennem_ved_allow(monkeypatch):
    kald: list[str] = []

    def fake_preflight(backend: str) -> dict[str, object]:
        kald.append(backend)
        return {"allow": True, "reason": "ok"}

    monkeypatch.setattr("core.services.dispatch_quota.quota_preflight", fake_preflight)
    monkeypatch.setattr(
        lane,
        "_execute_codex_cli",
        lambda *, message, model: {"text": "ok", "input_tokens": 1, "output_tokens": 2},
    )

    result = lane._execute_lane(message="hej", truth=_truth("codex-cli"))

    assert kald == ["codex"]
    assert result["status"] == "completed"
    assert result["text"] == "ok"


def test_api_baserede_grener_rammer_ikke_gaten(monkeypatch):
    def fail_preflight(backend: str) -> dict[str, object]:
        raise AssertionError(f"gaten må ikke kaldes for API-provideren {backend}")

    monkeypatch.setattr("core.services.dispatch_quota.quota_preflight", fail_preflight)
    monkeypatch.setattr(
        lane,
        "_execute_codex_cli",
        lambda **_kwargs: (_ for _ in ()).throw(AssertionError("codex-grenen blev ramt")),
    )
    monkeypatch.setattr(
        lane, "_load_provider_api_key", lambda *, provider, profile: "test-key"
    )
    monkeypatch.setattr(
        lane,
        "_post_openai_responses",
        lambda *, base_url, payload, api_key: {
            "usage": {"input_tokens": 1, "output_tokens": 2}
        },
    )
    monkeypatch.setattr(lane, "_extract_output_text", lambda data: "ok")
    monkeypatch.setattr(
        lane,
        "_post_openrouter_chat_completion",
        lambda *, base_url, payload, api_key: {
            "usage": {"prompt_tokens": 1, "completion_tokens": 2}
        },
    )
    monkeypatch.setattr(lane, "_extract_openrouter_text", lambda data: "ok")

    for provider in ("phase1-runtime", "openai", "openrouter"):
        result = lane._execute_lane(message="hej", truth=_truth(provider))
        assert result["status"] == "completed", f"{provider} må ikke gå gennem gaten"
