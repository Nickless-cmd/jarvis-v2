"""Bounded M4 native inbox read query layer (overview, items, detail).

Read-only: delegates collection to `inbox_view_scope.collect_scoped_inbox`,
never writes/acks/consumes, never trusts cursors to grant access, and never
accepts arbitrary owner/session/workspace selectors.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
from collections.abc import Callable
from typing import Any, Final

from core.services.inbox_view_format import _kort
from core.services.inbox_view_scope import (  # noqa: F401
    SOURCE_NAMES,
    ScopedInboxSnapshot,
    collect_scoped_inbox,
)

VALID_VIEWS: Final[tuple[str, ...]] = ("overview", "items", "detail")
VALID_KINDS: Final[tuple[str, ...]] = (
    "all", "routine", "wakeup", "reminder", "nexus", "side_task",
    "agent_result", "system_notice", "proactive_attention", "midway", "initiative",
)
VALID_ATTENTION: Final[tuple[str, ...]] = (
    "all", "due", "upcoming", "active", "waiting", "blocked", "terminal",
)
ALLOWED_ARGS: Final[frozenset[str]] = frozenset(
    {"view", "kind", "attention", "id", "limit", "cursor"}
)
FORBIDDEN_SCOPE_ARGS: Final[frozenset[str]] = frozenset({
    "owner", "owner_id", "user", "user_id", "bruger", "bruger_id",
    "session", "session_id", "workspace", "workspace_kind", "workspace_root",
    "domain", "scope",
})
MIN_LIMIT: Final[int] = 1
MAX_LIMIT: Final[int] = 50
DEFAULT_LIMIT: Final[int] = 20
OVERVIEW_PREVIEW_LIMIT: Final[int] = 6
MAX_SUMMARY_CHARS: Final[int] = 3500
_MAX_CURSOR_LEN: Final[int] = 1024

_SOURCE_KIND_MAP: Final[dict[str, str]] = {
    "routine": "routine", "self_wakeup": "wakeup", "reminder": "reminder",
    "nexus": "nexus", "side_task": "side_task", "agent_result": "agent_result",
    "task_continuation": "midway", "proactive_transfer": "proactive_attention",
    "system_job": "system_notice",
}
_KILDETYPE_MAP: Final[dict[str, str]] = {
    "routine": "routine", "recurring": "routine", "wakeup": "wakeup",
    "self_wakeup": "wakeup", "vaekning": "wakeup", "reminder": "reminder",
    "scheduled": "reminder", "nexus": "nexus", "side_task": "side_task",
    "agent_result": "agent_result", "agent": "agent_result",
    "proactive_attention": "proactive_attention",
    "proactive_transfer": "proactive_attention",
    "background_attention": "proactive_attention",
    "midway": "midway", "task_continuation": "midway",
    "initiative": "initiative", "decision": "initiative",
    "digest": "initiative", "autonomt_run": "initiative",
    "genstart": "system_notice", "run_closure": "system_notice",
    "job": "system_notice", "approval": "system_notice",
    "system_job": "system_notice", "system_notice": "system_notice",
}
_ATTENTION_ORDER: Final[dict[str, int]] = {
    "blocked": 0, "due": 1, "active": 2, "waiting": 3, "upcoming": 4, "terminal": 5,
}
_TERMINAL_STATUSES: Final[frozenset[str]] = frozenset({
    "done", "drop", "udloebet", "afsluttet_af_kilde",
    "consumed", "cancelled", "completed", "closed",
})


def _bound_text(text: str, limit: int = MAX_SUMMARY_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 3)].rstrip() + "..."


def _err(code: str, message: str, **extra: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "status": "error", "error_code": code, "error": message,
        "tekst": _bound_text(f"Indbakke-fejl ({code}): {message}"),
    }
    out.update(extra)
    return out


def _validate_selectors(arguments: dict[str, Any] | None) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if arguments is None:
        args: dict[str, Any] = {}
    elif isinstance(arguments, dict):
        args = arguments
    else:
        return None, _err("invalid_selector", "arguments must be an object")

    extra = sorted(set(args.keys()) - ALLOWED_ARGS)
    if extra:
        code = "forbidden_selector" if any(k in FORBIDDEN_SCOPE_ARGS for k in extra) else "invalid_selector"
        return None, _err(code, f"unsupported selector(s): {', '.join(extra)}")

    view = args.get("view", "overview")
    if not isinstance(view, str) or view not in VALID_VIEWS:
        return None, _err("invalid_selector", f"invalid view: {view!r}")

    kind = args.get("kind", "all")
    if not isinstance(kind, str) or kind not in VALID_KINDS:
        return None, _err("invalid_selector", f"invalid kind: {kind!r}")

    attention = args.get("attention", "all")
    if not isinstance(attention, str) or attention not in VALID_ATTENTION:
        return None, _err("invalid_selector", f"invalid attention: {attention!r}")

    raw_limit = args.get("limit", DEFAULT_LIMIT)
    if isinstance(raw_limit, bool) or not isinstance(raw_limit, int) or not (MIN_LIMIT <= raw_limit <= MAX_LIMIT):
        return None, _err("invalid_selector", f"limit must be an integer between {MIN_LIMIT} and {MAX_LIMIT}")

    raw_id = args.get("id")
    item_id = ""
    if raw_id is not None:
        if not isinstance(raw_id, str) or not raw_id.strip():
            return None, _err("invalid_selector", "id must be a non-empty string")
        item_id = raw_id.strip()
    if view == "detail" and not item_id:
        return None, _err("invalid_selector", "id is required when view='detail'")
    if view != "detail" and item_id:
        return None, _err("invalid_selector", "id is only valid when view='detail'")

    raw_cursor = args.get("cursor")
    cursor = ""
    if raw_cursor is not None:
        if not isinstance(raw_cursor, str) or not raw_cursor.strip():
            return None, _err("invalid_cursor", "cursor must be a non-empty string")
        if view != "items":
            return None, _err("invalid_selector", "cursor is only valid when view='items'")
        cursor = raw_cursor.strip()

    return {"view": view, "kind": kind, "attention": attention, "id": item_id, "limit": raw_limit, "cursor": cursor}, None


def _classify_kind(raw: dict[str, Any]) -> str:
    kt = str(raw.get("kildetype") or "").strip().lower()
    if kt in {"initiative", "decision", "digest", "autonomt_run"}:
        return "initiative"
    if kt in {"proactive_attention", "background_attention"}:
        return "proactive_attention"
    if kt == "midway":
        return "midway"
    sk = str(raw.get("source_kind") or "").strip().lower()
    if sk in _SOURCE_KIND_MAP:
        return _SOURCE_KIND_MAP[sk]
    return _KILDETYPE_MAP.get(kt, "system_notice")


def _classify_attention(raw: dict[str, Any]) -> str:
    st = str(raw.get("status") or "").strip().lower()
    sec = str(raw.get("section") or "").strip().lower()
    if st in _TERMINAL_STATUSES:
        return "terminal"
    if raw.get("source_kind") == "routine" and str(raw.get("occurrence_id", "")).startswith("definition:"):
        if st == "paused":
            return "waiting"
        if st == "stopped":
            return "terminal"
        return "upcoming"
    if (not bool(raw.get("udloebet")) and
            (bool(raw.get("bloker")) or bool(raw.get("kraever_handling")))) or st in {"blokeret", "blocked"}:
        return "blocked"
    if sec == "i_gang" or st in {"koerer", "i gang", "running", "starter", "activated"}:
        return "active"
    if sec in {"paa_vej", "planlagte"} or st in {"pending", "planlagt", "gentagende", "scheduled", "recurring"}:
        return "upcoming"
    if sec == "venter_paa_bjorn" or st in {"venter", "kø", "queued", "pauset", "paused", "waiting", "pending_approval"}:
        return "waiting"
    return "due"


def _namespaced_id(raw: dict[str, Any]) -> str:
    sk = str(raw.get("source_kind") or "").strip()
    sid = str(raw.get("source_id") or raw.get("kilde_id") or "").strip()
    oid = str(raw.get("occurrence_id") or "").strip()
    if sk and sid and oid:
        return f"{sk}:{sid}:{oid}"
    if sk and sid:
        return f"{sk}:{sid}"
    return str(raw.get("id") or sid)


def _normalize_item(raw: dict[str, Any]) -> dict[str, Any]:
    kind = _classify_kind(raw)
    attention = _classify_attention(raw)
    gate_expired = (bool(raw.get("udloebet")) or bool(raw.get("gate_frigivet_at"))) and str(raw.get("status") or "") == "aaben"
    sk = str(raw.get("source_kind") or "").strip()
    sid = str(raw.get("source_id") or raw.get("kilde_id") or "").strip()
    oid = str(raw.get("occurrence_id") or "").strip()
    aid = str(raw.get("id") or sid).strip()
    return {
        "id": aid,
        "kilde_id": str(raw.get("kilde_id") or sid).strip(),
        "namespaced_id": _namespaced_id(raw),
        "kind": kind,
        "attention": attention,
        "section": str(raw.get("section") or ""),
        "status": str(raw.get("status") or ""),
        "blocker": not gate_expired and (attention == "blocked" or bool(raw.get("kraever_handling")) or bool(raw.get("bloker"))),
        "kraever_handling": not gate_expired and bool(raw.get("kraever_handling")),
        "handlingskrav_registreret": bool(raw.get("handlingskrav_registreret", raw.get("kraever_handling"))),
        "gate_frigivet_at": str(raw.get("gate_frigivet_at") or ""),
        "bloker": not gate_expired and bool(raw.get("bloker")),
        "udloebet": bool(raw.get("udloebet")),
        "beskrivelse": str(raw.get("beskrivelse") or ""),
        "udfald": str(raw.get("udfald") or ""),
        "ejer": str(raw.get("ejer") or ""),
        "ejer_maerke": str(raw.get("ejer_maerke") or ""),
        "importance": str(raw.get("importance") or "normal"),
        "created_at": str(raw.get("created_at") or ""),
        "alder_dage": raw.get("alder_dage"),
        "output_sti": str(raw.get("output_sti") or ""),
        "har_artefakt": bool(raw.get("har_artefakt")),
        "woke_this_turn": bool(raw.get("woke_this_turn")),
        "source_kind": sk,
        "source_id": sid,
        "occurrence_id": oid,
        "authority_ref": str(raw.get("authority_ref") or ""),
        "authority_revision": int(raw.get("authority_revision") or 0),
        "home": raw.get("home"),
        "action": str(raw.get("action") or ""),
        "next_occurrence": raw.get("next_occurrence", "unknown"),
        "line": str(raw.get("linje") or aid),
    }


def _sort_key(it: dict[str, Any]) -> tuple[Any, ...]:
    ca = it["created_at"]
    return (
        0 if it["blocker"] else 1,
        _ATTENTION_ORDER.get(it["attention"], 9),
        0 if ca else 1,
        ca,
        it["namespaced_id"],
        it["id"],
    )


def _scope_hash(snapshot: ScopedInboxSnapshot) -> str:
    sc = snapshot.scope
    if sc is None:
        return ""
    raw = json.dumps(
        [sc.owner_id, sc.domain, sc.session_id, sc.workspace, sc.workspace_kind, sc.workspace_root],
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _compute_snapshot_id(snapshot: ScopedInboxSnapshot, items: list[dict[str, Any]], sc_hash: str) -> str:
    """Clock-independent fingerprint invalidated by scope, binding, revision, item, or coverage changes."""
    item_fp = sorted(
        [
            it["namespaced_id"], it["id"], it["source_kind"], it["source_id"],
            it["occurrence_id"], it["authority_ref"], it["authority_revision"],
            it["status"], it["section"], it["kind"], it["attention"],
            it["kraever_handling"], it["bloker"], it["udloebet"],
            it["ejer"], it["created_at"], it["beskrivelse"], it["udfald"],
            it["importance"], it["woke_this_turn"],
        ]
        for it in items
    )
    cov_fp = [
        [
            n, c.status, c.complete, c.exhaustive, c.count_exact,
            c.authorized_count, c.known_total, c.remaining,
            c.has_unresolved, c.capped, c.reason,
        ]
        for n in sorted(snapshot.coverage.keys())
        for c in (snapshot.coverage[n],)
    ]
    payload = json.dumps({"sc": sc_hash, "items": item_fp, "cov": cov_fp}, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:32]


def _encode_cursor(sc_hash: str, kind: str, attention: str, snapshot_id: str, offset: int) -> str:
    body = json.dumps(
        {"v": 1, "sc": sc_hash[:24], "k": kind, "a": attention, "sn": snapshot_id, "o": offset},
        sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")
    return base64.urlsafe_b64encode(body).decode("ascii").rstrip("=")


def _decode_and_verify_cursor(
    cursor: str, *, sc_hash: str, kind: str, attention: str, snapshot_id: str, total_filtered: int
) -> tuple[int | None, dict[str, Any] | None]:
    if len(cursor) > _MAX_CURSOR_LEN:
        return None, _err("invalid_cursor", "invalid or incompatible cursor")
    try:
        pad = "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode((cursor + pad).encode("ascii")).decode("utf-8"))
    except Exception:  # ugyldig/ukendt cursor af enhver slags (base64/json/utf-8) → afvises som invalid_cursor
        return None, _err("invalid_cursor", "invalid or incompatible cursor")
    if not isinstance(data, dict) or set(data.keys()) != {"v", "sc", "k", "a", "sn", "o"}:
        return None, _err("invalid_cursor", "invalid or incompatible cursor")
    if data["v"] != 1 or not all(isinstance(data[k], str) and data[k] for k in ("sc", "k", "a", "sn")):
        return None, _err("invalid_cursor", "invalid or incompatible cursor")
    if type(data["o"]) is not int or data["o"] < 0:
        return None, _err("invalid_cursor", "invalid or incompatible cursor")
    if not hmac.compare_digest(data["sc"], sc_hash[:24]):
        return None, _err("invalid_cursor", "invalid or incompatible cursor")
    if data["k"] != kind or data["a"] != attention:
        return None, _err("invalid_cursor", "cursor does not match active filters")
    if not hmac.compare_digest(data["sn"], snapshot_id):
        return None, _err("refresh_required", "inbox state changed; requery without cursor", refresh_required=True)
    if data["o"] > 0 and data["o"] >= total_filtered:
        return None, _err("invalid_cursor", "invalid or incompatible cursor")
    return data["o"], None


def _compact_item(it: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": it["id"], "namespaced_id": it["namespaced_id"],
        "kind": it["kind"], "attention": it["attention"],
        "section": it["section"], "status": it["status"],
        "blocker": it["blocker"], "title": _kort(it["beskrivelse"], 120),
        "source_kind": it["source_kind"], "source_id": it["source_id"],
        "occurrence_id": it["occurrence_id"], "authority_revision": it["authority_revision"],
        "line": it["line"],
    }


def _detail_item(it: dict[str, Any]) -> dict[str, Any]:
    out = _compact_item(it)
    out.update({
        "title": _kort(it["beskrivelse"], 500), "ejer": it["ejer"],
        "ejer_maerke": it["ejer_maerke"], "udfald": it["udfald"],
        "importance": it["importance"], "created_at": it["created_at"],
        "alder_dage": it["alder_dage"], "output_sti": it["output_sti"],
        "har_artefakt": it["har_artefakt"], "woke_this_turn": it["woke_this_turn"],
        "authority_ref": it["authority_ref"],
    })
    if it["source_kind"] == "routine" and it["occurrence_id"].startswith("definition:"):
        out.update(home=it["home"], action=it["action"], next_occurrence=it["next_occurrence"])
    return out


def _coverage_summary(snapshot: ScopedInboxSnapshot) -> dict[str, dict[str, Any]]:
    return {
        n: {
            "status": c.status, "complete": c.complete, "count_exact": c.count_exact,
            "authorized_count": c.authorized_count, "known_total": c.known_total,
            "remaining": c.remaining, "reason": c.reason,
        }
        for n, c in snapshot.coverage.items()
    }


def _resolve_detail(items: list[dict[str, Any]], query_id: str) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    exact_ns = [it for it in items if it["namespaced_id"] == query_id]
    if len(exact_ns) == 1:
        return exact_ns[0], []
    if len(exact_ns) > 1:
        return None, exact_ns
    ns_src = [it for it in items if it["source_kind"] and it["source_id"] and f"{it['source_kind']}:{it['source_id']}" == query_id]
    if len(ns_src) == 1:
        return ns_src[0], []
    if len(ns_src) > 1:
        return None, ns_src
    bare = [it for it in items if query_id in {it["id"], it["source_id"], it["kilde_id"]}]
    if len(bare) == 1:
        return bare[0], []
    return None, bare


def _coverage_line(snapshot: ScopedInboxSnapshot) -> str:
    non_complete = [
        f"{n}:{c.status}({c.reason})" for n, c in snapshot.coverage.items() if not c.complete
    ]
    if not non_complete:
        return "Kilder: alle komplette"
    return "Kilder ufuldstaendige: " + ", ".join(non_complete)


def _format_overview_text(snapshot: ScopedInboxSnapshot, counts: dict[str, Any], preview: list[dict[str, Any]], has_more: bool, sel: dict[str, Any]) -> str:
    lines = [
        f"Indbakke (overview · {snapshot.completeness} · {snapshot.freshness_at})",
        (
            f"Poster: {counts['matched_known']} (eksakt)" if counts["matched_total"] is not None
            else f"Kendte poster: {counts['matched_known']}+ (ufuldstaendig)"
        ) + f" · Blokerende: {counts['matched_blockers']}",
        _coverage_line(snapshot),
    ]
    if counts["by_attention"]:
        att = ", ".join(f"{k}={v}" for k, v in counts["by_attention"].items())
        lines.append(f"Status: {att}")
    if counts["by_kind"]:
        knd = ", ".join(f"{k}={v}" for k, v in counts["by_kind"].items())
        lines.append(f"Typer: {knd}")
    if preview:
        lines.append("Hoejdepunkter:")
        for it in preview:
            lines.append(f"  [{it['attention']}/{it['kind']}] {it['line']} ({it['namespaced_id']})")
        if has_more:
            lines.append(f"  +{counts['matched_known'] - len(preview)} flere — brug view='items'")
    elif snapshot.complete and sel["kind"] == "all" and sel["attention"] == "all":
        return _bound_text("Indbakken er tom.")
    elif snapshot.complete:
        lines.append("Ingen poster matcher filteret.")
    else:
        lines.append("Ingen kendte poster; status kan ikke afgoeres med den ufuldstaendige kildedaekning.")
    return _bound_text("\n".join(lines))


def _format_items_text(snapshot: ScopedInboxSnapshot, counts: dict[str, Any], page: list[dict[str, Any]], offset: int, has_more: bool) -> str:
    lines = [
        f"Indbakke (items {offset + 1 if page else 0}-{offset + len(page)}/{counts['matched_known']} · {snapshot.completeness} · {snapshot.freshness_at})",
        _coverage_line(snapshot),
    ]
    for it in page:
        lines.append(f"  [{it['attention']}/{it['kind']}] {it['line']} ({it['namespaced_id']})")
    if not page:
        lines.append("Ingen poster matcher filteret." if snapshot.complete else "Ingen kendte poster paa denne side (ufuldstaendig daekning).")
    if has_more:
        lines.append("Flere sider tilgaengelige via next_cursor.")
    return _bound_text("\n".join(lines))


def _format_detail_text(snapshot: ScopedInboxSnapshot, item: dict[str, Any]) -> str:
    lines = [
        f"Post {item['id']} ({item['namespaced_id']})",
        f"Type: {item['kind']} · Status: {item['status']} ({item['attention']}) · Blokerende: {'ja' if item['blocker'] else 'nej'}",
        f"Kilde: {item['source_kind']}:{item['source_id']}:{item['occurrence_id']} rev={item['authority_revision']}",
        f"Titel: {item['title']}",
        _coverage_line(snapshot),
    ]
    if item.get("output_sti"):
        lines.append(f"Artefakt: {item['output_sti']}")
    return _bound_text("\n".join(lines))


def query_inbox(
    bruger_id: str,
    arguments: dict[str, Any] | None = None,
    *,
    nu_ts: float | None = None,
    kilder: Any = None,
    collector: Callable[..., ScopedInboxSnapshot] | None = None,
) -> dict[str, Any]:
    """Execute a bounded native inbox read query over the canonical scoped snapshot."""
    sel, val_err = _validate_selectors(arguments)
    if val_err is not None or sel is None:
        return val_err or _err("invalid_selector", "invalid selectors")

    collect = collector or collect_scoped_inbox
    snapshot = collect(bruger_id, nu_ts=nu_ts, kilder=kilder)
    if snapshot.status == "unknown" or snapshot.scope is None:
        reason = snapshot.reason or "unknown"
        return {
            "status": "unknown", "reason": reason, "error": reason,
            "view": sel["view"], "freshness_at": snapshot.freshness_at,
            "completeness": "unknown", "complete": False, "partial": False,
            "unknown": True, "incomplete": True, "count_exact": False,
            "total": None, "known_total": 0, "antal_venter_paa_dig": 0,
            "missing_sources": list(snapshot.missing_sources),
            "source_coverage": _coverage_summary(snapshot),
            "tekst": _bound_text(f"Indbakke-status: ukendt ({reason}). {_coverage_line(snapshot)}"),
        }

    all_items = sorted((_normalize_item(raw) for raw in snapshot.items), key=_sort_key)
    sc_hash = _scope_hash(snapshot)
    snapshot_id = _compute_snapshot_id(snapshot, all_items, sc_hash)
    venter_count = len(snapshot.sections.get("venter_paa_dig") or ())
    exact_filtered = snapshot.count_exact and not snapshot.truncated and snapshot.remaining_count == 0

    if sel["view"] == "detail":
        matched, conflicts = _resolve_detail(all_items, sel["id"])
        if len(conflicts) > 1:
            cands = [
                {"id": c["id"], "namespaced_id": c["namespaced_id"], "kind": c["kind"], "source_kind": c["source_kind"]}
                for c in conflicts[:10]
            ]
            return _err(
                "ambiguous_id",
                f"ambiguous id {sel['id']!r}; use exact namespaced_id",
                conflict=True, id=sel["id"], candidates=cands,
            )
        if matched is None:
            return _err(
                "not_found",
                f"item not found: {sel['id']}" if snapshot.complete else f"item not found in known scope ({snapshot.completeness})",
                id=sel["id"], completeness=snapshot.completeness,
                missing_sources=list(snapshot.missing_sources),
            )
        detail = _detail_item(matched)
        return {
            "status": "ok", "view": "detail", "id": sel["id"],
            "freshness_at": snapshot.freshness_at, "snapshot_id": snapshot_id,
            "completeness": snapshot.completeness, "complete": snapshot.complete,
            "partial": snapshot.partial, "unknown": snapshot.unknown,
            "incomplete": snapshot.incomplete, "count_exact": snapshot.count_exact,
            "missing_sources": list(snapshot.missing_sources),
            "source_coverage": _coverage_summary(snapshot),
            "item": detail, "antal_venter_paa_dig": venter_count,
            "tekst": _format_detail_text(snapshot, detail),
        }

    filtered = [
        it for it in all_items
        if (sel["kind"] == "all" or it["kind"] == sel["kind"])
        and (sel["attention"] == "all" or it["attention"] == sel["attention"])
    ]
    by_kind: dict[str, int] = {}
    by_attention: dict[str, int] = {}
    for it in filtered:
        by_kind[it["kind"]] = by_kind.get(it["kind"], 0) + 1
        by_attention[it["attention"]] = by_attention.get(it["attention"], 0) + 1

    counts = {
        "total": snapshot.total,
        "known_total": snapshot.known_total,
        "matched_total": len(filtered) if exact_filtered else None,
        "matched_known": len(filtered),
        "blockers": sum(1 for it in all_items if it["blocker"]),
        "matched_blockers": sum(1 for it in filtered if it["blocker"]),
        "by_kind": by_kind,
        "by_attention": by_attention,
        "remaining_unloaded": snapshot.remaining_count,
    }
    base: dict[str, Any] = {
        "status": "ok", "view": sel["view"],
        "filter": {"kind": sel["kind"], "attention": sel["attention"]},
        "freshness_at": snapshot.freshness_at, "snapshot_id": snapshot_id,
        "completeness": snapshot.completeness, "complete": snapshot.complete,
        "partial": snapshot.partial, "unknown": snapshot.unknown,
        "incomplete": snapshot.incomplete, "count_exact": snapshot.count_exact,
        "counts": counts, "antal_venter_paa_dig": venter_count,
        "missing_sources": list(snapshot.missing_sources),
        "source_coverage": _coverage_summary(snapshot),
    }

    if sel["view"] == "overview":
        preview_n = min(sel["limit"], OVERVIEW_PREVIEW_LIMIT)
        preview = filtered[:preview_n]
        has_more = len(filtered) > len(preview)
        base.update({
            "highlights": [_compact_item(it) for it in preview],
            "has_more": has_more,
            "tekst": _format_overview_text(snapshot, counts, preview, has_more, sel),
        })
        return base

    offset = 0
    if sel["cursor"]:
        offset, cur_err = _decode_and_verify_cursor(
            sel["cursor"], sc_hash=sc_hash, kind=sel["kind"],
            attention=sel["attention"], snapshot_id=snapshot_id, total_filtered=len(filtered),
        )
        if cur_err is not None or offset is None:
            return cur_err or _err("invalid_cursor", "invalid or incompatible cursor")

    page = filtered[offset : offset + sel["limit"]]
    next_offset = offset + len(page)
    has_more = next_offset < len(filtered)
    next_cursor = _encode_cursor(sc_hash, sel["kind"], sel["attention"], snapshot_id, next_offset) if has_more else None
    base.update({
        "limit": sel["limit"], "offset": offset,
        "items": [_compact_item(it) for it in page],
        "has_more": has_more, "next_cursor": next_cursor,
        "tekst": _format_items_text(snapshot, counts, page, offset, has_more),
    })
    return base


__all__ = [
    "DEFAULT_LIMIT", "MAX_LIMIT", "MAX_SUMMARY_CHARS", "MIN_LIMIT",
    "VALID_ATTENTION", "VALID_KINDS", "VALID_VIEWS", "query_inbox",
]
