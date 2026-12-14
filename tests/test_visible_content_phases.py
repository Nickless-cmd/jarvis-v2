import pytest

from core.services.visible_content_phases import ContentPhaseStream, project_work_blocks


@pytest.mark.parametrize('split', range(18))
def test_partial_answer_marker_is_content_only_and_chunk_independent(split):
    raw = 'Working.\n[[jarvis:answer]]Answer A.\n[[jarvis:commentary]]Continuing.'
    parser = ContentPhaseStream()
    parts = parser.feed(raw[:split]) + parser.feed(raw[split:]) + parser.flush()
    assert ''.join(text for _, text in parts) == 'Working.\nAnswer A.\nContinuing.'
    assert ''.join(text for phase, text in parts if phase == 'final_answer') == 'Answer A.\n'
    assert all(phase in {'commentary', 'final_answer'} for phase, _ in parts)


def test_quoted_and_fenced_markers_stay_literal():
    raw = '> [[jarvis:answer]]quoted\n```txt\n[[jarvis:answer]]example\n```\nWorking.'
    parser = ContentPhaseStream()
    parts = parser.feed(raw) + parser.flush()
    assert parts == [('commentary', raw)]


def test_persisted_partial_answer_keeps_its_position_before_later_tools():
    blocks = [{'type': 'text', 'text': 'Work\n[[jarvis:answer]]Answer A.'},
              {'type': 'tool_use', 'id': 'b', 'name': 'bash'},
              {'type': 'text', 'text': 'More work.'}]
    result = project_work_blocks(blocks)
    assert [(b.get('text'), b.get('phase')) for b in result if b['type'] == 'text'] == [
        ('Work\n', 'commentary'), ('Answer A.', 'final_answer'), ('More work.', 'commentary')]
    assert result[2]['id'] == 'b'
    assert not any(b.get('delivery') for b in result)


def test_runtime_invocation_boundary_resets_content_role_without_moving_partial_answer():
    """Den FØRSTE svargrænse bliver stående — positionen flyttes aldrig.

    Kernen er ``blocks[2]['id'] == 'b'``: værktøjskaldet beholder sin plads, og den
    delvise besvarelse bliver ikke flyttet ned. Fasefordelingen er ændret 10/12-2026
    til første-vinder: en senere markør åbner ikke en ny besvarelse, så ``Answer B.``
    bliver syntese. Grænsen låser præsentationen, ikke indholdet — teksten efter den
    læses uden for hovedfoldet, fordi klienten finder den første grænse.
    """
    from core.services.visible_content_phases import WorkContentProjection
    content = WorkContentProjection()
    content.add_text('[[jarvis:answer]]Answer A.')
    content.start_round()
    content.add_text('Next synthesis.')
    content.announce_tool({'id':'b', 'function':{'name':'bash', 'arguments':'{}'}})
    content.add_text('[[jarvis:answer]]Answer B.')
    blocks = content.snapshot()
    assert [(b.get('text'), b.get('phase')) for b in blocks if b['type'] == 'text'] == [
        ('Answer A.', 'final_answer'), ('Next synthesis.', 'commentary'), ('Answer B.', 'commentary')]
    assert blocks[2]['id'] == 'b'


_SVAR_A = (
    "Tre ting er leveret, og den vigtigste af dem var ikke den du bad om — det var den du "
    "ikke bad om. Mobilen har html-typen nu, og parser og renderer kendte den ikke, saa en "
    "flade der virkede i Desk forsvandt paa telefonen. Grenen kalder WidgetFlade — den "
    "sandkasse der allerede findes der, med serverens CSP og originWhitelist. Jeg byggede "
    "ikke en anden vej; jeg kaldte den der var maalt. Prompten instruerer den nu."
)
_SVAR_B = _SVAR_A.replace(
    "Prompten instruerer den nu.",
    "Prompten instruerer den nu, og baggrunden er et krav jeg laeser hver tur.",
)


def test_dublet_observer_taeller_men_bevarer_begge_svar(monkeypatch, tmp_path):
    """Vagten maaler, den sletter intet: begge blokke skal staa tilbage."""
    import json as _json
    from core.services import visible_svar_dublet_taeller as taeller

    log = tmp_path / "svar_dublet.jsonl"
    monkeypatch.setattr(taeller, "_LOG_PATH", log)
    monkeypatch.setattr(taeller, "_dag_cache", None)
    monkeypatch.setattr(taeller, "_sidste_signatur", None)

    from core.services.visible_content_phases import WorkContentProjection

    c = WorkContentProjection()
    c.round_key = "visible-abc123:round:1"
    c.add_text("[[jarvis:answer]]" + _SVAR_A)
    c.start_round()
    c.round_key = "visible-abc123:round:3"
    c.add_text("[[jarvis:answer]]" + _SVAR_B)

    blocks = c.snapshot()
    tekster = [b["text"] for b in blocks if b.get("type") == "text"]
    assert tekster == [_SVAR_A, _SVAR_B], "observatoeren maa ikke fjerne en blok"

    linjer = [l for l in log.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(linjer) == 1
    post = _json.loads(linjer[0])
    assert post["antal"] == 2
    assert post["run_id"] == "visible-abc123"


def test_dublet_observer_skriver_ikke_ved_et_enkelt_svar(monkeypatch, tmp_path):
    from core.services import visible_svar_dublet_taeller as taeller

    log = tmp_path / "svar_dublet.jsonl"
    monkeypatch.setattr(taeller, "_LOG_PATH", log)
    monkeypatch.setattr(taeller, "_dag_cache", None)
    monkeypatch.setattr(taeller, "_sidste_signatur", None)

    from core.services.visible_content_phases import WorkContentProjection

    c = WorkContentProjection()
    c.round_key = "visible-ensvar:round:1"
    c.add_text("[[jarvis:answer]]" + _SVAR_A)
    c.snapshot()

    assert not log.exists() or not log.read_text(encoding="utf-8").strip()


def test_dublet_observer_ignorerer_korte_gentagelser(monkeypatch, tmp_path):
    """«Nu koerer jeg testene» to gange er tale, ikke et gentaget svar."""
    from core.services import visible_svar_dublet_taeller as taeller

    log = tmp_path / "svar_dublet.jsonl"
    monkeypatch.setattr(taeller, "_LOG_PATH", log)
    monkeypatch.setattr(taeller, "_dag_cache", None)
    monkeypatch.setattr(taeller, "_sidste_signatur", None)

    from core.services.visible_content_phases import WorkContentProjection

    c = WorkContentProjection()
    for runde in (1, 3):
        c.round_key = f"visible-kort:round:{runde}"
        c.add_text("Nu koerer jeg testene.")
        c.start_round()
    c.snapshot()

    assert not log.exists() or not log.read_text(encoding="utf-8").strip()


def test_dublet_observer_giver_en_linje_pr_besked(monkeypatch, tmp_path):
    """En tredje gentagelse er samme haendelse — ikke en ny."""
    from core.services import visible_svar_dublet_taeller as taeller

    log = tmp_path / "svar_dublet.jsonl"
    monkeypatch.setattr(taeller, "_LOG_PATH", log)
    monkeypatch.setattr(taeller, "_dag_cache", None)
    monkeypatch.setattr(taeller, "_sidste_signatur", None)

    from core.services.visible_content_phases import WorkContentProjection

    c = WorkContentProjection()
    for runde in (1, 3, 5):
        c.round_key = f"visible-tre:round:{runde}"
        c.add_text("[[jarvis:answer]]" + _SVAR_A)
        c.start_round()

    blocks = c.snapshot()
    assert sum(1 for b in blocks if b.get("type") == "text") == 3
    linjer = [l for l in log.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(linjer) == 1, "en besked giver en linje, uanset hvor mange gange den gentages"


@pytest.mark.parametrize('split', range(60))
def test_marker_glued_to_a_sentence_switches_phase_and_never_shows(split):
    leaked = 'er installer-pakkerne ude.[[jarvis:answer]]\nAlt er lukket.'
    parser = ContentPhaseStream()
    parts = parser.feed(leaked[:split]) + parser.feed(leaked[split:]) + parser.flush()
    joined = {}
    for phase, text in parts:
        joined[phase] = joined.get(phase, '') + text
    assert joined == {'commentary': 'er installer-pakkerne ude.', 'final_answer': '\nAlt er lukket.'}


@pytest.mark.parametrize('text', [
    'Skriv `[[jarvis:answer]]` før første ord.',
    '> [[jarvis:answer]] i et citat',
    '```\nko [[jarvis:answer]]\n```\n',
])
def test_quoted_marker_mid_line_stays_commentary_text(text):
    parser = ContentPhaseStream()
    assert parser.feed(text) + parser.flush() == [('commentary', text)]


def test_forced_round_moves_the_answer_boundary_past_the_rejected_promise():
    """Hollow-værnet kører EFTER svaret er streamet. Løftet må ikke blive turens svar.

    Målt 10/12-2026: værnet tvang en runde efter slutsvaret, så turen fik to
    slutsvar og Desk-hovedet kunne ikke folde. Mærket flytter grænsen til runden
    værnet selv fremtvang — løftet bliver arbejde, ikke svar.
    """
    from core.services.visible_content_phases import WorkContentProjection

    content = WorkContentProjection()
    content.add_text('Jeg kører testene nu.')
    assert content.toolless_closing_answer() == 'Jeg kører testene nu.'

    content.mark_forced_round()
    assert content.toolless_closing_answer() == '', 'løftet må ikke blive svargrænsen'

    content.start_round()
    content.add_text('Testene er kørt: 145 grønne.')
    assert content.toolless_closing_answer() == 'Testene er kørt: 145 grønne.'


def test_multiple_declared_answers_leave_the_first_as_the_turn_s_answer():
    """Fire runder med hver sin markør gav fire slutbeskeder i Desk (målt 10/12-2026).

    Den FØRSTE markør er turens svargrænse, og den er uforanderlig. En senere markør
    åbner ikke en ny besvarelse; ``_append`` giver dens tekst ``commentary``, så der
    aldrig findes to svarblokke at vælge imellem. ``stamp_closing_boundary`` stempler
    den første og degraderer intet — teksten efter den læses uden for hovedfoldet.
    """
    from core.services.visible_content_phases import WorkContentProjection

    content = WorkContentProjection()
    content.round_key = 'run:round:0'
    content.add_text('Første svar.[[jarvis:answer]]\nSvar et.')
    content.announce_tool({'id': 't1', 'function': {'name': 'bash'}})
    content.settle_tools([{'id': 't1', 'input': {}}], [])
    content.round_key = 'run:round:1'
    content.add_text('Mere arbejde.')
    content.announce_tool({'id': 't2', 'function': {'name': 'bash'}})
    content.settle_tools([{'id': 't2', 'input': {}}], [])
    content.round_key = 'run:round:2'
    content.add_text('Andet svar.[[jarvis:answer]]\nSvar to.')

    svar = content.declared_closing_answer()
    assert svar == 'Svar et.', 'den første deklarerede blok er turens uforanderlige grænse'
    content.stamp_closing_boundary()

    final = [b for b in content.blocks if b.get('type') == 'text' and b.get('phase') == 'final_answer']
    assert len(final) == 1, f'kun én final_answer-blok må findes, fik {len(final)}'
    assert str(final[0].get('text') or '').strip() == 'Svar et.'
    assert final[0].get('delivery') == 'terminal'
    assert content.closing_first is not None


def test_graensen_er_unik_foer_leveringen_ikke_kun_efter():
    """Under streamet findes ``delivery: 'terminal'`` endnu ikke.

    Målt 10/12-2026: klienten viste to slutbeskeder midt i turen, fordi grænsen først
    blev entydig ved levering. Klienten faldt derfor tilbage på ``phase`` og fandt to
    kandidater. Den første markør er grænsen fra det øjeblik den når fronten, og en
    senere markør bliver syntese — ikke et nyt svar.
    """
    from core.services.visible_content_phases import WorkContentProjection

    content = WorkContentProjection()
    content.round_key = 'run:round:0'
    content.add_text('Første svar.[[jarvis:answer]]\nSvar et.')
    content.announce_tool({'id': 't1', 'function': {'name': 'bash'}})
    content.settle_tools([{'id': 't1', 'input': {}}], [])
    content.round_key = 'run:round:2'
    content.add_text('Andet svar.[[jarvis:answer]]\nSvar to.')

    final = [b for b in content.blocks if b.get('type') == 'text' and b.get('phase') == 'final_answer']
    assert len(final) == 1, f'kun én final_answer må findes under streamet, fik {len(final)}'
    assert str(final[0].get('text') or '').strip() == 'Svar et.'
    assert final[0].get('delivery') is None, 'leveringen er ikke sket endnu — grænsen må allerede være unik'


# ── Tomme tool-hændelser må ikke opfinde runder (målt 10/12-2026) ──────────
# En provider kan sende en tool-call-hændelse med en TOM liste. Kaldestedet
# skrev `for _tc in (item.tool_calls or [None])`, så hændelsen blev til ét
# `note_tool(None)` → `announce_tool(None)` → `start_round()`, der nulstiller
# `text_index`. Næste delta åbnede derfor en ny blok: 886 tekstblokke i én
# runde, nul `tool_use` imellem, 1-8 tegn hver. Teksten var sammenhængende;
# kun projektionen var splittet.

_DELTAER = ['Gen', 'start', 'en', ' er', ' verific', 'er', 'et', ',', ' og',
            ' beg', 'ge', ' modes', ' er', ' målt']


def _tekstblokke(content):
    return [b for b in content.snapshot() if b.get('type') == 'text']


def test_tom_tool_haendelse_splitter_ikke_teksten():
    """`announce_tool(None)` er ikke en runde — teksten bliver ÉN blok."""
    from core.services.visible_content_phases import WorkContentProjection
    content = WorkContentProjection()
    for delta in _DELTAER:
        content.add_text(delta)
        content.announce_tool(None)
    blokke = _tekstblokke(content)
    assert len(blokke) == 1
    assert blokke[0]['text'] == ''.join(_DELTAER)
    assert not any(b.get('type') == 'tool_use' for b in content.snapshot())


def test_et_aegte_kald_aabner_praecis_en_ny_tekstblok():
    """Et værktøjskald skiller teksten før og efter — men kun én gang."""
    from core.services.visible_content_phases import WorkContentProjection
    content = WorkContentProjection()
    for i, delta in enumerate(_DELTAER):
        content.add_text(delta)
        if i == 6:
            content.announce_tool({'id': 't1', 'function': {'name': 'bash', 'arguments': '{}'}})
    blokke = _tekstblokke(content)
    assert len(blokke) == 2
    assert blokke[0]['text'] == ''.join(_DELTAER[:7])
    assert blokke[1]['text'] == ''.join(_DELTAER[7:])


def test_parallelle_kald_i_et_batch_giver_ikke_ekstra_tekstblokke():
    """Tre kald i samme batch er tre værktøjsblokke, ikke tre tekstopdelinger."""
    from core.services.visible_content_phases import WorkContentProjection
    content = WorkContentProjection()
    for i, delta in enumerate(_DELTAER):
        content.add_text(delta)
        if i == 6:
            for tid in ('t1', 't2', 't3'):
                content.announce_tool({'id': tid, 'function': {'name': 'bash', 'arguments': '{}'}})
    assert len(_tekstblokke(content)) == 2
    assert len([b for b in content.snapshot() if b.get('type') == 'tool_use']) == 3


def test_tom_haendelse_efter_graensen_roerer_ikke_svaret():
    """En tom hændelse må hverken åbne en ny blok eller flytte grænsen.

    To blokke er den korrekte projektion: markøren selv åbner besvarelsen, så
    arbejdsteksten og svaret er adskilt. Det der måles her er at den TOMME
    hændelse ikke tilføjer en tredje — og at grænsen bliver stående.
    """
    from core.services.visible_content_phases import WorkContentProjection
    content = WorkContentProjection()
    content.add_text('Arbejde.\n[[jarvis:answer]]Svar A.')
    foer = len(_tekstblokke(content))
    content.announce_tool(None)
    content.add_text(' Mere svar.')
    blokke = _tekstblokke(content)
    assert len(blokke) == foer == 2
    assert [b['phase'] for b in blokke] == ['commentary', 'final_answer']
    assert blokke[1]['text'] == 'Svar A. Mere svar.'


# ── Runden ejer kaldene; kaldene ejer ikke runden (målt 10/12-2026) ────────
# `round_key` mintes ved rundens fødsel og må ikke flyttes af et værktøjskald
# eller af en tom hændelse. Et kald SKILLER teksten (to fortællinger omkring et
# kald smelter ikke sammen), men det er stadig samme runde.

def test_vaerktoejskald_flytter_ikke_rundens_identitet():
    from core.services.visible_turn_accumulator import TurnAccumulator
    turn = TurnAccumulator()
    turn.content_protocol = True
    turn.begin_round('run:round:0')
    turn.add_text('Første.')
    turn.note_tool({'id': 't1', 'function': {'name': 'bash', 'arguments': '{}'}})
    turn.add_text(' Andet.')
    turn.note_tool(None)          # tom hændelse: hverken runde eller blok
    turn.add_text(' Tredje.')
    blokke = turn.build_blocks('Slut.')
    tekst = [b for b in blokke if b.get('type') == 'text']
    assert [b['text'] for b in tekst] == ['Første.', ' Andet. Tredje.']
    assert {b.get('round_key') for b in blokke} == {'run:round:0'}
    assert turn.rounds_begun == ['run:round:0']


def test_ny_runde_stempler_ny_identitet_og_lukker_teksten():
    from core.services.visible_turn_accumulator import TurnAccumulator
    turn = TurnAccumulator()
    turn.content_protocol = True
    turn.begin_round('run:round:0')
    turn.add_text('Runde nul.')
    turn.begin_round('run:round:1')
    turn.add_text(' Runde et.')
    blokke = turn.build_blocks('Slut.')
    tekst = [b for b in blokke if b.get('type') == 'text']
    assert [b.get('round_key') for b in tekst] == ['run:round:0', 'run:round:1']
    assert tekst[0]['text'] == 'Runde nul.'


def test_samme_runde_to_gange_flytter_intet():
    """`begin_round` er idempotent — replay/genforbindelse må ikke omstemple."""
    from core.services.visible_turn_accumulator import TurnAccumulator
    turn = TurnAccumulator()
    turn.content_protocol = True
    assert turn.begin_round('run:round:0') is True
    turn.add_text('En.')
    assert turn.begin_round('run:round:0') is False
    turn.add_text(' To.')
    tekst = [b for b in turn.build_blocks('Slut.') if b.get('type') == 'text']
    assert len(tekst) == 1 and tekst[0]['text'] == 'En. To.'
