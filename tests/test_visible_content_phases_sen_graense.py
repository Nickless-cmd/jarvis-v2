"""Svargrænsen må ikke klippe svaret — og sen tekst må ikke åbne én blok per delta.

Målt 14/12-2026 på de persisterede beskeder i ``chat-8046b986``: median
tekstblok var 3 tegn, og en enkelt besked havde 775 tekstblokke i samme runde.
Blokkene var klippet midt i ord (``ber`` + ``ø`` + ``ring``), hvilket betyder at
hver streaming-delta fik sin egen blok.

To fejl med samme rod — rækkefølgen i ``_append``:

1. Fase-sammenligningen kørte FØR nedgraderingen, så hvert delta efter grænsen
   faldt i else-grenen og åbnede en ny blok.
2. Nedgraderingen spurgte ``_graense_sat()`` midt i kaldet, så den anden del af
   SAMME svar (markøren satte grænsen, resten kom bagefter) blev degraderet til
   ``commentary``. Svaret blev klippet midt i ordet: ``Arbe`` + ``jdsfladen``.

Grænsen skal kun nedgradere en SENERE markør — ikke fortsættelsen af det svar
der satte den.
"""

from core.services.visible_content_phases import WorkContentProjection


def _tekstblokke(p: WorkContentProjection) -> list[dict]:
    return [b for b in p.blocks if b.get('type') == 'text']


def test_sen_delta_aabner_ikke_ny_blok_per_stykke():
    p = WorkContentProjection()
    p.add_text("Første del af arbejdet.\n")
    # Markøren filtreres væk, så grænsen etableres af den FØRSTE tekst efter den.
    p.add_text("[[jarvis:answer]]")
    p.add_text("Fundet. Der er tre steder der nulstiller feltet. ")

    svar = [b for b in _tekstblokke(p) if b.get('phase') == 'final_answer']
    assert len(svar) == 1, f"forudsætning: grænsen skal være sat, fik {len(svar)}"

    # Arbejdet fortsætter efter svaret: en ny runde åbner (fx et værktøjskald),
    # og parseren tagger stadig tekst som `final_answer`. Det er HER det brister.
    p.start_round()

    foer = len(_tekstblokke(p))
    for chunk in ["Ordet ", "er ", "delt ", "midt ", "over ", "to ", "linjer."]:
        p.add_text(chunk)
    efter = len(_tekstblokke(p))

    # Syv delta-stykker må give ÉN ny blok — den nye commentary-kørsel efter
    # grænsen — ikke syv. Før rettelsen gav de syv, hver på 3-7 tegn.
    assert efter - foer == 1, (
        f"delta-stykkerne åbnede {efter - foer} blokke, forventet 1 "
        f"(bloklængder: {[len(str(b.get('text') or '')) for b in _tekstblokke(p)]})"
    )


def test_svaret_klippes_ikke_midt_i_ordet():
    """Én markør: hele svaret — også resten efter markøren — er ÉN final_answer-blok."""
    p = WorkContentProjection()
    p.add_text("Arbejde.\n")
    p.add_text("[[jarvis:answer]]")
    p.add_text("Fundet")
    for chunk in [". ", "Der", " er", " tre", " steder", "."]:
        p.add_text(chunk)

    blokke = _tekstblokke(p)
    svar = [b for b in blokke if b.get('phase') == 'final_answer']
    assert len(svar) == 1, f"grænsen må kun etableres én gang, fik {len(svar)}"

    tekst = str(svar[0].get('text') or '')
    assert tekst == "Fundet. Der er tre steder.", (
        f"svaret blev delt eller klippet: {tekst!r} "
        f"(blokke: {[str(b.get('text'))[:25] for b in blokke]})"
    )

    # Arbejdet FØR markøren skal stadig være commentary.
    foer_blokke = [b for b in blokke if b.get('phase') == 'commentary']
    assert len(foer_blokke) == 1, (
        f"forventet 1 commentary-blok (arbejdet før grænsen), fik {len(foer_blokke)}"
    )
    assert str(foer_blokke[0].get('text') or '') == "Arbejde.\n"


def test_foerste_svarmarkoer_bevares_som_autoritativ_graense_ved_persistens():
    p = WorkContentProjection()
    p.add_text('Arbejde.\n[[jarvis:answer]]Svar A')
    p.start_round()
    p.add_text('[[jarvis:answer]]Sen syntese')
    texts = [b for b in p.snapshot() if b.get('type') == 'text']
    first = next(b for b in texts if b['text'] == 'Svar A')
    assert first.get('code_answer_start') is True
    assert not any(b.get('code_answer_start') for b in texts if b is not first)


def test_anden_markoer_bliver_syntese():
    """En SENERE markør åbner ikke en ny besvarelse — den teksten bliver commentary."""
    p = WorkContentProjection()
    p.add_text("[[jarvis:answer]]")
    p.add_text("Svaret.")
    # Ny runde, og parseren ser en markør igen. Grænsen er uforanderlig.
    p.start_round()
    p.add_text("[[jarvis:answer]]")
    p.add_text("Sen syntese.")
    p.add_text(" Mere syntese.")

    blokke = _tekstblokke(p)
    svar = [b for b in blokke if b.get('phase') == 'final_answer']
    assert len(svar) == 1, f"grænsen er uforanderlig, fik {len(svar)} svarblokke"
    assert str(svar[0].get('text') or '') == "Svaret."

    sen = [b for b in blokke if b.get('phase') == 'commentary']
    samlet = "".join(str(b.get('text') or '') for b in sen)
    assert "Sen syntese. Mere syntese." in samlet, (
        f"den sene tekst blev ikke samlet som syntese: {samlet!r}"
    )
