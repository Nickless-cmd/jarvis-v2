"""Live Matrix style metrics from exactly the current two text windows."""
from types import SimpleNamespace
import sqlite3

import pytest

from core.identity import users, workspace_context as wc
from core.runtime import db_core
from core.services import (
    assembly_prewarm, central_analyst as ca, central_ghost as ghost, central_xproc,
    prompt_assembly_runtime as runtime,
)


@pytest.fixture
def analyst(tmp_path, isolated_runtime, monkeypatch):
    from core.services import central_consequence
    from core.services.prompt_sections import central_analyst_source as index

    db = sqlite3.connect(tmp_path / "source.db")
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE chat_messages (id INTEGER PRIMARY KEY, workspace_name, role, session_id, content)")
    for i in range(63):
        for sid, msg in (("chat", "Privat måletekst?"), ("auto-job", "Dette er en længere sætning med flere ord…")):
            db.execute("INSERT INTO chat_messages VALUES(NULL,'desk','assistant',?,?)", (sid, msg))
    db.execute("INSERT INTO chat_messages VALUES(NULL,'desk','user','chat','Andet')")
    db.execute("INSERT INTO chat_messages VALUES(NULL,'other','assistant','chat','Fremmed')")
    db.commit()
    with monkeypatch.context() as m:
        m.setattr(db_core, "connect", lambda: db)
        m.setattr(central_xproc, "process_role", lambda: "api")
        m.setattr(assembly_prewarm, "assembly_prewarm_enabled", lambda: True)
        m.setattr(runtime, "visible_prompt_assembly_active", lambda: True)
        m.setattr(users, "get_owner", lambda: SimpleNamespace(workspace="desk", discord_id="uid"))
        m.setattr(index, "_ready", None)
        m.delenv("JARVIS_ASSEMBLY_INDEX_READS", raising=False)
        effects = []
        m.setattr(ca, "_observe", lambda div: effects.append(("observe", div)))
        def record(*args, **kwargs):
            effects.append((args, kwargs))
            return {"applied": True}
        m.setattr(central_consequence, "record", record)
        calls = []
        original = ghost.analyze
        def analyze(texts):
            calls.append(tuple(texts))
            return original(texts)
        m.setattr(ghost, "analyze", analyze)
        token = wc.set_context(workspace_name="desk", user_id="uid", role="owner")
        try:
            yield index, db, calls, effects
        finally:
            wc.reset_context(token)
            db.close()


def test_numeric_inputs_preserve_every_output_and_live_effect(analyst):
    index, db, calls, effects = analyst
    reference = ca.build_analyst_surface()
    assert reference["divergence_pct"] > 8 and reference["landing"] == {"applied": True}
    assert [len(r) for r in calls] == [60, 60]
    assert all("Fremmed" not in row and "Andet" not in row for sample in calls for row in sample)
    expected = effects[:]
    assert len(expected) == 2
    calls.clear()
    effects.clear()
    assert index.prepare()
    assert index.prepare()
    assert len(calls) == 2 and not effects
    assert "måletekst" not in repr(index._ready) and "sætning" not in repr(index._ready)
    calls.clear()
    for _ in range(2):
        assert ca.build_analyst_surface() == reference
    assert not calls and effects == expected * 2

    # Change one row without changing its id, size, number of rows or role.
    db.execute("UPDATE chat_messages SET content=replace(content,'?', '!') WHERE id=125")
    db.commit()
    current = ca.build_analyst_surface()
    assert current != reference and current["visible"]["hedge"] != reference["visible"]["hedge"]
    assert calls and calls[0][0].endswith("!")
    assert index.prepare()
    calls.clear()
    assert ca.build_analyst_surface() == current and not calls
    index._ready = None
    assert ca.build_analyst_surface() == current and len(calls) == 2


def test_no_stale_context_or_partial_metrics_when_inputs_disappear(analyst, monkeypatch):
    from core.services.visible_stream_gate import visible_stream
    index, db, calls, effects = analyst
    with visible_stream():
        assert not index.prepare()
    assert index.prepare()
    for user, role in (("uid", "member"), ("other", "owner"), ("", "")):
        token = wc.set_context(workspace_name="desk", user_id=user, role=role)
        try:
            calls.clear()
            assert ca.build_analyst_surface()["divergence_pct"] is not None
            assert len(calls) == 2
        finally:
            wc.reset_context(token)
    with monkeypatch.context() as m:
        m.setenv("JARVIS_ASSEMBLY_INDEX_READS", "0")
        calls.clear()
        assert ca.measure_observer_effect()["divergence_pct"] is not None
        assert len(calls) == 2
    with monkeypatch.context() as m:
        m.setattr(runtime, "visible_prompt_assembly_active", lambda: False)
        calls.clear()
        ca.measure_observer_effect()
        assert len(calls) == 2
    db.execute("DELETE FROM chat_messages WHERE session_id LIKE 'auto-%'")
    db.commit()
    effects.clear()
    result = ca.build_analyst_surface()
    assert not effects and not result["autonomous"] and result["divergence_pct"] is None
    assert result["visible"]["signature_phrases"] and "updated_at" in result["visible"]
    assert not index.prepare()

def test_owner_prepares_without_session_but_only_uses_in_bound_assembly(analyst):
    index, db, calls, effects = analyst
    token = wc.set_context(workspace_name="desk", user_id="", role="")
    try:
        assert index.prepare() and not effects
    finally:
        wc.reset_context(token)
    visible = ca._texts(autonomous=False)
    autonomous = ca._texts(autonomous=True)
    assert index.verified(visible, autonomous)
    assert not index.verified(autonomous, visible)
    ordered = ["ab", "c"]
    assert index._digest(ordered) != index._digest(["a", "bc"])
    assert index._digest(ordered) != index._digest(ordered[::-1])
    db.execute("UPDATE chat_messages SET content='ændret' WHERE id=126")
    db.commit()
    assert not index.verified(visible, ca._texts(autonomous=True))
    calls.clear()
    ca.measure_observer_effect()
    assert len(calls) == 2 and effects
