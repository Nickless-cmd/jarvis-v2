"""Guaranteed operational native tool core and closed validation helpers.

Single source of truth for the bounded Unified Inbox / scheduling operational
native core shared by the pruner (`copilot_tool_pruning`), session pin
(`session_tool_pin`), and turn materializer (`turens_vaerktoejer`).

Invariants enforced here:
- Intersection with the actual already-authorized, registered, supplied catalog
  is mandatory: this module never grants role or scope permissions and never
  falsely advertises uncallable or malformed definitions.
- Missing authorized required definitions fail closed via
  ``MissingRequiredToolDefinitionError``.
- Required unions exceeding a configured cap fail closed via
  ``OperationalCoreCapacityError`` rather than silently raising the cap,
  demoting existing required tools, or truncating mandatory definitions.
"""
from __future__ import annotations

from typing import Any, Iterable


OPERATIONAL_CORE_TOOL_NAMES: tuple[str, ...] = (
    "inbox",
    "inbox_done",
    "inbox_drop",
    "inbox_ack",
    "schedule_recurring",
    "routine_change",
    "schedule_self_wakeup",
    "cancel_self_wakeup",
    "schedule_task",
    "cancel_task",
)

OPERATIONAL_CORE_TOOL_SET: frozenset[str] = frozenset(OPERATIONAL_CORE_TOOL_NAMES)


class OperationalCoreError(RuntimeError):
    """Base typed fail-closed error for guaranteed native-core invariants."""


class OperationalCoreCapacityError(OperationalCoreError):
    """Raised when the required native tool union exceeds the configured cap.

    Never silently raise the cap, demote existing required tools, or truncate
    mandatory tools. Callers must obtain measured owner approval before
    changing the cap.
    """

    def __init__(
        self,
        *,
        required_names: Iterable[str],
        cap: int,
        operational_names: Iterable[str] = (),
    ) -> None:
        self.required_names: tuple[str, ...] = tuple(sorted(set(required_names)))
        self.cap: int = int(cap)
        self.required_count: int = len(self.required_names)
        self.overflow: int = self.required_count - self.cap
        self.operational_names: tuple[str, ...] = tuple(sorted(set(operational_names)))
        super().__init__(
            f"Required native tool union ({self.required_count}) exceeds cap "
            f"({self.cap}) by {self.overflow}; mandatory tools cannot be truncated "
            f"(operational core in union: {len(self.operational_names)})."
        )


class MissingRequiredToolDefinitionError(OperationalCoreError):
    """Raised when an authorized required tool lacks a valid callable definition."""

    def __init__(
        self,
        *,
        missing_definitions: Iterable[str] = (),
        unregistered_tools: Iterable[str] = (),
        malformed_definitions: Iterable[str] = (),
    ) -> None:
        self.missing_definitions: tuple[str, ...] = tuple(sorted(set(missing_definitions)))
        self.unregistered_tools: tuple[str, ...] = tuple(sorted(set(unregistered_tools)))
        self.malformed_definitions: tuple[str, ...] = tuple(sorted(set(malformed_definitions)))
        parts: list[str] = []
        if self.missing_definitions:
            parts.append(f"missing definitions: {', '.join(self.missing_definitions)}")
        if self.unregistered_tools:
            parts.append(f"unregistered handlers: {', '.join(self.unregistered_tools)}")
        if self.malformed_definitions:
            parts.append(f"malformed definitions: {', '.join(self.malformed_definitions)}")
        detail = "; ".join(parts) or "unknown missing required tool definition"
        super().__init__(f"Authorized required native tools unavailable ({detail}).")


def tool_def_name(tool_def: Any) -> str:
    """Extract canonical tool name from a tool schema dict, or '' if absent."""
    if not isinstance(tool_def, dict):
        return ""
    fn = tool_def.get("function")
    if isinstance(fn, dict):
        name = fn.get("name")
        return name.strip() if isinstance(name, str) else ""
    name = tool_def.get("name")
    return name.strip() if isinstance(name, str) else ""


def is_valid_tool_definition(tool_def: Any) -> bool:
    """Return True if ``tool_def`` has a valid callable tool schema structure."""
    if not isinstance(tool_def, dict):
        return False
    fn = tool_def.get("function")
    if isinstance(fn, dict):
        name = fn.get("name")
        if not isinstance(name, str) or not name.strip():
            return False
        params = fn.get("parameters")
        if params is not None and not isinstance(params, dict):
            return False
        return True
    name = tool_def.get("name")
    if not isinstance(name, str) or not name.strip():
        return False
    params = tool_def.get("parameters")
    if params is not None and not isinstance(params, dict):
        return False
    return True


def discover_registered_tool_names() -> frozenset[str]:
    """Return executable tool names registered in this process.

    Includes ``simple_tools._TOOL_HANDLERS``, the injected lazy dispatcher
    (``call_loaded_tool``), and currently advertised agent-contract tools.
    Never grants scope or role permissions.
    """
    names: set[str] = set()
    try:
        from core.tools.simple_tools import _TOOL_HANDLERS
        names.update(str(k).strip() for k in _TOOL_HANDLERS.keys() if str(k).strip())
    except Exception:  # self-safe: værktøjsregister kan ikke importeres → bidrager ingen navne
        pass
    try:
        from core.tools.kaldt_vaerktoej import KALD_NAVN
        if isinstance(KALD_NAVN, str) and KALD_NAVN.strip():
            names.add(KALD_NAVN.strip())
    except Exception:  # self-safe: kold-værktøj kan ikke importeres → bidrager ikke med navn
        pass
    try:
        from core.tools.agent_contract_tools import contract_tool_names_advertised
        names.update(
            str(n).strip() for n in contract_tool_names_advertised() if str(n).strip()
        )
    except Exception:  # self-safe: kontrakt-værktøjer kan ikke slås op → bidrager ingen navne
        pass
    return frozenset(names)


def index_catalog_definitions(
    tools: Iterable[dict[str, Any]],
    *,
    registered_names: Iterable[str] | None = None,
) -> tuple[dict[str, dict[str, Any]], tuple[str, ...], tuple[str, ...]]:
    """Index valid, callable definitions preserving supplied catalog order.

    Returns ``(by_name, malformed_names, unregistered_names)``.
    - Preserves first-occurrence order in ``by_name``.
    - Excludes malformed definitions so they are never advertised.
    - When ``registered_names`` is provided, excludes definitions without a
      registered handler so uncallable tools are never falsely advertised.
    """
    reg_set = (
        {str(n).strip() for n in registered_names if str(n).strip()}
        if registered_names is not None
        else None
    )
    by_name: dict[str, dict[str, Any]] = {}
    malformed: list[str] = []
    unregistered: list[str] = []
    for tdef in tools or ():
        name = tool_def_name(tdef)
        if not is_valid_tool_definition(tdef):
            if name:
                malformed.append(name)
            continue
        if reg_set is not None and name not in reg_set:
            unregistered.append(name)
            continue
        if name not in by_name:
            by_name[name] = tdef
    return by_name, tuple(sorted(set(malformed))), tuple(sorted(set(unregistered)))


def resolve_required_in_catalog(
    required_names: Iterable[str],
    by_name: dict[str, dict[str, Any]],
    *,
    authorized_names: Iterable[str] | None = None,
    registered_names: Iterable[str] | None = None,
    malformed_names: Iterable[str] = (),
    unregistered_names: Iterable[str] = (),
) -> tuple[str, ...]:
    """Intersect required names with ``by_name`` and fail closed on missing
    authorized required definitions or uncallable required tools."""
    ordered_required: list[str] = []
    seen_req: set[str] = set()
    for raw in required_names:
        n = str(raw or "").strip()
        if n and n not in seen_req:
            ordered_required.append(n)
            seen_req.add(n)

    malformed_set = set(malformed_names)
    unregistered_set = set(unregistered_names)
    reg_set = (
        {str(n).strip() for n in registered_names if str(n).strip()}
        if registered_names is not None
        else None
    )

    bad_malformed = sorted(seen_req & malformed_set)
    bad_unregistered: set[str] = set()
    missing_defs: set[str] = set()

    if authorized_names is not None:
        auth_set = {str(n).strip() for n in authorized_names if str(n).strip()}
        expected = seen_req & auth_set
        for name in sorted(expected):
            if name in malformed_set:
                continue
            if reg_set is not None and name not in reg_set:
                bad_unregistered.add(name)
            elif name not in by_name:
                missing_defs.add(name)
    elif reg_set is not None:
        bad_unregistered |= seen_req & unregistered_set

    if missing_defs or bad_unregistered or bad_malformed:
        raise MissingRequiredToolDefinitionError(
            missing_definitions=missing_defs,
            unregistered_tools=bad_unregistered,
            malformed_definitions=bad_malformed,
        )

    return tuple(n for n in ordered_required if n in by_name)


def assert_required_within_cap(
    required_in_catalog: Iterable[str],
    cap: int,
) -> tuple[str, ...]:
    """Fail closed with ``OperationalCoreCapacityError`` if required > cap."""
    unique_required = tuple(dict.fromkeys(str(n) for n in required_in_catalog if str(n)))
    if len(unique_required) > cap:
        op_in_union = [n for n in unique_required if n in OPERATIONAL_CORE_TOOL_SET]
        raise OperationalCoreCapacityError(
            required_names=unique_required,
            cap=cap,
            operational_names=op_in_union,
        )
    return unique_required


def validate_operational_definitions(definitions, *, role: str, scope: str):
    """Verify native operational availability at the real authorized catalog boundary."""
    if scope not in {'chat', 'code'}:
        return definitions
    from core.tools.simple_tools import _TOOL_HANDLERS
    from core.tools.tool_scoping import allowed_tool_names
    authorized = allowed_tool_names(
        role=role, scope=scope, all_names=set(OPERATIONAL_CORE_TOOL_NAMES),
    )
    registered = {name for name in authorized if callable(_TOOL_HANDLERS.get(name))}
    by_name, malformed, _ = index_catalog_definitions(definitions)
    resolve_required_in_catalog(
        OPERATIONAL_CORE_TOOL_NAMES, by_name, authorized_names=authorized,
        registered_names=registered, malformed_names=malformed,
    )
    return definitions
