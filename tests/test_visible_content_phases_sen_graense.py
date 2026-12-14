"""Sen tekst efter svargrænsen må ikke åbne én blok per delta.

Målt 14/12-2026 på de persisterede beskeder i ``chat-8046b986``: median
tekstblok var 3 tegn, og en enkelt besked havde 775 tekstblokke i samme runde.
Blokkene var klippet midt i ord (``ber`` + ``ø`` + ``ring``), hvilket betyder at
hver streaming-delta fik sin egen blok.

Tilstanden der udløser det: grænsen ER sat (der findes en ``final_answer``-blok),
og parseren bliver ved med at tagge tekst som ``final_answer`` — det gør den for
resten af turen, også arbejdet der fortsætter efter svaret. I ``_append`` blev
fasen sammenlignet FØR den blev nedgraderet, så hvert delta faldt i else-grenen
og åbnede en ny blok.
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

    # Seks delta-stykker må give ÉN ny blok — den nye commentary-kørsel efter
    # grænsen — ikke seks. Før rettelsen gav de seks, hver på 3-7 tegn.
    assert efter - foer == 1, (
        f"delta-stykkerne åbnede {efter - foer} blokke, forventet 1 "
        f"(bloklængder: {[len(str(b.get('text') or '')) for b in _tekstblokke(p)]})"
    )


def test_sen_tekst_samles_i_en_blok_efter_graensen():
    p = WorkContentProjection()
    p.add_text("Arbejde.\n")
    p.add_text("[[jarvis:answer]]")
    p.add_text("Fundet.")
    for chunk in [". ", "Der", " er", " tre", " steder", "."]:
        p.add_text(chunk)

    blokke = _tekstblokke(p)
    svar = [b for b in blokke if b.get('phase') == 'final_answer']
    assert len(svar) == 1, f"grænsen må kun etableres én gang, fik {len(svar)}"

    efter_blokke = [b for b in blokke if b.get('phase') == 'commentary']
    # To commentary-blokke: arbejdet før grænsen, og arbejdet efter den. Den
    # sene tekst skal være ÉN blok — ikke seks.
    assert len(efter_blokke) == 2, (
        f"forventet 2 commentary-blokke, fik {len(efter_blokke)}: "
        f"{[str(b.get('text'))[:25] for b in efter_blokke]}"
    )
    sen = str(efter_blokke[-1].get('text') or '')
    assert sen == ". Der er tre steder.", f"den sene tekst blev delt op: {sen!r}"
