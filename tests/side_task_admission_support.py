"""Real owner, mandate, queue, idle waker, reservations, claims and source receipts."""
from types import SimpleNamespace

import pytest

from tests import inbox_admission_support
from tests.test_side_task_inbox_adapter import bound_task, real_source_event

world = inbox_admission_support.world


@pytest.fixture
def lane(world, monkeypatch):
    from core.identity import owner_resolver
    from core.services import autonomous_side_task_dispatcher as dispatcher
    from core.services import inbox_idle_waker, inbox_source_adapters, visible_autonomous_run
    from core.services import run_event_log

    state = SimpleNamespace(code=world[3], chat=world[4], idle=True, accept=True, starts=[], charged=[])
    monkeypatch.setattr(run_event_log, "_RUNS", {})
    monkeypatch.setattr(inbox_source_adapters, "source_event", real_source_event)
    monkeypatch.setattr(dispatcher, "_daily_budget_allows", lambda: True)
    monkeypatch.setattr(dispatcher, "_idle_long_enough", lambda: state.idle)
    monkeypatch.setattr(dispatcher, "_note_daily_start", state.charged.append)
    for resolver in ("resolve_owner_target_session", "resolve_owner_app_session"):
        monkeypatch.setattr(owner_resolver, resolver, lambda *a, **k: pytest.fail("guessed a home"))

    def transport(text, **kw):
        run = f"synthetic-{len(state.starts)}"
        state.starts.append(dict(text=text, run=run, **kw))
        if not state.accept:
            return False
        identity = dict(visible_run_id=run, session_id=kw["session_id"])
        assert kw["required_admission"](**identity)
        kw["started_callback"](**identity)
        return True

    monkeypatch.setattr(visible_autonomous_run, "start_autonomous_run", transport)
    state.task = lambda **kwargs: bound_task(world, **kwargs)[0]
    state.wake = lambda: inbox_idle_waker.vaek_paa_aabne_poster(bruger_id="owner", _nexus_checked=True)

    def post(task_id):
        rows = [p for p in world[1].liste(bruger_id="owner", kun_aabne=False, maks=100)
                if p["task_id"] == task_id]
        assert len(rows) == 1
        return rows[0]

    state.post = post
    return state
