"""Focused tests for the guaranteed operational native core slice.

Covers:
- Exact operational core set and preservation of existing safety/lazy/agent-contract tools.
- Mandatory catalog intersection without granting role/scope permissions.
- Closed errors for missing/malformed/unregistered authorized required definitions.
- Typed capacity error (no silent cap58 bump, no demotion, no mandatory truncation).
- Union/saturation and deterministic optional trim on both synthetic and actual definitions.
- Survival across cold/old pin, pin disabled, no SID, unified disabled, router
  disabled/exception/low-confidence/fallback, and compaction.
- Determinism independent of inbox content and sorted residual set iterations.
- Authority downgrade pruning stale forbidden names + read-only warmer guarantee.
"""
from __future__ import annotations

import types

import pytest

import core.services.session_tool_pin as STP
import core.services.turens_vaerktoejer as tv
import core.tools.copilot_tool_pruning as ctp
from core.tools.operational_core_tools import (
    MissingRequiredToolDefinitionError,
    OPERATIONAL_CORE_TOOL_NAMES,
    OPERATIONAL_CORE_TOOL_SET,
    OperationalCoreCapacityError,
    OperationalCoreError,
)
from core.tools.simple_tools import get_tool_definitions


EXPECTED_OPERATIONAL_CORE = (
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


def _tdef(name: str) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": f"tool {name}",
            "parameters": {"type": "object", "properties": {}},
        },
    }


def _names(defs: list[dict]) -> list[str]:
    return [str((d.get("function") or d).get("name") or "") for d in defs]


@pytest.fixture
def pin_state(monkeypatch):
    store: dict = {}
    monkeypatch.setattr(
        "core.runtime.db.get_runtime_state_value",
        lambda k, d=None: store.get(k, d),
    )
    monkeypatch.setattr(
        "core.runtime.db.set_runtime_state_value",
        lambda k, v: store.__setitem__(k, v),
    )
    monkeypatch.setattr(STP, "_compact_epoch", lambda _sid: 1)
    return store


def test_operational_core_set_and_preserved_existing_guarantees():
    assert OPERATIONAL_CORE_TOOL_NAMES == EXPECTED_OPERATIONAL_CORE
    assert ctp.VISIBLE_MAX_TOOLS == 67
    assert set(ctp.REQUIRED_LAZY_TOOL_NAMES) <= ctp.TIER_1_ALWAYS_ON
    assert set(ctp.SAFETY_FLOOR) <= ctp.TIER_1_ALWAYS_ON
    assert OPERATIONAL_CORE_TOOL_SET <= ctp.TIER_1_ALWAYS_ON
    req = set(ctp.required_native_tool_names())
    assert set(ctp.REQUIRED_LAZY_TOOL_NAMES) <= req
    assert set(ctp.SAFETY_FLOOR) <= req
    assert OPERATIONAL_CORE_TOOL_SET <= req
    assert set(ctp.agent_contract_pinned()) <= req


def test_catalog_intersection_never_grants_unauthorized_tools(pin_state, monkeypatch):
    # Member Chat-like catalog: only 3 inbox tools + recall, no schedulers or bash.
    member_catalog = [
        _tdef("recall"),
        _tdef("inbox"),
        _tdef("inbox_done"),
        _tdef("inbox_drop"),
    ]
    monkeypatch.setattr(
        "core.runtime.settings.load_settings",
        lambda: types.SimpleNamespace(
            visible_tools_unified=True,
            session_tool_pin_enabled=True,
        ),
    )
    monkeypatch.setattr(
        "core.services.tool_router.select_tools",
        lambda **_kw: types.SimpleNamespace(
            fallback_used=False,
            selected_names=["recall", "bash", "schedule_recurring", "schedule_task"],
        ),
    )

    pruned = ctp.select_tools_for_visible(member_catalog, user_message="test")
    pruned_names = set(_names(pruned))
    assert {"inbox", "inbox_done", "inbox_drop"} <= pruned_names
    assert not (
        {"bash", "schedule_recurring", "routine_change", "schedule_self_wakeup",
         "cancel_self_wakeup", "schedule_task", "cancel_task", "inbox_ack"}
        & pruned_names
    )

    turn_defs = tv.vaerktoejer_for_turen(
        member_catalog, user_message="hej", session_id="member-chat-1",
    )
    turn_names = set(_names(turn_defs))
    assert {"inbox", "inbox_done", "inbox_drop"} <= turn_names
    assert turn_names <= {"recall", "inbox", "inbox_done", "inbox_drop", "call_loaded_tool"}
    assert not ({"bash", "schedule_recurring", "schedule_task"} & set(STP.get_pinned("member-chat-1")))


def test_closed_errors_for_missing_malformed_and_unregistered_required_tools(pin_state, monkeypatch):
    catalog = [_tdef("inbox"), _tdef("inbox_done"), _tdef("optional_extra")]

    # 1. Missing authorized required definition fails closed across pruner and materializer.
    with pytest.raises(MissingRequiredToolDefinitionError) as exc_info:
        ctp.select_tools_for_visible(
            catalog,
            authorized_names={"inbox", "inbox_done", "inbox_drop"},
        )
    assert exc_info.value.missing_definitions == ("inbox_drop",)

    monkeypatch.setattr(
        "core.runtime.settings.load_settings",
        lambda: types.SimpleNamespace(visible_tools_unified=True, session_tool_pin_enabled=True),
    )
    with pytest.raises(MissingRequiredToolDefinitionError) as exc_info_tv:
        tv.vaerktoejer_for_turen(
            catalog,
            user_message="hej",
            session_id="closed-err-1",
            authorized_names={"inbox", "inbox_done", "schedule_recurring"},
        )
    assert exc_info_tv.value.missing_definitions == ("schedule_recurring",)

    # 2. Unregistered optional tool is stripped (never falsely advertised); unregistered required fails closed.
    out = ctp.select_tools_for_copilot(
        catalog,
        max_tools=10,
        registered_names={"inbox", "inbox_done"},
    )
    assert _names(out) == ["inbox", "inbox_done"]

    with pytest.raises(MissingRequiredToolDefinitionError) as exc_unreg:
        ctp.select_tools_for_copilot(
            catalog,
            max_tools=10,
            registered_names={"inbox"},
        )
    assert exc_unreg.value.unregistered_tools == ("inbox_done",)

    # 3. Malformed definition for a required tool fails closed and is never advertised.
    malformed_catalog = [
        _tdef("inbox"),
        {"type": "function", "function": {"name": "inbox_done", "parameters": "invalid"}},
    ]
    with pytest.raises(MissingRequiredToolDefinitionError) as exc_mal:
        ctp.select_tools_for_copilot(malformed_catalog, max_tools=10)
    assert exc_mal.value.malformed_definitions == ("inbox_done",)


def test_capacity_error_and_saturation_and_deterministic_optional_trim(monkeypatch):
    monkeypatch.setattr(ctp, "agent_contract_pinned", lambda: ())
    req_catalog = [_tdef(n) for n in EXPECTED_OPERATIONAL_CORE]
    optional = [_tdef(f"opt_{i:02d}") for i in range(15)]
    catalog = req_catalog + optional

    # Over-capacity (10 required > cap 8): typed capacity error, never truncates mandatory.
    with pytest.raises(OperationalCoreCapacityError) as exc_cap:
        ctp.select_tools_for_copilot(catalog, max_tools=8, stable_only=True)
    assert exc_cap.value.cap == 8
    assert exc_cap.value.required_count == 10
    assert exc_cap.value.overflow == 2
    assert set(exc_cap.value.operational_names) == set(EXPECTED_OPERATIONAL_CORE)

    # Exact saturation (10 required == cap 10): keeps all 10 required, 0 optional.
    sat = ctp.select_tools_for_copilot(catalog, max_tools=10, stable_only=True)
    assert _names(sat) == list(EXPECTED_OPERATIONAL_CORE)

    # Headroom (10 required < cap 14 < 25 total): deterministic optional trim + catalog order.
    trimmed_a = ctp.select_tools_for_copilot(
        catalog, user_message="urgent inbox item A", max_tools=14, stable_only=True,
    )
    trimmed_b = ctp.select_tools_for_copilot(
        catalog, user_message="totally different inbox item B", max_tools=14, stable_only=True,
    )
    assert len(trimmed_a) == 14
    assert set(EXPECTED_OPERATIONAL_CORE) <= set(_names(trimmed_a))
    assert trimmed_a == trimmed_b


def test_actual_definitions_union_saturation_and_cap67_behavior(monkeypatch):
    # Scoped actual definitions (chat / code) must fit cap 67 and include authorized operational core.
    for scope in ("chat", "code"):
        defs = get_tool_definitions(scope=scope)
        present_op = OPERATIONAL_CORE_TOOL_SET & set(_names(defs))
        out_a = ctp.select_tools_for_visible(defs, user_message="inbox payload alpha")
        out_b = ctp.select_tools_for_visible(defs, user_message="inbox payload beta")
        assert len(out_a) <= ctp.VISIBLE_MAX_TOOLS
        assert present_op <= set(_names(out_a))
        assert out_a == out_b

    # Full actual definitions:
    full_defs = get_tool_definitions()
    full_names = set(_names(full_defs)) | {"call_loaded_tool"}

    # 1. With agent contract OFF, union fits under cap 67 and preserves all present required tools.
    monkeypatch.setattr(ctp, "agent_contract_pinned", lambda: ())
    req_off = set(ctp.required_native_tool_names()) & full_names
    assert len(req_off) <= ctp.VISIBLE_MAX_TOOLS
    vis_off = ctp.select_tools_for_visible(full_defs, user_message="hej")
    assert len(vis_off) == ctp.VISIBLE_MAX_TOOLS
    assert req_off <= set(_names(vis_off))

    # 2. With 10 agent contract tools ON, the required union (67) fits the raised cap
    #    exactly; overflow is forced explicitly with a one-slot-smaller cap.
    from core.tools.agent_contract_tools import CONTRACT_TOOL_NAMES

    full_with_contract = list(full_defs)
    existing_full_names = set(_names(full_with_contract))
    for cname in CONTRACT_TOOL_NAMES:
        if cname not in existing_full_names:
            full_with_contract.append(_tdef(cname))
    monkeypatch.setattr(ctp, "agent_contract_pinned", lambda: tuple(CONTRACT_TOOL_NAMES))
    req_on = set(ctp.required_native_tool_names()) & (set(_names(full_with_contract)) | {"call_loaded_tool"})
    assert len(req_on) <= ctp.VISIBLE_MAX_TOOLS
    overflow_cap = len(req_on) - 1
    with pytest.raises(OperationalCoreCapacityError) as exc_on:
        ctp.select_tools_for_visible(
            full_with_contract, user_message="hej", max_tools=overflow_cap,
        )
    assert exc_on.value.cap == overflow_cap
    assert exc_on.value.required_count == len(req_on)

    # 3. Same full+contract catalog fits under Copilot 128 cap deterministically.
    cop_a = ctp.select_tools_for_copilot(
        full_with_contract, user_message="msg 1", max_tools=ctp.MAX_TOOLS, stable_only=True,
    )
    cop_b = ctp.select_tools_for_copilot(
        full_with_contract, user_message="msg 2", max_tools=ctp.MAX_TOOLS, stable_only=True,
    )
    assert len(cop_a) == ctp.MAX_TOOLS
    assert (req_on - {"call_loaded_tool"}) <= set(_names(cop_a))
    assert cop_a == cop_b


def test_operational_core_survives_all_pin_router_sid_and_compaction_modes(pin_state, monkeypatch):
    monkeypatch.setattr(ctp, "agent_contract_pinned", lambda: ())
    catalog = (
        [_tdef(n) for n in EXPECTED_OPERATIONAL_CORE]
        + [_tdef("recall"), _tdef("read_file"), _tdef("bash")]
        + [_tdef(f"extra_{i:02d}") for i in range(60)]
    )
    expected_op = set(EXPECTED_OPERATIONAL_CORE)

    # Helper to toggle settings cleanly
    def set_flags(*, unified: bool = True, pin_on: bool = True) -> None:
        monkeypatch.setattr(
            "core.runtime.settings.load_settings",
            lambda: types.SimpleNamespace(
                visible_tools_unified=unified,
                session_tool_pin_enabled=pin_on,
            ),
        )

    set_flags(unified=True, pin_on=True)

    # 1. Cold pin (normal router omits operational core)
    monkeypatch.setattr(
        "core.services.tool_router.select_tools",
        lambda **_kw: types.SimpleNamespace(fallback_used=False, selected_names=["extra_01"]),
    )
    cold = tv.vaerktoejer_for_turen(catalog, user_message="cold", session_id="s-cold")
    assert expected_op <= set(_names(cold))

    # 2. Old pin (pre-existing pin without any operational core tools)
    STP.pin("s-old", ["extra_02", "extra_03"])
    old = tv.vaerktoejer_for_turen(catalog, user_message="old", session_id="s-old")
    assert expected_op <= set(_names(old))
    assert {"extra_02", "extra_03"} <= set(_names(old))

    # 3. Pin disabled
    set_flags(unified=True, pin_on=False)
    pin_off = tv.vaerktoejer_for_turen(catalog, user_message="pin-off", session_id="s-pin-off")
    assert expected_op <= set(_names(pin_off))
    assert STP.get_pinned("s-pin-off") == []

    # 4. No SID
    set_flags(unified=True, pin_on=True)
    no_sid = tv.vaerktoejer_for_turen(catalog, user_message="no-sid", session_id=None)
    assert expected_op <= set(_names(no_sid))
    empty_sid = tv.vaerktoejer_for_turen(catalog, user_message="empty-sid", session_id="")
    assert expected_op <= set(_names(empty_sid))

    # 5. Unified disabled (router disabled via killswitch)
    set_flags(unified=False, pin_on=True)
    unified_off = tv.vaerktoejer_for_turen(catalog, user_message="u-off", session_id="s-uoff")
    assert expected_op <= set(_names(unified_off))
    set_flags(unified=True, pin_on=True)

    # 6. Router fallback_used=True
    monkeypatch.setattr(
        "core.services.tool_router.select_tools",
        lambda **_kw: types.SimpleNamespace(fallback_used=True, selected_names=[]),
    )
    fb = tv.vaerktoejer_for_turen(catalog, user_message="fb", session_id="s-fb")
    assert expected_op <= set(_names(fb))

    # 7. Router low-confidence / empty selection (fallback_used=False, selected_names=[])
    monkeypatch.setattr(
        "core.services.tool_router.select_tools",
        lambda **_kw: types.SimpleNamespace(fallback_used=False, selected_names=[]),
    )
    low_conf = tv.vaerktoejer_for_turen(catalog, user_message="low", session_id="s-low")
    assert expected_op <= set(_names(low_conf))

    # 8. Router exception
    monkeypatch.setattr(
        "core.services.tool_router.select_tools",
        lambda **_kw: (_ for _ in ()).throw(RuntimeError("router down")),
    )
    exc_fb = tv.vaerktoejer_for_turen(catalog, user_message="err", session_id="s-err")
    assert expected_op <= set(_names(exc_fb))

    # 9. Compaction releases old pin; operational core survives on next turn
    monkeypatch.setattr(
        "core.services.tool_router.select_tools",
        lambda **_kw: types.SimpleNamespace(fallback_used=False, selected_names=["extra_09"]),
    )
    tv.vaerktoejer_for_turen(catalog, user_message="pre-compact", session_id="s-comp")
    monkeypatch.setattr(STP, "_compact_epoch", lambda _sid: 2)
    assert STP.get_pinned("s-comp") == []
    post_comp = tv.vaerktoejer_for_turen(catalog, user_message="post-compact", session_id="s-comp")
    assert expected_op <= set(_names(post_comp))
    assert "extra_09" in _names(post_comp)


def test_deterministic_full_ordered_array_and_sorted_residual_sets(pin_state, monkeypatch):
    monkeypatch.setattr(ctp, "agent_contract_pinned", lambda: ())
    catalog = [_tdef(n) for n in EXPECTED_OPERATIONAL_CORE] + [_tdef(f"opt_{i:02d}") for i in range(60)]
    monkeypatch.setattr(
        "core.runtime.settings.load_settings",
        lambda: types.SimpleNamespace(visible_tools_unified=True, session_tool_pin_enabled=True),
    )
    monkeypatch.setattr(
        "core.services.tool_router.select_tools",
        lambda user_message="", **_kw: types.SimpleNamespace(
            fallback_used=False,
            selected_names=["opt_05", "opt_01"] if "first" in user_message else ["opt_40", "opt_30"],
        ),
    )

    # Once pinned, completely different inbox contents produce byte-identical full ordered arrays.
    first = tv.vaerktoejer_for_turen(catalog, user_message="first inbox message", session_id="s-det")
    second = tv.vaerktoejer_for_turen(catalog, user_message="inbox: buy milk & pay rent", session_id="s-det")
    third = tv.vaerktoejer_for_turen(catalog, user_message="inbox: urgent server alert", session_id="s-det")
    assert first == second == third
    assert tv.vaerktoejer_for_session(catalog, session_id="s-det") == first

    # Residual injected tools in `_filtrer` are emitted in sorted deterministic order.
    base = [_tdef("alpha"), _tdef("beta")]
    injected = [_tdef("z_injected"), _tdef("a_injected"), _tdef("m_injected")]
    filtered = tv._filtrer(
        base,
        {"beta", "z_injected", "a_injected", "m_injected", "alpha"},
        injected,
    )
    assert _names(filtered) == ["alpha", "beta", "a_injected", "m_injected", "z_injected"]


def test_authority_change_prunes_forbidden_stale_pin_and_warmer_is_readonly(pin_state, monkeypatch):
    monkeypatch.setattr(ctp, "agent_contract_pinned", lambda: ())
    owner_catalog = [
        _tdef("inbox"),
        _tdef("inbox_done"),
        _tdef("inbox_drop"),
        _tdef("schedule_recurring"),
        _tdef("bash"),
        _tdef("owner_secret"),
    ]
    member_catalog = [
        _tdef("inbox"),
        _tdef("inbox_done"),
        _tdef("inbox_drop"),
    ]
    monkeypatch.setattr(
        "core.runtime.settings.load_settings",
        lambda: types.SimpleNamespace(visible_tools_unified=True, session_tool_pin_enabled=True),
    )
    monkeypatch.setattr(
        "core.services.tool_router.select_tools",
        lambda **_kw: types.SimpleNamespace(
            fallback_used=False,
            selected_names=["owner_secret", "bash", "inbox"],
        ),
    )

    # Read-only warmer must never create a pin on a cold session.
    assert tv.vaerktoejer_for_session(owner_catalog, session_id="s-auth") is None
    assert STP.get_pinned("s-auth") == []

    # Turn 1 under owner authority pins owner tools.
    t1 = tv.vaerktoejer_for_turen(owner_catalog, user_message="owner", session_id="s-auth")
    assert {"owner_secret", "bash", "schedule_recurring", "inbox"} <= set(_names(t1))
    assert "owner_secret" in STP.get_pinned("s-auth")

    # Read-only warmer under downgraded member catalog must NOT emit forbidden old names
    # and must NOT mutate the stored pin.
    pin_before_warmer = list(STP.get_pinned("s-auth"))
    warmer_downgraded = tv.vaerktoejer_for_session(member_catalog, session_id="s-auth")
    assert warmer_downgraded is not None
    warmer_names = set(_names(warmer_downgraded))
    assert {"inbox", "inbox_done", "inbox_drop"} <= warmer_names
    assert not ({"owner_secret", "bash", "schedule_recurring"} & warmer_names)
    assert STP.get_pinned("s-auth") == pin_before_warmer

    # Turn 2 under downgraded member catalog must not emit OR retain forbidden old names in pin.
    t2 = tv.vaerktoejer_for_turen(member_catalog, user_message="member", session_id="s-auth")
    t2_names = set(_names(t2))
    assert {"inbox", "inbox_done", "inbox_drop"} <= t2_names
    assert not ({"owner_secret", "bash", "schedule_recurring"} & t2_names)
    assert not ({"owner_secret", "bash", "schedule_recurring"} & set(STP.get_pinned("s-auth")))

    # Complete authority shift (disjoint catalog) also drops stale pin cleanly without leaking.
    disjoint_catalog = [_tdef("only_new_tool")]
    STP.pin("s-disjoint", ["owner_secret", "bash"])
    assert tv.vaerktoejer_for_session(disjoint_catalog, session_id="s-disjoint") is None
    assert STP.get_pinned("s-disjoint") == ["bash", "owner_secret"]
    monkeypatch.setattr(
        "core.services.tool_router.select_tools",
        lambda **_kw: types.SimpleNamespace(fallback_used=False, selected_names=["only_new_tool"]),
    )
    t3 = tv.vaerktoejer_for_turen(disjoint_catalog, user_message="new", session_id="s-disjoint")
    assert "only_new_tool" in _names(t3)
    assert not ({"owner_secret", "bash"} & set(_names(t3)))
    assert STP.get_pinned("s-disjoint") == ["only_new_tool"]


def test_operational_core_capacity_error_not_swallowed_by_materializer(pin_state, monkeypatch):
    # When fallback to visible pruner hits capacity overflow, materializer propagates closed error.
    from core.tools.agent_contract_tools import CONTRACT_TOOL_NAMES

    full_defs = list(get_tool_definitions())
    existing = set(_names(full_defs))
    for cname in CONTRACT_TOOL_NAMES:
        if cname not in existing:
            full_defs.append(_tdef(cname))
    monkeypatch.setattr(ctp, "agent_contract_pinned", lambda: tuple(CONTRACT_TOOL_NAMES))
    monkeypatch.setattr(
        "core.runtime.settings.load_settings",
        lambda: types.SimpleNamespace(visible_tools_unified=False, session_tool_pin_enabled=True),
    )
    # Loftet (67) matcher nu den kraevede union praecis, saa overflow fremtvinges ved
    # at kalde pruneren med et loft paa én plads — der er altid flere kraevede end det,
    # saa kapacitetsfejlen er aegte og ikke en stub.
    _orig_select = ctp.select_tools_for_visible
    monkeypatch.setattr(
        ctp, "select_tools_for_visible",
        lambda *a, **kw: _orig_select(*a, **{**kw, "max_tools": 1}),
    )

    with pytest.raises(OperationalCoreError) as exc_info:
        tv.vaerktoejer_for_turen(full_defs, user_message="hej", session_id="s-cap-closed")
    assert isinstance(exc_info.value, OperationalCoreCapacityError)
