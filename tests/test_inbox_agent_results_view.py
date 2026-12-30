from tests.inbox_admission_support import world
from tests.test_m4_agent_result_inbox_ack import _make_assignment
from tests.test_inbox_attention import home, mutate, ack, detail


def test_ack_releases_mutation_but_keeps_failed_agent_visible(home):
    aid, msg = _make_assignment("owner", home[0])
    assert mutate("one")["blokeret"]
    assert ack({"id": aid})["settled"] is False
    assert not mutate("two")["blokeret"]
    result = detail(aid)
    assert result["status"] == "ok"
    assert "Kvitteret. Afventer bevis fra kilden. inbox_done kan ikke afslutte et agentresultat." in result["tekst"]
    assert result["item"]["status"] == "venter"
    assert result["item"]["source_id"] == aid
    assert not result["item"]["blocker"]
