from tests.inbox_admission_support import world
from tests.test_nexus_inbox_adapter import nexus
from tests.test_inbox_attention import home, _question
from core.services import inbox_state


def test_nexus_text_cannot_replace_a_source_receipt(world, home, nexus, monkeypatch):
    mid, post = _question(world, nexus, monkeypatch)
    key = post["kilde_id"]
    assert inbox_state.done("owner", key, bevis="I looked at the message")["reason"] == "source_evidence_required"
    assert inbox_state.drop("owner", key, "acknowledged")["reason"] == "source_evidence_required"
    assert nexus._load()[mid]["processing_status"] == "pending"
