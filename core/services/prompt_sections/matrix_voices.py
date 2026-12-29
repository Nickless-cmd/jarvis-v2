"""Matrix-stemmernes livscyklus og visning i én synlig prompt."""
from __future__ import annotations


def observe_matrix():
    """Mål kilder én gang pr. prompt uden at flytte visning eller aldring."""
    from core.services import central_matrix_ensemble as matrix

    return matrix._karakterer_med_behov()


def build_matrix_voices_section_for_prompt(*, grundlag=None) -> str | None:
    """Opdatér behov før visning, også for stemmer uden plads i prompten."""
    from core.services import central_matrix_ensemble as matrix

    # Også en tom liste er et gyldigt resultat. Del kun det målte grundlag
    # i dette kald. Visningen læser stadig livscyklussen efter opdateringen.
    if grundlag is None:
        grundlag = observe_matrix()
    matrix.tick_matrix_lifecycle(grundlag=grundlag)
    return matrix.build_matrix_voices_section(grundlag=grundlag)
