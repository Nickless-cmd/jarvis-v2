"""Tests for Veo async video lifecycle, discovery, budget-gate, DIL/HTML media bridge og Mission Control."""
from __future__ import annotations

import base64
from datetime import UTC, datetime
import json
from pathlib import Path

import pytest

from core.costing import video_budget as vb
from core.services import media_artifact as ma
from core.services import veo_job_store as js
from core.tools import veo_video_tools as veo

_FAKE_MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + (b"\x00" * 64)
_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA"
    "60e6kgAAAABJRU5ErkJggg=="
)


def _mock_discovery(models: list[dict] | None = None) -> dict:
    if models is None:
        models = [{
            "id": "veo-3.1-fast-generate-preview",
            "name": "models/veo-3.1-fast-generate-preview",
            "display_name": "Veo 3.1 Fast Preview",
            "methods": ["predictLongRunning"],
            "capabilities": veo.model_capabilities("veo-3.1-fast-generate-preview"),
            "sample_4s_720p_max_usd": 0.40,
            "pricing_basis": "veo-3.1-fast @ 720p: $0.10/s x 4s",
        }]
    return {
        "provider": "gemini",
        "available": bool(models),
        "credential_present": True,
        "auth_profile": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "total_api_models": 67,
        "models": models,
        "reason": None if models else "0 Veo-modeller tilgængelige på nuværende nøgle",
    }


def test_event_kind_er_tilladt_familie():
    from core.eventbus.events import ALLOWED_EVENT_FAMILIES, Event
    assert veo._EVENT_KIND.split(".", 1)[0] in ALLOWED_EVENT_FAMILIES
    Event.create(kind=veo._EVENT_KIND, payload={})


def test_discovery_blokerer_aerligt_naar_nul_veo_modeller_findes(isolated_runtime, monkeypatch):
    monkeypatch.setattr(veo, "discover_veo_models", lambda: _mock_discovery(models=[]))
    res = veo.submit_veo_video_job(prompt="en fugl flyver over fjorden")
    assert res["status"] == "error"
    assert res["blocked"] is True
    assert res["reason"] == "veo_model_unavailable"
    # Ingen reservation må oprettes når ingen Veo-model findes!
    assert vb.get_video_budget_status()["reserved_usd"] == 0.0


def test_ukendt_pris_blokerer_foer_providerkald(isolated_runtime, monkeypatch):
    unknown_model = {
        "id": "veo-experimental-unpriced",
        "name": "models/veo-experimental-unpriced",
        "display_name": "Veo Unpriced",
        "methods": ["predictLongRunning"],
        "capabilities": {
            "text_to_video": True,
            "image_to_video": False,
            "supports_audio": False,
            "resolutions": ["720p"],
            "aspect_ratios": ["16:9"],
            "durations_seconds": [4],
            "supports_cancel": False,
        },
        "sample_4s_720p_max_usd": None,
        "pricing_basis": "ukendt",
    }
    called = {"http": 0}
    monkeypatch.setattr(veo, "discover_veo_models", lambda: _mock_discovery([unknown_model]))
    monkeypatch.setattr(
        veo, "_http_json", lambda *a, **kw: (called.__setitem__("http", called["http"] + 1) or {"ok": True})
    )
    res = veo.submit_veo_video_job(
        prompt="test", model="veo-experimental-unpriced", generate_audio=False
    )
    assert res["status"] == "error"
    assert res["blocked"] is True
    assert res["reason"] == "unknown_price_blocked"
    assert called["http"] == 0


def test_kapabilitets_guard_antager_ikke_alle_modeller_kan_alt(isolated_runtime, monkeypatch, tmp_path):
    lite = {
        "id": "veo-3.1-lite-generate-001",
        "name": "models/veo-3.1-lite-generate-001",
        "display_name": "Veo 3.1 Lite",
        "methods": ["predictLongRunning"],
        "capabilities": veo.model_capabilities("veo-3.1-lite-generate-001"),
        "sample_4s_720p_max_usd": 0.20,
        "pricing_basis": "lite",
    }
    monkeypatch.setattr(veo, "discover_veo_models", lambda: _mock_discovery([lite]))
    # Lite understøtter ikke 4K!
    res = veo.submit_veo_video_job(prompt="test", model="veo-3.1-lite-generate-001", resolution="4k")
    assert res["status"] == "error"
    assert "4k" in res["text"].lower()


def test_fuld_async_lifecycle_genoptagelse_efter_genstart_og_afregning(isolated_runtime, tmp_path, monkeypatch):
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    ref_img = tmp_path / "startframe.png"
    ref_img.write_bytes(_PNG_BYTES)

    monkeypatch.setattr(veo, "discover_veo_models", lambda: _mock_discovery())
    monkeypatch.setattr(veo, "_gemini_credentials", lambda: ("test-key-never-logged", "gemini", "https://generativelanguage.googleapis.com/v1beta"))

    http_calls: list[tuple[str, str]] = []

    def _fake_http(method, url, *, api_key, body=None, timeout=45):
        http_calls.append((method, url))
        if method == "POST" and url.endswith(":predictLongRunning"):
            assert body["instances"][0]["image"]["mimeType"] == "image/png"
            return {"ok": True, "status_code": 200, "data": {"name": "operations/veo-op-123"}}
        if method == "GET" and url.endswith("/operations/veo-op-123"):
            if len(http_calls) == 2:
                return {"ok": True, "status_code": 200, "data": {"name": "operations/veo-op-123", "done": False}}
            return {
                "ok": True,
                "status_code": 200,
                "data": {
                    "name": "operations/veo-op-123",
                    "done": True,
                    "response": {
                        "generateVideoResponse": {
                            "generatedSamples": [{
                                "video": {
                                    "uri": "https://generativelanguage.googleapis.com/v1beta/files/vid123:download",
                                    "mimeType": "video/mp4",
                                }
                            }]
                        }
                    },
                },
            }
        raise AssertionError(f"Uventet kald: {method} {url}")

    import core.services.attachment_service as att
    monkeypatch.setattr(veo, "_http_json", _fake_http)
    monkeypatch.setattr(veo, "_http_download_bytes", lambda url, *, api_key, timeout=120: (_FAKE_MP4, "video/mp4", ""))
    monkeypatch.setattr(att, "register_generated_media", lambda **kw: "att-veo-1")

    # 1. Submit image-to-video (4s 720p @ $0.10/s = $0.40 reserveret)
    sub = veo.submit_veo_video_job(
        prompt="bølger slår ind mod kysten",
        reference_image=str(ref_img),
        duration_seconds=4,
        resolution="720p",
        idempotency_key="idem-lifecycle-1",
        extra_allowed_ref_roots=[tmp_path],
        now=now,
    )
    assert sub["status"] == "ok"
    job_id = sub["job_id"]
    assert sub["operation_name"] == "operations/veo-op-123"
    assert vb.get_video_budget_status(now=now)["reserved_usd"] == 0.40
    assert vb.get_video_budget_status(now=now)["available_usd"] == 9.60

    # 2. Idempotent gentagelse må IKKE oprette nyt job eller dobbelt reservation
    replay = veo.submit_veo_video_job(
        prompt="bølger slår ind mod kysten",
        reference_image=str(ref_img),
        duration_seconds=4,
        resolution="720p",
        idempotency_key="idem-lifecycle-1",
        extra_allowed_ref_roots=[tmp_path],
        now=now,
    )
    assert replay["idempotent_replay"] is True
    assert replay["job_id"] == job_id
    assert len(http_calls) == 1

    # 3. Første poll: stadig running
    p1 = veo.poll_veo_video_job(job_id, save_dir=tmp_path, now=now)
    assert p1["status"] == "ok" and p1["done"] is False
    assert js.get_job(job_id)["status"] == "running"

    # 4. Simuler genstart: resume_pending_veo_jobs finder det persisterede job i SQLite og færdiggør det!
    resumed = veo.resume_pending_veo_jobs(save_dir=tmp_path, now=now)
    assert len(resumed) == 1
    done = resumed[0]
    assert done["status"] == "ok" and done["done"] is True
    assert done["attachment_id"] == "att-veo-1"
    assert Path(done["path"]).is_file()
    assert done["cost_usd"] == 0.40

    # Budget afregnet korrekt: $0 reserveret, $0.40 afregnet, $9.60 disponibelt
    st = vb.get_video_budget_status(now=now)
    assert st["reserved_usd"] == 0.0
    assert st["settled_usd"] == 0.40
    assert st["available_usd"] == 9.60


def test_bounded_retries_og_submit_timeout_holder_reservation(isolated_runtime, monkeypatch):
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(veo, "discover_veo_models", lambda: _mock_discovery())
    monkeypatch.setattr(veo, "_gemini_credentials", lambda: ("key", "gemini", "https://generativelanguage.googleapis.com/v1beta"))
    monkeypatch.setattr(veo.time, "sleep", lambda _: None)

    calls = {"n": 0}

    def _flaky_then_ok(method, url, *, api_key, body=None, timeout=45):
        calls["n"] += 1
        if calls["n"] < 2:
            return {"ok": False, "status_code": 503, "error": "HTTP 503", "retryable": True, "timeout": False}
        return {"ok": True, "status_code": 200, "data": {"name": "operations/veo-retry-ok"}}

    monkeypatch.setattr(veo, "_http_json", _flaky_then_ok)
    r = veo.submit_veo_video_job(prompt="retry test", duration_seconds=4, idempotency_key="idem-retry", now=now)
    assert r["status"] == "ok"
    assert calls["n"] == 2
    assert js.get_job(r["job_id"])["retry_count"] == 1
    # Stadig kun ÉN reservation ($0.40)
    assert vb.get_video_budget_status(now=now)["reserved_usd"] == 0.40

    # Timeout på nyt job -> ukendt status, reservation fastholdes i unknown_pending!
    monkeypatch.setattr(
        veo,
        "_http_json",
        lambda *a, **kw: {"ok": False, "status_code": 0, "error": "timed out", "retryable": False, "timeout": True},
    )
    r_to = veo.submit_veo_video_job(prompt="timeout test", duration_seconds=4, idempotency_key="idem-to", now=now)
    assert r_to["status"] == "error"
    assert js.get_job(r_to["job_id"])["status"] == "unknown_status"
    st = vb.get_video_budget_status(now=now)
    assert st["unknown_pending_usd"] == 0.40
    assert st["reserved_usd"] == 0.80


def test_cancel_frigiver_kun_ved_bekraeftet_ubetalt(isolated_runtime, monkeypatch):
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(veo, "discover_veo_models", lambda: _mock_discovery())
    monkeypatch.setattr(veo, "_gemini_credentials", lambda: ("key", "gemini", "https://generativelanguage.googleapis.com/v1beta"))
    monkeypatch.setattr(
        veo,
        "_http_json",
        lambda m, u, **kw: (
            {"ok": True, "status_code": 200, "data": {"name": "operations/veo-c1"}}
            if u.endswith(":predictLongRunning")
            else {"ok": True, "status_code": 200, "data": {}}  # ingen unbilled-bekræftelse!
        ),
    )
    sub = veo.submit_veo_video_job(prompt="cancel test", duration_seconds=4, idempotency_key="idem-c1", now=now)
    c1 = veo.cancel_veo_video_job(sub["job_id"], now=now)
    assert c1["status"] == "ok"
    assert c1["reservation_released"] is False
    assert vb.get_video_budget_status(now=now)["unknown_pending_usd"] == 0.40


def test_dil_og_html_medie_bro_og_adgangskontrol(isolated_runtime, tmp_path, monkeypatch):
    from core.services.widget_dokument import CSP, pak

    img_file = tmp_path / "nb.png"
    img_file.write_bytes(_PNG_BYTES)
    vid_file = tmp_path / "veo.mp4"
    vid_file.write_bytes(_FAKE_MP4)

    records = {
        "att-img": {"attachment_id": "att-img", "mime_type": "image/png", "local_path": str(img_file), "filename": "nb.png"},
        "att-vid": {"attachment_id": "att-vid", "mime_type": "video/mp4", "local_path": str(vid_file), "filename": "veo.mp4"},
    }
    import core.services.attachment_service as att
    monkeypatch.setattr(att, "get_attachment", lambda aid: records.get(aid))
    monkeypatch.setattr(att, "attachment_visible_to_user", lambda aid, uid: uid == "owner-1")

    # Uautoriseret bruger afvises
    denied = ma.build_media_html_fragment("att-img", user_id="other-user")
    assert denied["status"] == "error"

    # Autoriseret bruger får CSP-sikkert HTML-fragment til både billede og video (ingen autoplay)
    img_frag = ma.build_media_html_fragment("att-img", user_id="owner-1", alt="Nano Banana ikon")
    vid_frag = ma.build_media_html_fragment("att-vid", user_id="owner-1", alt="Veo klip", poster_attachment_id="att-img")
    assert img_frag["status"] == "ok"
    assert "data:image/png;base64," in img_frag["html"]
    assert vid_frag["status"] == "ok"
    assert "data:video/mp4;base64," in vid_frag["html"]
    assert "controls muted playsinline" in vid_frag["html"]
    assert "autoplay" not in vid_frag["html"].lower()

    # Pak i widget_dokument — CSP tillader data: for billeder og video, og NÆGTER alt netværk!
    doc = pak(img_frag["html"] + "\n" + vid_frag["html"], titel="Media-præsentation")
    assert CSP in doc
    assert "default-src 'none'" in doc
    assert "img-src data:" in doc
    assert "media-src data:" in doc


def test_mission_control_media_routes(isolated_runtime):
    from apps.api.jarvis_api.routes.mission_control import (
        mc_media_overview,
        mc_veo_jobs,
        mc_video_budget,
        mc_video_budget_update_policy,
    )
    from apps.api.jarvis_api.routes.mission_control_media import VideoBudgetPolicyUpdate

    ov = mc_media_overview(include_live_discovery=False)
    assert ov["status"] == "ok"
    assert ov["video_budget"]["available_usd"] == 10.0
    assert ov["policy_invariants"]["video_budget_usable_for_images"] is False
    assert ov["policy_invariants"]["auto_topup_enabled"] is False
    assert any(t["name"] == "nano_banana_image" for t in ov["tools"]["image"])
    assert any(t["name"] == "veo_video_generate" for t in ov["tools"]["video"])

    bud = mc_video_budget()
    assert bud["monthly_allowance_usd"] == 10.0

    upd = mc_video_budget_update_policy(VideoBudgetPolicyUpdate(monthly_allowance_usd=12.5))
    assert upd["monthly_allowance_usd"] == 12.5

    jobs = mc_veo_jobs()
    assert jobs["status"] == "ok"
    assert jobs["count"] == 0
