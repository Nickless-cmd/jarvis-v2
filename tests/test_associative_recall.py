"""Tests for associative memory recall system."""
from __future__ import annotations

import pytest


def _wipe_recall_state(db_path):
    """Ryd recall-tilstanden i ``db_path`` — uanset hvad ``db_core.DB_PATH`` peger på.

    Hvorfor stien er en parameter (17/10-2026): ved TEARDOWN kan
    ``isolated_runtime`` have ført ``db_core.DB_PATH`` tilbage til produktion.
    Uden en eksplicit sti rammer tabel-garantien i ``_clear_persisted_memories``
    den ægte DB — målt: én kørsel af denne fil ændrede indexet i drift fra
    ``(score DESC)`` til ``(user_id, score DESC)``.
    """
    import core.runtime.db_core as db_core

    forrige = db_core.DB_PATH
    db_core.DB_PATH = db_path
    try:
        import core.services.associative_recall as ar
        ar.recall_enabled = lambda: True
        ar.require_private_scope = lambda: "test-user"
        ar._clear_persisted_memories()
        ar._active_memories_by_user.clear()
    except Exception:  # oprydning må ikke vælte en test der ellers er færdig
        pass
    finally:
        db_core.DB_PATH = forrige


@pytest.fixture(autouse=True)
def _recall_db_i_tmp(tmp_path, monkeypatch):
    """Hele filen kører mod en tmp-DB — aldrig den ægte ``~/.jarvis-v2/state/jarvis.db``.

    Hvorfor (17/10-2026): filens autouse-wipe kalder ``_clear_persisted_memories()``
    → ``_ensure_active_memories_table()``. Den garanti migrerer nu indexet (se
    ``ensure_active_memories_schema``), og ved TEARDOWN er ``db_core.DB_PATH``
    tilbage på produktion. Målt: én kørsel af denne fil ændrede indexet i den
    ægte DB fra ``(score DESC)`` til ``(user_id, score DESC)`` — uden at nogen
    test havde bedt om det. Wiperen rørte også produktionen før migrationen,
    men dengang var ``CREATE INDEX IF NOT EXISTS`` en no-op; nu skriver den.

    ``monkeypatch.setattr`` er husets mønster (se ``test_bus.py``): ``connect()``
    læser ``DB_PATH`` ved kald, så det rerouter koordinator, wipe og read-backs
    til samme tmp-fil — uden at reloade de ~100 moduler ``isolated_runtime``
    reloader for hver test.
    """
    import core.runtime.db as db_mod
    import core.runtime.db_core as db_core

    tmp_db = tmp_path / "jarvis.db"
    monkeypatch.setattr(db_core, "DB_PATH", tmp_db, raising=False)
    # `db` re-eksporterer DB_PATH som et EGET navn (from db_core import DB_PATH),
    # så det skal peges på plads separat — ellers læser de to flader hver sin sti.
    monkeypatch.setattr(db_mod, "DB_PATH", tmp_db, raising=False)
    yield


@pytest.fixture(autouse=True)
def _clear_recall_persistence(_recall_db_i_tmp, tmp_path):
    """Stop the non-isolated recall tests leaking into the REAL runtime DB.

    Several tests in this file (e.g. test_cap_enforcement_at_five_memories)
    exercise the coordinator via ``_fresh_ar()`` WITHOUT ``isolated_runtime``,
    so ``_add_to_active`` persists rows into ``recall_active_memories`` in the
    developer's/container's real ``~/.jarvis-v2/state/jarvis.db``. Those rows
    survive the process and later make ``build_recall_prompt_section()`` return
    stale content — test_build_recall_prompt_section_empty then fails when a
    prior run (or a prior test here) left "mem-strong" behind. Clear the table
    before and after each test so recall state starts and ends empty. The
    module reload on import restores active memories from this table, so clear
    the in-memory dict too.
    """
    _wipe_recall_state(tmp_path / "jarvis.db")
    yield
    _wipe_recall_state(tmp_path / "jarvis.db")


# ---------------------------------------------------------------------------
# Task 1: DB layer tests
# ---------------------------------------------------------------------------

def test_get_experiential_memory_candidates_empty(isolated_runtime) -> None:
    db = isolated_runtime.db
    result = db.get_experiential_memory_candidates(limit=20, user_id="test-user")
    assert result == []


def test_get_experiential_memory_candidates_ordering(isolated_runtime) -> None:
    db = isolated_runtime.db
    db.insert_cognitive_experiential_memory(
        memory_id="mem-low",
        narrative="Low importance memory",
        topic="testing",
        importance=0.3,
        user_id="test-user",
    )
    db.insert_cognitive_experiential_memory(
        memory_id="mem-high",
        narrative="High importance memory",
        topic="testing",
        importance=0.9,
        user_id="test-user",
    )
    db.insert_cognitive_experiential_memory(
        memory_id="mem-mid",
        narrative="Medium importance memory",
        topic="testing",
        importance=0.6,
        user_id="test-user",
    )
    result = db.get_experiential_memory_candidates(limit=20, user_id="test-user")
    assert len(result) == 3
    # Ordered by importance DESC
    assert result[0]["memory_id"] == "mem-high"
    assert result[1]["memory_id"] == "mem-mid"
    assert result[2]["memory_id"] == "mem-low"
    # Required fields present
    assert "memory_id" in result[0]
    assert "narrative" in result[0]
    assert "topic" in result[0]
    assert "emotion_arc" in result[0]
    assert "key_lesson" in result[0]
    assert "importance" in result[0]


# ---------------------------------------------------------------------------
# Index-definition (17/10-2026)
# ---------------------------------------------------------------------------

def test_gammelt_index_paa_score_alene_rettes_til_user_id(isolated_runtime) -> None:
    """`CREATE INDEX IF NOT EXISTS` ser kun navnet — ikke definitionen.

    Maalt 17/10-2026: den levende DB havde indexet paa ``(score DESC)`` mens
    koden bad om ``(user_id, score DESC)``. SQLite svarede "findes allerede",
    og hver soegning paa ``WHERE user_id=? ORDER BY score DESC`` maatte derfor
    sortere hele tabellen. Ingen fejl, intet varsel.
    """
    import core.services.associative_recall as ar
    from core.runtime.db import connect

    with connect() as conn:
        ar.ensure_active_memories_schema(conn)
        # Genskab driftstilstanden: indexet FINDES, men daekker kun score.
        conn.execute("DROP INDEX idx_recall_active_memories_score")
        conn.execute(
            "CREATE INDEX idx_recall_active_memories_score "
            "ON recall_active_memories(score DESC)"
        )
        conn.commit()

    with connect() as conn:
        ar.ensure_active_memories_schema(conn)
        kolonner = [
            str(row[2]) for row in conn.execute(
                "PRAGMA index_info('idx_recall_active_memories_score')"
            ).fetchall() if row[2]
        ]

    assert "user_id" in kolonner, (
        "indexet daekker stadig ikke user_id — soegningen paa "
        f"WHERE user_id=? ORDER BY score DESC maa sortere hele tabellen: {kolonner}"
    )
    assert "score" in kolonner, f"sorteringskolonnen forsvandt fra indexet: {kolonner}"


def test_korrekt_index_genoprettes_ikke(isolated_runtime, caplog) -> None:
    """Sikringen maa ikke droppe et index der allerede er rigtigt."""
    import core.services.associative_recall as ar
    from core.runtime.db import connect

    with connect() as conn:
        ar.ensure_active_memories_schema(conn)
        conn.commit()

    with caplog.at_level("INFO", logger="core.services.associative_recall"):
        with connect() as conn:
            ar.ensure_active_memories_schema(conn)

    genoprettet = [r for r in caplog.records if "genoprettes" in r.getMessage()]
    assert not genoprettet, (
        "sikringen genoprettede et index der allerede var korrekt — "
        f"det er en unoedig skrivning ved hvert init: {[r.getMessage() for r in genoprettet]}"
    )


# ---------------------------------------------------------------------------
# Task 2: LLM scoring tests
# ---------------------------------------------------------------------------

def test_score_memories_returns_empty_on_no_candidates() -> None:
    import importlib
    import core.services.experiential_memory as em
    importlib.reload(em)
    result = em.score_memories_by_relevance(
        candidates=[],
        context_text="testing deployment",
        emotional_state={},
    )
    assert result == {}


def test_score_memories_fallback_on_llm_failure(monkeypatch) -> None:
    import importlib
    import core.services.experiential_memory as em
    importlib.reload(em)

    def _raise(*a, **kw):
        raise RuntimeError("offline")

    monkeypatch.setattr(em, "_call_scoring_llm", _raise)
    monkeypatch.setattr(em, "_resolve_scoring_llm_target", lambda: {"active": True, "provider": "ollama", "model": "test", "base_url": "http://localhost:11434"})

    candidates = [
        {"memory_id": "mem-1", "narrative": "We fixed a bug", "topic": "debugging", "emotion_arc": "neutral → relief", "key_lesson": "test more"},
    ]
    result = em.score_memories_by_relevance(
        candidates=candidates,
        context_text="there is a bug",
        emotional_state={"frustration": 0.6},
    )
    assert result == {}


def test_score_memories_parses_llm_response(monkeypatch) -> None:
    import importlib
    import core.services.experiential_memory as em
    importlib.reload(em)

    llm_response = '{"mem-1": 0.85, "mem-2": 0.3}'
    monkeypatch.setattr(em, "_call_scoring_llm", lambda target, prompt: llm_response)
    monkeypatch.setattr(em, "_resolve_scoring_llm_target", lambda: {"active": True})

    candidates = [
        {"memory_id": "mem-1", "narrative": "bug fix", "topic": "debugging", "emotion_arc": "", "key_lesson": ""},
        {"memory_id": "mem-2", "narrative": "refactor", "topic": "code", "emotion_arc": "", "key_lesson": ""},
    ]
    result = em.score_memories_by_relevance(
        candidates=candidates,
        context_text="we have a bug",
        emotional_state={"frustration": 0.4},
    )
    assert abs(result["mem-1"] - 0.85) < 0.001
    assert abs(result["mem-2"] - 0.3) < 0.001


# ---------------------------------------------------------------------------
# Task 3: associative_recall coordinator tests
# ---------------------------------------------------------------------------

def _fresh_ar():
    """Return freshly reloaded associative_recall module with empty state."""
    import importlib
    import core.services.associative_recall as ar
    importlib.reload(ar)
    ar.recall_enabled = lambda: True
    ar.require_private_scope = lambda: "test-user"
    return ar


def test_build_recall_prompt_section_empty() -> None:
    ar = _fresh_ar()
    result = ar.build_recall_prompt_section("anything")
    assert result == ""


def test_clear_session_recall_resets_state() -> None:
    ar = _fresh_ar()
    ar._active_state()["mem-1"] = {
        "memory_id": "mem-1",
        "narrative": "We fixed a bug",
        "topic": "debugging",
        "score": 0.85,
    }
    ar.clear_session_recall()
    assert ar._active_state() == {}
    assert ar.build_recall_prompt_section("debugging") == ""


def test_build_recall_prompt_section_formats_correctly() -> None:
    ar = _fresh_ar()
    ar._active_state()["mem-1"] = {
        "memory_id": "mem-1",
        "narrative": "We fixed a critical deployment bug together",
        "topic": "deployment",
        "score": 0.85,
    }
    result = ar.build_recall_prompt_section("deployment bug")
    assert "deployment" in result
    assert "0.85" in result
    assert "mem-1" not in result  # memory_id not exposed to prompt


def test_apply_weak_recall_to_emotions_triggers_concept() -> None:
    import importlib
    import core.services.emotion_concepts as ec_mod
    importlib.reload(ec_mod)
    ar = _fresh_ar()

    triggered = []
    original = ec_mod.trigger_emotion_concept
    ec_mod.trigger_emotion_concept = lambda concept, intensity, **kw: triggered.append((concept, intensity))

    try:
        memories = [
            {"memory_id": "mem-1", "narrative": "...", "topic": "error", "score": 0.5, "emotion_arc": "frustration → relief"},
        ]
        ar.apply_weak_recall_to_emotions(memories)
    finally:
        ec_mod.trigger_emotion_concept = original

    assert len(triggered) >= 1


def test_cap_enforcement_at_five_memories() -> None:
    ar = _fresh_ar()
    for i in range(5):
        ar._active_state()[f"mem-{i}"] = {
            "memory_id": f"mem-{i}",
            "narrative": f"Memory {i}",
            "topic": "test",
            "score": 0.5 + i * 0.05,
        }
    assert len(ar._active_state()) == 5

    ar._add_to_active({
        "memory_id": "mem-strong",
        "narrative": "Very relevant memory",
        "topic": "test",
        "score": 0.95,
    })
    assert len(ar._active_state()) == 5
    assert "mem-0" not in ar._active_state()  # weakest (0.5) evicted
    assert "mem-strong" in ar._active_state()


def test_topic_repetition_multiplier() -> None:
    ar = _fresh_ar()
    ar._record_topic("deployment")
    ar._record_topic("deployment")
    ar._record_topic("deployment")
    multiplier = ar._get_topic_multiplier("deployment")
    assert abs(multiplier - 1.5) < 0.001


def test_topic_multiplier_resets_after_ten_messages() -> None:
    ar = _fresh_ar()
    for _ in range(10):
        ar._record_topic("other")
    ar._record_topic("deployment")
    multiplier = ar._get_topic_multiplier("deployment")
    assert multiplier == 1.0  # Not enough repetitions


# ---------------------------------------------------------------------------
# Task 4: cognitive_state_assembly integration test
# ---------------------------------------------------------------------------

def test_cognitive_state_includes_recall_section(isolated_runtime) -> None:
    """When active memories exist, cognitive state includes them."""
    import importlib
    import core.services.associative_recall as ar_mod
    importlib.reload(ar_mod)

    ar_mod.recall_enabled = lambda: True
    ar_mod.require_private_scope = lambda: "test-user"
    ar_mod._active_state()["mem-test"] = {
        "memory_id": "mem-test",
        "narrative": "We debugged a tricky race condition together",
        "topic": "concurrency",
        "score": 0.88,
    }

    import core.services.cognitive_state_assembly as csa
    importlib.reload(csa)

    result = csa.build_cognitive_state_for_prompt(compact=False)
    assert result is not None
    assert "concurrency" not in result and "race condition" not in result


def test_active_associations_never_cross_users(monkeypatch):
    ar = _fresh_ar()
    current = {"uid": "u1"}
    monkeypatch.setattr(ar, "require_private_scope", lambda: current["uid"])
    ar._add_to_active({
        "memory_id": "m1", "narrative": "database migration",
        "topic": "database", "score": 0.9,
    })
    current["uid"] = "u2"
    assert ar.build_recall_prompt_section("database migration") == ""


def test_association_must_match_current_query():
    ar = _fresh_ar()
    ar._add_to_active({
        "memory_id": "m1", "narrative": "database migration",
        "topic": "database", "score": 0.9,
    })
    assert ar.build_recall_prompt_section("middag og vejret") == ""
    assert "database migration" in ar.build_recall_prompt_section("database migration")


def test_same_turn_association_reuses_semantic_recall_without_new_work():
    ar = _fresh_ar()
    results = [
        {
            "source": "brain",
            "text": "Tidligere deployment viste en race under genstart",
            "native_score": 0.82,
            "score": 0.61,
            "lexical": 0.18,
        },
        {
            "source": "workspace",
            "text": "Direkte fakta om deployment",
            "native_score": 0.95,
            "score": 0.90,
            "lexical": 0.20,
        },
        {
            "source": "session_summary",
            "text": "deployment deployment deployment",
            "native_score": 0.90,
            "score": 0.90,
            "lexical": 0.90,
        },
    ]

    section, selected = ar.build_same_turn_association_section("genstart deploy", results)

    assert [item["source"] for item in selected] == ["brain"]
    assert "AKTUEL BESKED" in section
    assert "race under genstart" in section


def test_same_turn_association_rejects_polysemous_shared_word():
    """Målt 30/12-2026: «mål associationerne» valgte to session_summary-spor
    der kun delte det polyseme ord «mål» (goal_reporter-dækning og ugentlig
    trust-måling). De handler ikke om beskeden og skal ikke være associationer."""
    ar = _fresh_ar()
    results = [
        {
            "source": "session_summary",
            "text": "[2026-12-11] Emne: Dækningskriteriet i goal_reporter måles på en "
                    "tids-bundet akse (16,1 %) frem for den mål-bundne akse.",
            "native_score": 0.54, "score": 0.4487, "lexical": 0.5,
        },
        {
            "source": "session_summary",
            "text": "[2026-11-22] Emne: Ugentlig trust-måling for goal_f49be41158cf.",
            "native_score": 0.50, "score": 0.4337, "lexical": 0.5,
        },
    ]
    section, selected = ar.build_same_turn_association_section(
        "mål associationerne", results,
    )
    assert selected == []
    assert section == ""


def test_same_turn_association_keeps_real_shared_content_word():
    """En ægte association deler et ikke-polysemt indholdsord med beskeden."""
    ar = _fresh_ar()
    results = [
        {
            "source": "session_summary",
            "text": "[2026-12-30] Emne: Associationerne i prompten — deployment-status "
                    "og oprydning i session-resuméer.",
            "native_score": 0.60, "score": 0.67, "lexical": 0.5,
        },
    ]
    section, selected = ar.build_same_turn_association_section(
        "vis associationerne", results,
    )
    assert len(selected) == 1
    assert "AKTUEL BESKED" in section


def test_same_turn_association_requires_native_semantic_strength():
    ar = _fresh_ar()
    section, selected = ar.build_same_turn_association_section(
        "deploy",
        [{
            "source": "brain", "text": "svagt minde", "native_score": 0.3,
            "score": 0.8, "lexical": 0.1,
        }],
    )
    assert section == ""
    assert selected == []


def test_observe_assoc_recall_scalar_only(monkeypatch):
    """Fase 3 (§23.3 #4): hot-path recall melder scalar-metadata (aldrig indhold) →
    memory/recall observe + eventbus. private_brain_share korrekt."""
    from core.services import associative_recall as ar
    import core.services.central_core as cc
    import core.eventbus.bus as bus

    observed, published = [], []
    monkeypatch.setattr(cc, "central",
                        lambda: type("C", (), {"observe": lambda s, e: observed.append(dict(e))})())
    monkeypatch.setattr(bus.event_bus, "publish", lambda k, p=None, **kw: published.append((k, p)))

    memories = [
        {"score": 0.8, "source_table": "experiential_memory", "narrative": "HEMMELIG NARRATIV"},
        {"score": 0.4, "source_table": "private_brain_records", "narrative": "mere"},
    ]
    ar._observe_assoc_recall(memories)

    ev = observed[0]
    assert (ev["cluster"], ev["nerve"]) == ("memory", "recall")
    assert ev["result_count"] == 2 and ev["top_score"] == 0.8
    assert ev["private_brain_share"] == 0.5
    assert "HEMMELIG" not in str(ev)  # intet indhold lækket
    assert any(k == "memory.recall" for k, _ in published)


def test_observe_assoc_recall_empty(monkeypatch):
    from core.services import associative_recall as ar
    import core.services.central_core as cc
    seen = []
    monkeypatch.setattr(cc, "central",
                        lambda: type("C", (), {"observe": lambda s, e: seen.append(e)})())
    ar._observe_assoc_recall([])
    assert seen[0]["result_count"] == 0 and seen[0]["private_brain_share"] == 0.0


# ---------------------------------------------------------------------------
# Isolation fra produktionen (17/10-2026)
# ---------------------------------------------------------------------------

def _syntetisk_prod_db(tmp_path):
    """En SYNТЕТISK «produktions»-base i tmp — aldrig den levende.

    Målt 17/12-2026: testene læste den ægte ``~/.jarvis-v2/state/jarvis.db``
    read-only for at se om skrivningen lækkede dertil. En almindelig test må
    ikke afhænge af levende produktionsdata; filen her har samme tabelform.
    """
    import sqlite3
    from pathlib import Path

    syn = Path(tmp_path) / "syntetisk-produktion" / "jarvis.db"
    syn.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(syn))
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS recall_active_memories "
            "(memory_id TEXT, score REAL)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_recall_active_memories_score "
            "ON recall_active_memories(score)"
        )
        conn.commit()
    finally:
        conn.close()
    return syn


def _tael_raekker(db_sti, memory_id):
    """Tæl uden at kunne skrive — en verifikation må ikke forurene det den måler.

    Målt 4/11-2026: funktionen åbnede produktionsbasen SKRIVBART blot for at
    tælle, og `sqlite3.connect` ville oprette filen hvis den ikke fandtes. En
    test der beviser at skrivningen lander i tmp, kunne altså selv skrive i
    drift. `_afvis_skrivning_til_prod_db` fælder nu den slags åbninger.
    """
    import sqlite3
    from pathlib import Path

    if not Path(db_sti).is_file():
        return 0
    conn = sqlite3.connect(f"file:{db_sti}?mode=ro", uri=True)
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM recall_active_memories WHERE memory_id=?",
            (memory_id,),
        ).fetchone()[0]
    finally:
        conn.close()


def test_denne_fil_peger_paa_en_tmp_db(tmp_path):
    """Autouse-værnet skal pege på NETOP denne tests tmp-fil — ikke bare væk fra prod.

    Strammet 17/10-2026: den løse variant (``!= produktion``) bestod også med
    værnet slået fra, fordi den omgivende ``DB_PATH`` tilfældigvis var en tmp-sti
    fra en tidligere test. En test der består af den grund måler ingenting.
    """
    from pathlib import Path

    import core.runtime.db_core as db_core

    assert Path(db_core.DB_PATH) == tmp_path / "jarvis.db", (
        "autouse-værnet repointede ikke DB_PATH til denne tests tmp-fil — så kan "
        f"testen skrive i en anden DB end den den tror: {db_core.DB_PATH}"
    )


def test_skrivning_lander_i_tmp_og_ikke_i_produktion(tmp_path):
    """Ikke bare stien — den faktiske række. Koordinatoren skriver i tmp, ikke drift."""
    probe = "iso-probe-17okt"
    ar = _fresh_ar()
    ar._persist_active_memory({
        "memory_id": probe,
        "narrative": "isolation probe",
        "topic": "test",
        "emotion_arc": "",
        "importance": 0.5,
        "score": 0.5,
    })
    assert _tael_raekker(tmp_path / "jarvis.db", probe) == 1, (
        "skrivningen landede ikke i denne tests tmp-DB"
    )
    assert _tael_raekker(_syntetisk_prod_db(tmp_path), probe) == 0, (
        "skrivningen lækkede til den syntetiske produktion"
    )


def test_wipe_skriver_til_den_givne_sti_ikke_til_db_path(tmp_path, monkeypatch):
    """Wipen må ikke følge en omgivende DB_PATH — den skal skrive hvor den får besked.

    Dette er det bærende led: ved teardown peger ``db_core.DB_PATH`` på
    produktionen, og en wipe der læste den ville migrere den ægte DB. Målt
    17/10-2026: det var præcis hvad der skete, indtil stien blev en parameter.
    """
    import sqlite3
    from pathlib import Path

    import core.runtime.db_core as db_core

    produktion = _syntetisk_prod_db(tmp_path)

    def index_sql():
        conn = sqlite3.connect(f"file:{produktion}?mode=ro", uri=True)
        try:
            row = conn.execute(
                "SELECT sql FROM sqlite_master "
                "WHERE name='idx_recall_active_memories_score'"
            ).fetchone()
            return row[0] if row else None
        finally:
            conn.close()

    foer = index_sql()
    monkeypatch.setattr(db_core, "DB_PATH", produktion, raising=False)
    anden = tmp_path / "anden.db"

    _wipe_recall_state(anden)

    assert anden.exists(), "wipen skrev ikke til den sti den fik"
    assert Path(db_core.DB_PATH) == produktion, "wipen efterlod DB_PATH ændret"
    assert index_sql() == foer, (
        "wipen fulgte den omgivende DB_PATH og migrerede produktions-DB'en"
    )


def test_significant_terms_ignorerer_pronomen_og_spoergeord():
    """«hvad husker du om dig og mig» må ikke matche på pronomener.

    Målt 30/12-2026: queryen matchede to «Forsæt»-minder på ordet «dig», fordi
    stopord-listen kun havde otte funktionsord.
    """
    from core.services.associative_recall import (
        _association_matches,
        _significant_terms,
    )

    termer = _significant_terms("hvad husker du om dig og mig?")
    assert "dig" not in termer and "mig" not in termer and "hvad" not in termer
    assert not _association_matches(
        "hvad husker du om dig og mig?",
        {"topic": "Forsæt, claude hjælpe dig..", "narrative": "Bjørn ville have tempo."},
    )
    assert _association_matches(
        "hvad husker du om muse og nexus?",
        {"topic": "Muse byggede Nexus-fladen", "narrative": ""},
    )
