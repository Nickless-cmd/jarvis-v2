"""Indbakkens to-trins gate — Opgave 4 og 12 (rev3-kontrakten).

Rigtig sqlite, fordi tælleren er durabel og `UPDATE … WHERE status='aaben'` er
det der gør påmindelsen idempotent. En fake forbindelse kan ikke se nogen af dem.

Rev3: gaten kræver autentificeret scope OG bundne rækker med verificeret
kilde-autoritet (`inbox_binding.scoped_items` + `decision_for_item`). Fixturen
`inbox_db` bygger oven på `world` fra `tests/inbox_admission_support.py`.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest

from core.runtime import db_inbox
from core.services.inbox_gate import evaluer_inbox_mutation
from tests.inbox_admission_support import register, world

BJORN = "owner"
ANDEN = "other"


@pytest.fixture
def inbox_db(world, monkeypatch):
    """Autentificeret owner-scope + bundne poster i den isolerede runtime."""
    from core.identity.workspace_context import reset_context, set_context
    from core.services import (
        chat_sessions,
        inbox_binding,
        inbox_source_adapters,
        inbox_state,
    )

    _, storage, binding, a, _b, state, add = world
    monkeypatch.setattr(inbox_binding, "canonical_owner", lambda v: str(v or "").strip())
    actual_adapter = inbox_source_adapters.adapter
    monkeypatch.setattr(
        inbox_source_adapters,
        "adapter",
        lambda kind: None if kind == "self_wakeup" else actual_adapter(kind),
    )
    monkeypatch.setattr(inbox_state, "_luk_kilden", lambda row: {"status": "ok"})

    # Opret en separat session for ANDEN (`other`) så bruger-isolation kan
    # måles i begge brugeres egne autentificerede scopes.
    tok_other = set_context(workspace_name=ANDEN, user_id=ANDEN, role="member")
    try:
        other_sid = chat_sessions.create_chat_session(kind="chat")["id"]
    finally:
        reset_context(tok_other)

    token = set_context(workspace_name=BJORN, user_id=BJORN, role="owner", session_id=a)
    sessions = {BJORN: a, ANDEN: other_sid}

    def post(
        bruger: str = BJORN,
        id: str = "wake-49b89a51de",
        *,
        kind: str = "self_wakeup",
        ejer: str = db_inbox.EJER_JARVIS,
        kraever_handling: bool = True,
        beskrivelse: str = "foelg op paa Michelles brief",
        bloker: bool = False,
        due_at: str = "",
        expires_at: str = "",
        active: bool = True,
        occurrence: str = "1",
    ) -> dict:
        """En bundet post i `bruger`s scope: som standard verificeret Jarvis, åben, handlingskrævende."""
        sid = sessions[bruger]
        if bruger == BJORN:
            auth = add(
                kind,
                sid=sid,
                source=id,
                occurrence=occurrence,
                due_at=due_at,
                expires_at=expires_at,
                active=active,
            )
        else:
            scope = binding._session_scope(bruger, sid)
            assert scope is not None
            auth = binding.SourceAuthority(
                scope,
                kind,
                id,
                occurrence,
                "booking:verified",
                1,
                wake_allowed=True,
                lineage="local:origin-run",
                due_at=due_at,
                expires_at=expires_at,
                active=active,
            )
            state[(id, occurrence)] = auth
            resolver = state.get("resolver")
            if resolver is None:
                resolver = lambda source, occ: state.get((source, occ))
                state["resolver"] = resolver
            binding.register_source_authority(kind, resolver)

        row = register(world, auth)["post"]
        with storage.connect() as conn:
            conn.execute(
                "UPDATE inbox_items "
                "SET kraever_handling=?, verificeret_ejer=?, beskrivelse=?, bloker=? "
                "WHERE bruger_id=? AND kilde_id=?",
                (
                    1 if kraever_handling else 0,
                    ejer,
                    beskrivelse,
                    1 if bloker else 0,
                    bruger,
                    row["id"],
                ),
            )
        fresh = db_inbox.hent(bruger_id=bruger, kilde_id=row["id"])
        assert fresh is not None
        fresh["_auth"] = auth
        return fresh

    yield {
        "world": world,
        "state": state,
        "sessions": sessions,
        "post": post,
    }
    reset_context(token)


def _lever_paamindelse(post: dict, tur: str):
    r = db_inbox.noter_paamindelse(
        bruger_id=post["bruger_id"], kilde_id=post["id"], tur=tur,
    )
    assert r["status"] == "ok", r


# ── Trin 1: to leverede påmindelser før en mutation nægtes ──────────────────

def test_to_leverede_paamindelser_foer_mutation_naegtes(inbox_db):
    """Spec'ens egen test, og hele to-trins-formen i én.

    Tre ægte mutationer i tre ture: første påminder, anden påminder, tredje nægter.
    """
    post = inbox_db["post"](id="wake-49b89a51de")
    foerste = evaluer_inbox_mutation(BJORN, "edit_file", tur="t1")
    assert foerste["blokeret"] is False and foerste["varsel"] != ""
    anden = evaluer_inbox_mutation(BJORN, "edit_file", tur="t2")
    assert anden["blokeret"] is False and anden["varsel"] != ""
    assert db_inbox.hent(bruger_id=BJORN, kilde_id=post["id"])["paamindelser"] == 2
    v = evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")
    assert v["blokeret"] is True
    assert post["id"] in v["poster"]


def test_taersklen_rammes_PRAECIS_ved_antallet_ikke_foer(inbox_db):
    """Grænsen selv. Med tærskel 2 skal ÉN påmindelse ikke blokere — ellers er
    to-trins-formen kollapset til øjeblikkelig blokering, og det var præcis den
    vurdering Bjørns ord afviste."""
    post = inbox_db["post"](id="wake-g")
    _lever_paamindelse(post, tur="t1")
    assert db_inbox.hent(bruger_id=BJORN, kilde_id=post["id"])["paamindelser"] == 1
    assert evaluer_inbox_mutation(BJORN, "edit_file", tur="t2")["blokeret"] is False
    # Kaldet ovenfor leverede selv paamindelse nr. 2.
    assert db_inbox.hent(bruger_id=BJORN, kilde_id=post["id"])["paamindelser"] == 2
    assert evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")["blokeret"] is True


def test_naegtelsen_NAVNGIVER_posten(inbox_db):
    """En blokering uden en adresse er en blokering man ikke kan rette."""
    post = inbox_db["post"](id="wake-abc", beskrivelse="foelg op paa brief")
    _lever_paamindelse(post, "t1")
    _lever_paamindelse(post, "t2")
    v = evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")
    assert post["id"] in v["varsel"]
    assert "foelg op paa brief" in v["varsel"]
    assert "inbox_done" in v["varsel"] and "inbox_drop" in v["varsel"]


def test_trin_1_paaminder_og_TAELLER_i_samme_greb(inbox_db):
    """«Tæl kun når påmindelsen faktisk blev leveret til modellen.» Tælles der
    når gaten blev SPURGT, ville en mutation der aldrig nåede modellen kunne
    tælle sig op til blokeringen."""
    post = inbox_db["post"](id="wake-t")
    v = evaluer_inbox_mutation(BJORN, "edit_file", tur="t1")
    assert v["blokeret"] is False
    assert v["poster"] == [post["id"]]
    from core.services.visible_run_guard_notices import SYSTEM_MAERKE
    assert SYSTEM_MAERKE in v["varsel"]
    assert db_inbox.hent(bruger_id=BJORN, kilde_id=post["id"])["paamindelser"] == 1


def test_trin_1_fyrer_IKKE_i_hver_runde_af_samme_tur(inbox_db):
    """Uden tur-nøglen kunne én tur med mange mutationer tælle sig op til
    tærsklen alene og springe hele den høflige anmodning over — præcis den støj
    R2 blev kritiseret for."""
    post = inbox_db["post"](id="wake-r")
    a = evaluer_inbox_mutation(BJORN, "edit_file", tur="SAMME")
    b = evaluer_inbox_mutation(BJORN, "write_file", tur="SAMME")
    c = evaluer_inbox_mutation(BJORN, "edit_file", tur="SAMME")
    assert a["varsel"] != ""
    assert b["varsel"] == "" and c["varsel"] == "", "varslet gentages i samme tur"
    assert all(x["blokeret"] is False for x in (a, b, c))
    assert db_inbox.hent(bruger_id=BJORN, kilde_id=post["id"])["paamindelser"] == 1


# ── Trin 2: huset og andre brugere kan IKKE nægte ───────────────────────────

def test_husets_post_naegter_IKKE_selv_med_mange_paamindelser(inbox_db):
    """«Huset kan informere, men ikke kræve.» Dobbelt værn: `kraever_handling`
    sættes falsk ved registrering, OG gaten kræver ejer == jarvis her. Et
    FEJLMÆRKET `kraever_handling` i basen må ikke alene kunne gate."""
    p = inbox_db["post"](id="d-1", ejer=db_inbox.EJER_HUSET, kraever_handling=True)
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    assert evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")["blokeret"] is False


def test_en_UKENDT_ejer_naegter_aldrig(inbox_db):
    """«[ukendt] er aldrig blokerende.» Kunne den gate, ville man kunne opnå en
    blokering ved at gøre proveniensen utydelig."""
    p = inbox_db["post"](id="u-1", ejer=db_inbox.EJER_UKENDT, kraever_handling=True)
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    assert evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")["blokeret"] is False


def test_en_ANDEN_brugers_poster_naegter_ikke_mine(inbox_db):
    from core.identity.workspace_context import reset_context, set_context

    p = inbox_db["post"](bruger=ANDEN, id="wake-andens")
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    # I BJORN's (owner) autentificerede scope blokerer ANDENs post ikke.
    assert evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")["blokeret"] is False
    # Skifter vi til ANDENs eget autentificerede scope, blokerer posten ham selv.
    tok = set_context(
        workspace_name=ANDEN,
        user_id=ANDEN,
        role="member",
        session_id=inbox_db["sessions"][ANDEN],
    )
    try:
        assert evaluer_inbox_mutation(ANDEN, "edit_file", tur="t4")["blokeret"] is True
    finally:
        reset_context(tok)


def test_UDEN_bruger_blokeres_intet(inbox_db):
    """En ubundet kontekst (scripts, daemoner) må ikke kunne låse sig selv ude
    af en flade den ikke har poster i."""
    p = inbox_db["post"]()
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    assert evaluer_inbox_mutation("", "edit_file", tur="t3")["blokeret"] is False


# ── Trin 3: læsninger og transport-uafhængig klassifikation ─────────────────

def test_LAESE_vaerktoejer_slipper_altid_igennem(inbox_db):
    """Han skal kunne komme fri. Blokeredes læsninger/recovery, kunne han ikke
    engang kalde `inbox` for at se hvad der blokerer.

    rev3-ændring: `inbox_gate_effect.applicable_mutation` er fail-closed for
    ukendte værktøjseffekter (`_udled_effekt(name) != READ_ONLY`), så kun
    kurerede READ_ONLY-værktøjer (`read_file`, `grep`, `find_files`) og
    recovery-værktøjer (`inbox`, `inbox_ack`, `inbox_done`, `inbox_drop`)
    slipper igennem — ikke ukendte navne som `list_self_wakeups`/`grep_files`.
    """
    p = inbox_db["post"]()
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    for navn in ("read_file", "grep", "find_files",
                 "inbox", "inbox_ack", "inbox_done", "inbox_drop"):
        v = evaluer_inbox_mutation(BJORN, navn, tur="t3")
        assert v["blokeret"] is False, f"{navn} blev naegtet"


def test_BAGDOERENE_slipper_igennem(inbox_db):
    """rev3-ændring: transport-bagdøren (`grund == 'bagdoer'`) er fjernet i rev3.

    En bevist blokerende post må ikke kunne omgås ved at skifte transport
    (`bash_session_run`, `bash_session_start`, `operator_bash_session_run` med
    muterende kommando nægtes på lige fod med `bash`), mens sikre læsekommandoer
    over shell-sessioner fortsat slipper igennem (se også `test_inbox_gate_scope.py`).
    """
    p = inbox_db["post"]()
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    for navn in ("bash_session_run", "bash_session_start",
                 "operator_bash_session_run"):
        v = evaluer_inbox_mutation(BJORN, navn, {"command": "rm -rf x"}, tur="t3")
        assert v["blokeret"] is True, f"muterende {navn} slap igennem i rev3"
        assert p["id"] in v["poster"]
    for navn in ("bash_session_run", "operator_bash_session_run"):
        v = evaluer_inbox_mutation(BJORN, navn, {"command": "ls /fixture"}, tur="t3")
        assert v["blokeret"] is False, f"sikker laesning paa {navn} blev naegtet"


def test_UDGAAENDE_til_en_ANDEN_bruger_slipper_igennem(inbox_db):
    """12/10-2026 (Bjørn: «den skal være undtaget»).

    En post i ejerens indbakke må ikke lamme udgående DM til andre mennesker.
    """
    p = inbox_db["post"]()
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    v = evaluer_inbox_mutation(
        BJORN, "send_discord_dm", {"recipient": "Michelle", "content": "hej"},
        tur="t3")
    assert v["blokeret"] is False, "DM til en anden bruger blev naegtet"
    assert v["grund"] == "udgaaende til en anden bruger"


def test_UDGAAENDE_til_BJOERN_SELV_naegtes_stadig(inbox_db):
    """Grænsen er `recipient`. Er den tom, er modtageren ejeren selv
    (`send_dm_to_owner`) — og så gælder gaten uændret."""
    p = inbox_db["post"]()
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    for args in ({}, {"content": "hej"}, {"recipient": "  "}):
        v = evaluer_inbox_mutation(BJORN, "send_discord_dm", args, tur="t3")
        assert v["blokeret"] is True, f"DM til ejeren slap igennem med {args!r}"


def test_undtagelsen_rammer_KUN_send_discord_dm(inbox_db):
    """En anden mutation med et `recipient`-felt må ikke snige sig med."""
    p = inbox_db["post"]()
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    v = evaluer_inbox_mutation(
        BJORN, "edit_file", {"recipient": "Michelle", "path": "/tmp/x"},
        tur="t3")
    assert v["blokeret"] is True


def test_et_ikke_muterende_SHELL_kald_naegtes_ikke(inbox_db):
    """Et `grep` gennem bash er ikke en mutation."""
    p = inbox_db["post"]()
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    v = evaluer_inbox_mutation(BJORN, "bash", {"command": "grep -rn x ."}, tur="t3")
    assert v["blokeret"] is False


# ── Opgave 12: det ÆGTE navn OG de ægte argumenter ──────────────────────────

def test_et_INDPAKKET_muterende_shell_kald_naegtes(inbox_db):
    """Et indpakket kald bærer transport-navnet `call_loaded_tool`, og dets
    `command` ligger i de INDRE argumenter. Begge dele skal pakkes ud."""
    from core.tools.kaldt_vaerktoej import KALD_NAVN
    p = inbox_db["post"]()
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    v = evaluer_inbox_mutation(
        BJORN, KALD_NAVN,
        {"navn": "bash", "argumenter": {"command": "rm -rf /tmp/x"}}, tur="t3")
    assert v["blokeret"] is True, "et indpakket muterende shell-kald slap igennem"
    assert "bash" in v["varsel"], "naegtelsen navngav transport-navnet"


def test_et_INDPAKKET_laese_kald_slipper_igennem(inbox_db):
    """Modprøven: udpakningen må ikke gøre alt til en mutation."""
    from core.tools.kaldt_vaerktoej import KALD_NAVN
    p = inbox_db["post"]()
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    v = evaluer_inbox_mutation(
        BJORN, KALD_NAVN, {"navn": "read_file", "argumenter": {"path": "x"}},
        tur="t3")
    assert v["blokeret"] is False


def test_et_indpakket_kald_UDEN_indre_navn_bliver_staaende(inbox_db):
    """`pak_ud` returnerer dispatcher-navnet uændret når der ikke er et brugbart
    indre navn — gaten må ikke lave sit eget gæt.

    rev3-ændring: fordi `applicable_mutation` er fail-closed på ukendte effekter
    (`_udled_effekt('call_loaded_tool') == 'unknown' != READ_ONLY`), nægtes et
    uudpakkeligt `call_loaded_tool` nu under en aktiv blokering — og nægtelsen
    navngiver selve `KALD_NAVN` (ikke et gættet indre navn).
    """
    from core.tools.kaldt_vaerktoej import KALD_NAVN
    p = inbox_db["post"]()
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    for args in ({}, {"navn": ""}, {"navn": KALD_NAVN}, {"navn": None}):
        v = evaluer_inbox_mutation(BJORN, KALD_NAVN, args, tur="t3")
        assert v["blokeret"] is True, f"ukendt effekt for {args} slap forbi aktiv blok"
        assert KALD_NAVN in v["varsel"]


def test_udpakningen_defineres_kun_EET_sted(inbox_db):
    """Vagt mod at reglen gentages (Opgave 12 trin 6)."""
    import ast
    import pathlib
    træ = ast.parse(pathlib.Path("core/services/inbox_gate.py").read_text())
    for n in ast.walk(træ):
        if isinstance(n, ast.FunctionDef):
            assert "pak_ud" not in n.name, "inbox_gate definerer sin egen udpakning"
        if isinstance(n, ast.Assign):
            kilde = ast.unparse(n)
            assert '"navn"' not in kilde or "pak_ud" in kilde, \
                f"inbox_gate laeser det indre navn selv: {kilde[:60]}"


# ── Trin 4: kun done/drop frigiver ──────────────────────────────────────────

def test_R2_5_readback_og_timeout_frigiver_IKKE_inbox_blokken(inbox_db):
    """R2.5's `_blok` frigives ved første readback eller efter 10 minutter.
    Begge er forkert livscyklus her: posten er stadig åben."""
    p = inbox_db["post"](id="wake-fri")
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    assert evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")["blokeret"] is True
    from core.services import r2_5_haandhaevelse as r25
    r25.nulstil()                      # R2.5's egen blok lukkes helt
    assert evaluer_inbox_mutation(BJORN, "edit_file", tur="t4")["blokeret"] is True
    # Og et blik paa indbakken frigiver heller ikke.
    evaluer_inbox_mutation(BJORN, "inbox", tur="t5")
    assert evaluer_inbox_mutation(BJORN, "edit_file", tur="t6")["blokeret"] is True


def test_done_frigiver_i_SAMME_greb(inbox_db):
    from core.services import inbox_state
    p = inbox_db["post"](id="wake-d")
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    assert evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")["blokeret"] is True
    assert inbox_state.done(BJORN, p["id"])["status"] == "ok"
    assert evaluer_inbox_mutation(BJORN, "edit_file", tur="t4")["blokeret"] is False


def test_drop_frigiver_ogsaa(inbox_db):
    from core.services import inbox_state
    p = inbox_db["post"](id="wake-dr")
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    assert inbox_state.drop(BJORN, p["id"], "ikke relevant")["status"] == "ok"
    assert evaluer_inbox_mutation(BJORN, "edit_file", tur="t5")["blokeret"] is False


def test_EN_af_TO_poster_lukket_blokerer_stadig(inbox_db):
    """«Hver handlingskrævende post skal lukkes.» Frigav én lukning det hele,
    kunne man slippe fri ved at afgøre den nemmeste."""
    from core.services import inbox_state
    poster = []
    for i in (1, 2):
        p = inbox_db["post"](id=f"job-{i}", beskrivelse=f"nr {i}")
        _lever_paamindelse(p, "t1")
        _lever_paamindelse(p, "t2")
        poster.append(p)
    assert inbox_state.done(BJORN, poster[0]["id"])["status"] == "ok"
    v = evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")
    assert v["blokeret"] is True
    assert v["poster"] == [poster[1]["id"]]


# ── Kontakt og fail-open ────────────────────────────────────────────────────

def test_kontakten_slukker_BEGGE_trin(inbox_db):
    """En gate der skærer skal kunne slukkes uden et deploy."""
    p = inbox_db["post"]()
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    from core.runtime import settings as st
    with patch.object(st, "load_settings",
                      return_value=type("S", (), {"inbox_gate_enabled": False})()):
        v = evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")
    assert v["blokeret"] is False and v["varsel"] == ""
    assert v["grund"] == "kontakt slukket"


def test_TAERSKLEN_kommer_fra_settings_og_er_mindst_1(inbox_db):
    """2 er et startpunkt, ikke en måling. Står tærsklen hårdkodet, kan Opgave
    7 ikke flytte den — og `max(1, …)` findes fordi 0 ville betyde «bloker
    straks», altså præcis den form Bjørn afviste."""
    from core.runtime import settings as st

    def _med(vaerdi, navn, tur):
        for gammel in db_inbox.liste(bruger_id=BJORN):
            db_inbox.afgoer(bruger_id=BJORN, kilde_id=gammel["id"],
                            ny_status=db_inbox.STATUS_DROP, grund="ryd foer sag")
        inbox_db["post"](id=navn)
        with patch.object(st, "load_settings", return_value=type(
                "S", (), {"inbox_gate_enabled": True,
                          "inbox_paamindelser_foer_blok": vaerdi})()):
            return evaluer_inbox_mutation(BJORN, "edit_file", tur=tur)

    for vaerdi in (0, -3):
        v = _med(vaerdi, f"wake-nul{vaerdi}", f"t{vaerdi}")
        assert v["blokeret"] is False, \
            f"taerskel {vaerdi} blokerede med NUL paamindelser: {v}"
        assert v["varsel"] != "", "den hoeflige anmodning blev sprunget over"

    assert _med(1, "wake-s", "t-a")["blokeret"] is False   # leverer nr. 1
    with patch.object(st, "load_settings", return_value=type(
            "S", (), {"inbox_gate_enabled": True,
                      "inbox_paamindelser_foer_blok": 1})()):
        assert evaluer_inbox_mutation(BJORN, "edit_file", tur="t-b")["blokeret"] is True
    with patch.object(st, "load_settings", return_value=type(
            "S", (), {"inbox_gate_enabled": True,
                      "inbox_paamindelser_foer_blok": 5})()):
        assert evaluer_inbox_mutation(BJORN, "edit_file", tur="t-c")["blokeret"] is False


def test_en_DB_FEJL_slipper_mutationen_igennem(inbox_db, monkeypatch):
    """Fail-open, synligt. En mutation må ikke blokeres på et gæt.

    rev3-ændring: `_gatende_poster` læser via `inbox_binding.scoped_items`
    (`db_inbox.connect`), ikke `db_inbox.liste`, og rapporterer fejl med
    `coverage='unknown'` og `grund='unknown: ...'` frem for `'fail-open'`.
    """
    p = inbox_db["post"]()
    _lever_paamindelse(p, "t1")
    _lever_paamindelse(p, "t2")
    monkeypatch.setattr(db_inbox, "connect",
                        lambda: (_ for _ in ()).throw(RuntimeError("db nede")))
    v = evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")
    assert v["blokeret"] is False
    assert v.get("coverage") == "unknown"
    assert "unknown" in v["grund"]


def test_fail_open_og_TOM_indbakke_er_IKKE_samme_svar(inbox_db, monkeypatch):
    """`None` og `[]` må ikke mappes sammen: blev de ét, ville en DB-fejl se ud
    som en ren indbakke, og gaten var tavst slukket."""
    tom = evaluer_inbox_mutation(BJORN, "edit_file", tur="t1")
    monkeypatch.setattr(db_inbox, "connect",
                        lambda: (_ for _ in ()).throw(RuntimeError("nede")))
    fejl = evaluer_inbox_mutation(BJORN, "edit_file", tur="t2")
    assert tom["grund"] == "intet venter"
    assert fejl["grund"] != tom["grund"]
    assert fejl.get("coverage") == "unknown"


def test_varslet_baerer_system_maerkningen(inbox_db):
    """Stående regel fra Bjørn: alt der ikke er skrevet fra hans composer SKAL
    bære en kilde-mærkning som eksplicit forbyder at læse den som samtykke."""
    from core.services.visible_run_guard_notices import SYSTEM_MAERKE
    inbox_db["post"]()
    v = evaluer_inbox_mutation(BJORN, "edit_file", tur="t1")
    assert SYSTEM_MAERKE in v["varsel"], "varslet baerer ikke husets systemmaerke"
    for krav in ("IKKE en besked fra brugeren", "samtykke"):
        assert krav in v["varsel"], f"varslet mangler: {krav}"


def test_sporets_familier_ER_registrerede(inbox_db):
    """Hele Opgave 7's måling hænger på at `inbox` og `inbox_gate` er tilladte
    event-familier og kan publiceres."""
    from core.eventbus.bus import event_bus
    from core.eventbus.events import ALLOWED_EVENT_FAMILIES
    for familie in ("inbox", "inbox_gate"):
        assert familie in ALLOWED_EVENT_FAMILIES, \
            f"{familie} er ikke registreret — sporet publicerer i tavshed"
    for kind in ("inbox.registreret", "inbox.afgjort", "inbox_gate.reminded",
                 "inbox_gate.blocked", "inbox_gate.fail_open"):
        event_bus.publish(kind, {"bruger_id": BJORN, "poster": ["t"]})


def test_spor_der_fejler_vaelter_IKKE_gaten(inbox_db, monkeypatch):
    """Telemetrien må aldrig vælte beslutningen. `_spor` selv fanger; en patch
    der kaster beviser at `_spor`s egen except er vagten."""
    import core.services.inbox_gate as ig
    inbox_db["post"]()
    monkeypatch.setattr(ig, "_spor",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("bus nede")))
    with pytest.raises(RuntimeError):
        ig.evaluer_inbox_mutation(BJORN, "edit_file", tur="t1")


def test_en_DOED_eventbus_stopper_ikke_gaten(inbox_db, monkeypatch):
    """Med den ægte `_spor` og en bus der kaster, skal gaten svare normalt."""
    import core.services.inbox_gate as ig
    from core.eventbus.bus import event_bus
    inbox_db["post"]()
    monkeypatch.setattr(event_bus, "publish",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("nede")))
    v = ig.evaluer_inbox_mutation(BJORN, "edit_file", tur="t1")
    assert v["blokeret"] is False
    assert v["varsel"] != "", "en doed bus slugte paamindelsen"


# ── En PLANLAGT vækning venter ikke på nogen ───────────────────────────────

def test_en_PLANLAGT_vaekning_gater_IKKE(inbox_db):
    """En fremtidig (`due_at > now`) vækning pålægger ikke en aktuel
    afhængighed — heller ikke når påmindelserne er brugt op.

    rev3-ændring: planlagt/forfalden status afgøres af `SourceAuthority.due_at`
    via `inbox_binding.decision_for_item`, ikke `inbox_view._aegte_vaekninger`.
    """
    post = inbox_db["post"](
        id="wake-planlagt",
        due_at=(datetime.now(UTC) + timedelta(hours=1)).isoformat(),
    )
    _lever_paamindelse(post, "t1")
    _lever_paamindelse(post, "t2")
    assert db_inbox.hent(bruger_id=BJORN, kilde_id=post["id"])["paamindelser"] == 2
    v = evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")
    assert v["blokeret"] is False, v


def test_en_FYRET_vaekning_gater_STADIG(inbox_db):
    """Den anden halvdel: en forfalden/fyret vækning (`due_at <= now`, aktiv
    kilde-autoritet) venter faktisk på ham og gater stadig."""
    post = inbox_db["post"](
        id="wake-fyret",
        due_at=(datetime.now(UTC) - timedelta(minutes=5)).isoformat(),
    )
    _lever_paamindelse(post, "t1")
    _lever_paamindelse(post, "t2")
    v = evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")
    assert v["blokeret"] is True, v
    assert post["id"] in v["poster"]


def test_en_vaekning_uden_foraeldre_gater_som_foer(inbox_db):
    """rev3-ændring: en post hvis kilde-autoritet mangler (forældreløs/ubundet)
    MÅ IKKE gate i rev3. `scoped_items` markerer den som `unresolved`
    (`status='partial'`), og `_gatende_poster` falder åbent med
    `coverage='unknown'` i stedet for at blokere på uverificeret proveniens."""
    post = inbox_db["post"](id="wake-uden-kilde")
    _lever_paamindelse(post, "t1")
    _lever_paamindelse(post, "t2")
    auth = post["_auth"]
    inbox_db["state"].pop((auth.source_id, auth.occurrence_id), None)
    v = evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")
    assert v["blokeret"] is False, v
    assert v.get("coverage") == "unknown"


# ── Opgave 8's FORBINDELSE: en udløbet post gater ikke (5/10-2026) ───────────

def test_en_UDLOEBET_post_gater_IKKE_selv_om_raekken_staar_aaben(inbox_db):
    """Den beregnede tilstand skal bide i gaten, ikke kun i fejeren.

    Rækken står bevidst stadig `aaben` i basen — fejeren har IKKE kørt. Det er
    den beregnede tilstand alene der skal holde posten fra at nægte.
    """
    post = inbox_db["post"](id="wake-udloebet")
    _lever_paamindelse(post, "t1")
    _lever_paamindelse(post, "t2")
    assert evaluer_inbox_mutation(BJORN, "edit_file", tur="t3")["blokeret"] is True

    db_inbox.saet_udloeb(
        bruger_id=BJORN, kilde_id=post["id"],
        expires_at=(datetime.now(UTC) - timedelta(minutes=1)).isoformat())
    assert db_inbox.hent(bruger_id=BJORN,
                         kilde_id=post["id"])["status"] == db_inbox.STATUS_AABEN

    v = evaluer_inbox_mutation(BJORN, "edit_file", tur="t4")
    assert v["blokeret"] is False, v
    # ... og posten kan stadig LÆSES. Udløb er en tilstand, ikke en sletning.
    p = db_inbox.hent(bruger_id=BJORN, kilde_id=post["id"])
    assert p is not None and p["kraever_handling"] is False


# ── Agent-kvitterings-gaten: rev3-kontrakten for recovery-værktøj ─────────────

def _gate_med_en_ukvitteret_agent(monkeypatch):
    """Sæt gaten i tilstanden med én ukvitteret afsluttet agent."""
    import core.services.inbox_gate as ig
    import core.services.operator_channel as oc
    monkeypatch.setattr(oc, "er_agent_koersel", lambda: False)
    monkeypatch.setattr(ig, "_ukvitterede_fejlede_agenter",
                        lambda _b: ["asg-ukvitteret"])


def test_agent_kvittering_blokerer_NAAR_flugtvejen_findes(inbox_db, monkeypatch):
    """Første halvdel: findes recovery-værktøjet (`inbox_ack`), gælder nægtelsen
    på en muterende shell-kommando."""
    import core.services.inbox_gate as ig
    _gate_med_en_ukvitteret_agent(monkeypatch)
    monkeypatch.setattr(ig, "_flugtvej_findes", lambda: True)
    v = evaluer_inbox_mutation(BJORN, "bash", {"command": "rm -rf /tmp/x"}, tur="t1")
    assert v["blokeret"] is True, v
    assert v["status"] == "blocked"
    assert "asg-ukvitteret" in v["poster"]


def test_agent_kvittering_slipper_NAAR_flugtvejen_mangler(inbox_db, monkeypatch):
    """rev3-ændring: manglende recovery-værktøj (`inbox_ack`) frigiver ALDRIG
    blokeringen. Gaten returnerer `blokeret=True` med typet status
    `missing_recovery_tool` og `missing_tool='inbox_ack'`."""
    import core.services.inbox_gate as ig
    _gate_med_en_ukvitteret_agent(monkeypatch)
    monkeypatch.setattr(ig, "_flugtvej_findes", lambda: False)
    v = evaluer_inbox_mutation(BJORN, "bash", {"command": "rm -rf /tmp/x"}, tur="t2")
    assert v["blokeret"] is True, v
    assert v["status"] == "missing_recovery_tool"
    assert v["missing_tool"] == "inbox_ack"
    assert "asg-ukvitteret" in v["poster"]


def test_flugtvejen_ER_i_code_scope_for_owner():
    """Porten skal annoncere den vej ud som gaten selv henviser til."""
    from core.tools.tool_scoping import is_tool_allowed
    assert is_tool_allowed(role="owner", scope="code", name="inbox_ack")
    assert is_tool_allowed(role="owner", scope="code", name="bash_session_run")
    assert is_tool_allowed(role="owner", scope="code", name="bash_session_open")
    # ... og et medlem må ALDRIG få container-shellen: samme familie som `bash`.
    assert not is_tool_allowed(role="member", scope="code", name="bash_session_run")
