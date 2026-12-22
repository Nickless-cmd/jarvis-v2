"""Tests for core.tools.tool_scoping — rolle/scope allowlist-logik."""
from __future__ import annotations

from core.tools.tool_scoping import (
    allowed_tool_names,
    filter_tool_definitions,
    tool_scope,
    current_tool_scope,
    CHAT_MODE_TOOLS_BASE,
    CHAT_MODE_OWNER_EXTRA,
    CODE_MODE_TOOLS_BASE,
    COMPUTER_USE_TOOLS,
    OWNER_ONLY_TOOLS,
)

# Et repræsentativt udsnit af tool-navne på tværs af kategorier.
ALL = [
    "web_search", "analyze_image", "remember_this", "read_mood",
    "search_jarvis_brain", "read_file", "search", "find_files",
    "bash", "write_file", "operator_bash", "dispatch_to_claude_code",
    "schedule_recurring", "get_weather",
]


class TestChatScope:

    def test_authenticated_chat_users_can_change_their_own_chat_flow(self):
        names = ["set_chat_flow_preference"]
        assert allowed_tool_names(role="owner", scope="chat", all_names=names) == set(names)
        assert allowed_tool_names(role="member", scope="chat", all_names=names) == set(names)
        assert allowed_tool_names(role="partner", scope="chat", all_names=names) == set(names)
        assert allowed_tool_names(role="guest", scope="chat", all_names=names) == set()

    def test_owner_can_account_for_side_tasks_in_chat_and_code(self):
        names = ["flag_side_task", "activate_side_task", "dismiss_side_task", "list_side_tasks"]
        # Code: hele opgavebogen inkl. eksekvering (uændret).
        code = allowed_tool_names(role="owner", scope="code", all_names=names)
        assert set(names) <= code
        assert not allowed_tool_names(role="member", scope="code", all_names=names)
        # Chat Mode B+: bogføring (flag/dismiss/list) bliver, side-opgave-EKSEKVERING
        # (`activate_side_task`) er væk.
        chat = allowed_tool_names(role="owner", scope="chat", all_names=names)
        assert {"flag_side_task", "dismiss_side_task", "list_side_tasks"} <= chat
        assert "activate_side_task" not in chat
        assert not allowed_tool_names(role="member", scope="chat", all_names=names)

    def test_owner_can_take_a_position_in_code_mode(self):
        """`suggest_next_task` og `pause_and_ask` skal kunne kaldes i CODE mode.

        Målt 16/11-2026: begge var registreret i `composer_suggest_tools` og
        stod i INGEN scope-liste — hverken chat eller code. Samme fejlform som
        `git_status` (27/10-2026): kataloget peger på dem, porten giver dem
        ikke, så de findes reelt ikke for modellen.

        Konsekvensen ramte præcis den adfærd Bjørn beder om: når turen
        efterlader et næste skridt, skal det stå som et forslag — ikke som
        prosa. Uden værktøjet i scopet kan reglen stå nok så mange gange i
        prompten uden at kunne efterleves.

        Testen måler CODE mode alene, fordi det er dér en opgave efterlader et
        konkret næste træk. Medlemmer må ikke få dem: de er stillingtagen til
        ejerens arbejde, ikke et medlems.
        """
        names = ["suggest_next_task", "pause_and_ask"]
        allow = allowed_tool_names(role="owner", scope="code", all_names=names)
        assert set(names) <= allow, f"mangler i code-scope: {set(names) - allow}"
        assert not allowed_tool_names(role="member", scope="code", all_names=names)

    def test_owner_chat_gets_base_plus_file_reads(self):
        allow = allowed_tool_names(role="owner", scope="chat", all_names=ALL)
        assert "web_search" in allow
        assert "remember_this" in allow
        assert "read_file" in allow and "search" in allow and "find_files" in allow
        # owner beholder owner-only der er i allowlisten
        assert "search_jarvis_brain" in allow

    def test_member_chat_no_file_reads_no_owner_only(self):
        # Member chat = permission_engine(member, chat) ∩ navne (matrixen).
        allow = allowed_tool_names(role="member", scope="chat", all_names=ALL)
        assert "web_search" in allow
        assert "remember_this" in allow       # hukommelse-write tilladt (eget WS)
        assert "read_file" not in allow        # ingen fil-læsning for member
        assert "search" not in allow
        assert "search_jarvis_brain" not in allow  # native/brain er owner-only

    def test_chat_blocks_actions_for_all(self):
        for role in ("owner", "member", ""):
            allow = allowed_tool_names(role=role, scope="chat", all_names=ALL)
            assert "bash" not in allow
            assert "write_file" not in allow
            assert "operator_bash" not in allow
            assert "dispatch_to_claude_code" not in allow
            # Revision 3: personlig planlægning er en owner-kapabilitet i BEGGE
            # brugermodes (chat og code). Ikke-owner må stadig ikke booke.
            if role == "owner":
                assert "schedule_recurring" in allow
            else:
                assert "schedule_recurring" not in allow

    def test_empty_role_treated_as_owner_in_chat(self):
        allow = allowed_tool_names(role="", scope="chat", all_names=ALL)
        assert "read_file" in allow  # unbound legacy → owner-agtig


class TestNonChatScope:

    def test_owner_unrestricted(self):
        allow = allowed_tool_names(role="owner", scope="", all_names=ALL)
        from core.tools.tool_scoping import RETIRED_AGENT_CREATION_TOOLS
        assert allow == set(ALL) - RETIRED_AGENT_CREATION_TOOLS

    def test_member_unbounded_is_fail_closed_cowork(self):
        # KONSOLIDERET (Fase 4.1): member uden scope → fail-closed til cowork-sættet
        # (permission_engine), IKKE længere "alt minus owner-only". Cowork-sættet
        # er plans/todos/proposals/kanal — ingen af test-listens web/fil/handle-tools.
        allow = allowed_tool_names(role="member", scope="", all_names=ALL)
        assert "bash" not in allow
        assert "write_file" not in allow
        assert "search_jarvis_brain" not in allow
        assert "web_search" not in allow   # web er chat/code, ikke cowork
        assert "read_file" not in allow

    def test_member_cowork_gets_cowork_set(self):
        from core.services.permission_engine import allowed_tools as _perm
        cowork = set(_perm(role="member", mode="cowork"))
        names = list(cowork) + ["bash", "web_search"]
        allow = allowed_tool_names(role="member", scope="cowork", all_names=names)
        assert allow == cowork  # præcis permission_engine-sættet, intet andet

    def test_guest_gets_nothing(self):
        allow = allowed_tool_names(role="guest", scope="chat", all_names=ALL)
        assert allow == set()


class TestFilterDefinitions:

    def test_filters_definitions_by_name(self):
        defs = [
            {"function": {"name": "web_search"}},
            {"function": {"name": "bash"}},
            {"function": {"name": "read_file"}},
        ]
        out = filter_tool_definitions(defs, role="member", scope="chat")
        names = {d["function"]["name"] for d in out}
        assert names == {"web_search"}  # bash owner-only, read_file owner-extra


class TestScopeContextVar:

    def test_context_manager_sets_and_resets(self):
        assert current_tool_scope() == ""
        with tool_scope("chat"):
            assert current_tool_scope() == "chat"
        assert current_tool_scope() == ""


class TestAllowlistSanity:

    def test_central_query_is_owner_only_in_chat_and_code_scopes(self):
        names = ["central_query"]

        assert "central_query" in CHAT_MODE_TOOLS_BASE
        assert "central_query" in CODE_MODE_TOOLS_BASE
        assert "central_query" not in CHAT_MODE_OWNER_EXTRA
        for scope in ("chat", "code"):
            assert allowed_tool_names(
                role="owner", scope=scope, all_names=names,
            ) == {"central_query"}
            assert "central_query" not in allowed_tool_names(
                role="member", scope=scope, all_names=names,
            )

    def test_base_and_owner_extra_disjoint(self):
        assert not (CHAT_MODE_TOOLS_BASE & CHAT_MODE_OWNER_EXTRA)

    def test_owner_extra_are_read_only_files(self):
        assert CHAT_MODE_OWNER_EXTRA == {"read_file", "search", "find_files"}

    def test_no_action_tools_in_base(self):
        for t in ("bash", "write_file", "edit_file", "operator_bash", "schedule_recurring"):
            assert t not in CHAT_MODE_TOOLS_BASE


class TestCodeScope:
    CODE_ALL = [
        "read_file", "write_file", "edit_file", "search", "find_files", "bash",
        "operator_read_file", "operator_write_file", "operator_bash",
        "operator_glob", "operator_grep", "operator_list_dir",
        "dispatch_to_claude_code", "web_search", "godnat_unrelated",
    ]

    def test_owner_code_gets_container_workstation_and_task(self):
        allow = allowed_tool_names(role="owner", scope="code", all_names=self.CODE_ALL)
        assert {"read_file", "write_file", "edit_file", "bash", "search", "find_files"} <= allow
        assert {"operator_read_file", "operator_write_file", "operator_bash"} <= allow
        assert "dispatch_to_claude_code" not in allow

    def test_member_code_operator_plus_scoped_files_no_server_shell(self):
        # KONSOLIDERET (Fase 4.1, matrixen): member code = operator_* (egen maskine)
        # + scoped server-filer (read/write/edit/find, path-jailes i Fase 4-dispatch)
        # + web. IKKE server-bash, IKKE dispatch (owner-only).
        allow = allowed_tool_names(role="member", scope="code", all_names=self.CODE_ALL)
        assert {"operator_read_file", "operator_write_file", "operator_bash",
                "operator_glob", "operator_grep", "operator_list_dir"} <= allow
        assert {"read_file", "write_file", "edit_file", "find_files"} <= allow  # scoped 🔒
        assert "bash" not in allow                  # server-shell = owner-only
        assert "dispatch_to_claude_code" not in allow
        assert "search" not in allow                # ikke i member-code-sættet

    def test_code_excludes_unrelated(self):
        for role in ("owner", "member"):
            allow = allowed_tool_names(role=role, scope="code", all_names=self.CODE_ALL)
            assert "godnat_unrelated" not in allow


def test_is_local_execution_tool() -> None:
    from core.tools.tool_scoping import is_local_execution_tool
    assert is_local_execution_tool("operator_bash") is True
    assert is_local_execution_tool("operator_read_file") is True
    assert is_local_execution_tool("dispatch_to_claude_code") is False
    assert is_local_execution_tool("web_search") is False
    assert is_local_execution_tool("") is False


# ── Spor A: is_tool_allowed (serverside håndhævelses-prædikat) ───────────────
def test_is_tool_allowed_owner_gets_everything():
    from core.tools.tool_scoping import is_tool_allowed
    assert is_tool_allowed(role="owner", scope="chat", name="bash")
    assert is_tool_allowed(role="owner", scope="code", name="operator_bash")


def test_is_tool_allowed_unbound_is_trusted_internal():
    # role="" = daemon/system/unbound → må alt (interne kald låses ikke ude).
    from core.tools.tool_scoping import is_tool_allowed
    assert is_tool_allowed(role="", scope="", name="bash")


def test_is_tool_allowed_member_chat_curated():
    from core.tools.tool_scoping import is_tool_allowed
    assert is_tool_allowed(role="member", scope="chat", name="web_search")
    assert not is_tool_allowed(role="member", scope="chat", name="bash")


def test_is_tool_allowed_guest_denied_all():
    from core.tools.tool_scoping import is_tool_allowed
    assert not is_tool_allowed(role="guest", scope="chat", name="web_search")
    assert not is_tool_allowed(role="guest", scope="code", name="operator_bash")


def test_member_code_scope_allows_operator_but_empty_scope_denies():
    """Regression (live 2026-06-21): Mikkel (member) i code mode fik
    operator_bash tilbudt men afvist med tool_not_permitted, fordi
    tool-scope-ContextVar'en var '' ved execute_tool's rolle-gate (mens
    rollen propagerede). Gaten SKAL tillade member+code men afvise member+''.
    Fixet (visible_runs: gen-assertér scope før copy_context) sikrer at
    scope='code' faktisk når gaten."""
    from core.tools.tool_scoping import is_tool_allowed
    assert is_tool_allowed(role="member", scope="code", name="operator_bash")
    # '' (mistet scope) MÅ afvise — ellers ville code-tools lække til chat:
    assert not is_tool_allowed(role="member", scope="", name="operator_bash")
    assert not is_tool_allowed(role="member", scope="chat", name="operator_bash")


def test_computer_use_policy_failopen_is_logged(caplog):
    """Auth-cluster trace (2026-06-22): hvis computer-use-policy kaster, må
    operator-tools IKKE filtreres (fail-open backstop) — men det skal nu LOGGES,
    ikke ske stille."""
    import logging
    from unittest.mock import patch
    from core.tools import tool_scoping as ts
    with patch("core.services.computer_use_policy.computer_use_enabled",
               side_effect=RuntimeError("boom")):
        with caplog.at_level(logging.WARNING):
            out = ts._apply_computer_use_policy({"operator_bash", "web_search"})
    assert out == {"operator_bash", "web_search"}  # fail-open: uændret sæt
    assert any("computer-use-policy fejlede" in r.message for r in caplog.records)


class TestOwnerMobileBridgeGate:
    """Bjørn 2026-07-01: owner får operator/bro-tools i chat KUN når en desk-bro er paret."""

    def test_owner_chat_no_bridge_no_operator(self, monkeypatch):
        import core.tools.tool_scoping as ts
        monkeypatch.setattr(ts, "_owner_has_live_bridge", lambda: False)
        allow = allowed_tool_names(role="owner", scope="chat", all_names=ALL)
        assert "operator_bash" not in allow

    def test_owner_chat_with_bridge_no_longer_gets_operator(self, monkeypatch):
        """Chat Mode B+ (4/12-2026): en parret bro giver IKKE længere shell i Chat.

        Ejerens egen kontrolkanal og Code Mode er uafhængige af denne gren
        (se test_owner_code_with_bridge_keeps_operator nedenfor)."""
        import core.tools.tool_scoping as ts
        monkeypatch.setattr(ts, "_owner_has_live_bridge", lambda: True)
        allow = allowed_tool_names(role="owner", scope="chat", all_names=ALL)
        assert not [n for n in allow if n.startswith("operator_")]
        assert "web_search" in allow              # normale chat-tools uændret

    def test_owner_code_with_bridge_keeps_operator(self, monkeypatch):
        import core.tools.tool_scoping as ts
        monkeypatch.setattr(ts, "_owner_has_live_bridge", lambda: True)
        allow = allowed_tool_names(role="owner", scope="code", all_names=ALL)
        assert "operator_bash" in allow

    def test_member_chat_with_bridge_still_no_operator(self, monkeypatch):
        import core.tools.tool_scoping as ts
        monkeypatch.setattr(ts, "_owner_has_live_bridge", lambda: True)
        allow = allowed_tool_names(role="member", scope="chat", all_names=ALL)
        assert "operator_bash" not in allow       # gaten er KUN for owner


class TestLocalExecOnlyTools:
    """`task`/explore-subagent har ingen server-executor → må KUN annonceres i et
    local_tool_exec-run (jarvis-code Path B). Ellers kunne modellen kalde et værktøj
    serveren ikke kan udføre. Regression-guard for Path B tool-advertisement."""

    ALL_T = ALL + ["task"]

    def _has_task(self, role, scope, local):
        import core.tools.tool_scoping as ts
        tok = ts.set_local_exec(local)
        try:
            return "task" in allowed_tool_names(role=role, scope=scope, all_names=self.ALL_T)
        finally:
            ts._local_exec_var.reset(tok)

    def test_owner_code_local_exec_does_not_get_legacy_lowercase_task(self):
        assert self._has_task("owner", "code", True) is False

    def test_owner_code_without_local_exec_no_task(self):
        # desk/container code-mode: ingen klient at forwarde til → task skjult
        assert self._has_task("owner", "code", False) is False

    def test_owner_chat_never_gets_task(self):
        assert self._has_task("owner", "chat", True) is False

    def test_owner_cowork_without_local_exec_no_task(self):
        # autonom/cowork catch-all (result = names) må ikke lække task
        assert self._has_task("owner", "", False) is False

    def test_member_code_local_exec_no_task(self):
        # subagent-dispatch er owner-only
        assert self._has_task("member", "code", True) is False

    def test_legacy_lowercase_task_is_not_local_execution_tool(self):
        from core.tools.tool_scoping import is_local_execution_tool
        assert is_local_execution_tool("task") is False


# ── Scope-listen er den ægte port, 06-09-2026 ───────────────────────────────
# Et værktøj kan være bygget, testet, registreret i handler-tabellen OG
# annonceret i det fulde sæt — og stadig være usynligt for modellen, fordi
# code-scope kun annoncerer ~25. Fanget live: Jarvis blev bedt om at bruge
# `explore`, og lavede i stedet 18 bash-kald, fordi værktøjet ikke var i hans
# liste. Registrering er ikke tilgængelighed.

class TestNyeVaerktoejerErSynlige:
    def _navne(self, scope):
        from core.tools.simple_tools import get_tool_definitions
        from core.tools.tool_scoping import current_tool_scope, set_tool_scope
        from core.identity.workspace_context import set_context, reset_context
        foer = current_tool_scope()
        # Uden en bundet rolle er get_tool_definitions fail-closed til 'guest'
        # (tomt sæt) — conftest binder kun workspace, ikke rolle. Testen måler
        # owner-kataloget, så den binder rollen selv.
        token = set_context(workspace_name="bjorn", role="owner")
        try:
            set_tool_scope(scope)
            return {t["function"]["name"] for t in get_tool_definitions()
                    if isinstance(t, dict) and t.get("function")}
        finally:
            set_tool_scope(foer or "")
            reset_context(token)

    def test_task_er_den_eneste_agentoprettelse_i_begge_modes(self, isolated_runtime):
        from core.services.agent_contract_service import set_capability
        set_capability(True, role="owner")
        gamle = {"scout_agent", "spawn_agent_task", "dispatch_code_mode_task",
                 "dispatch_to_claude_code", "task"}
        for scope in ("code", "chat"):
            navne = self._navne(scope)
            assert not (gamle & navne)
            # Chat Mode B+: Task (arbejdsdispatch) kun i Code.
            assert ("Task" in navne) is (scope == "code")

    def test_de_nye_operator_vaerktoejer_er_i_code_mode(self):
        navne = self._navne("code")
        for t in ("operator_multi_edit", "operator_run_in_background",
                  "operator_bash_output", "operator_kill_shell"):
            assert t in navne, f"{t} er usynlig i code mode"

    def test_de_gamle_operator_vaerktoejer_er_der_stadig(self):
        """Tilføjelsen må ikke skubbe noget ud."""
        navne = self._navne("code")
        for t in ("operator_bash", "operator_read_file", "operator_edit_file",
                  "operator_glob", "operator_grep"):
            assert t in navne


def test_task_er_den_eneste_agentoprettelse_i_den_faste_flade(isolated_runtime):
    """Kontraktens Task er eneste modelvendte oprettelsesvej i alle scopes."""
    from core.services.agent_contract_service import set_capability
    set_capability(True, role="owner")
    import core.tools.simple_tools as st
    navne = {t["function"]["name"] for t in st.get_tool_definitions()}
    assert "Task" in navne
    assert not ({"explore", "scout_agent", "spawn_agent_task",
                 "dispatch_code_mode_task", "dispatch_to_claude_code", "task"} & navne)


def test_legacy_agentoprettelse_afvises_ogsaa_for_owner():
    from core.tools.tool_scoping import RETIRED_AGENT_CREATION_TOOLS, is_tool_allowed
    for navn in RETIRED_AGENT_CREATION_TOOLS:
        assert is_tool_allowed(role="owner", scope="", name=navn) is False


def test_load_more_tools_kan_ikke_genoplive_legacy_agentoprettelse(isolated_runtime):
    from core.tools.load_more_tools import _tool_load_more_tools
    from core.tools.tool_scoping import RETIRED_AGENT_CREATION_TOOLS

    for navn in RETIRED_AGENT_CREATION_TOOLS:
        out = _tool_load_more_tools({"names": [navn]})
        assert out["status"] == "error"
        assert navn not in out.get("added", [])


def test_chat_scope_beholder_find_vejen_til_det_lange_toolkatalog():
    from core.tools.simple_tools import get_tool_definitions
    from core.identity.workspace_context import set_context, reset_context

    # Uden bundet rolle er get_tool_definitions fail-closed til 'guest' (tomt
    # sæt). Kataloget der måles er owner-chat, så testen binder rollen selv.
    token = set_context(workspace_name="bjorn", role="owner")
    try:
        navne = {
            t["function"]["name"]
            for t in get_tool_definitions(scope="chat")
        }
    finally:
        reset_context(token)
    assert "load_more_tools" in navne


def test_chat_visible_pool_beholder_begge_veje_til_det_lange_toolkatalog():
    from core.tools.copilot_tool_pruning import select_tools_for_visible
    from core.tools.simple_tools import get_tool_definitions
    from core.identity.workspace_context import set_context, reset_context

    token = set_context(workspace_name="bjorn", role="owner")
    try:
        navne = {
            (t.get("function") or t).get("name")
            for t in select_tools_for_visible(
                get_tool_definitions(scope="chat"), user_message="hej", session_id=None,
            )
        }
    finally:
        reset_context(token)
    assert {"load_more_tools", "call_loaded_tool"} <= navne


# ── Computer-use: mus, tastatur, skaermbillede — KUN code mode (21/9-2026) ──
# Værktøjerne FANDTES, `@nut-tree-fork/nut-js` var installeret, og samtykke-porten
# var bygget — men de stod i INGEN scope-liste. Målt 21/9: chat 0/17, code 0/17.
# Et værktøj uden for listen findes reelt ikke for modellen (samme lektie som
# `explore`, 6/9-2026). Bjørn: «Det skal kun være i code mode, så alle 17».

class TestComputerUseKunICodeMode:
    ALLE = sorted(COMPUTER_USE_TOOLS)

    def test_der_er_sytten(self):
        """9 handlende (mus, tastatur, clipboard-write, fokus, launch) + 8 læsende
        (skærmbillede, position, skærmstørrelse, vinduer, OCR, find_image,
        clipboard-read). Tallet er kontrakten Bjørn nævnte."""
        assert len(COMPUTER_USE_TOOLS) == 17

    def test_alle_sytten_annonceres_i_code(self):
        allow = allowed_tool_names(role="owner", scope="code", all_names=self.ALLE)
        assert set(self.ALLE) <= allow

    def test_ingen_i_chat_selv_med_bro_paret(self, monkeypatch):
        """Chat-grenen arver CODE_MODE_TOOLS_BASE når en desk-bro er paret. Den arv
        må ikke omfatte musen: i chat kan man ikke se den skærm man peger på."""
        import core.tools.tool_scoping as ts
        monkeypatch.setattr(ts, "_owner_has_live_bridge", lambda: True)
        allow = allowed_tool_names(role="owner", scope="chat", all_names=self.ALLE)
        assert allow == set()

    def test_de_staar_ikke_i_base_listerne(self):
        """Havde de ligget i CODE_MODE_TOOLS_BASE, var de lækket til chat via arven."""
        from core.tools.tool_scoping import CODE_MODE_TOOLS_BASE
        assert not (COMPUTER_USE_TOOLS & CODE_MODE_TOOLS_BASE)
        assert not (COMPUTER_USE_TOOLS & CHAT_MODE_TOOLS_BASE)

    def test_de_er_lokalt_eksekverende(self):
        """Semantik: de kører på hans maskine i code mode — broen skal kende dem,
        så surface-taggen og mode-routingen bliver rigtig."""
        from core.tools.tool_scoping import is_local_execution_tool
        for t in self.ALLE:
            assert is_local_execution_tool(t) is True

    def test_handlende_og_laesende_udgoer_tilsammen_familien(self):
        """Listen er ikke skrevet af her — den er samtykke-modulens to sæt. Driver
        de fra hinanden, fanger den her."""
        from core.services.computer_use_samtykke import HANDLENDE, LAESENDE
        assert COMPUTER_USE_TOOLS == (HANDLENDE | LAESENDE)
        assert not (HANDLENDE & LAESENDE)


class TestHusadgangOgKodeIntelligensScoping:
    """Målt 22/11-2026: `home_assistant`, `calculate`, `find_usages` og
    `find_symbol` stod alle i kataloget og i INGEN af mode-listerne — samme
    mønster som `read_attachment` (6/9) og `vis_graf` (27/10): bygget, korrekt
    og usynligt dér hvor arbejdet foregår.

    Bro-flagene patches væk, så testen måler SCOPE-LISTEN og ikke om en
    desk-bro tilfældigvis er paret på den maskine den kører på.
    """

    ALLE = frozenset({
        "home_assistant", "calculate", "find_usages", "find_symbol", "web_search",
    })

    def _scope(self, monkeypatch, role: str, scope: str) -> set[str]:
        import core.tools.tool_scoping as ts
        monkeypatch.setattr(ts, "_owner_has_live_bridge", lambda: False)
        monkeypatch.setattr(ts, "_owner_has_live_phone", lambda: False)
        monkeypatch.setattr(ts, "_adb_er_opsat", lambda: False)
        monkeypatch.setattr(ts, "_forbundne_connector_vaerktoejer", lambda: frozenset())
        return allowed_tool_names(role=role, scope=scope, all_names=self.ALLE)

    def test_owner_ser_husadgang_og_beregning_i_chat(self, monkeypatch):
        allow = self._scope(monkeypatch, "owner", "chat")
        assert "home_assistant" in allow
        assert "calculate" in allow

    def test_owner_ser_lsp_i_code_men_ikke_i_chat(self, monkeypatch):
        """`find_usages`/`find_symbol` hører i code: det er dér man finder
        kalderne. I chat ville de være en kode-flade uden en fil at pege på."""
        code = self._scope(monkeypatch, "owner", "code")
        chat = self._scope(monkeypatch, "owner", "chat")
        assert {"find_usages", "find_symbol"} <= code
        assert not ({"find_usages", "find_symbol"} & chat)

    def test_husadgang_naar_ikke_eksterne_brugere(self, monkeypatch):
        """Non-owner går gennem permission_engine, og husadgangen ligger i
        partner-tillægget — ikke i member-sættet. En ekstern bruger må derfor
        aldrig se `home_assistant`, uanset mode."""
        for role in ("member", "guest"):
            for scope in ("chat", "code"):
                allow = self._scope(monkeypatch, role, scope)
                assert "home_assistant" not in allow, (role, scope)


def test_commit_attributed_kan_hentes_i_code_scope():
    """`commit_attributed` skal kunne hentes i code mode — ikke kun findes i kataloget.

    Målt 27/11-2026: værktøjet stod i kataloget og i INGEN scope-liste. Porten
    fjernede det, og `load_more_tools` svarede «tools not found» om et værktøj
    der findes. Målt i `tool_hooks.jsonl`: `names=["commit_attributed"]` gav
    status=error (104 bytes) i alle tre synlige runs, mens samme navn virkede i
    et autonomt run med tomt scope.

    Konsekvensen var ikke kosmetisk: den eneste farbare vej blev
    `bash "git commit -m …"` — præcis den shell-fortolkning værktøjet blev
    bygget til at fjerne (16/10-2026: ord forsvandt ud af beskeden fordi
    backticks blev udført).

    Testen måler den ÆGTE sti — `load_more_tools` inde i et code-scope — ikke
    kun at navnet står i en liste. En liste kan indeholde navnet mens porten
    stadig afviser det.
    """
    from core.tools.load_more_tools import _tool_load_more_tools
    from core.tools.tool_scoping import tool_scope

    with tool_scope("code"):
        svar = _tool_load_more_tools({"names": ["commit_attributed"]})

    assert svar.get("status") == "ok", svar
    assert "commit_attributed" in (svar.get("added") or [])


def test_load_more_tools_skelner_scope_filter_fra_manglende_vaerktoej():
    """Et katalogfund må ikke sende fejlsøgningen tilbage til kataloget."""
    from core.tools.load_more_tools import _tool_load_more_tools
    from core.tools.tool_scoping import tool_scope

    with tool_scope("chat"):
        svar = _tool_load_more_tools({"names": ["commit_attributed"]})

    fejl = svar.get("error", "").lower()
    assert svar.get("status") == "error"
    assert "scope 'chat'" in fejl
    assert "scope filter" in fejl
    assert "not found" not in fejl


def test_load_more_tools_navngiver_autonomi_policy_filter(monkeypatch):
    """Policy-afvisning skal pege på policyen, ikke på kataloget."""
    from core.tools import autonomous_tool_policy
    from core.tools.load_more_tools import _tool_load_more_tools

    monkeypatch.setattr(
        autonomous_tool_policy,
        "is_allowed",
        lambda navn: navn != "read_file",
    )

    svar = _tool_load_more_tools({"names": ["read_file"]})

    fejl = svar.get("error", "").lower()
    assert svar.get("status") == "error"
    assert "autonomi-policy" in fejl
    assert "not found" not in fejl


def test_load_more_tools_bevarer_not_found_for_ukendt_navn():
    from core.tools.load_more_tools import _tool_load_more_tools

    navn = "findes_bestemt_ikke_i_tool_kataloget"
    svar = _tool_load_more_tools({"names": [navn]})

    assert svar == {
        "status": "error",
        "error": f"tools not found: ['{navn}']. Use names from the TOOL CATALOG.",
    }


def test_commit_attributed_er_owner_only():
    """En husstandsmedlem må ikke committe i Bjørns navn."""
    names = ["commit_attributed"]
    assert allowed_tool_names(role="owner", scope="code", all_names=names) == set(names)
    assert not allowed_tool_names(role="member", scope="code", all_names=names)
    assert not allowed_tool_names(role="guest", scope="code", all_names=names)


def test_notify_user_og_mark_wakeup_consumed_er_tilladt_i_code_scope():
    """Målt 22/12-2026: en vækning i code-scope kunne hverken underrette Bjørn
    eller kvittere sin egen vækning — `load_more_tools` svarede «not permitted
    in scope 'code'» for begge. De stod i kataloget og i autonome-politikken,
    men i ingen code-liste.

    Begge er ejerens kanal: medlem/guest må ikke få dem.
    """
    from core.tools.load_more_tools import _tool_load_more_tools

    names = ["notify_user", "mark_wakeup_consumed"]
    allow = allowed_tool_names(role="owner", scope="code", all_names=names)
    assert set(names) <= allow, f"mangler i code-scope: {set(names) - allow}"
    assert not allowed_tool_names(role="member", scope="code", all_names=names)
    assert not allowed_tool_names(role="guest", scope="code", all_names=names)

    with tool_scope("code"):
        svar = _tool_load_more_tools({"names": names})
    assert svar.get("status") == "ok", svar
    assert set(names) <= set(svar.get("added") or [])
