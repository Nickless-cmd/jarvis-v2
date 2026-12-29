"""The browser can be stopped without unlocking manual input or sharing content."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import Mock
import json
import time

import pytest

from core.browser import activity, handoff as h
from core.runtime import state_store


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)


def test_stop_blocks_both_sides_across_reconnect_and_needs_manual_take():
    with h.panel("a") as view:
        queued = h.agent_command(lambda _: 1)
        stopped = view.change("stop", view.version)
        assert stopped["mode"] == "stopped"
        with pytest.raises(h.BrowserPaused):
            queued(None)
        with pytest.raises(h.BrowserPaused):
            view.command(lambda _: 1, view.version)(None)
    with pytest.raises(h.BrowserPaused), h.panel("b"):
        pytest.fail()
    with h.panel("a") as view:
        assert view.ready()["mode"] == "stopped"
        with pytest.raises(h.BrowserPaused):
            h.agent_command(lambda _: 2)
        with pytest.raises(h.BrowserPaused):
            view.change("release", view.version)
        with pytest.raises(h.BrowserPaused):
            view.change("take", stopped["version"])
        assert view.change("take", view.version)["mode"] == "user"
        assert view.command(lambda _: 3, view.version)(None) == 3
        assert view.change("release", view.version)["mode"] == "agent"


def test_stop_while_target_is_resolving_never_dispatches_click():
    waiting, resume = Event(), Event()
    def locate(timeout):
        waiting.set()
        assert resume.wait(3)
    locator = Mock()
    locator.bounding_box.side_effect = locate
    def click(ctx):
        activity.target(ctx, locator, "click").click()
    with h.panel("a") as view, ThreadPoolExecutor(2) as pool:
        running = pool.submit(h.agent_command(click), Mock())
        assert waiting.wait(2)
        stop = pool.submit(view.change, "stop", view.version)
        for _ in range(100):
            if h._read()[1]:
                break
            time.sleep(.005)
        assert h._read()[1] == "a"
        assert not stop.done()
        resume.set()
        assert stop.result(2)["mode"] == "stopped"
        with pytest.raises(h.BrowserPaused):
            running.result(2)
        locator.click.assert_not_called()


def test_only_coordinates_are_broadcast_and_old_events_are_discarded():
    ctx = Mock()
    ctx.page.url = "private"
    ctx.page.viewport_size = {"width": 400, "height": 200}
    ctx.all_pages.return_value = [ctx.page]
    locator = Mock()
    locator.bounding_box.return_value = {"x": 180, "y": 40, "width": 40, "height": 20}
    def fill(ctx):
        activity.target(ctx, locator, "type").fill("private")
    with h.panel("a") as view, activity.listener() as sock:
        assert sock is not None
        sock.settimeout(1)
        h.agent_command(activity.track("type", fill))(ctx)
        raw = [sock.recv(512) for _ in range(3)]
        assert b"private" not in b"".join(raw)
        events = [view.event(r) for r in raw]
        assert [e["phase"] for e in events] == ["busy", "busy", "done"]
        assert events[1]["point"] == {"tab": 0, "x": .5, "y": .25}
        view.change("take", view.version)
        assert view.event(raw[1]) is None
        view.change("release", view.version)
        assert view.event(raw[1]) is None


@pytest.mark.parametrize("data", [
    [[], "busy", None], ["click", "busy", {"invalid": 2}],
    ["private", "done", None], ["click", "private", None], ["click", "busy", [0, -1, 0]],
    ["click", "busy", [True, 1, 1]], ["click", "busy", [0, float("nan"), .1]],
])
def test_bad_event_does_not_reach_panel(data):
    assert activity.decode(json.dumps(["initial", *data]).encode(), "initial", "v") is None


def test_disabled_button_cannot_fire_after_stop_even_if_already_located():
    from playwright.sync_api import TimeoutError as LookupTimeout
    from core.tools import browser_tools

    waiting, resume = Event(), Event()
    ctx = Mock()
    locator = ctx.page.locator.return_value
    def trial(*, timeout, trial=False):
        assert trial
        waiting.set()
        assert resume.wait(3)
        raise LookupTimeout("still disabled")
    locator.click.side_effect = trial
    def click(ctx):
        browser_tools.action_target(ctx, locator, "click", click=True).click()
    with h.panel("a") as view, ThreadPoolExecutor(2) as pool:
        running = pool.submit(h.agent_command(click), ctx)
        assert waiting.wait(2)
        stop = pool.submit(view.change, "stop", view.version)
        for _ in range(100):
            if h._read()[1]:
                break
            time.sleep(.005)
        assert h._read()[1] == "a"
        resume.set()
        assert stop.result(2)["mode"] == "stopped"
        with pytest.raises(h.BrowserPaused):
            running.result(2)
        locator.click.assert_called_once_with(trial=True, timeout=300)
