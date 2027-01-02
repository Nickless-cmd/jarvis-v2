"""Matrix-stemmernes livscyklus og visning i én synlig prompt."""
from __future__ import annotations

from core.services import matrix_timing as timing


def submit_matrix(submit):
    """Queue only the observation and carry a monotonic timestamp to its worker."""
    return submit("matrix_observation", observe_matrix, queued=timing.submitted())


def observe_matrix(*, queued=None):
    """Mål kilder én gang pr. prompt uden at flytte visning eller aldring."""
    from core.services.central_excess import matrix_inventory

    with timing.stage("observe", queued=queued), matrix_inventory():
        from core.services import central_matrix_ensemble as matrix

        return matrix._karakterer_med_behov()


def build_matrix_voices_section_from_future(future, resolve, insert):
    """Resolve at the original position. A timeout must not trigger a second read."""
    observations = resolve(future, "matrix_observation")
    if observations is not None:
        with timing.stage("render"):
            text = build_matrix_voices_section_for_prompt(grundlag=observations)
            timing.measure("insert", insert, 6, "matrix ensemble voices", text)


def build_matrix_voices_section_for_prompt(*, grundlag=None) -> str | None:
    """Opdatér behov før visning, også for stemmer uden plads i prompten."""
    from core.services import central_matrix_ensemble as matrix

    # Også en tom liste er et gyldigt resultat. Del kun det målte grundlag
    # i dette kald. Visningen læser stadig livscyklussen efter opdateringen.
    if grundlag is None:
        grundlag = observe_matrix()
    timing.measure("tick", matrix.tick_matrix_lifecycle, grundlag=grundlag)
    return timing.measure("render", matrix.build_matrix_voices_section, grundlag=grundlag)
