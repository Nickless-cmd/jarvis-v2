"""Værnets stemme: hvad siger vi, når det tvungne forsøg OGSÅ gav nul kald?

Baggrund 7/9-2026: vagten opdagede løftet, tvang en runde med
tool_choice=required, fik stadig nul værktøjskald — og skrev det udelukkende
til eventbussen. Bjørn så fire løfter i træk og skrev «Kør» hver gang.
"""
from core.services.hollow_promise_round import hollow_promise_note, note_outcome


def test_nul_kald_er_ikke_loest():
    assert note_outcome(run_id="r", provider="deepseek", model="m", round_index=1,
                        session_id="s", forced=True, tool_calls=0) is False


def test_et_kald_er_loest():
    assert note_outcome(run_id="r", provider="deepseek", model="m", round_index=1,
                        session_id="s", forced=True, tool_calls=1) is True


def test_beskeden_siger_at_den_annoncerede_handling_ikke_blev_bekraeftet():
    """Kravet staar: beskeden maa ikke tie om det manglende kald.

    Men den maa heller ikke paastaa at INTET blev udfoert. Maalt 7/10-2026 stod
    der «kaldte INTET vaerktoej i denne tur» oven paa et run hvor tidligere
    runder HAVDE kaldt flere — en usand beskyldning, som Bjørn fik at se.
    """
    n = hollow_promise_note("deepseek-v4-pro")
    assert "ikke et nyt værktøjskald" in n
    assert "ikke bekræftet" in n
    assert "INTET" not in n


def test_beskeden_annullerer_ikke_tidligere_arbejde():
    """Et tomt loefte til sidst maa ikke lyde som om hele runnet var tomt."""
    n = hollow_promise_note("")
    assert "stadig" in n and "udført" in n


def test_ingen_model_beskyldes():
    """Første udgave hængte modellen ud ved navn. Bjørn rettede mig, og tallene
    gav ham ret: vision-modellen løser 11 af 15, flash uden syn 13 af 16 — det
    er tilfældigt pr. forsøg. En forkert beskyldning ville sende ham ud at
    skifte model uden grund."""
    for m in ("deepseek-v4-flash-vision-exp", "deepseek-v4-flash", "", None):
        n = hollow_promise_note(m or "")
        assert "vision" not in n.lower()
        assert "Skift model" not in n
        assert "`" not in n


def test_beskeden_er_den_samme_uanset_model():
    assert hollow_promise_note("a") == hollow_promise_note("b") == hollow_promise_note("")


def test_beskeden_siger_at_der_blev_forsoegt_igen():
    # Ellers lyder det som om han gav op med det samme.
    assert "ekstra forsøg" in hollow_promise_note("")


def test_outcome_baerer_vaerktoejsnavnene(monkeypatch):
    """`resolved` er et TAL — navnene er det der gør det efterprøvbart.

    Målt 12/12-2026: værnet rapporterede 83 % resolved mens 1,4 % af løfterne
    faktisk blev fulgt op. Forskellen var usynlig fordi kun antallet blev gemt.
    """
    from core.services import hollow_promise_round as hpr

    sendt = []
    monkeypatch.setattr(hpr, "_publish", lambda kind, payload: sendt.append((kind, payload)))

    resolved = hpr.note_outcome(
        run_id="r1", provider="deepseek", model="m", round_index=1, session_id="s1",
        forced=True, tool_calls=2, tool_names=["read_file", "bash"],
    )

    assert resolved is True
    kind, payload = sendt[0]
    assert kind == "runtime.hollow_promise_outcome"
    assert payload["tool_calls"] == 2
    assert payload["tool_names"] == ["read_file", "bash"]


def test_outcome_uden_navne_er_tom_liste_ikke_fejl(monkeypatch):
    """Ældre kaldere sender intet — de skal ikke kaste, og feltet skal være tomt."""
    from core.services import hollow_promise_round as hpr

    sendt = []
    monkeypatch.setattr(hpr, "_publish", lambda kind, payload: sendt.append((kind, payload)))

    assert hpr.note_outcome(
        run_id="r2", provider="p", model="m", round_index=0, session_id="s2",
        forced=False, tool_calls=0,
    ) is False
    assert sendt[0][1]["tool_names"] == []


def test_guard_events_baerer_workspace_saa_census_kan_afgraense(monkeypatch):
    """Uden workspace i payloaden kan et globalt event ikke sammenlignes med census."""
    from core.identity.workspace_context import user_context
    from core.services import hollow_promise_round as hpr

    sendt = []
    monkeypatch.setattr(hpr, "_publish", lambda kind, payload: sendt.append((kind, payload)))

    with user_context(workspace_override="michelle"):
        hpr.note_detected(
            run_id="r3", provider="p", model="m", round_index=1,
            session_id="s3", forced=True,
        )
        hpr.note_outcome(
            run_id="r3", provider="p", model="m", round_index=2,
            session_id="s3", forced=True, tool_calls=1,
        )

    assert [payload["workspace_name"] for _, payload in sendt] == [
        "michelle", "michelle",
    ]
