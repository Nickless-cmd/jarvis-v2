"""Udvendigt overblik: vinduer, ændring som betingelse, tavshed som standard."""
from datetime import datetime, timezone

from core.services import scheduled_overview as so
from core.services.scheduled_overview import (
    OverviewItem,
    build_overview_text,
    current_window,
    tick,
)


def at(hour, minute=0):
    return datetime(2026, 12, 16, hour, minute, tzinfo=timezone.utc)




def test_windows():
    assert current_window(at(7)) == "morgen"
    assert current_window(at(13)) == "eftermiddag"
    assert current_window(at(20)) == "aften"
    assert current_window(at(10)) is None
    assert current_window(at(23)) is None
    assert current_window(at(6, 29)) is None
    assert current_window(at(21, 30)) is None


def test_empty_items_means_silence():
    assert build_overview_text("morgen", []) == ""


def test_overview_text_capped_with_remainder():
    items = [OverviewItem(kind="side_task", title=f"opgave {i}") for i in range(8)]
    text = build_overview_text("morgen", items)
    assert text.startswith("Morgensoverblik:")
    assert "og 3 mere" in text


def test_tick_disabled_is_noop_without_loading():
    def loader():
        raise AssertionError("loader må ikke kaldes når flaget er slået fra")

    assert tick(now_local=at(7), loader=loader, enabled=False) == {"status": "disabled"}


def test_tick_outside_window():
    assert tick(now_local=at(10), loader=lambda: [], enabled=True) == {"status": "outside_window"}


def test_tick_nothing_open():
    assert tick(now_local=at(7), loader=lambda: [], enabled=True) == {"status": "nothing_open"}


def test_tick_one_per_window_even_when_changed():
    # Kontrakten er "ét pr. vindue": ændret indhold venter til næste vindue.
    sent = []
    store = {}
    kw = dict(read_marker=lambda k: store.get(k, ""), write_marker=lambda k, v: store.__setitem__(k, v) or True, claim=lambda k, v: k not in store and (store.__setitem__(k, v) or True), release_claim=lambda k: store.pop(k, None))
    items = [OverviewItem(kind="side_task", title="PR #34 merge")]

    def enqueue(text):
        sent.append(text)
        return {"status": "added"}

    first = tick(now_local=at(7), loader=lambda: items, enqueue=enqueue, enabled=True, owner_id='bjorn', **kw)
    changed = [OverviewItem(kind="side_task", title="PR #35 verifikation")]
    second = tick(now_local=at(8), loader=lambda: changed, enqueue=enqueue, enabled=True, owner_id='bjorn', **kw)
    third = tick(now_local=at(13), loader=lambda: changed, enqueue=enqueue, enabled=True, owner_id='bjorn', **kw)
    assert first["status"] == "candidate"
    assert second["status"] == "already_sent_in_window"
    assert third["status"] == "candidate"
    assert len(sent) == 2


def test_rejected_enqueue_does_not_mark_sent():
    store = {}
    kw = dict(read_marker=lambda k: store.get(k, ""), write_marker=lambda k, v: store.__setitem__(k, v) or True, claim=lambda k, v: k not in store and (store.__setitem__(k, v) or True), release_claim=lambda k: store.pop(k, None))
    items = [OverviewItem(kind="side_task", title="PR #34 merge")]
    tick(now_local=at(7), loader=lambda: items, enabled=True,
         enqueue=lambda text: {"status": "skipped", "reason": "leak"}, **kw)
    assert store == {}


def test_overview_source_is_owner_bound():
    # Uden owner-binding køes overblikket med tom user_id og leveres aldrig.
    from core.services.proactive_candidates import _OWNER_KILDER

    assert "scheduled_overview" in _OWNER_KILDER


def test_unchanged_across_windows_is_silent():
    store = {}
    kw = dict(read_marker=lambda k: store.get(k, ""), write_marker=lambda k, v: store.__setitem__(k, v) or True,
              claim=lambda k, v: k not in store and (store.__setitem__(k, v) or True),
              release_claim=lambda k: store.pop(k, None))
    items = [OverviewItem(kind="side_task", title="PR #34 merge")]
    first = tick(now_local=at(7), loader=lambda: items, enabled=True,
                 enqueue=lambda text: {"status": "added"}, owner_id='bjorn', **kw)
    second = tick(now_local=at(13), loader=lambda: items, enabled=True,
                  enqueue=lambda text: {"status": "added"}, owner_id='bjorn', **kw)
    assert first["status"] == "candidate"
    assert second["status"] == "unchanged_across_windows"


def test_enqueue_exception_releases_window_claim_for_retry():
    store = {}
    kw = dict(read_marker=lambda k: store.get(k, ""),
              claim=lambda k, v: k not in store and (store.__setitem__(k, v) or True),
              release_claim=lambda k: store.pop(k, None),
              write_marker=lambda k, v: store.__setitem__(k, v) or True)
    def fail(_text):
        raise RuntimeError("queue unavailable")
    options = dict(now_local=at(7), loader=lambda: [OverviewItem("side_task", "Test")],
                   enabled=True, owner_id="bjorn", **kw)
    assert tick(enqueue=fail, **options)["status"] == "error"
    assert store == {}
    assert tick(enqueue=lambda _: {"status": "added"}, **options)["status"] == "candidate"
