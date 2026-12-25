"""Selektivitet: fjern dublering af den aktuelle besked, bevar relationerne.

Målt på Smoke5 (behandling, 8 ture, 23 relationer): 11 poster dublerede
prompten — 5 var den aktuelle besked (nul informationsværdi) og 6 var
tidligere beskeder/svar fra historikken (gentagelse, men kan være en
markering af relationen). Filteret fjerner den aktuelle besked og markerer
historik-posterne som fremhævelse; runtime-tråde og kapiteltitler er urørte.
"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from core.services.contextual_resolution import (  # noqa: E402
    Candidate,
    Resolution,
    filtrer_dubletter,
)


def _cand(kind: str, title: str, ref: str = "r") -> Candidate:
    return Candidate(kind=kind, ref=ref, title=title, text="", axes={})


def test_aktuel_besked_fjernes_naar_den_er_en_milepael():
    res = Resolution(
        candidates=[_cand("samtalespor", "kør E-målingen nu")],
        abstain=False,
        budget=800,
    )
    ud = filtrer_dubletter(res, user_message="kør E-målingen nu", session_id="s")
    assert ud.abstain is True
    assert ud.candidates == []


def test_historik_post_bevares_og_markeres_som_fremhaevelse():
    res = Resolution(
        candidates=[_cand("samtalespor", "kør E-målingen nu")],
        abstain=False,
        budget=800,
    )
    ud = filtrer_dubletter(res, user_message="noget helt andet", session_id="s")
    assert ud.abstain is False
    assert len(ud.candidates) == 1
    assert "fremhaevelse" in ud.candidates[0].reason


def test_runtime_traad_og_kapiteltitel_er_urorte():
    res = Resolution(
        candidates=[
            _cand("runtime-tråd", "Contextual Resolution (L1–L4)"),
            _cand("samtalespor", "E-måling (prompt-arkitektur: cache/TTFT/pris)"),
        ],
        abstain=False,
        budget=800,
    )
    ud = filtrer_dubletter(res, user_message="kør E-målingen nu", session_id="s")
    assert len(ud.candidates) == 2
    assert ud.candidates[0].kind == "runtime-tråd"
    assert "fremhaevelse" not in ud.candidates[0].reason


def test_tom_resolution_er_uaendret():
    res = Resolution(candidates=[], abstain=True, budget=800)
    ud = filtrer_dubletter(res, user_message="x", session_id="s")
    assert ud.abstain is True
    assert ud.candidates == []


def test_tokenvolumen_falder_naar_aktuel_besked_fjernes():
    res = Resolution(
        candidates=[
            _cand("samtalespor", "kør E-målingen nu"),
            _cand("runtime-tråd", "Contextual Resolution (L1–L4)"),
        ],
        abstain=False,
        budget=800,
    )
    foer = sum(max(1, len(f"{c.title} {c.text}".strip()) // 4) for c in res.candidates)
    ud = filtrer_dubletter(res, user_message="kør E-målingen nu", session_id="s")
    efter = sum(max(1, len(f"{c.title} {c.text}".strip()) // 4) for c in ud.candidates)
    assert efter < foer


def test_afkortet_milepaelstitel_af_aktuel_besked_fjernes():
    """Målt på Smoke6 m02: titlen er beskedens første 47 tegn, ikke hele beskeden."""
    besked = (
        "E-målingen kræver 30 ture efter genstart; jeg har 7. "
        "Målingen kan ikke bære konklusionen endnu."
    )
    res = Resolution(
        candidates=[_cand("samtalespor", "E-målingen kræver 30 ture efter genstart; jeg har 7.")],
        abstain=False,
        budget=800,
    )
    ud = filtrer_dubletter(res, user_message=besked, session_id="s")
    assert ud.abstain is True
    assert ud.candidates == []


def test_historik_post_med_afkortet_titel_bevares():
    """En afkortning af en TIDLIGERE besked er ikke den aktuelle besked."""
    res = Resolution(
        candidates=[_cand("samtalespor", "kør E-målingen nu")],
        abstain=False,
        budget=800,
    )
    ud = filtrer_dubletter(
        res, user_message="E-målingen kræver 30 ture efter genstart; jeg har 7.", session_id="s"
    )
    assert ud.abstain is False
    assert len(ud.candidates) == 1
