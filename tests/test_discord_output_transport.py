"""Discord-stream: oprydning af forældede states og ugyldig scoped-finalisering."""
import time

from core.services import discord_output_transport as dt


class _Lock:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Gateway:
    def __init__(self, state):
        self._stream_lock = _Lock()
        self._stream_state = state
        self._STREAM_STATE_TTL_S = 60.0
        self.sent = []

    def send_discord_message(self, channel_id, text):
        self.sent.append((channel_id, text))


def test_sweep_drops_stale_stopped_streams(monkeypatch):
    gw = _Gateway({
        "old": {"stopped": True, "stopped_at": time.monotonic() - 3600},
        "fresh": {"stopped": True, "stopped_at": time.monotonic()},
        "live": {"stopped": False},
    })
    monkeypatch.setattr(dt, "_gateway", lambda: gw)
    dt._sweep_stale_streams()
    assert set(gw._stream_state) == {"fresh", "live"}


def test_finalize_ignores_an_invalid_scoped_surface(monkeypatch):
    gw = _Gateway({})
    monkeypatch.setattr(dt, "_gateway", lambda: gw)
    from core.services import discord_scoped_output
    monkeypatch.setattr(discord_scoped_output, "valid", lambda scoped: False)
    dt._finalize_stream_or_send("s1", 1, "tekst", scoped="bad")
    assert gw.sent == []
