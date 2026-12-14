"""agent_runtime_base: hvilke vaerktoejer en spawnet agent faktisk faar.

Et fantomvaerktoej — et navn i politikken der ikke findes i handler-dict'en —
er vaerre end slet ingen vaerktoejer: agenten kalder det, faar «Unknown tool»,
og rapporterer et selvsikkert falsk negativ som om den havde ledt.
"""


# ── Fantomvaerktoejer (6/9-2026) ─────────────────────────────────────────

def test_ingen_policy_annoncerer_ukendte_vaerktoejer():
    """`grep`/`glob` stod i read-only-politikken uden at findes.

    Agenten kaldte grep, fik «Unknown tool», og svarede «ingen forekomster,
    Confidence: Hoej» om en fil der laa der. Et fantomvaerktoej er vaerre end
    ingen: agenten tror den har ledt.
    """
    from core.services.agent_runtime_base import _TOOL_POLICY_SETS, tools_for_policy
    from core.tools.simple_tools import _TOOL_HANDLERS
    for politik in _TOOL_POLICY_SETS:
        for navn in tools_for_policy(politik):
            assert navn in _TOOL_HANDLERS, f"{politik} → {navn}"


def test_vaernet_dropper_et_fantom(monkeypatch, caplog):
    import logging

    from core.services import agent_runtime_base as arb
    monkeypatch.setitem(arb._TOOL_POLICY_SETS, "proeve", ["read_file", "ikke_et_vaerktoej"])
    with caplog.at_level(logging.ERROR):
        ud = arb.tools_for_policy("proeve")
    assert ud == ["read_file"]
    assert "ikke_et_vaerktoej" in caplog.text


def test_undersoegende_agent_kan_soege_i_indhold_og_navne():
    """Uden begge kan den ikke besvare «hvad haandterer X»."""
    from core.services.agent_runtime_base import tools_for_policy
    t = set(tools_for_policy("read-only-runtime"))
    assert "search" in t and "find_files" in t


def test_workstation_policy_er_strengt_laesekun():
    """Intet vaerktoej her maa SKRIVE paa Bjoerns maskine.

    Saettet blev udvidet 5/10-2026 i `11f8d77cd` (Actor: codex, «fix(scout):
    require evidence and deliver results to inbox») med `web_search` og
    `web_fetch`, saa scouten kan hente de beviser den nu kraeves at have.
    Testen blev skrevet af samme forfatter i samme commit som policyen (9/9)
    og var en selv-konsistens-pin, ikke et selvstaendigt vaern — den blev blot
    ikke rettet med.

    Pinnet paa EGENSKABEN frem for paa en liste, saa den naeste udvidelse ikke
    fejler bare fordi den er en udvidelse: ingen `operator_*write`,
    `operator_bash` eller andet der kan aendre noget paa maskinen.
    """
    from core.services.agent_runtime_base import tools_for_policy
    vaerktoejer = set(tools_for_policy("read-only-workstation"))
    assert vaerktoejer >= {
        "operator_read_file", "operator_glob", "operator_grep", "operator_list_dir",
    }, "de fire laesende operator-vaerktoejer er selve policyen"
    forbudt = [v for v in vaerktoejer if v.startswith("operator_")
               and v not in {"operator_read_file", "operator_glob",
                             "operator_grep", "operator_list_dir"}]
    assert forbudt == [], f"ikke-laesende operator-vaerktoej i policyen: {forbudt}"
    assert "operator_bash" not in vaerktoejer
    assert not any("write" in v or "edit" in v or "delete" in v for v in vaerktoejer), \
        f"noget her kan skrive: {sorted(vaerktoejer)}"


def test_workstation_agent_stempler_operator_kald_med_desk_kontekst(monkeypatch):
    import json
    from core.services import agent_runtime_base as arb
    import core.tools.simple_tools as simple_tools
    monkeypatch.setattr(arb, "get_agent_registry_entry", lambda _agent_id: {
        "context_json": json.dumps({
            "execution_target": "workstation", "workspace_root": "/home/bjorn/project",
            "user_id": "bjorn", "session_id": "desk-session",
        }),
    })
    captured = {}
    def execute_tool(name, arguments):
        captured.update({"name": name, "arguments": arguments})
        return {"status": "ok", "result": "content"}
    monkeypatch.setattr(simple_tools, "execute_tool", execute_tool)
    result = arb._execute_agent_tool_call({"function": {
        "name": "operator_read_file",
        "arguments": json.dumps({"path": "/home/bjorn/project/README.md"}),
    }}, agent_id="agent-1")
    assert json.loads(result)["status"] == "ok"
    assert captured == {"name": "operator_read_file", "arguments": {
        "path": "/home/bjorn/project/README.md",
        "_runtime_user_id": "bjorn", "_runtime_session_id": "desk-session",
        "_operator_workspace_root": "/home/bjorn/project",
    }}


# ── Kapabilitets-påstande (11/11-2026) ────────────────────────────────────
#
# Målt på en ægte kørsel: en researcher HAVDE web_search + web_fetch — begge i
# `_READ_ONLY_TOOLS`, begge i hendes `allowed_tools_json`, og
# `_build_agent_tools_payload` gav 10/10 med `MANGLER: []`. Hun svarede alligevel
# «jeg har ikke adgang til web_search/web_fetch». Hendes faktiske kald var
# `search` x2 og `find_files` x1: hun kaldte ALDRIG det værktøj hun påstod hun
# manglede. Udfaldet blev bogført som AGENT_INCOMPLETE — altså blev VORES
# manglende værn registreret som HENDES fejl.
#
# Værnet er en instruks, ikke en kode-gate: kun agenten ved om den prøvede.
# Derfor holder testen fast at teksten faktisk står i prompten — ellers kan den
# forsvinde i en refaktorering uden at nogen opdager det.

def test_prompten_kraever_at_man_proever_foer_man_paastaar_at_man_mangler_et_vaerktoej():
    from core.services.agent_runtime_base import _AGENT_VERIFY_RULE, _role_prompt
    tekst = _role_prompt("Du er researcher.", tools=True)
    assert "THIS INCLUDES YOUR OWN CAPABILITIES" in tekst
    assert "never report that you lack a tool without first" in tekst
    assert "only valid after a web_search call returned" in tekst
    # Den skal IKKE lække ind i roller uden værktøjer — dér er den meningsløs.
    uden = _role_prompt("Du er dommer.", tools=False)
    assert "THIS INCLUDES YOUR OWN CAPABILITIES" not in uden


def test_web_search_er_faktisk_i_den_policy_en_researcher_faar():
    """Påstanden «jeg har ikke web_search» skal være falsificerbar i koden."""
    from core.services.agent_runtime_base import (
        _build_agent_tools_payload,
        tools_for_policy,
    )
    policy = tools_for_policy("read-only-runtime")
    assert "web_search" in policy and "web_fetch" in policy
    payload = _build_agent_tools_payload(policy)
    navne = {((t.get("function") or {}).get("name") or "") for t in payload}
    assert {"web_search", "web_fetch"} <= navne, (
        f"payload mangler web-vaerktoejer: {sorted(navne)}"
    )


# ── Skrive-dommen maa ikke laase et NEJ fast (18/11-2026) ────────────────
#
# Maalt i drift: to agenter blev stemplet ``AGENT_NO_WRITE``/``delivery``.
# Den ene (researcher) skulle slet ikke skrive. Den anden HAVDE skrevet —
# dens fil laa staged i worktree'en — men dommen var allerede maalt foerste
# gang agenten ville afslutte, og ``wrote_something`` cacher sit svar.
#
# ``must_write`` beregnes inde i ``while rounds < max_rounds``: den foerste
# afslutning (uden skrivning) laaser svaret til ``False``, og naar agenten
# skriver efter nudgen, spoerges den aldrig igen. Dens arbejde blev kasseret
# som «agenten kunne skrive men skrev intet» — praecis den fejlform
# ``_maalt_skrivning`` selv blev bygget til at fjerne 12/11-2026.
#
# Et NEJ er et tidsbillede; et JA er en egenskab. Kun det ene maa caches.


def test_wrote_something_maa_ikke_cache_et_nej(monkeypatch):
    """Agenten skriver EFTER den foerste maaling — dommen skal foelge med."""
    from core.services import agent_runtime_base as arb

    io = object.__new__(arb._InProcessLoopIO)
    io._wrote = None
    svar = iter([False, True])
    maalinger: list[int] = []

    def _maalt() -> bool:
        maalinger.append(1)
        return next(svar)

    monkeypatch.setattr(io, "_maalt_skrivning", _maalt)

    # Runde 3: agenten vil afslutte uden at have skrevet. Nudge gives.
    assert io.wrote_something() is False
    # Runde 4: agenten HAR nu skrevet (fx gennem wt_bash, som ikke taeller i
    # write_calls). Den gamle kode svarede False her — og kasserede arbejdet.
    assert io.wrote_something() is True
    assert len(maalinger) == 2, "et nej skal maales igen, ikke huskes"


def test_wrote_something_cacher_et_ja(monkeypatch):
    """Er der foerst skrevet, er der skrevet — den dyre git-maaling skal ikke gentages."""
    from core.services import agent_runtime_base as arb

    io = object.__new__(arb._InProcessLoopIO)
    io._wrote = None
    maalinger: list[int] = []

    def _maalt() -> bool:
        maalinger.append(1)
        return True

    monkeypatch.setattr(io, "_maalt_skrivning", _maalt)

    assert io.wrote_something() is True
    assert io.wrote_something() is True
    assert len(maalinger) == 1, "et ja er endeligt og maa caches"


# ── Commit-vejen for executor-agenter (27/11-2026, Bjoern) ────────────────
#
# Maalt paa `asg-98c300312e7f4175`: agenten skrev kode, koerte testene, beviste
# mutationen — og kunne ikke afslutte. Den svarede «hooken kraever en
# Approved-By-trailer, og jeg har ikke commit_attributed» og efterlod sine
# aendringer staged i worktree'et.
#
# Fejlen var ikke agentens. `commit_attributed` stod i kataloget og i
# owner-scope-listen, men i INGEN af de politik-saet en agent faktisk faar —
# saa den blev filtreret vaek uden en fejl. Samme fejlform som `grep`/`glob`
# ovenfor: et navn der aldrig naar modellen.

def test_executor_politikkerne_har_commit_attributed():
    """En agent der har skrevet skal kunne committe — uden om shell-vejen.

    `bash "git commit -m …"` fortolker backticks og $variabler, og det var
    praecis den fejl `commit_attributed` blev bygget til at fjerne. Uden
    vaerktoejet i politikken tvinges agenten tilbage paa den vej.
    """
    from core.services.agent_runtime_base import AGENT_ROLE_TEMPLATES, tools_for_policy

    executor = AGENT_ROLE_TEMPLATES["executor"]["default_tool_policy"]
    assert "commit_attributed" in tools_for_policy(executor), (
        f"executor-rollens politik {executor!r} mangler commit_attributed — "
        "agenten kan ikke afslutte sit eget arbejde"
    )
    assert "commit_attributed" in tools_for_policy("worktree-write"), (
        "kodeagentens worktree-politik mangler commit_attributed — den staar "
        "tilbage med staged aendringer den ikke kan committe"
    )


def test_laesende_roller_faar_ikke_commit_attributed():
    """At give executor commit-ret er ikke at give alle agenter det.

    Researcher, critic og planner undersoeger og rapporterer; de skriver ikke.
    Sivet skal vaere smalt, ellers bliver en laesende agent en skrivende ved
    et uheld — og det er samme klasse som `commit_attributed` i owner-strippet
    blev afgraenset for.
    """
    from core.services.agent_runtime_base import AGENT_ROLE_TEMPLATES, tools_for_policy

    for rolle in ("researcher", "critic", "planner"):
        politik = AGENT_ROLE_TEMPLATES[rolle]["default_tool_policy"]
        assert "commit_attributed" not in tools_for_policy(politik), (
            f"{rolle} bruger {politik!r} og skal ikke kunne committe"
        )


# ── /work-stien i fil-værktøjerne (10/12-2026) ────────────────────────────
#
# Målt i drift: syv agenter i træk leverede nul kode. Fire brændte budgettet
# efter 7-8 runder, og én skrev det ordret i sit resultat: «read_file tool
# itself rejects /work paths oddly — but wt_bash works fine. I'll use wt_bash
# with sed/cat to read content.»
#
# Årsagen: `agent_task_facade` lover agenten at «your workspace root is /work.
# Use absolute paths inside that root». Det løfte er SANDT for `wt_bash` og
# `wt_write_file`, som kører inde i bwrap hvor /work er mount-punktet — men
# FILSKT er usandt for `read_file`/`find_files`/`search`, som kører på værten
# hvor /work ikke findes. Agenten gjorde præcis hvad prompten sagde, fik
# «File not found», og faldt tilbage på cat/sed gennem wt_bash: én runde pr.
# fil, indtil budgettet var væk.
#
# Fixen oversætter /work-præfikset til worktree'ens virkelige sti for de
# værktøjer der læser på værten. Testen pinner BEGGE sider: at løftet nu
# indfries, og at sandkasse-værktøjerne ikke får deres sti omskrevet.


def test_work_stien_oversaettes_for_filvaerktoejer(monkeypatch):
    import json
    import core.tools.simple_tools as simple_tools
    from core.services import agent_runtime_base as arb

    monkeypatch.setattr(arb, "_worktree_path_for_agent", lambda _a: "/wt/asg-1")
    monkeypatch.setattr(arb, "get_agent_registry_entry", lambda _a: {"context_json": "{}"})
    monkeypatch.setattr(arb, "scope_is_current", lambda: True, raising=False)
    fanget = {}

    def execute_tool(name, arguments):
        fanget.update({"name": name, "arguments": dict(arguments)})
        return {"status": "ok"}

    monkeypatch.setattr(simple_tools, "execute_tool", execute_tool)
    arb._execute_agent_tool_call({"function": {
        "name": "read_file",
        "arguments": json.dumps({"path": "/work/core/services/x.py"}),
    }}, agent_id="agent-1")

    assert fanget["arguments"]["path"] == "/wt/asg-1/core/services/x.py", (
        "read_file fik stadig /work-stien og ville svare «File not found»"
    )


def test_sandkassevaerktoejer_beholder_deres_work_sti(monkeypatch):
    """`wt_bash` kører INDE i sandkassen, hvor /work ER den rigtige sti.

    Omskrev vi den, ville vi bryde det ene værktøj der faktisk virkede.
    """
    import json
    import core.tools.simple_tools as simple_tools
    from core.services import agent_runtime_base as arb

    monkeypatch.setattr(arb, "_worktree_path_for_agent", lambda _a: "/wt/asg-1")
    monkeypatch.setattr(arb, "get_agent_registry_entry", lambda _a: {"context_json": "{}"})
    monkeypatch.setattr(arb, "scope_is_current", lambda: True, raising=False)
    fanget = {}

    def execute_tool(name, arguments):
        fanget.update({"name": name, "arguments": dict(arguments)})
        return {"status": "ok"}

    monkeypatch.setattr(simple_tools, "execute_tool", execute_tool)
    arb._execute_agent_tool_call({"function": {
        "name": "wt_bash",
        "arguments": json.dumps({"command": "cat /work/x.py"}),
    }}, agent_id="agent-1")

    # Kommandoen er en streng der ikke er en sti-parameter: den røres ikke.
    assert fanget["arguments"]["command"] == "cat /work/x.py"


def test_work_prefix_rammer_ikke_et_laengere_navn():
    """`/workshop` er ikke `/work`. Et præfiks-match uden skel ville ødelægge den."""
    from core.services.agent_runtime_base import _map_work_root
    d = {"path": "/workshop/x.py"}
    _map_work_root(d, "/wt/asg-1")
    assert d["path"] == "/workshop/x.py"


def test_work_mapping_uden_worktree_roerer_intet():
    """En agent uden worktree (fx en ren researcher) skal ikke få omskrevne stier."""
    from core.services.agent_runtime_base import _map_work_root
    d = {"path": "/work/x.py"}
    _map_work_root(d, "")
    assert d["path"] == "/work/x.py"
