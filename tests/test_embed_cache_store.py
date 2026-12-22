"""Den vedvarende, delte embedding-cache mellem os og OpenAI."""
from __future__ import annotations

import numpy as np
import pytest

from core.services import embed_cache_store as ecs

MODEL = "text-embedding-3-large"


@pytest.fixture
def lager(tmp_path, monkeypatch):
    monkeypatch.setattr(ecs, "_path", lambda: tmp_path / "embed_cache.db")
    ecs._local.__dict__.clear()
    yield ecs
    ecs._local.__dict__.clear()


def _v(seed, dim=3072):
    return np.random.default_rng(seed).normal(size=dim).astype(np.float32)


def test_roundtrip_og_selve_teksten_gemmes_aldrig(lager, tmp_path):
    v = _v(1)
    lager.put_many(MODEL, {"hemmelig soegetekst": v})
    hit = lager.get_many(MODEL, ["hemmelig soegetekst", "ukendt"])
    assert set(hit) == {"hemmelig soegetekst"}
    assert np.allclose(hit["hemmelig soegetekst"], v, atol=2e-2)         # float16-tab
    raa = (tmp_path / "embed_cache.db").read_bytes()
    assert b"hemmelig soegetekst" not in raa                              # kun hashen ligger paa disk


def test_en_anden_model_rammer_ikke(lager):
    lager.put_many(MODEL, {"x": _v(2)})
    assert lager.get_many("anden-model", ["x"]) == {}


def test_nulvektor_fra_et_fejlet_kald_gemmes_aldrig(lager):
    lager.put_many(MODEL, {"fejlet": np.zeros(3072, np.float32)})
    assert lager.get_many(MODEL, ["fejlet"]) == {}


def test_to_forbindelser_ser_hinandens_skrivninger(lager, tmp_path):
    """api og runtime er to processer: en skrivning i den ene skal findes i den anden."""
    import sqlite3
    lager.put_many(MODEL, {"delt": _v(3)})
    andre = sqlite3.connect(tmp_path / "embed_cache.db")
    assert andre.execute("SELECT COUNT(*) FROM embed_cache").fetchone()[0] == 1
    andre.close()


def test_loftet_sletter_de_aeldst_brugte(lager):
    for i in range(30):
        lager.put_many(MODEL, {f"t{i}": _v(i, 16)})
    conn = lager._conn()
    conn.execute("UPDATE embed_cache SET used_at = used_at - 1000 WHERE key = ?", (lager._key(MODEL, "t0"),))
    conn.commit()
    assert lager.prune(conn, max_rows=20) > 0
    (n,) = conn.execute("SELECT COUNT(*) FROM embed_cache").fetchone()
    assert n <= 20
    assert lager.get_many(MODEL, ["t0"]) == {}                            # den aeldste røg først
    assert lager.get_many(MODEL, ["t29"]) != {}


def test_en_defekt_database_er_et_miss_ikke_en_fejl(lager, tmp_path, monkeypatch):
    monkeypatch.setattr(lager, "_conn", lambda: (_ for _ in ()).throw(RuntimeError("disk fuld")))
    assert lager.get_many(MODEL, ["x"]) == {}
    lager.put_many(MODEL, {"x": _v(4)})                                   # kaster ikke


def test_l2_sparer_et_openai_kald_og_overlever_en_ny_proces(lager, monkeypatch):
    from core.services import brain_embeddings as be

    monkeypatch.setattr(lager, "enabled", lambda: True)
    kald = []
    monkeypatch.setattr(be, "_openai_embed_texts", lambda texts: kald.append(list(texts)) or [_v(9) for _ in texts])
    with be._BRAIN_EMBED_CACHE_LOCK:
        be._BRAIN_EMBED_CACHE.clear()
    forste = be._openai_embed_cached(["en soegning"])[0]
    with be._BRAIN_EMBED_CACHE_LOCK:
        be._BRAIN_EMBED_CACHE.clear()                                     # som en ny proces: tom L1
    lager._local.__dict__.clear()                                         # ... og en ny forbindelse
    anden = be._openai_embed_cached(["en soegning"])[0]
    assert len(kald) == 1                                                 # kun ét kald til OpenAI
    assert np.allclose(forste, anden, atol=2e-2)


def test_l2_er_slaaet_fra_som_standard(lager, monkeypatch):
    import core.runtime.secrets as secrets
    monkeypatch.setattr(secrets, "read_runtime_key", lambda k, *a, **kw: "")
    assert ecs.enabled() is False


def test_cache_filen_er_kun_laesbar_for_ejeren(lager, tmp_path):
    import os
    import stat
    lager.put_many(MODEL, {"x": _v(5)})
    for suffix in ("", "-wal", "-shm"):
        fil = f"{tmp_path / 'embed_cache.db'}{suffix}"
        if os.path.exists(fil):
            assert stat.S_IMODE(os.stat(fil).st_mode) == 0o600, fil
