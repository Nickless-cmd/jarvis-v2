from core.services import inbox_operational_rules as rules


def test_next_action_is_not_a_terminal_receipt(monkeypatch):
    from core.services import permission_engine
    monkeypatch.setattr(permission_engine, "allowed_tools", lambda **kw: {"inbox", "inbox_ack", "inbox_done"})
    for mode in ("chat", "code"):
        instructions = rules.operational_rules(role="owner", scope=mode)
        assert "inbox_ack(id, action)" in instructions and "kildebevis" in instructions
