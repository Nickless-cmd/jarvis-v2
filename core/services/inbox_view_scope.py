"""Scope-before-count read boundary for the unified inbox view (M4).

Read-only module: never mutates inbox items, wakeups, jobs, approvals, or
sessions. Enforces M1 `current_inbox_scope()` + `validate_scope()` + canonical
owner match before any source read, and filters every source through fresh M1
authority (`decision_for_item` / `evaluate_authority` with `action='read'`)
matching the exact captured `InboxScope` before ordering, dedupe, section
limits, or counting.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Final

from core.runtime import db_inbox
from core.services import inbox_binding, inbox_timing

logger = logging.getLogger(__name__)

SOURCE_NAMES: Final[tuple[str, ...]] = (
    "poster",
    "side_opgaver",
    "vaekninger",
    "jobs",
    "godkendelser",
    "planlagte",
    "gentagende",
    "agent_results",
)

PRIMARY_SECTION_NAMES: Final[tuple[str, ...]] = (
    "sideopgaver",
    "venter_paa_dig",
    "i_gang",
    "paa_vej",
    "planlagte",
    "beslutninger",
    "genstarter",
    "referater",
    "orientering",
    "venter_paa_bjorn",
)

ALL_SECTION_NAMES: Final[tuple[str, ...]] = ("vakte",) + PRIMARY_SECTION_NAMES

_SCOPED_ITEMS_LIMIT: Final[int] = 500
_VAEKNING_CAP: Final[int] = 200
_GODKENDELSE_CAP: Final[int] = 50

_TERMINALE_VAEKNING_STATUSSER: Final[frozenset[str]] = frozenset(
    {"consumed", "cancelled"}
)

#: Authority rejection reasons where we cannot prove the item is outside our
#: active scope (resolver down/missing, unbound raw row, stale snapshot, etc.).
#: These items are omitted AND coverage is marked incomplete (never exact zero).
_UNRESOLVED_REASONS: Final[frozenset[str]] = frozenset(
    {
        "authority_unavailable",
        "unbound",
        "unknown_source",
        "invalid_time",
        "binding_mismatch",
        "source_mismatch",
        "authority_changed",
    }
)


@dataclass(frozen=True, slots=True)
class SourceCoverage:
    source: str
    status: str  # "complete" | "partial" | "unknown" | "skipped"
    complete: bool
    exhaustive: bool
    count_exact: bool
    authorized_count: int
    known_total: int | None
    remaining: int = 0
    has_unresolved: bool = False
    capped: bool = False
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "complete": self.complete,
            "exhaustive": self.exhaustive,
            "count_exact": self.count_exact,
            "authorized_count": self.authorized_count,
            "known_total": self.known_total,
            "remaining": self.remaining,
            "has_unresolved": self.has_unresolved,
            "capped": self.capped,
            "reason": self.reason,
        }


@dataclass(slots=True)
class _SourceReadResult:
    authorized: list[tuple[dict[str, Any], inbox_binding.SourceAuthority]] = field(
        default_factory=list
    )
    closed_ids: set[str] = field(default_factory=set)
    pending_wakeup_ids: set[str] = field(default_factory=set)
    terminal_wakeup_ids: set[str] = field(default_factory=set)
    coverage: SourceCoverage | None = None
    errors: list[dict[str, Any]] = field(default_factory=list)
    invalid_scope_abort: bool = False


def _freshness_iso(nu_ts: float) -> str:
    return datetime.fromtimestamp(nu_ts, UTC).isoformat()


def _scope_dict(scope: inbox_binding.InboxScope) -> dict[str, str]:
    return {
        "owner_id": scope.owner_id,
        "domain": scope.domain,
        "session_id": scope.session_id,
        "workspace": scope.workspace,
        "workspace_kind": scope.workspace_kind,
        "workspace_root": scope.workspace_root,
    }


def _authority_meta(auth: inbox_binding.SourceAuthority) -> dict[str, Any]:
    return {
        "source_kind": auth.source_kind,
        "source_id": auth.source_id,
        "occurrence_id": auth.occurrence_id,
        "authority_ref": auth.authority_ref,
        "authority_revision": auth.revision,
        "home": asdict(auth.scope),
    }


def _empty_section_counts() -> dict[str, dict[str, int]]:
    return {
        name: {
            "shown": 0,
            "hidden": 0,
            "total": 0,
            "item_count": 0,
            "blockers_shown": 0,
            "blockers_hidden": 0,
            "blockers_total": 0,
        }
        for name in ALL_SECTION_NAMES
    }


def _unknown_scope_view(*, reason: str, nu_ts: float) -> dict[str, Any]:
    ud: dict[str, Any] = {
        "status": "unknown",
        "error": reason,
        "reason": reason,
        "bruger_id": "",
        "scope": None,
        "freshness_at": _freshness_iso(nu_ts),
        "freshness_ts": nu_ts,
        "completeness": "unknown",
        "complete": False,
        "partial": False,
        "unknown": True,
        "truncated": False,
        "incomplete": True,
        "count_exact": False,
        "total": None,
        "known_total": 0,
        "remaining_count": 0,
        "unknown_category_count": 0,
        "has_unresolved": False,
        "excluded_counts_unknown": True,
        "errors": [{"source": "scope", "reason": reason}],
        "missing_sources": list(SOURCE_NAMES),
        "coverage": {
            name: SourceCoverage(
                source=name,
                status="skipped",
                complete=False,
                exhaustive=False,
                count_exact=False,
                authorized_count=0,
                known_total=None,
                reason=reason,
            ).to_dict()
            for name in SOURCE_NAMES
        },
        "section_counts": _empty_section_counts(),
    }
    for name in ALL_SECTION_NAMES:
        ud[name] = []
    return ud


def _error_reason(exc: Exception) -> str:
    if isinstance(exc, TimeoutError):
        return "timeout"
    return "source_error"


def _safe_er_udloebet(post: dict[str, Any]) -> bool:
    try:
        return bool(db_inbox.er_udloebet(post))
    except Exception:  # noqa: BLE001
        return False


def _capture_verified_scope(
    bruger_id: str,
) -> tuple[inbox_binding.InboxScope | None, str]:
    bruger_clean = str(bruger_id or "").strip()
    if not bruger_clean:
        return None, "missing_bruger_id"
    try:
        scope = inbox_binding.current_inbox_scope()
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_view_scope: current_inbox_scope fejlede: %s", exc)
        return None, "scope_unavailable"
    if scope is None:
        return None, "missing_scope"
    if not isinstance(scope, inbox_binding.InboxScope):
        return None, "invalid_scope"
    try:
        valid = bool(inbox_binding.validate_scope(scope))
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_view_scope: validate_scope fejlede: %s", exc)
        return None, "scope_unavailable"
    if not valid:
        return None, "invalid_scope"
    try:
        supplied_canon = str(inbox_binding.canonical_owner(bruger_clean) or "").strip()
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_view_scope: canonical_owner fejlede: %s", exc)
        return None, "owner_verification_unavailable"
    if not supplied_canon or supplied_canon != scope.owner_id:
        return None, "owner_mismatch"
    return scope, ""


def _safe_decision_for_item(post: dict[str, Any]) -> inbox_binding.AdmissionDecision:
    try:
        return inbox_binding.decision_for_item(post, action="read")
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_view_scope: decision_for_item fejlede: %s", exc)
        return inbox_binding.AdmissionDecision(False, "authority_unavailable")


def _safe_evaluate_authority(
    kind: str,
    source_id: str,
    occurrence_id: str,
    *,
    expected: inbox_binding.SourceAuthority | None = None,
) -> inbox_binding.AdmissionDecision:
    try:
        return inbox_binding.evaluate_authority(
            kind,
            source_id,
            occurrence_id,
            expected=expected,
            action="read",
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_view_scope: evaluate_authority fejlede: %s", exc)
        return inbox_binding.AdmissionDecision(False, "authority_unavailable")


def _authorize_durable_row(
    post: Any,
    scope: inbox_binding.InboxScope,
) -> tuple[bool, inbox_binding.SourceAuthority | None, str]:
    """Verify a durable inbox_items row without touching body/summary fields."""
    if not isinstance(post, dict):
        return False, None, "unbound"
    decision = _safe_decision_for_item(post)
    if decision.allowed and decision.authority is not None:
        if decision.authority.scope == scope:
            return True, decision.authority, "authorized"
        return False, None, "foreign_scope"
    return False, None, str(decision.reason or "unbound")


def _extract_native_id(raw: dict[str, Any], id_keys: tuple[str, ...]) -> str:
    for key in id_keys:
        val = str(raw.get(key) or "").strip()
        if val:
            return val
    return ""


def _authorize_raw_record(
    raw: Any,
    scope: inbox_binding.InboxScope,
    *,
    default_kind: str,
    id_keys: tuple[str, ...],
) -> tuple[bool, inbox_binding.SourceAuthority | None, str]:
    """Verify a raw source dict through fresh M1 authority.

    Never trusts client `session_id`/`user_id`/`arbejds_session`, never reads
    body/text fields before authorization, and never guesses occurrence IDs
    from task/prompt text.
    """
    if not isinstance(raw, dict):
        return False, None, "unbound"
    native_id = _extract_native_id(raw, id_keys)
    raw_binding = raw.get("binding")
    if raw_binding is not None:
        if not isinstance(raw_binding, dict):
            return False, None, "unbound"
        try:
            expected = inbox_binding.authority_from_dict(raw_binding)
        except (TypeError, ValueError, KeyError):  # forkert formet binding (type/værdi/nøgle) → behandles som 'unbound'
            return False, None, "unbound"
        if native_id and expected.source_id != native_id:
            return False, None, "binding_mismatch"
        decision = _safe_evaluate_authority(
            expected.source_kind,
            expected.source_id,
            expected.occurrence_id,
            expected=expected,
        )
    else:
        occurrence_id = str(raw.get("occurrence_id") or "").strip()
        source_kind = str(raw.get("source_kind") or default_kind).strip()
        source_id = str(raw.get("source_id") or native_id).strip()
        if native_id and source_id != native_id:
            return False, None, "binding_mismatch"
        if not (source_kind and source_id and occurrence_id):
            return False, None, "unbound"
        decision = _safe_evaluate_authority(source_kind, source_id, occurrence_id)

    if decision.allowed and decision.authority is not None:
        if decision.authority.scope == scope:
            return True, decision.authority, "authorized"
        return False, None, "foreign_scope"
    return False, None, str(decision.reason or "unbound")


def _compose_reason(*parts: str) -> str:
    seen: list[str] = []
    for p in parts:
        if p and p not in seen:
            seen.append(p)
    return ";".join(seen)


def _filter_raw_rows(
    source: str,
    raw_rows: list[Any],
    scope: inbox_binding.InboxScope,
    *,
    default_kind: str,
    id_keys: tuple[str, ...],
    capped: bool = False,
    cap_reason: str = "",
    extra_errors: list[dict[str, Any]] | None = None,
    subsource_failed: bool = False,
) -> _SourceReadResult:
    authorized: list[tuple[dict[str, Any], inbox_binding.SourceAuthority]] = []
    has_unresolved = False
    authority_unavailable = False

    for row in raw_rows:
        ok, auth, reason = _authorize_raw_record(
            row, scope, default_kind=default_kind, id_keys=id_keys
        )
        if ok and auth is not None:
            authorized.append((row, auth))
        elif reason in _UNRESOLVED_REASONS:
            has_unresolved = True
            if reason == "authority_unavailable":
                authority_unavailable = True

    errors = list(extra_errors or ())
    if authority_unavailable:
        errors.append({"source": source, "reason": "authority_unavailable"})

    incomplete = capped or has_unresolved or subsource_failed
    reason_text = _compose_reason(
        cap_reason if capped else "",
        "subsource_unavailable" if subsource_failed else "",
        "authority_unavailable" if authority_unavailable else ("unresolved_authority" if has_unresolved else ""),
    )
    cov = SourceCoverage(
        source=source,
        status="partial" if incomplete else "complete",
        complete=not incomplete,
        exhaustive=not (capped or subsource_failed),
        count_exact=not incomplete,
        authorized_count=len(authorized),
        known_total=len(authorized),
        remaining=0,
        has_unresolved=has_unresolved,
        capped=capped,
        reason=reason_text or "ok",
    )
    return _SourceReadResult(authorized=authorized, coverage=cov, errors=errors)


def _failed_source(source: str, reason: str) -> _SourceReadResult:
    cov = SourceCoverage(
        source=source,
        status="unknown",
        complete=False,
        exhaustive=False,
        count_exact=False,
        authorized_count=0,
        known_total=None,
        remaining=0,
        has_unresolved=False,
        capped=False,
        reason=reason,
    )
    return _SourceReadResult(
        coverage=cov,
        errors=[{"source": source, "reason": reason}],
    )


def _read_default_poster(scope: inbox_binding.InboxScope) -> _SourceReadResult:
    """Prefer M1 `scoped_items`, requesting all locally authorized rows in one scan."""
    try:
        res = inbox_binding.scoped_items(scope, limit=None, offset=0)
    except Exception as exc:  # noqa: BLE001
        reason = _error_reason(exc)
        logger.warning("inbox_view_scope: scoped_items fejlede (%s): %s", reason, exc)
        return _failed_source("poster", reason)

    if not isinstance(res, dict):
        return _failed_source("poster", "invalid_response")
    res_status = str(res.get("status") or "")
    if res_status == "unknown":
        reason = str(res.get("reason") or "storage_unavailable")
        failed = _failed_source("poster", reason)
        if reason == "invalid_scope":
            failed.invalid_scope_abort = True
        return failed
    if res_status not in {"ok", "partial"}:
        return _failed_source("poster", f"unexpected_status:{res_status}")

    raw_items = res.get("items")
    if not isinstance(raw_items, list):
        return _failed_source("poster", "invalid_response")

    authorized: list[tuple[dict[str, Any], inbox_binding.SourceAuthority]] = []
    extra_unresolved = False
    for row in raw_items:
        if not isinstance(row, dict):
            extra_unresolved = True
            continue
        raw_binding = row.get("binding")
        if not isinstance(raw_binding, dict):
            extra_unresolved = True
            continue
        try:
            auth = inbox_binding.authority_from_dict(raw_binding)
        except (TypeError, ValueError, KeyError):
            extra_unresolved = True
            continue
        if (
            auth.scope != scope
            or not inbox_binding.ejer_matcher(row.get("bruger_id"), scope.owner_id)
            or row.get("session_id", "") != scope.session_id
        ):
            extra_unresolved = True
            continue
        if bool(row.get("udloebet")) or _safe_er_udloebet(row):
            continue
        authorized.append((row, auth))

    raw_known = res.get("known_total")
    try:
        reported_known = int(raw_known) if raw_known is not None else len(raw_items)
    except (TypeError, ValueError):
        reported_known = len(raw_items)
        extra_unresolved = True
    remaining = max(0, reported_known - len(raw_items))
    reported_unresolved = int(res.get("unresolved") or 0)
    has_unresolved = (reported_unresolved > 0) or extra_unresolved
    capped = remaining > 0
    count_exact = (
        bool(res.get("count_exact"))
        and not has_unresolved
        and res.get("total") is not None
    )
    partial = has_unresolved or capped or res_status == "partial"
    reason = _compose_reason(
        "scoped_cap" if capped else "",
        "unresolved_authority" if has_unresolved else "",
    )
    cov = SourceCoverage(
        source="poster",
        status="partial" if partial else "complete",
        complete=not partial,
        exhaustive=not capped,
        count_exact=count_exact,
        authorized_count=len(authorized),
        known_total=len(authorized) + remaining,
        remaining=remaining,
        has_unresolved=has_unresolved,
        capped=capped,
        reason=reason or "ok",
    )
    return _SourceReadResult(authorized=authorized, coverage=cov)


def _read_injected_poster(
    scope: inbox_binding.InboxScope,
    reader: Callable[[str], list[dict[str, Any]]],
) -> _SourceReadResult:
    try:
        raw_rows = list(reader(scope.owner_id) or [])
    except Exception as exc:  # noqa: BLE001
        reason = _error_reason(exc)
        logger.warning("inbox_view_scope: poster fejlede (%s): %s", reason, exc)
        return _failed_source("poster", reason)

    authorized: list[tuple[dict[str, Any], inbox_binding.SourceAuthority]] = []
    closed_ids: set[str] = set()
    has_unresolved = False
    authority_unavailable = False

    for row in raw_rows:
        if not isinstance(row, dict):
            has_unresolved = True
            continue
        is_open = str(row.get("status") or "") == db_inbox.STATUS_AABEN
        ok, auth, reason = _authorize_durable_row(row, scope)
        if ok and auth is not None:
            if is_open:
                if bool(row.get("udloebet")) or _safe_er_udloebet(row):
                    continue
                authorized.append((row, auth))
            else:
                rid = str(row.get("id") or "").strip()
                if rid:
                    closed_ids.add(rid)
        elif is_open and reason in _UNRESOLVED_REASONS:
            has_unresolved = True
            if reason == "authority_unavailable":
                authority_unavailable = True

    errors: list[dict[str, Any]] = []
    if authority_unavailable:
        errors.append({"source": "poster", "reason": "authority_unavailable"})
    reason_text = (
        "authority_unavailable"
        if authority_unavailable
        else ("unresolved_authority" if has_unresolved else "ok")
    )
    cov = SourceCoverage(
        source="poster",
        status="partial" if has_unresolved else "complete",
        complete=not has_unresolved,
        exhaustive=True,
        count_exact=not has_unresolved,
        authorized_count=len(authorized),
        known_total=len(authorized),
        remaining=0,
        has_unresolved=has_unresolved,
        capped=False,
        reason=reason_text,
    )
    return _SourceReadResult(
        authorized=authorized,
        closed_ids=closed_ids,
        coverage=cov,
        errors=errors,
    )


def _read_vaekninger(
    scope: inbox_binding.InboxScope,
    reader: Callable[[str], list[dict[str, Any]]] | None,
) -> _SourceReadResult:
    capped = False
    if reader is None:
        try:
            from core.services import self_wakeup
            raw_rows = list(self_wakeup.list_wakeups(limit=_VAEKNING_CAP) or [])
        except Exception as exc:  # noqa: BLE001
            reason = _error_reason(exc)
            logger.warning("inbox_view_scope: vaekninger fejlede (%s): %s", reason, exc)
            return _failed_source("vaekninger", reason)
        capped = len(raw_rows) >= _VAEKNING_CAP
    else:
        try:
            raw_rows = list(reader(scope.owner_id) or [])
        except Exception as exc:  # noqa: BLE001
            reason = _error_reason(exc)
            logger.warning("inbox_view_scope: vaekninger fejlede (%s): %s", reason, exc)
            return _failed_source("vaekninger", reason)

    res = _filter_raw_rows(
        "vaekninger",
        raw_rows,
        scope,
        default_kind="self_wakeup",
        id_keys=("wakeup_id",),
        capped=capped,
        cap_reason="source_cap_reached",
    )
    for row, auth in res.authorized:
        wid = str(row.get("wakeup_id") or auth.source_id or "").strip()
        if not wid:
            continue
        st = str(row.get("status") or "")
        if st == "pending":
            res.pending_wakeup_ids.add(wid)
        elif st in _TERMINALE_VAEKNING_STATUSSER:
            res.terminal_wakeup_ids.add(wid)
    return res


def _read_side_opgaver(
    scope: inbox_binding.InboxScope,
    reader: Callable[[str], list[dict[str, Any]]] | None,
) -> _SourceReadResult:
    if reader is None:
        if scope.domain not in inbox_binding.SOURCE_DOMAINS["side_task"]:
            return _SourceReadResult(
                coverage=SourceCoverage(
                    source="side_opgaver",
                    status="complete",
                    complete=True,
                    exhaustive=True,
                    count_exact=True,
                    authorized_count=0,
                    known_total=0,
                    reason="domain_not_applicable",
                )
            )
        try:
            from core.services.inbox_native_side_tasks import read
            return read(scope)
        except Exception as exc:  # noqa: BLE001
            reason = _error_reason(exc)
            logger.warning("inbox_view_scope: side_opgaver fejlede (%s): %s", reason, exc)
            return _failed_source("side_opgaver", reason)
    else:
        try:
            raw_rows = list(reader(scope.owner_id) or [])
        except Exception as exc:  # noqa: BLE001
            reason = _error_reason(exc)
            logger.warning("inbox_view_scope: side_opgaver fejlede (%s): %s", reason, exc)
            return _failed_source("side_opgaver", reason)

    return _filter_raw_rows(
        "side_opgaver",
        raw_rows,
        scope,
        default_kind="side_task",
        id_keys=("side_task_id",),
    )


def _read_jobs(
    scope: inbox_binding.InboxScope,
    reader: Callable[[str], list[dict[str, Any]]] | None,
) -> _SourceReadResult:
    if reader is not None:
        try:
            raw_rows = list(reader(scope.owner_id) or [])
        except Exception as exc:  # noqa: BLE001
            reason = _error_reason(exc)
            logger.warning("inbox_view_scope: jobs fejlede (%s): %s", reason, exc)
            return _failed_source("jobs", reason)
        return _filter_raw_rows(
            "jobs", raw_rows, scope, default_kind="", id_keys=("id",)
        )

    try:
        from core.services import background_jobs
    except Exception as exc:  # noqa: BLE001
        reason = _error_reason(exc)
        logger.warning("inbox_view_scope: background_jobs import fejlede: %s", exc)
        return _failed_source("jobs", reason)

    raw_rows: list[Any] = []
    sub_errors: list[dict[str, Any]] = []
    succeeded = 0
    for navn, label in (("_supervisor_jobs", "jobs_supervisor"),
                        ("_scout_jobs", "jobs_scout"), ("_tool_jobs", "jobs_tool")):
        fn = getattr(background_jobs, navn, None)
        if fn is None:
            sub_errors.append({"source": f"jobs.{navn}", "reason": "reader_missing"})
            continue
        try:
            opts = {"read_only": True} if navn == "_scout_jobs" else {}
            values = inbox_timing.read(label, fn, **opts)
            raw_rows.extend(list(values or []))
            succeeded += 1
        except Exception as exc:  # noqa: BLE001
            reason = _error_reason(exc)
            logger.warning("inbox_view_scope: jobs.%s fejlede (%s): %s", navn, reason, exc)
            sub_errors.append({"source": f"jobs.{navn}", "reason": reason})

    if succeeded == 0:
        top_reason = (
            "timeout"
            if any(e.get("reason") == "timeout" for e in sub_errors)
            else "source_error"
        )
        failed = _failed_source("jobs", top_reason)
        failed.errors = sub_errors or failed.errors
        return failed

    return _filter_raw_rows(
        "jobs",
        raw_rows,
        scope,
        default_kind="",
        id_keys=("id",),
        extra_errors=sub_errors,
        subsource_failed=bool(sub_errors),
    )


def _read_godkendelser(
    scope: inbox_binding.InboxScope,
    reader: Callable[[str], list[dict[str, Any]]] | None,
) -> _SourceReadResult:
    capped = False
    if reader is None:
        try:
            from core.runtime.db_governance import recent_tool_intent_approval_requests
            raw_rows = list(
                recent_tool_intent_approval_requests(
                    limit=_GODKENDELSE_CAP,
                    user_id=scope.owner_id,
                    include_unassigned=False,
                )
                or []
            )
        except Exception as exc:  # noqa: BLE001
            reason = _error_reason(exc)
            logger.warning("inbox_view_scope: godkendelser fejlede (%s): %s", reason, exc)
            return _failed_source("godkendelser", reason)
        capped = len(raw_rows) >= _GODKENDELSE_CAP
    else:
        try:
            raw_rows = list(reader(scope.owner_id) or [])
        except Exception as exc:  # noqa: BLE001
            reason = _error_reason(exc)
            logger.warning("inbox_view_scope: godkendelser fejlede (%s): %s", reason, exc)
            return _failed_source("godkendelser", reason)

    return _filter_raw_rows(
        "godkendelser",
        raw_rows,
        scope,
        default_kind="",
        id_keys=("request_id", "id"),
        capped=capped,
        cap_reason="source_cap_reached",
    )


def _read_optional_list_source(
    source: str,
    scope: inbox_binding.InboxScope,
    reader: Callable[[str], list[dict[str, Any]]] | None,
    *,
    default_kind: str,
) -> _SourceReadResult:
    if reader is None:
        return _SourceReadResult(
            coverage=SourceCoverage(
                source=source,
                status="unknown",
                complete=False,
                exhaustive=False,
                count_exact=False,
                authorized_count=0,
                known_total=None,
                reason="not_configured",
            )
        )
    try:
        raw_rows = list(reader(scope.owner_id) or [])
    except Exception as exc:  # noqa: BLE001
        reason = _error_reason(exc)
        logger.warning("inbox_view_scope: %s fejlede (%s): %s", source, reason, exc)
        return _failed_source(source, reason)
    return _filter_raw_rows(
        source, raw_rows, scope, default_kind=default_kind, id_keys=("id",)
    )


def _read_gentagende(
    scope: inbox_binding.InboxScope,
    reader: Callable[[str], list[dict[str, Any]]] | None,
) -> _SourceReadResult:
    if reader is None:
        from core.services.inbox_routines_view import read_scoped_routines

        return read_scoped_routines(scope)
    return _read_optional_list_source(
        "gentagende", scope, reader, default_kind="routine"
    )


@dataclass(frozen=True, slots=True)
class ScopedInboxSnapshot:
    status: str
    reason: str
    bruger_id: str
    scope: inbox_binding.InboxScope | None
    freshness_at: str
    freshness_ts: float
    completeness: str
    complete: bool
    partial: bool
    unknown: bool
    truncated: bool
    incomplete: bool
    count_exact: bool
    total: int | None
    known_total: int
    remaining_count: int
    unknown_category_count: int
    has_unresolved: bool
    excluded_counts_unknown: bool
    errors: tuple[dict[str, Any], ...]
    missing_sources: tuple[str, ...]
    coverage: dict[str, SourceCoverage]
    sections: dict[str, tuple[dict[str, Any], ...]]
    items: tuple[dict[str, Any], ...]


def _unknown_snapshot(*, reason: str, nu_ts: float) -> ScopedInboxSnapshot:
    return ScopedInboxSnapshot(
        status="unknown", reason=reason, bruger_id="", scope=None,
        freshness_at=_freshness_iso(nu_ts), freshness_ts=nu_ts,
        completeness="unknown", complete=False, partial=False, unknown=True,
        truncated=False, incomplete=True, count_exact=False, total=None,
        known_total=0, remaining_count=0, unknown_category_count=0,
        has_unresolved=False, excluded_counts_unknown=True,
        errors=({"source": "scope", "reason": reason},),
        missing_sources=SOURCE_NAMES,
        coverage={n: SourceCoverage(source=n, status="skipped", complete=False,
                                    exhaustive=False, count_exact=False,
                                    authorized_count=0, known_total=None,
                                    reason=reason) for n in SOURCE_NAMES},
        sections={n: () for n in ALL_SECTION_NAMES},
        items=(),
    )


@inbox_timing.capture()
def collect_scoped_inbox(
    bruger_id: str,
    *,
    nu_ts: float | None = None,
    kilder: Any = None,
) -> ScopedInboxSnapshot:
    """Canonical M4 collector: reads each source once, scoped before count/limit."""
    from core.services import inbox_view

    nu = float(nu_ts if nu_ts is not None else time.time())
    scope, scope_err = inbox_timing.read("scope", _capture_verified_scope, bruger_id)
    if scope is None:
        return _unknown_snapshot(reason=scope_err or "invalid_scope", nu_ts=nu)

    # Distinguish untouched Kilder defaults from explicitly injected readers.
    poster_reader = (
        None
        if kilder is None or kilder.poster is inbox_view._std_poster
        else kilder.poster
    )
    side_reader = (
        None
        if kilder is None or kilder.side_opgaver is inbox_view._std_side_opgaver
        else kilder.side_opgaver
    )
    vaek_reader = (
        None
        if kilder is None or kilder.vaekninger is inbox_view._std_vaekninger
        else kilder.vaekninger
    )
    jobs_reader = (
        None
        if kilder is None or kilder.jobs is inbox_view._std_jobs
        else kilder.jobs
    )
    godk_reader = (
        None
        if kilder is None or kilder.godkendelser is inbox_view._std_godkendelser
        else kilder.godkendelser
    )
    plan_reader = (
        None
        if kilder is None or kilder.planlagte is inbox_view._std_planlagte
        else kilder.planlagte
    )
    gent_reader = (
        None
        if kilder is None or kilder.gentagende is inbox_view._std_gentagende
        else kilder.gentagende
    )
    proces_lever = (
        inbox_view._std_proces_lever if kilder is None else kilder.proces_lever
    )

    # Each source is read AT MOST ONCE (memoized) and filtered via fresh M1
    # authority before rendering, ordering, dedupe, section limits, or counts.
    # Global Central backlog (`backlog_tal` / `backlog_handling_tal`) is NEVER
    # called or included in this session-scoped view.
    poster_res = (
        inbox_timing.read("poster", _read_default_poster, scope)
        if poster_reader is None
        else inbox_timing.read("poster", _read_injected_poster, scope, poster_reader)
    )
    if poster_res.invalid_scope_abort:
        return _unknown_snapshot(reason="invalid_scope", nu_ts=nu)

    from core.services.inbox_agent_results_view import read_agent_results
    from core.services import inbox_attention
    if poster_reader is None:
        poster_res = inbox_timing.read("attention", inbox_attention.project, scope, poster_res)
    agent_res = inbox_timing.read("agent_results", read_agent_results, scope)
    side_res = inbox_timing.read("side_opgaver", _read_side_opgaver, scope, side_reader)
    vaek_res = inbox_timing.read("vaekninger", _read_vaekninger, scope, vaek_reader)
    jobs_res = inbox_timing.read("jobs", _read_jobs, scope, jobs_reader)
    godk_res = inbox_timing.read("godkendelser", _read_godkendelser, scope, godk_reader)
    if plan_reader is None:
        from core.services.inbox_reminders_view import read_scoped_reminders
        plan_res = inbox_timing.read("planlagte", read_scoped_reminders, scope)
    else:
        plan_res = inbox_timing.read(
            "planlagte", _read_optional_list_source, "planlagte", scope, plan_reader, default_kind="reminder"
        )
    gent_res = inbox_timing.read("gentagende", _read_gentagende, scope, gent_reader)

    results: dict[str, _SourceReadResult] = {
        "poster": poster_res,
        "side_opgaver": side_res,
        "vaekninger": vaek_res,
        "jobs": jobs_res,
        "godkendelser": godk_res,
        "planlagte": plan_res,
        "gentagende": gent_res,
        "agent_results": agent_res,
    }

    errors: list[dict[str, Any]] = []
    for name in SOURCE_NAMES:
        errors.extend(results[name].errors)

    turens_wake = ""
    if kilder is not None and kilder.turens_wakeup_id is not inbox_view._std_turens_wakeup_id:
        try:
            turens_wake = str(kilder.turens_wakeup_id() or "").strip()
        except Exception as exc:  # noqa: BLE001
            reason = _error_reason(exc)
            logger.warning("inbox_view_scope: turens_wakeup_id fejlede: %s", exc)
            errors.append({"source": "turens_wakeup_id", "reason": reason})

    kilde_meta: dict[int, dict[str, Any]] = {}
    for res in results.values():
        for raw, auth in res.authorized:
            kilde_meta[id(raw)] = _authority_meta(auth)
            # Only a verified source follow-up may wait for evidence. A durable
            # inbox post or a timeout cannot supply this marker itself.
            if res is agent_res and auth.source_kind == "agent_result" and not auth.active:
                kilde_meta[id(raw)]["awaiting_evidence"] = True

    ud = inbox_timing.read(
        "render", inbox_view._render_indbakke,
        scope.owner_id,
        nu_ts=nu,
        alle_poster=[row for row, _ in poster_res.authorized + agent_res.authorized],
        side_opgaver_raekker=[row for row, _ in side_res.authorized],
        vaekning_raekker=[row for row, _ in vaek_res.authorized],
        job_raekker=[row for row, _ in jobs_res.authorized],
        godkendelse_raekker=[row for row, _ in godk_res.authorized],
        planlagte_raekker=[row for row, _ in plan_res.authorized],
        gentagende_raekker=[row for row, _ in gent_res.authorized],
        proces_lever=proces_lever,
        turens_wake=turens_wake,
        planlagte_vaek_ids=vaek_res.pending_wakeup_ids,
        afgjorte_vaek_ids=vaek_res.terminal_wakeup_ids,
        ekstra_afgjorte=poster_res.closed_ids,
        inkluder_sideopgaver=True,
        filter_min_post=False,
        backlog_tal=None,
        backlog_handling_tal=None,
        workspace_navn=scope.workspace,
        kilde_meta=kilde_meta,
        group_similar_titles=False,
        apply_caps=False,
    )

    coverages = {
        name: results[name].coverage
        for name in SOURCE_NAMES
        if results[name].coverage is not None
    }
    missing_sources = [
        name for name in SOURCE_NAMES if coverages[name].status == "unknown"
    ]
    active_sources = [
        name
        for name in SOURCE_NAMES
        if coverages[name].reason not in {"not_configured", "domain_not_applicable"}
    ]
    all_failed = bool(active_sources) and all(
        coverages[name].status == "unknown" for name in active_sources
    )
    any_partial = any(coverages[name].status == "partial" for name in SOURCE_NAMES)
    any_unknown = bool(missing_sources)
    any_unresolved = any(coverages[name].has_unresolved for name in SOURCE_NAMES)
    any_truncated = any(
        coverages[name].capped or coverages[name].remaining > 0
        for name in SOURCE_NAMES
    )
    remaining_count = sum(coverages[name].remaining for name in SOURCE_NAMES)
    unknown_category_count = remaining_count
    count_exact = (
        not all_failed
        and not any_unknown
        and all(coverages[name].count_exact for name in SOURCE_NAMES)
    )

    if all_failed:
        completeness = "unknown"
    elif any_partial or any_unknown or any_truncated or any_unresolved or errors:
        completeness = "partial"
    else:
        completeness = "complete"

    sections = {n: tuple(ud.get(n) or ()) for n in ALL_SECTION_NAMES}
    vakte_keys = {
        (str(p.get("source_kind") or ""), str(p.get("source_id") or ""),
         str(p.get("occurrence_id") or ""), str(p.get("id") or ""))
        for p in sections["vakte"]
    }
    flat_items: list[dict[str, Any]] = []
    for sec in PRIMARY_SECTION_NAMES:
        for post in sections[sec]:
            item = dict(post)
            item["section"] = sec
            item["woke_this_turn"] = (
                str(item.get("source_kind") or ""),
                str(item.get("source_id") or ""),
                str(item.get("occurrence_id") or ""),
                str(item.get("id") or ""),
            ) in vakte_keys
            flat_items.append(item)

    known_total = len(flat_items) + remaining_count
    excluded_counts_unknown = (
        unknown_category_count > 0
        or any_unresolved
        or any_unknown
        or any_truncated
    )
    return ScopedInboxSnapshot(
        status="unknown" if all_failed else "ok",
        reason="all_sources_unavailable" if all_failed else "ok",
        bruger_id=scope.owner_id,
        scope=scope,
        freshness_at=_freshness_iso(nu),
        freshness_ts=nu,
        completeness=completeness,
        complete=completeness == "complete",
        partial=completeness == "partial",
        unknown=completeness == "unknown",
        truncated=any_truncated,
        incomplete=completeness != "complete",
        count_exact=count_exact,
        total=known_total if count_exact else None,
        known_total=known_total,
        remaining_count=remaining_count,
        unknown_category_count=unknown_category_count,
        has_unresolved=any_unresolved,
        excluded_counts_unknown=excluded_counts_unknown,
        errors=tuple(errors),
        missing_sources=tuple(missing_sources),
        coverage=coverages,
        sections=sections,
        items=tuple(flat_items),
    )


def project_bounded_view(snapshot: ScopedInboxSnapshot) -> dict[str, Any]:
    """Project canonical uncapped snapshot into the bounded public inbox view."""
    from core.services import inbox_view

    if snapshot.scope is None:
        return _unknown_scope_view(reason=snapshot.reason, nu_ts=snapshot.freshness_ts)

    vakte = list(snapshot.sections.get("vakte") or ())
    vakte_blok = sum(1 for p in vakte if bool(p.get("kraever_handling")))
    ud: dict[str, Any] = {
        "status": snapshot.status,
        "bruger_id": snapshot.bruger_id,
        "vakte": vakte,
    }
    section_counts: dict[str, dict[str, int]] = {
        "vakte": {
            "shown": len(vakte), "hidden": 0, "total": len(vakte),
            "item_count": len(vakte), "blockers_shown": vakte_blok,
            "blockers_hidden": 0, "blockers_total": vakte_blok,
        }
    }
    for navn in PRIMARY_SECTION_NAMES:
        vist, skjult, blok_skjult, ordnet = inbox_view._med_loft_detaljer(
            navn, list(snapshot.sections.get(navn) or ()))
        ud[navn] = vist
        if skjult:
            ud[f"{navn}_skjult"] = skjult
            ud[f"{navn}_blokerende_skjult"] = blok_skjult
        blok_vist = sum(1 for p in vist if bool(p.get("kraever_handling")))
        section_counts[navn] = {
            "shown": len(vist), "hidden": skjult, "total": len(vist) + skjult,
            "item_count": len(ordnet), "blockers_shown": blok_vist,
            "blockers_hidden": blok_skjult,
            "blockers_total": blok_vist + blok_skjult,
        }
    ud.update({
        "section_counts": section_counts,
        "scope": _scope_dict(snapshot.scope),
        "freshness_at": snapshot.freshness_at,
        "freshness_ts": snapshot.freshness_ts,
        "completeness": snapshot.completeness,
        "complete": snapshot.complete,
        "partial": snapshot.partial,
        "unknown": snapshot.unknown,
        "truncated": snapshot.truncated,
        "incomplete": snapshot.incomplete,
        "count_exact": snapshot.count_exact,
        "total": snapshot.total,
        "known_total": snapshot.known_total,
        "remaining_count": snapshot.remaining_count,
        "unknown_category_count": snapshot.unknown_category_count,
        "has_unresolved": snapshot.has_unresolved,
        "excluded_counts_unknown": snapshot.excluded_counts_unknown,
        "errors": list(snapshot.errors),
        "missing_sources": list(snapshot.missing_sources),
        "coverage": {n: snapshot.coverage[n].to_dict() for n in SOURCE_NAMES},
    })
    if snapshot.status == "unknown":
        ud["reason"] = snapshot.reason
        ud["error"] = snapshot.reason
    return ud


def byg_scoped_indbakke(
    bruger_id: str,
    *,
    nu_ts: float | None = None,
    kilder: Any = None,
) -> dict[str, Any]:
    """Public M4 scope-before-count unified inbox read entrypoint."""
    return project_bounded_view(
        collect_scoped_inbox(bruger_id, nu_ts=nu_ts, kilder=kilder)
    )


__all__ = [
    "ALL_SECTION_NAMES",
    "PRIMARY_SECTION_NAMES",
    "SOURCE_NAMES",
    "ScopedInboxSnapshot",
    "SourceCoverage",
    "byg_scoped_indbakke",
    "collect_scoped_inbox",
    "project_bounded_view",
]
