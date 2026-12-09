from core.services import prompt_quick_facts as qf


def test_projection_removes_only_long_dated_evidence_narrative():
    source = (
        "# Access\nHost: example.internal\n"
        "# Evidence\n"
        "2026-12-08 målt i en gennemgang: " + "jeg bemærkede " + "detalje " * 30 + "\n"
        "2026-12-08 måling: API-porten er 443\n"
        "Kort faktum: behold mig\n"
    )
    projected = qf.compact_quick_facts_evidence(source)
    assert "Host: example.internal" in projected
    assert "Kort faktum: behold mig" in projected
    assert "API-porten er 443" in projected
    assert "jeg bemærkede" not in projected
    assert "# Access" in projected and "# Evidence" in projected


def test_non_chat_and_disabled_block_preserve_legacy_bytes(tmp_path, monkeypatch):
    source = "# Evidence\n2026-12-08 målt i en gennemgang: " + "jeg bemærkede " + "detalje " * 30
    (tmp_path / "QUICK_FACTS.md").write_text(source, encoding="utf-8")
    monkeypatch.setattr("core.services.secret_redaction.read_for_prompt", lambda _path: source)
    legacy = qf.quick_facts_section(workspace_dir=tmp_path)
    monkeypatch.setattr("core.services.prompt_chat_slim.use_slim_block", lambda _name, *, mode: False)
    assert qf.quick_facts_section(workspace_dir=tmp_path, mode="chat") == legacy
    assert qf.quick_facts_section(workspace_dir=tmp_path, mode="heartbeat") == legacy


def test_chat_projection_only_when_switch_is_enabled(tmp_path, monkeypatch):
    source = "# Evidence\n2026-12-08 målt i en gennemgang: " + "jeg bemærkede " + "detalje " * 30
    (tmp_path / "QUICK_FACTS.md").write_text(source, encoding="utf-8")
    monkeypatch.setattr("core.services.secret_redaction.read_for_prompt", lambda _path: source)
    monkeypatch.setattr("core.services.prompt_chat_slim.use_slim_block", lambda _name, *, mode: mode == "chat")
    legacy = qf.quick_facts_section(workspace_dir=tmp_path)
    projected = qf.quick_facts_section(workspace_dir=tmp_path, mode="chat")
    assert legacy is not None and projected is not None
    assert len(projected) < len(legacy)
    assert "2026-12-08" in projected
