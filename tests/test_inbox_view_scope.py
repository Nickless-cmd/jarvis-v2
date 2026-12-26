"""Focused unit tests for M4 scope-before-count inbox_view boundary."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from core.identity import workspace_context as ws_ctx
from core.runtime import db_inbox
from core.services import inbox_binding, inbox_view
from core.services.inbox_binding import InboxScope, SourceAuthority, authority_dict
from core.services.inbox_view import Kilder, byg_indbakke

BJORN = "bjorn"
OTHER = "en-anden-bruger"
TID = 1791028800.0
DAG = 86400.0

CHAT1 = InboxScope(BJORN, "chat", "chat-1", "ws-bjorn")
CHAT2 = InboxScope(BJORN, "chat", "chat-2", "ws-bjorn")
CODE1 = InboxScope(BJORN, "code", "code-1", "ws-bjorn", "git", "/tmp/repo")
OTHER_CHAT = InboxScope(OTHER, "chat", "chat-other", "ws-other")
SCOPES = {(s.owner_id, s.session_id): s for s in (CHAT1, CHAT2, CODE1, OTHER_CHAT)}
_SECTIONS = (
    "vakte", "venter_paa_dig", "i_gang", "sideopgaver", "beslutninger",
    "genstarter", "referater", "orientering", "paa_vej", "planlagte",
    "venter_paa_bjorn",
)


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, UTC).isoformat()


def _all_ids(view: dict[str, Any]) -> list[str]:
    return [p["id"] for s in _SECTIONS for p in view.get(s, []) if isinstance(p, dict)]


def _scope_attr(scope_obj: Any, key: str) -> Any:
    return scope_obj.get(key) if isinstance(scope_obj, dict) else getattr(scope_obj, key, None)


def _auth(scope: InboxScope, sid: str, **kw: Any) -> SourceAuthority:
    base = dict(
        scope=scope, source_kind="self_wakeup", source_id=sid,
        occurrence_id=f"occ-{sid}", authority_ref=f"ref-{sid}",
        revision=1, wake_allowed=True, active=True,
    )
    base.update(kw)
    return SourceAuthority(**base)


def _post(scope: InboxScope, pid: str, auth: SourceAuthority, **kw: Any) -> dict[str, Any]:
    d: dict[str, Any] = {
        "id": pid, "bruger_id": scope.owner_id, "session_id": scope.session_id,
        "kildetype": "wakeup", "kilde_id": pid, "oprettende_run_id": "",
        "verificeret_ejer": db_inbox.EJER_JARVIS, "kraever_handling": True,
        "status": db_inbox.STATUS_AABEN, "beskrivelse": f"post {pid}",
        "output_sti": "", "output_bytes": None, "paamindelser": 0,
        "sidste_paamindelse_at": "", "sidste_paamindelse_tur": "",
        "created_at": _iso(TID), "afgjort_at": "", "afgjort_grund": "",
        "binding": authority_dict(auth),
    }
    d.update(kw)
    return d


def _setup_env(
    monkeypatch: pytest.MonkeyPatch,
    scope: InboxScope | None,
    authorities: dict[tuple[str, str], SourceAuthority | None] | None = None,
    resolver: Any = None,
) -> None:
    monkeypatch.setattr(inbox_view, "_ejer_id", lambda: BJORN)
    monkeypatch.setattr(ws_ctx, "current_user_id", lambda: scope.owner_id if scope else "")
    monkeypatch.setattr(ws_ctx, "current_session_id", lambda: scope.session_id if scope else "")
    monkeypatch.setattr(ws_ctx, "current_workspace_name", lambda: scope.workspace if scope else "")
    monkeypatch.setattr(ws_ctx, "current_role", lambda: "owner" if scope else "")
    monkeypatch.setattr(inbox_binding, "canonical_owner", lambda v: str(v or "").strip())
    monkeypatch.setattr(inbox_binding, "_session_scope", lambda o, s: SCOPES.get((o, s)))
    table = dict(authorities or {})
    fn = resolver if resolver is not None else (lambda sid, oid: table.get((sid, oid)))
    monkeypatch.setattr(inbox_binding, "_resolvers", {"self_wakeup": fn})


def _kilder(**kw: Any) -> Kilder:
    base: dict[str, Any] = {
        "poster": lambda _b: [], "side_opgaver": lambda _b: [],
        "vaekninger": lambda _b: [], "jobs": lambda _b: [],
        "godkendelser": lambda _b: [], "planlagte": lambda _b: [],
        "gentagende": lambda _b: [], "proces_lever": lambda _p: True,
        "turens_wakeup_id": lambda: "", "backlog_tal": lambda: 0,
        "backlog_handling_tal": lambda: 0,
    }
    base.update(kw)
    return Kilder(**base)


def test_owner_same_session_positive_memoized_and_no_global_backlog(monkeypatch):
    auth = _auth(CHAT1, "wake-own")
    _setup_env(monkeypatch, CHAT1, {(auth.source_id, auth.occurrence_id): auth})
    calls = {"poster": 0, "vaekninger": 0, "backlog": 0}

    def read_poster(_b: str) -> list[dict[str, Any]]:
        calls["poster"] += 1
        return [_post(CHAT1, "wake-own", auth, beskrivelse="own task")]

    def read_wakes(_b: str) -> list[dict[str, Any]]:
        calls["vaekninger"] += 1
        return []

    def fail_backlog() -> int:
        calls["backlog"] += 1
        raise AssertionError("global backlog must not be called")

    v = byg_indbakke(
        BJORN, nu_ts=TID,
        kilder=_kilder(
            poster=read_poster, vaekninger=read_wakes,
            backlog_tal=fail_backlog, backlog_handling_tal=fail_backlog,
        ),
    )
    assert v["status"] == "ok"
    assert v.get("completeness") == "complete" and v.get("complete") is True
    assert _scope_attr(v.get("scope"), "session_id") == "chat-1"
    assert any(v.get(k) for k in ("freshness_at", "generated_at", "as_of", "captured_at", "read_at", "timestamp", "freshness"))
    assert isinstance(v.get("coverage"), dict)
    assert _all_ids(v) == ["wake-own"]
    assert calls == {"poster": 1, "vaekninger": 1, "backlog": 0}
    assert not v.get("backlog_tal") and not v.get("backlog_handling_tal")


def test_newer_same_owner_other_chat_and_code_excluded(monkeypatch):
    a1, a2, a3 = _auth(CHAT1, "own-1"), _auth(CHAT2, "chat2-new"), _auth(CODE1, "code1-new")
    _setup_env(monkeypatch, CHAT1, {(a.source_id, a.occurrence_id): a for a in (a1, a2, a3)})
    rows = [
        _post(CHAT2, "chat2-new", a2, created_at=_iso(TID)),
        _post(CODE1, "code1-new", a3, created_at=_iso(TID)),
        _post(CHAT1, "own-1", a1, created_at=_iso(TID - 2 * DAG)),
    ]
    v = byg_indbakke(BJORN, nu_ts=TID, kilder=_kilder(poster=lambda _b: rows))
    assert v["status"] == "ok" and v.get("completeness") == "complete"
    assert _all_ids(v) == ["own-1"]


def test_expired_open_item_remains_visible_without_gate(monkeypatch):
    auth = _auth(CHAT1, "expired", expires_at="2026-01-01T00:00:00+00:00")
    _setup_env(monkeypatch, CHAT1, {(auth.source_id, auth.occurrence_id): auth})
    row = _post(CHAT1, "expired", auth, expires_at="2026-01-01T00:00:00+00:00",
                udloebet=True, kraever_handling=False, bloker=False)
    view = byg_indbakke(BJORN, nu_ts=TID, kilder=_kilder(poster=lambda _b: [row]))
    assert "expired" in _all_ids(view)
    assert not any(p.get("kraever_handling") for section in _SECTIONS for p in view.get(section, []))


def test_foreign_before_own_filtered_before_cap(monkeypatch):
    auths: dict[tuple[str, str], SourceAuthority] = {}
    rows: list[dict[str, Any]] = []
    for i in range(12):
        a = _auth(OTHER_CHAT, f"f-{i}")
        auths[(a.source_id, a.occurrence_id)] = a
        rows.append(_post(OTHER_CHAT, f"f-{i}", a, kildetype="digest", kraever_handling=False))
    own = _auth(CHAT1, "own-last")
    auths[(own.source_id, own.occurrence_id)] = own
    rows.append(_post(CHAT1, "own-last", own, kildetype="digest", kraever_handling=False))
    _setup_env(monkeypatch, CHAT1, auths)
    v = byg_indbakke(BJORN, nu_ts=TID, kilder=_kilder(poster=lambda _b: rows))
    assert _all_ids(v) == ["own-last"] and not v.get("referater_skjult")


def test_missing_context_and_owner_mismatch_zero_reader_calls(monkeypatch):
    hits: list[str] = []
    spy = lambda name: (lambda *_a: hits.append(name) or [])
    k = Kilder(
        poster=spy("poster"), side_opgaver=spy("side"), vaekninger=spy("wake"),
        jobs=spy("jobs"), godkendelser=spy("appr"), planlagte=spy("plan"),
        gentagende=spy("rec"), proces_lever=lambda _p: hits.append("pid") or True,
        turens_wakeup_id=lambda: hits.append("turn") or "",
        backlog_tal=lambda: hits.append("bl") or 0,
        backlog_handling_tal=lambda: hits.append("blh") or 0,
    )
    _setup_env(monkeypatch, None)
    v1 = byg_indbakke(BJORN, nu_ts=TID, kilder=k)
    assert v1["status"] == "unknown" and v1.get("complete") is not True and hits == []

    _setup_env(monkeypatch, CHAT1)
    v2 = byg_indbakke(OTHER, nu_ts=TID, kilder=k)
    assert v2["status"] == "unknown" and v2.get("complete") is not True and hits == []


def test_resolver_revoked_throws_and_raw_unbound_omitted(monkeypatch):
    a_rev = _auth(CHAT1, "rev-1")
    revoked = _auth(CHAT1, "rev-1", active=False)
    _setup_env(monkeypatch, CHAT1, {(a_rev.source_id, a_rev.occurrence_id): revoked})
    v_rev = byg_indbakke(BJORN, nu_ts=TID, kilder=_kilder(poster=lambda _b: [_post(CHAT1, "rev-1", a_rev)]))
    assert _all_ids(v_rev) == []

    def boom(_sid: str, _oid: str) -> SourceAuthority | None:
        raise RuntimeError("resolver offline")

    _setup_env(monkeypatch, CHAT1, resolver=boom)
    v_err = byg_indbakke(BJORN, nu_ts=TID, kilder=_kilder(poster=lambda _b: [_post(CHAT1, "rev-1", a_rev)]))
    assert _all_ids(v_err) == [] and v_err.get("complete") is not True
    assert v_err.get("completeness") in {"partial", "unknown"}

    _setup_env(monkeypatch, CHAT1, {})
    raw_wake = [{"wakeup_id": "raw-1", "user_id": BJORN, "status": "fired", "prompt": "secret"}]
    v_raw = byg_indbakke(BJORN, nu_ts=TID, kilder=_kilder(vaekninger=lambda _b: raw_wake))
    assert _all_ids(v_raw) == [] and v_raw.get("complete") is not True


def test_source_timeout_partial_not_empty(monkeypatch):
    a = _auth(CHAT1, "own-ok")
    _setup_env(monkeypatch, CHAT1, {(a.source_id, a.occurrence_id): a})

    def slow_jobs(_b: str) -> list[dict[str, Any]]:
        raise TimeoutError("jobs timeout")

    v_empty = byg_indbakke(BJORN, nu_ts=TID, kilder=_kilder(jobs=slow_jobs))
    assert v_empty.get("complete") is not True
    assert v_empty.get("completeness") in {"partial", "unknown"}

    v_part = byg_indbakke(
        BJORN, nu_ts=TID,
        kilder=_kilder(poster=lambda _b: [_post(CHAT1, "own-ok", a)], jobs=slow_jobs),
    )
    assert _all_ids(v_part) == ["own-ok"] and v_part.get("complete") is not True
    assert v_part.get("completeness") in {"partial", "unknown"}


def test_501_own_and_500_foreign_plus_1_own_counts(monkeypatch):
    auths501: dict[tuple[str, str], SourceAuthority] = {}
    rows501: list[dict[str, Any]] = []
    for i in range(501):
        a = _auth(CHAT1, f"own-{i:03d}")
        auths501[(a.source_id, a.occurrence_id)] = a
        rows501.append(_post(CHAT1, f"own-{i:03d}", a, kildetype="digest", kraever_handling=False, beskrivelse=f"d-{i}"))
    _setup_env(monkeypatch, CHAT1, auths501)
    v501 = byg_indbakke(BJORN, nu_ts=TID, kilder=_kilder(poster=lambda _b: rows501))
    assert len(v501["referater"]) == 8 and v501.get("referater_skjult") == 493
    assert v501.get("referater_blokerende_skjult", 0) == 0
    assert v501.get("completeness") == "complete"

    auths_mix: dict[tuple[str, str], SourceAuthority] = {}
    rows_mix: list[dict[str, Any]] = []
    for i in range(500):
        a = _auth(CHAT2, f"for-{i:03d}")
        auths_mix[(a.source_id, a.occurrence_id)] = a
        rows_mix.append(_post(CHAT2, f"for-{i:03d}", a, kildetype="digest", kraever_handling=False, beskrivelse=f"f-{i}"))
    own = _auth(CHAT1, "own-single")
    auths_mix[(own.source_id, own.occurrence_id)] = own
    rows_mix.append(_post(CHAT1, "own-single", own, kildetype="digest", kraever_handling=False, beskrivelse="only own"))
    _setup_env(monkeypatch, CHAT1, auths_mix)
    v_mix = byg_indbakke(BJORN, nu_ts=TID, kilder=_kilder(poster=lambda _b: rows_mix))
    assert _all_ids(v_mix) == ["own-single"] and not v_mix.get("referater_skjult")
    assert v_mix.get("completeness") == "complete"


def test_stable_id_and_future_notify_only_readable_expired_retained(monkeypatch):
    a_fut = _auth(CHAT1, "wake-stable-42", due_at="2099-01-01T00:00:00+00:00", wake_allowed=True)
    a_not = _auth(CHAT1, "wake-notify-1", wake_allowed=False)
    a_exp = _auth(CHAT1, "wake-expired-1", expires_at="2020-01-01T00:00:00+00:00", wake_allowed=True)
    _setup_env(monkeypatch, CHAT1, {(a.source_id, a.occurrence_id): a for a in (a_fut, a_not, a_exp)})
    rows = [
        _post(CHAT1, "wake-stable-42", a_fut, beskrivelse="mentions fake occ-999 wake-other"),
        _post(CHAT1, "wake-notify-1", a_not, beskrivelse="notify only item"),
        _post(CHAT1, "wake-expired-1", a_exp, beskrivelse="expired item",
              expires_at="2020-01-01T00:00:00+00:00", udloebet=True,
              kraever_handling=False, bloker=False),
    ]
    v = byg_indbakke(BJORN, nu_ts=TID, kilder=_kilder(poster=lambda _b: rows))
    by_id = {p["id"]: p for p in v["venter_paa_dig"]}
    assert set(by_id) == {"wake-stable-42", "wake-notify-1"}
    assert "wake-expired-1" in _all_ids(v)
    assert next(p for p in v["orientering"] if p["id"] == "wake-expired-1")["kraever_handling"] is False
    assert by_id["wake-stable-42"]["kilde_ider"] == ["wake-stable-42"]
