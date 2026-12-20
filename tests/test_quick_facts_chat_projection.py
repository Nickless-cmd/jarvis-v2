"""Chat-projektionen skal skjule QUICK_FACTS-sektioner der kun er code-mekanik.

Maalt 20/12-2026: `## Værktøjskanaler — hvad er hvad` (922 tegn) stod i
chat-prompten med en tabel over bash, bash_session, operator_bash og edit_file
— værktøjer chat-kataloget (117 værktøjer) slet ikke indeholder.
"""
from core.services import prompt_quick_facts as qf

SOURCE = (
    "# Fakta\n"
    "Host: example.internal\n"
    "\n"
    "## Værktøjskanaler — hvad er hvad\n"
    "| Kanal | Maskine | Gate |\n"
    "|---|---|---|\n"
    "| `bash` | min container | approval-kort ved mutation |\n"
    "| `operator_bash` | CheifOne | approval-kort hver gang |\n"
    "\n"
    "## Værktøjer — hvor de bor\n"
    "- **Decisions:** `core/services/behavioral_decisions.py` (IKKE db-laget).\n"
    "- **Agent-modelvalg (`Task(model=…)`):** bart CLI-navn virker — `sonnet` udleder `claude-cli`.\n"
    "\n"
    "## Se også\n"
    "- **PLAYBOOKS.md** — opskrifter og fælder\n"
)


def _write(tmp_path, monkeypatch, source=SOURCE):
    (tmp_path / "QUICK_FACTS.md").write_text(source, encoding="utf-8")
    monkeypatch.setattr("core.services.secret_redaction.read_for_prompt", lambda _p: source)


def test_chat_projection_drops_code_only_section_and_keeps_the_rest(tmp_path, monkeypatch):
    _write(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "core.services.prompt_chat_slim.use_slim_block", lambda _n, *, mode: mode == "chat",
    )
    legacy = qf.quick_facts_section(workspace_dir=tmp_path)
    chat = qf.quick_facts_section(workspace_dir=tmp_path, mode="chat")
    code = qf.quick_facts_section(workspace_dir=tmp_path, mode="code")

    assert "Værktøjskanaler" in legacy
    assert "Værktøjskanaler" in code
    assert "Værktøjskanaler" not in chat
    assert "operator_bash" not in chat
    assert "Host: example.internal" in chat
    assert "PLAYBOOKS.md" in chat
    assert len(chat) < len(legacy)
    # Kilden er urørt — kun projektionen skjuler sektionen.
    assert (tmp_path / "QUICK_FACTS.md").read_text(encoding="utf-8") == SOURCE


def test_disabled_switch_restores_legacy_bytes(tmp_path, monkeypatch):
    _write(tmp_path, monkeypatch)
    monkeypatch.setattr("core.services.prompt_chat_slim.use_slim_block", lambda _n, *, mode: False)
    legacy = qf.quick_facts_section(workspace_dir=tmp_path)
    assert qf.quick_facts_section(workspace_dir=tmp_path, mode="chat") == legacy


def test_drop_is_identity_when_section_is_absent():
    renamed = SOURCE.replace(
        "## Værktøjskanaler — hvad er hvad", "## Andre kanaler",
    ).replace("## Værktøjer — hvor de bor", "## Andre værktøjer")
    assert qf.drop_code_only_sections_for_chat(renamed) == renamed
