"""Erasure af indbakken: frossen VERIFICERET aliasmængde, kun eksakte id'er, fence mod producenter/genoprettelse, andre ejere urørt."""
from __future__ import annotations

import pytest

import core.services.data_erasure as de

DISCORD = "1246415163603816499"


@pytest.fixture
def miljo(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime import db_inbox
    from core.runtime.db_core import connect
    from core.services import connectors, inbox_identity, keyring_store
    monkeypatch.setattr(connectors, "list_for_user", lambda uid: [])
    monkeypatch.setattr(keyring_store, "_keyring", lambda: None)
    uid = user_db.create_user(email="inbox-erase@example.test", name="A", password="pw")["user_id"]
    anden = user_db.create_user(email="inbox-keep@example.test", name="B", password="pw")["user_id"]
    monkeypatch.setattr(inbox_identity, "verificerede_aliaser", lambda k: (k, DISCORD) if k == uid else (k,))
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    with connect() as conn:
        db_inbox._ensure_skema(conn)
        conn.execute("DELETE FROM inbox_items")
    yield type("M", (), {"uid": uid, "anden": anden, "db": db_inbox, "connect": staticmethod(connect), "identity": inbox_identity})
    with connect() as conn:
        conn.execute("DELETE FROM inbox_items")


def _post(m, bruger, kilde):
    with m.connect() as c:
        c.execute("INSERT INTO inbox_items (bruger_id,kildetype,kilde_id,status,created_at) VALUES (?,?,?,?,?)",
                  (bruger, "nexus", kilde, "aaben", "2026-12-24T00:00:00"))


def _ejere(m):
    with m.connect() as c:
        return sorted(r[0] for r in c.execute("SELECT bruger_id FROM inbox_items"))


def test_hard_erase_sletter_kanonisk_og_frosset_alias_men_ingen_andre(miljo):
    m = miljo
    for b, k in ((m.uid, "a"), (DISCORD, "b"), (m.anden, "c"), ("bjorn", "d"), (DISCORD + "9", "e"), ("x" + m.uid, "f")):
        _post(m, b, k)
    r = de.erase_user(m.uid, mode="hard")
    assert r["error"] == "key_backend_provenance_unknown"
    assert r["scoped_cleanup"]["inbox_items"] == 2
    assert _ejere(m) == sorted([m.anden, "bjorn", DISCORD + "9", "x" + m.uid])      # workspace-navn, præfiks-lookalikes og andre urørt


def test_retry_er_idempotent_og_den_frosne_maengde_overlever_tombstone(miljo, monkeypatch):
    m = miljo
    _post(m, DISCORD, "b")
    de.erase_user(m.uid, mode="hard")
    # efter tombstone kan resolveren intet svare — mængden er frosset, og et retry med en TOM resolver sletter ikke mindre/mere
    monkeypatch.setattr(m.identity, "verificerede_aliaser", lambda k: ())
    r = de.erase_user(m.uid, mode="hard")
    assert r["scoped_cleanup"]["inbox_items"] == 0 and "inbox_alias_set_unverified" not in r["scoped_cleanup"]
    with m.connect() as c:
        assert sorted(x[0] for x in c.execute("SELECT alias FROM user_erasure_aliases WHERE verified=1")) == sorted([m.uid, DISCORD])


def test_uafgjort_aliasmaengde_sletter_kun_det_kanoniske_id_og_siger_det(miljo, monkeypatch):
    m = miljo
    monkeypatch.setattr(m.identity, "verificerede_aliaser", lambda k: (_ for _ in ()).throw(RuntimeError("resolver nede")))
    _post(m, m.uid, "a")
    _post(m, DISCORD, "b")
    r = de.erase_user(m.uid, mode="hard")
    assert r["scoped_cleanup"]["inbox_items"] == 1 and r["scoped_cleanup"]["inbox_alias_set_unverified"] == 1
    assert _ejere(m) == [DISCORD]                                       # aliasset slettes ALDRIG på gæt


def test_en_aktiv_anden_brugers_id_i_aliasmaengden_slettes_aldrig(miljo, monkeypatch):
    m = miljo
    monkeypatch.setattr(m.identity, "verificerede_aliaser", lambda k: (k, m.anden))     # fejlagtigt/ondsindet frosset id
    _post(m, m.anden, "keep")
    _post(m, m.uid, "a")
    de.erase_user(m.uid, mode="hard")
    assert _ejere(m) == [m.anden]


def test_producenter_og_genoprettelse_afvises_efter_tombstone_via_alle_stier(miljo):
    import sqlite3

    from core.runtime import db_inbox_admission as adm
    m = miljo
    _post(m, DISCORD, "b")
    de.erase_user(m.uid, mode="hard")
    assert _ejere(m) == []
    for bruger in (m.uid, DISCORD):                                       # kanonisk og legacy producent
        r = m.db.opret_eller_hent(bruger_id=bruger, kildetype="nexus", kilde_id="ny")
        assert r == {"status": "fejl", "error": "konto_under_sletning"}
        with pytest.raises(sqlite3.IntegrityError, match="erasure pending"):
            adm.register_occurrence(owner=bruger, kind="reminder", source_id="s", occurrence="o", payload={"tekst": "x"})
    with m.connect() as c, pytest.raises(sqlite3.IntegrityError, match="erasure pending"):
        c.execute("INSERT OR IGNORE INTO inbox_items (bruger_id,kildetype,kilde_id,status,created_at) VALUES (?,?,?,?,?)",
                  (DISCORD, "routine_event", "ev", "aaben", "x"))          # pause-reconciliation-formen
    assert _ejere(m) == []
    r = m.db.opret_eller_hent(bruger_id=m.anden, kildetype="nexus", kilde_id="ok")       # andre brugere er upåvirkede
    assert r["status"] == "ok"


def test_migrering_kan_ikke_flytte_en_raekke_ind_under_et_blokeret_id(miljo):
    import sqlite3
    m = miljo
    de.erase_user(m.uid, mode="hard")
    _post(m, m.anden, "x")
    with m.connect() as c, pytest.raises(sqlite3.IntegrityError, match="erasure pending"):
        c.execute("UPDATE inbox_items SET bruger_id = ? WHERE bruger_id = ?", (DISCORD, m.anden))


def test_fejl_midtvejs_ruller_indbakken_tilbage_sammen_med_de_oevrige_lag(miljo):
    m = miljo
    _post(m, DISCORD, "b")
    with m.connect() as c:
        c.execute("CREATE TRIGGER blokér_sletning BEFORE DELETE ON inbox_items BEGIN SELECT RAISE(ABORT,'fixture'); END")
    r = de.erase_user(m.uid, mode="hard")
    assert r["error"] == "cleanup_incomplete"
    assert _ejere(m) == [DISCORD]
    with m.connect() as c:
        c.execute("DROP TRIGGER blokér_sletning")
    assert de.erase_user(m.uid, mode="hard")["scoped_cleanup"]["inbox_items"] == 1 and _ejere(m) == []
