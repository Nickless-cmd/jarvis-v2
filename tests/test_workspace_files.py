"""Tests for prompt_sections.workspace_files.

Dækker især den 2026-06-09-tilføjede stub-fallback til shared/.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace


def test_workspace_file_section_reads_rich_workspace(tmp_path) -> None:
    """Hvis workspace-versionen er rig, brug den direkte."""
    from core.services.prompt_sections.workspace_files import _workspace_file_section

    workspace = tmp_path / "ws"
    workspace.mkdir()
    rich_file = workspace / "SOUL.md"
    rich_file.write_text(
        "Line one of soul content that is meaningful.\n"
        "Line two with more substance.\n"
        "Line three.\n" + ("padding text " * 60),  # >500 bytes
        encoding="utf-8",
    )
    section = _workspace_file_section(
        rich_file, label="SOUL.md", max_lines=2, max_chars=200
    )
    assert section is not None
    assert "Line one of soul content" in section


def test_stub_workspace_falls_back_to_shared(tmp_path, monkeypatch) -> None:
    """2026-06-09 fix: stub workspace (<500 bytes) → læs fra shared."""
    from core.services.prompt_sections import workspace_files

    fake_home = tmp_path / "home"
    shared = fake_home / ".jarvis-v2" / "shared"
    shared.mkdir(parents=True)
    workspaces = fake_home / ".jarvis-v2" / "workspaces" / "bjorn"
    workspaces.mkdir(parents=True)

    # Stub i workspace, rig version i shared
    (workspaces / "SOUL.md").write_text("# stub only\n", encoding="utf-8")
    (shared / "SOUL.md").write_text(
        "Rich soul content line one.\n"
        "Rich soul content line two.\n" + ("padding " * 100),
        encoding="utf-8",
    )

    monkeypatch.setenv("HOME", str(fake_home))
    # OGSAA `JARVIS_HOME`: `workspace_paths._jarvis_home()` laeser den env
    # foerst, og conftest-vaernet `_guard_prod_shared_dir` saetter den for
    # hver test. Uden denne linje pegede testens egen `HOME` paa sin fake
    # home mens `shared_dir()` stadig laa i vaernets tmp-mappe — to
    # forskellige svar paa «hvor er hjemmet».
    monkeypatch.setenv("JARVIS_HOME", str(fake_home / ".jarvis-v2"))
    monkeypatch.setattr("core.identity.users.get_owner", lambda: SimpleNamespace(workspace="bjorn"))

    section = workspace_files._workspace_file_section(
        workspaces / "SOUL.md",
        label="SOUL.md",
        max_lines=3,
        max_chars=200,
    )
    assert section is not None
    assert "Rich soul content" in section


def test_no_fallback_when_workspace_is_rich(tmp_path, monkeypatch) -> None:
    """Hvis workspace er rig, fall-back inaktiv selv hvis shared findes."""
    from core.services.prompt_sections import workspace_files

    fake_home = tmp_path / "home"
    shared = fake_home / ".jarvis-v2" / "shared"
    shared.mkdir(parents=True)
    workspaces = fake_home / ".jarvis-v2" / "workspaces" / "bjorn"
    workspaces.mkdir(parents=True)

    workspace_content = "Workspace-specific identity line.\n" + ("text " * 200)
    (workspaces / "IDENTITY.md").write_text(workspace_content, encoding="utf-8")
    (shared / "IDENTITY.md").write_text("Shared version line.\n" + ("text " * 200), encoding="utf-8")

    monkeypatch.setenv("HOME", str(fake_home))
    # OGSAA `JARVIS_HOME`: `workspace_paths._jarvis_home()` laeser den env
    # foerst, og conftest-vaernet `_guard_prod_shared_dir` saetter den for
    # hver test. Uden denne linje pegede testens egen `HOME` paa sin fake
    # home mens `shared_dir()` stadig laa i vaernets tmp-mappe — to
    # forskellige svar paa «hvor er hjemmet».
    monkeypatch.setenv("JARVIS_HOME", str(fake_home / ".jarvis-v2"))

    section = workspace_files._workspace_file_section(
        workspaces / "IDENTITY.md",
        label="IDENTITY.md",
        max_lines=3,
        max_chars=200,
    )
    assert section is not None
    assert "Workspace-specific" in section
    assert "Shared version" not in section


def test_no_fallback_for_non_identity_file(tmp_path, monkeypatch) -> None:
    """Random.md er ikke i fallback-listen — stub-test gælder ikke."""
    from core.services.prompt_sections import workspace_files

    fake_home = tmp_path / "home"
    shared = fake_home / ".jarvis-v2" / "shared"
    shared.mkdir(parents=True)
    workspace = fake_home / ".jarvis-v2" / "workspaces" / "bjorn"
    workspace.mkdir(parents=True)

    # Stub workspace + rich shared, men file ikke i fallback-list
    (workspace / "RANDOM.md").write_text("# stub\n", encoding="utf-8")
    (shared / "RANDOM.md").write_text("Rich shared random content here.\n" * 20, encoding="utf-8")

    monkeypatch.setenv("HOME", str(fake_home))
    # OGSAA `JARVIS_HOME`: `workspace_paths._jarvis_home()` laeser den env
    # foerst, og conftest-vaernet `_guard_prod_shared_dir` saetter den for
    # hver test. Uden denne linje pegede testens egen `HOME` paa sin fake
    # home mens `shared_dir()` stadig laa i vaernets tmp-mappe — to
    # forskellige svar paa «hvor er hjemmet».
    monkeypatch.setenv("JARVIS_HOME", str(fake_home / ".jarvis-v2"))

    section = workspace_files._workspace_file_section(
        workspace / "RANDOM.md",
        label="RANDOM.md",
        max_lines=3,
        max_chars=200,
    )
    # Stub har "# stub" som er comment → no lines → None
    assert section is None


def test_resolve_with_shared_fallback_handles_missing_workspace(tmp_path, monkeypatch) -> None:
    """Ejer-workspace mangler men shared har filen → fallback aktiveres."""
    from core.services.prompt_sections.workspace_files import _resolve_with_shared_fallback

    fake_home = tmp_path / "home"
    shared = fake_home / ".jarvis-v2" / "shared"
    shared.mkdir(parents=True)
    (shared / "MEMORY.md").write_text("a" * 1000, encoding="utf-8")
    monkeypatch.setenv("HOME", str(fake_home))
    # OGSAA `JARVIS_HOME`: `workspace_paths._jarvis_home()` laeser den env
    # foerst, og conftest-vaernet `_guard_prod_shared_dir` saetter den for
    # hver test. Uden denne linje pegede testens egen `HOME` paa sin fake
    # home mens `shared_dir()` stadig laa i vaernets tmp-mappe — to
    # forskellige svar paa «hvor er hjemmet».
    monkeypatch.setenv("JARVIS_HOME", str(fake_home / ".jarvis-v2"))

    monkeypatch.setattr("core.identity.users.get_owner", lambda: SimpleNamespace(workspace="bjorn"))
    fake_workspace_path = tmp_path / "bjorn" / "MEMORY.md"
    resolved = _resolve_with_shared_fallback(fake_workspace_path)
    assert resolved == shared / "MEMORY.md"


def test_member_stub_never_reads_owner_shared_user_or_memory(tmp_path, monkeypatch) -> None:
    """Michelles korte filer må ikke erstattes af ejerens shared-profil."""
    from core.services.prompt_sections import workspace_files as wf

    home = tmp_path / ".jarvis-v2"
    shared = home / "shared"
    member = home / "workspaces" / "michelle"
    shared.mkdir(parents=True)
    member.mkdir(parents=True)
    monkeypatch.setenv("JARVIS_HOME", str(home))
    monkeypatch.setattr("core.identity.users.get_owner", lambda: SimpleNamespace(workspace="bjorn"))
    for name in ("USER.md", "MEMORY.md", "SOUL.md"):
        (shared / name).write_text("Ejerens private oplysninger\n" * 30, encoding="utf-8")
        own = member / name
        own.write_text("Michelles egen korte profil\n", encoding="utf-8")
        assert wf._resolve_with_shared_fallback(own) == own
        section = wf._workspace_file_section(own, label=name, max_lines=5, max_chars=200)
        assert section is not None
        assert "Michelles egen" in section
        assert "Ejerens private" not in section


def test_resolve_with_shared_fallback_preserves_when_shared_missing(tmp_path, monkeypatch) -> None:
    """Hvis shared mangler, returnér original sti (ingen exception)."""
    from core.services.prompt_sections.workspace_files import _resolve_with_shared_fallback

    fake_home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(fake_home))
    # OGSAA `JARVIS_HOME`: `workspace_paths._jarvis_home()` laeser den env
    # foerst, og conftest-vaernet `_guard_prod_shared_dir` saetter den for
    # hver test. Uden denne linje pegede testens egen `HOME` paa sin fake
    # home mens `shared_dir()` stadig laa i vaernets tmp-mappe — to
    # forskellige svar paa «hvor er hjemmet».
    monkeypatch.setenv("JARVIS_HOME", str(fake_home / ".jarvis-v2"))

    workspace_path = tmp_path / "ws" / "SOUL.md"
    resolved = _resolve_with_shared_fallback(workspace_path)
    assert resolved == workspace_path


def test_workspace_file_section_decrypts_member_enc(isolated_runtime, tmp_path, monkeypatch) -> None:
    """Encryption-aware: en member-fil gemt som .enc læses + dekrypteres
    transparent af _workspace_file_section (uafhængigt af ENCRYPT_ON_WRITE)."""
    from core.identity.users import add_user
    from core.services import workspace_crypto
    from core.services.prompt_sections.workspace_files import _workspace_file_section

    # Isolér users.json + headless KEK/DEK
    monkeypatch.setattr("core.runtime.config.CONFIG_DIR", tmp_path)
    monkeypatch.setattr("core.runtime.config.SETTINGS_FILE", tmp_path / "runtime.json")
    import core.services.keyring_store as ks
    monkeypatch.setattr(ks, "_keyring", lambda: None)
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path))
    add_user(discord_id="d-mikkel", name="Mikkel", role="member", workspace="mikkel")

    mem = tmp_path / "workspaces" / "mikkel" / "MEMORY.md"
    mem.parent.mkdir(parents=True, exist_ok=True)
    # Skriv krypteret (flag on) → producerer .enc, fjerner plaintext
    monkeypatch.setenv("JARVISX_ENCRYPT_WORKSPACES", "1")
    written = workspace_crypto.write_text_for_path(
        mem, "Mikkels hemmelige hukommelse som er rig nok til at undgå stub.\n" + ("x " * 300)
    )
    assert written.endswith(".enc") and not mem.exists()

    section = _workspace_file_section(mem, label="MEMORY.md", max_lines=2, max_chars=200)
    assert section is not None
    assert "Mikkels hemmelige hukommelse" in section


# ── 2026-09-04 (memory repair, R7): "## Kerne" wins for identity files ──


def test_core_section_is_rendered_instead_of_file_head(tmp_path, monkeypatch):
    from core.services.prompt_sections import workspace_files as wf

    p = tmp_path / "USER.md"
    p.write_text(
        "# USER\n- historik linje 1\n- historik linje 2\n\n## Kerne\n- Bjørn bor i Svendborg\n- Svar på dansk\n\n"
        "## Historik\n- gammel note\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(wf, "_resolve_with_shared_fallback", lambda path: path)
    monkeypatch.setattr("core.services.workspace_crypto.read_text_for_path", lambda path: path.read_text(encoding="utf-8"))
    section = wf._workspace_file_section(p, label="USER.md", max_lines=10, max_chars=200)
    assert section is not None
    assert "Svendborg" in section and "Svar på dansk" in section
    assert "historik linje 1" not in section and "gammel note" not in section


def test_without_core_section_head_is_used(tmp_path, monkeypatch):
    from core.services.prompt_sections import workspace_files as wf

    p = tmp_path / "USER.md"
    p.write_text("# USER\n- første\n- anden\n", encoding="utf-8")
    monkeypatch.setattr(wf, "_resolve_with_shared_fallback", lambda path: path)
    monkeypatch.setattr("core.services.workspace_crypto.read_text_for_path", lambda path: path.read_text(encoding="utf-8"))
    section = wf._workspace_file_section(p, label="USER.md", max_lines=10, max_chars=200)
    assert "første" in section and "anden" in section


def test_core_section_counts_rules_not_fragments(tmp_path, monkeypatch):
    """side-4a59f04cb5: kodehegn og indrykkede haler åd linjeloftet, så de sidste
    bærende Kerne-regler blev klippet."""
    from core.services.prompt_sections import workspace_files as wf
    monkeypatch.setattr(wf, "_resolve_with_shared_fallback", lambda p: p)
    body = ["- regel 1", "  ⚠️ hale til 1", "  ```", "  Actor: x", "  ```"]
    body += [f"- regel {i}" for i in range(2, 6)]
    p = tmp_path / "USER.md"
    p.write_text("# U\n\n## Kerne\n\n" + "\n".join(body) + "\n\n## Andet\n- ude\n", encoding="utf-8")
    section = wf._workspace_file_section(p, label="USER.md", max_lines=5, max_chars=200)
    assert section is not None
    for i in range(1, 6):
        assert f"regel {i}" in section
    assert "hale til 1 ``` Actor: x ```" in section
    assert "ude" not in section


def test_core_tail_too_long_to_merge_stays_separate(tmp_path, monkeypatch):
    from core.services.prompt_sections import workspace_files as wf
    monkeypatch.setattr(wf, "_resolve_with_shared_fallback", lambda p: p)
    p = tmp_path / "USER.md"
    p.write_text("## Kerne\n- kort\n  " + "y" * 60 + "\n", encoding="utf-8")
    section = wf._workspace_file_section(p, label="U", max_lines=5, max_chars=40)
    assert section.count("\n- ") == 1 + 1  # 'kort' + haleliniens egen (klippede) linje
