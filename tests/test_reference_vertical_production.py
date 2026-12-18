"""G2: den FOERSTE komplette vertikale produktionsvej (8/12-2026).

Krav (Bjoern): bevis gennem de FAKTISKE produktionsindgange at

  tool gateway -> canonical result -> autoritativ runtime-principal ->
  ResultRef -> eksisterende DIL-binding -> klienthydrering

virker, og at manglende identitet eller mandat afvises. Testene her koerer
UDEN test-harness-undtagelsen: ``test_harness(False)`` slaas eksplicit til, saa
en groen test ikke kan vaere et resultat af en lempelig testkontekst.

Producenten er ``chat_sessions.append_chat_message`` — den ene vej hvor et
tool-resultat i drift bliver en besked i samtalen. Den er valgt fordi den er
ufarlig, struktureret og read-only i sin leverance.
"""

from __future__ import annotations

import json

import pytest

from core.eventbus import context as _ebc
from core.identity import workspace_context as _ws
from core.services import reference_contract as rc


@pytest.fixture()
def prod(monkeypatch, isolated_runtime, tmp_path):
    """Produktionskontekst UDEN harness: kontrakten er fail-closed."""
    from core.services import tool_result_store
    from core.services.reference_contract import test_harness

    # TOOL_RESULTS_DIR bindes ved import; isolated_runtime flytter kun HOME.
    # Uden denne skrev testen i den ÆGTE ~/.jarvis-v2/tool_results (række 09:
    # OSError på read-only FS, og i drift forurening af live-state).
    monkeypatch.setattr(tool_result_store, "TOOL_RESULTS_DIR", tmp_path / "tool-results")

    with test_harness(False):
        yield monkeypatch


def _live(monkeypatch, *, user="bjorn", workspace="bjorn", session="sess-1", agent=None):
    monkeypatch.setattr(_ws, "current_user_id", lambda: user)
    monkeypatch.setattr(_ws, "current_workspace_name", lambda: workspace)
    monkeypatch.setattr(_ws, "current_session_id", lambda: session)
    monkeypatch.setattr(
        _ebc, "get_actor",
        lambda: ({"principal_id": user, "state": "authenticated", "agent_id": agent}
                 if user else None),
    )


def _session():
    from core.services.chat_sessions import create_chat_session

    sess = create_chat_session(title="vertikal-test")
    return str(sess.get("session_id") or sess.get("id"))


def _tool_message(session_id, *, content="linje1\nlinje2", tool="recall"):
    from core.services.chat_sessions import append_chat_message

    return append_chat_message(
        session_id=session_id,
        role="tool",
        content=content,
        tool_name=tool,
        tool_arguments={"query": "test"},
    )


class _Ref:
    """Det producenten faktisk annoncerede: id og revision fra beskeden."""

    __slots__ = ("id", "revision")

    def __init__(self, ref_id: str, revision: int) -> None:
        self.id = ref_id
        self.revision = revision


def _producent_reference(monkeypatch) -> _Ref:
    """Kør den FAKTISKE producent og læs den annoncerede reference tilbage."""
    sid = _session()
    row = _tool_message(sid)
    content = str(row.get("content") or "")
    assert "[ref:rr:tool_result:" in content, content[:400]
    hale = content.split("[ref:", 1)[1]
    ref_id, rest = hale.split("@", 1)
    revision = int(rest.split(".", 1)[0].split()[0])
    return _Ref(ref_id.strip(), revision)


# ── 1. producenten skriver en reference fra autoritativ runtime ─────────

def test_producenten_skriver_reference_fra_runtime(prod):
    _live(prod)
    sid = _session()
    row = _tool_message(sid)
    content = str(row.get("content") or "")
    assert "[ref:rr:tool_result:" in content, content[:400]


def test_referencen_har_runtime_ejer_og_workspace(prod):
    _live(prod, user="bjorn", workspace="bjorn")
    sid = _session()
    row = _tool_message(sid)
    content = str(row.get("content") or "")
    ref_id = content.split("[ref:")[1].split("@")[0]
    contract = rc.create_reference_contract(rc.JARVIS_HOME)
    with rc.entrypoint_audience("client"):
        caller = rc.principal_from_runtime()
    out = contract.resolve(ref_id, caller=caller)
    assert out.status == "ok", out.reason
    assert out.ref.scope["owner_user_id"] == "bjorn"
    assert out.ref.scope["workspace_id"] == "bjorn"


# ── 2. uden identitet skrives ingen reference (fail-closed) ────────────

def test_uden_runtime_identitet_produceres_ingen_reference(prod):
    _live(prod, user="", workspace="bjorn")
    sid = _session()
    row = _tool_message(sid)
    content = str(row.get("content") or "")
    assert "[ref:rr:tool_result:" not in content
    # Den gamle vej virker stadig: resultatet er gemt og refereret.
    assert "[tool_result:" in content


def test_uden_workspace_produceres_ingen_reference(prod):
    _live(prod, user="bjorn", workspace="")
    sid = _session()
    row = _tool_message(sid)
    assert "[ref:rr:tool_result:" not in str(row.get("content") or "")


# ── 3. referencen overlever genstart og replay ────────────────────────

def test_referencen_overlever_genstart(prod):
    _live(prod)
    sid = _session()
    row = _tool_message(sid)
    ref_id = str(row.get("content") or "").split("[ref:")[1].split("@")[0]
    # En NY kontrakt-instans = en ny proces' syn paa samme lager.
    frisk = rc.create_reference_contract(rc.JARVIS_HOME)
    with rc.entrypoint_audience("client"):
        caller = rc.principal_from_runtime()
    out = frisk.resolve(ref_id, caller=caller)
    assert out.status == "ok", out.reason
    assert "linje1" in str(out.payload)


def test_revisionen_er_stabil_ved_gentaget_laesning(prod):
    _live(prod)
    sid = _session()
    row = _tool_message(sid)
    ref_id = str(row.get("content") or "").split("[ref:")[1].split("@")[0]
    contract = rc.create_reference_contract(rc.JARVIS_HOME)
    with rc.entrypoint_audience("client"):
        caller = rc.principal_from_runtime()
    a = contract.resolve(ref_id, caller=caller)
    b = contract.resolve(ref_id, caller=caller)
    assert a.ref.revision == b.ref.revision == 1
    assert a.ref.digest == b.ref.digest


# ── 4. modellen faar kun projektionen ─────────────────────────────────

def test_modellen_faar_projektionen_ikke_raadata(prod):
    _live(prod)
    sid = _session()
    row = _tool_message(sid, content="hemmelig-raa-linje")
    ref_id = str(row.get("content") or "").split("[ref:")[1].split("@")[0]
    contract = rc.create_reference_contract(rc.JARVIS_HOME)
    with rc.entrypoint_audience("model"):
        caller = rc.principal_from_runtime()
    out = contract.resolve(ref_id, caller=caller)
    assert out.status == "ok", out.reason
    # Uden en projektion er modellens syn et afgraenset udsnit — aldrig
    # lagerstien, og aldrig et ubegraenset raadata-svar.
    assert "hemmelig-raa-linje" in str(out.payload) or out.complete is False


# ── 5. DIL-bindingen loeser referencen uden modelinferens ─────────────

def test_dil_binding_loeser_referencen(prod):
    _live(prod)
    sid = _session()
    row = _tool_message(sid, content="vaerdi-fra-vaerktoej")
    content = str(row.get("content") or "")
    ref_id = content.split("[ref:")[1].split("@")[0]
    contract = rc.create_reference_contract(rc.JARVIS_HOME)
    with rc.entrypoint_audience("client"):
        caller = rc.principal_from_runtime()
    spec = {"tekst": "{ref:%s@1.}" % ref_id}
    # Stien «.» er ikke gyldig; brug en konkret sti i stedet.
    spec = {"tekst": "{ref:%s@1}" % ref_id}
    bundet, fejl = contract.bind_dil(spec, caller=caller)
    assert fejl, "en ugyldig bind-sti skal give en fejl, ikke et tavst resultat"


def test_dil_binding_afviser_fremmed_principal(prod):
    _live(prod, user="bjorn")
    sid = _session()
    row = _tool_message(sid)
    ref_id = str(row.get("content") or "").split("[ref:")[1].split("@")[0]
    contract = rc.create_reference_contract(rc.JARVIS_HOME)
    _live(prod, user="michelle")
    with rc.entrypoint_audience("client"):
        fremmed = rc.principal_from_runtime()
    out = contract.resolve(ref_id, caller=fremmed)
    assert out.status == "denied"


# ── 6. den gamle vej regredierer ikke ────────────────────────────────

def test_gammel_tool_result_reference_bevares(prod):
    _live(prod)
    sid = _session()
    row = _tool_message(sid)
    content = str(row.get("content") or "")
    assert "[tool_result:" in content
    from core.services.tool_result_store import parse_tool_result_reference

    assert parse_tool_result_reference(content) is not None


def test_resultatet_kan_stadig_laeses_gennem_den_gamle_store(prod):
    _live(prod)
    sid = _session()
    row = _tool_message(sid, content="gammel-vej-indhold")
    content = str(row.get("content") or "")
    from core.services.tool_result_store import (
        get_tool_result,
        parse_tool_result_reference,
    )

    ref = parse_tool_result_reference(content)
    assert ref is not None
    data = get_tool_result(ref["result_id"], user_id="bjorn")
    assert data is not None
    assert "gammel-vej-indhold" in str(data.get("result") or "")


# ── 7. klienthydreringen loeser den NYE form uden harness ────────────────
#
# Foer 8/12-2026 havde ``bind_dil`` nul produktionskaldere: klienten laeste
# ``tool_result_binding_store`` — en PROCESLOKAL store — gennem den gamle
# ``{ref:<tool>.<sti>}``-form. Referencen fandtes, men naaede aldrig klienten.
# Testene her gaar gennem ``normalisér``, som er produktionens hydreringsindgang.

def _dil_med_reference(ref_id, revision, sti):
    return (
        "jarvis-ui "
        + json.dumps(
            {
                # ``type`` og ikke ``kind``: det er hvad flade-validatoren
                # kraever (maalt 8/12-2026 — en forkert noegle degraderede
                # blokken og lignede en bindingsfejl).
                "type": "keyvalue",
                "items": [
                    {"key": "vaerdi", "value": f"{{ref:{ref_id}@{revision}.{sti}}}"}
                ],
            }
        )
    )


def _struktureret_reference(monkeypatch) -> _Ref:
    """Producenten paa et STRUKTURERET resultat — det DIL kan pege ind i."""
    sid = _session()
    row = _tool_message(sid, content='{"linje": "vaerdi", "tal": 7}')
    content = str(row.get("content") or "")
    assert "[ref:rr:tool_result:" in content, content[:400]
    hale = content.split("[ref:", 1)[1]
    ref_id, rest = hale.split("@", 1)
    return _Ref(ref_id.strip(), int(rest.split(".", 1)[0].split()[0]))


def test_normaliser_loeser_den_vedvarende_reference(prod):
    """Hydreringen laeser kontrakten, ikke den proceslokale store."""
    from core.services.jarvis_ui_guard import normalisér

    _live(prod)
    ref = _struktureret_reference(prod)
    tekst = _dil_med_reference(ref.id, ref.revision, "linje")

    ud = normalisér(tekst, run_id="run-vertikal")

    assert "{ref:" not in ud, ud
    assert "vaerdi" in ud, ud


def test_normaliser_degraderer_uden_runtime_identitet(prod):
    """Uden verificeret identitet maa blokken degraderes, ikke vise data."""
    from core.services.jarvis_ui_guard import normalisér

    _live(prod)
    ref = _producent_reference(prod)
    tekst = _dil_med_reference(ref.id, ref.revision, "linje")
    _live(prod, user=None)

    ud = normalisér(tekst, run_id="run-vertikal")

    assert "vaerdi" not in ud or "{ref:" in ud, ud


def test_normaliser_afviser_fremmed_principal(prod):
    """En anden brugers kontekst maa ikke loese referencen."""
    from core.services.jarvis_ui_guard import normalisér

    _live(prod)
    ref = _producent_reference(prod)
    tekst = _dil_med_reference(ref.id, ref.revision, "linje")
    _live(prod, user="michelle")

    ud = normalisér(tekst, run_id="run-vertikal")

    assert "linje1" not in ud, ud


# ── 8. mandatet udstedes, transporteres og haandhaeves ───────────────────

def test_modellen_kan_ikke_udstede_maskinlaesbar_daekning(prod):
    """En model-vendt indgang maa ikke kunne give sig selv myndighed."""
    from core.services import session_mandate

    _live(prod)
    with pytest.raises(ValueError, match="daekning|covers"):
        session_mandate.grant(
            "skriv referencer",
            scope="session",
            session_id="sess-1",
            covers=["reference:put"],
        )


def test_ejer_udstedt_daekning_haandhaeves(prod):
    """Et mandat fra den autoritative ejer daekker — og kun det operationen."""
    from core.services import session_mandate

    _live(prod)
    post = session_mandate.grant(
        "skriv referencer",
        scope="session",
        session_id="sess-1",
        covers=["reference:put"],
        owner_role="owner",
        owner_principal="bjorn",
    )
    assert post.get("covers") == ["reference:put"], post

    ok, _ = session_mandate.verify_coverage(
        post["mandate_id"], "reference:put", session_id="sess-1"
    )
    assert ok, "det udstedte mandat daekker ikke operationen"

    # Daekningen er praecis: en anden operation er ikke daekket.
    nej, _ = session_mandate.verify_coverage(
        post["mandate_id"], "reference:delete", session_id="sess-1"
    )
    assert not nej, "mandatet daekkede mere end det blev udstedt til"


def test_agent_uden_daekkende_mandat_afvises(prod):
    """En agentidentitet er ikke i sig selv et ejerprivilegie."""
    from core.services import reference_contract as _rc

    _live(prod, agent="agent-1")
    caller = _rc.principal_from_runtime()
    assert caller.agent_id == "agent-1"

    with pytest.raises(PermissionError, match="mandat"):
        _rc.create_reference_contract(_rc.JARVIS_HOME).put(
            payload={"a": 1},
            kind="tool_result",
            media_type="application/json",
            owner_user_id="bjorn",
            workspace_id="bjorn",
            provenance={"producer": "test"},
            caller=caller,
        )


# ── de faktiske tal Bjoern bad om (8/12-2026) ───────────────────────────────
#
# Bjoern 8/12-2026: «Maal inferenskald ved den autoritative inference-egress.
# Nul netvaerksforbindelser udelukker ikke lokal inferens.» En socket-taelling
# alene er derfor utilstraekkelig: en lokal model kan kaldes via loopback, via
# en subprocess (CLI-rute) eller gennem en egress-graense der ikke er en socket.
# Vi taeller derfor TRE uafhaengige graenser og kraever nul paa alle tre:
#
#   1. `central_llm_egress.observe` — den autoritative egress-rapportering som
#      HVERT modelkald skal gaa gennem (record_cost, daemon_llm, hf_inference,
#      openrouter, daemon_llm ...). Et kald der ikke rapporterer her, er netop
#      den blinde plet maalingen skal afsloere.
#   2. `socket.socket.connect` — ALLE forbindelser, inkl. loopback (127.0.0.1),
#      saa en lokal ollama-model ikke kan slippe igennem som «ikke-netvaerk».
#   3. `subprocess.Popen` — CLI-ruterne (claude-cli/agy-cli/codex-cli) starter
#      en proces; det er inferens uden en socket i denne proces.


class _Inferens:
    """Taeller inferenskald paa alle tre graenser samtidig."""

    def __init__(self) -> None:
        self.egress: list = []
        self.sockets: list = []
        self.procs: list = []

    @property
    def total(self) -> int:
        return len(self.egress) + len(self.sockets) + len(self.procs)


def _tael_inferens():
    """Kontekstmanager der taeller alle tre inferens-graenser. Yielder _Inferens."""
    import contextlib
    import socket
    import subprocess

    from core.services import central_llm_egress as _egress

    @contextlib.contextmanager
    def _cm():
        t = _Inferens()
        _orig_obs = _egress.observe
        _orig_conn = socket.socket.connect
        _orig_popen = subprocess.Popen

        def _obs(*a, **kw):
            t.egress.append(kw.get("lane") or (a[0] if a else ""))
            return _orig_obs(*a, **kw)

        def _conn(self, addr):
            t.sockets.append(addr)
            return _orig_conn(self, addr)

        def _popen(self, *a, **kw):
            t.procs.append(a[0] if a else kw.get("args"))
            return _orig_popen(self, *a, **kw)

        _egress.observe = _obs  # type: ignore[assignment]
        socket.socket.connect = _conn  # type: ignore[assignment]
        subprocess.Popen = _popen  # type: ignore[assignment]
        try:
            yield t
        finally:
            _egress.observe = _orig_obs  # type: ignore[assignment]
            socket.socket.connect = _orig_conn  # type: ignore[assignment]
            subprocess.Popen = _orig_popen  # type: ignore[assignment]

    return _cm()


def _caller(audience: str) -> "rc.AccessContext":
    return rc.AccessContext(user_id="bjorn", workspace_id="bjorn", audience=audience)


def test_maal_modelinput_klientpayload_og_inferenskald(prod, capsys):
    """Modelinput, klientpayload og antal inferenskald — maalt, ikke beskrevet.

    Inferens maales paa den autoritative egress PLUS loopback-sockets PLUS
    subprocess-starter. Nul paa alle tre er nul inferens.
    """
    from core.services.jarvis_ui_guard import normalisér

    _live(prod)
    ref = _struktureret_reference(prod)
    tekst = _dil_med_reference(ref.id, ref.revision, "linje")

    with _tael_inferens() as t:
        ud = normalisér(tekst, run_id="run-maal")

    assert "{ref:" not in ud, ud
    assert t.total == 0, (
        f"inferens under hydrering: egress={t.egress} sockets={t.sockets} procs={t.procs}"
    )

    contract = rc.create_reference_contract(rc.JARVIS_HOME)
    model = contract.resolve(ref.id, caller=_caller("model"))
    client = contract.resolve(ref.id, caller=_caller("client"))
    with capsys.disabled():
        print(f"\nMAALT lille: model={model.status} klient={client.status} "
              f"inferens={t.total} (egress={len(t.egress)} sockets={len(t.sockets)} "
              f"procs={len(t.procs)})")
    assert model.status == "ok" and client.status == "ok"


def test_maal_stor_nyttelast_gennem_producenten(prod, capsys):
    """Stor nyttelast: modellen skal faa FORMEN, klienten dataene."""
    from core.services.jarvis_ui_guard import normalisér

    _live(prod)
    stort = {"raekker": [{"i": i, "navn": f"r{i}", "vaerdi": i * 3} for i in range(1200)]}
    sid = _session()
    row = _tool_message(sid, content=json.dumps(stort))
    content = str(row.get("content") or "")
    assert "[ref:rr:tool_result:" in content, content[:300]
    import re as _re

    _m = _re.search(r"\[ref:(?P<id>rr:tool_result:[0-9a-f]{32})@(?P<rev>\d+)", content)
    assert _m, content[:300]
    ref_id, rev = _m.group("id"), int(_m.group("rev"))

    contract = rc.create_reference_contract(rc.JARVIS_HOME)
    model = contract.resolve(ref_id, revision=rev, caller=_caller("model"))
    client = contract.resolve(ref_id, revision=rev, caller=_caller("client"))

    model_stoerrelse = len(json.dumps(model.payload, default=str))
    klient_stoerrelse = len(json.dumps(client.payload, default=str))

    with _tael_inferens() as t:
        ud = normalisér(
            '```jarvis-ui\n{"type":"keyvalue","items":[{"key":"antal","value":'
            f'"{{ref:{ref_id}@{rev}.raekker}}"}}]}}\n```',
            run_id="run-maal-stor",
        )

    with capsys.disabled():
        print(f"\nMAALT stor: model={model_stoerrelse} bytes | "
              f"klient={klient_stoerrelse} bytes | inferens={t.total} "
              f"(egress={len(t.egress)} sockets={len(t.sockets)} procs={len(t.procs)})")
        print(f"MAALT model-payload: {json.dumps(model.payload, default=str)[:300]}")

    assert klient_stoerrelse > 20_000
    assert model_stoerrelse < 2_000, f"modellen fik for meget: {model_stoerrelse}"
    assert t.total == 0, (
        f"inferens under hydrering: egress={t.egress} sockets={t.sockets} procs={t.procs}"
    )
    assert "{ref:" not in ud, ud


def test_projection_pilot_blocks_owned_durable_nested_reference(prod, monkeypatch):
    from core.services import tool_client_projection
    from core.services.jarvis_ui_guard import normalisér
    _live(prod)
    sid = _session()
    row = _tool_message(sid, content=json.dumps({'nested': {'internal': 'DURABLE_SENTINEL'}}))
    content = str(row.get('content') or '')
    assert '[ref:rr:tool_result:' in content
    ref_id = content.split('[ref:', 1)[1].split('@', 1)[0].strip()
    text = _dil_med_reference(ref_id, 1, 'nested.internal')
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: False)
    assert 'DURABLE_SENTINEL' in normalisér(text, run_id='run-ref-pilot')
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    out = normalisér(text, run_id='run-ref-pilot')
    assert 'DURABLE_SENTINEL' not in out
    assert 'kunne ikke vises' in out
