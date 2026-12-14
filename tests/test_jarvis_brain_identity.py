"""derive_created_by udleder ejer-markeringen af kalderens kontekst.

Flyttet til eget modul 14/12-2026 (side-aa60eb4115) så både produktion og test
kan importere den uden at gå gennem jarvis_brain. Tre grene, tre krav: en
agent-kørsel, en verificeret ekstern principal, og Jarvis selv uden fremmed
kontekst.
"""
from __future__ import annotations

import core.eventbus.context as eventbus_context
import core.services.child_authority as child_authority
from core.services.child_authority import AgentIdentity, agent_identity_scope
from core.services.jarvis_brain_identity import derive_created_by
from core.eventbus.context import with_actor_context


def test_agent_koersel_markeres_med_agent_id():
    with agent_identity_scope(AgentIdentity(agent_id="agent-abc")):
        assert derive_created_by() == "agent:agent-abc"


def test_ekstern_principal_markeres_med_kind_og_id():
    with with_actor_context({"principal_id": "nexus-1", "kind": "events"}):
        assert derive_created_by() == "events:nexus-1"


def test_uden_fremmed_kontekst_er_kalderen_jarvis_selv():
    assert derive_created_by() == "visible_jarvis"


def test_principal_uden_kind_faar_external_som_default():
    with with_actor_context({"principal_id": "x-9"}):
        assert derive_created_by() == "external:x-9"


def test_opslaget_kaster_aldrig_naar_konteksten_er_oedelagt(monkeypatch):
    import core.services.jarvis_brain_identity as mod

    class Brak:
        def __bool__(self):
            raise RuntimeError("kontekst oedelagt")

    monkeypatch.setattr(mod, "get_actor", lambda: Brak(), raising=False)
    assert derive_created_by() == "visible_jarvis"
