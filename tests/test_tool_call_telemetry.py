"""Identiteten skal kunne taelles — og hullet skal kunne ses.

29/9-2026: `tool_router._always_core_set` bygger kernen som «top-N efter kald
de sidste 7 dage», uden bruger- eller rolle-dimension. Den KUNNE ikke faa en:
identiteten laa inde i `arguments`, saa
`json_extract(payload_json, '$._runtime_user_id')` gav None for alle 59.778
kald. Og 63 % af eventene manglede feltet helt.

Begge dele maales her. Den anden er den vigtigste: et manglende id skal staa
som UKENDT og ikke forsvinde, for en taelling hvor to tredjedele falder ud
lyder som et resultat mens den er et hul.
"""
import pytest

from core.tools import tool_call_telemetry as t


def test_identiteten_staar_i_PAYLOADENS_ROD_ikke_kun_i_argumenterne():
    """Selve fejlen: rangeringen laeser roden, og der stod intet."""
    p = t.byg_payload("bash", {
        "_runtime_user_id": "1246415163603816499",
        "_runtime_session_id": "chat-abc",
        "_runtime_turn_id": "visible-def",
        "command": "ls",
    })
    assert p["user_id"] == "1246415163603816499"
    assert p["session_id"] == "chat-abc"
    assert p["run_id"] == "visible-def"
    assert p["tool"] == "bash"


def test_feltet_bliver_STAAENDE_i_argumenterne():
    """Elleve steder i kodebasen laeser `_runtime_user_id` derfra. Et flyt
    havde braekket dem; det her er en tilfoejelse."""
    p = t.byg_payload("bash", {"_runtime_user_id": "u1", "command": "ls"})
    assert p["arguments"]["_runtime_user_id"] == "u1"


@pytest.mark.parametrize("args,ventet", [
    ({}, {"user_id": t.UKENDT, "session_id": t.UKENDT, "run_id": t.UKENDT}),
    ({"_runtime_user_id": ""}, {"user_id": t.UKENDT, "session_id": t.UKENDT, "run_id": t.UKENDT}),
    ({"_runtime_user_id": "  "}, {"user_id": t.UKENDT, "session_id": t.UKENDT, "run_id": t.UKENDT}),
    ({"_runtime_user_id": "u1"}, {"user_id": "u1", "session_id": t.UKENDT, "run_id": t.UKENDT}),
])
def test_et_manglende_id_bliver_UKENDT_og_ikke_udeladt(args, ventet, monkeypatch):
    """Hele tabellen, ikke ét felt — og tom/whitespace taeller som manglende.

    Uden kontekst maa der ikke opstaa et id ud af ingenting, saa contextvar'en
    slaas fra her; dens egen vej maales i testen nedenfor."""
    monkeypatch.setattr("core.identity.workspace_context.current_user_id",
                        lambda: None, raising=False)
    assert t.identitet(args) == ventet


def test_bro_kald_uden_argument_henter_brugeren_fra_KONTEKSTEN(monkeypatch):
    """Desk' `operator_bash` gaar uden om `simple_tool_executor`, som er den
    der normalt haefter id'et paa. Var contextvar'en sat, er svaret rigtigt —
    og det var 63 % af eventene der manglede feltet."""
    monkeypatch.setattr("core.identity.workspace_context.current_user_id",
                        lambda: "fra-konteksten", raising=False)
    assert t.identitet({"command": "ls"})["user_id"] == "fra-konteksten"


def test_argumentet_i_args_VINDER_over_konteksten(monkeypatch):
    """Executoren ved hvem der kalder i det run; konteksten kan vaere en anden
    traad. Rækkefølgen skal vaere entydig."""
    monkeypatch.setattr("core.identity.workspace_context.current_user_id",
                        lambda: "forkert", raising=False)
    assert t.identitet({"_runtime_user_id": "rigtig"})["user_id"] == "rigtig"


def test_argumenterne_afkortes_stadig_ved_100_tegn():
    """Graensen er BEVARET ved udskillelsen. En udskillelse der aendrer adfaerd
    er ikke en udskillelse."""
    p = t.byg_payload("bash", {"command": "x" * 500})
    assert len(p["arguments"]["command"]) == 100


def test_udgivelsen_maa_ALDRIG_braekke_et_vaerktoejskald(monkeypatch):
    """Telemetri er ikke vigtigere end arbejdet. En doed bus skal koste et
    event, ikke kaldet.

    METODEN lappes, ikke singletonen: `tests/test_event_bus_singleton_maa_ikke
    _udskiftes.py` bevogter netop det — et modul der importeres foerste gang
    mens en attrap staar der, binder attrappen for altid."""
    import core.eventbus.bus as bus
    def doed(*a, **k): raise RuntimeError("bussen er nede")
    monkeypatch.setattr(bus.event_bus, "publish", doed, raising=False)
    t.udgiv_tool_invoked("bash", {"command": "ls"})   # maa ikke rejse


def test_eventet_naar_faktisk_ud_paa_bussen(monkeypatch):
    """De andre tests maaler `byg_payload`. Denne beviser at `udgiv_` KALDER
    den — at fjerne kaldet lod dem alle bestaa."""
    set_kald = []
    import core.eventbus.bus as bus
    monkeypatch.setattr(bus.event_bus, "publish",
                        lambda kind, payload: set_kald.append((kind, payload)),
                        raising=False)
    t.udgiv_tool_invoked("bash", {"_runtime_user_id": "u9", "command": "ls"})
    assert len(set_kald) == 1
    kind, payload = set_kald[0]
    assert kind == "tool.invoked"
    assert payload["user_id"] == "u9"
    assert payload["tool"] == "bash"


# ── tool.completed skal kunne parres med sit kald (3/10-2026) ───────────────

def test_completed_baerer_run_og_kald_id_saa_parringen_kan_lade_sig_goere():
    """Frem til 3/10-2026 bar `tool.completed` kun `{tool, status, mutating}`.

    Et panel der skal vise «hvad kører lige nu» kunne derfor ikke se forskel
    på et kald der var i gang og et der var færdigt — uden at gætte ud fra
    rækkefølgen. Det gæt fejler netop når to kald af samme værktøj går i
    samme runde, hvilket er reglen snarere end undtagelsen.

    Felterne løftes fra `arguments`, hvor `simple_tool_executor` allerede
    hæfter dem. Det er en løftning, ikke en ny måling."""
    p = t.byg_completed_payload("bash", "ok", {
        "_runtime_turn_id": "visible-abc",
        "_runtime_tool_use_id": "toolu_01XYZ",
        "command": "npm test",
    })
    assert p["run_id"] == "visible-abc"
    assert p["tool_use_id"] == "toolu_01XYZ"
    assert p["status"] == "ok"


def test_completed_baerer_execution_ledgerens_autoritative_binding():
    """Mutation: fjern et af runtime-felterne fra payload-builderen.

    Receipt-opslaget må ikke gætte bindingen fra rækkefølge eller tool_use_id;
    hele den allerede autoriserede operationskontekst skal stå i eventroden.
    """
    p = t.byg_completed_payload("write_file", "ok", {
        "_runtime_turn_id": "visible-abc",
        "_runtime_tool_use_id": "call-17",
        "_runtime_operation_key": "op-123",
        "_runtime_owner": "bjorn",
        "_runtime_workspace": "main",
        "_runtime_execution_target": "server:interactive",
        "_runtime_mandate": "mandate-9",
        "_runtime_round_key": "round-4",
        "path": "/tmp/a",
    })

    assert p == {
        "tool": "write_file",
        "status": "ok",
        "run_id": "visible-abc",
        "tool_use_id": "call-17",
        "call_id": "call-17",
        "operation_key": "op-123",
        "owner": "bjorn",
        "workspace": "main",
        "execution_target": "server:interactive",
        "mandate": "mandate-9",
        "round_key": "round-4",
        "path": "/tmp/a",
    }


def test_completed_loefter_kun_struktureret_reconciliation_evidens_fra_resultatet():
    """Mutation: tab verifierens mål/kendsgerning før event-kilden."""
    evidence = {
        "target_call_id": "target-1",
        "target_operation_key": "target-op",
        "conclusion": "confirmed_absent",
        "detail": "resource missing",
        "compensation_policy": "policy:receipt-test:v1",
    }
    p = t.byg_completed_payload(
        "verify_file_contains", "ok",
        {"_runtime_tool_use_id": "verify-1", "_runtime_operation_key": "verify-op"},
        {"status": "ok", "reconciliation_evidence": {**evidence, "ignored": "secret"}},
    )

    assert p["reconciliation_evidence"] == evidence


def test_completed_fra_et_UI_kald_har_TOMME_felter_ikke_gaettede():
    """Desk' egne bro-kald går gennem `execute_tool` uden om executoren og
    bærer hverken run eller kald-id. Tomt er den ærlige beskrivelse; et
    opdigtet id ville parre kaldet med noget der ikke hører til det."""
    p = t.byg_completed_payload("operator_bash", "ok", {"command": "ls"})
    assert p["run_id"] == ""
    assert p["tool_use_id"] == ""


# ── Exit-koden persisteres så detektoren kan måles BAGUD (10/10-2026) ───────

def test_completed_baerer_exit_kode_og_kommando_for_shell_vaerktoejer():
    """`tool.completed` bar ikke exit-koden, så Smiths tavse-kæde-detektor
    kunne kun måles i NUET — den findes kun i `result` og blev smidt væk ved
    udgivelsen. Uden den i `events` har «hvor ofte knækker mine kæder?» intet
    svar bagud. Kommandoen gemmes med, fordi detektoren er en REN funktion af
    (kommando, exit-kode): med begge dele kan historikken afspilles."""
    p = t.byg_completed_payload(
        "bash", "ok", {"command": "cd x && grep -c foo bar"},
        {"exit_code": 1, "status": "ok"},
    )
    assert p["exit_code"] == 1
    assert p["command"] == "cd x && grep -c foo bar"


def test_exit_kode_NUL_gemmes_den_er_et_gyldigt_svar():
    """0 er den vigtigste værdi at have med — den er beviset for at kæden
    kørte hele vejen. Derfor `is not None`, ikke en sandhedstest."""
    p = t.byg_completed_payload(
        "bash", "ok", {"command": "true"}, {"exit_code": 0},
    )
    assert p["exit_code"] == 0


def test_ikke_shell_vaerktoej_faar_hverken_exit_kode_eller_kommando():
    """`read_file` bærer ingen exit-kode. Feltet må ikke opstå af ingenting —
    et gættet exit_code ville forurene enhver bagud-måling."""
    p = t.byg_completed_payload(
        "read_file", "ok", {"path": "/x"}, {"exit_code": 1, "content": "…"},
    )
    assert "exit_code" not in p
    assert "command" not in p


def test_kommandoen_klippes_ved_graensen():
    """En rigtig kommando er 200-400 tegn. `tool.invoked` klipper ved 100,
    hvilket er for kort til at afgøre kæde-strukturen — her klippes ved 400."""
    p = t.byg_completed_payload(
        "bash", "ok", {"command": "x" * 900}, {"exit_code": 1},
    )
    assert len(p["command"]) == t.COMMAND_GRAENSE


def test_uden_result_er_payloaden_uændret():
    """Bagud-kompatibel: kaldes funktionen uden `result` (fx fra en ældre
    kalder), er formen præcis som før."""
    p = t.byg_completed_payload("bash", "ok", {"command": "ls"})
    assert "exit_code" not in p
    assert "command" not in p


def test_operator_bash_er_med_i_shell_familien():
    """`operator_bash` er også et shell-kald med en exit-kode — og i drift er
    den langt det største antal. Uden den i familien ville bagud-målingen se
    4 % af mine shell-kald."""
    assert "operator_bash" in t.SHELL_TOOLS
    p = t.byg_completed_payload(
        "operator_bash", "ok", {"command": "ls && rm x"}, {"exit_code": 2},
    )
    assert p["exit_code"] == 2


# ── Interne kald: systemets egen trafik observeres ikke (10/10-2026) ─────────
#
# Job-pollen er ikke et vaerktoejskald. Den er panelets puls, og alligevel gik
# hvert poll gennem hele observations-laget. Maalt: 34.079 events i doegnet =
# 59 % af hele begivenhedsstroemmen, fra 11.351 kald.

def test_internt_kald_er_per_kontekst_og_nulstilles():
    """Flaget maa ikke laekke: efter blokken er vi tilbage til normale kald."""
    assert t.er_internt_kald() is False
    with t.internt_kald():
        assert t.er_internt_kald() is True
    assert t.er_internt_kald() is False


def test_internt_kald_skriver_ingen_tool_events(monkeypatch):
    """Kontrakten maalt direkte: et internt kald udgiver INTET i tool-laget."""
    from core.services import outcome_learning as ol
    from core.services import silent_chain_break as scb
    from core.tools import simple_tools as st
    from core.tools import tool_call_observation as obs

    spor: list[str] = []

    monkeypatch.setitem(st._TOOL_HANDLERS, "_probe", lambda args: {"status": "ok"})
    monkeypatch.setattr(st.event_bus, "publish", lambda kind, payload: spor.append(kind))
    monkeypatch.setattr(st, "udgiv_tool_invoked", lambda n, a: spor.append("invoked"))
    monkeypatch.setattr(
        st, "_record_tool_outcome_memory", lambda *a, **k: spor.append("memory"))
    monkeypatch.setattr(obs, "observe_tool_call", lambda *a, **k: spor.append("observe"))
    monkeypatch.setattr(ol, "record_outcome", lambda **k: None)
    monkeypatch.setattr(scb, "observe", lambda *a, **k: None)

    st.execute_tool("_probe", {})  # et normalt kald observeres
    assert "invoked" in spor and "observe" in spor, spor

    spor.clear()
    with t.internt_kald():
        st.execute_tool("_probe", {})  # systemets eget kald — usynligt
    assert spor == [], f"et internt kald skrev alligevel: {spor}"


# ── Bro-kaldet mistede sit run-id (15/10-2026) ──────────────────────────────
#
# Maalt i `events`: 1.517 af 4.000 `tool.invoked` (38 %) bar `UKENDT` i run_id
# — og ALLE var `operator_bash`. Bro-kaldet gaar uden om `simple_tool_executor`,
# som er den der haefter `_runtime_turn_id`, saa henfoeringen faldt tilbage til
# en PROCES-GLOBAL som samtidige koersler overskriver for hinanden. Koerslen
# saetter selv sit run-id i en ContextVar; den spoerges nu, som brugeren.


def test_bro_kald_faar_koerslens_run_id_fra_konteksten():
    """Netop den maalte defekt: `operator_bash` uden `_runtime_turn_id`."""
    from core.services.run_autonomy_context import set_run_identity

    set_run_identity("visible-692e3be9ae5f47839630ee84dfd492c1", "user")
    try:
        p = t.byg_payload("operator_bash", {"command": "ls"})
        assert p["run_id"] == "visible-692e3be9ae5f47839630ee84dfd492c1"
    finally:
        set_run_identity("", "")


def test_argumenternes_run_id_vinder_over_konteksten():
    """Executorens stempel er den praecise kilde; konteksten er reserven."""
    from core.services.run_autonomy_context import set_run_identity

    set_run_identity("visible-fra-kontekst", "")
    try:
        p = t.byg_payload("bash", {"_runtime_turn_id": "visible-fra-argument"})
        assert p["run_id"] == "visible-fra-argument"
    finally:
        set_run_identity("", "")


def test_uden_koersel_og_uden_argumenter_staar_der_UKENDT():
    """Et kald uden for enhver koersel skal sige UKENDT — ikke gaette et run."""
    from core.services.run_autonomy_context import set_run_identity

    set_run_identity("", "")
    p = t.byg_payload("operator_bash", {"command": "ls"})
    assert p["run_id"] == t.UKENDT


# ── Fil-stien i payloaden (29/10-2026) ────────────────────────────────────
#
# `tool.completed` for `edit_file` var `{tool, status, run_id, tool_use_id}`
# og intet mere. Spoergsmaalet «skrev jeg til en fil jeg ikke havde laest?»
# kunne derfor ikke besvares bagud — praecis den maaling der skulle afgoere om
# en read-before-write-vagt var vaerd at bygge. Et event der ikke baerer det
# man vil maale goer maalingen umulig uden at nogen opdager det.

def test_fil_stien_staar_i_payloaden():
    p = t.byg_completed_payload(
        "edit_file", "ok", {"path": "relativ.py"}, {"path": "/abs/modul.py"}
    )
    assert p["path"] == "/abs/modul.py"


@pytest.mark.parametrize("tool", ["stage_edit_file", "stage_write_file"])
def test_staged_fil_sti_folger_med_i_completed_event(tool):
    p = t.byg_completed_payload(tool, "staged", {"path": "relative.py"}, {"path": "/abs/modul.py"})
    assert p["path"] == "/abs/modul.py"
    p = t.byg_completed_payload(tool, "error", {"path": "/abs/x.py"}, {"error": "nej"})
    assert p["path"] == "/abs/x.py"


def test_fejlet_skrivning_falder_tilbage_til_argumentet():
    """Et fejlet skrivningsforsoeg er netop det interessante — det maa ikke
    forsvinde ud af maalingen fordi resultatet mangler en sti."""
    p = t.byg_completed_payload(
        "write_file", "error", {"path": "/abs/x.py"}, {"error": "nej"}
    )
    assert p["path"] == "/abs/x.py"


def test_pre_read_kommer_med():
    p = t.byg_completed_payload(
        "edit_file", "ok", {"path": "/a.py"}, {"path": "/a.py"}, pre_read=False
    )
    assert p["pre_read"] is False


def test_pre_read_udelades_naar_ukendt():
    """Ukendt er ikke det samme som False — et manglende svar skal staa som
    manglende, ikke som «nej»."""
    p = t.byg_completed_payload("edit_file", "ok", {"path": "/a.py"}, {"path": "/a.py"})
    assert "pre_read" not in p


def test_shell_payload_faar_ingen_sti():
    """Stien hoerer til fil-vaerktoejerne; bash baerer kommandoen."""
    p = t.byg_completed_payload("bash", "ok", {"command": "ls"}, {"exit_code": 0})
    assert "path" not in p


def test_read_file_baerer_ogsaa_sti():
    p = t.byg_completed_payload(
        "read_file", "ok", {"path": "/a.py"}, {"path": "/a.py", "text": "x"}
    )
    assert p["path"] == "/a.py"


# ── EJEREN VAR ALDRIG UKENDT — DEN STOD I RUNNETS EGEN RAEKKE (4/11-2026) ──
#
# Maalt paa CT105: 647 af 5.491 `tool.invoked` (13 %) bar `user_id=UKENDT`,
# og alle 647 havde en AEGTE session (`chat-…`). Moenstret var pr. RUN: hele
# runs manglede ejeren, mens naboerne i samme session havde den.
#
# Men `visible_runs.user_id` stod rigtigt for begge slags runs — den skrives
# af samme `force_user_id` som binder workspace-konteksten. Svaret laa i en
# raekke vi ikke spurgte, mens taellingen meldte et hul der ikke var der.

def test_ejeren_hentes_fra_runnet_naar_konteksten_er_tom(monkeypatch, tmp_path):
    """Hverken args eller ContextVar har ejeren — men run-id'et er kendt."""
    import core.tools.tool_call_telemetry as t

    t._EJER_CACHE.clear()
    monkeypatch.setattr(t, "_ejer_fra_run", lambda rid: "bjorn" if rid == "visible-1" else "")
    monkeypatch.setattr("core.identity.workspace_context.current_user_id", lambda: "")
    monkeypatch.setattr("core.services.run_autonomy_context.current_run_id", lambda: "visible-1")

    ud = t.identitet({})
    assert ud["user_id"] == "bjorn", (
        "ejeren stod i runnets raekke og blev ikke hentet — taellingen melder "
        "et hul der ikke findes")
    assert ud["run_id"] == "visible-1"


def test_et_UKENDT_run_giver_stadig_UKENDT(monkeypatch):
    """Hullet skal stadig kunne SES. Opslaget maa ikke opfinde en ejer."""
    import core.tools.tool_call_telemetry as t

    t._EJER_CACHE.clear()
    monkeypatch.setattr(t, "_ejer_fra_run", lambda rid: "")
    monkeypatch.setattr("core.identity.workspace_context.current_user_id", lambda: "")
    monkeypatch.setattr("core.services.run_autonomy_context.current_run_id", lambda: "visible-ukendt")

    assert t.identitet({})["user_id"] == t.UKENDT


def test_argumenternes_ejer_vinder_over_opslaget(monkeypatch):
    """Opslaget er SIDSTE udvej — det maa aldrig overskrive en kendt ejer."""
    import core.tools.tool_call_telemetry as t

    t._EJER_CACHE.clear()
    monkeypatch.setattr(t, "_ejer_fra_run", lambda rid: "en-anden-bruger")
    ud = t.identitet({"_runtime_user_id": "bjorn", "_runtime_turn_id": "visible-1"})
    assert ud["user_id"] == "bjorn", "runnets raekke slog argumenternes ejer ihjel"


def test_opslaget_sker_EEN_gang_pr_run(monkeypatch):
    """Uden cachen koster hvert vaerktoejskald en forespoergsel."""
    import core.tools.tool_call_telemetry as t

    t._EJER_CACHE.clear()
    kald = {"n": 0}

    def _tael(run_id: str) -> str:
        kald["n"] += 1
        return "bjorn"

    monkeypatch.setattr(t, "_ejer_fra_run_uncached", _tael, raising=False)
    # Kald den RIGTIGE funktion, men med DB-laget talt.
    import core.runtime.db_core as db

    class _Row(dict):
        def __getitem__(self, k): return dict.__getitem__(self, k)

    class _Conn:
        def execute(self, *a, **k):
            kald["n"] += 1
            class _R:
                def fetchone(self_inner): return _Row(user_id="bjorn")
            return _R()
        def __enter__(self): return self
        def __exit__(self, *a): return False

    monkeypatch.setattr(db, "connect", lambda *a, **k: _Conn())
    assert t._ejer_fra_run("visible-9") == "bjorn"
    assert t._ejer_fra_run("visible-9") == "bjorn"
    assert kald["n"] == 1, "opslaget skete %d gange for samme run" % kald["n"]


def test_en_doed_DB_lader_hullet_staa(monkeypatch):
    """Self-safe: et fejlende opslag maa ikke vaelte et vaerktoejskald."""
    import core.runtime.db_core as db
    import core.tools.tool_call_telemetry as t

    t._EJER_CACHE.clear()

    def _sprael(*a, **k):
        raise RuntimeError("db nede")

    monkeypatch.setattr(db, "connect", _sprael)
    assert t._ejer_fra_run("visible-x") == ""


def test_et_run_der_ikke_findes_giver_TOM_ejer_ikke_et_gaet(monkeypatch):
    """Den farligste mutation: at lade opslaget DEFAULTE til en ejer.

    `UKENDT` er et aerligt hul man kan taelle. En opfundet ejer er baade et
    skjult hul OG en forkert raekke i enhver maaling der grupperer paa bruger
    — og modulet findes netop for at kunne skelne brugere.
    """
    import core.runtime.db_core as db
    import core.tools.tool_call_telemetry as t

    t._EJER_CACHE.clear()

    class _Conn:
        def execute(self, *a, **k):
            class _R:
                def fetchone(self_inner): return None      # runnet findes ikke
            return _R()
        def __enter__(self): return self
        def __exit__(self, *a): return False

    monkeypatch.setattr(db, "connect", lambda *a, **k: _Conn())
    assert t._ejer_fra_run("visible-findes-ikke") == "", (
        "opslaget opfandt en ejer for et run der ikke findes")


def test_en_raekke_med_tom_ejer_giver_ogsaa_tom(monkeypatch):
    """Et run UDEN ejer i raekken er stadig et hul — ikke en anledning til et gaet."""
    import core.runtime.db_core as db
    import core.tools.tool_call_telemetry as t

    t._EJER_CACHE.clear()

    class _Conn:
        def execute(self, *a, **k):
            class _R:
                def fetchone(self_inner): return {"user_id": ""}
            return _R()
        def __enter__(self): return self
        def __exit__(self, *a): return False

    monkeypatch.setattr(db, "connect", lambda *a, **k: _Conn())
    assert t._ejer_fra_run("visible-tom") == ""


# ── Verify-maalet i completed-eventet (17/11-2026) ────────────────────────
#
# `verify_file_contains` havde 187 events i `events` og NUL af dem bar en sti.
# Payloaden var `{tool, status, run_id, tool_use_id}`, saa R2-telemetriens
# udfaldsakse ikke kunne afgoere om en strict verify gjaldt netop den fil der
# blev muteret — den maalte kun tidslig naerhed. Testene her laaser at maalet
# nu staar i payloaden, OG at det staar i de grene hvor verifikationen fejlede.


def test_verify_file_contains_baerer_STIEN_i_completed_eventet():
    """Selve fejlen: reaktionen kunne ikke kobles til sin mutation."""
    p = t.byg_completed_payload(
        "verify_file_contains", "ok",
        {"path": "/tmp/a.md", "expected_substring": "hej"},
        {"status": "ok", "path": "/tmp/a.md", "found_substring": True},
    )
    assert p["path"] == "/tmp/a.md", "verify-eventet bar ingen sti — parringen er umulig"
    assert p["verify_expected"] == "hej"
    assert p["verify_found_substring"] is True


def test_stien_er_den_SAMME_noegle_som_mutationen_baerer():
    """Parringen sker paa `path`. Baerer de to events hver sin noegle, kan de
    ikke matches — uanset hvor praecise de ellers er."""
    mutation = t.byg_completed_payload(
        "write_file", "ok", {"path": "/tmp/a.md"}, {"status": "ok", "path": "/tmp/a.md"})
    verify = t.byg_completed_payload(
        "verify_file_contains", "ok",
        {"path": "/tmp/a.md", "expected_substring": "hej"},
        {"status": "ok", "path": "/tmp/a.md", "found_substring": True},
    )
    assert mutation["path"] == verify["path"] == "/tmp/a.md"


def test_verify_der_FEJLER_har_ogsaa_en_sti():
    """En verify der svarede `failed` er netop det interessante tilfaelde.
    Mangler stien her, forsvinder den daarlige halvdel ud af maalingen."""
    p = t.byg_completed_payload(
        "verify_file_contains", "failed",
        {"path": "/tmp/findes-ikke.md", "expected_substring": "x"},
        {"status": "failed", "path": "/tmp/findes-ikke.md", "reason": "file does not exist"},
    )
    assert p["path"] == "/tmp/findes-ikke.md"
    assert p["status"] == "failed"


def test_verify_uden_resultat_falder_tilbage_paa_ARGUMENTET():
    """`path is required` returnerer ingen `path` i resultatet. Argumentet er
    den aerlige kilde — ogsaa naar det er tomt."""
    p = t.byg_completed_payload(
        "verify_file_contains", "error",
        {"path": "/tmp/kun-i-argumentet.md"},
        {"status": "error", "error": "read failed"},
    )
    assert p["path"] == "/tmp/kun-i-argumentet.md"


def test_verify_service_active_baerer_UNITNAVNET():
    p = t.byg_completed_payload(
        "verify_service_active", "ok", {"name": "jarvis-api"},
        {"status": "ok", "service": "jarvis-api", "active": True},
    )
    assert p["verify_target"] == "jarvis-api"


def test_verify_endpoint_responds_baerer_URLEN():
    p = t.byg_completed_payload(
        "verify_endpoint_responds", "ok", {"url": "http://127.0.0.1:8080/health"},
        {"status": "ok", "url": "http://127.0.0.1:8080/health", "actual_status": 200},
    )
    assert p["verify_target"] == "http://127.0.0.1:8080/health"


def test_en_fejlet_endpoint_verify_har_ogsaa_et_maal():
    p = t.byg_completed_payload(
        "verify_endpoint_responds", "failed", {"url": "http://127.0.0.1:9/x"},
        {"status": "failed", "url": "http://127.0.0.1:9/x", "actual_status": None},
    )
    assert p["verify_target"] == "http://127.0.0.1:9/x"


def test_almindelige_vaerktoejer_faar_ikke_verify_felter():
    """Loeftningen maa ikke smitte: et bash-kald er ikke en verifikation."""
    p = t.byg_completed_payload("bash", "ok", {"command": "ls"}, {"status": "ok"})
    assert "verify_target" not in p
    assert "verify_expected" not in p
    assert "path" not in p

# ── Fejl-aarsagen (8/12-2026) ────────────────────────────────────────────────
# Maalt: `vis_widget` stod med 103 fejl af 311 kald, men completed-eventet bar
# kun `{tool, status, run_id, tool_use_id}`. Fejlene kunne taelles, ikke
# klassificeres. Samme fejlform som fil-stien (29/10) og verify-maalet
# (17/11) — begge dokumenteret i modulet selv.


def test_fejl_aarsagen_loeftes_op_i_eventet():
    """En fejl skal baere HVORFOR den fejlede, ikke kun AT den gjorde."""
    besked = "send et HTML-FRAGMENT uden <html>/<head>/<!doctype>"
    p = t.byg_completed_payload(
        "vis_widget", "error", {"html": "<html>x</html>"},
        {"status": "error", "error": besked},
    )
    assert p["status"] == "error"
    assert p["error"] == besked


def test_et_vellykket_kald_faar_ikke_error_feltet():
    """Feltet maa ikke smitte: et ok-kald har ingen aarsag at baere."""
    p = t.byg_completed_payload(
        "vis_widget", "ok", {"html": "<div>x</div>"},
        {"status": "ok", "error": ""},
    )
    assert "error" not in p


def test_en_accepteret_dispatch_taeller_som_succes():
    """`accepted` er varig modtagelse, ikke en fejl — samme graense som
    forbrugstaelleren bruger, saa de to maalinger ikke kan blive uenige."""
    p = t.byg_completed_payload(
        "Task", "accepted", {"description": "x"},
        {"status": "accepted", "error": "burde ikke staa her"},
    )
    assert "error" not in p


def test_aarsagen_klippes_ved_graensen():
    lang = "x" * 900
    p = t.byg_completed_payload(
        "vis_widget", "error", {}, {"status": "error", "error": lang}
    )
    assert len(p["error"]) == t.ERROR_GRAENSE


def test_fejl_aarsagen_redigeres_foer_den_gemmes():
    """300 tegn er en stoerrelsesgraense, ikke en sanitering (Bjoern 8/12-2026).

    En fejlbesked kan baere en noegle — fx naar et vaerktoej citerer den
    kommando eller det argument der fejlede. Redaktionen skal derfor koere
    FOER klipningen: en noegle der klippes midt i mister sit praefiks og
    undslipper dermed moenstret.
    """
    import core.tools.tool_call_telemetry as t

    hemmelig = "sk-ant-api03-" + "A" * 40
    p = t.byg_completed_payload(
        "bash", "error",
        {"command": "curl -H 'x-api-key: " + hemmelig + "'"},
        {"status": "error", "error": "kald fejlede med noegle " + hemmelig + " afvist"},
    )
    assert "error" in p
    assert hemmelig not in p["error"], "hemmeligheden stod urenset i eventet"
    assert "kald fejlede" in p["error"], "resten af aarsagen skal stadig staa der"


def test_en_noegle_der_staar_til_sidst_i_vinduet_overlever_ikke():
    """Klippes FOER redaktion, kan en noegle hvis praefiks ligger uden for
    vinduet staa tilbage som en ren vaerdi uden moenster at matche."""
    import core.tools.tool_call_telemetry as t

    hemmelig = "ghp_" + "B" * 36
    aarsag = "x" * 290 + " " + hemmelig
    p = t.byg_completed_payload("bash", "error", {}, {"status": "error", "error": aarsag})
    assert hemmelig not in p["error"]
