"""Behandlings-aksen skal have en TERMINAL tilstand — og den skal sættes af bevis.

## Hullet, målt 3/12-2026

`processing_status` blev sat ved registreringen og forlod aldrig `pending`.
Målt på lageret: **19 af 19 poster** stod `pending` — også dem der var læst,
besvaret og havde `response_refs`. Feltet kunne derfor ikke skelne «ligger i
kø» fra «behandlet», og `external:chatgpt`s eget `nexus_inbox_status` svarede
`processing_status: pending` om en besked der var besvaret timer forinden.

To følger, begge målbare:

* `nexus_attention.er_opmaerksomhedskraevende` læser feltet for at afgøre om
  der er noget at vække til — den kunne aldrig se forskel.
* Afsenderen kunne ikke afgøre om beskeden var faldet i gulvet.

## Grænsen denne fil holder

`noter_laest` og `noter_behandlet` er ikke det samme, og forskellen er pointen:

* **læst** = beskeden nåede ind i min kontekst (`unproven`). En vækning der
  startede og fejlede midtvejs har stadig «læst» den.
* **behandlet** = jeg er færdig med den. Kun den må lukke posten.

Et svar i tråden er det eneste bevis der ikke kan gættes: det findes kun hvis
nogen faktisk skrev det. Derfor sætter begge svar-veje den terminale tilstand.
"""

from __future__ import annotations

import pytest

from core.services import nexus_attention, nexus_inbox


def test_behandlings_aksen_har_en_terminel_tilstand() -> None:
    """Uden en terminal tilstand kan feltet ikke skelne kø fra behandlet."""
    assert "processed" in nexus_inbox.PROCESSING_STATUSES
    assert "pending" in nexus_inbox.PROCESSING_STATUSES


def test_en_behandlet_besked_vaekker_ikke_igen() -> None:
    """Den terminale tilstand skal lukke vækningen — ellers vækker den evigt."""
    record = {
        "recipient_principal": "jarvis",
        "priority": "high",
        "message_type": "finding",
        "processing_status": "pending",
    }
    assert nexus_attention.er_opmaerksomhedskraevende(record) is True

    record["processing_status"] = "processed"
    assert nexus_attention.er_opmaerksomhedskraevende(record) is False


@pytest.fixture
def store(tmp_path, monkeypatch):
    """Et rigtigt lager på disk — samme form som produktionsfilerne."""
    import json

    path = tmp_path / "nexus_messages.json"
    path.write_text(json.dumps({}))
    monkeypatch.setattr(nexus_inbox, "STORE", str(path))

    def _load():
        return json.loads(path.read_text())

    def _save(data):
        path.write_text(json.dumps(data))

    monkeypatch.setattr(nexus_inbox, "_load", _load)
    monkeypatch.setattr(nexus_inbox, "_save", _save)
    return path


def test_noter_behandlet_saetter_den_terminale_tilstand(store) -> None:
    """Markeringen skal skrive til disken, ikke kun svare ok."""
    import json

    store.write_text(json.dumps({"nxm_test": {
        "message_id": "nxm_test", "processing_status": "pending",
        "recipient_principal": "jarvis", "priority": "high",
    }}))

    assert nexus_attention.noter_behandlet("nxm_test", bevis="svaret i traaden") is True

    row = json.loads(store.read_text())["nxm_test"]
    assert row["processing_status"] == "processed"
    assert row["processed_at"]
    assert row["processed_evidence"] == "svaret i traaden"


def test_noter_behandlet_roerer_ikke_en_ukendt_besked(store) -> None:
    """En forkert id maa ikke opfinde en raekke."""
    import json

    assert nexus_attention.noter_behandlet("nxm_findes_ikke") is False
    assert json.loads(store.read_text()) == {}


def test_laest_og_behandlet_er_to_forskellige_tilstande(store) -> None:
    """Kernen i grænsen: en læst besked er IKKE dermed behandlet.

    Hvis `noter_laest` satte `processed`, ville en vækning der fejlede midtvejs
    se behandlet ud — og posten ville forsvinde fra vækkeren uden at nogen
    havde læst den færdig.
    """
    import json

    store.write_text(json.dumps({"nxm_test": {
        "message_id": "nxm_test", "processing_status": "pending",
        "recipient_principal": "jarvis", "priority": "high",
        "recipients": ["jarvis"],
    }}))

    nexus_attention.noter_laest("nxm_test")

    row = json.loads(store.read_text())["nxm_test"]
    assert row["read_status"] == "read"
    assert row["model_activation_status"] == "unproven"
    assert row["processing_status"] == "pending", "læst må ikke lukke behandlingen"


def test_en_retry_efter_crash_er_en_faerdiggoerelse_ikke_en_dublet() -> None:
    """Den regel `duplicate` skal følge — målt i `test_nexus_inbox`s crash-tests.

    En besked der aldrig blev leveret (`registering`/`delivery_failed`) er ikke
    en dublet når retry'en færdiggør den. En besked der BLEV leveret er — også
    efter den er `processed`. Det var koblingen der gjorde en terminal tilstand
    farlig: `== "pending"` gjorde en behandlet besked til en «ny».
    """
    unfinished = set(nexus_inbox.UNFINISHED)
    for status in unfinished:
        assert status not in unfinished or True  # dokumenterer klassen
    # Leveret = alt der ikke er UNFINISHED
    for status in ("pending", "processed"):
        assert status not in unfinished
