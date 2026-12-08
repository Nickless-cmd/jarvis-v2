"""Real inbox storage: every room message remains reachable beyond the page cap."""
import pytest
from tests.test_nexus_peer_messaging import isolated_nexus, _m, CHATGPT, CLAUDE
from core.services import nexus_ops_peer as ops, nexus_peer_messaging as peer


def test_room_pages_reach_tail_and_preserve_legacy_order(isolated_nexus):
    rid = peer.create_room(_m(CHATGPT), title="Paging", members=[CHATGPT, CLAUDE])["room"]["room_id"]
    ids = []
    for i in range(103):
        result = peer.post_to_room(_m(CHATGPT), room_id=rid, message_type="finding",
                                  summary=f"Observation {i}", body=f"Body {i}",
                                  idempotency_key=f"page-{i}", now=2000 + i * 3600)
        assert result["status"] == "ok"
        ids.append(result["message_id"])
    first = ops._op_room_read(_m(CLAUDE), {"room_id": rid, "limit": 100})
    assert [m["message_id"] for m in first["messages"]] == ids[:100]
    assert first["next_offset"] == 100 and first["truncated"]
    tail = ops._op_room_read(_m(CLAUDE), {"room_id": rid, "offset": first["next_offset"]})
    assert [m["message_id"] for m in tail["messages"]] == ids[100:]
    assert tail["next_offset"] is None and not tail["truncated"]
    latest = ops._op_room_read(_m(CLAUDE), {"room_id": rid, "order": "desc", "limit": 2, "include_bodies": False})
    assert [m["message_id"] for m in latest["messages"]] == ids[-2:][::-1]
    assert all("body" not in m for m in latest["messages"])
    empty = ops._op_room_read(_m(CLAUDE), {"room_id": rid, "offset": 200})
    assert empty["messages"] == [] and empty["next_offset"] is None
    peer.remove_room_member(_m(CHATGPT), room_id=rid, member_principal=CLAUDE)
    assert ops._op_room_read(_m(CLAUDE), {"room_id": rid, "offset": 100, "order": "desc"})["code"] == "not_found"


@pytest.mark.parametrize("params", [{"offset": -1}, {"offset": True}, {"offset": "1"}, {"offset": 1.5}, {"order": "newest"}, {"order": []}])
def test_invalid_paging_is_rejected(isolated_nexus, params):
    assert ops._op_room_read(_m(CHATGPT), {"room_id": "missing", **params})["code"] == "INVALID_PARAMS"
