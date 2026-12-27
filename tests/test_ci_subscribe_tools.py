"""Tests for CI-abonnementet (24/11-2026).

To ting skal bevises, og de er ikke det samme:

1. **Svaret kommer.** Et abonnement der ikke leverer er en dør uden håndtag —
   og så er der ingen gevinst over at polle i hånden, hvilket var hele
   anledningen (målt: 7-14 håndpollinger pr. ventetid, to gange samme dag).

2. **Det koster ikke blindhed.** Rate-limit-loftet er 60 i timen
   uautentificeret. Sprænges det, svarer API'et 403 — og så VED vi ikke om CI
   er grøn. Det er præcis den blindhed vagtposten blev bygget for at fjerne, så
   et abonnement der spiser budgettet ville gøre vagten værre end før.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest

from core.services import ci_status_watch as w


def _run(rid: str = "1", *, konklusion: str = "success", status: str = "completed",
         titel: str = "ci", sha: str = "abcdef1") -> dict:
    return {
        "id": int(rid),
        "status": status,
        "conclusion": konklusion,
        "created_at": w._nu().isoformat().replace("+00:00", "Z"),
        "display_title": titel,
        "name": titel,
        "path": f".github/workflows/{titel}.yml",
        "head_sha": sha,
        "html_url": f"https://github.com/x/y/actions/runs/{rid}",
    }


@pytest.fixture
def isoleret_state(monkeypatch):
    from core.runtime import state_store

    gemt: dict = {}
    monkeypatch.setattr(state_store, "load_json", lambda n, d: gemt.get(n, d))
    monkeypatch.setattr(state_store, "save_json", lambda n, d: gemt.__setitem__(n, d))
    monkeypatch.setattr(state_store, "save_json_strict", state_store.save_json)

    @contextmanager
    def _laas(_navn):
        yield

    monkeypatch.setattr(state_store, "med_laas", _laas)
    return gemt


from tests.inbox_admission_support import record_admitted_starts, world


@pytest.fixture
def ci_session(world):
    from core.identity.workspace_context import reset_context, set_context

    session = world[3]
    token = set_context(workspace_name="owner", user_id="owner", role="owner", session_id=session)
    yield session
    reset_context(token)


@pytest.fixture
def sha_api(monkeypatch):
    """Stub for `_hent_sha_runs` — holder svar og kast i haanden."""
    kasse: dict = {"runs": [], "kast": None, "kaldte": []}

    def _stub(sha: str):
        kasse["kaldte"].append(sha)
        if kasse["kast"]:
            raise kasse["kast"]
        return kasse["runs"]

    monkeypatch.setattr(w, "_hent_sha_runs", _stub)
    return kasse


# ── abonner: et løfte der kan indfries ──────────────────────────────────


@pytest.mark.parametrize("sha", ["", "   ", None, "zzzzzzzz", "abc", "xyz1234567"])
def test_ugyldig_sha_afvises(isoleret_state, sha):
    """Et abonnement der aldrig kan indfries er værre end intet: det ser ud
    som om nogen holder øje."""
    with pytest.raises(ValueError):
        w.abonner(sha)


def test_gyldig_sha_gemmes(isoleret_state):
    ud = w.abonner("ABCDEF1", note="venter paa ci")
    assert ud["status"] == "ok"
    assert ud["sha"] == "abcdef1", "SHA skal normaliseres til lowercase"
    assert w._abonnementer()["abcdef1"]["note"] == "venter paa ci"


def test_samme_sha_to_gange_er_et_loefte(isoleret_state):
    w.abonner("abcdef1", note="foerste")
    w.abonner("abcdef1", note="anden")
    assert len(w._abonnementer()) == 1
    assert w._abonnementer()["abcdef1"]["note"] == "anden"


# ── _afgoer: hvornaar er et abonnement indfriet ─────────────────────────


def test_groen_koersel_indfrier():
    udfald, runs = w._afgoer([_run(konklusion="success")], "")
    assert udfald == "groen" and len(runs) == 1


def test_roed_koersel_indfrier_ogsaa():
    """Abonnementet venter paa et SVAR, ikke paa en groen. En roed koersel er
    et svar — og det er netop den vagtposten ikke kunne levere foer."""
    assert w._afgoer([_run(konklusion="failure")], "")[0] == "roed"


def test_koerende_koersel_lader_abonnementet_vente():
    udfald, _ = w._afgoer([_run(status="in_progress", konklusion=None)], "")
    assert udfald == "venter"


def test_ingen_koersel_paa_shaen():
    assert w._afgoer([], "")[0] == "intet_run"


def test_afbrudt_koersel_er_sit_eget_svar():
    assert w._afgoer([_run(konklusion="cancelled")], "")[0] == "afbrudt"


def test_workflow_filter_skelner_ci_fra_desk_release():
    """Et abonnement paa 'ci' maa ikke indfries af desk-releasen for samme SHA."""
    runs = [_run(rid="1", titel="ci", konklusion="success"),
            _run(rid="2", titel="desk-release", status="in_progress", konklusion=None)]
    assert w._afgoer(runs, "ci")[0] == "groen"
    assert w._afgoer(runs, "desk-release")[0] == "venter"
    assert w._afgoer(runs, "")[0] == "venter", "uden filter skal den koerende veje"


def test_workflow_filter_paa_sti():
    runs = [{"status": "completed", "conclusion": "success",
             "name": "CI", "path": ".github/workflows/ci.yml"}]
    assert w._afgoer(runs, "ci.yml")[0] == "groen"


# ── scan_abonnementer ───────────────────────────────────────────────────


def test_groen_koersel_fjerner_abonnementet(isoleret_state, sha_api):
    w.abonner("abcdef1")
    sha_api["runs"] = [_run(konklusion="success")]
    afgjorte = w.scan_abonnementer()
    assert len(afgjorte) == 1
    assert afgjorte[0]["udfald"] == "groen"
    assert w._abonnementer() == {}, "et indfriet abonnement skal ikke blive staaende"


def test_koerende_koersel_beholder_abonnementet(isoleret_state, sha_api):
    w.abonner("abcdef1")
    sha_api["runs"] = [_run(status="queued", konklusion=None)]
    assert w.scan_abonnementer() == []
    assert "abcdef1" in w._abonnementer()


def test_blindhed_indfrier_ikke(isoleret_state, sha_api):
    """Et API der tier er ikke «afgjort». Ellers ville et rate-limit indfri
    abonnementet med et svar vi ikke har maalt."""
    w.abonner("abcdef1")
    sha_api["kast"] = w.ApiUkendt("http_403")
    assert w.scan_abonnementer() == []
    assert "abcdef1" in w._abonnementer()


def test_abonnement_udloeber_naar_der_aldrig_kom_en_koersel(isoleret_state, sha_api):
    """Et workflow der ikke blev trigget maa ikke henge for evigt — det ville
    love et svar der aldrig kommer."""
    w.abonner("abcdef1")
    post = w._abonnementer()
    post["abcdef1"]["oprettet"] = (
        w._nu() - timedelta(minutes=w._ABONNEMENT_UDLOEB_MIN + 1)
    ).isoformat()
    w._gem_abonnementer(post)
    sha_api["runs"] = []
    afgjorte = w.scan_abonnementer()
    assert len(afgjorte) == 1
    assert afgjorte[0]["udfald"] == "intet_run"
    assert w._abonnementer() == {}


def test_udloeb_koster_ikke_et_api_kald(isoleret_state, sha_api):
    """Graensen skal fanges FOER kaldet, ellers betaler vi for at afslutte."""
    w.abonner("abcdef1")
    post = w._abonnementer()
    post["abcdef1"]["oprettet"] = (
        w._nu() - timedelta(minutes=w._ABONNEMENT_UDLOEB_MIN + 1)
    ).isoformat()
    w._gem_abonnementer(post)
    w.scan_abonnementer()
    assert sha_api["kaldte"] == [], "et udloebet abonnement maa ikke koste et kald"


# ── tik: svaret skal faktisk leveres ────────────────────────────────────


@pytest.mark.parametrize("conclusion, outcome", [("success", "groen"), ("failure", "roed")])
def test_ci_svar_leveres_gater_og_vaekker(
    conclusion, outcome, isoleret_state, sha_api, ci_session, monkeypatch,
):
    from core.services import inbox_binding, inbox_gate, inbox_idle_waker
    from core.tools import inbox_tools

    monkeypatch.setattr(w, "scan_roede", lambda: [])
    monkeypatch.setattr(inbox_gate, "_agent_kvittering_gate", lambda *_: None)
    monkeypatch.setattr(inbox_gate, "_foer_blok", lambda: 1)
    monkeypatch.setattr(inbox_idle_waker, "_reconcile_sources", lambda _: None)
    starts = record_admitted_starts(monkeypatch)
    w.abonner("abcdef1", note="venter paa ci")
    sha_api["runs"] = [_run(konklusion=conclusion)]
    assert w.tik()["abonnement"] == {"status": "ok", "antal": 1, "fejl": []}

    snapshot = inbox_binding.scoped_items(inbox_binding.current_inbox_scope())
    result, = [post for post in snapshot["items"] if post["kildetype"] == "ci_svar"]
    post_id = result["id"]
    assert outcome in result["beskrivelse"]
    assert "venter paa ci" in result["beskrivelse"]
    assert result["session_id"] == ci_session
    assert inbox_tools._exec_inbox({"view": "detail", "id": post_id})["status"] == "ok"

    report = inbox_idle_waker.vaek_paa_aabne_poster(bruger_id="owner", _nexus_checked=True)
    assert report["vaekket"] == 1
    assert starts[0]["session_id"] == ci_session
    assert post_id in starts[0]["text"]

    def mutation(turn):
        return inbox_gate.evaluer_inbox_mutation("owner", "edit_file", {"path": "/test"}, tur=turn)

    reminder = mutation("first")
    assert post_id in reminder["varsel"]
    assert not reminder["blokeret"]
    assert mutation("second")["blokeret"]
    assert inbox_tools._exec_inbox_done({"id": post_id})["code"] == "use_inbox_ack"
    assert inbox_tools._exec_inbox_drop({"id": post_id, "reason": "test"})["status"] == "error"
    assert inbox_tools._exec_inbox_ack({"id": post_id})["acknowledged"]
    assert mutation("third")["blokeret"]
    assert inbox_tools._exec_inbox_done({"id": post_id})["status"] == "ok"
    assert not mutation("fourth")["blokeret"]


@pytest.mark.parametrize("occurrence", ["result", "wake"])
def test_ci_leveringsfejl_vises_og_proeves_igen(
    occurrence, isoleret_state, sha_api, ci_session, monkeypatch, caplog,
):
    from core.services import wake_gateway
    from core.tools.ci_subscribe_tools import _exec_ci_venter

    monkeypatch.setattr(w, "scan_roede", lambda: [])
    register = wake_gateway.anmod_om_vaekning

    def reject(**kwargs):
        if kwargs["occurrence_id"] == occurrence:
            return {"status": "rejected", "reason": "test_failure"}
        return register(**kwargs)

    monkeypatch.setattr(wake_gateway, "anmod_om_vaekning", reject)
    w.abonner("abcdef1")
    sha_api["runs"] = [_run()]
    assert w.tik()["abonnement"]["status"] == "delvist"
    assert f"{occurrence}: test_failure" in caplog.text
    assert _exec_ci_venter({})["fejl"][0]["error"] == f"{occurrence}: test_failure"
    monkeypatch.setattr(wake_gateway, "anmod_om_vaekning", register)
    assert w.tik()["abonnement"]["antal"] == 1
    assert _exec_ci_venter({})["status"] == "ok"


def test_intet_abonnement_betyder_ingen_abonnements_kald(isoleret_state, sha_api, monkeypatch):
    monkeypatch.setattr(w, "scan_roede", lambda: [])
    ud = w.tik()
    assert ud["abonnement"]["antal"] == 0
    assert sha_api["kaldte"] == []


def test_abonnements_fejl_standser_ikke_det_brede_scan(isoleret_state, sha_api, monkeypatch):
    """De to veje er uafhaengige: et abonnement der fejler maa ikke goere
    vagtposten blind for roede koersler."""
    kaldt = {"scan": 0}

    def _scan():
        kaldt["scan"] += 1
        return []

    monkeypatch.setattr(w, "scan_roede", _scan)
    w.abonner("abcdef1")
    sha_api["kast"] = RuntimeError("noget gik i stykker")
    ud = w.tik()
    assert kaldt["scan"] == 1, "det brede scan skal stadig koere"
    assert ud["status"] == "ok"


def test_ci_svar_kan_vaekke():
    """Uden dette led staar svaret stille til naeste hjaerteslag — og saa er
    der ingen gevinst over at polle i haanden."""
    from core.services.inbox_state import kan_dispatch

    assert kan_dispatch("ci_svar")
    assert kan_dispatch("ci_alarm"), "den gamle alarm maa ikke tabe sin evne"


# ── rate-limit: regnestykket, ikke koden ────────────────────────────────


def test_abonnements_intervallet_spraenger_ikke_loftet():
    """MAALT 24/11-2026: foerste udgave brugte 90 s. Det gav 40 kald i timen
    for ét abonnement OVENI det brede scans 30 — 70 mod et loft paa 60. Fejlen
    ville foerst vise sig som blindhed i drift, ikke som en fejlende test.

    Regnestykket: bredt scan = 2 kald pr. runde, abonnement = 1 kald pr.
    abonnement pr. runde.
    """
    bredt = (3600 / w._MIN_MELLEMRUM_S) * 2
    for n in (1, 2, 3, 5):
        interval = w._MIN_MELLEMRUM_ABONNEMENT_S * n
        abonnement = (3600 / interval) * n
        assert bredt + abonnement < 60, (
            f"{n} abonnementer giver {bredt + abonnement:.0f} kald i timen "
            f"(bredt {bredt:.0f} + abonnement {abonnement:.0f}) — over loftet paa 60"
        )


def test_intervallet_skalerer_med_antallet():
    """Uden skaleringen vokser kaldtallet lineert med antallet af abonnementer,
    og to abonnementer ville alene sprænge loftet."""
    et = w._MIN_MELLEMRUM_ABONNEMENT_S * 1
    to = w._MIN_MELLEMRUM_ABONNEMENT_S * 2
    assert to == 2 * et


# ── værktøjet: end-to-end gennem dispatch-dicten ────────────────────────


def test_vaerktoejet_er_registreret_og_annonceret():
    from core.tools import simple_tools, tool_definition_v2

    navne = [t.get("function", {}).get("name") for t in simple_tools.get_tool_definitions()]
    for n in ("ci_vent_paa", "ci_venter"):
        assert n in simple_tools._TOOL_HANDLERS, f"{n} mangler i dispatch-dicten"
        assert navne.count(n) == 1, f"{n} skal vaere annonceret praecis én gang"
    assert tool_definition_v2.inconsistencies() == []


def test_ci_vent_paa_gennem_handlertabellen(isoleret_state, ci_session):
    """End-to-end: kaldet gaar gennem den dict modellen faktisk rammer."""
    from core.tools import simple_tools

    ud = simple_tools._TOOL_HANDLERS["ci_vent_paa"]({"sha": "abcdef1", "note": "e2e"})
    assert ud["status"] == "ok"
    assert "abcdef1" in ud["besked"]
    assert next(iter(w._abonnementer().values()))["note"] == "e2e"


def test_ci_vent_paa_ugyldig_sha_giver_error_ikke_kast(isoleret_state, ci_session):
    from core.tools import simple_tools

    ud = simple_tools._TOOL_HANDLERS["ci_vent_paa"]({"sha": "zzz"})
    assert ud["status"] == "error"
    assert "sha" in ud["error"].lower()


def test_ci_venter_viser_hvad_der_venter(isoleret_state, ci_session):
    from core.tools import simple_tools

    w.abonner("abcdef1", note="mit aerinde")
    ud = simple_tools._TOOL_HANDLERS["ci_venter"]({})
    assert ud["antal"] == 1
    assert ud["venter"][0]["note"] == "mit aerinde"


def test_ci_venter_er_tom_uden_abonnementer(isoleret_state, ci_session):
    from core.tools import simple_tools

    ud = simple_tools._TOOL_HANDLERS["ci_venter"]({})
    assert ud == {"status": "ok", "antal": 0, "venter": []}


# ── forkortet SHA: den falske vej ───────────────────────────────────────
#
# MÅLT 24/11-2026 mod det RIGTIGE GitHub-API:
#   head_sha=faa23145d          -> 0 kørsler
#   head_sha=faa23145d18fd6b…   -> 3 kørsler
# Filteret matcher altså kun den fulde 40-tegns SHA. `abonner` accepterer fra
# 7 tegn, så den der abonnerede med en kort SHA fik 0 kørsler — og 0 blev
# læst som «intet_run», altså et svar der LIGNER et udfald, og abonnementet
# blev fjernet som om det var afgjort. En vagt der melder et svar den ikke har.

# En commit-SHA er ikke en hemmelighed — men 40 hex-tegn er høj entropi og
# bliver flagget som én. Derfor markeres den eksplicit, med grunden skrevet.
FULD_SHA = "faa23145d" + "18fd6b08e39b9f251adadec450e17d9"  # pragma: allowlist secret


def test_forkortet_sha_slaaes_op_paa_praefiks(monkeypatch):
    """En kort SHA må ikke sendes til `head_sha`-filteret, som tier om den."""
    kaldte: list[str] = []

    def _stub(url: str):
        kaldte.append(url)
        if "head_sha=" in url:
            return []  # praecis det svar der blev målt
        return [_run(sha=FULD_SHA), _run(rid="2", sha="0" * 40)]

    monkeypatch.setattr(w, "_hent_url", _stub)
    runs = w._hent_sha_runs("faa23145d")

    assert len(runs) == 1, "den korte SHA skal finde sin fulde kørsel"
    assert runs[0]["head_sha"] == FULD_SHA
    assert "head_sha=" not in kaldte[0], (
        "en forkortet SHA må ikke sendes til head_sha-filteret — det svarer 0"
    )


def test_fuld_sha_bruger_det_billige_filter(monkeypatch):
    """Den fulde SHA er præcis og skal blive ved ét kald."""
    kaldte: list[str] = []

    def _stub(url: str):
        kaldte.append(url)
        return [_run(sha=FULD_SHA)]

    monkeypatch.setattr(w, "_hent_url", _stub)
    runs = w._hent_sha_runs(FULD_SHA)

    assert len(runs) == 1
    assert f"head_sha={FULD_SHA}" in kaldte[0]
    assert len(kaldte) == 1, "en fuld SHA skal ikke hente den brede liste"


def test_forkortet_sha_indfrier_ikke_som_intet_run(isoleret_state, monkeypatch):
    """Hele kæden: kort SHA må ikke give et falsk «intet_run»."""

    def _stub(url: str):
        if "head_sha=" in url:
            return []  # GitHubs faktiske svar på en kort SHA
        return [_run(sha=FULD_SHA, konklusion="success")]

    monkeypatch.setattr(w, "_hent_url", _stub)
    w.abonner(sha="faa23145d", workflow="ci.yml")
    afgjort = w.scan_abonnementer()

    assert len(afgjort) == 1
    assert afgjort[0]["udfald"] == "groen", (
        f"en kort SHA må ikke give et falsk udfald, fik {afgjort[0]['udfald']!r}"
    )


def test_ci_legacy_uden_scope_afvises_en_gang_uden_at_tabe_svaret(
    isoleret_state, ci_session, sha_api, monkeypatch, caplog,
):
    from core.services import ci_inbox_adapter as adapter, inbox_binding
    from core.tools.ci_subscribe_tools import _exec_ci_venter

    monkeypatch.setattr(w, "scan_roede", lambda: [])
    # En gammel ventende post fra før migration og et svar der allerede har fejlet.
    w._gem_abonnementer({"abcdef1": {"oprettet": w._nu().isoformat(), "note": "old-ci-note"}})
    adapter.remember("unbound", {"scope": {}, "text": "old-ci-answer", "error": "missing owner"})
    w.abonner("123abcd", note="scoped-ci-answer")
    sha_api["runs"] = [_run()]
    first = w.tik()["abonnement"]
    assert first["antal"] == 1
    assert first["status"] == "delvist" and len(first["fejl"]) == 2
    rejected = [record for record in adapter.results().values() if record.get("rejected") == "missing_scope"]
    assert len(rejected) == 2
    assert all(not record.get("delivered") and not record["scope"] for record in rejected)
    assert any("old-ci-note" in r["text"] for r in rejected)
    assert any("old-ci-answer" in r["text"] for r in rejected)
    assert w._abonnementer() == {}
    assert _exec_ci_venter({}) == {"status": "ok", "antal": 0, "venter": []}
    items = inbox_binding.scoped_items(inbox_binding.current_inbox_scope())["items"]
    assert "scoped-ci-answer" in str(items) and "old-ci-" not in str(items)
    caplog.clear()
    for _ in range(2):
        assert w.tik()["abonnement"] == {"status": "ok", "antal": 0, "fejl": []}
    assert not [r for r in caplog.records if r.name == adapter.__name__]


@pytest.mark.parametrize("foreign", ["other-session", "other-owner"])
def test_ci_svar_er_kun_tilgaengeligt_i_bestillerens_session(
    foreign, isoleret_state, ci_session, sha_api, monkeypatch,
):
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime import db
    from core.services import chat_sessions, inbox_binding
    from core.tools import inbox_tools

    monkeypatch.setattr(w, "scan_roede", lambda: [])
    w.abonner("abcdef1", note="ci-private-note")
    sha_api["runs"] = [_run()]
    assert w.tik()["abonnement"]["antal"] == 1
    result, = [r for r in inbox_binding.scoped_items(inbox_binding.current_inbox_scope())["items"]
               if r["kildetype"] == "ci_svar"]
    key = {"id": result["id"]}
    detail = {**key, "view": "detail"}
    assert "ci-private-note" in str(inbox_tools._exec_inbox(detail))

    user = "owner" if foreign == "other-session" else "second-owner"
    if user != "owner":
        db.insert_user_row(user_id=user, email_hash=user, email_enc=b"", name=user, role="owner",
                           workspace=user, created_at="2026-01-01", updated_at="2026-01-01",
                           password_hash="", discord_id_enc=b"", totp_seed_enc=b"")
    ctx = set_context(workspace_name=user, user_id=user, role="owner")
    try:
        sid = chat_sessions.create_chat_session(kind="code", workspace_kind="server",
                                                workspace_root="/fixture/code")["id"]
    finally:
        reset_context(ctx)
    assert sid != ci_session

    def snapshot():
        with db.connect() as conn:
            return dict(conn.execute("SELECT * FROM inbox_items WHERE kilde_id=?", (key["id"],)).fetchone())

    def denied():
        before = snapshot()
        ctx = set_context(workspace_name=user, user_id=user, role="owner", session_id=sid)
        try:
            scope = inbox_binding.capture_authenticated_scope()
            assert scope.owner_id == user and scope.session_id == sid and scope.domain == "code"
            answer = inbox_tools._exec_inbox(detail)
            assert answer["error_code"] == "not_found"
            assert "ci-private-note" not in str(answer)
            assert "ci-private-note" not in str(inbox_tools._exec_inbox({"view": "items"}))
            assert inbox_tools._exec_inbox_ack(key)["status"] == "denied"
            assert inbox_tools._exec_inbox_done(key)["status"] == "error"
        finally:
            reset_context(ctx)
        assert snapshot() == before

    denied()
    assert inbox_tools._exec_inbox_ack(key)["replayed"] is False
    assert snapshot()["result_ack_at"] and snapshot()["status"] == "aaben"
    denied()  # Efter kvittering må en anden stadig ikke afslutte eller genafspille den.
    assert inbox_tools._exec_inbox_done(key)["status"] == "ok"
    assert snapshot()["status"] == "done"
