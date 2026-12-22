"""Migreringen skal være idempotent, transaktionel, dry-run-først, uden datatab, og kun røre verificerede aliaser."""
from __future__ import annotations

import json

import pytest

from core.services import inbox_identity as ident
from core.services import inbox_owner_migration as mig

KAN, LEG, ANDEN = "cec46ec0-kanonisk", "1246415163-legacy", "anden-bruger"


@pytest.fixture
def base(isolated_runtime, monkeypatch):
    from core.runtime import db, db_inbox

    monkeypatch.setattr(ident, "resolve_canonical_identity",
                        lambda t: {KAN: KAN, LEG: KAN, ANDEN: ANDEN}.get(str(t)))
    monkeypatch.setattr(ident, "canonical_identity_aliases",
                        lambda k: {KAN: (KAN, LEG), ANDEN: (ANDEN,)}.get(str(k), (str(k),)))
    ident.ryd_cache()
    monkeypatch.setattr(db_inbox, "_skema_klar", False)   # skemaet sikres pr. proces; denne test bruger sin egen base
    with db.connect() as conn:
        db_inbox._ensure_skema(conn)
        conn.execute("DROP TABLE IF EXISTS inbox_owner_migration_log")
        conn.execute("DELETE FROM inbox_items")
        conn.execute("DROP TABLE IF EXISTS ref_test")
        conn.execute("CREATE TABLE ref_test (id TEXT, inbox_kilde_id TEXT)")   # som scheduled_tasks.inbox_kilde_id: nøglet på kilde_id
    mig._efter_raekke = lambda _i: None
    yield db
    mig._efter_raekke = lambda _i: None
    ident.ryd_cache()
    with db.connect() as conn:
        conn.execute("DELETE FROM inbox_items")
        conn.execute("DROP TABLE IF EXISTS inbox_owner_migration_log")


def _post(db, bruger, kilde, kt="nexus", status="aaben", **extra):
    kol = {"bruger_id": bruger, "kildetype": kt, "kilde_id": kilde, "status": status, "created_at": "2026-12-01T00:00:00",
           "beskrivelse": f"besked {kilde}", "oprettende_run_id": "run-1", "importance": "high",
           "binding_json": json.dumps({"x": 1}), **extra}
    with db.connect() as conn:
        conn.execute(f"INSERT INTO inbox_items ({','.join(kol)}) VALUES ({','.join('?' for _ in kol)})", list(kol.values()))


def _alle(db):
    with db.connect() as conn:
        return {(r["bruger_id"], r["kildetype"], r["kilde_id"]): dict(r) for r in conn.execute("SELECT * FROM inbox_items")}


def _antal_log(db):
    with db.connect() as conn:
        try:
            return conn.execute("SELECT COUNT(*) FROM inbox_owner_migration_log").fetchone()[0]
        except Exception:
            return None


def test_dry_run_skriver_intet_ikke_engang_log_tabellen(base):
    for i in range(3):
        _post(base, LEG, f"k{i}")
    foer = _alle(base)
    plan = mig.planlaeg(KAN)
    assert (plan["i_alt"], plan["omskriv"], plan["saml"], plan["aabne"]) == (3, 3, 0, 3)
    assert _alle(base) == foer and _antal_log(base) is None


def test_kun_verificerede_aliaser_roeres_og_uberoerte_rapporteres(base):
    _post(base, LEG, "a")
    _post(base, "bjorn", "b")            # workspace-navn: IKKE et verificeret alias
    _post(base, ANDEN, "c")              # en anden brugers række
    plan = mig.planlaeg(KAN)
    assert plan["i_alt"] == 1 and plan["uberoert"] == {"bjorn": 1, ANDEN: 1}
    mig.anvend(KAN, forventet_digest=plan["digest"])
    rows = _alle(base)
    assert (KAN, "nexus", "a") in rows
    assert ("bjorn", "nexus", "b") in rows and (ANDEN, "nexus", "c") in rows


def test_alias_eller_ukendt_som_ejer_afvises(base):
    for owner in (LEG, "ukendt", "bjorn", ""):
        with pytest.raises(mig.MigreringAfvist):
            mig.planlaeg(owner)


def test_anvend_flytter_kun_bruger_id_og_bevarer_alt_andet(base):
    _post(base, LEG, "k1", status="aaben")
    _post(base, LEG, "k2", status="done", afgjort_grund="kvitteret")
    foer = _alle(base)
    plan = mig.planlaeg(KAN)
    r = mig.anvend(KAN, forventet_digest=plan["digest"])
    assert (r["omskrevet"], r["samlet"]) == (2, 0)
    efter = _alle(base)
    for (b, kt, k), raekke in foer.items():
        ny = efter[(KAN, kt, k)]
        assert {c: v for c, v in ny.items() if c != "bruger_id"} == {c: v for c, v in raekke.items() if c != "bruger_id"}
    assert mig.rest(KAN) == 0


def test_gentagelse_er_idempotent_uden_dubletter(base):
    for i in range(4):
        _post(base, LEG, f"k{i}")
    plan = mig.planlaeg(KAN)
    mig.anvend(KAN, forventet_digest=plan["digest"])
    efter1 = _alle(base)
    log1 = _antal_log(base)
    ny = mig.planlaeg(KAN)
    assert ny["i_alt"] == 0
    r2 = mig.anvend(KAN, forventet_digest=ny["digest"])
    assert (r2["omskrevet"], r2["samlet"]) == (0, 0)
    assert _alle(base) == efter1 and _antal_log(base) == log1
    # en GAMMEL plan genafspilles ikke: rækkerne ligger ikke længere under legacy-id'et
    assert mig.anvend.__name__ == "anvend"
    with pytest.raises(mig.MigreringAfvist):
        mig.anvend(KAN, forventet_digest=plan["digest"])


def test_aendret_plan_afbryder_uden_at_skrive(base):
    _post(base, LEG, "a")
    plan = mig.planlaeg(KAN)
    _post(base, LEG, "b")                 # planen ændres efter dry-run
    foer = _alle(base)
    with pytest.raises(mig.MigreringAfvist):
        mig.anvend(KAN, forventet_digest=plan["digest"])
    assert _alle(base) == foer and _antal_log(base) is None


def test_kollision_samme_status_kanonisk_overlever_og_legacy_gemmes_i_loggen(base):
    _post(base, KAN, "k", beskrivelse="kanonisk")
    _post(base, LEG, "k", beskrivelse="legacy")
    plan = mig.planlaeg(KAN)
    assert (plan["omskriv"], plan["saml"]) == (0, 1)
    r = mig.anvend(KAN, forventet_digest=plan["digest"])
    assert r["samlet"] == 1
    rows = _alle(base)
    assert [k for k in rows if k[2] == "k"] == [(KAN, "nexus", "k")] and rows[(KAN, "nexus", "k")]["beskrivelse"] == "kanonisk"
    with base.connect() as conn:
        log = [dict(x) for x in conn.execute("SELECT * FROM inbox_owner_migration_log")]
    assert len(log) == 1 and log[0]["handling"] == "saml-taber"
    assert json.loads(log[0]["row_json"])["beskrivelse"] == "legacy"       # hele rækken er bevaret


def test_kollision_afsluttet_slaar_aaben_og_genaabnes_aldrig(base):
    _post(base, KAN, "k", status="aaben", beskrivelse="kanonisk-aaben")
    _post(base, LEG, "k", status="done", afgjort_grund="kvitteret", beskrivelse="legacy-lukket")
    plan = mig.planlaeg(KAN)
    mig.anvend(KAN, forventet_digest=plan["digest"])
    rows = _alle(base)
    overlever = rows[(KAN, "nexus", "k")]
    assert overlever["status"] == "done" and overlever["afgjort_grund"] == "kvitteret"
    with base.connect() as conn:
        log = [dict(x) for x in conn.execute("SELECT * FROM inbox_owner_migration_log")]
    assert json.loads(log[0]["row_json"])["status"] == "aaben"            # den åbne er gemt, ikke tabt


def test_ingen_raekke_forsvinder_uden_en_logpost(base):
    for i in range(5):
        _post(base, LEG, f"k{i}")
    _post(base, KAN, "k0")
    _post(base, KAN, "k1", status="done")
    foer = len(_alle(base))
    plan = mig.planlaeg(KAN)
    mig.anvend(KAN, forventet_digest=plan["digest"], portion=2)
    with base.connect() as conn:
        tabte = conn.execute("SELECT COUNT(*) FROM inbox_owner_migration_log WHERE handling='saml-taber'").fetchone()[0]
    assert len(_alle(base)) + tabte == foer


def test_processtop_midt_i_en_portion_ruller_portionen_tilbage_og_gentagelse_fuldfoerer(base):
    for i in range(6):
        _post(base, LEG, f"k{i}")
    plan = mig.planlaeg(KAN)

    def doe_ved_raekke_3(i):
        if i == 3:
            raise RuntimeError("proces stoppet")
    mig._efter_raekke = doe_ved_raekke_3
    with pytest.raises(RuntimeError):
        mig.anvend(KAN, forventet_digest=plan["digest"], portion=2)       # portion 1 (række 1-2) committet; portion 2 rullet tilbage
    rows = _alle(base)
    under_kan = [k for k in rows if k[0] == KAN]
    under_leg = [k for k in rows if k[0] == LEG]
    assert len(under_kan) == 2 and len(under_leg) == 4 and len(rows) == 6
    with base.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM inbox_owner_migration_log").fetchone()[0] == 2   # logposter matcher præcis committede rækker
    mig._efter_raekke = lambda _i: None
    ny = mig.planlaeg(KAN)
    mig.anvend(KAN, forventet_digest=ny["digest"], portion=2)
    assert mig.rest(KAN) == 0 and len(_alle(base)) == 6 and all(k[0] == KAN for k in _alle(base))
    with base.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM inbox_owner_migration_log").fetchone()[0] == 6   # hver række logget præcis én gang


def test_referencer_paa_kilde_id_er_uaendrede(base):
    _post(base, LEG, "nxm_ref")
    with base.connect() as conn:
        conn.execute("INSERT INTO ref_test VALUES ('t1', 'nxm_ref')")
    plan = mig.planlaeg(KAN)
    mig.anvend(KAN, forventet_digest=plan["digest"])
    with base.connect() as conn:
        # referencen slaar stadig op i den flyttede række via kilde_id
        assert conn.execute("SELECT i.bruger_id FROM ref_test r JOIN inbox_items i ON i.kilde_id = r.inbox_kilde_id").fetchone()[0] == KAN


def test_en_anden_ejers_migrering_roerer_ikke_kanonisk_ejers_raekker(base):
    _post(base, LEG, "min")
    _post(base, ANDEN, "hans")
    plan = mig.planlaeg(ANDEN)
    assert plan["i_alt"] == 0
    mig.anvend(ANDEN, forventet_digest=plan["digest"])
    rows = _alle(base)
    assert (LEG, "nexus", "min") in rows and (ANDEN, "nexus", "hans") in rows
