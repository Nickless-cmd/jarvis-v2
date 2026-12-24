"""D: premium-agentpulje -> ejerafhaengig fallback. Rigtig katalog, rigtig sqlite; kun kandidatlisten styres."""
from __future__ import annotations

import pytest

BJORN, ANDEN = "bjorn-id", "anden-bruger"


@pytest.fixture
def pol(isolated_runtime, monkeypatch):
    from core.services import agent_model_policy as P

    class H:
        P_ = P
        configured: list[dict] = []

        def cands(self, *models):
            """models: (provider, model) - alle med klare credentials."""
            self.configured = [{"provider": p, "model": m, "credentials_ready": True, "priority": 10 + i}
                               for i, (p, m) in enumerate(models)]

        def route(self, owner=ANDEN, **kw):
            return P.decide_route(owner_user_id=owner, **kw)

        def budget(self, cap=10.0, spent=0.0):
            monkeypatch.setattr("core.services.cost_optimization_daemon._load_budgets",
                                lambda: {"cost_daily_budget_usd": cap})
            monkeypatch.setattr("core.costing.ledger.today_cost", lambda: spent)

    h = H()
    # den nederste soem: katalogets kandidater. central_route._scored_candidates koerer rigtigt ovenpaa
    monkeypatch.setattr("core.services.cheap_provider_runtime_selection._configured_cheap_candidates",
                        lambda **kw: list(h.configured))
    monkeypatch.setattr("core.identity.owner_resolver.owner_user_id", lambda: BJORN)
    monkeypatch.setattr("core.services.central_route_headroom.headroom_ok", lambda p: True)
    h.budget()
    return h


PREMIUM = ("copilot-premium", "claude-sonnet-5")
PREMIUM2 = ("copilot-premium", "gpt-5.2")
FREE = ("kilo", "tencent/fri-model-120b:free")


# --- puljen: samme for Bjoern og en anden bruger ------------------------------------------------

@pytest.mark.parametrize("owner", [BJORN, ANDEN])
def test_the_premium_pool_serves_both_owners_with_provenance(pol, owner):
    pol.cands(PREMIUM, FREE)
    d = pol.route(owner)
    assert (d["route_source"], d["provider"], d["model"], d["owner_user_id"]) == (
        "agent_pool", "copilot-premium", "claude-sonnet-5", owner)
    assert d["candidates"][0] == {"route_source": "agent_pool", "provider": "copilot-premium",
                                  "model": "claude-sonnet-5"}
    assert d["contract"] == "agent-route-v1" and d["decided_at"] and d["hard"] is False


def test_one_failing_top_model_is_not_exhaustion_the_next_pool_model_is_tried_first(pol, monkeypatch):
    pol.cands(PREMIUM, PREMIUM2, FREE)
    monkeypatch.setattr("core.services.agent_model_fitness.er_blokeret",
                        lambda p, m, rolle="": m == "claude-sonnet-5")
    d = pol.route(ANDEN)
    assert (d["route_source"], d["model"]) == ("agent_pool", "gpt-5.2")
    assert {"stage": "agent_pool", "provider": "copilot-premium", "model": "claude-sonnet-5",
            "reason": "fitness:maalt_uegnet"} in d["rejected"]


def test_the_chain_puts_every_pool_model_before_the_owners_fallback(pol):
    pol.cands(PREMIUM, PREMIUM2, FREE)
    assert [(c["route_source"], c["model"]) for c in pol.route(ANDEN)["candidates"]] == [
        ("agent_pool", "claude-sonnet-5"), ("agent_pool", "gpt-5.2"),
        ("cheap_lane_fallback", "tencent/fri-model-120b:free")]
    assert [(c["route_source"], c["provider"]) for c in pol.route(BJORN)["candidates"]] == [
        ("agent_pool", "copilot-premium"), ("agent_pool", "copilot-premium"),
        ("owner_deepseek_fallback", "deepseek")]


# --- udtoemt pulje: ejerafhaengig fallback -------------------------------------------------------

def test_exhausted_pool_gives_bjorn_deepseek_and_everyone_else_the_cheap_lane(pol):
    pol.cands(FREE)                                   # ingen premium-kandidater
    b, a = pol.route(BJORN), pol.route(ANDEN)
    assert (b["route_source"], b["provider"]) == ("owner_deepseek_fallback", "deepseek")
    assert (a["route_source"], a["provider"], a["model"]) == ("cheap_lane_fallback", "kilo", FREE[1])
    assert all(c["provider"] != "deepseek" for c in a["candidates"])


def test_deepseek_is_priced_before_start_and_premium_is_reported_as_unpriced(pol):
    pol.cands(FREE)
    b = pol.route(BJORN, budget_tokens=100_000)
    assert b["cost_basis"] == "deepseek_prisliste" and b["estimated_cost_usd"] > 0 and b["tokens"] == 100_000
    pol.cands(PREMIUM)
    p = pol.route(ANDEN)
    assert (p["estimated_cost_usd"], p["cost_basis"]) == (None, "premium_request_uden_dollarpris")
    pol.cands(FREE, ("copilot-premium", "claude-sonnet-5"))
    pol.configured = [c for c in pol.configured if c["provider"] != "copilot-premium"]
    assert pol.route(ANDEN)["estimated_cost_usd"] == 0.0


@pytest.mark.parametrize("owner,setup,expected", [
    (BJORN, lambda h: (h.cands(FREE), h.budget(cap=1.0, spent=1.0)), "budget:dagsloftet_naaet"),
    (BJORN, lambda h: (h.cands(FREE), h.budget(cap=0.0)), "budget:ukendt_dagsloft"),
    (ANDEN, lambda h: h.cands(), "ingen_egnet_kandidat"),
])
def test_when_the_relevant_fallback_is_unusable_the_answer_is_model_unavailable_with_reasons(
        pol, owner, setup, expected):
    setup(pol)
    with pytest.raises(pol.P_.ModelUnavailable) as e:
        pol.route(owner)
    assert e.value.code == "MODEL_UNAVAILABLE"
    assert any(expected in r["reason"] for r in e.value.reasons), e.value.reasons


# --- eksplicit model ------------------------------------------------------------------------------

def test_an_explicit_pool_model_is_honoured_and_a_hard_unknown_model_fails_clearly(pol):
    pol.cands(PREMIUM, PREMIUM2, FREE)
    d = pol.route(ANDEN, requested_model="copilot-premium/gpt-5.2", hard=True)
    assert (d["route_source"], d["model"], len(d["candidates"])) == ("explicit", "gpt-5.2", 1)
    with pytest.raises(pol.P_.ModelUnavailable) as e:
        pol.route(ANDEN, requested_model="copilot-premium/findes-ikke", hard=True)
    assert e.value.reasons[0]["reason"] == "ikke_i_ejerens_tilladte_ruter"
    soft = pol.route(ANDEN, requested_model="copilot-premium/findes-ikke")
    assert soft["route_source"] == "agent_pool" and soft["rejected"][0]["stage"] == "explicit"


def test_owner_can_select_ready_cli_before_pool(pol, monkeypatch):
    pol.cands(PREMIUM)
    monkeypatch.setattr("core.services.agent_cli_backend.admission_reason", lambda provider: "")
    route = pol.route(BJORN, requested_model="codex-cli")
    assert (route["route_source"], route["provider"], route["model"]) == (
        "explicit", "codex-cli", "default")
    assert route["candidates"][1]["route_source"] == "agent_pool"
    assert route["cost_basis"] == "abonnements_cli_kvote"


def test_cli_is_owner_only_and_quota_refusal_falls_back(pol, monkeypatch):
    pol.cands(PREMIUM)
    monkeypatch.setattr("core.services.agent_cli_backend.admission_reason", lambda provider: "")
    other = pol.route(ANDEN, requested_model="codex-cli")
    assert other["route_source"] == "agent_pool"
    assert other["rejected"][0]["reason"] == "codex-cli_er_kun_for_platformens_ejer"

    monkeypatch.setattr("core.services.agent_cli_backend.admission_reason",
                        lambda provider: "quota:5-timerskvoten er brugt")
    exhausted = pol.route(BJORN, requested_model="claude-cli")
    assert exhausted["route_source"] == "agent_pool"
    assert exhausted["rejected"][0]["reason"].startswith("quota:")


@pytest.mark.parametrize("cli", ["claude-cli", "codex-cli", "agy-cli"])
def test_every_cli_provider_can_be_chosen_explicitly_with_a_filled_pool(pol, monkeypatch, cli):
    """Målt 2/12-2026: `agy-cli` stod i OWNER_ONLY-grenen, som afviser med
    «agentpuljen_har_en_egnet_kandidat» så snart puljen har en kandidat — og puljen
    har ALTID en. To Tasks sendt med model="agy-cli" kørte derfor på copilot-premium
    og nscale og meldte completed; den skrivende skrev intet. Ruten skal kunne tages
    for ALLE tre CLI-providers, ikke kun de to der tilfældigvis stod i grenen.
    """
    pol.cands(PREMIUM)
    monkeypatch.setattr("core.services.agent_cli_backend.admission_reason", lambda provider: "")
    route = pol.route(BJORN, requested_model=cli, hard=True)
    assert (route["route_source"], route["provider"]) == ("explicit", cli)
    # `_cli_model_for` giver claude-cli rollens model og de to andre "default"
    # (fraværet af et valg). Kravet her er RUTEN, ikke modelnavnet.
    assert route["model"], "ruten blev taget uden en model"
    assert all(r["provider"] != cli for r in route["rejected"]), route["rejected"]
    assert route["cost_basis"] == "abonnements_cli_kvote"


def test_agy_cli_is_still_owner_only_after_the_branch_move(pol, monkeypatch):
    """Grenflytningen må ikke åbne ruten for andre end ejeren: ejer-tjekket bor i
    `provider_denied_reason`, som læser OWNER_ONLY_PROVIDERS — ikke i grenen selv."""
    pol.cands(PREMIUM)
    monkeypatch.setattr("core.services.agent_cli_backend.admission_reason", lambda provider: "")
    other = pol.route(ANDEN, requested_model="agy-cli")
    assert other["route_source"] == "agent_pool"
    assert other["rejected"][0]["reason"] == "agy-cli_er_kun_for_platformens_ejer"


@pytest.mark.parametrize("owner", [BJORN, ANDEN])
def test_explicit_deepseek_neither_skips_the_pool_nor_unlocks_anything(pol, owner):
    pol.cands(PREMIUM, FREE)
    with pytest.raises(pol.P_.ModelUnavailable) as e:
        pol.route(owner, requested_model="deepseek/deepseek-v4-pro", hard=True)
    assert e.value.reasons[0]["reason"] in ("agentpuljen_har_en_egnet_kandidat",
                                            "deepseek_er_kun_for_platformens_ejer")
    soft = pol.route(owner, requested_model="deepseek-v4-pro")
    assert soft["route_source"] == "agent_pool" and soft["provider"] == "copilot-premium"
    assert not (soft["candidates"][0]["provider"] == "deepseek")


def test_bjorn_gets_the_requested_deepseek_model_only_when_the_pool_is_empty(pol):
    pol.cands(FREE)
    d = pol.route(BJORN, requested_model="deepseek/deepseek-v4-pro", hard=True)
    assert (d["route_source"], d["provider"], d["model"]) == (
        "owner_deepseek_fallback", "deepseek", "deepseek-v4-pro")
    with pytest.raises(pol.P_.ModelUnavailable):
        pol.route(ANDEN, requested_model="deepseek/deepseek-v4-pro", hard=True)


@pytest.mark.parametrize("forged", ["", "   "])
def test_a_missing_owner_gets_no_route_at_all(pol, forged):
    pol.cands(FREE)
    with pytest.raises(pol.P_.ModelUnavailable) as e:
        pol.route(forged)
    assert e.value.reasons[0]["reason"] == "owner_ukendt"


@pytest.mark.parametrize("forged", ["bjorn", "admin", BJORN.upper(), " " + BJORN[:-1]])
def test_a_forged_owner_id_never_reaches_deepseek(pol, forged):
    pol.cands(FREE)
    d = pol.route(forged)
    assert d["route_source"] == "cheap_lane_fallback"
    assert all(c["provider"] != "deepseek" for c in d["candidates"])
    assert pol.P_.is_platform_owner(forged) is False


CANON = "cec46ec07fe35533beae2066ead70002"  # pragma: allowlist secret


def _canon(monkeypatch, mapping):
    monkeypatch.setattr("core.services.routine_migration.resolve_canonical_identity",
                        lambda v: mapping.get(str(v)))


def test_session_stamped_canonical_principal_is_the_platform_owner(pol, monkeypatch):
    """Vækning i ejerens egen session: sessionens kanoniske principal == ejerens Discord-id."""
    _canon(monkeypatch, {BJORN: CANON, CANON: CANON, ANDEN: "andens-kanoniske"})
    assert pol.P_.is_platform_owner(CANON) is True
    assert pol.P_.provider_denied_reason(CANON, "claude-cli") == ""


def test_canonicalisation_never_opens_claude_cli_for_others(pol, monkeypatch):
    _canon(monkeypatch, {BJORN: CANON, CANON: CANON, ANDEN: "andens-kanoniske"})
    assert pol.P_.provider_denied_reason(ANDEN, "claude-cli") == "claude-cli_er_kun_for_platformens_ejer"
    assert pol.P_.provider_denied_reason("", "claude-cli") == "claude-cli_er_kun_for_platformens_ejer"
    # ukendt id (None) matcher aldrig - heller ikke naar ejerens eget id ogsaa er ukendt
    _canon(monkeypatch, {})
    assert pol.P_.is_platform_owner("ukendt") is False


def test_canonicalisation_error_is_fail_closed(pol, monkeypatch):
    def boom(v):
        raise RuntimeError("db nede")
    monkeypatch.setattr("core.services.routine_migration.resolve_canonical_identity", boom)
    assert pol.P_.is_platform_owner(CANON) is False


# --- kontrollen ved providerkaldet ----------------------------------------------------------------

@pytest.mark.parametrize("owner,ok", [(BJORN, True), (ANDEN, False), ("", False)])
def test_guard_call_is_the_check_at_the_provider_call(pol, owner, ok):
    P = pol.P_
    if ok:
        P.guard_call(owner_user_id=owner, provider="deepseek", model="deepseek-v4-flash")
    else:
        with pytest.raises(P.ProviderDenied):
            P.guard_call(owner_user_id=owner, provider="deepseek", model="deepseek-v4-flash")
    P.guard_call(owner_user_id=owner or "x", provider="copilot-premium", model="m") if owner else None


# --- dispatch: ruten fastlaegges foer agenten oprettes ----------------------------------------------

@pytest.fixture
def dsp(pol, monkeypatch):
    import core.runtime.db_agent_contract as c
    import core.services.agent_contract_service as svc
    from core.services import in_flight_runs as ifr

    started: list = []
    monkeypatch.setattr(svc, "_run_in_background", lambda fn: started.append(fn))
    svc.set_capability(True, role="owner")
    ifr._mutate(lambda r: r.clear())

    class H:
        c_, svc_ = c, svc

        def d(self, owner=ANDEN, **kw):
            base = dict(owner_user_id=owner, origin_session_id="s1", goal="find X", parent_run_id="pr")
            base.update(kw)
            return svc.dispatch_agent(**base)

        def n(self, table):
            return c._conn().execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    yield pol, H()
    ifr._mutate(lambda r: r.clear())


def test_a_refused_route_creates_no_half_child(dsp):
    pol, h = dsp
    pol.cands()                                       # hverken pulje eller cheap lane
    before = (h.n("agent_registry"), h.n("agent_assignments"))
    routes_before = h.n("agent_route_decisions")
    out = h.d()
    assert (out["status"], out["code"], out["phase"]) == ("error", "MODEL_UNAVAILABLE", "admission")
    assert out["reasons"] and (h.n("agent_registry"), h.n("agent_assignments")) == before
    # Afvisningsbeslutningen gemmes varigt i agent_route_decisions uden at oprette et assignment
    assert h.n("agent_route_decisions") == routes_before + 1
    from core.runtime import db_agent_route as r
    saved = r.get_decision(out["route_decision_id"])
    assert saved is not None and saved["route_source"] == "refused" and saved["attempt"] == 0
    assert saved["decision"]["code"] == "MODEL_UNAVAILABLE" and saved["decision"]["reasons"] == out["reasons"]


def test_an_accepted_dispatch_stores_the_decision_and_the_agent_runs_on_that_model(dsp):
    pol, h = dsp
    pol.cands(PREMIUM, FREE)
    out = h.d()
    from core.services.agent_admission_metadata import budget_enforcement
    # Admission exposes both the chosen route and the limits of budget enforcement.
    assert out["status"] == "accepted" and out["route"] == {
        "route_source": "agent_pool", "provider": "copilot-premium", "model": "claude-sonnet-5",
        "quota": {}, "substitution": {},
        "budget": {"requested_tokens": 0, "effective_tokens": 0, "adjusted": False, "reason": ""},
        "budget_enforcement": budget_enforcement("copilot-premium")}
    from core.runtime import db_agent_route as r
    rows = r.attempts_for_assignment(out["assignment_id"])
    assert [(x["attempt"], x["route_source"], x["owner_user_id"]) for x in rows] == [(1, "agent_pool", ANDEN)]
    assert rows[0]["decision"]["candidates"] and rows[0]["decision"]["rejected"] == []
    reg = h.c_._conn().execute("SELECT provider, model FROM agent_registry WHERE agent_id=?",
                               (out["agent_id"],)).fetchone()
    assert (reg["provider"], reg["model"]) == ("copilot-premium", "claude-sonnet-5")


def test_a_forged_deepseek_request_through_dispatch_is_refused_before_anything_exists(dsp):
    pol, h = dsp
    pol.cands(FREE)
    before = h.n("agent_registry")
    out = h.d(ANDEN, model="deepseek/deepseek-v4-pro", model_required=True)
    assert out["code"] == "MODEL_UNAVAILABLE" and h.n("agent_registry") == before
    ok = h.d(ANDEN, model="deepseek/deepseek-v4-pro")             # praeference: ignoreres, ikke indroemmet
    assert ok["status"] == "accepted" and ok["route"]["provider"] == "kilo"
    assert h.d(BJORN, model="deepseek/deepseek-v4-pro", model_required=True)["route"]["provider"] == "deepseek"


def test_model_required_is_part_of_the_idempotency_digest(dsp):
    pol, h = dsp
    pol.cands(PREMIUM, FREE)
    a = h.d(idempotency_key="k1", model="copilot-premium/claude-sonnet-5")
    b = h.d(idempotency_key="k1", model="copilot-premium/claude-sonnet-5", model_required=True)
    assert a["status"] == "accepted" and b["code"] == "IDEMPOTENCY_CONFLICT"


def test_the_agent_is_created_on_exactly_the_decided_provider_and_model_not_spawns_own_pick(dsp):
    pol, h = dsp
    pol.cands(PREMIUM, PREMIUM2, FREE)                # spawn ville selv vaelge PREMIUM (hoejeste kapabilitet)
    out = h.d(model="copilot-premium/gpt-5.2", model_required=True)
    reg = h.c_._conn().execute("SELECT provider, model FROM agent_registry WHERE agent_id=?",
                               (out["agent_id"],)).fetchone()
    assert out["route"]["model"] == "gpt-5.2" and (reg["provider"], reg["model"]) == (
        "copilot-premium", "gpt-5.2")


def test_the_owners_own_requirement_is_the_first_reason_and_a_long_rejection_list_is_capped(pol, monkeypatch):
    many = [("copilot-premium", f"modeller-{i}") for i in range(60)]
    pol.cands(*many, FREE)
    monkeypatch.setattr("core.services.agent_model_fitness.er_blokeret", lambda p, m, rolle="": m != "x")
    with pytest.raises(pol.P_.ModelUnavailable) as e:
        pol.route(ANDEN, requested_model="deepseek/deepseek-v4-pro", hard=True)
    assert e.value.reasons[0]["reason"] == "deepseek_er_kun_for_platformens_ejer"
    assert len(e.value.reasons) == pol.P_.MAX_REJECTED + 1
    assert e.value.reasons[-1]["reason"].endswith("_flere_afvisninger_udeladt")
    pol.cands(*many, PREMIUM, FREE)
    monkeypatch.setattr("core.services.agent_model_fitness.er_blokeret", lambda p, m, rolle="": m.startswith("modeller-"))
    d = pol.route(ANDEN)
    assert d["rejected_total"] == 60 and len(d["rejected"]) == pol.P_.MAX_REJECTED + 1


# --- CLI-modellen pr. rolle: «taenkning paa den staerke, haandvaerk paa den billige» ---------------

def test_cli_model_follows_the_role_not_the_budget(pol, monkeypatch):
    """Planner/critic paa opus, bygge- og laese-roller paa sonnet.

    Maalt 10/11-2026: alle 21 claude-cli-koersler kørte model=``default`` — CLI'ens
    egen dyreste — fordi valget aldrig blev taget. ``default`` er fravaeret af et
    valg, ikke et modelnavn: ``_command`` sender slet ikke ``--model``.
    """
    pol.cands(PREMIUM)
    monkeypatch.setattr("core.services.agent_cli_backend.admission_reason", lambda provider: "")
    for role, forventet in [("planner", "opus"), ("critic", "opus"), ("executor", "sonnet"),
                            ("researcher", "sonnet"), ("watcher", "sonnet")]:
        route = pol.route(BJORN, requested_model="claude-cli", role=role)
        assert (route["route_source"], route["provider"], route["model"]) == (
            "explicit", "claude-cli", forventet), f"rolle {role!r} fik {route['model']!r}"


def test_explicit_cli_model_is_never_overridden_by_the_role(pol, monkeypatch):
    """Et valg er et valg. Trappen maa kun udfylde et FRAVAER (samme regel som _budget_for)."""
    pol.cands(PREMIUM)
    monkeypatch.setattr("core.services.agent_cli_backend.admission_reason", lambda provider: "")
    route = pol.route(BJORN, requested_model="claude-cli/opus", role="executor")
    assert route["model"] == "opus", "executorens rolle nedgraderede et eksplicit opus-valg"


def test_codex_cli_keeps_default_because_its_models_cannot_be_measured(pol, monkeypatch):
    """Codex' ``--help`` har ingen model-liste. Et gættet navn ville fejle hele koerslen."""
    pol.cands(PREMIUM)
    monkeypatch.setattr("core.services.agent_cli_backend.admission_reason", lambda provider: "")
    route = pol.route(BJORN, requested_model="codex-cli", role="planner")
    assert (route["provider"], route["model"]) == ("codex-cli", "default")


def test_unknown_role_falls_back_to_the_cheap_cli_model(pol, monkeypatch):
    """Ukendt rolle: en forkert billig model koster en gentagelse; en forkert dyr koster kvote hver gang."""
    pol.cands(PREMIUM)
    monkeypatch.setattr("core.services.agent_cli_backend.admission_reason", lambda provider: "")
    route = pol.route(BJORN, requested_model="claude-cli", role="en-rolle-der-ikke-findes")
    assert route["model"] == "sonnet"


# ── Kapabilitetsgulvet maa ikke vaere en doer paa et NAVNE-GAET ──────────
#
# MAALT 18/11-2026: `_model_capability` gaetter udelukkende ud fra modelnavnet
# (param-stoerrelse og en liste af kendte familier). `codex-cli/default` har
# hverken tal eller kendt familie og falder tilbage paa 0.45 — under gulvet paa
# 0.6 — saa ruten blev afvist med `kapabilitet:under_vaerktoejsgulvet`.
#
# Det er ikke en maaling af codex. Det er et fravaer af et navn funktionen
# kender. Til at RANGERE kandidater er et gaet acceptabelt; som DOER lukker det
# en rute der virker, og begrundelsen ser maalt ud.
#
# Samme fejlklasse som `tool_calls`-feltnavnet: en dom der hviler paa noget
# andet end det den paastaar at maale.


def test_et_navnegaet_under_gulvet_lukker_ikke_doeren():
    """`codex-cli/default` scorer 0.45 fordi navnet intet siger funktionen.
    Den skal slippe igennem — vi ved ikke at den er svag."""
    from core.services.agent_model_policy import _evaluate

    why, _ukendt = _evaluate("codex-cli", "default",
                             owner="1246415163603816499", role="executor",
                             needs_tools=True)
    assert why == "", f"en rute blev afvist paa et navne-gaet: {why!r}"


def test_en_beviseligt_svag_rute_lukkes_stadig():
    """Vaernet skal ikke blive tandloest: en model hvis navn UDTALER at den er
    lille (8B) skal stadig under gulvet."""
    from core.services.agent_model_policy import _evaluate

    why, _ukendt = _evaluate("nvidia-nim", "llama-3.1-8b",
                             owner="1246415163603816499", role="executor",
                             needs_tools=True)
    assert why == "kapabilitet:under_vaerktoejsgulvet", (
        f"en beviseligt svag model slap igennem: {why!r}")


def _cli_providers():
    from core.services.agent_cli_backend import CLI_PROVIDERS

    return sorted(CLI_PROVIDERS)


@pytest.mark.parametrize("cli", _cli_providers())
def test_every_cli_route_goes_through_the_cli_branch_not_the_owner_only_fallback(pol, monkeypatch, cli):
    """2/12-2026: agy-cli blev føjet til ``CLI_PROVIDERS`` men ikke til den hårdkodede mængde i
    ``decide_route``. Ruten faldt ud af CLI-grenen og blev afvist med ``agentpuljen_har_en_egnet_kandidat``,
    så ingen Task kunne nå den mens puljen var rask. Ingen test gik gennem ``decide_route`` med den;
    Jarvis' egen verifikation fandt det. Testen kører derfor ALLE CLI-ruter, så en fjerde også fanges."""
    pol.cands(PREMIUM)
    monkeypatch.setattr("core.services.agent_cli_backend.admission_reason", lambda provider: "")

    # Ejeren vælger ruten, og den står FOR puljen — også når puljen har en egnet kandidat.
    # claude-cli faar rollens model (researcher -> sonnet); de andre har intet modelnavn at udlede.
    forventet_model = "sonnet" if cli == "claude-cli" else "default"
    route = pol.route(BJORN, requested_model=cli)
    assert (route["route_source"], route["provider"], route["model"]) == ("explicit", cli, forventet_model)
    assert [c["route_source"] for c in route["candidates"]] == [
        "explicit", "agent_pool", "owner_deepseek_fallback"]
    assert route["cost_basis"] == "abonnements_cli_kvote"
    assert route["rejected"] == []

    # En anden bruger afvises som ejer-kun og faar puljen.
    other = pol.route(ANDEN, requested_model=cli)
    assert other["route_source"] == "agent_pool"
    assert other["rejected"][0]["reason"] == f"{cli}_er_kun_for_platformens_ejer"

    # Et kvoteafslag falder tilbage til puljen i stedet for at blive en fejl.
    monkeypatch.setattr("core.services.agent_cli_backend.admission_reason",
                        lambda provider: "quota:5-timerskvoten er brugt")
    exhausted = pol.route(BJORN, requested_model=cli)
    assert exhausted["route_source"] == "agent_pool"
    assert exhausted["rejected"][0]["reason"] == "quota:5-timerskvoten er brugt"

    # hard=True: afslaget er en fejl, ikke et tavst fald.
    with pytest.raises(pol.P_.ModelUnavailable):
        pol.route(BJORN, requested_model=cli, hard=True)


# --- tavs fallback (side-4c16d27097): afvist ønske skal efterlade spor eller fejle --------------

def test_rejected_soft_request_with_fallback_leaves_a_visible_substitution_trace(pol):
    pol.cands(PREMIUM, FREE)
    d = pol.route(ANDEN, requested_model="chinaapi-premium/claude-opus-5")   # ikke i ejerens ruter
    assert d["provider"] == "copilot-premium"                               # fallback-kaeden er bevaret
    s = d["substitution"]
    assert s["requested"] == "chinaapi-premium/claude-opus-5"
    assert s["actual"] == "copilot-premium/claude-sonnet-5"
    assert s["reason"] == "ikke_i_ejerens_tilladte_ruter"


def test_accepted_request_has_no_substitution(pol):
    pol.cands(PREMIUM, FREE)
    d = pol.route(ANDEN, requested_model="copilot-premium/claude-sonnet-5")
    assert d["route_source"] == "explicit" and d["substitution"] == {}


def test_rejected_hard_request_fails_explicitly_instead_of_picking_another_model(pol):
    pol.cands(PREMIUM, FREE)
    with pytest.raises(pol.P_.ModelUnavailable) as e:
        pol.route(ANDEN, requested_model="chinaapi-premium/claude-opus-5", hard=True)
    assert e.value.reasons[0]["reason"] == "ikke_i_ejerens_tilladte_ruter"


def test_rejected_request_without_any_fallback_fails_explicitly(pol):
    pol.cands()                                                             # ingen kandidater overhovedet
    with pytest.raises(pol.P_.ModelUnavailable):
        pol.route(ANDEN, requested_model="chinaapi-premium/claude-opus-5")


def test_terminal_result_json_carries_the_substitution(isolated_runtime, monkeypatch):
    from core.runtime import db_agent_artifacts as art
    written = {}
    monkeypatch.setattr("core.runtime.db_agent_route.attempts_for_assignment", lambda aid: [
        {"attempt": 1, "decision": {"substitution": {"requested": "a/x", "actual": "b/y", "reason": "r"}}}])
    monkeypatch.setattr(art, "write_artifact", lambda **kw: written.__setitem__(kw["name"], kw["data"]))
    monkeypatch.setattr(art, "get_artifact_record", lambda **kw: None)
    class C:
        def execute(self, q, p=()):
            class R:
                def fetchone(s): return {"run_id": "run-1", "attempt_no": 1, "output_payload_json": "{}"}
                def fetchall(s): return [{"run_id": "run-1"}]
            return R()
        def commit(self): pass
    monkeypatch.setattr(art, "_conn", lambda: C())
    art.write_terminal_artifacts(agent_id="ag", assignment_id="asg", owner_user_id="o",
                                 status="completed", reply="", summary="s")
    import json
    sub = json.loads(written["result.json"])["model_substitution"][0]
    assert (sub["requested"], sub["actual"], sub["reason"]) == ("a/x", "b/y", "r")


def test_bart_modelnavn_er_en_rute_ikke_et_tavst_fald_til_puljen(pol, monkeypatch):
    """MÅLT 10/12-2026: ``Task(model="sonnet")`` — den dokumenterede måde at vælge
    sonnet — blev afvist som ``ukendt_model`` og faldt TAVST til agent-puljen
    (``chinaapi-premium/claude-opus-5``). Syv agenter i træk døde dér med
    ``MODEL_FAILOVER``/``read operation timed out`` mens claude-cli leverede samme
    nat: ca. 400.000 tokens på døde forsøg.

    Kravet er ikke «en model blev valgt», men at det BESTILTE navn blev respekteret.
    En grøn rute med en anden provider er præcis den tavse omdirigering fejlen bestod af.
    """
    pol.cands(PREMIUM)
    monkeypatch.setattr("core.services.agent_cli_backend.admission_reason", lambda provider: "")

    route = pol.route(BJORN, requested_model="sonnet", hard=True)

    assert (route["route_source"], route["provider"], route["model"]) == (
        "explicit", "claude-cli", "sonnet"), route
    assert route["substitution"] == {}, "det bestilte modelnavn blev stadig erstattet"


@pytest.mark.parametrize("navn", ["sonnet", "opus", "haiku", "Sonnet"])
def test_bare_claude_navne_peger_paa_claude_ruten(pol, monkeypatch, navn):
    """De bare navne er CLI'ens egne, og de må ikke afhænge af store/små bogstaver."""
    pol.cands(PREMIUM)
    monkeypatch.setattr("core.services.agent_cli_backend.admission_reason", lambda provider: "")

    route = pol.route(BJORN, requested_model=navn, hard=True)

    assert (route["route_source"], route["provider"]) == ("explicit", "claude-cli")
    assert route["model"] == navn.strip().lower()


def test_erstatning_af_et_bestilt_modelvalg_staar_i_loggen(pol, caplog):
    """(10/12-2026) Erstatningen stod KUN i svar-JSON'en, som kalderen skal huske at læse.

    Et ukendt navn bliver stadig en præference — men nu efterlader den et spor i loggen,
    så den ikke kan passere som et opfyldt ønske.
    """
    import logging

    pol.cands(PREMIUM)
    with caplog.at_level(logging.WARNING, logger="core.services.agent_model_policy"):
        route = pol.route(BJORN, requested_model="et-navn-der-ikke-findes")

    assert route["substitution"]["reason"] == "ukendt_model"
    assert route["substitution"]["requested"] == "et-navn-der-ikke-findes"
    assert any("erstattede det bestilte modelvalg" in r.getMessage() for r in caplog.records), \
        [r.getMessage() for r in caplog.records]
