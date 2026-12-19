"""Kædetest: verificeret renderfejl → én begrænset korrektionsrunde → terminal levering.

Læseren er ikke-destruktiv (terminal-leveringen kan læse samme udfald bagefter);
one-shot gælder KORREKTIONSFORSØGET. Feedbacken er runtime-data i halen, ikke
en ny brugerbesked. En håndteret korrektion efterfølges aldrig af en forældet
fejlmeddelelse; en uafklaret forbliver ukendt.
"""
import asyncio
import json

import pytest

from core.services import visible_followup as vf, visible_runs as vr
from core.services.visible_followup_events import FollowupDelta, FollowupDone
from core.services.visible_model_types import (
    VisibleModelDelta, VisibleModelResult, VisibleModelStreamDone, VisibleModelToolCalls,
)
from core.services.visible_runs_sse_v2 import translate_to_v2
from tests.test_visible_delivery_runtime import parse, runtime  # noqa: F401


def _flade(titel: str) -> str:
    return '```jarvis-ui\n{"type":"table","title":"%s","columns":["a"],"rows":[["1"]]}\n```' % titel


def _kald(i: str) -> list[dict]:
    return [{"id": i, "type": "function",
             "function": {"name": "read_file", "arguments": '{"path":"x"}'}}]


def _tekst_af(frames: list) -> str:
    dele = []
    for event, data in frames:
        if event == "content_block_delta":
            delta = data.get("delta") or {}
            if delta.get("type") == "text_delta":
                dele.append(str(delta.get("text") or ""))
    return "".join(dele)


def _feedback_i(trailing: list) -> dict | None:
    for besked in trailing or []:
        indhold = str(besked.get("content") or "")
        for linje in indhold.splitlines():
            if linje.startswith('{"type":"render_feedback"'):
                return {"besked": besked, "payload": json.loads(linje)}
    return None


_MODELFEJL = object()  # sentinel: korrektionsrundens modelkald kaster
_SIDSTE_SESSION: list[str] = []  # session-id fra seneste _koer_med_ack (persistensmaaling)


async def _rendered_after_client_delay(connections, scope, connection, ticket):
    # A browser receives the offer, mounts the surface and sends a separate
    # request. Receiving the SSE release does not acknowledge the surface yet.
    await asyncio.sleep(0.1)
    assert connections.record(scope, connection, ticket, 'rendered') == 'accepted'


def _gemte_assistentbeskeder(session_id: str) -> list[str]:
    """Det en genindlæsning ser: assistent-rækker i chat_messages (ikke streamen)."""
    import sqlite3

    from core.runtime import db_core
    with sqlite3.connect(str(db_core.DB_PATH)) as check:
        return [str(r[0]) for r in check.execute(
            "SELECT content FROM chat_messages WHERE session_id=? AND role='assistant' "
            "ORDER BY rowid", (session_id,)).fetchall()]


async def _koer_med_ack(monkeypatch, *, korrektion: str, ack: str | None = "render_failed",
                        ack_senere: str | None = None):
    """Driv den faktiske run-generator; klienten kvitterer hver frigivelse fejlet."""
    from core.services import chat_sessions, visible_runs_outcomes
    from core.services import skill_relevance_surface as srs
    from core.services.flade_ack_connections import connections
    from core.services.flade_render_ack_state import RunScope

    monkeypatch.setattr(vr, "_persist_session_assistant_message",
                        visible_runs_outcomes._persist_session_assistant_message)
    monkeypatch.setattr(vr, "append_chat_message", chat_sessions.append_chat_message)
    session_id = chat_sessions.create_chat_session()["id"]
    _SIDSTE_SESSION[:] = [session_id]
    monkeypatch.setattr(srs, "skill_flade_event", lambda _: {})

    run_id = "visible-" + "c" * 32
    scope = RunScope("u1", "ws", session_id, run_id)
    conn = connections.open(scope)
    assert conn is not None

    runder: list[int] = []
    trailing: list[list] = []

    def first_pass(**kw):
        yield VisibleModelDelta("Her er noget.\n" + _flade("A"))
        yield VisibleModelToolCalls(_kald("a"))
        yield VisibleModelStreamDone(VisibleModelResult("x", 1, 1, 0))

    def followup(**kw):
        runder.append(1)
        trailing.append(list(kw.get("trailing_messages") or []))
        if len(runder) > 1 and korrektion is _MODELFEJL:
            raise RuntimeError("modelkald fejlede under korrektionen")
        tekst = "Svaret.\n" + _flade("B") if len(runder) == 1 else korrektion
        yield FollowupDelta(tekst)
        yield FollowupDone(tekst)

    monkeypatch.setattr(vr, "stream_visible_model", first_pass)
    monkeypatch.setattr(vf, "stream_visible_followup", followup)

    run = vr.VisibleRun(run_id=run_id, session_id=session_id, lane="primary",
                        provider="deepseek", model="m", user_message="task", user_id="u1")
    frames = []
    pending_acks = []
    try:
        async for frame in translate_to_v2(vr._stream_visible_run(run),
                                           run_id=run.run_id, session_id=run.session_id):
            event, data = parse(frame)
            frames.append((event, data))
            if event == "system_event" and data.get("kind") == "flade_surface_release":
                for item in (data.get("payload") or {}).get("surfaces", []):
                    ticket = connections.offer(conn, item["surface_id"], item["revision"])
                    if ack and ticket is not None:
                        outcome = ack if (ack_senere is None or len(runder) < 2) else ack_senere
                        if outcome == 'rendered':
                            pending_acks.append(asyncio.create_task(
                                _rendered_after_client_delay(connections, scope, conn, ticket)))
                        else:
                            connections.record(scope, conn, ticket, outcome)
            if event == 'message_stop':
                assert all(task.done() for task in pending_acks)
    finally:
        try:
            await asyncio.gather(*pending_acks)
        finally:
            connections.close(conn)
    return frames, runder, trailing


@pytest.fixture
def pilot(monkeypatch):
    from core.services import flade_render_ack_state as ack
    monkeypatch.setattr(ack, "enabled", lambda: True)
    monkeypatch.setattr("core.identity.workspace_context.current_workspace_name", lambda: "ws")


# ── Læseren: ikke-destruktiv ────────────────────────────────────────────────

def test_observed_failure_forbruger_ikke_den_ene_genopretning():
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_render_ack_state import RunScope

    scope = RunScope("u1", "ws", "s", "r")
    reg = AckConnections()
    conn = reg.open(scope)
    ticket = reg.offer(conn, "surf1", 1)
    assert reg.record(scope, conn, ticket, "render_failed") == "accepted"

    assert reg.observed_failure(scope, {"surf1"}) == ("surf1", 1)
    assert reg.observed_failure(scope, {"surf1"}) == ("surf1", 1)  # læsning forbruger intet
    assert reg.consume_failure(scope, {"surf1"}, final=True) == "surf1"  # stadig intakt


def test_manglende_fremmed_og_lukket_evidens_er_ukendt():
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_render_ack_state import RunScope

    scope = RunScope("u1", "ws", "s", "r")
    reg = AckConnections()
    conn = reg.open(scope)
    ticket = reg.offer(conn, "surf1", 1)
    reg.record(scope, conn, ticket, "render_failed")

    assert reg.observed_failure(scope, {"ukendt"}) is None
    assert reg.observed_failure(RunScope("u2", "ws", "s", "r"), {"surf1"}) is None
    reg.close(conn)
    assert reg.observed_failure(scope, {"surf1"}) is None


# ── De tre tilstande ────────────────────────────────────────────────────────

def _ack(monkeypatch, surface_id="surf1"):
    from types import SimpleNamespace
    from core.services import flade_render_ack_state as ack
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_render_ack_state import RunScope

    monkeypatch.setattr(ack, "enabled", lambda: True)
    monkeypatch.setattr("core.identity.workspace_context.current_workspace_name", lambda: "ws")
    scope = RunScope("u1", "ws", "s", "r")
    reg = AckConnections()
    conn = reg.open(scope)
    ticket = reg.offer(conn, surface_id, 1)
    reg.record(scope, conn, ticket, "render_failed")
    monkeypatch.setattr("core.services.flade_ack_connections.connections", reg)
    run = SimpleNamespace(user_id="u1", session_id="s", run_id="r")
    turn = SimpleNamespace(render_surface_ids={surface_id})
    return run, turn


def test_observeret_meddelt_og_haandteret_er_skilt_ad(monkeypatch):
    from core.services import flade_active_recovery as rec

    run, turn = _ack(monkeypatch)
    assert rec.observed_render_failure(run, turn) == ("surf1", 1)
    assert turn.render_feedback.observed == {"surf1": 1}
    assert turn.render_feedback.reported == {}  # observeret er ikke meddelt

    note = rec.begin_render_correction(run, turn)
    assert note is not None
    payload = json.loads(next(l for l in note.splitlines() if l.startswith('{"type"')))
    assert payload == {"type": "render_feedback", "surface_id": "surf1",
                       "revision": 1, "outcome": "render_failed"}
    assert turn.render_feedback.reported == {"surf1": 1}
    # One-shot gælder forsøget — læsning og gentagne kald giver intet nyt forsøg.
    assert rec.begin_render_correction(run, turn) is None

    rec.note_render_correction_outcome(run, turn, round_text="Beklager — her er teksten.",
                                       released={"surf1"})
    assert turn.render_feedback.handled is True
    assert rec.active_render_notice(run, turn) == ""  # ingen forældet fejlmeddelelse


def test_uafklaret_korrektion_forbliver_ukendt(monkeypatch):
    from core.services import flade_active_recovery as rec

    run, turn = _ack(monkeypatch)
    assert rec.begin_render_correction(run, turn) is not None
    rec.note_render_correction_outcome(run, turn, round_text="", released={"surf1"})
    assert turn.render_feedback.unresolved is True
    assert rec.active_render_notice(run, turn) == rec.ACTIVE_UNKNOWN


# ── Kæden gennem den faktiske produktionsløkke ──────────────────────────────

@pytest.mark.asyncio
async def test_renderfejl_udloeser_een_korrektionsrunde_og_ingen_foraeldet_fejl(
        isolated_runtime, runtime, pilot, monkeypatch):  # noqa: F811
    frames, runder, trailing = await _koer_med_ack(
        monkeypatch, korrektion="Beklager — fladen kunne ikke tegnes. Her er et tekstalternativ.")

    assert len(runder) == 2, "præcis én korrektionsrunde"
    fundet = _feedback_i(trailing[1])
    assert fundet is not None, "modellen fik struktureret feedback i korrektionsrunden"
    assert fundet["besked"]["role"] == "system"
    assert fundet["besked"]["content"].startswith("[RUNTIME — ikke en besked fra brugeren]")
    assert fundet["payload"]["revision"] == 1
    assert fundet["payload"]["outcome"] == "render_failed"
    assert fundet["payload"]["surface_id"]

    tekst = _tekst_af(frames)
    assert "Her er et tekstalternativ" in tekst
    assert "Fladens visning kan ikke bekræftes" not in tekst


@pytest.mark.asyncio
async def test_tom_korrektion_giver_ukendt_udfald_ikke_succes(
        isolated_runtime, runtime, pilot, monkeypatch):  # noqa: F811
    frames, runder, _ = await _koer_med_ack(monkeypatch, korrektion="")
    assert len(runder) == 2
    tekst = _tekst_af(frames)
    assert "Fladens visning kan ikke bekræftes" in tekst


@pytest.mark.asyncio
async def test_modelkald_fejl_under_korrektion_giver_ukendt_udfald_ikke_succes(
        isolated_runtime, runtime, pilot, monkeypatch):  # noqa: F811
    frames, runder, _ = await _koer_med_ack(monkeypatch, korrektion=_MODELFEJL)
    assert len(runder) == 2, "korrektionsrunden blev forsøgt og modelkaldet fejlede"
    tekst = _tekst_af(frames)
    assert "Fladens visning kan ikke bekræftes" in tekst
    assert "tekstalternativ" not in tekst


@pytest.mark.asyncio
async def test_uden_kvittering_ingen_korrektionsrunde_og_intet_fejludsagn(
        isolated_runtime, runtime, pilot, monkeypatch):  # noqa: F811
    frames, runder, trailing = await _koer_med_ack(
        monkeypatch, korrektion="ubrugt", ack=None)
    assert len(runder) == 1, "manglende kvittering er ukendt, ikke en fejl"
    assert _feedback_i(trailing[0]) is None
    tekst = _tekst_af(frames)
    assert "Fladens visning kan ikke bekræftes" not in tekst


# ── Ny frigivelse er ikke i sig selv en vellykket korrektion ────────────────

def _kontrol(monkeypatch):
    from types import SimpleNamespace
    from core.services import flade_render_ack_state as ack
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_render_ack_state import RunScope

    monkeypatch.setattr(ack, "enabled", lambda: True)
    monkeypatch.setattr("core.identity.workspace_context.current_workspace_name", lambda: "ws")
    scope = RunScope("u1", "ws", "s", "r")
    reg = AckConnections()
    conn = reg.open(scope)
    ticket = reg.offer(conn, "surf1", 1)
    reg.record(scope, conn, ticket, "render_failed")
    monkeypatch.setattr("core.services.flade_ack_connections.connections", reg)
    run = SimpleNamespace(user_id="u1", session_id="s", run_id="r")
    turn = SimpleNamespace(render_surface_ids={"surf1"})
    return SimpleNamespace(run=run, turn=turn, reg=reg, conn=conn, scope=scope)


def test_ny_frigivelse_uden_kvittering_er_ikke_en_vellykket_korrektion(monkeypatch):
    from core.services import flade_active_recovery as rec

    k = _kontrol(monkeypatch)
    assert rec.begin_render_correction(k.run, k.turn) is not None
    k.turn.render_surface_ids.add("surf2")  # modellen frigav en NY flade
    rec.note_render_correction_outcome(k.run, k.turn, round_text="",
                                       released={"surf1", "surf2"})
    assert k.turn.render_feedback.handled is False
    assert k.turn.render_feedback.unresolved is True
    assert rec.active_render_notice(k.run, k.turn) == rec.ACTIVE_UNKNOWN


def test_ny_frigivelse_med_positiv_kvittering_er_haandteret(monkeypatch):
    from core.services import flade_active_recovery as rec

    k = _kontrol(monkeypatch)
    assert rec.begin_render_correction(k.run, k.turn) is not None
    k.turn.render_surface_ids.add("surf2")
    ticket = k.reg.offer(k.conn, "surf2", 1)
    assert k.reg.record(k.scope, k.conn, ticket, "rendered") == "accepted"
    rec.note_render_correction_outcome(k.run, k.turn, round_text="",
                                       released={"surf1", "surf2"})
    assert k.turn.render_feedback.handled is True
    assert rec.active_render_notice(k.run, k.turn) == ""


def test_gentagen_renderfejl_paa_ny_flade_forbliver_ukendt(monkeypatch):
    from core.services import flade_active_recovery as rec

    k = _kontrol(monkeypatch)
    assert rec.begin_render_correction(k.run, k.turn) is not None
    k.turn.render_surface_ids.add("surf2")
    ticket = k.reg.offer(k.conn, "surf2", 1)
    # One-shot ligger i registret: runnet har allerede reserveret sin ene
    # fejlkvittering, så den anden afvises — den nye flade er hverken
    # bekræftet eller fejlet.
    assert k.reg.record(k.scope, k.conn, ticket, "render_failed") == "rejected"
    rec.note_render_correction_outcome(k.run, k.turn, round_text="",
                                       released={"surf1", "surf2"})
    assert k.turn.render_feedback.unresolved is True
    assert rec.begin_render_correction(k.run, k.turn) is None  # one-shot: intet andet forsøg
    assert rec.active_render_notice(k.run, k.turn) == rec.ACTIVE_UNKNOWN


@pytest.mark.asyncio
async def test_gentagen_renderfejl_giver_ukendt_og_kun_een_korrektionsrunde(
        isolated_runtime, runtime, pilot, monkeypatch):  # noqa: F811
    frames, runder, _ = await _koer_med_ack(monkeypatch, korrektion=_flade("C"))
    assert len(runder) == 2, "one-shot: højst én korrektionsrunde"
    tekst = _tekst_af(frames)
    assert "Fladens visning kan ikke bekræftes" in tekst


@pytest.mark.asyncio
async def test_kvitteret_korrektion_giver_ingen_foraeldet_fejl(
        isolated_runtime, runtime, pilot, monkeypatch):  # noqa: F811
    frames, runder, _ = await _koer_med_ack(
        monkeypatch, korrektion=_flade("C"), ack_senere="rendered")
    assert len(runder) == 2
    tekst = _tekst_af(frames)
    assert "Fladens visning kan ikke bekræftes" not in tekst

async def _koer_uden_vaerktoej(monkeypatch, *, korrektion: str,
                               ack_korrektion: str | None = "render_failed"):
    """Driv den faktiske run-generator med et førstegangssvar UDEN værktøjskald.

    Klienten kvitterer første pas' flade som fejlet. Flader frigivet i
    korrektionen kvitteres med ``ack_korrektion`` (None = ingen kvittering).
    """
    from core.services import chat_sessions, visible_runs_outcomes
    from core.services import skill_relevance_surface as srs
    from core.services.flade_ack_connections import connections
    from core.services.flade_render_ack_state import RunScope

    monkeypatch.setattr(vr, "_persist_session_assistant_message",
                        visible_runs_outcomes._persist_session_assistant_message)
    monkeypatch.setattr(vr, "append_chat_message", chat_sessions.append_chat_message)
    session_id = chat_sessions.create_chat_session()["id"]
    monkeypatch.setattr(srs, "skill_flade_event", lambda _: {})

    run_id = "visible-" + "d" * 32
    scope = RunScope("u1", "ws", session_id, run_id)
    conn = connections.open(scope)
    assert conn is not None

    runder: list[int] = []
    trailing: list[list] = []
    frigivet: list[str] = []

    def first_pass(**kw):
        yield VisibleModelDelta("Her er noget.\n" + _flade("A"))
        yield VisibleModelStreamDone(VisibleModelResult("x", 1, 1, 0))

    def followup(**kw):
        runder.append(1)
        trailing.append(list(kw.get("trailing_messages") or []))
        if korrektion is _MODELFEJL:
            raise RuntimeError("modelkald fejlede under korrektionen")
        yield FollowupDelta(korrektion)
        yield FollowupDone(korrektion)

    monkeypatch.setattr(vr, "stream_visible_model", first_pass)
    monkeypatch.setattr(vf, "stream_visible_followup", followup)

    run = vr.VisibleRun(run_id=run_id, session_id=session_id, lane="primary",
                        provider="deepseek", model="m", user_message="task", user_id="u1")
    frames = []
    pending_acks = []
    try:
        async for frame in translate_to_v2(vr._stream_visible_run(run),
                                           run_id=run.run_id, session_id=run.session_id):
            event, data = parse(frame)
            frames.append((event, data))
            if event == "system_event" and data.get("kind") == "flade_surface_release":
                for item in (data.get("payload") or {}).get("surfaces", []):
                    frigivet.append(item["surface_id"])
                    ticket = connections.offer(conn, item["surface_id"], item["revision"])
                    if ticket is not None:
                        udfald = "render_failed" if not runder else ack_korrektion
                        if udfald == 'rendered':
                            pending_acks.append(asyncio.create_task(
                                _rendered_after_client_delay(connections, scope, conn, ticket)))
                        elif udfald:
                            connections.record(scope, conn, ticket, udfald)
            if event == 'message_stop':
                assert all(task.done() for task in pending_acks)
    finally:
        try:
            await asyncio.gather(*pending_acks)
        finally:
            connections.close(conn)
    return frames, runder, trailing, frigivet, session_id


def _round_start_i(frames: list) -> list[int]:
    ud = []
    for event, data in frames:
        if event == "system_event" and data.get("kind") == "round_start":
            ud.append(int((data.get("payload") or {}).get("round_index", -1)))
    return ud


@pytest.mark.asyncio
async def test_renderfejl_paa_foerstegangssvar_uden_vaerktoej_udloeser_korrektionsrunde(
        isolated_runtime, runtime, pilot, monkeypatch):  # noqa: F811
    frames, runder, trailing, _, _ = await _koer_uden_vaerktoej(
        monkeypatch, korrektion="Beklager — fladen kunne ikke tegnes. Her er et tekstalternativ.")
    assert len(runder) == 1, "førstegangssvar uden værktøjskald skal også få én korrektionsrunde"
    fundet = _feedback_i(trailing[0])
    assert fundet is not None, "modellen fik struktureret feedback i korrektionen"
    assert fundet["payload"]["outcome"] == "render_failed"
    tekst = _tekst_af(frames)
    assert "Her er et tekstalternativ" in tekst
    assert "Fladens visning kan ikke bekræftes" not in tekst


@pytest.mark.asyncio
async def test_modelkald_fejl_under_korrektion_uden_vaerktoej_giver_ukendt_ikke_succes(
        isolated_runtime, runtime, pilot, monkeypatch):  # noqa: F811
    """Scenarie 24, første-pas-stien (ingen værktøjskald)."""
    frames, runder, _, _, _ = await _koer_uden_vaerktoej(monkeypatch, korrektion=_MODELFEJL)
    assert len(runder) == 1, "korrektionsrunden blev forsøgt og modelkaldet fejlede"
    tekst = _tekst_af(frames)
    assert "Fladens visning kan ikke bekræftes" in tekst
    assert "tekstalternativ" not in tekst


_CALLOUT = ('```jarvis-ui\n{"type":"callout","title":"Korrigeret flade",'
            '"body":"UIPROBE-total: 42","tone":"success"}\n```')


@pytest.mark.asyncio
async def test_korrigeret_flade_faar_egen_rundeidentitet_og_positiv_kvittering(
        isolated_runtime, runtime, pilot, monkeypatch):  # noqa: F811
    import sqlite3

    from core.runtime import db_core

    frames, runder, _, frigivet, session_id = await _koer_uden_vaerktoej(
        monkeypatch, korrektion="Jeg har rettet fladen.\n" + _CALLOUT,
        ack_korrektion="rendered")
    assert len(runder) == 1
    # Korrektionsrunden har sin egen fødsel: runde 0 (første pas) og runde 1.
    assert _round_start_i(frames) == [0, 1], "korrektionen arver ikke første pas' rundeidentitet"
    assert len(frigivet) == 2 and frigivet[0] != frigivet[1], "den korrigerede flade har ny surface_id"
    tekst = _tekst_af(frames)
    assert "Fladens visning kan ikke bekræftes" not in tekst
    with sqlite3.connect(str(db_core.DB_PATH)) as check:
        raekker = [str(r[0]) for r in check.execute(
            "SELECT content FROM chat_messages WHERE session_id=? AND role='assistant'",
            (session_id,)).fetchall()]
    assert any("Korrigeret flade" in r for r in raekker), "reload viser den korrigerede flade"


@pytest.mark.asyncio
async def test_succespåstand_uden_kvittering_redder_ikke_den_nye_flade(
        isolated_runtime, runtime, pilot, monkeypatch):  # noqa: F811
    frames, runder, _, _, _ = await _koer_uden_vaerktoej(
        monkeypatch, korrektion="Jeg har rettet fladen.\n" + _CALLOUT,
        ack_korrektion=None)
    assert len(runder) == 1
    tekst = _tekst_af(frames)
    assert "Fladens visning kan ikke bekræftes" in tekst, (
        "en tekstpåstand kan ikke gøre en ubevist ny flade håndteret")


# ── Scenarie 24, persistens: notitsen overlever genindlæsning ───────────────

_NOTITS = "Fladens visning kan ikke bekræftes"


@pytest.mark.asyncio
async def test_24_notitsen_persisterer_efter_modelfejl_i_korrektion_agentic(
        isolated_runtime, runtime, pilot, monkeypatch):  # noqa: F811
    frames, _, _ = await _koer_med_ack(monkeypatch, korrektion=_MODELFEJL)
    assert _NOTITS in _tekst_af(frames)
    gemt = _gemte_assistentbeskeder(_SIDSTE_SESSION[0])
    assert gemt, "den afbrudte besked blev slet ikke gemt"
    assert any(_NOTITS in r for r in gemt), f"notits mangler ved genindlæsning: {gemt!r}"
    assert not any("tekstalternativ" in r for r in gemt)


@pytest.mark.asyncio
async def test_24_notitsen_persisterer_efter_modelfejl_i_korrektion_foerste_pas(
        isolated_runtime, runtime, pilot, monkeypatch):  # noqa: F811
    frames, _, _, _, sid = await _koer_uden_vaerktoej(monkeypatch, korrektion=_MODELFEJL)
    assert _NOTITS in _tekst_af(frames)
    gemt = _gemte_assistentbeskeder(sid)
    assert gemt, "den afbrudte besked blev slet ikke gemt"
    assert any(_NOTITS in r for r in gemt), f"notits mangler ved genindlæsning: {gemt!r}"


@pytest.mark.asyncio
async def test_24_runnet_staar_ikke_som_succes_naar_korrektionen_fejler(
        isolated_runtime, runtime, pilot, monkeypatch):  # noqa: F811
    """«interrupted» er her SANDT (modelkaldet faldt) og resumerbart — ikke en
    succesmarkering. Måler både run-registret og at notitsen står i den gemte besked."""
    from core.services import in_flight_runs

    frames, _, _ = await _koer_med_ack(monkeypatch, korrektion=_MODELFEJL)
    rec = in_flight_runs.get_record("visible-" + "c" * 32)
    gemt = _gemte_assistentbeskeder(_SIDSTE_SESSION[0])
    assert rec is not None and rec.get("status") in ("recovering", "interrupted"), rec
    assert any(_NOTITS in r for r in gemt)
