"""Unit tests for verification_gate_telemetry — the R2 heed-rate tracker.

Tests the public API of ``core/services/verification_gate_telemetry.py``
using an in-memory fake for ``load_json``/``save_json``.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from core.services import telemetry_gate as tg
from core.services import verification_gate_telemetry as vgt
from core.services.verification_gate_telemetry import (
    get_telemetry_summary,
    record_surface,
    record_verify_event,
    sweep_expired_surfaces,
    telemetry_section,
)

# ── Fixtures ────────────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _fake_state_store(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Replace load_json / save_json with an in-memory dict.

    Returns the dict so tests can inspect or pre-seed it.
    """
    store: dict[str, Any] = {}

    def fake_load(name: str, default: Any) -> Any:
        return store.get(name, default)

    def fake_save(name: str, data: Any) -> None:
        store[name] = data

    monkeypatch.setattr(
        "core.services.verification_gate_telemetry.load_json", fake_load
    )
    monkeypatch.setattr(
        "core.services.verification_gate_telemetry.save_json", fake_save
    )
    # Udfaldsaksen cacher sit DB-opslag i 5 min. Uden denne reset ville én
    # tests tal lække ind i den næste.
    vgt._reset_outcome_cache()
    # En unit-test skal ikke ramme produktionens database. Standard er derfor
    # «ingen events» — de tests der måler udfaldsaksen patcher `connect` selv
    # via `_patch_events`.
    import core.runtime.db as _db

    monkeypatch.setattr(
        _db, "connect", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no db"))
    )
    return store


_T = "/repo/a.py"


@pytest.mark.parametrize(("command", "measurable"), [
    ("echo value > =", 0),
    ("echo value > /tmp/result.txt", 0),
    ("echo value > ~/.jarvis-v2/cache/base-check", 0),
    ("echo value > /repo/result.txt", 1),
])
def test_shell_targets_only_make_real_paths_measurable(command, measurable):
    from core.services.verification_gate import _shell_targets

    record_surface(failed_verify_count=0, unverified_count=1, mutation_count=1,
                   verify_count=0, targets=_shell_targets(command))
    summary = get_telemetry_summary()
    assert summary["surfaced_total"] == 1
    assert summary["measurable_total"] == measurable
    assert summary["unmeasurable_total"] == 1 - measurable


@pytest.mark.parametrize("target", [
    "/tmp/kand-merge", "/tmp/ui7.log", "/var/tmp/x.py", "/tmp", "/var/tmp",
    "~/.jarvis-v2/cache/base-check", "~/.jarvis-v2/cache/ui-kand-merge",
    "~/.jarvis-v2/cache", "~/.jarvis-v2/cache/nested/out.json",
    "/de", "/dev", "/d",
])
def test_scratch_and_junk_targets_are_not_recorded(target):
    record_surface(failed_verify_count=0, unverified_count=1, mutation_count=1,
                   verify_count=0, targets=[target, _T])
    assert vgt._load()["surfaces"][-1]["targets"] == [_T]


def test_cache_only_warning_is_unmeasurable(monkeypatch):
    """En advarsel hvis eneste mål ligger under ~/.jarvis-v2/cache/ er umålbar
    og må heller ikke kunne heedes via en cache-læsning."""
    monkeypatch.setenv("HOME", "/home/x")
    record_surface(
        failed_verify_count=0,
        unverified_count=1,
        mutation_count=1,
        verify_count=0,
        targets=[
            "/home/x/.jarvis-v2/cache/base-check",
            "~/.jarvis-v2/cache/ui-kand-merge",
        ],
    )
    record_verify_event(
        tool="verify_file_contains",
        status="ok",
        verify_kind="strict",
        target="/home/x/.jarvis-v2/cache/base-check",
    )
    assert vgt._load()["surfaces"][-1]["targets"] == []
    summary = get_telemetry_summary()
    assert summary["surfaced_total"] == 1
    assert summary["measurable_total"] == 0
    assert summary["unmeasurable_total"] == 1
    assert summary["heeded_total"] == 0
    _patch_events(
        monkeypatch,
        [_verify_row(
            "verify_file_contains",
            datetime.now(UTC) + timedelta(seconds=10),
            target="/home/x/.jarvis-v2/cache/base-check",
        )],
    )
    outcome = vgt.measure_outcome_axis(hours=24)
    assert outcome["surfaces"] == 1
    assert outcome["measurable"] == 0
    assert outcome["unmeasurable"] == 1
    assert outcome["verified"] == 0
    assert outcome["rate"] is None


def test_cache_only_warning_from_gate_section_is_unmeasurable(monkeypatch):
    """Ende-til-ende gennem verification_gate_section(record=True)."""
    from unittest.mock import patch
    from core.services import verification_gate as vg

    monkeypatch.setenv("HOME", "/home/x")
    events = [{
        "kind": "tool.completed",
        "created_at": datetime.now(UTC).isoformat(),
        "payload": {
            "tool": "write_file",
            "status": "ok",
            "path": "/home/x/.jarvis-v2/cache/base-check",
        },
    }]
    with patch("core.services.verification_gate._recent_events", return_value=events):
        section = vg.verification_gate_section(record=True)
    assert section is not None
    assert vgt._load()["surfaces"][-1]["targets"] == []
    summary = get_telemetry_summary()
    assert summary["surfaced_total"] == 1
    assert summary["measurable_total"] == 0
    assert summary["unmeasurable_total"] == 1


def test_non_cache_jarvis_home_and_cache_prefix_sibling_remain_measurable(monkeypatch):
    """Filteret rammer kun cache-mappen selv — ikke config/state eller søstermapper."""
    monkeypatch.setenv("HOME", "/home/x")
    keep = [
        "/home/x/.jarvis-v2/config/runtime.json",
        "/home/x/.jarvis-v2/cache-backup/file.txt",
        "~/.jarvis-v2/cache/../config/other.json",
    ]
    record_surface(
        failed_verify_count=0,
        unverified_count=1,
        mutation_count=1,
        verify_count=0,
        targets=keep + ["/home/x/.jarvis-v2/cache/base-check"],
    )
    assert vgt._load()["surfaces"][-1]["targets"] == sorted([
        "/home/x/.jarvis-v2/cache-backup/file.txt",
        "/home/x/.jarvis-v2/config/other.json",
        "/home/x/.jarvis-v2/config/runtime.json",
    ])
    summary = get_telemetry_summary()
    assert summary["measurable_total"] == 1
    assert summary["unmeasurable_total"] == 0


def test_custom_jarvis_home_cache_is_not_recorded(monkeypatch):
    monkeypatch.setenv("JARVIS_HOME", "/srv/jarvis-runtime")
    record_surface(
        failed_verify_count=0,
        unverified_count=1,
        mutation_count=1,
        verify_count=0,
        targets=["/srv/jarvis-runtime/cache/ui-kand-merge"],
    )
    assert vgt._load()["surfaces"][-1]["targets"] == []
    summary = get_telemetry_summary()
    assert summary["measurable_total"] == 0
    assert summary["unmeasurable_total"] == 1


def test_tilde_target_is_normalised(monkeypatch):
    monkeypatch.setenv("HOME", "/home/x")
    assert vgt._norm_target("~/a/b.py") == "/home/x/a/b.py"
    record_surface(failed_verify_count=0, unverified_count=1, mutation_count=1,
                   verify_count=0, targets=["~/a/b.py"])
    assert vgt._load()["surfaces"][-1]["targets"] == ["/home/x/a/b.py"]


def _surface(overrides: dict | None = None) -> dict:
    """Helper: build a surface record with sensible defaults."""
    base = {
        "at": datetime.now(UTC).isoformat(),
        "kind": "unverified",
        "failed_verify_count": 0,
        "unverified_count": 3,
        "mutation_count": 5,
        "verify_count": 0,
        "targets": [_T],
        "resolved": False,
    }
    if overrides:
        base.update(overrides)
    return base


def test_legacy_scratch_only_targets_are_unmeasurable(_fake_state_store):
    """Historiske poster fra før registrerings-filteret har kun /tmp-mål og må
    ikke tælle i nævneren — de kan aldrig indfris som kontrolpunkter."""
    _fake_state_store["r2_verification_gate_telemetry"] = {
        "surfaces": [
            _surface({"targets": ["/tmp/kand-merge", "/tmp/ui7.log"]}),
            _surface({"targets": ["/de"]}),
        ],
        "reactions": [],
    }
    summary = get_telemetry_summary()
    assert summary["surfaced_total"] == 2
    assert summary["measurable_total"] == 0
    assert summary["unmeasurable_total"] == 2
    assert summary["effective_heed_rate"] is None
    assert summary["strict_heed_rate"] is None
    outcome = vgt.measure_outcome_axis(hours=24)
    assert outcome["surfaces"] == 2
    assert outcome["measurable"] == 0
    assert outcome["rate"] is None


def test_scratch_target_cannot_make_warning_heeded(_fake_state_store):
    """En læsning af samme /tmp-fil er ikke verifikation."""
    _fake_state_store["r2_verification_gate_telemetry"] = {
        "surfaces": [_surface({"targets": ["/tmp/probe.py"]})],
        "reactions": [],
    }
    record_verify_event(
        tool="verify_file_contains",
        status="ok",
        verify_kind="strict",
        target="/tmp/probe.py",
    )
    s = _fake_state_store["r2_verification_gate_telemetry"]["surfaces"][0]
    assert not s.get("heeded_by")


# ── record_surface ──────────────────────────────────────────────────────────


class TestRecordSurface:
    def test_skips_when_no_issues(self, _fake_state_store):
        """No failed_verify AND no unverified → nothing persisted."""
        record_surface(
            failed_verify_count=0,
            unverified_count=0,
            mutation_count=5,
            verify_count=0,
        )
        data = _fake_state_store.get("r2_verification_gate_telemetry", {})
        assert len(data.get("surfaces", [])) == 0

    def test_drops_non_path_targets(self, _fake_state_store):
        """«=», bare ord og tomme strenge er ikke stier og gemmes ikke."""
        record_surface(
            failed_verify_count=0, unverified_count=1, mutation_count=1,
            verify_count=0,
            targets=["", "=", "tests", "/a/b.py", "core/x.py"],
        )
        s = _fake_state_store["r2_verification_gate_telemetry"]["surfaces"][0]
        assert s["targets"] == ["/a/b.py", "core/x.py"]

    def test_persists_failed_verify(self, _fake_state_store):
        """failed_verify > 0 → record with kind='failed_verify'."""
        record_surface(
            failed_verify_count=2,
            unverified_count=0,
            mutation_count=5,
            verify_count=3,
        )
        data = _fake_state_store["r2_verification_gate_telemetry"]
        surfaces = data["surfaces"]
        assert len(surfaces) == 1
        assert surfaces[0]["kind"] == "failed_verify"
        assert surfaces[0]["failed_verify_count"] == 2
        assert surfaces[0]["resolved"] is False

    def test_persists_unverified(self, _fake_state_store):
        """failed_verify=0, unverified>0 → kind='unverified'."""
        record_surface(
            failed_verify_count=0,
            unverified_count=3,
            mutation_count=5,
            verify_count=0,
        )
        data = _fake_state_store["r2_verification_gate_telemetry"]
        assert len(data["surfaces"]) == 1
        assert data["surfaces"][0]["kind"] == "unverified"

    def test_deduplicates_within_30s(self, _fake_state_store):
        """Two calls within 30s of each other → only one record."""
        record_surface(
            failed_verify_count=1,
            unverified_count=0,
            mutation_count=5,
            verify_count=0,
        )
        record_surface(
            failed_verify_count=2,
            unverified_count=0,
            mutation_count=5,
            verify_count=0,
        )
        data = _fake_state_store["r2_verification_gate_telemetry"]
        assert len(data["surfaces"]) == 1

    def test_allows_after_30s(self, _fake_state_store):
        """Two calls >30s apart → both recorded.

        Strategy: pre-seed store with a 31s-old surface, then call
        record_surface — it should NOT deduplicate because the last
        surface is older than 30s.
        """
        old_at = (datetime.now(UTC) - timedelta(seconds=31)).isoformat()
        _fake_state_store["r2_verification_gate_telemetry"] = {
            "surfaces": [_surface({"at": old_at})],
            "reactions": [],
        }
        record_surface(
            failed_verify_count=1,
            unverified_count=0,
            mutation_count=5,
            verify_count=0,
        )
        data = _fake_state_store["r2_verification_gate_telemetry"]
        assert len(data["surfaces"]) == 2


class TestSurfaceAttribution:
    """Surface-rækker stempler actor/session_id/origin/run_id til per-agent audit."""

    def test_unbound_context_stamps_honest_unknown_defaults(self, _fake_state_store):
        record_surface(
            failed_verify_count=0, unverified_count=1, mutation_count=1,
            verify_count=0, targets=[_T],
        )
        s = _fake_state_store["r2_verification_gate_telemetry"]["surfaces"][0]
        assert s["actor"] == "unknown"
        assert s["session_id"] == ""
        assert s["origin"] == ""
        assert s["run_id"] == ""

    def test_explicit_attribution_fields_are_persisted(self, _fake_state_store):
        record_surface(
            failed_verify_count=0, unverified_count=1, mutation_count=1,
            verify_count=0, targets=[_T],
            actor="agent:executor-1",
            session_id="chat-5896c749",
            origin="delegated",
            run_id="visible-0cace30f37bb",
        )
        s = _fake_state_store["r2_verification_gate_telemetry"]["surfaces"][0]
        assert s["actor"] == "agent:executor-1"
        assert s["session_id"] == "chat-5896c749"
        assert s["origin"] == "delegated"
        assert s["run_id"] == "visible-0cace30f37bb"

    def test_derives_visible_jarvis_from_run_and_session_context(self, _fake_state_store):
        from core.identity.workspace_context import reset_context, set_session_id
        from core.services.run_autonomy_context import run_identity_scope

        tok = set_session_id("chat-5896c749")
        try:
            with run_identity_scope("visible-0cace30f37bb", "interactive"):
                record_surface(
                    failed_verify_count=0, unverified_count=2, mutation_count=2,
                    verify_count=0, targets=[_T],
                )
        finally:
            reset_context(tok)
        s = _fake_state_store["r2_verification_gate_telemetry"]["surfaces"][0]
        assert s["actor"] == "visible_jarvis"
        assert s["session_id"] == "chat-5896c749"
        assert s["origin"] == "interactive"
        assert s["run_id"] == "visible-0cace30f37bb"

    def test_derives_visible_origin_fallback_when_run_origin_empty(self, _fake_state_store):
        from core.identity.workspace_context import reset_context, set_session_id
        from core.services.run_autonomy_context import run_identity_scope

        tok = set_session_id("chat-5896c749")
        try:
            with run_identity_scope("visible-0cace30f37bb", ""):
                record_surface(
                    failed_verify_count=0, unverified_count=1, mutation_count=1,
                    verify_count=0, targets=[_T],
                )
        finally:
            reset_context(tok)
        s = _fake_state_store["r2_verification_gate_telemetry"]["surfaces"][0]
        assert s["actor"] == "visible_jarvis"
        assert s["session_id"] == "chat-5896c749"
        assert s["origin"] == "visible"
        assert s["run_id"] == "visible-0cace30f37bb"

    def test_derives_child_agent_identity_and_session(self, _fake_state_store):
        from core.services.child_authority import AgentIdentity, agent_identity_scope
        from core.services.run_autonomy_context import run_identity_scope

        ident = AgentIdentity(agent_id="agent-abc", session_id="chat-agent-1")
        with agent_identity_scope(ident), run_identity_scope("agent-run-9", "agent"):
            record_surface(
                failed_verify_count=0, unverified_count=1, mutation_count=1,
                verify_count=0, targets=[_T],
            )
        s = _fake_state_store["r2_verification_gate_telemetry"]["surfaces"][0]
        assert s["actor"] == "agent:agent-abc"
        assert s["session_id"] == "chat-agent-1"
        assert s["origin"] == "agent"
        assert s["run_id"] == "agent-run-9"

    def test_derives_external_eventbus_actor(self, _fake_state_store):
        from core.eventbus.context import with_actor_context

        with with_actor_context({"kind": "events", "principal_id": "nexus-1"}):
            record_surface(
                failed_verify_count=1, unverified_count=0, mutation_count=1,
                verify_count=1, targets=[_T],
            )
        s = _fake_state_store["r2_verification_gate_telemetry"]["surfaces"][0]
        assert s["actor"] == "events:nexus-1"
        assert s["origin"] == "events"
        assert s["session_id"] == ""
        assert s["run_id"] == ""

    def test_derives_autonomous_jarvis_actor(self, _fake_state_store):
        from core.identity.workspace_context import reset_context, set_session_id
        from core.services.run_autonomy_context import (
            reset_autonomous,
            run_identity_scope,
            set_autonomous,
        )

        auto_tok = set_autonomous(True)
        sess_tok = set_session_id("chat-52d75bf")
        try:
            with run_identity_scope("autonomous-deadbeef", "wakeup"):
                record_surface(
                    failed_verify_count=0, unverified_count=1, mutation_count=1,
                    verify_count=0, targets=[_T],
                )
        finally:
            reset_context(sess_tok)
            reset_autonomous(auto_tok)
        s = _fake_state_store["r2_verification_gate_telemetry"]["surfaces"][0]
        assert s["actor"] == "autonomous_jarvis"
        assert s["session_id"] == "chat-52d75bf"
        assert s["origin"] == "wakeup"
        assert s["run_id"] == "autonomous-deadbeef"

    def test_derives_prewarm_attribution(self, _fake_state_store, monkeypatch):
        import core.services.assembly_prewarm as apw

        monkeypatch.setattr(apw, "is_prewarm_active", lambda: True)
        record_surface(
            failed_verify_count=0, unverified_count=1, mutation_count=1,
            verify_count=0, targets=[_T],
        )
        s = _fake_state_store["r2_verification_gate_telemetry"]["surfaces"][0]
        assert s["actor"] == "prewarm"
        assert s["session_id"] == "__prewarm__"
        assert s["origin"] == "prewarm"
        assert s["run_id"] == ""

    def test_explicit_args_override_runtime_context(self, _fake_state_store):
        from core.identity.workspace_context import reset_context, set_session_id
        from core.services.run_autonomy_context import run_identity_scope

        tok = set_session_id("chat-ctx")
        try:
            with run_identity_scope("visible-ctx", "interactive"):
                record_surface(
                    failed_verify_count=0, unverified_count=1, mutation_count=1,
                    verify_count=0, targets=[_T],
                    actor="agent:override",
                    session_id="chat-explicit",
                    origin="delegated",
                    run_id="run-explicit",
                )
        finally:
            reset_context(tok)
        s = _fake_state_store["r2_verification_gate_telemetry"]["surfaces"][0]
        assert s["actor"] == "agent:override"
        assert s["session_id"] == "chat-explicit"
        assert s["origin"] == "delegated"
        assert s["run_id"] == "run-explicit"

    def test_gate_section_stamps_attribution_without_changing_heed_matching(
        self, _fake_state_store, monkeypatch
    ):
        from core.identity.workspace_context import reset_context, set_session_id
        from core.services import verification_gate as vg
        from core.services.run_autonomy_context import run_identity_scope
        from core.tools.tool_call_telemetry import byg_completed_payload

        skrivning = byg_completed_payload("write_file", "ok", {"path": _T}, {})
        monkeypatch.setattr(vg, "_recent_events", lambda minutes=10: [{
            "kind": "tool.completed",
            "payload": skrivning,
            "created_at": datetime.now(UTC).isoformat(),
        }])
        monkeypatch.setattr(vg, "_observe_verification_decision", lambda **k: None)

        tok = set_session_id("chat-5896c749")
        try:
            with run_identity_scope("visible-0cace30f37bb", "interactive"):
                assert vg.verification_gate_section(record=True)
        finally:
            reset_context(tok)

        surface = _fake_state_store["r2_verification_gate_telemetry"]["surfaces"][0]
        assert surface["actor"] == "visible_jarvis"
        assert surface["session_id"] == "chat-5896c749"
        assert surface["origin"] == "interactive"
        assert surface["run_id"] == "visible-0cace30f37bb"

        record_verify_event(tool="verify_file_contains", status="ok", target=_T)
        summary = get_telemetry_summary()
        assert summary["heeded_strict"] == 1
        assert summary["heed_rate"] == 1.0


# ── record_verify_event ─────────────────────────────────────────────────────


class TestRecordVerifyEvent:
    def test_skips_non_ok_status(self, _fake_state_store):
        """Status != 'ok' → no surface is resolved."""
        # Pre-seed an unresolved surface
        _fake_state_store["r2_verification_gate_telemetry"] = {
            "surfaces": [_surface()],
            "reactions": [],
        }
        record_verify_event(tool="verify_file_contains", status="failed")
        data = _fake_state_store["r2_verification_gate_telemetry"]
        assert data["surfaces"][0]["resolved"] is False

    def test_heeds_most_recent_surface(self, _fake_state_store):
        """OK verify → most recent unresolved surface resolved."""
        old = _surface({"at": (datetime.now(UTC) - timedelta(seconds=50)).isoformat()})
        recent = _surface({"at": (datetime.now(UTC) - timedelta(seconds=10)).isoformat()})
        _fake_state_store["r2_verification_gate_telemetry"] = {
            "surfaces": [old, recent],
            "reactions": [],
        }
        record_verify_event(tool="verify_file_contains", status="ok", target=_T)
        data = _fake_state_store["r2_verification_gate_telemetry"]
        # Only the most recent should be resolved
        assert data["surfaces"][0]["resolved"] is False  # old — untouched
        assert data["surfaces"][1]["resolved"] is True  # recent — heeded
        assert data["surfaces"][1]["heeded_by"] == "verify_file_contains"
        # Reaction recorded
        assert len(data["reactions"]) == 1
        assert data["reactions"][0]["verdict"] == "heeded"

    def test_ignores_outside_window(self, _fake_state_store):
        """Surface older than the 240 min horizon → not heeded."""
        old = _surface({"at": (datetime.now(UTC) - timedelta(minutes=241)).isoformat()})
        _fake_state_store["r2_verification_gate_telemetry"] = {
            "surfaces": [old],
            "reactions": [],
        }
        record_verify_event(tool="verify_file_contains", status="ok", target=_T)
        data = _fake_state_store["r2_verification_gate_telemetry"]
        assert data["surfaces"][0]["resolved"] is False

    def test_does_not_re_resolve_heeded_surface(self, _fake_state_store):
        """Already-resolved surface is skipped."""
        heeded = _surface({"resolved": True, "heeded_by": "verify_file_contains"})
        _fake_state_store["r2_verification_gate_telemetry"] = {
            "surfaces": [heeded],
            "reactions": [{"verdict": "heeded"}],
        }
        record_verify_event(tool="verify_file_contains", status="ok", target=_T)
        data = _fake_state_store["r2_verification_gate_telemetry"]
        assert len(data["reactions"]) == 1  # no new reaction


# ── sweep_expired_surfaces ─────────────────────────────────────────────────


class TestSweepExpiredSurfaces:
    def test_marks_expired_as_ignored(self, _fake_state_store):
        """Surfaces past the 240 min horizon → resolved + ignored_at."""
        old = _surface({"at": (datetime.now(UTC) - timedelta(minutes=241)).isoformat()})
        _fake_state_store["r2_verification_gate_telemetry"] = {
            "surfaces": [old],
            "reactions": [],
        }
        count = sweep_expired_surfaces()
        assert count == 1
        data = _fake_state_store["r2_verification_gate_telemetry"]
        assert data["surfaces"][0]["resolved"] is True
        assert "ignored_at" in data["surfaces"][0]
        assert len(data["reactions"]) == 1
        assert data["reactions"][0]["verdict"] == "ignored"

    def test_skips_recent_surfaces(self, _fake_state_store):
        """Surface within the horizon → untouched."""
        fresh = _surface({"at": datetime.now(UTC).isoformat()})
        _fake_state_store["r2_verification_gate_telemetry"] = {
            "surfaces": [fresh],
            "reactions": [],
        }
        count = sweep_expired_surfaces()
        assert count == 0
        data = _fake_state_store["r2_verification_gate_telemetry"]
        assert data["surfaces"][0]["resolved"] is False

    def test_skips_already_resolved(self, _fake_state_store):
        """Already-resolved surface → not double-counted."""
        resolved = _surface({
            "at": (datetime.now(UTC) - timedelta(seconds=90)).isoformat(),
            "resolved": True,
        })
        _fake_state_store["r2_verification_gate_telemetry"] = {
            "surfaces": [resolved],
            "reactions": [],
        }
        count = sweep_expired_surfaces()
        assert count == 0


# ── heed kræver adressering, ikke kun latens ───────────────────────────────


class TestHeedKraeverAdressering:
    @staticmethod
    def _seed(store, alder: timedelta, **extra) -> None:
        at = (datetime.now(UTC) - alder).isoformat()
        store["r2_verification_gate_telemetry"] = {
            "surfaces": [_surface({"at": at, **extra})],
            "reactions": [],
        }

    def test_hurtigt_kald_paa_andet_maal_er_ikke_heed(self, _fake_state_store):
        self._seed(_fake_state_store, timedelta(seconds=5))
        record_verify_event(
            tool="read_file", status="ok", verify_kind="light", target="/repo/b.py"
        )
        s = get_telemetry_summary()
        assert s["heeded_total"] == 0
        assert s["heed_rate"] == 0.0
        assert s["reaction_60s_rate"] == 1.0  # latensen ses stadig, under eget navn

    def test_hurtigt_kald_uden_maal_er_ikke_heed(self, _fake_state_store):
        self._seed(_fake_state_store, timedelta(seconds=5))
        record_verify_event(tool="db_query", status="ok", verify_kind="light")
        assert get_telemetry_summary()["heeded_total"] == 0

    def test_langsomt_kald_paa_maalet_er_heed(self, _fake_state_store):
        self._seed(_fake_state_store, timedelta(minutes=27))
        record_verify_event(tool="verify_file_contains", status="ok", target=_T)
        s = get_telemetry_summary()
        assert s["heeded_strict"] == 1
        assert s["heed_rate"] == 1.0
        assert s["reaction_60s_rate"] == 0.0

    def test_kald_foer_advarslen_er_ikke_heed(self, _fake_state_store):
        self._seed(_fake_state_store, timedelta(seconds=5))
        record_verify_event(
            tool="verify_file_contains", status="ok", target=_T,
            at=datetime.now(UTC) - timedelta(seconds=30),
        )
        assert get_telemetry_summary()["heeded_total"] == 0

    def test_advarsel_uden_maal_kan_ikke_maales(self, _fake_state_store):
        self._seed(_fake_state_store, timedelta(minutes=241), targets=[])
        record_verify_event(tool="verify_file_contains", status="ok", target=_T)
        s = get_telemetry_summary()
        assert (s["surfaced_total"], s["unmeasurable_total"]) == (1, 1)
        assert (s["heeded_total"], s["ignored_total"]) == (0, 0)
        assert s["heed_rate"] is None

    def test_gammel_latens_post_taeller_ikke_som_heed(self, _fake_state_store):
        gammel = _surface({"resolved": True, "heeded_by": "read_file"})
        del gammel["targets"]
        _fake_state_store["r2_verification_gate_telemetry"] = {
            "surfaces": [gammel], "reactions": [],
        }
        s = get_telemetry_summary()
        assert s["heeded_total"] == 0
        assert s["heed_rate"] is None
        assert s["reaction_60s_total"] == 1

    def test_gate_advarsel_og_rigtig_payload_parres(
        self, _fake_state_store, monkeypatch
    ):
        """Hele kæden: gatens advarsel gemmer målet, og payloaden fra
        `byg_completed_payload` rammer det."""
        from core.services import verification_gate as vg
        from core.tools.tool_call_telemetry import byg_completed_payload

        skrivning = byg_completed_payload("write_file", "ok", {"path": _T}, {})
        monkeypatch.setattr(vg, "_recent_events", lambda minutes=10: [{
            "kind": "tool.completed",
            "payload": skrivning,
            "created_at": datetime.now(UTC).isoformat(),
        }])
        monkeypatch.setattr(vg, "_observe_verification_decision", lambda **k: None)
        assert vg.verification_gate_section(record=True)

        verify = byg_completed_payload(
            "verify_file_contains", "ok", {"path": _T}, {"path": _T}
        )
        record_verify_event(
            tool="verify_file_contains", status="ok", target=vgt._event_target(verify)
        )
        assert get_telemetry_summary()["heeded_strict"] == 1


# ── get_telemetry_summary ──────────────────────────────────────────────────


class TestGetTelemetrySummary:
    def test_empty_when_no_data(self):
        """No surfaces → zero counts, no heed_rate."""
        s = get_telemetry_summary(hours=24)
        assert s["surfaced_total"] == 0
        assert s["heeded_total"] == 0
        assert s["ignored_total"] == 0
        assert s["heed_rate"] is None

    def test_counts_heeded_and_ignored(self, _fake_state_store):
        """Mix of heeded, ignored, unresolved → correct counts."""
        now = datetime.now(UTC)
        _fake_state_store["r2_verification_gate_telemetry"] = {
            "surfaces": [
                # Heeded (within window)
                _surface({
                    "at": (now - timedelta(hours=1)).isoformat(),
                    "resolved": True,
                    "heeded_by": "verify_file_contains",
                }),
                # Ignored (within window)
                _surface({
                    "at": (now - timedelta(hours=2)).isoformat(),
                    "resolved": True,
                    "ignored_at": now.isoformat(),
                }),
                # Unresolved — still in reaction window (<60s), should be
                # counted as surfaced but not heeded or ignored yet
                _surface({
                    "at": (now - timedelta(seconds=30)).isoformat(),
                    "resolved": False,
                }),
            ],
            "reactions": [],
        }
        s = get_telemetry_summary(hours=24)
        assert s["surfaced_total"] == 3
        assert s["heeded_total"] == 1
        assert s["ignored_total"] == 1
        assert s["heed_rate"] == pytest.approx(1 / 3, rel=0.01)

    def test_filters_by_window(self, _fake_state_store):
        """Surfaces outside the lookback window → excluded."""
        now = datetime.now(UTC)
        _fake_state_store["r2_verification_gate_telemetry"] = {
            "surfaces": [
                _surface({
                    "at": (now - timedelta(hours=2)).isoformat(),
                    "resolved": True,
                    "heeded_by": "verify",
                }),
                _surface({
                    "at": (now - timedelta(hours=50)).isoformat(),
                    "resolved": True,
                    "ignored_at": now.isoformat(),
                }),
            ],
            "reactions": [],
        }
        s = get_telemetry_summary(hours=24)
        assert s["surfaced_total"] == 1  # only the 2h-old one

    def test_by_kind_present(self, _fake_state_store):
        """by_kind breakdown is populated."""
        now = datetime.now(UTC)
        _fake_state_store["r2_verification_gate_telemetry"] = {
            "surfaces": [
                _surface({
                    "at": now.isoformat(),
                    "kind": "failed_verify",
                    "resolved": True,
                    "heeded_by": "verify",
                }),
                _surface({
                    "at": (now - timedelta(minutes=30)).isoformat(),
                    "kind": "unverified",
                    "resolved": False,
                }),
            ],
            "reactions": [],
        }
        s = get_telemetry_summary(hours=24)
        assert "failed_verify" in s["by_kind"]
        assert "unverified" in s["by_kind"]
        assert s["by_kind"]["failed_verify"]["surfaced"] == 1
        assert s["by_kind"]["failed_verify"]["heeded"] == 1

    def test_heed_rate_none_when_no_surfaces_in_window(self):
        """No surfaces in window → heed_rate is None."""
        s = get_telemetry_summary(hours=999)
        assert s["heed_rate"] is None


# ── telemetry_section ───────────────────────────────────────────────────────


class TestTelemetrySection:
    def test_none_when_few_surfaces(self, _fake_state_store):
        """<5 surfaces in 24h → None."""
        now = datetime.now(UTC)
        surfaces = [
            _surface({"at": (now - timedelta(hours=i)).isoformat()})
            for i in range(4)
        ]
        _fake_state_store["r2_verification_gate_telemetry"] = {
            "surfaces": surfaces,
            "reactions": [],
        }
        assert telemetry_section() is None

    def test_returns_formatted_with_5_surfaces(self, _fake_state_store):
        """≥5 surfaces → formatted string."""
        now = datetime.now(UTC)
        surfaces = [
            _surface({
                "at": (now - timedelta(hours=i)).isoformat(),
                "resolved": True,
                "heeded_by": "verify_file_contains" if i % 2 == 0 else None,
                "ignored_at": now.isoformat() if i % 2 == 1 else None,
            })
            for i in range(5)
        ]
        _fake_state_store["r2_verification_gate_telemetry"] = {
            "surfaces": surfaces,
            "reactions": [],
        }
        section = telemetry_section()
        assert section is not None
        assert "R2-gate" in section
        assert "surfaced=" in section
        assert "heeded=" in section

    def test_flags_low_heed_rate(self, _fake_state_store):
        """heed_rate < 0.4 → warning flag appended."""
        now = datetime.now(UTC)
        # 5 surfaces, 1 heeded, 4 ignored → 20% rate
        surfaces = [
            _surface({
                "at": (now - timedelta(hours=i)).isoformat(),
                "resolved": True,
                "heeded_by": "verify_file_contains" if i == 0 else None,
                "ignored_at": now.isoformat() if i > 0 else None,
            })
            for i in range(5)
        ]
        _fake_state_store["r2_verification_gate_telemetry"] = {
            "surfaces": surfaces,
            "reactions": [],
        }
        section = telemetry_section()
        assert section is not None
        assert "⚠" in section or "under 40%" in section

    def test_no_flag_when_heed_rate_ok(self, _fake_state_store):
        """heed_rate ≥ 0.4 → no warning flag."""
        now = datetime.now(UTC)
        # 5 surfaces, 3 heeded, 0 ignored, 2 unresolved
        surfaces = [
            _surface({
                "at": (now - timedelta(hours=i)).isoformat(),
                "resolved": True,
                "heeded_by": "verify_file_contains",
            })
            for i in range(3)
        ]
        surfaces += [
            _surface({
                "at": (now - timedelta(hours=i + 3)).isoformat(),
                "resolved": False,
            })
            for i in range(2)
        ]
        _fake_state_store["r2_verification_gate_telemetry"] = {
            "surfaces": surfaces,
            "reactions": [],
        }
        section = telemetry_section()
        assert section is not None
        assert "⚠" not in section


# ── _save: alders-beskæring + ærligt tab (20/9-2026) ────────────────────────


class TestSaveAldersBeskaering:
    """Loftet var et *antal* (500), ikke en *tid*.

    Målt 20/9-2026 stod begge ringe præcis på 500/500, hvilket dækkede 9,7 døgn
    ved ~52 poster/døgn. Ved 500/døgn ville «7d» reelt være 1 døgn — og tallet
    ville se lige så rigtigt ud. Disse tests holder horisonten fast som *tid*,
    og tabet som *talt*.
    """

    @staticmethod
    def _s(dage: float, **extra) -> dict:
        return {
            "at": (datetime.now(UTC) - timedelta(days=dage)).isoformat(),
            "kind": "unverified",
            "resolved": False,
            **extra,
        }

    def test_gamle_poster_ryger_nye_bliver(self, _fake_state_store):
        tg.nulstil_tab()
        vgt._save({"surfaces": [self._s(40), self._s(20), self._s(1)],
                   "reactions": []})
        gemt = _fake_state_store[vgt._TELEMETRY_KEY]
        assert len(gemt["surfaces"]) == 2  # 40 dage ude; 20 og 1 inde

    def test_alderstab_taelles(self, _fake_state_store):
        """Kriterium 2: usynligt tab er ikke i orden. Alders-tabet skal tælles."""
        tg.nulstil_tab()
        vgt._save({"surfaces": [self._s(40), self._s(50), self._s(1)],
                   "reactions": []})
        assert tg.tabt("verification_gate_telemetry.surfaces") == 2

    def test_30d_horisont_er_maalbar(self, _fake_state_store):
        """Kernen i fixet: en post 20 dage gammel overlever, så «30d» er et
        ægte tal og ikke et loft der hed 500."""
        tg.nulstil_tab()
        vgt._save({"surfaces": [self._s(20), self._s(8), self._s(2)],
                   "reactions": []})
        gemt = _fake_state_store[vgt._TELEMETRY_KEY]
        assert len(gemt["surfaces"]) == 3
        assert vgt._RETENTION_DAYS == 30

    def test_uden_tidsstempel_beholdes(self, _fake_state_store):
        """Alder ukendt → behold. Et gæt ville kaste rigtige poster væk."""
        tg.nulstil_tab()
        vgt._save({"surfaces": [{"kind": "x"}, self._s(1)], "reactions": []})
        gemt = _fake_state_store[vgt._TELEMETRY_KEY]
        assert len(gemt["surfaces"]) == 2

    def test_loftet_holder_selv_om_taelleren_braekker(
        self, _fake_state_store, monkeypatch
    ):
        """Regnskabet må aldrig koste os selve beskæringen — en ring uden loft
        ville vokse til den spiste state-filen."""
        monkeypatch.setattr(
            tg, "beskaer_efter_alder",
            lambda *a, **k: (_ for _ in ()).throw(RuntimeError("nede")),
        )
        vgt._save({"surfaces": list(range(vgt._MAX_RECORDS + 500)),
                   "reactions": []})
        gemt = _fake_state_store[vgt._TELEMETRY_KEY]
        assert len(gemt["surfaces"]) == vgt._MAX_RECORDS, "loftet forsvandt med tælleren"

    def test_naiv_tidsstempel_kaster_ikke(self, _fake_state_store):
        """Et naivt tidsstempel (uden tz) må ikke vælte sammenligningen."""
        tg.nulstil_tab()
        naiv = (datetime.now(UTC).replace(tzinfo=None)).isoformat()
        vgt._save({"surfaces": [{"at": naiv, "kind": "unverified"}],
                   "reactions": []})
        gemt = _fake_state_store[vgt._TELEMETRY_KEY]
        assert len(gemt["surfaces"]) == 1


# ── measure_outcome_axis ────────────────────────────────────────────────────
#
# Den gamle akse (`get_telemetry_summary`) måler om der kom et verify-kald
# inden for 60 sekunder. Målt 17/11-2026 faldt 97,5 % af den ægte verifikation
# uden for det vindue, så «ignored» betød «svarede ikke hurtigt nok» — ikke
# «verificerede ikke». Disse tests låser den nye akses kontrakt fast.


class _FakeConn:
    """Minimal DB-stand-in: returnerer de rækker testen giver den."""

    def __init__(self, rows: list[tuple]) -> None:
        self._rows = rows
        self.queries: list[tuple] = []

    def execute(self, sql: str, params: tuple = ()) -> "_FakeConn":
        self.queries.append((sql, params))
        return self

    def fetchall(self) -> list[tuple]:
        return self._rows

    def __enter__(self) -> "_FakeConn":
        return self

    def __exit__(self, *a: object) -> bool:
        return False


def _patch_events(monkeypatch: pytest.MonkeyPatch, rows: list[tuple]) -> _FakeConn:
    """Patch `core.runtime.db.connect` — funktionen importerer den ved kald."""
    import core.runtime.db as _db

    conn = _FakeConn(rows)
    monkeypatch.setattr(_db, "connect", lambda *a, **k: conn)
    return conn


def _verify_row(
    tool: str, when: datetime, status: str = "ok", target: str = _T
) -> tuple:
    import json as _json

    return (
        _json.dumps({
            "tool": tool,
            "status": status,
            "run_id": "r1",
            "path": target,
        }),
        when.isoformat(),
    )


class TestMeasureOutcomeAxis:
    def test_relative_warning_is_heeded_by_absolute_readback(self, _fake_state_store):
        from core.runtime.config import PROJECT_ROOT
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [_surface({"at": (now - timedelta(minutes=10)).isoformat(),
                                   "targets": ["tests/test_x.py"]})], "reactions": []}
        record_verify_event(tool="read_file", status="ok", at=now, verify_kind="light",
                            target=str(PROJECT_ROOT / "tests/test_x.py"))
        assert _fake_state_store[vgt._TELEMETRY_KEY]["surfaces"][0]["heeded_kind"] == "light"

    def test_relative_warning_matches_absolute_repo_verification(self, _fake_state_store, monkeypatch):
        from core.runtime.config import PROJECT_ROOT
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [_surface({"at": (now - timedelta(minutes=10)).isoformat(),
                                   "targets": ["tests/test_x.py"]})], "reactions": []}
        _patch_events(monkeypatch, [_verify_row("verify_file_contains", now - timedelta(minutes=5),
                                                target=str(PROJECT_ROOT / "tests/test_x.py"))])
        assert vgt.measure_outcome_axis()["verified"] == 1

    def test_successful_shell_file_read_has_separate_coverage(self, _fake_state_store, monkeypatch):
        import json
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [_surface({"at": (now - timedelta(minutes=10)).isoformat()})], "reactions": []}
        payload = {"tool": "bash", "status": "ok", "exit_code": 0, "command": "cat /repo/a.py"}
        _patch_events(monkeypatch, [(json.dumps(payload), (now - timedelta(minutes=5)).isoformat())])
        result = vgt.measure_outcome_axis()
        assert result["shell_read_matches"] == 1
        assert result["verified"] == 0  # a read is not a strict verification

    def test_one_shell_read_covers_at_most_one_warning(self, _fake_state_store, monkeypatch):
        import json
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [_surface({"at": (now - timedelta(minutes=m)).isoformat()}) for m in (12, 10)],
            "reactions": []}
        payload = {"tool": "bash", "status": "ok", "exit_code": 0, "command": "cat /repo/a.py"}
        _patch_events(monkeypatch, [(json.dumps(payload), (now - timedelta(minutes=5)).isoformat())])
        assert vgt.measure_outcome_axis()["shell_read_matches"] == 1

    @pytest.mark.parametrize("command,exit_code", [
        ("echo /repo/a.py", 0), ("cat /repo/a.py", 1),
        ("cat /repo/a.py > /tmp/out", 0), ("cat relative/a.py", 0),
        ("cat /repo/a.py; rm /repo/a.py", 0),
    ])
    def test_ambiguous_or_failed_shell_commands_do_not_claim_coverage(
        self, _fake_state_store, monkeypatch, command, exit_code
    ):
        import json
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [_surface({"at": (now - timedelta(minutes=10)).isoformat()})], "reactions": []}
        payload = {"tool": "bash", "status": "ok", "exit_code": exit_code, "command": command}
        _patch_events(monkeypatch, [(json.dumps(payload), (now - timedelta(minutes=5)).isoformat())])
        assert vgt.measure_outcome_axis()["shell_read_matches"] == 0

    def test_no_surfaces_returns_empty(self):
        """Ingen advarsler → ingen rate, ingen DB-forespørgsel."""
        r = vgt.measure_outcome_axis(hours=24)
        assert r["surfaces"] == 0
        assert r["rate"] is None
        assert r["cross_tab"] == {}

    def test_hovedaksen_bruger_30_min_nar_240_min_er_maettet(
        self, _fake_state_store, monkeypatch
    ):
        """Regressionen: en firetimershorisont bliver en kaldstæller.

        Ti verify-kald fordeles på ti af 31 advarsler. Uanset hvilken af de
        ti advarsler der får de tre korte og syv lange latenser, matcher den
        brede horisont alle ti (permutations-p=1,0). Kun tre kald ligger tæt
        nok på advarslen til at tælle på den valgte 30-minuttersakse.
        """
        now = datetime.now(UTC)
        surface_times = [now - timedelta(hours=6 * (31 - i)) for i in range(31)]
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [_surface({"at": at.isoformat()}) for at in surface_times],
            "reactions": [],
        }
        latenser = [5, 15, 25, 60, 75, 90, 120, 150, 180, 210]
        permutationer = 2_000
        brede_match = []
        observeret = None
        for forskydning in range(permutationer):
            split = forskydning % len(latenser)
            roteret = latenser[split:] + latenser[:split]
            rows = [
                _verify_row("verify_file_contains", surface_times[i] + timedelta(minutes=latens))
                for i, latens in enumerate(roteret)
            ]
            _patch_events(monkeypatch, rows)
            r = vgt.measure_outcome_axis(hours=24 * 8)
            brede_match.append(r["per_horizon"][240])
            if forskydning == 0:
                observeret = r

        assert observeret is not None
        p_bred_match = (
            sum(n >= observeret["per_horizon"][240] for n in brede_match)
            / permutationer
        )
        assert p_bred_match == 1.0
        assert observeret["per_horizon"][240] == 10
        assert observeret["per_horizon"][30] == 3
        assert observeret["verified"] == 3
        assert observeret["rate"] == pytest.approx(3 / 31, abs=0.001)

    def test_verify_after_old_window_still_counts(
        self, _fake_state_store, monkeypatch
    ):
        """Kernefejlen: verify 30 min efter advarslen er ude af 60s-vinduet,
        men er stadig en ægte verifikation."""
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [
                _surface({
                    "at": (now - timedelta(minutes=40)).isoformat(),
                    "resolved": True,
                    "ignored_at": (now - timedelta(minutes=39)).isoformat(),
                })
            ],
            "reactions": [],
        }
        _patch_events(
            monkeypatch,
            [_verify_row("verify_file_contains", now - timedelta(minutes=10))],
        )
        r = vgt.measure_outcome_axis(hours=24)
        assert r["surfaces"] == 1
        assert r["verified"] == 1
        assert r["rate"] == 1.0
        # 30 min efter advarslen → med i 30/60/240, ikke i 1/5/10
        assert r["per_horizon"][1] == 0
        assert r["per_horizon"][5] == 0
        assert r["per_horizon"][10] == 0
        assert r["per_horizon"][30] == 1
        assert r["per_horizon"][240] == 1

    @pytest.mark.parametrize(("warned_target", "target"), [
        (_T, _T),
        (_T, "/repo/a.py/generated/result.json"),
        ("orders", "orders/worker"),
        ("https://example.test/api", "https://example.test/api/v1/health"),
    ])
    def test_verify_target_must_be_identical_to_or_below_warned_target(
        self, _fake_state_store, monkeypatch, warned_target, target
    ):
        """Sti, service og URL matcher kun exact eller hierarkisk under."""
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [_surface({
                "at": (now - timedelta(minutes=10)).isoformat(),
                "targets": [warned_target],
            })],
            "reactions": [],
        }
        _patch_events(
            monkeypatch,
            [_verify_row("verify_file_contains", now - timedelta(minutes=5), target=target)],
        )

        r = vgt.measure_outcome_axis(hours=24)

        assert r["verified"] == 1
        assert r["rate"] == 1.0

    def test_unrelated_or_similarly_prefixed_target_does_not_match(
        self, _fake_state_store, monkeypatch
    ):
        """Tid alene og et tekst-prefix uden segmentgrænse må ikke give dækning."""
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [_surface({"at": (now - timedelta(minutes=10)).isoformat()})],
            "reactions": [],
        }
        _patch_events(
            monkeypatch,
            [
                _verify_row(
                    "verify_file_contains",
                    now - timedelta(minutes=5),
                    target="/repo/a.py-unrelated",
                )
            ],
        )

        r = vgt.measure_outcome_axis(hours=24)

        assert r["verified"] == 0
        assert r["rate"] == 0.0
        assert r["per_horizon"][240] == 0

    def test_targetless_surface_is_unmeasurable_not_covered(
        self, _fake_state_store, monkeypatch
    ):
        """Manglende warned_targets har egen andel og forlader dækningsnævneren."""
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [
                _surface({
                    "at": (now - timedelta(minutes=20)).isoformat(),
                    "targets": [],
                }),
                _surface({"at": (now - timedelta(minutes=10)).isoformat()}),
            ],
            "reactions": [],
        }
        _patch_events(
            monkeypatch,
            [_verify_row("verify_file_contains", now - timedelta(minutes=5))],
        )

        r = vgt.measure_outcome_axis(hours=24)

        assert r["surfaces"] == 2
        assert r["measurable"] == 1
        assert r["unmeasurable"] == 1
        assert r["unmeasurable_rate"] == 0.5
        assert r["verified"] == 1
        assert r["rate"] == 1.0

    def test_ignored_but_verified_lands_in_cross_tab(
        self, _fake_state_store, monkeypatch
    ):
        """Den ægte fejlform: gammel akse sagde «ignored», ny akse ser
        verifikationen. Uenigheden SKAL være synlig i cross_tab."""
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [
                _surface({
                    "at": (now - timedelta(minutes=40)).isoformat(),
                    "resolved": True,
                    "ignored_at": (now - timedelta(minutes=39)).isoformat(),
                })
            ],
            "reactions": [],
        }
        _patch_events(
            monkeypatch,
            [_verify_row("verify_file_contains", now - timedelta(minutes=20))],
        )
        r = vgt.measure_outcome_axis(hours=24)
        assert r["cross_tab"]["ignored_but_verified"] == 1
        assert r["cross_tab"]["ignored_and_unverified"] == 0

    def test_genuint_uverificeret_taelles_som_uverificeret(
        self, _fake_state_store, monkeypatch
    ):
        """Modstykket: uden verify-kald er advarslen reelt uverificeret."""
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [
                _surface({
                    "at": (now - timedelta(minutes=90)).isoformat(),
                    "resolved": True,
                    "ignored_at": (now - timedelta(minutes=89)).isoformat(),
                })
            ],
            "reactions": [],
        }
        _patch_events(monkeypatch, [])
        r = vgt.measure_outcome_axis(hours=24)
        assert r["verified"] == 0
        assert r["cross_tab"]["ignored_and_unverified"] == 1

    def test_light_tool_taelles_ikke_som_verifikation(
        self, _fake_state_store, monkeypatch
    ):
        """En læsning er ikke en kontrol. `read_file` står i _LIGHT_VERIFY_TOOLS
        og må ikke gøre en advarsel «verificeret» på udfaldsaksen."""
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [
                _surface({"at": (now - timedelta(minutes=40)).isoformat(),
                          "resolved": True,
                          "ignored_at": (now - timedelta(minutes=39)).isoformat()})
            ],
            "reactions": [],
        }
        _patch_events(monkeypatch, [_verify_row("read_file", now)])
        r = vgt.measure_outcome_axis(hours=24)
        assert r["verified"] == 0
        assert r["rate"] == 0.0

    def test_verify_foer_advarslen_taelles_ikke(
        self, _fake_state_store, monkeypatch
    ):
        """Tidslig orden: et verify-kald der kom FØR advarslen kan ikke være
        en reaktion på den."""
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [
                _surface({"at": (now - timedelta(minutes=40)).isoformat(),
                          "resolved": True,
                          "ignored_at": (now - timedelta(minutes=39)).isoformat()})
            ],
            "reactions": [],
        }
        _patch_events(
            monkeypatch,
            [_verify_row("verify_file_contains", now - timedelta(minutes=60))],
        )
        r = vgt.measure_outcome_axis(hours=24)
        assert r["verified"] == 0

    def test_feajlet_verify_taelles_ikke(self, _fake_state_store, monkeypatch):
        """Et verify-kald der selv fejlede beviser ingenting."""
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [
                _surface({"at": (now - timedelta(minutes=40)).isoformat(),
                          "resolved": True,
                          "ignored_at": (now - timedelta(minutes=39)).isoformat()})
            ],
            "reactions": [],
        }
        _patch_events(
            monkeypatch,
            [_verify_row("verify_file_contains", now, status="failed")],
        )
        r = vgt.measure_outcome_axis(hours=24)
        assert r["verified"] == 0

    def test_median_seconds_to_verify(self, _fake_state_store, monkeypatch):
        """Median reaktionstid måles på dem der BLEV verificeret."""
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [
                _surface({"at": (now - timedelta(minutes=50)).isoformat()}),
                _surface({"at": (now - timedelta(minutes=30)).isoformat()}),
            ],
            "reactions": [],
        }
        _patch_events(
            monkeypatch,
            [
                _verify_row("verify_file_contains", now - timedelta(minutes=40)),
                _verify_row("verify_file_contains", now - timedelta(minutes=10)),
            ],
        )
        r = vgt.measure_outcome_axis(hours=24)
        # 10 min og 20 min → median 15 min = 900 s
        assert r["median_seconds_to_verify"] == pytest.approx(900.0, rel=0.02)


class TestSectionViserAegteDaekning:
    """Koblingen: uden disse to er `measure_outcome_axis` en funktion ingen
    kalder — præcis den teater-form den skal afløse."""

    def test_sektionen_viser_aegte_daekning(self, _fake_state_store, monkeypatch):
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [
                _surface({
                    "at": (now - timedelta(minutes=35 + i)).isoformat(),
                    "resolved": True,
                    "ignored_at": now.isoformat(),
                })
                for i in range(5)
            ],
            "reactions": [],
        }
        _patch_events(
            monkeypatch,
            [_verify_row("verify_file_contains", now - timedelta(minutes=30))],
        )
        section = telemetry_section()
        assert section is not None
        assert "udfald umålbar: 0/5 (0%)" in section
        assert "mål-bundet strict verify ≤30 min" in section
        assert "1/5" in section

    def test_uden_db_viser_kun_den_gamle_akse(self, _fake_state_store):
        """DB-fejl må ikke tage prompten med sig — sektionen skal stadig
        rendere, bare uden den ægte akse."""
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [
                _surface({"at": (now - timedelta(hours=i)).isoformat()})
                for i in range(5)
            ],
            "reactions": [],
        }
        section = telemetry_section()
        assert section is not None
        assert "R2-gate" in section
        assert "mål-bundet strict verify" not in section


class TestMeasureDerivableVerify:
    @staticmethod
    def _row(tool, when, path, status="ok", run_id="run-1"):
        import json as _json

        return (_json.dumps({"tool": tool, "status": status, "path": path, "run_id": run_id}), when.isoformat())

    def test_counts_verified_and_gain_one_to_one(self, _fake_state_store, monkeypatch):
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {"surfaces": [], "reactions": []}
        _patch_events(monkeypatch, [
            self._row("write_file", now - timedelta(minutes=300), "/a.py"),
            self._row("edit_file", now - timedelta(minutes=290), "/b.py"),
            self._row("write_file", now - timedelta(minutes=280), "/c.py"),
            self._row("verify_file_contains", now - timedelta(minutes=270), "/a.py"),
            self._row("verify_file_contains", now - timedelta(minutes=10), "/c.py"),  # >240 min
            self._row("write_file", now - timedelta(minutes=5), "/d.py", status="error"),
        ])
        r = vgt.measure_derivable_verify(hours=24)
        assert r["mutations"] == 3
        assert r["verified_now"] == 1
        assert r["derivable_gain"] == 2
        assert r["rate_now"] == 0.333

    def test_surfaces_with_mutated_target(self, _fake_state_store, monkeypatch):
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {
            "surfaces": [
                _surface({"at": (now - timedelta(minutes=5)).isoformat(), "targets": ["/a.py"]}),
                _surface({"at": (now - timedelta(minutes=4)).isoformat(), "targets": ["svc"]}),
            ],
            "reactions": [],
        }
        _patch_events(monkeypatch, [self._row("write_file", now - timedelta(minutes=9), "/a.py")])
        r = vgt.measure_derivable_verify(hours=24)
        assert r["surfaces"] == 2
        assert r["surfaces_with_mutated_target"] == 1

    def test_empty(self, _fake_state_store, monkeypatch):
        _patch_events(monkeypatch, [])
        r = vgt.measure_derivable_verify(hours=24)
        assert r["mutations"] == 0 and r["rate_now"] is None

    def test_match_requires_same_run_and_exact_path(self, _fake_state_store, monkeypatch):
        now = datetime.now(UTC)
        _fake_state_store[vgt._TELEMETRY_KEY] = {"surfaces": [], "reactions": []}
        _patch_events(monkeypatch, [
            self._row("write_file", now - timedelta(minutes=10), "/x/a.py"),
            self._row("write_file", now - timedelta(minutes=9), "/unknown", run_id=""),
            self._row("verify_file_contains", now - timedelta(minutes=8), "/x/a.py", run_id="other"),
            self._row("verify_file_contains", now - timedelta(minutes=7), "a.py"),
        ])
        r = vgt.measure_derivable_verify(hours=24)
        assert (r["mutations"], r["mutations_with_run"], r["mutations_without_run"]) == (2, 1, 1)
        assert r["verified_now"] == 0 and r["derivable_gain"] == 1
        assert r["rate_if_derived"] is None
