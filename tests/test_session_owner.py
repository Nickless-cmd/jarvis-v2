"""Kanonisk ejeridentitet ved session-persistens — én invariant for alle producenter af `chat_sessions` (24/12-2026).

Målt: en ny webklient-session fik Bjørns Discord-id som `owner_user_id` (matcher ingen `users.user_id`), og 205 routine-sessioner blev
oprettet med tom ejer. Testene her prøver invarianten selv (marker `strikt_session_ejer`); resten af suiten lader id'et gå uændret igennem,
fordi testmiljøet ikke har et brugerregister.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from core.services import session_owner as so

pytestmark = pytest.mark.strikt_session_ejer

KANON = "kanon-bjorn"
KORT = {"discord-bjorn": KANON, KANON: KANON}   # eksternt id → kanonisk; kanonisk → sig selv


@pytest.fixture()
def register(monkeypatch):
    """Det rigtige resolver-kald (`inbox_identity.kanonisk_ejer` → `resolve_canonical_identity`) mod et lille, kontrolleret register."""
    import core.services.inbox_identity as ii
    kort = dict(KORT)
    monkeypatch.setattr(ii, "resolve_canonical_identity", lambda t: kort.get(str(t)))
    ii.ryd_cache()
    return kort


def _ejer_i_db(session_id: str) -> str | None:
    from core.runtime.db_core import connect
    with connect() as conn:
        r = conn.execute("SELECT owner_user_id FROM chat_sessions WHERE session_id=?", (session_id,)).fetchone()
    return None if r is None else str(r[0])


@pytest.fixture()
def bruger():
    from core.identity.workspace_context import reset_context, set_context
    tokens = []

    def saet(user_id: str):
        tokens.append(set_context(workspace_name="bjorn", user_id=user_id, role="owner"))
    yield saet
    for t in reversed(tokens):
        reset_context(t)


# ---- selve funktionen ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("raa,forventet", [("discord-bjorn", KANON), (KANON, KANON), ("  discord-bjorn  ", KANON)])
def test_ekstern_og_kanonisk_identitet_opløses_til_det_kanoniske_id(register, raa, forventet):
    assert so.kanonisk_session_ejer(raa) == forventet


@pytest.mark.parametrize("raa,aarsag", [("", "tom"), (None, "tom"), ("   ", "tom"), ("ukendt-ekstern", "ukendt_eller_tvetydig")])
def test_tom_og_ukendt_identitet_afvises(register, raa, aarsag):
    with pytest.raises(so.SessionEjerAfvist) as e:
        so.kanonisk_session_ejer(raa)
    assert e.value.aarsag == aarsag


def test_tvetydig_identitet_afvises_ogsaa_naar_systemtilladelse_er_givet(monkeypatch):
    import core.services.inbox_identity as ii
    monkeypatch.setattr(ii, "resolve_canonical_identity", lambda t: None)   # resolveren siger «ikke præcis én»
    ii.ryd_cache()
    with pytest.raises(so.SessionEjerAfvist):
        so.kanonisk_session_ejer("dublet-id", tillad_system=True)


def test_resolverfejl_afviser_fail_closed(monkeypatch):
    import core.services.inbox_identity as ii

    def brudt(_t):
        raise RuntimeError("brugertabellen er nede")
    monkeypatch.setattr(ii, "resolve_canonical_identity", brudt)
    ii.ryd_cache()
    with pytest.raises(so.SessionEjerAfvist):
        so.kanonisk_session_ejer("discord-bjorn")


def test_system_identitet_bevares_kun_naar_producenten_beder_om_det(register):
    assert so.kanonisk_session_ejer("system", tillad_system=True) == "system"
    with pytest.raises(so.SessionEjerAfvist):
        so.kanonisk_session_ejer("system")
    with pytest.raises(so.SessionEjerAfvist):                       # en tilfældig streng bliver aldrig en system-identitet
        so.kanonisk_session_ejer("systemx", tillad_system=True)


def test_afgoerelsen_er_frisk_ved_hvert_kald_ingen_cache(register):
    assert so.kanonisk_session_ejer("discord-bjorn") == KANON
    register.pop("discord-bjorn")                                   # identiteten tilbagekaldes
    with pytest.raises(so.SessionEjerAfvist):
        so.kanonisk_session_ejer("discord-bjorn")


# ---- producenterne ------------------------------------------------------------------------------------------------------------------

def test_create_chat_session_skriver_kanonisk_ejer_for_et_eksternt_id(isolated_runtime, register, bruger):
    from core.services.chat_sessions import create_chat_session
    bruger("discord-bjorn")                                         # webklientens token giver det rå id — som i drift
    sid = create_chat_session(title="Test")["id"]
    assert _ejer_i_db(sid) == KANON


def test_create_chat_session_afviser_ukendt_og_tom_identitet_uden_at_skrive_en_raekke(isolated_runtime, register, bruger):
    from core.runtime.db_core import connect
    from core.services.chat_sessions import create_chat_session
    for uid in ("ukendt-ekstern", ""):
        bruger(uid)
        with connect() as c:
            foer = c.execute("SELECT COUNT(*) FROM chat_sessions").fetchone()[0]
        with pytest.raises(so.SessionEjerAfvist):
            create_chat_session(title="Test")
        with connect() as c:
            assert c.execute("SELECT COUNT(*) FROM chat_sessions").fetchone()[0] == foer


def test_create_chat_session_bevarer_system_identiteten(isolated_runtime, register, bruger):
    from core.services.chat_sessions import create_chat_session
    bruger("system")
    assert _ejer_i_db(create_chat_session(title="Test")["id"]) == "system"


def test_navngiven_session_kraever_en_ejer_og_stemples_kanonisk(isolated_runtime, register):
    from core.services.chat_named_session import get_or_create_named_session as opret
    assert opret("routine-a", "t", "discord-bjorn") == "routine-a"
    assert _ejer_i_db("routine-a") == KANON
    opret("routine-b", "t")                                         # ingen ejer og ikke en system-silo: der oprettes INTET
    assert _ejer_i_db("routine-b") is None
    opret("routine-c", "t", "ukendt-ekstern")
    assert _ejer_i_db("routine-c") is None


def test_ensure_routine_session_giver_ejeren_videre_og_fejler_hoejt_uden_ejer(isolated_runtime, register):
    from core.services.routine_session import ensure_routine_session, routine_session_id
    sid = ensure_routine_session("r-1", title="t", owner_user_id="discord-bjorn")
    assert sid == routine_session_id("r-1") and _ejer_i_db(sid) == KANON      # før rettelsen: tom ejer (205 sessioner i november)
    with pytest.raises(RuntimeError):
        ensure_routine_session("r-2", title="t", owner_user_id="")           # aldrig en ejerløs række


# ---- strukturel vagt: ingen producent uden invarianten --------------------------------------------------------------------------------

_ROD = Path(__file__).resolve().parents[1]
#: Uden for produktion eller bevidst ikke en producent. Udvid KUN med en begrundelse.
_UNDTAGET = {"scripts/ledger_rehearsal.py": "kopierer rækker mellem to databaser i en øvelse, skaber ingen session"}


def _producenter():
    ud = []
    for rod in ("core", "apps", "scripts"):
        for fil in (_ROD / rod).rglob("*.py"):
            rel = fil.relative_to(_ROD).as_posix()
            if "/node_modules/" in rel or rel in _UNDTAGET:
                continue
            kilde = fil.read_text(encoding="utf-8", errors="ignore")
            if "INSERT INTO chat_sessions" in kilde:
                ud.append((rel, kilde))
    return ud


def _funktioner_med_insert_uden_invariant(kilde: str) -> list[str]:
    traer = ast.parse(kilde)
    mangler = []
    for fn in [n for n in ast.walk(traer) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        indsat = any(isinstance(n, ast.Constant) and isinstance(n.value, str) and "INSERT INTO chat_sessions" in n.value for n in ast.walk(fn))
        kalder = any(isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", "")) == "kanonisk_session_ejer" for n in ast.walk(fn))
        if indsat and not kalder:
            mangler.append(fn.name)
    return mangler


def test_hver_producent_af_chat_sessions_kalder_invarianten_foer_den_skriver():
    producenter = _producenter()
    assert {rel for rel, _ in producenter} >= {
        "core/services/chat_sessions.py", "core/services/chat_named_session.py", "core/services/routine_session.py",
        "core/services/routine_attachment_authority.py", "core/services/routine_booking_repair.py", "core/services/discord_dm_authority.py",
    }, "kortlægningen (§17.1) er ikke længere fuldstændig"
    brudt = {rel: m for rel, kilde in producenter if (m := _funktioner_med_insert_uden_invariant(kilde))}
    assert brudt == {}, f"producent(er) af chat_sessions uden kanonisk_session_ejer: {brudt}"


def test_vagten_fanger_en_producent_uden_invariant():
    kilde = 'def ny():\n    conn.execute("INSERT INTO chat_sessions (session_id) VALUES (?)", (1,))\n'
    assert _funktioner_med_insert_uden_invariant(kilde) == ["ny"]
    ok = 'def ny():\n    e = so.kanonisk_session_ejer(x)\n    conn.execute("INSERT INTO chat_sessions (session_id) VALUES (?)", (1,))\n'
    assert _funktioner_med_insert_uden_invariant(ok) == []


def test_intern_kalder_uden_kontekst_faar_ejer_via_param(monkeypatch):
    """Uden request-kontekst afgør `ejer=` oprettelsen; konteksten vinder; tom ejer afvises (ingen ejerløs række)."""
    import pytest
    from core.services import chat_sessions as cs
    from core.services import session_owner as so

    seen = []
    monkeypatch.setattr(so, "kanonisk_session_ejer", lambda raa, tillad_system=False: seen.append(raa) or "K")
    monkeypatch.setattr("core.identity.workspace_context.current_user_id", lambda: "")
    try:
        cs.create_chat_session(title="x", ejer="L-id")
    except Exception:
        pass
    assert seen and seen[0] == "L-id"
    seen.clear()
    monkeypatch.setattr("core.identity.workspace_context.current_user_id", lambda: "CTX")
    try:
        cs.create_chat_session(title="x", ejer="L-id")
    except Exception:
        pass
    assert seen and seen[0] == "CTX"


# ---- den eksplicitte ejer-parameter: kontekst vinder, ellers parameter, ellers afvisning (24/12-2026, review) -------------------------------

def _antal_sessioner() -> int:
    from core.runtime.db_core import connect
    with connect() as c:
        return c.execute("SELECT COUNT(*) FROM chat_sessions").fetchone()[0]


def test_ejer_parameter_uden_kontekst_stemples_kanonisk(isolated_runtime, register, bruger):
    from core.services.chat_sessions import create_chat_session
    bruger("")
    assert _ejer_i_db(create_chat_session(title="T", ejer="discord-bjorn")["id"]) == KANON


def test_kontekst_vinder_over_en_modstridende_parameter(isolated_runtime, register, bruger):
    from core.services.chat_sessions import create_chat_session
    register["discord-anden"] = "kanon-anden"
    register["kanon-anden"] = "kanon-anden"
    bruger("discord-anden")
    assert _ejer_i_db(create_chat_session(title="T", ejer="discord-bjorn")["id"]) == "kanon-anden"


def test_parameter_med_ukendt_eller_tom_identitet_afvises_uden_raekke(isolated_runtime, register, bruger):
    from core.services.chat_sessions import create_chat_session
    bruger("")
    foer = _antal_sessioner()
    for raa in ("", "ukendt-ekstern"):
        with pytest.raises(so.SessionEjerAfvist):
            create_chat_session(title="T", ejer=raa)
    assert _antal_sessioner() == foer


def test_parameter_med_tvetydigt_alias_afvises(isolated_runtime, monkeypatch, bruger):
    """Resolveren svarer `None` for et alias der matcher flere aktive brugere — ingen række, intet gæt."""
    import core.services.inbox_identity as ii
    monkeypatch.setattr(ii, "resolve_canonical_identity", lambda t: None)
    ii.ryd_cache()
    from core.services.chat_sessions import create_chat_session
    bruger("")
    foer = _antal_sessioner()
    with pytest.raises(so.SessionEjerAfvist):
        create_chat_session(title="T", ejer="tvetydigt-alias")
    assert _antal_sessioner() == foer


def test_parameteren_kan_aldrig_stemple_system(isolated_runtime, register, bruger):
    """`system` er kun tilladt når KONTEKSTEN siger det; en intern kalders parameter er aldrig vejen til en system-session."""
    from core.services.chat_sessions import create_chat_session
    bruger("")
    foer = _antal_sessioner()
    with pytest.raises(so.SessionEjerAfvist):
        create_chat_session(title="T", ejer="system")
    assert _antal_sessioner() == foer


def test_hver_intern_kalder_uden_request_kontekst_giver_en_ejer():
    """Alle `create_chat_session(...)` i core/ (ikke routes) kører uden request-kontekst og SKAL give `ejer=`. En ny kalder uden fejler her."""
    rod = Path(__file__).resolve().parents[1] / "core"
    mangler = []
    for fil in rod.rglob("*.py"):
        if fil.name in ("chat_sessions.py",):
            continue
        try:
            træ = ast.parse(fil.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for n in ast.walk(træ):
            if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) == "create_chat_session":
                if not any(k.arg == "ejer" for k in n.keywords):
                    mangler.append(f"{fil.relative_to(rod.parent)}:{n.lineno}")
    assert mangler == [], mangler
