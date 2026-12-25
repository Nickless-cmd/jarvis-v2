"""Selektivitet: fjern dublering af den aktuelle besked, bevar relationerne.

Filteret bruger den AUTORITATIVE beskedidentitet (``message_id`` i milepælens
``ref`` mod den aktuelle beskeds id) — ikke tekstlig lighed. Tekst kan ikke
skelne to beskeder der begynder ens, og et præfiks-match fjernede derfor en
historisk relation der blot startede som den aktuelle besked.

Målt på Smoke5 (behandling, 8 ture, 23 relationer): 11 poster dublerede
prompten — 5 var den AKTUELLE besked (nul informationsværdi) og 6 var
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


def test_aktuel_besked_fjernes_ved_identitet():
    res = Resolution(
        candidates=[_cand("samtalespor", "kør E-målingen nu", ref="message-abc")],
        abstain=False,
        budget=800,
    )
    ud = filtrer_dubletter(
        res,
        user_message="kør E-målingen nu",
        session_id="s",
        current_message_id="message-abc",
    )
    assert ud.abstain is True
    assert ud.candidates == []


def test_afkortet_milepaelstitel_af_aktuel_besked_fjernes_ved_identitet():
    """Målt på Smoke6 m02: titlen er beskedens første 47 tegn, ikke hele beskeden.

    Identiteten — ikke præfikset — afgør at posten ER den aktuelle besked.
    """
    besked = (
        "E-målingen kræver 30 ture efter genstart; jeg har 7. "
        "Målingen kan ikke bære konklusionen endnu."
    )
    res = Resolution(
        candidates=[
            _cand(
                "samtalespor",
                "E-målingen kræver 30 ture efter genstart; jeg har 7.",
                ref="message-abc",
            )
        ],
        abstain=False,
        budget=800,
    )
    ud = filtrer_dubletter(
        res,
        user_message=besked,
        session_id="s",
        current_message_id="message-abc",
    )
    assert ud.abstain is True
    assert ud.candidates == []


def test_historik_med_identisk_begyndelse_fjernes_ikke():
    """To beskeder der begynder ens er IKKE samme besked.

    Præfiks-matchet (2ccf706ff) ville fjerne «kør E-målingen nu» fordi den
    aktuelle besked starter med samme ord — men den er en anden besked med en
    anden identitet, og relationen skal bevares.
    """
    res = Resolution(
        candidates=[
            _cand("samtalespor", "kør E-målingen nu", ref="message-historisk"),
        ],
        abstain=False,
        budget=800,
    )
    ud = filtrer_dubletter(
        res,
        user_message="kør E-målingen nu og gem resultatet",
        session_id="s",
        current_message_id="message-aktuel",
    )
    assert ud.abstain is False
    assert len(ud.candidates) == 1
    assert ud.candidates[0].ref == "message-historisk"
    assert "fremhaevelse" in ud.candidates[0].reason


def test_uden_identitet_kun_eksakt_lighed_ikke_praefiks():
    """Kan identiteten ikke slås op, må kun nøjagtig lighed fjerne."""
    res = Resolution(
        candidates=[
            _cand("samtalespor", "kør E-målingen nu", ref=""),
        ],
        abstain=False,
        budget=800,
    )
    ud = filtrer_dubletter(
        res,
        user_message="kør E-målingen nu og gem resultatet",
        session_id="",
    )
    assert ud.abstain is False
    assert len(ud.candidates) == 1


def test_uden_identitet_eksakt_lighed_fjernes():
    res = Resolution(
        candidates=[_cand("samtalespor", "kør E-målingen nu", ref="")],
        abstain=False,
        budget=800,
    )
    ud = filtrer_dubletter(res, user_message="kør E-målingen nu", session_id="")
    assert ud.abstain is True
    assert ud.candidates == []


def test_historik_post_bevares_og_markeres_som_fremhaevelse():
    res = Resolution(
        candidates=[_cand("samtalespor", "kør E-målingen nu", ref="message-gammel")],
        abstain=False,
        budget=800,
    )
    ud = filtrer_dubletter(
        res,
        user_message="noget helt andet",
        session_id="s",
        current_message_id="message-ny",
    )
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
    ud = filtrer_dubletter(
        res,
        user_message="kør E-målingen nu",
        session_id="s",
        current_message_id="message-ny",
    )
    assert len(ud.candidates) == 2
    assert ud.candidates[0].kind == "runtime-tråd"
    assert "fremhaevelse" not in ud.candidates[0].reason


def test_fallback_identisk_tekst_fra_forskellige_beskeder():
    """To FORSKELLIGE beskeder med samme ordlyd: kun identiteten skelner.

    Med identitet bevares den historiske post, fordi dens ``ref`` er en anden
    beskeds id. Uden identitet falder filteret tilbage til nøjagtig lighed og
    fjerner posten — det er den kendte grænse for fallback'en, og den skal
    ikke være præfiks-baseret (det ville ramme endnu flere).
    """
    res = Resolution(
        candidates=[
            _cand("samtalespor", "kør E-målingen nu", ref="message-historisk")
        ],
        abstain=False,
        budget=800,
    )
    med_id = filtrer_dubletter(
        res,
        user_message="kør E-målingen nu",
        session_id="s",
        current_message_id="message-aktuel",
    )
    assert med_id.abstain is False
    assert len(med_id.candidates) == 1
    assert med_id.candidates[0].ref == "message-historisk"
    assert "fremhaevelse" in med_id.candidates[0].reason

    uden_id = filtrer_dubletter(res, user_message="kør E-målingen nu", session_id="")
    assert uden_id.abstain is True


def test_tom_resolution_er_uaendret():
    res = Resolution(candidates=[], abstain=True, budget=800)
    ud = filtrer_dubletter(res, user_message="x", session_id="s")
    assert ud.abstain is True
    assert ud.candidates == []


def test_tokenvolumen_falder_naar_aktuel_besked_fjernes():
    res = Resolution(
        candidates=[
            _cand("samtalespor", "kør E-målingen nu", ref="message-abc"),
            _cand("runtime-tråd", "Contextual Resolution (L1–L4)"),
        ],
        abstain=False,
        budget=800,
    )
    foer = sum(max(1, len(f"{c.title} {c.text}".strip()) // 4) for c in res.candidates)
    ud = filtrer_dubletter(
        res,
        user_message="kør E-målingen nu",
        session_id="s",
        current_message_id="message-abc",
    )
    efter = sum(max(1, len(f"{c.title} {c.text}".strip()) // 4) for c in ud.candidates)
    assert efter < foer
