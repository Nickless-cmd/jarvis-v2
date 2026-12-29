"""Matrix-stemmernes livscyklus og visning i én synlig prompt."""
from __future__ import annotations


def build_matrix_voices_section_for_prompt() -> str | None:
    """Opdatér behov før visning, også for stemmer uden plads i prompten."""
    from core.services import central_matrix_ensemble as matrix

    # Også en tom liste er et gyldigt resultat. Del kun det målte grundlag
    # i dette kald. Visningen læser stadig livscyklussen efter opdateringen.
    grundlag = matrix._karakterer_med_behov()
    matrix.tick_matrix_lifecycle(grundlag=grundlag)
    return matrix.build_matrix_voices_section(grundlag=grundlag)
