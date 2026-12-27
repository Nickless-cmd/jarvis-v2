"""Rutine-runs skal bære den RÅ oprindelse «routine» — ikke den normaliserede.

MÅLT 27/12-2026: hvert rutine-run kastede `RoutineFenceDenied:
routine_origin_mismatch` i first-pass-pumpen. Årsagen var at
`visible_autonomous_run.start_autonomous_run` lagde `normalize_origin(origin)`
på run-objektet, og `normalize_origin("routine")` kollapser ukendte navne til
«autonomous» (ORIGINS i autonomous_sessions.py indeholder ikke «routine»).
Pumpen satte så `set_run_identity(run.run_id, run.origin)` = «autonomous»,
mens den aktive rutine-fence kræver «routine» → mismatch.

Runnet blev alligevel gennemført (hovedkørslen bruger fence'ens egen
`run_identity_scope`), men first-pass faldt til TERMINAL_FALLBACK hver gang.
"""
from __future__ import annotations

import time
from types import SimpleNamespace


def test_normalize_origin_kollapser_routine_til_autonomous():
    """Fælden: ORIGINS kender ikke «routine», så normaliseringen ændrer værdien."""
    from core.services.autonomous_sessions import normalize_origin

    assert normalize_origin("routine") == "autonomous"


def test_rutine_run_baerer_raa_origin(monkeypatch):
    """Run-objektet skal have «routine», så pumpen og fence'en er enige."""
    from core.services import visible_runs as vr

    kaldt: list[object] = []

    def settings():
        return SimpleNamespace(
            primary_model_lane="visible", visible_model_provider="p",
            visible_model_name="m", autonomous_model_provider="ap",
            autonomous_model_name="am",
        )

    async def stream(run, **kw):
        kaldt.append(run)
        yield "frame"

    monkeypatch.setattr(vr, "load_settings", settings)
    monkeypatch.setattr(vr, "_stream_visible_run", stream)
    monkeypatch.setattr("core.identity.owner_resolver.owner_user_id",
                        lambda: "owner-42")
    monkeypatch.setattr("core.services.inbox_state.registrer_kilde",
                        lambda **k: {"status": "ok", "post": {}})
    monkeypatch.setattr("core.services.run_guard.blokeringsgrund",
                        lambda *a, **k: "")
    monkeypatch.setattr("core.services.routine_visible_fence.resolve_start_fence",
                        lambda **k: (None, ""))

    vr.start_autonomous_run(
        "rutine-test", session_id="routine-routine_test",
        origin="routine", force_user_id="owner-42",
    )
    deadline = time.time() + 5.0
    while time.time() < deadline and not kaldt:
        time.sleep(0.05)

    assert kaldt, "runnet blev aldrig startet"
    assert kaldt[0].origin == "routine", (
        f"runnet bærer den normaliserede origin: {kaldt[0].origin!r} — "
        "fence'en kræver «routine» og afviser i first-pass"
    )
