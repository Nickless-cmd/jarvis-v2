from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest.mock import patch
from datetime import UTC, datetime, timedelta
import core.services.curiosity_daemon as cd


def _reset():
    cd._last_tick_at = None
    cd._cached_curiosity = ""
    cd._open_questions.clear()


def test_no_curiosity_before_cadence():
    """Should not generate if within 5-minute cadence."""
    _reset()
    cd._last_tick_at = datetime.now(UTC)
    result = cd.tick_curiosity_daemon(["Hvad sker der egentlig?"])
    assert result["generated"] is False


def test_no_curiosity_without_gap():
    """Fragments with no gap patterns produce no curiosity signal."""
    _reset()
    result = cd.tick_curiosity_daemon(["Alt er fint. Arbejder videre."])
    assert result["generated"] is False
    assert cd._cached_curiosity == ""


def test_question_mark_gap_detected():
    """Fragment with '?' triggers curiosity generation."""
    _reset()
    with patch.object(cd, "_generate_curiosity_signal", return_value="Jeg undrer mig over det."):
        with patch.object(cd, "_store_curiosity"):
            result = cd.tick_curiosity_daemon(["Hvad sker der egentlig?"])
    assert result["generated"] is True
    assert result["gap_type"] == "question"


def test_ved_ikke_gap_detected():
    """Fragment with 'ved ikke' triggers curiosity generation."""
    _reset()
    with patch.object(cd, "_generate_curiosity_signal", return_value="Jeg ved ikke nok."):
        with patch.object(cd, "_store_curiosity"):
            result = cd.tick_curiosity_daemon(["Jeg ved ikke om det er rigtigt."])
    assert result["generated"] is True
    assert result["gap_type"] == "open"


def test_open_question_added_to_buffer():
    """Generated curiosity signal is prepended to open_questions buffer."""
    _reset()
    with patch.object(cd, "_generate_curiosity_signal", return_value="Jeg ved ikke nok."):
        with patch("core.services.curiosity_daemon.insert_private_brain_record"):
            with patch("core.services.curiosity_daemon.event_bus"):
                cd.tick_curiosity_daemon(["Hvad sker der?"])
    assert len(cd._open_questions) == 1
    assert cd._open_questions[0] == "Jeg ved ikke nok."


def test_open_questions_capped_at_5():
    """Open questions buffer is capped at 5 entries."""
    _reset()
    cd._open_questions[:] = [f"question {i}" for i in range(5)]
    cd._last_tick_at = datetime.now(UTC) - timedelta(minutes=6)
    with patch.object(cd, "_generate_curiosity_signal", return_value="Ny nysgerrighed."):
        with patch("core.services.curiosity_daemon.insert_private_brain_record"):
            with patch("core.services.curiosity_daemon.event_bus"):
                cd.tick_curiosity_daemon(["Hvad er dette?"])
    assert len(cd._open_questions) == 5
    assert cd._open_questions[0] == "Ny nysgerrighed."


def test_build_surface_structure():
    """build_curiosity_surface returns expected keys."""
    _reset()
    surface = cd.build_curiosity_surface()
    assert "latest_curiosity" in surface
    assert "open_questions" in surface
    assert "curiosity_count" in surface
    assert "last_generated_at" in surface


def test_generate_curiosity_signal_returns_structured_cue():
    """Teater-pass 2026-05-13: _generate_curiosity_signal no longer asks the
    cheap-lane LLM to write a first-person curiosity sentence (that was
    curiosity-on-command / confabulation). It now composes a deterministic
    structured cue label from the detected gap — no LLM call at all.
    """
    _reset()
    result = cd._generate_curiosity_signal("Hvad sker der egentlig?", "question")

    # Structured label: gap_type + topic + cue. A trailing "?" → open-question.
    assert result.startswith("gap_type=question;")
    assert "topic=Hvad sker der egentlig?" in result
    assert "cue=open-question" in result


def test_signal_carries_full_source_fragment_in_detail():
    """Signalet peger på kildefragmentet: hele fragmentet i detail, ikke klippet."""
    _reset()
    full = "Forpligtelsen til kæden skaber spænding mod kilden — skal jeg lytte eller handle nu?"
    assert len(full) > 60
    captured = {}
    def fake_insert(**kwargs):
        captured.update(kwargs)
        return {}
    with patch("core.services.curiosity_daemon.insert_private_brain_record", side_effect=fake_insert):
        with patch("core.services.curiosity_daemon.event_bus"):
            with patch.object(cd, "_source_fragment_ref", return_value="curiosity-daemon:thought-stream:pb-thought-abc123"):
                result = cd.tick_curiosity_daemon([full])
    assert result["generated"] is True
    assert captured["detail"] == full
    assert captured["source_signals"] == "curiosity-daemon:thought-stream:pb-thought-abc123"


def test_detail_is_empty_when_source_is_unknown():
    """Ukendt kilde → detail er tom; der opfindes ingen kilde-reference."""
    _reset()
    captured = {}
    def fake_insert(**kwargs):
        captured.update(kwargs)
        return {}
    with patch("core.services.curiosity_daemon.insert_private_brain_record", side_effect=fake_insert):
        with patch("core.services.curiosity_daemon.event_bus"):
            with patch.object(cd, "_source_fragment_ref", return_value=""):
                cd._store_curiosity("gap_type=question; topic=x; cue=open-question", source_fragment="")
    assert captured["detail"] == ""
    assert captured["source_signals"] == "curiosity-daemon:thought-stream"


def test_topic_is_clipped_at_word_boundary():
    """Emnet klippes ved ordgrænse, ikke midt i ordet."""
    _reset()
    full = "Forpligtelsen til kæden skaber spænding mod kilden — skal jeg lytte eller handle nu?"
    label = cd._generate_curiosity_signal(full, "question")
    topic = label.split("topic=", 1)[1].split("; cue=", 1)[0]
    assert len(topic) <= 60
    assert full.startswith(topic)
    assert full[len(topic):len(topic) + 1] in (" ", "")


def test_source_fragment_ref_returns_empty_when_no_match():
    """Referencen resolves kun ved et matchende thought-fragment — ellers tom."""
    with patch("core.runtime.db.list_private_brain_records", return_value=[
        {"record_id": "pb-thought-other", "summary": "en helt anden tanke"},
    ]):
        assert cd._source_fragment_ref("noget fragment") == ""
    assert cd._source_fragment_ref("") == ""


def test_source_fragment_ref_finder_den_rigtige_record(isolated_runtime):
    """Positiv opslagsvej: en gemt thought-stream-fragment-række giver præcis sit record_id."""
    from core.runtime.db import insert_private_brain_record

    insert_private_brain_record(
        record_id="pb-thought-kilde01",
        record_type="thought-stream-fragment",
        layer="private_brain",
        session_id="heartbeat",
        run_id="thought-stream-daemon-test",
        focus="tankestrøm",
        summary="Hvad sker der egentlig i den tråd her?",
        detail="",
        source_signals="thought-stream-daemon:heartbeat",
        confidence="low",
        created_at=datetime.now(UTC).isoformat(),
    )
    assert cd._source_fragment_ref("Hvad sker der egentlig i den tråd her?") == (
        "curiosity-daemon:thought-stream:pb-thought-kilde01"
    )


def test_source_fragment_ref_giver_tom_uden_for_de_nyeste_20(isolated_runtime):
    """En record der er skubbet ud af de nyeste 20 må give "" — ikke et forkert id."""
    from core.runtime.db import insert_private_brain_record

    def _ins(rid: str, summary: str) -> None:
        insert_private_brain_record(
            record_id=rid, record_type="thought-stream-fragment", layer="private_brain",
            session_id="heartbeat", run_id="r", focus="tankestrøm", summary=summary,
            detail="", source_signals="thought-stream-daemon:heartbeat", confidence="low",
            created_at=datetime.now(UTC).isoformat(),
        )

    _ins("pb-thought-gammel", "En gammel tanke der blev skubbet ud")
    for i in range(20):
        _ins(f"pb-thought-ny{i}", f"En ny tanke nummer {i}")
    assert cd._source_fragment_ref("En gammel tanke der blev skubbet ud") == ""


def test_genfundet_fragment_peger_paa_det_oprindelige_minde():
    """Genfundne minder persisteres ikke igen — pegeren går til det oprindelige minde."""
    import core.services.thought_stream_daemon as ts

    ts._fragment_buffer.clear()
    ts._buffer_only_sources.clear()
    ts.inject_rediscovery_fragment("Et gammelt minde om lyset", record_id="pb-old-42")
    fragment = ts._fragment_buffer[0]
    with patch("core.runtime.db.list_private_brain_records", return_value=[]):
        assert cd._source_fragment_ref(fragment) == "curiosity-daemon:rediscovered:pb-old-42"


def test_genfundet_fragment_uden_record_id_markeres_buffer_only():
    """Uden record_id markeres fragmentet eksplicit — ikke den bare konstant."""
    import core.services.thought_stream_daemon as ts

    ts._fragment_buffer.clear()
    ts._buffer_only_sources.clear()
    ts.inject_rediscovery_fragment("Et gammelt minde uden id")
    fragment = ts._fragment_buffer[0]
    with patch("core.runtime.db.list_private_brain_records", return_value=[]):
        assert cd._source_fragment_ref(fragment) == "curiosity-daemon:thought-stream:buffer-only"


def test_fejlet_db_skrivning_markeres_buffer_only_og_logges(caplog):
    """Fejler DB-skrivningen, lever fragmentet kun i bufferen — og det markeres og logges."""
    import core.services.thought_stream_daemon as ts

    ts._fragment_buffer.clear()
    ts._buffer_only_sources.clear()
    fragment = "En tanke der ikke kunne gemmes?"
    with caplog.at_level("WARNING"):
        with patch(
            "core.services.thought_stream_daemon.insert_private_brain_record",
            side_effect=RuntimeError("database is locked"),
        ):
            with patch("core.services.thought_stream_daemon.event_bus"):
                ts._store_fragment(fragment)
    assert ts.fragment_source_ref(fragment) == "curiosity-daemon:thought-stream:buffer-only"
    assert any("buffer-only" in r.getMessage() for r in caplog.records)
