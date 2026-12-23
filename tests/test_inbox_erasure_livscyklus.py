"""Erasure-fencens livscyklus: frysning under skrivelåsen, jobafslutning/genstart/retry, legitim overdragelse af et alias, fremmede
transaktioner, skemaoprettelse efter en sletning, eksisterende tombstones og genoprettelse fra backup."""
from __future__ import annotations

import sqlite3

import pytest

import core.services.data_erasure as de

DISCORD = "1246415163603816499"


@pytest.fixture
def m(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime import db_core, db_inbox
    from core.services import connectors, inbox_identity, keyring_store
    monkeypatch.setattr(connectors, "list_for_user", lambda uid: [])
    monkeypatch.setattr(keyring_store, "_keyring", lambda: None)
    uid = user_db.create_user(email="lc-erase@example.test", name="A", password="pw")["user_id"]
    anden = user_db.create_user(email="lc-keep@example.test", name="B", password="pw")["user_id"]
    state = {"aliaser": (uid, DISCORD), "kald": 0}

    def verificerede(k):
        state["kald"] += 1
        return state["aliaser"] if k == uid else (k,)
    monkeypatch.setattr(inbox_identity, "verificerede_aliaser", verificerede)
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    with db_core.connect() as c:
        db_inbox._ensure_skema(c)
        c.execute("DELETE FROM inbox_items")
    return type("M", (), {"uid": uid, "anden": anden, "state": state, "db": db_core, "inbox": db_inbox, "ident": inbox_identity,
                          "mp": monkeypatch})


def _skriv(m, bruger, kilde="k"):
    with m.db.connect() as c:
        c.execute("INSERT INTO inbox_items (bruger_id,kildetype,kilde_id,status,created_at) VALUES (?,?,?,?,?)",
                  (bruger, "nexus", kilde, "aaben", "2026-12-25T00:00:00"))


def _afvist(m, bruger, kilde="k"):
    with pytest.raises(sqlite3.IntegrityError, match="erasure pending"):
        _skriv(m, bruger, kilde)


# --- 1: den frosne mængde er autoritativ ved tombstone-transaktionen ----------------------------------------------------------

def test_aliasmaengden_beregnes_inde_i_tombstone_transaktionen_under_skrivelaasen(m):
    """En konkurrerende identitetsændring kan ikke committes mellem opslaget og frysningen: skrivelåsen holdes på opslagstidspunktet."""
    forsog = []
    orig = m.state["aliaser"]

    def verificerede(k):
        if k == m.uid:
            c = sqlite3.connect(str(m.db.DB_PATH), timeout=0.2)
            try:
                c.execute("UPDATE users SET discord_id_enc = ? WHERE user_id = ?", (b"andet", m.uid))
                c.commit()
                forsog.append("committet")
            except sqlite3.OperationalError as exc:
                forsog.append(str(exc))
            finally:
                c.close()
            return orig
        return (k,)
    m.mp.setattr(m.ident, "verificerede_aliaser", verificerede)
    _skriv(m, DISCORD)
    de.erase_user(m.uid, mode="hard")
    assert forsog == ["database is locked"]
    with m.db.connect() as c:
        assert sorted(r[0] for r in c.execute("SELECT alias FROM user_erasure_aliases WHERE user_id=? AND verified=1", (m.uid,))) == sorted([m.uid, DISCORD])


def test_mængden_opslaas_praecis_een_gang_og_ikke_foer_tombstone_transaktionen(m):
    de.erase_user(m.uid, mode="hard")
    assert m.state["kald"] == 1


def test_stale_foroplag_kan_ikke_traede_i_stedet_for_det_der_staar_ved_tombstone(m):
    """Aliasset ÆNDRES før erase_user starter (en gammel forhåndsberegning ville have haft det gamle): det nye er det frosne."""
    m.state["aliaser"] = (m.uid, DISCORD, "tilfoejet-alias")
    _skriv(m, "tilfoejet-alias")
    de.erase_user(m.uid, mode="hard")
    with m.db.connect() as c:
        assert c.execute("SELECT COUNT(*) FROM inbox_items").fetchone()[0] == 0


# --- 2: hele jobbets livscyklus ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("hvordan", ["status_done", "job_slettet", "users_raekke_haardslettet", "alt_samtidig"])
def test_fencen_holder_efter_jobafslutning_genstart_og_retry(m, hvordan):
    from core.runtime import db_core
    _skriv(m, DISCORD)
    de.erase_user(m.uid, mode="hard")
    with m.db.connect() as c:
        if hvordan in ("status_done", "alt_samtidig"):
            c.execute("UPDATE user_erasure_jobs SET status='done' WHERE user_id=?", (m.uid,))
        if hvordan in ("job_slettet", "alt_samtidig"):
            c.execute("DELETE FROM user_erasure_jobs WHERE user_id=?", (m.uid,))
        if hvordan in ("users_raekke_haardslettet", "alt_samtidig"):
            c.execute("DELETE FROM users WHERE user_id=?", (m.uid,))
    # «genstart»: en helt ny forbindelse og en ny proces-tilstand (skemaet sikres igen)
    m.mp.setattr(m.inbox, "_skema_klar", False)
    with db_core.connect() as c:
        m.inbox._ensure_skema(c)
    for bruger in (m.uid, DISCORD):
        _afvist(m, bruger, "efter-" + bruger[:4])
    r = m.inbox.opret_eller_hent(bruger_id=DISCORD, kildetype="nexus", kilde_id="legacy")
    assert r == {"status": "fejl", "error": "konto_under_sletning"}
    assert m.anden and m.inbox.opret_eller_hent(bruger_id=m.anden, kildetype="nexus", kilde_id="ok")["status"] == "ok"


def test_retry_efter_afsluttet_job_er_idempotent_og_goer_ikke_noget_nyt_muligt(m):
    de.erase_user(m.uid, mode="hard")
    with m.db.connect() as c:
        c.execute("UPDATE user_erasure_jobs SET status='done' WHERE user_id=?", (m.uid,))
    r = de.erase_user(m.uid, mode="hard")
    _afvist(m, DISCORD)
    assert r["scoped_cleanup"].get("inbox_items", 0) == 0


# --- 3: genbrug / legitim overdragelse af et alias -------------------------------------------------------------------------------

def test_en_aktiv_anden_brugers_kanoniske_id_blokeres_aldrig_af_triggeren(m):
    """Samme undtagelse som sletningen: et frosset alias der i dag ER en anden aktiv brugers kanoniske id spærrer ikke den bruger."""
    m.state["aliaser"] = (m.uid, m.anden)                    # fejlagtigt/historisk frosset id der tilhører en anden aktiv bruger
    de.erase_user(m.uid, mode="hard")
    _skriv(m, m.anden, "min-egen-post")                      # ingen undtagelse → ville give IntegrityError
    _afvist(m, m.uid)


def test_et_frosset_alias_kan_kun_overdrages_eksplicit_og_verificeret(m):
    de.erase_user(m.uid, mode="hard")
    from core.services.user_erasure_jobs import frigiv_alias
    _afvist(m, DISCORD)                                       # uden frigivelse: fail-closed (genopretter ikke slettede data)
    with pytest.raises(PermissionError):
        frigiv_alias(DISCORD, til_bruger=m.anden)             # aliaset opløses ikke til den anden bruger → afvist
    m.mp.setattr(m.ident, "kanonisk_ejer", lambda t, frisk=True: m.anden if t == DISCORD else None)
    m.mp.setattr(m.ident, "verificerede_aliaser", lambda k: (k, DISCORD) if k == m.anden else (k,))
    assert frigiv_alias(DISCORD, til_bruger=m.anden) == 1
    _skriv(m, DISCORD, "ny-ejers-post")                       # den legitime nye ejer kan nu bruge aliaset
    _afvist(m, m.uid, "slettet-kanonisk")                     # men det SLETTEDE kanoniske id frigives aldrig
    with pytest.raises(PermissionError):
        frigiv_alias(m.uid, til_bruger=m.anden)


def test_frigivne_aliaser_slettes_ikke_af_et_retry(m):
    from core.services.user_erasure_jobs import frigiv_alias
    de.erase_user(m.uid, mode="hard")
    m.mp.setattr(m.ident, "kanonisk_ejer", lambda t, frisk=True: m.anden if t == DISCORD else None)
    m.mp.setattr(m.ident, "verificerede_aliaser", lambda k: (k, DISCORD) if k == m.anden else (k,))
    frigiv_alias(DISCORD, til_bruger=m.anden)
    _skriv(m, DISCORD, "ny-ejers-post")
    r = de.erase_user(m.uid, mode="hard")
    assert r["scoped_cleanup"]["inbox_items"] == 0
    with m.db.connect() as c:
        assert c.execute("SELECT COUNT(*) FROM inbox_items WHERE bruger_id=?", (DISCORD,)).fetchone()[0] == 1


# --- 4: fremmed transaktion -------------------------------------------------------------------------------------------------------

def test_fencens_afvisning_ruller_aldrig_en_fremmed_transaktion_tilbage(m):
    from contextlib import contextmanager
    de.erase_user(m.uid, mode="hard")
    ydre = sqlite3.connect(str(m.db.DB_PATH), timeout=5.0)
    ydre.row_factory = sqlite3.Row
    ydre.isolation_level = None
    ydre.execute("BEGIN IMMEDIATE")
    ydre.execute("INSERT INTO inbox_items (bruger_id,kildetype,kilde_id,status,created_at) VALUES (?,?,?,?,?)",
                 (m.anden, "nexus", "kalderens-egen-post", "aaben", "2026-12-25T00:00:00"))

    @contextmanager
    def fremmed():
        yield ydre
    m.mp.setattr(m.inbox, "connect", fremmed)
    r = m.inbox.opret_eller_hent(bruger_id=DISCORD, kildetype="nexus", kilde_id="afvist")
    assert r == {"status": "fejl", "error": "konto_under_sletning"}
    assert ydre.in_transaction                                         # kalderens transaktion lever
    ok = m.inbox.opret_eller_hent(bruger_id=m.anden, kildetype="nexus", kilde_id="ok-i-samme-tx")
    assert ok["status"] == "ok" and ydre.in_transaction                # og kan fortsætte (savepointet er frigivet)
    ydre.execute("COMMIT")
    ydre.close()
    with m.db.connect() as c:
        assert sorted(r[0] for r in c.execute("SELECT kilde_id FROM inbox_items")) == ["kalderens-egen-post", "ok-i-samme-tx"]


# --- 5: triggerens levetid ----------------------------------------------------------------------------------------------------------

def test_skemaoprettelse_efter_en_sletning_faar_fencen_og_tombstone_id_et(m):
    de.erase_user(m.uid, mode="hard")
    with m.db.connect() as c:
        c.execute("DROP TABLE inbox_items")                           # tabellen oprettes først nu (frisk database/migrering)
    m.mp.setattr(m.inbox, "_skema_klar", False)
    with m.db.connect() as c:
        m.inbox._ensure_skema(c)
        assert c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name LIKE 'erasure_inbox_items_%_guard_v2'").fetchone()[0] == 2
    _afvist(m, DISCORD)
    _afvist(m, m.uid)


def test_eksisterende_tombstone_uden_frossen_maengde_faar_det_kanoniske_id_bagfyldt(m):
    with m.db.connect() as c:                                         # slettet FØR denne ændring: ingen alias-tabel, ingen job
        c.execute("UPDATE users SET deleted_at=CURRENT_TIMESTAMP WHERE user_id=?", (m.uid,))
    m.mp.setattr(m.inbox, "_skema_klar", False)
    with m.db.connect() as c:
        m.inbox._ensure_skema(c)
        assert [tuple(r) for r in c.execute("SELECT alias, verified FROM user_erasure_aliases WHERE user_id=?", (m.uid,))] == [(m.uid, 0)]
    _afvist(m, m.uid)
    _skriv(m, DISCORD, "aliasset-kendes-ikke-bagud")                  # kun det kanoniske id kan bagfyldes — aliaser gættes aldrig
    _skriv(m, m.anden, "andre-uroert")


def test_ingen_sletning_ingen_skemaaendring(m):
    with m.db.connect() as c:
        assert c.execute("SELECT 1 FROM sqlite_master WHERE name='user_erasure_aliases'").fetchone() is None
        assert c.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name LIKE 'erasure_inbox_items%'").fetchone() is None


def test_genoprettelse_fra_en_backup_efter_tombstone_bevarer_fencen(m, tmp_path):
    de.erase_user(m.uid, mode="hard")
    kopi = tmp_path / "backup.db"
    src = sqlite3.connect(str(m.db.DB_PATH))
    dst = sqlite3.connect(str(kopi))
    src.backup(dst)
    src.close()
    with pytest.raises(sqlite3.IntegrityError, match="erasure pending"):
        dst.execute("INSERT INTO inbox_items (bruger_id,kildetype,kilde_id,status,created_at) VALUES (?,?,?,?,?)",
                    (DISCORD, "nexus", "restore", "aaben", "x"))
    assert dst.execute("SELECT COUNT(*) FROM user_erasure_aliases WHERE user_id=?", (m.uid,)).fetchone()[0] == 2
    dst.close()
