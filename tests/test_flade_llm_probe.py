"""Offline-test af probe-maaleren (ingen netvaerk); live kørsel: se modulets docstring."""
import json
from core.services.flade_llm_probe import HOLDOUT, klassificer, maal


def _orakel(model, user):
    # Fake model: svarer de haandsatte mærker (opgave fra HOLDOUT) -> maaler skal give 100%.
    by_text = {p.tekst: p for p in HOLDOUT}
    out = []
    for line in user.splitlines():
        if line.startswith("{"):
            j = json.loads(line)
            p = by_text[j["besked"]]
            out.append({"id": p.id, "vil_flade": p.forventer_flade, "opgave": p.opgave,
                        "antal": p.antal, "akser": p.akser})
    return json.dumps({"svar": out})


def test_orakel_giver_100_og_telling_af_kald():
    s, k = klassificer("fake", HOLDOUT, batch=22, call=_orakel)
    assert k == 3
    r = maal(s)
    assert r["direkte"]["praecision_pct"] == 100.0
    assert r["pipeline"]["negativ_vej_unoedvendige_pct"] == 0.0
    assert r["adoption_indgaar_i_kvalitet"] is False


def test_manglende_svar_taelles_som_fejl():
    r = maal({})
    assert r["besvaret"] == 0
    assert r["direkte"]["positiv_vej_manglende_pct"] == 100.0
