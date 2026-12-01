"""Curriculum run attempts — kontrakten for intervention → udførelsesforsøg.

Fase 1 i den epistemiske feedback-sløjfe (1/12-2026). Testene dækker begge
retninger: at forbindelsen bliver varig, og at den ikke opfinder identiteter
den ikke kan bevise.
"""
from __future__ import annotations


def _modul():
    return __import__(
        "core.runtime.db_curriculum_attempts",
        fromlist=["record_attempt"],
    )


def test_record_attempt_gemmer_forbindelsen(isolated_runtime) -> None:
    """Et født run skal give én varig række med det FAKTISKE run-id."""
    m = _modul()

    udfald = m.record_attempt(
        "task-abc", "autonomous-123", domain="slutter-uden-evidens", session_id="s1"
    )

    assert udfald == "created"
    raekker = m.list_attempts(task_id="task-abc")
    assert len(raekker) == 1
    assert raekker[0]["run_id"] == "autonomous-123"
    assert raekker[0]["domain"] == "slutter-uden-evidens"
    assert raekker[0]["session_id"] == "s1"


def test_samme_forsoeg_to_gange_giver_én_raekke_og_bevarer_tidspunkt(isolated_runtime) -> None:
    """Gentaget callback er den SAMME kendsgerning — ikke en ny.

    En dublet maa hverken give to rækker (falsk dobbelt-forsøg) eller overskrive
    det oprindelige `started_at` (tabt historik).
    """
    m = _modul()
    foerste = m.record_attempt(
        "task-abc", "autonomous-123", started_at="2026-12-01T12:00:00+00:00"
    )
    anden = m.record_attempt(
        "task-abc", "autonomous-123", started_at="2026-12-01T23:59:00+00:00"
    )

    assert foerste == "created"
    assert anden == "existing"
    raekker = m.list_attempts(task_id="task-abc")
    assert len(raekker) == 1
    assert raekker[0]["started_at"] == "2026-12-01T12:00:00+00:00"


def test_flere_forsoeg_for_samme_intervention_overskriver_ikke(isolated_runtime) -> None:
    """En retry giver et NYT forsøg; det gamle maa ikke forsvinde.

    Det var netop hvad `artifact_ref` ikke kunne: ét felt, overskrevet ved hvert
    `update_task`.
    """
    m = _modul()
    m.record_attempt("task-abc", "autonomous-1", domain="dom")
    m.record_attempt("task-abc", "autonomous-2", domain="dom")
    m.record_attempt("task-abc", "autonomous-3", domain="dom")

    raekker = m.list_attempts(task_id="task-abc")
    assert [r["run_id"] for r in raekker] == [
        "autonomous-1",
        "autonomous-2",
        "autonomous-3",
    ]
    assert m.attempt_count("task-abc") == 3


def test_historisk_task_uden_forsoeg_faar_ingen_opfundet_identitet(isolated_runtime) -> None:
    """En task fra før relationen fandtes har ingen verificerbar run-identitet.

    Tom liste er det ærlige svar — ikke en gættet reference.
    """
    m = _modul()

    assert m.list_attempts(task_id="task-fra-30-oktober") == []
    assert m.attempt_count("task-fra-30-oktober") == 0


def test_tom_identitet_afvises_og_skriver_intet(isolated_runtime) -> None:
    """Uden både task_id og run_id findes ingen relation at gemme."""
    m = _modul()

    assert m.record_attempt("", "autonomous-1") == "failed"
    assert m.record_attempt("task-abc", "") == "failed"
    assert m.list_attempts(limit=100) == []


def test_domaene_og_task_er_adskilte_akser(isolated_runtime) -> None:
    """Flere interventioner i samme domæne skal kunne ses særskilt."""
    m = _modul()
    m.record_attempt("task-1", "run-1", domain="slutter-uden-evidens")
    m.record_attempt("task-2", "run-2", domain="slutter-uden-evidens")
    m.record_attempt("task-3", "run-3", domain="andet-domæne")

    i_domaenet = m.list_attempts(domain="slutter-uden-evidens")
    assert {r["task_id"] for r in i_domaenet} == {"task-1", "task-2"}
    assert m.attempt_count("task-1") == 1
    assert m.attempt_count("task-2") == 1
    assert m.attempt_count("task-3") == 1


def test_relationen_roerer_ikke_origin_ref_eller_artifact_ref(isolated_runtime) -> None:
    """Forbindelsen maa ikke laane de to felter der allerede har en betydning."""
    from core.services import runtime_tasks

    m = _modul()
    t = runtime_tasks.create_task(
        kind="curriculum-focus",
        goal="lær x",
        origin="test",
        scope="slutter-uden-evidens",
    )
    m.record_attempt(t["task_id"], "autonomous-9", domain="slutter-uden-evidens")

    efter = runtime_tasks.get_task(t["task_id"])
    assert efter["origin_ref"] == ""
    assert efter["artifact_ref"] == ""
