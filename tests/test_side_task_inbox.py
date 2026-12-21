from contextlib import nullcontext

from core.services import inbox_state, inbox_view, side_tasks
from core.services.inbox_view import Kilder, _byg_indbakke_ren
from tests.inbox_admission_support import world, register  # noqa: F401


def _setup(monkeypatch):
    state = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _key, _default: list(state))
    monkeypatch.setattr(side_tasks, "save_json", lambda _key, items: state.__setitem__(slice(None), items))
    monkeypatch.setattr(side_tasks, "med_laas", lambda _key: nullcontext())
    monkeypatch.setattr(inbox_view, "_ejer_id", lambda: "owner")
    monkeypatch.setattr(inbox_state, "_ejer_id", lambda: "owner")
    return state


def _kilder():
    return Kilder(
        poster=lambda _b: [], vaekninger=lambda _b: [], jobs=lambda _b: [],
        godkendelser=lambda _b: [], planlagte=lambda _b: [],
        gentagende=lambda _b: [], backlog_tal=lambda: 0,
        side_opgaver=lambda _b: side_tasks.list_open(),
    )


def test_side_tasks_are_read_only_projection_and_empty_section_disappears(monkeypatch):
    _setup(monkeypatch)
    k = _kilder()
    assert _byg_indbakke_ren("owner", kilder=k)["sideopgaver"] == []
    tid = side_tasks.flag(title="Test første frame", prompt="Verificér hjulets start")["side_task_id"]
    v = _byg_indbakke_ren("owner", kilder=k)
    assert [(p["id"], p["status"]) for p in v["sideopgaver"]] == [(tid, "venter")]
    assert not v["sideopgaver"][0]["kraever_handling"]
    assert _byg_indbakke_ren("other", kilder=k)["sideopgaver"] == []

    side_tasks.resolve(tid, decision="queued")
    assert _byg_indbakke_ren("owner", kilder=k)["sideopgaver"][0]["status"] == "kø"
    side_tasks.resolve(tid, decision="activated", arbejds_session="chat-7", arbejds_run_id="run-8")
    active = _byg_indbakke_ren("owner", kilder=k)["sideopgaver"][0]
    # Kontrakten (side_tasks.py moduldocstring + b909212d4): ``activated``
    # betyder claimet/starter — foerst ``running`` betyder at et run faktisk
    # er foedt. Testen forventede "i gang" her, hvilket var den gamle
    # kontrakt. Den er rettet til at fastholde BEGGE statusser, saa
    # forskellen ikke kan smutte igen.
    assert active["status"] == "starter" and active["session_id"] == "chat-7"
    assert active["run_id"] == "run-8"

    side_tasks.resolve(tid, decision="running")
    koerer = _byg_indbakke_ren("owner", kilder=k)["sideopgaver"][0]
    assert koerer["status"] == "i gang", "et foedt run skal vise 'i gang'"
    side_tasks.resolve(tid, decision="completed", bevis="Startpositionen er verificeret")
    assert _byg_indbakke_ren("owner", kilder=k)["sideopgaver"] == []


def test_inbox_done_and_drop_change_side_task_source_not_a_second_record(world):
    """Rev3: beslutninger kræver autentificeret scope og en BUNDEN post.

    Sideopgaven projiceres fortsat fra `side_tasks` (én kilde, ikke en kopi):
    `done`/`drop` i indbakken rammer sideopgavens egen record via dens adapter.
    """
    from core.identity.workspace_context import set_context, reset_context
    from core.services import side_task_inbox_adapter as adapter

    token = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=world[3])
    try:
        def _record(tid):
            origin = adapter.capture_origin("owner", world[3])
            assert origin is not None
            rec = {
                "side_task_id": tid, "id": tid, "title": f"Task {tid}",
                "prompt": f"Execute real side task {tid}", "status": "pending",
                "owner_user_id": "owner", "origin_session_id": world[3],
                "autonomy_mode": "inspect", "mandate_required": True,
                "autonomy_attempts": 0, "max_tool_calls": 12, "max_minutes": 20,
                "created_at": "2026-01-01T00:00:00+00:00",
                "updated_at": "2026-01-01T00:00:00+00:00",
                "inbox_origin": origin,
                "authorization": {"kind": "owner_accept", "accepted_by": "owner",
                                  "authorized_at": "2026-01-01T00:00:00+00:00",
                                  "inbox_authorized": True, "inbox_revision": 1},
                "transition_history": [], "inbox_receipts": [],
            }
            rec["authorization"]["content_hash"] = side_tasks.content_hash(rec["title"], rec["prompt"])
            return rec

        side_tasks._save_all([_record("side-a"), _record("side-b")])
        p_a = register(world, adapter.resolve_authority("side-a", "attempt:1"))["post"]
        p_b = register(world, adapter.resolve_authority("side-b", "attempt:1"))["post"]

        assert inbox_state.done("other", p_a["kilde_id"])["status"] == "denied"
        assert inbox_state.done("owner", p_a["kilde_id"], "A blev gjort")["status"] == "ok"
        assert inbox_state.drop("owner", p_b["kilde_id"], "ikke relevant")["status"] == "ok"
        saved = {r["side_task_id"]: r for r in side_tasks._load_all()}
        assert [(saved[t].get("status"), saved[t].get("lukket_af")) for t in ("side-a", "side-b")] == [
            ("completed", "inbox"), ("dismissed", "inbox"),
        ]
        assert side_tasks.list_open() == []
    finally:
        reset_context(token)


def test_en_sovende_sideopgave_er_synlig_men_tidsat(monkeypatch):
    """Timeren (16/10-2026): den er stadig AABEN — den skal baade SES og vaere
    TIDSAT. En udskydelse der fik opgaven til at forsvinde fra visningen ville
    vaere en tavs afvisning i forklædning."""
    from datetime import UTC, datetime, timedelta
    _setup(monkeypatch)
    monkeypatch.setattr(side_tasks, "_book_vaekning", lambda *a, **k: "")
    k = _kilder()
    tid = side_tasks.flag(
        title="Test foerste frame", prompt="Verificér",
        not_before=(datetime.now(UTC) + timedelta(hours=5)).isoformat(),
    )["side_task_id"]
    v = _byg_indbakke_ren("owner", kilder=k)["sideopgaver"]
    assert [p["id"] for p in v] == [tid]
    assert "sover til" in v[0]["linje"]
    assert not v[0]["kraever_handling"]
