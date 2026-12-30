"""Central-styret injektions-register (ændrings-drevet indre liv, spec 2026-07-05).

Centralen vedligeholder indre-livs-sektioner i BAGGRUNDEN: en refresh-motor (cadence,
runtime-proces) genberegner kun BESKIDTE enheder og skriver deres tekst durabelt.
Prompt-assembly (api-proces) LÆSER den cachede tekst — komponerer aldrig. Ét sted alt
flyder igennem: Centralen afgør hvornår en sektion har ændret sig materielt.

Self-safe: kaster ALDRIG. read_injection falder tilbage til tom streng.
"""
from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass
from typing import Any, Callable

_CACHE_PREFIX = "injection:cache:"   # + key → {"text", "composed_at", "source_snapshot"}
_LIVE_PREFIX = "injection:live:"     # + key → bool (rollback-flag; default False = direkte build)


@dataclass
class InjectionUnit:
    key: str
    source_nerves: tuple[str, ...]
    threshold: float
    max_age_s: float
    compose_fn: Callable[[], str]
    priority: int = 50


_REGISTRY: dict[str, InjectionUnit] = {}


def _kv_get(key: str, default: Any) -> Any:
    try:
        from core.runtime.db_core import get_runtime_state_value
        v = get_runtime_state_value(key, default)
        return v if v is not None else default
    except Exception:
        return default


def _kv_set(key: str, value: Any) -> None:
    try:
        from core.runtime.db_core import set_runtime_state_value
        set_runtime_state_value(key, value)
    except Exception:
        pass


def register(unit: InjectionUnit) -> None:
    _REGISTRY[unit.key] = unit


def registered_keys() -> list[str]:
    return list(_REGISTRY)


COGNITIVE_MAX_AGE_S = 180.0


def _owner_binding(*, reader: bool) -> str | None:
    """Bind the owner-only producer to the owner and epoch *before* composition."""
    try:
        from core.identity import users, workspace_context as wc
        from core.services.prompt_owner_cache_epoch import owner_prompt_cache_epoch

        owner = users.get_owner()
        if not owner or not owner.discord_id or not owner.workspace:
            return None
        # The cadence producer normally runs without a request principal.
        if reader or wc.current_user_id() or wc.current_role():
            if wc.current_user_id() != owner.discord_id or wc.current_workspace_name() != owner.workspace:
                return None
            if wc.current_role() != "owner":
                from core.services.visible_runs_sections.recovery_context import verified_recovery_reader
                if not reader or wc.current_role() or not verified_recovery_reader():
                    return None
        epoch = owner_prompt_cache_epoch(owner.discord_id)
        if epoch is None:
            return None
        return hashlib.sha256(repr((owner.discord_id, owner.workspace, epoch)).encode()).hexdigest()
    except Exception:  # Unverified context cannot supply the shared owner snapshot.
        return None


def _cognitive_read(blob: Any) -> tuple[str, str]:
    if not blob:
        return "", "missing"
    if not isinstance(blob, dict):
        return "", "invalid"
    stamp = blob.get("composed_at")
    if not isinstance(stamp, (float, int)):
        return "", "invalid"
    if not 0 <= time.time() - stamp <= COGNITIVE_MAX_AGE_S:
        return "", "expired"
    binding = _owner_binding(reader=True) if blob.get("owner_binding") else None
    if not binding:
        return "", "unverified"
    if blob["owner_binding"] != binding:
        return "", "binding_changed"
    if not isinstance(blob.get("text"), str) or not blob["text"].strip():
        return "", "invalid"
    return blob["text"], "hit"


def read_injection(key: str) -> str:
    """Hot-path (api-proces): læs den cachede injektions-tekst. ALDRIG et compose-kald.
    Tom streng hvis aldrig komponeret → assembly blokerer aldrig på et indre-livs-kald."""
    if key == "cognitive_state":
        start = time.perf_counter()
        text, outcome = _cognitive_read(_kv_get(_CACHE_PREFIX + key, {}))
        try:
            from core.services.prompt_assembly_runtime import visible_prompt_assembly_active
            if visible_prompt_assembly_active():
                logging.getLogger(__name__).info(
                    "prompt-cognitive-read outcome=%s ms=%.2f", outcome, 1000 * (time.perf_counter() - start),
                )
        except Exception:  # Telemetry cannot suppress an authorized read.
            return text
        return text
    blob = _kv_get(_CACHE_PREFIX + key, {})
    if not isinstance(blob, dict):
        return ""
    return str(blob.get("text") or "")


def _nerve_latest(nerve: str) -> float | None:
    """Seneste værdi for 'cluster:nerve' fra central_timeseries. None hvis ukendt.
    Kører i runtime-procesen hvor de kognitive nerver produceres."""
    try:
        from core.services import central_timeseries as ts
        entry = ts.snapshot().get(nerve) or {}
        v = entry.get("latest")
        return float(v) if v is not None else None
    except Exception:
        return None


def is_dirty(unit: InjectionUnit, now: float) -> bool:
    """Beskidt hvis: aldrig komponeret, over max-alder, ELLER en kilde-nerve flyttet > tærskel."""
    blob = _kv_get(_CACHE_PREFIX + unit.key, {})
    if not isinstance(blob, dict) or not blob.get("composed_at"):
        return True
    if unit.key == "cognitive_state" and (
        not blob.get("owner_binding") or blob["owner_binding"] != _owner_binding(reader=False)
    ):
        return True
    try:
        if now - float(blob["composed_at"]) > unit.max_age_s:
            return True
    except Exception:
        return True
    snap = blob.get("source_snapshot") or {}
    for nerve in unit.source_nerves:
        cur = _nerve_latest(nerve)
        if cur is None:
            continue
        prev = snap.get(nerve)
        if prev is None:
            return True
        try:
            if abs(cur - float(prev)) > unit.threshold:
                return True
        except Exception:
            return True
    return False


def refresh_unit(unit: InjectionUnit, now: float) -> None:
    """Genberegn ÉN enhed (det tunge LLM/subsystem-kald — OFF hot-path) og skriv durabelt."""
    binding = _owner_binding(reader=False) if unit.key == "cognitive_state" else None
    if unit.key == "cognitive_state" and not binding:
        return
    # Never label old text with newer input values. The cadence will retry
    # a changed source, without making the foreground consume a mixed snapshot.
    before = {n: _nerve_latest(n) for n in unit.source_nerves} if binding else {}
    text = unit.compose_fn() or ""
    if binding and _owner_binding(reader=False) != binding:
        return
    after = {n: _nerve_latest(n) for n in unit.source_nerves}
    if binding:
        if before != after or not text:
            return
        previous = _kv_get(_CACHE_PREFIX + unit.key, {})
        if isinstance(previous, dict) and float(previous.get("composed_at") or 0) > now:
            return
    snap = {nerve: v for nerve, v in after.items() if v is not None}
    _kv_set(_CACHE_PREFIX + unit.key, {
        "text": str(text), "composed_at": float(now), "source_snapshot": snap,
        **({"owner_binding": binding} if binding else {}),
    })


def refresh_dirty(now: float | None = None) -> int:
    """Kaldes fra Centralens cadence: refresh alle beskidte enheder. Self-safe pr. enhed.
    Returnerer antal genberegnede (til observabilitet)."""
    if now is None:
        now = time.time()
    n = 0
    for unit in sorted(_REGISTRY.values(), key=lambda u: u.priority):
        try:
            if is_dirty(unit, now):
                refresh_unit(unit, now)
                n += 1
        except Exception:
            continue
    return n


def injection_live(key: str) -> bool:
    """Er denne enhed 'live' (hot-path læser cached) eller rullet tilbage (direkte build)?
    Default FALSE → sikker: uændret adfærd indtil vi eksplicit flipper enheden live."""
    return bool(_kv_get(_LIVE_PREFIX + key, False))


def set_injection_live(key: str, live: bool) -> None:
    _kv_set(_LIVE_PREFIX + key, bool(live))
