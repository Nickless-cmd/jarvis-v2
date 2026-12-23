"""Migreringen (rev. 2): planen er kontrakten. Præbetingelser bindes i digesten, kollisioner afgøres aldrig automatisk,
identiteten er frisk, og dry-run kører over en ægte read-only forbindelse."""
from __future__ import annotations

import fcntl
import json
import shutil
import sqlite3
from pathlib import Path

import pytest

from core.services import inbox_identity as ident
from core.services import inbox_owner_migration as mig

KAN, LEG, LEG2, ANDEN = "cec46ec0-kanonisk", "1246415163-legacy", "legacy-nr-2", "anden-bruger"


@pytest.fixture
def katalog(monkeypatch):
    state = {"tokens": {KAN: KAN, LEG: KAN, ANDEN: ANDEN}, "aliaser": {KAN: (KAN, LEG), ANDEN: (ANDEN,)}}
    monkeypatch.setattr(ident, "resolve_canonical_identity", lambda t: state["tokens"].get(str(t)))
    monkeypatch.setattr(ident, "canonical_identity_aliases", lambda k: state["aliaser"].get(str(k), (str(k),)))
    ident.ryd_cache()
    yield state
    ident.ryd_cache()


@pytest.fixture
def base(isolated_runtime, katalog, monkeypatch, tmp_path):
    from core.runtime import db, db_inbox

    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    with db.connect() as conn:
        db_inbox._ensure_skema(conn)
        conn.execute("DROP TABLE IF EXISTS inbox_owner_migration_log")
        conn.execute("DELETE FROM inbox_items")
        conn.execute("DROP TABLE IF EXISTS ref_test")
        conn.execute("CREATE TABLE ref_test (id TEXT, inbox_kilde_id TEXT)")
    mig._efter_raekke = lambda _i: None
    mig._efter_plankontrol = lambda: None
    mig._efter_laesning = lambda: None
    yield db
    mig._efter_raekke = lambda _i: None
    mig._efter_plankontrol = lambda: None
    mig._efter_laesning = lambda: None
    with db.connect() as conn:
        conn.execute("DELETE FROM inbox_items")
        conn.execute("DROP TABLE IF EXISTS inbox_owner_migration_log")


def _post(db, bruger, kilde, kt="nexus", status="aaben", **extra):
    kol = {"bruger_id": bruger, "kildetype": kt, "kilde_id": kilde, "status": status, "created_at": "2026-12-01T00:00:00",
           "beskrivelse": f"besked {kilde}", "oprettende_run_id": "run-1", "importance": "high",
           "binding_json": json.dumps({"x": 1}), **extra}
    with db.connect() as conn:
        return conn.execute(f"INSERT INTO inbox_items ({','.join(kol)}) VALUES ({','.join('?' for _ in kol)})",
                            list(kol.values())).lastrowid


def _ret(db, row_id, **kol):
    with db.connect() as conn:
        conn.execute(f"UPDATE inbox_items SET {','.join(f'{k} = ?' for k in kol)} WHERE id = ?", [*kol.values(), row_id])


def _alle(db):
    with db.connect() as conn:
        return {int(r["id"]): dict(r) for r in conn.execute("SELECT * FROM inbox_items")}


def _log(db):
    with db.connect() as conn:
        try:
            return [dict(r) for r in conn.execute("SELECT * FROM inbox_owner_migration_log ORDER BY id")]
        except sqlite3.OperationalError:
            return None


def _los(**ids):
    return {k: v for k, v in ids.items()}


# --- grundlæggende (fra rev. 1, tilpasset) -------------------------------------------------------------------------

def test_kun_verificerede_aliaser_roeres_og_uberoerte_rapporteres(base):
    a = _post(base, LEG, "a")
    b = _post(base, "bjorn", "b")
    c = _post(base, ANDEN, "c")
    plan = mig.planlaeg(KAN)
    assert plan["i_alt"] == 1 and plan["uberoert"] == {"bjorn": 1, ANDEN: 1}
    mig.anvend(KAN, forventet_digest=plan["digest"])
    rows = _alle(base)
    assert (rows[a]["bruger_id"], rows[b]["bruger_id"], rows[c]["bruger_id"]) == (KAN, "bjorn", ANDEN)


@pytest.mark.parametrize("owner", [LEG, "ukendt", "bjorn", ""])
def test_alias_eller_ukendt_som_ejer_afvises(base, owner):
    with pytest.raises(mig.MigreringAfvist):
        mig.planlaeg(owner)


def test_anvend_flytter_kun_bruger_id_og_er_idempotent(base):
    _post(base, LEG, "k1")
    _post(base, LEG, "k2", status="done", afgjort_grund="kvitteret")
    foer = _alle(base)
    plan = mig.planlaeg(KAN)
    r = mig.anvend(KAN, forventet_digest=plan["digest"])
    assert (r["omskrevet"], r["slettet"], r["status"]) == (2, 0, "faerdig")
    for i, raekke in foer.items():
        assert {c: v for c, v in _alle(base)[i].items() if c != "bruger_id"} == {c: v for c, v in raekke.items() if c != "bruger_id"}
    assert mig.rest(KAN) == 0
    efter, log1 = _alle(base), _log(base)
    ny = mig.planlaeg(KAN)
    assert ny["i_alt"] == 0
    assert mig.anvend(KAN, forventet_digest=ny["digest"])["omskrevet"] == 0
    assert _alle(base) == efter and _log(base) == log1
    with pytest.raises(mig.MigreringAfvist):
        mig.anvend(KAN, forventet_digest=plan["digest"])        # en gammel plan genafspilles ikke


def test_referencer_paa_kilde_id_og_logpost_til_overleveren(base):
    _post(base, LEG, "nxm_ref")
    with base.connect() as conn:
        conn.execute("INSERT INTO ref_test VALUES ('t1', 'nxm_ref')")
    mig.anvend(KAN, forventet_digest=mig.planlaeg(KAN)["digest"])
    with base.connect() as conn:
        assert conn.execute("SELECT i.bruger_id FROM ref_test r JOIN inbox_items i ON i.kilde_id = r.inbox_kilde_id").fetchone()[0] == KAN


# --- 1-3: ændring efter dry-run -----------------------------------------------------------------------------------

@pytest.mark.parametrize("kol,vaerdi", [
    ("status", "done"),                                   # 1 status
    ("kilde_id", "en-anden-kilde"),                       # 2 kildeidentitet
    ("binding_json", json.dumps({"x": 2})),               # 3 binding
    ("expires_at", "2027-01-01T00:00:00"),                # en kolonne ingen har tænkt på
])
def test_aendring_efter_dry_run_aendrer_digesten_og_anvend_skriver_intet(base, kol, vaerdi):
    i = _post(base, LEG, "a")
    plan = mig.planlaeg(KAN)
    _ret(base, i, **{kol: vaerdi})
    foer = _alle(base)
    with pytest.raises(mig.MigreringAfvist):
        mig.anvend(KAN, forventet_digest=plan["digest"])
    assert _alle(base) == foer and _log(base) is None


def test_aendring_efter_plankontrollen_stopper_med_drift_og_efterlader_alt_urort(base):
    i = _post(base, LEG, "a")
    plan = mig.planlaeg(KAN)
    mig._efter_plankontrol = lambda: _ret(base, i, status="done")          # race: ændret EFTER digest-kontrollen
    with pytest.raises(mig.MigreringAfbrudt) as e:
        mig.anvend(KAN, forventet_digest=plan["digest"])
    assert e.value.status == "afbrudt_drift" and e.value.rapport["committede_grupper"] == 0
    assert _alle(base)[i]["bruger_id"] == LEG and _log(base) == []


# --- 4-5: kollision ændres efter plankontrol; survivor ændres aldrig ------------------------------------------------

def test_ny_kanonisk_kollisionspartner_efter_plankontrol_stopper_og_vaelger_ikke_ny_survivor(base):
    i = _post(base, LEG, "k")
    plan = mig.planlaeg(KAN)
    nyt = {}
    mig._efter_plankontrol = lambda: nyt.setdefault("id", _post(base, KAN, "k", beskrivelse="ny partner"))
    with pytest.raises(mig.MigreringAfbrudt) as e:
        mig.anvend(KAN, forventet_digest=plan["digest"])
    assert e.value.status == "afbrudt_drift"
    rows = _alle(base)
    assert rows[i]["bruger_id"] == LEG and rows[nyt["id"]]["beskrivelse"] == "ny partner"      # begge urørt


def test_survivoren_i_en_godkendt_kollision_skiftes_aldrig_efter_plankontrol(base):
    kan = _post(base, KAN, "k", status="done")
    leg = _post(base, LEG, "k", status="aaben")
    plan = mig.planlaeg(KAN, losninger={"nexus:k": {"behold": leg}})
    mig._efter_plankontrol = lambda: _ret(base, kan, status="aaben")         # en tidligere heuristik ville nu vælge anderledes
    with pytest.raises(mig.MigreringAfbrudt) as e:
        mig.anvend(KAN, forventet_digest=plan["digest"], losninger={"nexus:k": {"behold": leg}})
    assert e.value.status == "afbrudt_drift" and set(_alle(base)) == {kan, leg} and _log(base) == []


# --- 6: flere legacy-aliaser for samme kildeidentitet -----------------------------------------------------------------

def test_flere_verificerede_aliaser_med_samme_kildeidentitet_er_en_gruppe(base, katalog):
    katalog["tokens"][LEG2] = KAN
    katalog["aliaser"][KAN] = (KAN, LEG, LEG2)
    a, b, c = _post(base, LEG, "k"), _post(base, LEG2, "k"), _post(base, KAN, "k")
    plan = mig.planlaeg(KAN)
    assert plan["kollisioner"] == 1 and plan["uafklarede"] == 1 and len(plan["handlinger"][0]["medlemmer"]) == 3
    with pytest.raises(mig.MigreringAfvist):
        mig.anvend(KAN, forventet_digest=plan["digest"])                      # uafklaret → afvist, intet skrevet
    assert set(_alle(base)) == {a, b, c}
    los = {"nexus:k": {"behold": c}}
    ny = mig.planlaeg(KAN, losninger=los)
    mig.anvend(KAN, forventet_digest=ny["digest"], losninger=los)
    assert set(_alle(base)) == {c} and {r["row_id"] for r in _log(base)} == {a, b}


# --- 7-9: frisk identitet -------------------------------------------------------------------------------------------

def test_tilbagekaldt_alias_med_varm_cache_afvises(base, katalog):
    assert ident.kanonisk_ejer_cachet(LEG) == KAN and ident.er_samme_ejer(LEG, KAN)
    assert ident.kanonisk_ejer_cachet(LEG) == KAN                            # cachen er varm
    katalog["tokens"].pop(LEG)                                               # tilbagekaldt
    assert not ident.er_samme_ejer(LEG, KAN)                                 # FØR noget andet friske opslag rydder cachen
    assert ident.kanonisk_ejer(LEG) is None


def test_slettet_bruger_med_varm_cache_afvises_og_resolverfejl_er_fail_closed(base, katalog, monkeypatch):
    assert ident.kanonisk_ejer_cachet(KAN) == KAN
    katalog["tokens"].pop(KAN)
    assert ident.kanonisk_ejer(KAN) is None
    with pytest.raises(mig.MigreringAfvist):
        mig.planlaeg(KAN)
    katalog["tokens"][KAN] = KAN
    monkeypatch.setattr(ident, "resolve_canonical_identity", lambda t: (_ for _ in ()).throw(RuntimeError("db nede")))
    assert ident.kanonisk_ejer(KAN) is None and not ident.er_samme_ejer(KAN, KAN)


def test_identiteten_genvalideres_ved_start_af_hver_portion(base, katalog):
    for i in range(3):
        _post(base, LEG, f"k{i}")
    plan = mig.planlaeg(KAN)
    kald, raekker = [], []
    orig = mig._frisk_identitet_ok

    def spor(p):
        ok = orig(p)
        kald.append(1)
        if len(kald) == 2:                               # lige efter portion 1's commit-kontrol: aliaset bortfalder
            katalog["tokens"].pop(LEG)
            katalog["aliaser"][KAN] = (KAN,)
        return ok
    mig._frisk_identitet_ok = spor
    mig._efter_raekke = raekker.append
    try:
        with pytest.raises(mig.MigreringAfbrudt) as e:
            mig.anvend(KAN, forventet_digest=plan["digest"], portion=1)
    finally:
        mig._frisk_identitet_ok = orig
    assert e.value.status == "afbrudt_identitet" and e.value.rapport["committede_grupper"] == 1
    assert raekker == [1]                                # portion 2 blev ALDRIG påbegyndt


def test_digesten_binder_den_valgte_loesning(base):
    kan, leg = _post(base, KAN, "k"), _post(base, LEG, "k")
    a = {"nexus:k": {"behold": kan}}
    b = {"nexus:k": {"behold": leg}}
    da, db_ = mig.planlaeg(KAN, losninger=a)["digest"], mig.planlaeg(KAN, losninger=b)["digest"]
    assert da != db_
    with pytest.raises(mig.MigreringAfvist):
        mig.anvend(KAN, forventet_digest=da, losninger=b)       # godkendt for én løsning, forsøgt med en anden
    assert set(_alle(base)) == {kan, leg}


def test_alias_aendring_mellem_portioner_stopper_og_ruller_den_aktuelle_portion_tilbage(base, katalog):
    ids = [_post(base, LEG, f"k{i}") for i in range(3)]
    plan = mig.planlaeg(KAN)

    def tilbagekald(n):
        if n == 2:                                       # midt i portion 2 (portion=1): aliaset bortfalder
            katalog["tokens"].pop(LEG)
            katalog["aliaser"][KAN] = (KAN,)
    mig._efter_raekke = tilbagekald
    with pytest.raises(mig.MigreringAfbrudt) as e:
        mig.anvend(KAN, forventet_digest=plan["digest"], portion=1)
    assert e.value.status == "afbrudt_identitet"
    assert (e.value.rapport["committede_portioner"], e.value.rapport["committede_grupper"]) == (1, 1)
    assert sorted(r["bruger_id"] for r in _alle(base).values()) == sorted([KAN, LEG, LEG])
    assert len(_log(base)) == 1 and ids


# --- 10-12: kollisionssemantik -------------------------------------------------------------------------------------

def test_aaben_forpligtelse_mod_historisk_droppet_dublet_afgoeres_aldrig_automatisk(base):
    droppet = _post(base, KAN, "k", status="drop", afgjort_grund="duplikat")
    aaben = _post(base, LEG, "k", status="aaben")
    plan = mig.planlaeg(KAN)
    assert plan["uafklarede"] == 1 and plan["handlinger"][0]["handling"] == "kollision_uafklaret"
    with pytest.raises(mig.MigreringAfvist):
        mig.anvend(KAN, forventet_digest=plan["digest"])
    # at kassere den ÅBNE til fordel for den droppede kræver en skriftlig bekræftelse
    with pytest.raises(mig.MigreringAfvist):
        mig.planlaeg(KAN, losninger={"nexus:k": {"behold": droppet}})
    los = {"nexus:k": {"behold": droppet, "bekraeftelse": "forpligtelsen er dækket af run X"}}
    ok = mig.planlaeg(KAN, losninger=los)
    mig.anvend(KAN, forventet_digest=ok["digest"], losninger=los)
    assert set(_alle(base)) == {droppet}
    assert json.loads(_log(base)[0]["row_json"])["status"] == "aaben" and _log(base)[0]["bekraeftelse"].startswith("forpligtelsen")
    assert aaben not in _alle(base)


def test_ukendt_status_vinder_aldrig_automatisk(base):
    kan = _post(base, KAN, "k", status="mystisk")
    leg = _post(base, LEG, "k", status="aaben")
    plan = mig.planlaeg(KAN)
    assert plan["uafklarede"] == 1
    with pytest.raises(mig.MigreringAfvist):
        mig.anvend(KAN, forventet_digest=plan["digest"])
    r = mig.anvend(KAN, forventet_digest=plan["digest"], uafklarede="spring_over")       # kun de ukolliderende (ingen her)
    assert (r["omskrevet"], r["slettet"], r["uafklaret_sprunget_over"]) == (0, 0, 1)
    assert set(_alle(base)) == {kan, leg} and _log(base) is None


def test_loesning_med_ukendt_behold_afvises(base):
    _post(base, KAN, "k")
    _post(base, LEG, "k")
    with pytest.raises(mig.MigreringAfvist):
        mig.planlaeg(KAN, losninger={"nexus:k": {"behold": 999999}})


def test_referencer_til_kasseret_raekke_kan_afstemmes_via_loggen(base):
    kan = _post(base, KAN, "k")
    leg = _post(base, LEG, "k", status="done")
    los = {"nexus:k": {"behold": leg, "bekraeftelse": "den åbne er en dublet af den afsluttede"}}
    plan = mig.planlaeg(KAN, losninger=los)
    mig.anvend(KAN, forventet_digest=plan["digest"], losninger=los)
    log = {r["row_id"]: r for r in _log(base)}
    assert log[kan]["survivor_row_id"] == leg and log[kan]["handling"] == "saml-kasseret"
    assert _alle(base)[leg]["bruger_id"] == KAN and log[leg]["handling"] == "saml-overlever"


# --- 13-14: delvis migrering og samtidighed ---------------------------------------------------------------------------

def test_delvis_migrering_kraever_ny_godkendelse_af_restplanen(base):
    for i in range(3):
        _post(base, LEG, f"k{i}")
    gammel = mig.planlaeg(KAN)

    def doe(n):
        if n == 2:
            raise RuntimeError("proces stoppet")
    mig._efter_raekke = doe
    with pytest.raises(RuntimeError):
        mig.anvend(KAN, forventet_digest=gammel["digest"], portion=1)
    mig._efter_raekke = lambda _i: None
    rest_plan = mig.planlaeg(KAN, forelder_digest=gammel["digest"])
    assert rest_plan["i_alt"] == 2 and rest_plan["digest"] != gammel["digest"]
    with pytest.raises(mig.MigreringAfvist):
        mig.anvend(KAN, forventet_digest=gammel["digest"])                   # den gamle digest godkender ikke resten
    r = mig.anvend(KAN, forventet_digest=rest_plan["digest"], forelder_digest=gammel["digest"])
    assert r["omskrevet"] == 2 and mig.rest(KAN) == 0
    assert {x["forelder_digest"] for x in _log(base)[-2:]} == {gammel["digest"]}


def test_samtidige_migreringer_afvises(base, tmp_path):
    _post(base, LEG, "a")
    plan = mig.planlaeg(KAN)
    with open(mig._laas_sti(), "a") as holder:
        fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(mig.MigreringAfvist, match="kører allerede"):
            mig.anvend(KAN, forventet_digest=plan["digest"])
    assert mig.anvend(KAN, forventet_digest=plan["digest"])["omskrevet"] == 1


# --- 15: loggens adgang og sletning -------------------------------------------------------------------------------------

def test_migrationsloggen_kan_kun_laeses_af_den_autentificerede_ejer(base):
    from core.identity import workspace_context as wc

    _post(base, LEG, "a")
    mig.anvend(KAN, forventet_digest=mig.planlaeg(KAN)["digest"])
    try:
        for bruger in ("", ANDEN, "bjorn"):
            wc.set_context(workspace_name="x", user_id=bruger, role="member", channel="chat", session_id="")
            with pytest.raises(PermissionError):
                mig.laes_log(KAN)
        wc.set_context(workspace_name="x", user_id=LEG, role="owner", channel="chat", session_id="")   # verificeret alias = ejeren
        assert len(mig.laes_log(KAN)) == 1
    finally:
        wc.set_context(workspace_name="", user_id="", role="", channel="", session_id="")
    assert mig.slet_log_for(KAN) == 1 and _log(base) == []


# --- 16: dry-run er skrivebeskyttet ------------------------------------------------------------------------------------

def test_dry_run_bruger_en_aegte_read_only_forbindelse_og_aendrer_intet(base, monkeypatch, tmp_path):
    from core.runtime import db_core

    _post(base, LEG, "a")
    set_ = []
    orig = mig._ro_forbindelse

    class Probe:
        def __init__(self, c):
            self.c = c

        def execute(self, *a):
            return self.c.execute(*a)

        def close(self):
            try:
                self.c.execute("CREATE TABLE skrivning (a)")
                set_.append("SKREV")
            except sqlite3.OperationalError:
                set_.append("afvist")
            self.c.close()
    monkeypatch.setattr(mig, "_ro_forbindelse", lambda p: Probe(orig(p)))
    foer = Path(db_core.DB_PATH).read_bytes() if not Path(str(db_core.DB_PATH) + "-wal").exists() else None
    schema_foer = _alle(base)
    plan = mig.planlaeg(KAN)
    assert plan["i_alt"] == 1 and _log(base) is None and _alle(base) == schema_foer
    assert set_ == ["afvist"]                                                # planlaegs EGEN forbindelse kan ikke skrive
    if foer is not None:
        assert Path(db_core.DB_PATH).read_bytes() == foer


def test_dry_run_mod_en_skrivebeskyttet_kopi(base, tmp_path):
    from core.runtime import db_core

    _post(base, LEG, "a")
    kopi = tmp_path / "kopi" / "jarvis.db"
    kopi.parent.mkdir()
    src = sqlite3.connect(str(db_core.DB_PATH))
    dst = sqlite3.connect(str(kopi))
    src.backup(dst)
    dst.execute("PRAGMA journal_mode=DELETE")
    dst.close()
    src.close()
    kopi.chmod(0o444)
    plan = mig.planlaeg(KAN, db_path=kopi)
    assert plan["i_alt"] == 1
    c = sqlite3.connect(str(kopi))
    assert c.execute("SELECT name FROM sqlite_master WHERE name = 'inbox_owner_migration_log'").fetchone() is None
    c.close()


def test_migrering_nægtes_for_en_ejer_med_afventende_sletning(base, monkeypatch):
    from core.services import user_erasure_jobs

    _post(base, LEG, "a")
    plan = mig.planlaeg(KAN)
    monkeypatch.setattr(user_erasure_jobs, "account_blocked", lambda uid: uid == KAN)
    with pytest.raises(mig.MigreringAfvist, match="sletning"):
        mig.anvend(KAN, forventet_digest=plan["digest"])
    assert _log(base) is None and sorted(r["bruger_id"] for r in _alle(base).values()) == [LEG]


def test_sletning_midt_i_en_portion_ruller_portionen_tilbage(base, monkeypatch):
    from core.services import user_erasure_jobs

    for i in range(2):
        _post(base, LEG, f"k{i}")
    plan = mig.planlaeg(KAN)
    flag = {"blokeret": False}
    monkeypatch.setattr(user_erasure_jobs, "account_blocked", lambda uid: flag["blokeret"])
    mig._efter_raekke = lambda n: flag.__setitem__("blokeret", n == 2)    # tombstone lige før commit af portion 2
    with pytest.raises(mig.MigreringAfbrudt) as e:
        mig.anvend(KAN, forventet_digest=plan["digest"], portion=2)
    assert e.value.status == "afbrudt_identitet" and e.value.rapport["committede_grupper"] == 0
    assert sorted(r["bruger_id"] for r in _alle(base).values()) == [LEG, LEG] and _log(base) == []


def test_laasen_er_nøglet_paa_databasefilen_ikke_paa_proces_eller_miljoe(base, tmp_path):
    import os
    import subprocess
    import sys
    from core.runtime import db_core

    kode = "from core.services import inbox_owner_migration as m; print(m._laas_sti())"
    env = {**os.environ, "HOME": str(tmp_path / "andet-home"), "JARVIS_HOME": str(tmp_path / "andet-jarvis-home"),
           "JARVIS_DB_PATH": str(db_core.DB_PATH)}
    ud = subprocess.run([sys.executable, "-c", kode], capture_output=True, text=True, env=env, cwd=Path(__file__).resolve().parents[1])
    assert ud.returncode == 0, ud.stderr
    assert ud.stdout.strip().splitlines()[-1] == str(mig._laas_sti())             # samme lås fra en anden proces/et andet miljø


def test_en_laas_holdt_af_en_anden_proces_afviser_migreringen(base):
    import subprocess
    import sys

    _post(base, LEG, "a")
    plan = mig.planlaeg(KAN)
    holder = subprocess.Popen(
        [sys.executable, "-c", "import fcntl,sys,time\nf=open(sys.argv[1],'a')\nfcntl.flock(f,fcntl.LOCK_EX)\nprint('laast',flush=True)\ntime.sleep(30)",
         str(mig._laas_sti())], stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "laast"
        with pytest.raises(mig.MigreringAfvist, match="kører allerede"):
            mig.anvend(KAN, forventet_digest=plan["digest"])
    finally:
        holder.kill()
        holder.wait()
    assert mig.anvend(KAN, forventet_digest=plan["digest"])["omskrevet"] == 1


def test_en_almindelig_producent_kan_ikke_skrive_mellem_kontrol_og_skrivning(base):
    """Låsen beskytter mod samtidige migreringer; mod producenter beskytter BEGIN IMMEDIATE: skrivelåsen tages før læsningen."""
    from core.runtime import db_core

    i = _post(base, LEG, "a")
    plan = mig.planlaeg(KAN)
    forsog = []

    def producent():
        c = sqlite3.connect(str(db_core.DB_PATH), timeout=0.2)
        try:
            c.execute("INSERT INTO inbox_items (bruger_id, kildetype, kilde_id, status, created_at) VALUES (?,?,?,?,?)",
                      (KAN, "nexus", "a", "aaben", "2026-12-23T00:00:00"))
            c.commit()
            forsog.append("skrev")
        except sqlite3.OperationalError as exc:
            forsog.append(str(exc))
        finally:
            c.close()
    mig._efter_laesning = producent
    r = mig.anvend(KAN, forventet_digest=plan["digest"])
    assert forsog == ["database is locked"] and r["omskrevet"] == 1
    assert [x["bruger_id"] for x in _alle(base).values()] == [KAN] and set(_alle(base)) == {i}


def test_tilbagekaldelse_kan_ikke_committes_mellem_sidste_identitetskontrol_og_commit(base):
    """Identitetstilstanden (users-rækken, krypteret ekstern id, DEK-markør) ligger i SAMME database. Skrivelåsen holdes fra
    BEGIN IMMEDIATE til COMMIT, så en tilbagekaldelse/sletning/aliasændring kan ikke committes i vinduet efter kontrollen;
    den venter og rammer næste portions kontrol eller migreringens afslutning."""
    from core.identity import user_db
    from core.runtime import db_core

    uid = user_db.create_user(email="rev@example.test", name="R", password="pw")["user_id"]
    _post(base, LEG, "a")
    plan = mig.planlaeg(KAN)
    forsog = []

    def tilbagekald():
        c = sqlite3.connect(str(db_core.DB_PATH), timeout=0.2)
        try:
            c.execute("UPDATE users SET deleted_at = CURRENT_TIMESTAMP WHERE user_id = ?", (uid,))
            c.commit()
            forsog.append("committet")
        except sqlite3.OperationalError as exc:
            forsog.append(str(exc))
        finally:
            c.close()
    mig._efter_raekke = lambda n: tilbagekald()
    assert mig.anvend(KAN, forventet_digest=plan["digest"])["omskrevet"] == 1
    assert forsog == ["database is locked"]


def test_regnskabet_stemmer_med_det_der_faktisk_skrives(base, katalog):
    katalog["tokens"][LEG2] = KAN
    katalog["aliaser"][KAN] = (KAN, LEG, LEG2)
    for i in range(3):
        _post(base, LEG, f"e{i}")                                     # 3 enkeltstående legacy-rækker
    _post(base, LEG2, "e3")                                           # + 1 under det andet alias
    kan_k, leg_k = _post(base, KAN, "k"), _post(base, LEG, "k")      # kollision 1: legacy + kanonisk partner
    a, b, c = _post(base, LEG, "t"), _post(base, LEG2, "t"), _post(base, KAN, "t")       # kollision 2: 2 legacy + 1 partner
    _post(base, KAN, "ren")                                           # kanonisk uden legacy: ikke berørt
    los = {"nexus:k": {"behold": leg_k}, "nexus:t": {"behold": c}}
    plan = mig.planlaeg(KAN, losninger=los)
    assert plan["regnskab"] == {
        "legacy_raekker": 4 + 1 + 2, "kanoniske_kollisionspartnere": 2, "medlemmer_i_alt": 9, "grupper": 6,
        "grupper_uden_kollision": 4, "kollisionsgrupper": 2, "forventede_omskrivninger": 5, "forventede_sletninger": 3}
    assert plan["i_alt"] == plan["regnskab"]["medlemmer_i_alt"]
    r = mig.anvend(KAN, forventet_digest=plan["digest"], losninger=los)
    assert (r["omskrevet"], r["slettet"]) == (5, 3)                    # faktisk = forventet
    assert set(_alle(base)) - {kan_k, a, b} == set(_alle(base)) and all(x["bruger_id"] == KAN for x in _alle(base).values())


def test_kasseret_raekkes_session_lineage_og_leveringsevidens_kan_laeses_via_ejerens_revisionssti(base):
    """Den konkrete produktionskollision: den legacy-række (drop, leveret) kasseres til fordel for den kanoniske. Begge rækkers
    lineage SKAL kunne findes bagefter: overleveren i inbox_items, den kasserede fuldt i loggen via laes_log (kun ejeren)."""
    from core.identity import workspace_context as wc

    kan = _post(base, KAN, "vaek-run_x", kt="vaekning", status="afsluttet_af_kilde", session_id="hjem-kanonisk",
                binding_json=json.dumps({"hjem": "kanonisk"}))
    leg = _post(base, LEG, "vaek-run_x", kt="vaekning", status="drop", session_id="hjem-legacy",
                leveret_til_run_id="autonomous-51f7d8e8", leveret_at="2026-11-24T15:17:41",
                binding_json=json.dumps({"hjem": "legacy"}))
    los = {"vaekning:vaek-run_x": {"behold": kan}}
    plan = mig.planlaeg(KAN, losninger=los)
    mig.anvend(KAN, forventet_digest=plan["digest"], losninger=los)
    overlever = _alle(base)[kan]
    assert (overlever["bruger_id"], overlever["session_id"], overlever["status"]) == (KAN, "hjem-kanonisk", "afsluttet_af_kilde")
    try:
        wc.set_context(workspace_name="x", user_id=KAN, role="owner", channel="chat", session_id="")
        [post] = mig.laes_log(KAN)
    finally:
        wc.set_context(workspace_name="", user_id="", role="", channel="", session_id="")
    kasseret = json.loads(post["row_json"])
    assert (post["row_id"], post["survivor_row_id"], post["handling"]) == (leg, kan, "saml-kasseret")
    assert (kasseret["session_id"], kasseret["leveret_til_run_id"], kasseret["leveret_at"], kasseret["status"]) == (
        "hjem-legacy", "autonomous-51f7d8e8", "2026-11-24T15:17:41", "drop")
    assert json.loads(kasseret["binding_json"]) == {"hjem": "legacy"}


# --- rapport, portion, dataminimering, laeseret -------------------------------------------------------------------------

@pytest.mark.parametrize("vaerdi", [0, -1, -200, "5", 2.5, None, True, [1]])
def test_ugyldig_portionsstoerrelse_afvises_foer_noget_skrives(base, vaerdi):
    _post(base, LEG, "a")
    plan = mig.planlaeg(KAN)
    foer = _alle(base)
    with pytest.raises(mig.MigreringAfvist, match="portion"):
        mig.anvend(KAN, forventet_digest=plan["digest"], portion=vaerdi)
    assert _alle(base) == foer and _log(base) is None


def test_portion_1_og_stor_portion_giver_samme_slutresultat_og_samme_portionsantal_pr_grupper(base):
    for i in range(5):
        _post(base, LEG, f"k{i}")
    r = mig.anvend(KAN, forventet_digest=mig.planlaeg(KAN)["digest"], portion=2)
    assert (r["committede_portioner"], r["committede_grupper"], r["omskrevet"], r["slettet"]) == (3, 5, 5, 0)


def test_rapporten_skelner_grupper_omskrivninger_og_sletninger(base):
    _post(base, LEG, "a")                                                  # enkelt: 1 gruppe, 1 omskrivning
    kan, leg = _post(base, KAN, "k"), _post(base, LEG, "k")                # kollision: 1 gruppe, 1 sletning (kanonisk beholdes)
    los = {"nexus:k": {"behold": kan, "bekraeftelse": "dublet"}}
    plan = mig.planlaeg(KAN, losninger=los)
    r = mig.anvend(KAN, forventet_digest=plan["digest"], losninger=los)
    assert (r["committede_grupper"], r["omskrevet"], r["slettet"], r["committede_portioner"], r["status"]) == (2, 1, 1, 1, "faerdig")
    assert leg not in _alle(base)


def test_afbrudt_rapport_taeller_kun_committet_arbejde(base, katalog):
    for i in range(3):
        _post(base, LEG, f"k{i}")
    plan = mig.planlaeg(KAN)

    def tilbagekald(n):
        if n == 3:
            katalog["tokens"].pop(LEG)
            katalog["aliaser"][KAN] = (KAN,)
    mig._efter_raekke = tilbagekald
    with pytest.raises(mig.MigreringAfbrudt) as e:
        mig.anvend(KAN, forventet_digest=plan["digest"], portion=2)       # portion 1 (2 grupper) committet; portion 2 rullet tilbage
    rp = e.value.rapport
    assert (rp["committede_portioner"], rp["committede_grupper"], rp["omskrevet"], rp["slettet"]) == (1, 2, 2, 0)
    assert sorted(r["bruger_id"] for r in _alle(base).values()) == sorted([KAN, KAN, LEG])


def test_almindelig_omskrivning_logger_kun_metadata_og_en_verificerbar_hash(base):
    i = _post(base, LEG, "a", beskrivelse="privat indhold")
    original = _alle(base)[i]
    mig.anvend(KAN, forventet_digest=mig.planlaeg(KAN)["digest"])
    [post] = _log(base)
    assert post["handling"] == "omskriv" and post["row_json"] == "" and "privat" not in json.dumps(post)
    nu = _alle(base)[i]
    assert nu["beskrivelse"] == "privat indhold" and nu["bruger_id"] == KAN                  # rækken står stadig i inbox_items
    assert mig.raekke_hash({**nu, "bruger_id": post["old_bruger_id"]}) == post["raekke_hash"] == mig.raekke_hash(original)


def test_manuel_kollisionsafgoerelse_gemmer_den_kasserede_raekke_fuldt_men_overleveren_kun_som_hash(base):
    kan, leg = _post(base, KAN, "k", beskrivelse="kanonisk"), _post(base, LEG, "k", beskrivelse="legacy-indhold")
    los = {"nexus:k": {"behold": leg, "bekraeftelse": "dublet"}}
    plan = mig.planlaeg(KAN, losninger=los)
    mig.anvend(KAN, forventet_digest=plan["digest"], losninger=los)
    log = {x["handling"]: x for x in _log(base)}
    assert json.loads(log["saml-kasseret"]["row_json"])["beskrivelse"] == "kanonisk" and log["saml-kasseret"]["row_id"] == kan
    assert log["saml-overlever"]["row_json"] == "" and log["saml-overlever"]["row_id"] == leg
    assert all(x["raekke_hash"] for x in log.values())


@pytest.mark.parametrize("rolle,kanal,bruger,forventet", [
    ("owner", "mcp", KAN, "ekstern agentkontekst"),                       # ejerens token brugt af en ekstern agent
    ("owner", "external:codex", KAN, "ekstern agentkontekst"),
    ("", "webchat", KAN, "owner-rolle"),                                  # ubundet/legacy kontekst
    ("member", "webchat", KAN, "owner-rolle"),
    ("owner", "webchat", ANDEN, "ikke ejeren"),
    ("owner", "webchat", "", "ikke ejeren"),
])
def test_laes_log_kraever_eksplicit_owner_authority_ikke_kun_samme_identitet(base, rolle, kanal, bruger, forventet):
    from core.identity import workspace_context as wc

    _post(base, LEG, "a")
    mig.anvend(KAN, forventet_digest=mig.planlaeg(KAN)["digest"])
    try:
        wc.set_context(workspace_name="x", user_id=bruger, role=rolle, channel=kanal, session_id="")
        with pytest.raises(PermissionError, match=forventet):
            mig.laes_log(KAN)
    finally:
        wc.set_context(workspace_name="", user_id="", role="", channel="", session_id="")


def test_laes_log_afvises_ved_tombstone_men_tillades_for_ejeren_i_normal_kanal(base, monkeypatch):
    from core.identity import workspace_context as wc
    from core.services import user_erasure_jobs

    _post(base, LEG, "a")
    mig.anvend(KAN, forventet_digest=mig.planlaeg(KAN)["digest"])
    try:
        wc.set_context(workspace_name="x", user_id=KAN, role="owner", channel="jarvisx-electron", session_id="")
        assert len(mig.laes_log(KAN)) == 1
        monkeypatch.setattr(user_erasure_jobs, "account_blocked", lambda uid: True)
        with pytest.raises(PermissionError, match="sletning"):
            mig.laes_log(KAN)
    finally:
        wc.set_context(workspace_name="", user_id="", role="", channel="", session_id="")
