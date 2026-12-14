"""G2: deterministisk projektion, de tre myndighedsklasser og synligt budget.

Krav (Bjoern 8/12-2026):
- Modellen skal kunne modtage relevante felter, datatyper, antal raekker,
  afgraensede vaerdier, status, fejl og reference til den fulde revision —
  bygget deterministisk, uden modelinferens.
- Direkte levering af smaa resultater bevares.
- Myndighed skal skelnes: ejer / delegeret / intern resultatlagring, og en AI
  maa aldrig delegere mere end den selv har. Manglende identitet maa aldrig
  give ejerprivilegier.
- Intern resultatlagring efter en autoriseret operation maa ikke kraeve ny
  ejergodkendelse.
- Rollens default og den effektive graense skal vaere synlige foer execution.
"""
from __future__ import annotations

from core.services import child_authority as ca
from core.services import reference_contract as rc


# ── 1. deterministisk projektion ─────────────────────────────────────────

def test_projektionen_er_deterministisk():
    payload = {"a": 1, "b": "tekst", "c": [1, 2, 3], "d": {"x": 1}}
    assert rc.semantic_projection(payload) == rc.semantic_projection(payload)


def test_projektionen_beskriver_typer_og_antal():
    p = rc.semantic_projection({"tal": 7, "navn": "x", "raekker": [{"i": 1}, {"i": 2}]})
    assert p["type"] == "object"
    assert p["keys"]["tal"] == "integer"
    assert p["keys"]["navn"] == "string"
    assert p["keys"]["raekker"] == "array"
    assert p["values"]["tal"] == 7
    # Antal raekker er med — det er den billigste maade at vise stoerrelse paa.
    assert rc.semantic_projection([{"i": 1}] * 50)["rows"] == 50


def test_projektionen_afgraenser_lange_strenge():
    p = rc.semantic_projection({"tekst": "x" * 500}, max_chars=20)
    assert len(p["values"]["tekst"]) <= 21


def test_projektionen_afgraenser_antal_felter():
    p = rc.semantic_projection({f"f{i}": i for i in range(40)}, max_fields=5)
    assert len(p["keys"]) == 5
    assert p["more_keys"] == 35


# ── 2. de tre myndighedsklasser ──────────────────────────────────────────

def test_tre_klasser_eksisterer_og_er_forskellige():
    assert {ca.OWNER, ca.DELEGATED, ca.INTERNAL} == {"owner", "delegated", "internal"}


def test_manglende_identitet_giver_ikke_ejerprivilegier():
    assert ca.may_delegate(None, authority=ca.OWNER) is False
    assert ca.may_delegate(None, authority=ca.DELEGATED) is False
    # INTERNAL er ikke gratis uden identitet (Bjoern 9/12-2026): den kraever en
    # KONKRET autoriseret execution. Uden en saadan binding er svaret nej.
    assert ca.may_delegate(None, authority=ca.INTERNAL) is False


def test_intern_lagring_kraever_konkret_execution():
    """INTERNAL maa ikke opstaa uden for en autoriseret handling."""
    from core.services import tool_execution_trace as tx

    with tx.bind_execution("tu-1", None, run_id="run-1"):
        assert ca.may_delegate(None, authority=ca.INTERNAL) is True
        delegeret = ca.AgentIdentity(agent_id="a1", authority=ca.DELEGATED)
        assert ca.may_delegate(delegeret, authority=ca.INTERNAL) is True
    # Uden bindingen — og uden ejer-godkendelse — er den lukket igen.
    assert ca.may_delegate(None, authority=ca.INTERNAL) is False


def test_en_ai_kan_ikke_delegere_mere_end_den_har(isolated_runtime):
    """Rang alene er ikke nok — foraelderen skal BEVISE sit mandat i lageret."""
    from core.services import session_mandate as sm

    rec = sm.grant(
        "deleger arbejde",
        session_id="sess-deleg",
        granted_by="bjorn",
        owner_role="owner",
        owner_principal="bjorn",
        covers=["delegate"],
    )
    delegeret = ca.AgentIdentity(
        agent_id="a1",
        authority=ca.DELEGATED,
        session_id="sess-deleg",
        mandate_id=rec["mandate_id"],
    )
    assert ca.may_delegate(delegeret, authority=ca.OWNER) is False
    # Et gyldigt mandat giver ikke GENEREL myndighed (Bjoern 9/12-2026):
    # delegering skal navngive kapabiliteten og bevises daekket.
    assert ca.may_delegate(delegeret, authority=ca.DELEGATED) is False
    # INTERNAL kraever den KONKRETE execution — et mandat i lageret er ikke
    # en binding til noget bestemt (Bjoern 9/12-2026).
    assert ca.may_delegate(delegeret, authority=ca.INTERNAL) is False
    # Daekning håndhæves paa den konkrete kapabilitet.
    assert ca.may_delegate(
        delegeret, authority=ca.DELEGATED, capability="delegate"
    ) is True
    assert ca.may_delegate(
        delegeret, authority=ca.DELEGATED, capability="reference:grant"
    ) is False


def test_opdigtet_mandat_id_giver_nul_delegerbar_myndighed(isolated_runtime):
    """Et mandat-ID alene er en PASTAND, ikke et bevis (Bjoern 8/12-2026).

    Findes id'et ikke i lageret, maa det ikke give delegerbar myndighed —
    ellers kunne en vilkaarlig streng i feltet aabne for delegation.
    """
    falsk = ca.AgentIdentity(
        agent_id="a1", authority=ca.DELEGATED, mandate_id="man-findes-ikke"
    )
    assert ca.may_delegate(falsk, authority=ca.DELEGATED) is False
    assert ca.may_delegate(
        falsk, authority=ca.DELEGATED, capability="delegate"
    ) is False
    # INTERNAL er bundet til en ALLEREDE autoriseret execution (9/12-2026):
    # et opdigtet mandat beviser ingen execution, saa svaret er nej.
    assert ca.may_delegate(falsk, authority=ca.INTERNAL) is False


def test_udloebet_mandat_giver_nul_delegerbar_myndighed(isolated_runtime):
    from core.services import session_mandate as sm

    rec = sm.grant(
        "kort mandat",
        scope="time",
        ttl_seconds=60,
        granted_by="bjorn",
        owner_role="owner",
        owner_principal="bjorn",
        covers=["delegate"],
    )
    ident = ca.AgentIdentity(
        agent_id="a1", authority=ca.DELEGATED, mandate_id=rec["mandate_id"]
    )
    assert ca.may_delegate(ident, authority=ca.DELEGATED, capability="delegate") is True
    # Et gyldigt mandat giver ikke GENEREL myndighed: uden kapabilitet er nej.
    assert ca.may_delegate(ident, authority=ca.DELEGATED) is False
    sm.revoke(rec["mandate_id"], reason="test")
    assert ca.may_delegate(ident, authority=ca.DELEGATED, capability="delegate") is False


def test_delegated_uden_bevist_mandat_giver_nul_delegerbar_myndighed():
    """DELEGATED er en KLASSE, ikke en selvstaendig autorisation (Bjoern 8/12-2026).

    En foraelder hvis mandat ikke kan bevises har nul delegerbar myndighed —
    ellers blev »jeg er en agent« selv et privilegium. INTERNAL er stadig
    tilladt: det er lagring som konsekvens af en autoriseret execution.
    """
    uden = ca.AgentIdentity(agent_id="a1", authority=ca.DELEGATED)
    assert uden.mandate_id is None
    assert ca.may_delegate(uden, authority=ca.DELEGATED) is False
    # Uden mandat OG uden ejer-godkendt handling er der ingen autoriseret
    # execution at lagre som konsekvens af — INTERNAL er derfor nej.
    assert ca.may_delegate(uden, authority=ca.INTERNAL) is False


def test_agent_identitet_kraever_agent_id():
    import pytest
    with pytest.raises(ValueError):
        ca.AgentIdentity(agent_id="  ")


def test_identitet_nulstilles_efter_blokken():
    assert ca.current_agent_identity() is None
    ident = ca.AgentIdentity(agent_id="a1", authority=ca.DELEGATED)
    with ca.agent_identity_scope(ident):
        assert ca.current_agent_identity() is ident
    assert ca.current_agent_identity() is None


def test_identitet_fra_registeret_er_aldrig_owner(monkeypatch):
    monkeypatch.setattr(
        "core.runtime.db_agent_runtime.get_agent_registry_entry",
        lambda aid: {"parent_agent_id": None, "owner_session_id": "s1"},
    )
    ident = ca.identitet_for_agent("a1", {"assignment_id": "asg-1"})
    assert ident.authority == ca.DELEGATED
    assert ident.assignment_id == "asg-1"
    assert ident.session_id == "s1"


# ── 3. intern resultatlagring kraever ikke ny ejergodkendelse ────────────

#: Egen session pr. test: mandat-lageret ligger i den AEGTE state og deles
#: mellem testfiler (state_store omdirigeres ikke af isolated_runtime). En fast
#: "sess-1" gjorde at et mandat fra en anden test daekkede operationen her.
_SESSION = "g2-myndighed-egen-session"


def _caller():
    return rc.AccessContext(
        user_id="bjorn", workspace_id="ws-a", audience="model",
        agent_id="agent-1", session_id=_SESSION,
    )


def test_intern_lagring_uden_mandat_afvises_som_foer(isolated_runtime):
    # Uden identitet i scope gaelder reglen: en agent skal have et mandat.
    # Koeres UDEN harness — en groen test under den lempelige kontekst beviser
    # intet om produktionssikkerhed (Bjoern 8/12-2026).
    from core.services import session_mandate as _sm

    with rc.test_harness(False):
        # Testen verificerer sine EGNE forudsaetninger: ellers kan den vaere
        # groen — eller roed — af en grund der ikke har med koden at goere.
        assert rc._in_test_harness() is False, "harness er stadig taendt"
        assert ca.current_agent_identity() is None, "en identitet laekkede fra en tidligere test"
        assert _sm.active(_SESSION) == [], f"mandat i lageret: {_sm.active(_SESSION)}"
        grund = rc._require_mandate(_caller(), "reference:put")
    assert grund  # afvist


def test_intern_lagring_med_intern_identitet_slipper_igennem(isolated_runtime):
    ident = ca.AgentIdentity(agent_id="agent-1", authority=ca.INTERNAL)
    with rc.test_harness(False), ca.agent_identity_scope(ident):
        assert rc._require_mandate(_caller(), "reference:put") is None


def test_myndighedsoperation_kraever_stadig_mandat(isolated_runtime):
    """Grant/revoke er myndighed, ikke lagring — de maa ikke slippe igennem."""
    ident = ca.AgentIdentity(agent_id="agent-1", authority=ca.INTERNAL)
    with rc.test_harness(False), ca.agent_identity_scope(ident):
        assert rc._require_mandate(_caller(), "reference:grant")  # afvist
        assert rc._require_mandate(_caller(), "reference:revoke")  # afvist


# ── 4. budget: default og effektiv graense adskilt ───────────────────────

def test_budget_klemning_er_synlig():
    """Rollens default er et UDGANGSPUNKT, ikke et loft (795b4804d, 8/12-2026).

    Et ønske over defaulten og under rollens loft gives uklemt — ellers kan en
    omfattende opgave aldrig bestilles. Kun et ønske over loftet klemmer, og
    det skal være synligt i ``lowered_by``.
    """
    from core.services.agent_task_facade import _budget_decision
    d = _budget_decision("critic", 60_000)
    assert d["role_default"] == 16_000
    assert d["requested"] == 60_000
    assert d["effective"] == 60_000, "defaulten må ikke klemme et ønske over sig"
    assert d["lowered_by"] is None

    loft = _budget_decision("critic", 200_000)
    assert loft["role_ceiling"] == 120_000
    assert loft["effective"] == 120_000, "loftet skal stadig klemme"
    assert loft["lowered_by"] == "role_ceiling"


def test_budget_kan_saenkes_af_kalderen():
    from core.services.agent_task_facade import _budget_decision
    d = _budget_decision("researcher", 5_000)
    assert d["effective"] == 5_000
    assert d["lowered_by"] == "caller"


def test_budget_uden_oenske_bruger_defaulten():
    from core.services.agent_task_facade import _budget_decision
    d = _budget_decision("researcher", 0)
    assert d["effective"] == 60_000
    assert d["lowered_by"] is None
