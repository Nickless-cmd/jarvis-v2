"""Ephemeral browser actions. No URLs, selectors, text, pixels or persistent log."""
from __future__ import annotations

import json
import os
import socket
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from core.runtime import state_store

_KINDS = {"navigate", "read", "click", "type", "submit", "screenshot", "tabs", "switch"}
ticket: ContextVar[str | None] = ContextVar("browser_ticket", default=None)


def _address():
    return str(state_store._STATE_DIR / "browser-activity.sock")


@contextmanager
def listener():
    """Only opened under the exclusive viewer lock. Telemetry is optional."""
    path = _address()
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    bound = False
    try:
        try:
            if Path(path).is_socket():
                os.unlink(path)
            sock.bind(path)
            bound = True
            os.chmod(path, 0o600)
            sock.setblocking(False)
        except OSError:
            yield None
        else:
            yield sock
    finally:
        sock.close()
        if bound:
            try:
                os.unlink(path)
            except OSError:  # The socket is closed. Next viewer removes any stale entry.
                pass


def _send(kind, phase, point=None):
    epoch = ticket.get()
    if epoch is None:
        return
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.setblocking(False)
            sock.sendto(json.dumps([epoch, kind, phase, point]).encode(), _address())
    except OSError:
        pass  # A disconnected/slow panel must never block a tool.


def decode(data: bytes, epoch: str, version: str) -> dict | None:
    """Allow only the current handoff generation and bounded public coordinates."""
    try:
        payload = json.loads(data)
    except (ValueError, RecursionError):  # Malformed telemetry is never browser input.
        return None
    if not isinstance(payload, list) or len(payload) != 4:
        return None
    token, kind, phase, point = payload
    if token != epoch or not isinstance(kind, str) or kind not in _KINDS or phase not in ("busy", "done", "error"):
        return None
    event = {"type": "activity", "version": version, "kind": kind, "phase": phase}
    if point is not None:
        if not isinstance(point, list) or len(point) != 3:
            return None
        tab, x, y = point
        if type(tab) is not int or tab < 0 or not all(type(n) in (float, int) and 0 <= n <= 1 for n in (x, y)):
            return None
        event["point"] = {"tab": tab, "x": x, "y": y}
    return event


def track(kind, fn):
    """Publish the outcome of an admitted tool without its arguments or result."""
    def run(ctx):
        _send(kind, "busy")
        try:
            result = fn(ctx)
        except Exception:
            _send(kind, "error")
            raise
        _send(kind, "done")
        return result
    return run


def _viewport(page):
    # A browser attached over CDP typically has no emulated viewport_size.
    if page.viewport_size:
        return page.viewport_size
    cdp = page.context.new_cdp_session(page)
    try:
        viewport = cdp.send("Page.getLayoutMetrics")["cssLayoutViewport"]
        return {"width": viewport["clientWidth"], "height": viewport["clientHeight"]}
    finally:
        cdp.detach()


def _box(locator, kind, click):
    # Poll the read-only lookup so Stop can interrupt a missing target. Never
    # retry the actual click, keystroke or form submission.
    from playwright.sync_api import TimeoutError as LookupTimeout
    from core.browser.handoff import check_active

    deadline = time.monotonic() + 10
    while True:
        check_active()
        try:
            if click:
                # A located button can still be disabled or obscured. Let
                # Playwright wait for actionability without dispatching input.
                locator.click(trial=True, timeout=300)
            if kind == "type":
                locator.wait_for(state="visible", timeout=300)
                if not locator.is_editable(timeout=300):
                    if time.monotonic() >= deadline:
                        raise LookupTimeout("Field did not become editable")
                    time.sleep(.05)
                    continue
            check_active()
            return locator.bounding_box(timeout=300)
        except LookupTimeout:
            if time.monotonic() >= deadline:
                raise


def target(ctx, locator, kind, *, click=False):
    """Report only a visible target centre. Recheck permission after locating."""
    from core.browser.handoff import check_active

    if ticket.get() is not None:
        box = _box(locator, kind, click)
        try:
            size = _viewport(ctx.page)
            if box and size:
                x = (box["x"] + box["width"] / 2) / size["width"]
                y = (box["y"] + box["height"] / 2) / size["height"]
                if 0 <= x <= 1 and 0 <= y <= 1:
                    _send(kind, "busy", (ctx.all_pages().index(ctx.page), round(x, 5), round(y, 5)))
        except Exception:
            pass  # Missing geometry cannot supply a pointer. The action has its own checks.
        check_active()
    return locator
