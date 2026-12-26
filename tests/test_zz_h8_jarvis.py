"""H8 korrekt — Jarvis' isolerede syntetiske kontrol.

Binder en gyldig syntetisk vektor til den FAKTISKE kildes source_table/source_id
(i modsaetning til Opus' probe, der brugte en ikke-eksisterende text-kolonne og
dermed fik source_table='x' + tilfaeldigt source_id).

Ingen model, ingen produktion, ingen cleanup i drift.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from uuid import uuid4

import numpy as np


def _assert_isolated(tmp_path) -> None:
    """Stop ved uklar isolation: DB_PATH skal ligge under testens tmp-mappe.

    Uden denne check kan en laekket JARVIS_HOME i miljoeet faa vagten til at
    pege paa en gammel tmp-sti og fejle med en forvirrende besked.
    """
    from core.runtime import db_core

    dbp = Path(db_core.DB_PATH).resolve()
    if Path(tmp_path).resolve() not in dbp.parents:
        raise AssertionError(
            f"testen er ikke isoleret: db_core.DB_PATH={dbp} ligger ikke under {tmp_path}"
        )


def _vec(dim: int) -> bytes:
    v = np.zeros(dim, dtype=np.float32)
    v[0] = 1.0
    return v.tobytes()


def _seed_brain_with_embedding(conn, uid: str, marker: str, *, dim: int, model_version: str):
    from core.runtime import db_private_brain, db_embeddings

    db_private_brain._ensure_private_brain_records_table(conn)
    db_embeddings._ensure_memory_embeddings_table(conn)
    rec_id = f"brn-{uuid4().hex}"
    now = "2026-12-26T12:00:00+00:00"
    conn.execute(
        "INSERT INTO private_brain_records (record_id, summary, user_id, status, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?)",
        (rec_id, f"note {marker}", uid, "active", now, now),
    )
    conn.execute(
        "INSERT INTO memory_embeddings (source_table, source_id, modality, content_hash, embedding, model_version, indexed_at) "
        "VALUES (?,?,?,?,?,?,?)",
        (
            "private_brain_records",
            rec_id,
            "thought-stream-fragment",
            hashlib.sha256(marker.encode()).hexdigest(),
            _vec(dim),
            model_version,
            now,
        ),
    )
    return rec_id


def test_h8_delete_all_embedding_rest_and_control(isolated_runtime, tmp_path):
    from core.runtime.db_core import connect
    from core.services import account_data_controls as adc
    from core.services import semantic_memory as sm

    _assert_isolated(tmp_path)
    uid1 = f"probe-u1-{uuid4().hex[:8]}"
    uid2 = f"probe-u2-{uuid4().hex[:8]}"
    model_version = sm._memory_model_version()
    dim = 3072 if "openai" in model_version else 768
    marker = "zqprobe" + uuid4().hex[:10]

    with connect() as c:
        rec1 = _seed_brain_with_embedding(c, uid1, marker, dim=dim, model_version=model_version)
        rec2 = _seed_brain_with_embedding(c, uid2, marker + "-kontrol", dim=dim, model_version=model_version)
        c.commit()
        before1 = c.execute(
            "SELECT COUNT(*) FROM memory_embeddings WHERE source_table='private_brain_records' AND source_id=?",
            (rec1,),
        ).fetchone()[0]
        before2 = c.execute(
            "SELECT COUNT(*) FROM memory_embeddings WHERE source_table='private_brain_records' AND source_id=?",
            (rec2,),
        ).fetchone()[0]
    print("H8b before embeddings:", before1, before2, "dim", dim, "model", model_version)
    assert before1 == 1 and before2 == 1

    adc.delete_all(uid1)

    with connect() as c:
        after1 = c.execute(
            "SELECT COUNT(*) FROM memory_embeddings WHERE source_table='private_brain_records' AND source_id=?",
            (rec1,),
        ).fetchone()[0]
        after2 = c.execute(
            "SELECT COUNT(*) FROM memory_embeddings WHERE source_table='private_brain_records' AND source_id=?",
            (rec2,),
        ).fetchone()[0]
        brain1 = c.execute("SELECT COUNT(*) FROM private_brain_records WHERE record_id=?", (rec1,)).fetchone()[0]
        brain2 = c.execute("SELECT COUNT(*) FROM private_brain_records WHERE record_id=?", (rec2,)).fetchone()[0]
    print(
        "H8b after delete_all: emb1", after1, "emb2(kontrol)", after2,
        "brain1", brain1, "brain2", brain2,
    )
    assert brain1 == 0, "kilden skal vaere slettet"
    assert brain2 == 1, "kontrollen hos anden ejer skal vaere intakt"

    auth = sm._authorized_private_ids("private_brain_records", [rec1], (uid1,))
    print("H8b authorized_private_ids for slettet record:", auth)
    assert rec1 not in auth, "slettet record maa ikke autoriseres"


def test_h8_erase_user_hard_embedding(isolated_runtime, tmp_path):
    from core.runtime.db_core import connect
    from core.services import data_erasure
    from core.services import semantic_memory as sm

    _assert_isolated(tmp_path)
    uid1 = f"probe-h1-{uuid4().hex[:8]}"
    uid2 = f"probe-h2-{uuid4().hex[:8]}"
    model_version = sm._memory_model_version()
    dim = 3072 if "openai" in model_version else 768
    marker = "zqprobe" + uuid4().hex[:10]

    with connect() as c:
        rec1 = _seed_brain_with_embedding(c, uid1, marker, dim=dim, model_version=model_version)
        rec2 = _seed_brain_with_embedding(c, uid2, marker + "-kontrol", dim=dim, model_version=model_version)
        c.commit()

    res = data_erasure.erase_user(uid1, mode="hard")
    print("H8b erase_user hard result:", str(res)[:400])

    with connect() as c:
        emb1 = c.execute(
            "SELECT COUNT(*) FROM memory_embeddings WHERE source_table='private_brain_records' AND source_id=?",
            (rec1,),
        ).fetchone()[0]
        emb2 = c.execute(
            "SELECT COUNT(*) FROM memory_embeddings WHERE source_table='private_brain_records' AND source_id=?",
            (rec2,),
        ).fetchone()[0]
        brain1 = c.execute("SELECT COUNT(*) FROM private_brain_records WHERE record_id=?", (rec1,)).fetchone()[0]
        brain2 = c.execute("SELECT COUNT(*) FROM private_brain_records WHERE record_id=?", (rec2,)).fetchone()[0]
    print("H8b after erase_user hard: emb1", emb1, "emb2(kontrol)", emb2, "brain1", brain1, "brain2", brain2)
    assert brain2 == 1 and emb2 == 1, "kontrollen hos anden ejer skal vaere intakt"
