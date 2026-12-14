"""Path B P0: admission skal afgøres FØR et kald annonceres til klienten.

Målt 7/12-2026: ``visible_tool_exec`` sendte hvert bestilt kald som en
eksekverbar ``tool_call``-SSE og registrerede det i ``local_tool_broker`` før
``_execute_local_tool_calls`` snittede listen ved 5. Klienten kørte derfor kald
6+ lokalt med sideeffekt, mens serveren aldrig ventede på resultatet og svarede
«not executed». Testene her låser at admissionen ligger før annonceringen, og at
de overskydende kald får disposition ``deferred`` — ikke ``not executed``.
"""
from core.services import simple_tool_executor as ste


def _kald(n: int) -> list[dict]:
    return [
        {"id": f"call_{i}", "function": {"name": f"tool_{i}", "arguments": {}}}
        for i in range(n)
    ]


def test_admit_round_splitter_ved_cap():
    admitted, dropped = ste.admit_round(_kald(8), cap=5, run_id="r1", vej="lokal")
    assert len(admitted) == 5
    assert len(dropped) == 3
    # Rækkefølgen bevares: det er de første fem der dispatches.
    assert [tc["id"] for tc in admitted] == [f"call_{i}" for i in range(5)]
    assert [tc["id"] for tc in dropped] == ["call_5", "call_6", "call_7"]


def test_admit_round_rapporterer_disposition_deferred(monkeypatch):
    setninger: list[tuple[str, dict]] = []

    class _Bus:
        @staticmethod
        def publish(kind, payload):
            setninger.append((kind, payload))

    monkeypatch.setattr(ste, "event_bus", _Bus)
    ste.admit_round(_kald(7), cap=5, run_id="r2", vej="lokal")

    assert len(setninger) == 1
    kind, payload = setninger[0]
    assert kind == "tool.batch_truncated"
    assert payload["requested"] == 7
    assert payload["admitted"] == 5
    assert payload["cap"] == 5
    assert payload["vej"] == "lokal"
    # Kernen i P0: de overskydende blev aldrig dispatchet, så deres udfald er
    # «deferred» — ikke «not executed», som var den løgn der skjulte mutationen.
    assert payload["disposition"] == "deferred"
    assert payload["dropped"] == ["tool_5", "tool_6"]


def test_admit_round_tavs_under_cap(monkeypatch):
    setninger: list[tuple[str, dict]] = []

    class _Bus:
        @staticmethod
        def publish(kind, payload):
            setninger.append((kind, payload))

    monkeypatch.setattr(ste, "event_bus", _Bus)
    admitted, dropped = ste.admit_round(_kald(3), cap=5, run_id="r3")
    assert len(admitted) == 3
    assert dropped == []
    assert setninger == []


def test_admit_round_overlever_fejlende_eventbus(monkeypatch):
    class _Bus:
        @staticmethod
        def publish(kind, payload):
            raise RuntimeError("eventbus nede")

    monkeypatch.setattr(ste, "event_bus", _Bus)
    # En måling må aldrig koste eksekveringen.
    admitted, dropped = ste.admit_round(_kald(6), cap=5, run_id="r4")
    assert len(admitted) == 5
    assert len(dropped) == 1


def test_admit_round_haandterer_tom_liste():
    admitted, dropped = ste.admit_round([], cap=5, run_id="r5")
    assert admitted == []
    assert dropped == []
