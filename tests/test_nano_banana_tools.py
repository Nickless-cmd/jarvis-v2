"""Tests for Nano Banana billedværktøjer via AGY CLI (inkluderet abonnement)."""
from __future__ import annotations

import base64
import json
from pathlib import Path
import subprocess

import pytest

from core.tools import nano_banana_tools as nb

# Gyldig 1x1 PNG
_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA"
    "60e6kgAAAABJRU5ErkJggg=="
)


def _fake_agy_stream(conv_id: str, paths: list[str], model: str = "nano-banana") -> str:
    payload = json.dumps({"paths": paths, "model": model})
    return "\n".join([
        json.dumps({"event": "init", "conversation_id": conv_id, "init": {"tools": ["generate_image"]}}),
        json.dumps({
            "event": "result",
            "result": {
                "conversation_id": conv_id,
                "status": "SUCCESS",
                "response": payload,
                "usage": {"input_tokens": 120, "output_tokens": 40},
            },
        }),
    ])


def test_event_kind_er_tilladt_familie():
    from core.eventbus.events import ALLOWED_EVENT_FAMILIES, Event
    assert nb._EVENT_KIND.split(".", 1)[0] in ALLOWED_EVENT_FAMILIES
    Event.create(kind=nb._EVENT_KIND, payload={})


def test_nano_banana_text_to_image_gemmer_artifact_sidecar_og_event(tmp_path, monkeypatch):
    conv_id = "conv-test-t2i"
    # Simuler AGY subprocess der skriver et billede i workdir og returnerer stream-json.
    def _fake_run(*, executable, prompt, workdir, model="", timeout=180):
        img = Path(workdir) / "out.png"
        img.write_bytes(_PNG_BYTES)
        return subprocess.CompletedProcess(
            args=[executable],
            returncode=0,
            stdout=_fake_agy_stream(conv_id, [str(img)]),
            stderr="",
        )

    published: dict = {}

    def _fake_publish(kind, payload=None, **kw):
        published["kind"] = kind
        published["payload"] = payload

    import core.eventbus.bus as bus_mod
    import core.services.attachment_service as att

    monkeypatch.setattr(nb, "agy_executable", lambda: "/usr/bin/agy")
    monkeypatch.setattr(nb, "_run_agy_subprocess", _fake_run)
    monkeypatch.setattr(bus_mod.event_bus, "publish", _fake_publish)
    monkeypatch.setattr(att, "register_generated_media", lambda **kw: "att-nb-1")

    res = nb.generate_nano_banana_image(
        prompt="blå geometrisk cirkel på hvid baggrund",
        aspect_ratio="1:1",
        resolution="1K",
        save_dir=tmp_path,
    )
    assert res["status"] == "ok"
    assert res["provider"] == "agy-cli"
    assert res["funding_source"] == "included_subscription"
    assert res["cost_usd"] == 0.0
    assert res["attachment_id"] == "att-nb-1"
    assert res["width"] == 1 and res["height"] == 1
    assert len(res["sha256"]) == 64
    out_path = Path(res["path"])
    assert out_path.is_file()
    sidecar = json.loads(out_path.with_suffix(out_path.suffix + ".json").read_text(encoding="utf-8"))
    assert sidecar["provider"] == "agy-cli"
    assert sidecar["funding_source"] == "included_subscription"
    assert sidecar["aspect_ratio"] == "1:1"
    assert sidecar["resolution"] == "1K"
    assert published["kind"] == nb._EVENT_KIND
    assert published["payload"]["cost_usd"] == 0.0


def test_nano_banana_image_edit_med_autoriseret_reference(tmp_path, monkeypatch):
    ref_img = tmp_path / "ref.png"
    ref_img.write_bytes(_PNG_BYTES)
    captured_prompt: dict[str, str] = {}

    def _fake_run(*, executable, prompt, workdir, model="", timeout=180):
        captured_prompt["prompt"] = prompt
        out = Path(workdir) / "edited.png"
        out.write_bytes(_PNG_BYTES)
        return subprocess.CompletedProcess(
            args=[executable],
            returncode=0,
            stdout=_fake_agy_stream("conv-edit", [str(out)]),
            stderr="",
        )

    import core.services.attachment_service as att
    monkeypatch.setattr(nb, "agy_executable", lambda: "/usr/bin/agy")
    monkeypatch.setattr(nb, "_run_agy_subprocess", _fake_run)
    monkeypatch.setattr(att, "register_generated_media", lambda **kw: "att-nb-edit")

    res = nb.edit_nano_banana_image(
        reference=str(ref_img),
        prompt="skift farve til varm orange",
        aspect_ratio="1:1",
        save_dir=tmp_path,
        extra_allowed_ref_roots=[tmp_path],
    )
    assert res["status"] == "ok"
    assert str(ref_img.resolve()) in captured_prompt["prompt"]
    sidecar = json.loads(Path(res["path"]).with_suffix(".png.json").read_text(encoding="utf-8"))
    assert sidecar["kind"] == "edit"
    assert str(ref_img.resolve()) in sidecar["references"]


@pytest.mark.parametrize("bad_ref", [
    "http://169.254.169.254/latest/meta-data/",
    "https://evil.example/image.png",
    "file:///etc/passwd",
    "/etc/passwd",
    str(Path.home() / ".jarvis-v2" / "config" / "runtime.json"),
])
def test_negativ_afviser_uautoriseret_reference_og_ssrf(tmp_path, monkeypatch, bad_ref):
    monkeypatch.setattr(nb, "agy_executable", lambda: "/usr/bin/agy")
    res = nb.edit_nano_banana_image(
        reference=bad_ref,
        prompt="redigér",
        save_dir=tmp_path,
    )
    assert res["status"] == "error"
    assert "reference afvist" in res["text"]


def test_negativ_manglende_agy_fejler_aerligt_uden_betalt_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(nb, "agy_executable", lambda: None)
    res = nb.generate_nano_banana_image(prompt="en cirkel", save_dir=tmp_path)
    assert res["status"] == "error"
    assert "blokeret" in res["text"].lower() or "ikke tilgængelig" in res["text"].lower()


def test_negativ_ugyldig_aspect_ratio_og_resolution(tmp_path, monkeypatch):
    monkeypatch.setattr(nb, "agy_executable", lambda: "/usr/bin/agy")
    r1 = nb.generate_nano_banana_image(prompt="x", aspect_ratio="99:1", save_dir=tmp_path)
    assert r1["status"] == "error"
    r2 = nb.generate_nano_banana_image(prompt="x", resolution="99K", save_dir=tmp_path)
    assert r2["status"] == "error"


def test_nano_banana_og_veo_er_registreret_i_katalog_og_scopes():
    from core.tools.simple_tools import _TOOL_HANDLERS, get_tool_definitions
    from core.tools.tool_scoping import allowed_tool_names

    new_tools = {
        "nano_banana_image",
        "nano_banana_image_edit",
        "veo_video_generate",
        "veo_video_status",
        "veo_video_cancel",
        "video_budget_status",
    }
    defs = get_tool_definitions() or []
    catalog_names = {
        (d.get("function") or {}).get("name") or d.get("name")
        for d in defs
    } - {None}

    for name in new_tools:
        assert name in _TOOL_HANDLERS, f"{name} mangler i _TOOL_HANDLERS"
        assert name in catalog_names, f"{name} mangler i TOOL_DEFINITIONS"
        assert name in allowed_tool_names(role="owner", scope="chat", all_names=catalog_names)
        assert name in allowed_tool_names(role="owner", scope="code", all_names=catalog_names)
