"""PT-005: dispatch-ejeren — subkald gennem den EKSISTERENDE gateway.

Testene her beviser hver af de seks porte i ``ptc_dispatch.build_dispatch``
enkeltvis. Rækkefølgen er kontrakten: et kald der afvises af en tidlig port må
ALDRI have nået en senere, for den senere har en sideeffekt.

Budget-DB'en isoleres: en test der skriver til drifts-ledgeren er en mutation
med et grønt resultat (samme fælde som ``test_execution_budget.py`` ramte).
"""
from __future__ import annotations

import sqlite3

import pytest

from core.services import execution_budget as eb
from core.services import ptc_bridge, ptc_runtime
from core.services import ptc_dispatch as pd
from core.services.ptc_bridge import Call

RUN = "run-ptc-1"
ROUND = "round-1"


@pytest.fixture(autouse=True)
def _isoleret_db(tmp_path, monkeypatch):
    db = tmp_path / "budget.db"

    def _conn():
        c = sqlite3.connect(str(db))
        c.execute("PRAGMA busy_timeout = 5000")
        return c

    monkeypatch.setattr(eb, "_conn", _conn)
    eb.aabn_runde(RUN, ROUND, bestilt=10)
    return db


def _ctx(**over):
    base = dict(
        run_id=RUN, round_key=ROUND, session_id="s1", tool_scope="",
        role="owner", mandate="m1", target="server:chat",
        owner="bjorn", workspace="bjorn",
        # Produktionskravet: uden et autoritativt overordnet kald-id afvises
        # konteksten, saa fixturet baerer det som runtime ville stemple det.
        parent_call_id="call-TEST",
    )
    base.update(over)
    return pd.for_run(**base)


def _call(tool="read_file", **args):
    return Call(1, tool, args or {"path": "/tmp/x"})


def test_scope_gate_refuses_name_outside_authorized_toolbox(monkeypatch):
    """Port 1: et navn uden for toolboxen afvises FØR budget og gateway."""
    kaldt: list[str] = []
    monkeypatch.setattr(
        "core.tools.tool_scoping.is_tool_allowed",
        lambda *, role, scope, name: False,
    )
    dispatch = pd.build_dispatch(_ctx(), execute=lambda n, a: kaldt.append(n) or {"status": "ok"})

    result = dispatch(_call())

    assert result.ok is False
    assert "autorise" in result.error
    assert kaldt == [], "gatewayen må ikke være kaldt når scope-porten afviser"


def test_mutation_barrier_refuses_write_without_explicit_permission(monkeypatch):
    """Port 2: kun beviseligt read_only slipper igennem som standard."""
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    monkeypatch.setattr(eb, "effektklasse", lambda name, args=None: "non_idempotent_write")
    kaldt: list[str] = []
    dispatch = pd.build_dispatch(_ctx(), execute=lambda n, a: kaldt.append(n) or {"status": "ok"})

    result = dispatch(_call("write_file", path="/tmp/x", content="hej"))

    assert result.ok is False
    assert "read_only" in result.error
    assert kaldt == []


def test_mutation_barrier_opens_only_when_owner_allows(monkeypatch):
    """Samme port, åbnet eksplicit: skrivningen må da gå igennem."""
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    monkeypatch.setattr(eb, "effektklasse", lambda name, args=None: "non_idempotent_write")
    dispatch = pd.build_dispatch(
        _ctx(allow_mutations=True),
        execute=lambda n, a: {"status": "ok", "skrevet": True},
    )

    result = dispatch(_call("write_file", path="/tmp/x", content="hej"))

    assert result.ok is True
    assert result.value["skrevet"] is True


def test_unknown_effect_is_treated_as_writing(monkeypatch):
    """``unknown`` er ikke en fri adgang — budgettets egen konservative dom."""
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    monkeypatch.setattr(eb, "effektklasse", lambda name, args=None: "unknown")
    kaldt: list[str] = []
    dispatch = pd.build_dispatch(_ctx(), execute=lambda n, a: kaldt.append(n) or {"status": "ok"})

    result = dispatch(_call())

    assert result.ok is False
    assert kaldt == []


def test_budget_gate_refuses_when_reservation_is_denied(monkeypatch):
    """Port 3: et afvist budgetloft stopper kaldet før gatewayen."""
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    monkeypatch.setattr(eb, "effektklasse", lambda name, args=None: "read_only")
    monkeypatch.setattr(eb, "reserver", lambda *a, **k: False)
    kaldt: list[str] = []
    dispatch = pd.build_dispatch(_ctx(), execute=lambda n, a: kaldt.append(n) or {"status": "ok"})

    result = dispatch(_call())

    assert result.ok is False
    assert "budgettet" in result.error
    assert kaldt == []


def test_dispatch_record_failure_blocks_the_call(monkeypatch):
    """Port 4: kan kaldet ikke bogføres, kører det IKKE (fail-closed)."""
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    monkeypatch.setattr(eb, "effektklasse", lambda name, args=None: "read_only")
    monkeypatch.setattr(eb, "noter_dispatch", lambda *a, **k: False)
    kaldt: list[str] = []
    dispatch = pd.build_dispatch(_ctx(), execute=lambda n, a: kaldt.append(n) or {"status": "ok"})

    result = dispatch(_call())

    assert result.ok is False
    assert "bogf" in result.error
    assert kaldt == []


def test_read_only_call_passes_all_gates_and_is_settled(monkeypatch):
    """Den gyldige vej: alle seks porte passerer, og kaldet afregnes."""
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    monkeypatch.setattr(eb, "effektklasse", lambda name, args=None: "read_only")
    dispatch = pd.build_dispatch(_ctx(), execute=lambda n, a: {"status": "ok", "indhold": "42"})

    result = dispatch(_call())

    assert result.ok is True
    assert result.value["indhold"] == "42"
    tilstand = eb.tilstand(RUN, ROUND)
    assert tilstand["dispatched"] == 1
    assert tilstand["settled"] == 1


def test_cancellation_stops_before_side_effect(monkeypatch):
    """Cancellation tjekkes FØR reservation — et stoppet kald brænder intet."""
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    kaldt: list[str] = []
    dispatch = pd.build_dispatch(
        _ctx(), er_afbrudt=lambda: True,
        execute=lambda n, a: kaldt.append(n) or {"status": "ok"},
    )

    result = dispatch(_call())

    assert result.ok is False
    assert "afbrudt" in result.error
    assert kaldt == []
    assert eb.tilstand(RUN, ROUND)["reserved"] == 0


def test_gateway_exception_is_recorded_as_unknown_outcome(monkeypatch):
    """Et kast fra gatewayen KAN have haft sideeffekt — ikke en ren fejl."""
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    monkeypatch.setattr(eb, "effektklasse", lambda name, args=None: "read_only")

    def _bomber(n, a):
        raise RuntimeError("forbindelsen faldt")

    dispatch = pd.build_dispatch(_ctx(), execute=_bomber)

    with pytest.raises(RuntimeError):
        dispatch(_call())

    # Kaldet står dispatchet og UAFKLARET: det må ikke kunne gentages frit.
    række = eb._conn().execute(
        "SELECT outcome_state, settled FROM execution_budget_calls "
        "WHERE run_id = ? AND round_key = ?", (RUN, ROUND),
    ).fetchone()
    assert række[0] == "unknown_outcome"
    assert række[1] == 0


def test_authorized_bindings_is_the_toolbox_not_the_catalog():
    """Bindingerne er den AUTUELLE toolbox — ikke alle 549 værktøjer."""
    alle = pd.authorized_bindings(role="owner", scope="")
    chat = pd.authorized_bindings(role="owner", scope="chat")

    assert len(chat) < len(alle), "chat-scope skal indsnævre toolboxen"
    assert len(chat) < 549


def test_call_loaded_tool_is_unwrapped_before_scope_check(monkeypatch):
    """Et pakket kald må ikke kunne omgå scope ved at skjule det egentlige navn."""
    set_navne: list[str] = []

    def _scope(*, role, scope, name):
        set_navne.append(name)
        return False

    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", _scope)
    dispatch = pd.build_dispatch(_ctx(), execute=lambda n, a: {"status": "ok"})

    dispatch(Call(1, "call_loaded_tool", {"navn": "write_file", "argumenter": {"path": "/x"}}))

    assert set_navne == ["write_file"], "scope skal se det indre navn, ikke indpakningen"


# ── Kald-identitet paa tvaers af programmer i samme run+runde ─────────────
# Bjoern 8/12-2026: «build_dispatch nulstiller seq, mens call_id dannes ud fra
# run_id og seq. Bevis unik identitet ved flere PTC-programmer i samme run og
# runde. Bind subcalls til det konkrete overordnede run_code-kald.»


def test_to_programmer_i_samme_runde_faar_forskellige_call_ids(monkeypatch):
    """Uden bindingen kolliderede det andet programs foerste kald med det foerstes."""
    set_ids: list[str] = []
    monkeypatch.setattr(
        eb, "reserver",
        lambda run_id, round_key, call_id, **kw: (set_ids.append(call_id), True)[1],
    )
    monkeypatch.setattr(eb, "noter_dispatch", lambda *a, **kw: True)
    monkeypatch.setattr(eb, "afregn", lambda *a, **kw: True)

    a = pd.build_dispatch(_ctx(parent_call_id="call-AAA"), execute=lambda n, x: {"status": "ok"})
    b = pd.build_dispatch(_ctx(parent_call_id="call-BBB"), execute=lambda n, x: {"status": "ok"})
    a(_call())
    b(_call())

    assert len(set_ids) == 2
    assert set_ids[0] != set_ids[1], f"kollision: {set_ids}"
    assert set_ids[0].startswith("call-AAA-")
    assert set_ids[1].startswith("call-BBB-")


def test_subkald_baerer_det_overordnede_kald(monkeypatch):
    """Id'et skal pege paa det konkrete run_code-kald, ikke kun paa koerslen."""
    set_ids: list[str] = []
    monkeypatch.setattr(
        eb, "reserver",
        lambda run_id, round_key, call_id, **kw: (set_ids.append(call_id), True)[1],
    )
    monkeypatch.setattr(eb, "noter_dispatch", lambda *a, **kw: True)
    monkeypatch.setattr(eb, "afregn", lambda *a, **kw: True)

    dispatch = pd.build_dispatch(_ctx(parent_call_id="call-XYZ"), execute=lambda n, x: {"status": "ok"})
    dispatch(_call())
    dispatch(_call())

    assert set_ids == ["call-XYZ-1", "call-XYZ-2"], set_ids


def test_uden_overordnet_kald_afvises_frem_for_at_gaette(monkeypatch):
    """Et gættet id er værre end ingen kørsel: det kolliderer med et andet program.

    Den tidligere version faldt tilbage på et run-id. Det gav et id der så
    gyldigt ud, men som to programmer i samme runde kunne dele — og budgettet
    ville afvise det andet som genbrugt call-id: en legitim afvisning der
    skjulte en manglende identitet.
    """
    set_ids: list[str] = []
    monkeypatch.setattr(
        eb, "reserver",
        lambda run_id, round_key, call_id, **kw: (set_ids.append(call_id), True)[1],
    )
    monkeypatch.setattr(eb, "noter_dispatch", lambda *a, **kw: True)
    monkeypatch.setattr(eb, "afregn", lambda *a, **kw: True)

    with pytest.raises(ValueError):
        pd.for_run(run_id=RUN, round_key=ROUND, role="owner",
                   owner="bjorn", workspace="bjorn")

    with pytest.raises(ValueError):
        pd.build_dispatch(
            pd.DispatchContext(run_id=RUN, round_key=ROUND, role="owner"),
            execute=lambda n, x: {"status": "ok"},
        )

    assert set_ids == [], "intet kald maa naa budgettet uden et overordnet id"


def test_parallelle_kald_koerer_samtidigt_paa_vaerten():
    """Promise.all skal give SAMTIDIGE subkald — syntaks alene er ikke bevis.

    Den tidligere pumpe dispatchede hvert kald synkront inde i select-løkken,
    så fire kald i ét Promise.all blev fire sekventielle kald. Her måles det
    faktiske antal kald der var i gang samtidigt.
    """
    import threading
    import time as _t

    aktive = 0
    peak = 0
    laas = threading.Lock()

    def dispatch(call):
        nonlocal aktive, peak
        with laas:
            aktive += 1
            peak = max(peak, aktive)
        _t.sleep(0.15)
        with laas:
            aktive -= 1
        return ptc_bridge.DispatchResult(True, {"id": call.call_id})

    execution = ptc_runtime.execute(
        "const svar = await Promise.all([\n"
        "  tools.echo({n: 1}), tools.echo({n: 2}),\n"
        "  tools.echo({n: 3}), tools.echo({n: 4}),\n"
        "]);\n"
        "inspect(svar.length);\n",
        bindings=["echo"], dispatch=dispatch,
    )
    assert execution.result["status"] == "ok", execution.result["stderr"]
    assert execution.inspected == (4,)
    assert execution.bridge is not None
    assert execution.bridge.peak_concurrency > 1, (
        f"kaldene blev serialiseret (peak={execution.bridge.peak_concurrency})")


def test_blokerende_dispatch_kan_ikke_omgaa_fristen():
    """Fristen blev foerst kontrolleret MELLEM to kald — et blokerende hang i 300 s."""
    import time as _t

    def dispatch(call):
        _t.sleep(5.0)
        return ptc_bridge.DispatchResult(True, 1)

    started = _t.monotonic()
    execution = ptc_runtime.execute(
        "await tools.echo({});",
        bindings=["echo"], dispatch=dispatch,
        limits=ptc_runtime.Limits(timeout_s=1.0),
    )
    brugt = _t.monotonic() - started
    assert execution.result["status"] == "timeout", execution.result
    assert brugt < 4.0, f"fristen blev ikke haandhaevet: {brugt:.1f}s"
