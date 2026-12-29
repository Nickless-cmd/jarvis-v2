"""One owner stream. Persist the pause across sockets, processes and restarts.

Only the authenticated panel may take/release control. The worker checks the
generation *again* after queueing. A takeover waits for an already executing
browser operation to finish and drops its result before acknowledging control.
No page data, tokens, input or frames are stored here.
"""
from __future__ import annotations

import fcntl
import json
import os
import secrets
from contextlib import contextmanager
from pathlib import Path

from core.browser import activity
from core.runtime import state_store


class BrowserPaused(RuntimeError):
    def __init__(self):
        super().__init__("Browseren er overtaget. Afvent at ejeren giver styringen tilbage.")


def _path(name: str) -> Path:
    return state_store._STATE_DIR / ("browser-" + name)


@contextmanager
def _lock(name: str, *, wait: bool = True):
    path = _path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            raise BrowserPaused() from None
        yield
    finally:
        os.close(fd)


def _state() -> tuple[str, str | None, bool]:
    try:
        raw = _path("handoff.json").read_text(encoding="utf-8")
    except FileNotFoundError:  # Før første overtagelse har browseren endnu ingen tilstandsfil.
        return "initial", None, False
    try:
        data = json.loads(raw)
        epoch, owner = data["epoch"], data["owner"]
    except (ValueError, KeyError, TypeError):
        raise BrowserPaused() from None
    if not isinstance(epoch, str) or not epoch or (owner is not None and (not isinstance(owner, str) or not owner)):
        raise BrowserPaused()
    stopped = data.get("stopped", False)
    if type(stopped) is not bool or (stopped and not owner):
        raise BrowserPaused()
    return epoch, owner, stopped


def _read() -> tuple[str, str | None]:
    return _state()[:2]


def check_active():
    """Reject operations interrupted while waiting for the page to become ready."""
    if _read() != (activity.ticket.get(), None):
        raise BrowserPaused()


def _write(owner: str | None, *, stopped: bool = False) -> str:
    epoch = secrets.token_hex(16)
    path = _path("handoff.json")
    tmp = path.with_suffix("." + epoch)
    with os.fdopen(os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as out:
        json.dump({"epoch": epoch, "owner": owner, "stopped": stopped}, out)
        out.flush()
        os.fsync(out.fileno())
    os.replace(tmp, path)
    return epoch


def agent_command(fn):
    """Wrap before submitting, execute inside the worker, across API/runtime."""
    ticket, owner = _read()
    if owner is not None:
        raise BrowserPaused()

    def guarded(ctx):
        with _lock("operation"):
            if _read() != (ticket, None):
                raise BrowserPaused()
            token = activity.ticket.set(ticket)
            try:
                result = fn(ctx)
            except Exception:
                if _read() != (ticket, None):
                    raise BrowserPaused() from None
                raise
            finally:
                activity.ticket.reset(token)
            if _read() != (ticket, None):
                raise BrowserPaused()
            return result
    return guarded


@contextmanager
def panel(owner: str):
    """Only one viewer may receive pages or supply input. No implicit handback."""
    if not owner:
        raise BrowserPaused()
    with _lock("viewer", wait=False):
        if _read()[1] not in (None, owner):
            raise BrowserPaused()
        view = Panel(owner)
        try:
            yield view
        finally:
            view.closed = True


class Panel:
    def __init__(self, owner: str):
        self.owner = owner
        self.closed = False
        self.version = secrets.token_hex(16)

    def ready(self):
        # A previous socket's worker may still be draining after disconnect.
        with _lock("transition"), _lock("operation"):
            return self.state()

    def state(self) -> dict:
        _, owner, stopped = _state()
        if self.closed or owner not in (None, self.owner):
            raise BrowserPaused()
        return {"type": "control", "mode": "stopped" if stopped else "user" if owner == self.owner else "agent",
                "version": self.version, "canStop": True}

    def event(self, data: bytes):
        """Drop activity while the panel is stopped, closed or controlled manually."""
        version = self.version
        epoch, owner = _read()
        if not self.closed and owner is None:
            return activity.decode(data, epoch, version)

    def change(self, action: str, version: str) -> dict:
        if self.closed or version != self.version:
            raise BrowserPaused()
        with _lock("transition"):
            if self.closed or version != self.version:
                raise BrowserPaused()
            _, current, stopped = _state()
            if (action in ("take", "stop") and current is None) or (action == "take" and stopped and current == self.owner):
                # Close admission first. The operation lock drains other processes.
                _write(self.owner, stopped=action == "stop")
                with _lock("operation"):
                    pass
            elif action == "release" and current == self.owner and not stopped:
                with _lock("operation"):
                    if self.closed:
                        raise BrowserPaused()
                    _write(None)
            else:
                raise BrowserPaused()
            self.version = secrets.token_hex(16)
            return self.state()

    def command(self, fn, version: str):
        def guarded(ctx):
            with _lock("operation"):
                if self.closed or self.version != version or _state()[1:] != (self.owner, False):
                    raise BrowserPaused()
                return fn(ctx)
        return guarded
