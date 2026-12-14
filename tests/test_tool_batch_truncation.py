"""Bestilte kald skal måles FØR snittet — ikke som eksekverede kald.

Målt 7/12-2026: `tool.completed` kan kun vise hvad der slap gennem
`tool_calls[:cap]`, så et bindende loft og en adfærd der aldrig når op til
loftet ser identiske ud i eksekveringsloggen. `tool.batch_truncated` bærer
efterspørgslen, og disse tests værner om at den fyrer præcis når der faktisk
blev skåret — ikke oftere.
"""
from core.services import simple_tool_executor as ste


def _calls(n: int) -> list[dict]:
    return [{"function": {"name": f"tool{i}", "arguments": {}}} for i in range(n)]


def test_rapporterer_naar_flere_er_bestilt_end_tilladt(monkeypatch):
    events: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        ste.event_bus, "publish", lambda kind, payload: events.append((kind, payload))
    )

    out = ste._snit_og_rapporter(_calls(7), cap=5, run_id="run-x")

    assert len(out) == 5
    assert len(events) == 1
    kind, payload = events[0]
    assert kind == "tool.batch_truncated"
    assert payload["requested"] == 7
    assert payload["admitted"] == 5
    assert payload["cap"] == 5
    assert payload["run_id"] == "run-x"
    assert payload["dropped"] == ["tool5", "tool6"]


def test_rapporterer_intet_naar_alt_er_tilladt(monkeypatch):
    events: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        ste.event_bus, "publish", lambda kind, payload: events.append((kind, payload))
    )

    out = ste._snit_og_rapporter(_calls(3), cap=5, run_id="run-y")

    assert len(out) == 3
    assert events == []


def test_rapporterer_intet_praecis_paa_grænsen(monkeypatch):
    events: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        ste.event_bus, "publish", lambda kind, payload: events.append((kind, payload))
    )

    out = ste._snit_og_rapporter(_calls(5), cap=5, run_id="run-z")

    assert len(out) == 5
    assert events == []


def test_rapportering_maa_aldrig_kaste(monkeypatch):
    """Telemetri er additiv: fejler eventbus, skal kaldet stadig returnere sine kald."""
    def boom(kind, payload):
        raise RuntimeError("eventbus nede")

    monkeypatch.setattr(ste.event_bus, "publish", boom)

    out = ste._snit_og_rapporter(_calls(9), cap=5, run_id="run-w")

    assert len(out) == 5


def test_tom_liste_er_no_op(monkeypatch):
    events: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        ste.event_bus, "publish", lambda kind, payload: events.append((kind, payload))
    )

    assert ste._snit_og_rapporter([], cap=5) == []
    assert ste._snit_og_rapporter(None, cap=5) == []
    assert events == []


def test_vej_skelnes_fra_kalderens_funktionsnavn(monkeypatch):
    """Rapporteringen skal kunne sige hvilken eksekveringsvej der snittede."""
    events: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        ste.event_bus, "publish", lambda kind, payload: events.append((kind, payload))
    )

    def _execute_local_tool_calls(tool_calls):  # navnet er det der læses
        return ste._snit_og_rapporter(tool_calls, cap=2, run_id="r")

    def _execute_simple_tool_calls(tool_calls):
        return ste._snit_og_rapporter(tool_calls, cap=2, run_id="r")

    _execute_local_tool_calls(_calls(4))
    _execute_simple_tool_calls(_calls(4))

    assert [p["vej"] for _, p in events] == ["lokal", "server"]
