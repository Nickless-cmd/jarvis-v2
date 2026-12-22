"""«Vist» stemples ved AFSENDELSE af prompten — aldrig ved samling, og aldrig på tværs af ejere."""
from __future__ import annotations

import pytest

from core.services import inbox_identity as ident
from core.services import inbox_vist

EJER, ANDEN = "ejer-kanonisk", "anden-kanonisk"
SEKTION = "📥 DIN INDBAKKE — status: ok.\n  post-1 en besked\n  post-2 en anden"


@pytest.fixture
def stemplet(monkeypatch):
    """aktiv(), identitet og marker_vist er stubbet, så testen kun måler kobling og afgrænsning."""
    kald = []
    monkeypatch.setattr(inbox_vist, "aktiv", lambda: True)
    monkeypatch.setattr(inbox_vist, "_kanonisk", lambda b: {"ejer-raa": EJER, EJER: EJER, ANDEN: ANDEN, "anden-raa": ANDEN}.get(str(b), ""))
    import core.identity.workspace_context as wc
    state = {"bruger": "ejer-raa"}
    monkeypatch.setattr(wc, "current_user_id", lambda: state["bruger"])
    from core.runtime import db_inbox
    monkeypatch.setattr(db_inbox, "marker_vist", lambda ids, bruger_id="": kald.append((tuple(ids), bruger_id)) or len(ids))
    inbox_vist.ryd_til_test()
    yield kald, state
    inbox_vist.ryd_til_test()


def test_afsendt_prompt_der_indeholder_sektionen_stempler_praecis_dens_poster(stemplet):
    kald, _ = stemplet
    inbox_vist.registrer_sektion(SEKTION, bruger_id="ejer-raa", ids=["post-1", "post-2"])
    n = inbox_vist.stempl_afsendt("SYSTEM ...\n" + SEKTION + "\n... bruger: hej", session_id="s1")
    assert n == 2 and kald == [(("post-1", "post-2"), EJER)]


def test_samlet_men_ikke_afsendt_stempler_intet(stemplet):
    """Eligibility og injektion er ikke afsendelse: en prompt uden sektionen (cache, afbrudt tur) stempler ikke."""
    kald, _ = stemplet
    inbox_vist.registrer_sektion(SEKTION, bruger_id="ejer-raa", ids=["post-1"])
    assert inbox_vist.stempl_afsendt("en helt anden prompt uden indbakken") == 0 and kald == []


def test_foerste_stempel_vinder_og_gentagne_runder_koster_ingen_skrivning(stemplet):
    kald, _ = stemplet
    inbox_vist.registrer_sektion(SEKTION, bruger_id="ejer-raa", ids=["post-1", "post-2"])
    for _ in range(3):
        inbox_vist.stempl_afsendt(SEKTION)
    assert len(kald) == 1


def test_en_anden_brugers_indsatte_kopi_stempler_ikke_ejerens_poster(stemplet):
    kald, state = stemplet
    inbox_vist.registrer_sektion(SEKTION, bruger_id="ejer-raa", ids=["post-1"])
    state["bruger"] = "anden-raa"                       # en anden autentificeret bruger afsender en prompt med en indsat kopi
    assert inbox_vist.stempl_afsendt("hej " + SEKTION) == 0 and kald == []


def test_ukendt_eller_ikke_autentificeret_afsender_stempler_intet(stemplet):
    kald, state = stemplet
    inbox_vist.registrer_sektion(SEKTION, bruger_id="ejer-raa", ids=["post-1"])
    for afsender in ("", "ukendt-id", "bjorn"):
        state["bruger"] = afsender
        assert inbox_vist.stempl_afsendt(SEKTION) == 0
    assert kald == []


def test_sektion_for_en_ukendt_ejer_registreres_slet_ikke(stemplet):
    kald, _ = stemplet
    inbox_vist.registrer_sektion(SEKTION, bruger_id="bjorn", ids=["post-1"])
    assert inbox_vist.stempl_afsendt(SEKTION) == 0 and kald == []


def test_slaaet_fra_som_standard(monkeypatch, stemplet):
    kald, _ = stemplet
    monkeypatch.setattr(inbox_vist, "aktiv", lambda: False)
    inbox_vist.registrer_sektion(SEKTION, bruger_id="ejer-raa", ids=["post-1"])
    assert inbox_vist.stempl_afsendt(SEKTION) == 0 and kald == []


def test_en_stempelfejl_kan_ikke_stoppe_et_modelkald(stemplet, monkeypatch):
    from core.runtime import db_inbox
    from core.services import visible_model
    monkeypatch.setattr(db_inbox, "marker_vist", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("DB nede")))
    inbox_vist.registrer_sektion(SEKTION, bruger_id="ejer-raa", ids=["post-1"])
    visible_model._stempl_afsendt_inbox(SEKTION, "s1")      # kaster ikke


def test_soemmen_stempler_foer_modelkaldet_men_ikke_naar_runden_naegtes(stemplet, monkeypatch):
    """Det rigtige afsendelses-søm: stempling ligger EFTER fencen og FØR adapteren; en nægtet runde stempler intet."""
    from core.services import visible_model
    kald, _ = stemplet
    inbox_vist.registrer_sektion(SEKTION, bruger_id="ejer-raa", ids=["post-1"])
    haendelser = []
    monkeypatch.setattr(visible_model, "_stream_ollama_model",
                        lambda **k: haendelser.append("adapter") or iter(()), raising=False)
    monkeypatch.setattr(visible_model, "_stream_openai_compatible_model",
                        lambda **k: haendelser.append("adapter") or iter(()), raising=False)
    import core.services.routine_visible_fence as fence
    monkeypatch.setattr(fence, "assert_model_round_allowed", lambda session_id=None: haendelser.append("fence"))
    monkeypatch.setattr(visible_model, "gate_visible_model_tier", lambda p, m: m)
    import core.runtime.db_inbox as db_inbox
    monkeypatch.setattr(db_inbox, "marker_vist", lambda ids, bruger_id="": haendelser.append("stempel") or len(ids))
    list(visible_model.stream_visible_model(message=SEKTION, provider="ollama", model="m", session_id="s1"))
    assert haendelser.index("fence") < haendelser.index("stempel") < haendelser.index("adapter")

    haendelser.clear()
    inbox_vist.ryd_til_test()
    inbox_vist.registrer_sektion(SEKTION, bruger_id="ejer-raa", ids=["post-9"])
    monkeypatch.setattr(fence, "assert_model_round_allowed",
                        lambda session_id=None: (_ for _ in ()).throw(fence.RoutineFenceDenied("nej")))
    with pytest.raises(fence.RoutineFenceDenied):
        list(visible_model.stream_visible_model(message=SEKTION, provider="ollama", model="m", session_id="s1"))
    assert "stempel" not in haendelser
