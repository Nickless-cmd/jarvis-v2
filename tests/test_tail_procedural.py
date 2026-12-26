"""Udskilt haledel (Boy Scout): samme labels og raekkefoelge som foer, og en fejl i én sektion tager ikke de andre med."""
from core.services.prompt_sections import tail_procedural


def test_labels_og_raekkefoelge_er_uaendret_og_den_nye_sektion_er_med(monkeypatch):
    set_ = []
    tail_procedural.add_procedural_tail_sections(lambda label, content: set_.append(label), lambda *_: None)
    assert set_ == ['causal patterns', 'model pools', 'pattern counterfactuals', 'flade render feedback']


def test_en_fejlende_sektion_rapporteres_og_resten_koerer(monkeypatch):
    import core.services.prompt_sections.pool_status_section as pool
    set_, fejl = [], []

    def boem():
        raise RuntimeError('x')
    monkeypatch.setattr(pool, 'pool_status_line', boem)
    tail_procedural.add_procedural_tail_sections(lambda label, content: set_.append(label), lambda label, e: fejl.append(label))
    assert fejl == ['model pools'] and 'pattern counterfactuals' in set_ and 'flade render feedback' in set_


def test_prompt_contract_bruger_den_udskilte_funktion_og_har_ikke_laengere_blokkene():
    from pathlib import Path
    kilde = (Path(__file__).resolve().parents[1] / 'core/services/prompt_contract.py').read_text(encoding='utf-8')
    assert 'add_procedural_tail_sections(_tail_add, _sec_err)' in kilde
    for navn in ('causal_patterns_section()', 'pool_status_line()', 'pattern_counterfactuals_section()'):
        assert navn not in kilde
