from __future__ import annotations

import json
import sqlite3
from typing import Any

from core.runtime import db_inbox
from core.services import inbox_binding, inbox_query, inbox_view, inbox_view_scope
from core.tools import inbox_tools


def _scope(owner: str = "bjorn", session: str = "s-1", ws: str = "ws-1") -> inbox_binding.InboxScope:
    return inbox_binding.InboxScope(owner, "chat", session, ws)


def _cov(complete: bool = True, *, unknown: tuple[str, ...] = ()) -> dict[str, inbox_view_scope.SourceCoverage]:
    out = {}
    for name in inbox_view_scope.SOURCE_NAMES:
        if name in unknown:
            out[name] = inbox_view_scope.SourceCoverage(
                source=name, status="unknown", complete=False, exhaustive=False,
                count_exact=False, authorized_count=0, known_total=None, reason="not_configured",
            )
        else:
            out[name] = inbox_view_scope.SourceCoverage(
                source=name, status="complete" if complete else "partial",
                complete=complete, exhaustive=complete, count_exact=complete,
                authorized_count=0, known_total=0, reason="ok" if complete else "source_cap_reached",
            )
    return out


def _make_item(
    item_id: str, *, source_kind: str = "self_wakeup", source_id: str | None = None,
    occurrence_id: str = "occ-1", rev: int = 1, title: str = "Same title",
    section: str = "venter_paa_dig", blocker: bool = True, status: str = "aaben",
    created_at: str = "2026-12-20T10:00:00+00:00",
) -> dict[str, Any]:
    sid = source_id or item_id
    return {
        "id": item_id, "kilde_id": sid, "kildetype": source_kind, "status": status,
        "beskrivelse": title, "ejer": "jarvis", "ejer_maerke": "[dig]",
        "kraever_handling": blocker, "bloker": blocker, "udloebet": False,
        "created_at": created_at, "alder_dage": 0, "linje": f"{item_id} {title[:40]}",
        "section": section, "source_kind": source_kind, "source_id": sid,
        "occurrence_id": occurrence_id, "authority_ref": f"ref:{sid}",
        "authority_revision": rev, "woke_this_turn": False,
    }


def test_expired_open_item_is_due_not_terminal():
    item = _make_item("expired", blocker=True)
    item["udloebet"] = True
    assert inbox_query._classify_attention(item) == "due"
    normalized = inbox_query._normalize_item(item)
    assert normalized["blocker"] is False and normalized["kraever_handling"] is False
    assert normalized["handlingskrav_registreret"] is True


def _snap(
    items: list[dict[str, Any]], *, scope: inbox_binding.InboxScope | None = None,
    nu_ts: float = 1_800_000_000.0, complete: bool = True, unknown: tuple[str, ...] = (),
    status: str = "ok", reason: str = "ok",
) -> inbox_view_scope.ScopedInboxSnapshot:
    sc = scope if status != "unknown" else scope
    cov = _cov(complete=complete and not unknown, unknown=unknown)
    comp = "unknown" if status == "unknown" else ("complete" if (complete and not unknown) else "partial")
    secs = {n: [] for n in inbox_view_scope.ALL_SECTION_NAMES}
    for it in items:
        secs[it["section"]].append(it)
    return inbox_view_scope.ScopedInboxSnapshot(
        status=status, reason=reason, bruger_id=sc.owner_id if sc else "",
        scope=sc, freshness_at=inbox_view_scope._freshness_iso(nu_ts), freshness_ts=nu_ts,
        completeness=comp, complete=comp == "complete", partial=comp == "partial",
        unknown=comp == "unknown", truncated=False, incomplete=comp != "complete",
        count_exact=comp == "complete", total=len(items) if comp == "complete" else None,
        known_total=len(items), remaining_count=0, unknown_category_count=0,
        has_unresolved=False, excluded_counts_unknown=comp != "complete",
        errors=(), missing_sources=unknown, coverage=cov,
        sections={k: tuple(v) for k, v in secs.items()}, items=tuple(items),
    )


def test_selector_validation_and_forbidden_scope_args():
    calls = []
    def stub(*a, **kw):
        calls.append((a, kw))
        return _snap([], scope=_scope())
    for bad in [
        {"view": "raw"}, {"kind": "bogus"}, {"attention": "soon"},
        {"limit": 0}, {"limit": 51}, {"limit": True}, {"limit": "10"},
        {"view": "detail"}, {"view": "overview", "id": "x"},
        {"view": "overview", "cursor": "abc"}, {"view": "detail", "id": "x", "cursor": "abc"},
        {"owner_id": "other"}, {"session_id": "s-2"}, {"workspace": "ws-2"},
    ]:
        res = inbox_query.query_inbox("bjorn", bad, collector=stub)
        assert res["status"] == "error"
        assert res["error_code"] in {"invalid_selector", "forbidden_selector", "invalid_cursor"}
    assert calls == []


def test_counts_before_limit_and_over_6_blockers_reachable():
    items = [_make_item(f"blk-{i:02d}", blocker=True) for i in range(10)] + [
        _make_item(f"up-{i}", section="paa_vej", blocker=False, status="pending") for i in range(5)
    ]
    stub = lambda *a, **kw: _snap(items, scope=_scope())
    ov = inbox_query.query_inbox("bjorn", {"view": "overview", "limit": 3}, collector=stub)
    assert ov["status"] == "ok"
    assert len(ov["highlights"]) == 3
    assert ov["counts"]["total"] == 15
    assert ov["counts"]["blockers"] == 10
    seen: list[str] = []
    cur = None
    while True:
        args = {"view": "items", "attention": "blocked", "limit": 4}
        if cur:
            args["cursor"] = cur
        page = inbox_query.query_inbox("bjorn", args, collector=stub)
        assert page["counts"]["matched_total"] == 10
        seen.extend(it["id"] for it in page["items"])
        cur = page["next_cursor"]
        if not cur:
            break
    assert len(seen) == 10 and len(set(seen)) == 10


def test_501_own_items_all_recoverable_and_clock_stable():
    items = [
        _make_item(f"w-{i:04d}", title="Identical title", created_at=f"2026-12-20T10:{i//60:02d}:{i%60:02d}+00:00")
        for i in range(501)
    ]
    clock = [1_800_000_000.0]
    def stub(*a, **kw):
        clock[0] += 3600.0
        return _snap(items, scope=_scope(), nu_ts=clock[0])
    seen: list[str] = []
    cur = None
    pages = 0
    while True:
        args = {"view": "items", "limit": 50}
        if cur:
            args["cursor"] = cur
        res = inbox_query.query_inbox("bjorn", args, collector=stub)
        assert res["status"] == "ok" and res["counts"]["total"] == 501
        seen.extend(it["id"] for it in res["items"])
        pages += 1
        cur = res["next_cursor"]
        if not cur:
            break
    assert pages == 11 and len(seen) == 501 and len(set(seen)) == 501


def test_changed_snapshot_and_foreign_cursor():
    items = [_make_item(f"w-{i}", rev=1) for i in range(5)]
    cur_items = list(items)
    sc = _scope("bjorn", "s-1", "ws-1")
    p1 = inbox_query.query_inbox("bjorn", {"view": "items", "limit": 2}, collector=lambda *a, **kw: _snap(cur_items, scope=sc))
    cursor = p1["next_cursor"]
    assert cursor
    cur_items[0] = _make_item("w-0", rev=2)
    changed = inbox_query.query_inbox("bjorn", {"view": "items", "limit": 2, "cursor": cursor}, collector=lambda *a, **kw: _snap(cur_items, scope=sc))
    assert changed["status"] == "error" and changed["error_code"] == "refresh_required" and changed["refresh_required"] is True
    foreign_sc = _scope("other", "s-9", "ws-9")
    foreign = inbox_query.query_inbox("other", {"view": "items", "limit": 2, "cursor": cursor}, collector=lambda *a, **kw: _snap(items, scope=foreign_sc))
    assert foreign["status"] == "error" and foreign["error_code"] == "invalid_cursor"
    assert "bjorn" not in foreign["error"] and "s-1" not in foreign["error"] and p1["snapshot_id"] not in foreign["error"]


def test_ambiguous_detail_id_conflict_and_namespaced_lookup():
    items = [
        _make_item("42", source_kind="reminder", source_id="42", occurrence_id="occ-1"),
        _make_item("42", source_kind="routine", source_id="42", occurrence_id="occ-1"),
    ]
    stub = lambda *a, **kw: _snap(items, scope=_scope())
    conflict = inbox_query.query_inbox("bjorn", {"view": "detail", "id": "42"}, collector=stub)
    assert conflict["status"] == "error" and conflict["error_code"] == "ambiguous_id" and len(conflict["candidates"]) == 2
    resolved = inbox_query.query_inbox("bjorn", {"view": "detail", "id": "reminder:42:occ-1"}, collector=stub)
    assert resolved["status"] == "ok" and resolved["item"]["source_kind"] == "reminder"


def test_unknown_and_partial_never_report_empty_and_summary_bounded():
    unk = inbox_query.query_inbox("bjorn", {}, collector=lambda *a, **kw: _snap([], scope=None, status="unknown", reason="missing_scope"))
    assert unk["status"] == "unknown" and "tom" not in unk["tekst"].lower()
    partial = inbox_query.query_inbox("bjorn", {}, collector=lambda *a, **kw: _snap([], scope=_scope(), unknown=("planlagte", "gentagende")))
    assert partial["completeness"] == "partial" and partial["counts"]["total"] is None and "tom" not in partial["tekst"].lower()
    big = [_make_item(f"id-{i:02d}", title="X" * 400) for i in range(50)]
    big_stub = lambda *a, **kw: _snap(big, scope=_scope())
    for args in ({}, {"view": "items", "limit": 50}, {"view": "detail", "id": "id-00"}):
        res = inbox_query.query_inbox("bjorn", args, collector=big_stub)
        assert len(res["tekst"]) <= 3500


def test_500_foreign_plus_1_own_public_m1_read_boundary(monkeypatch, tmp_path):
    own_sc = _scope("bjorn", "s-own", "ws-own")
    for_sc = _scope("foreign", "s-for", "ws-for")
    own_auth = inbox_binding.SourceAuthority(own_sc, "self_wakeup", "wake-own", "occ-own", "ref:own", 1)
    for_auth = inbox_binding.SourceAuthority(for_sc, "self_wakeup", "wake-for", "occ-for", "ref:for", 1)

    db_path = tmp_path / "inbox.sqlite"
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE inbox_items (id TEXT, bruger_id TEXT, status TEXT, session_id TEXT, payload TEXT)")
    for i in range(500):
        f_auth = inbox_binding.SourceAuthority(for_sc, "self_wakeup", f"wf-{i}", f"of-{i}", f"ref:f-{i}", 1)
        row = {"id": f"wf-{i}", "bruger_id": "bjorn" if i < 10 else "foreign", "session_id": "s-own" if i < 10 else "s-for",
               "status": "aaben", "kildetype": "wakeup", "kilde_id": f"wf-{i}", "beskrivelse": f"SECRET-{i}",
               "verificeret_ejer": "jarvis", "kraever_handling": True, "binding": inbox_binding.authority_dict(f_auth)}
        conn.execute("INSERT INTO inbox_items VALUES (?,?,?,?,?)", (row["id"], row["bruger_id"], "aaben", row["session_id"], json.dumps(row)))
    own_row = {"id": "wake-own", "bruger_id": "bjorn", "session_id": "s-own", "status": "aaben",
               "kildetype": "wakeup", "kilde_id": "wake-own", "beskrivelse": "Own task",
               "verificeret_ejer": "jarvis", "kraever_handling": True, "binding": inbox_binding.authority_dict(own_auth)}
    conn.execute("INSERT INTO inbox_items VALUES (?,?,?,?,?)", ("wake-own", "bjorn", "aaben", "s-own", json.dumps(own_row)))
    conn.commit()
    conn.close()

    def _connect():
        c = sqlite3.connect(db_path)
        c.row_factory = sqlite3.Row
        return c

    monkeypatch.setattr(db_inbox, "connect", _connect)
    monkeypatch.setattr(db_inbox, "_ensure_skema", lambda _c: None)
    monkeypatch.setattr(db_inbox, "_post_fra_raekke", lambda r: json.loads(r["payload"]))
    monkeypatch.setattr(inbox_binding, "current_inbox_scope", lambda: own_sc)
    monkeypatch.setattr(inbox_binding, "_validate_scope", lambda s: s in {own_sc, for_sc})
    monkeypatch.setattr(inbox_binding, "canonical_owner", lambda v: str(v or "").strip())
    monkeypatch.setitem(
        inbox_binding._resolvers, "self_wakeup",
        lambda sid, oid: own_auth if (sid, oid) == ("wake-own", "occ-own") else (
            inbox_binding.SourceAuthority(for_sc, "self_wakeup", sid, oid, f"ref:{sid}", 1) if sid.startswith("wf-") else None
        ),
    )
    monkeypatch.setattr(inbox_tools, "_bruger", lambda: "bjorn")
    empty = lambda _b: []
    kilder = inbox_view.Kilder(side_opgaver=empty, vaekninger=empty, jobs=empty, godkendelser=empty)
    view = inbox_view.byg_indbakke("bjorn", nu_ts=1_800_000_000.0, kilder=kilder)
    assert view["completeness"] == "partial" and set(view["missing_sources"]) == {"gentagende"}
    assert view["known_total"] == 1 and view["total"] is None
    assert [p["id"] for p in view["venter_paa_dig"]] == ["wake-own"]
    q = inbox_query.query_inbox("bjorn", {"view": "items", "limit": 20}, nu_ts=1_800_000_000.0, kilder=kilder)
    assert q["counts"]["known_total"] == 1 and [it["id"] for it in q["items"]] == ["wake-own"]
    assert "SECRET-" not in json.dumps(q)
    tool_res = inbox_tools._exec_inbox({"view": "overview"})
    assert tool_res["status"] == "ok" and tool_res["counts"]["known_total"] >= 1
    assert "SECRET-" not in json.dumps(tool_res)
