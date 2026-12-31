"""Tests for `core/services/brain_vector_cache.py`.

Baggrund (målt 27/9-2026 på CT105, 13.541 aktive poster): `search_brain_scored`
regnede cosinus én række ad gangen — 56,9 ms, mod 2,6 ms for den samme
udregning som ÉN matmul. Cachen findes for at matricen ikke skal bygges forfra
ved hver søgning (`frombuffer`+`stack` koster 22-28 ms).

Det farlige ved en cache er ikke farten, det er at den kan servere noget
forældet. Derfor pinner testene her tre ting: at resultatet er NØJAGTIG det
den gamle rækkevise formel gav, at nøglen indeholder `indexed_at` så en
omskrevet række ikke kan serveres gammel, og at cachen tømmes når databasen
under den skifter — ellers ville modul-tilstanden lække mellem tests.
"""

from __future__ import annotations

import numpy as np
import pytest

import core.services.brain_vector_cache as bvc
import core.services.jarvis_brain as jb


@pytest.fixture
def brain_db(tmp_path, monkeypatch):
    """Isoleret index-database — rører aldrig runtime-tilstanden."""
    sti = tmp_path / "brain_index.sqlite"
    monkeypatch.setattr(jb, "index_db_path", lambda: sti)
    bvc.ryd()
    yield sti
    bvc.ryd()


def _indsaet(
    vektorer: dict[str, np.ndarray],
    *,
    indexed_at: str = "2026-01-01T00:00:00+00:00",
) -> None:
    conn = jb.connect_index()
    try:
        for eid, v in vektorer.items():
            conn.execute(
                """INSERT OR REPLACE INTO brain_index
                   (id, path, kind, visibility, domain, title, created_at,
                    updated_at, file_hash, embedding, embedding_dim, indexed_at)
                   VALUES (?, ?, 'fakta', 'personal', 'test', ?,
                           '2026-01-01T00:00:00+00:00',
                           '2026-01-01T00:00:00+00:00', 'h', ?, ?, ?)""",
                (eid, f"p/{eid}.md", eid, v.astype(np.float32).tobytes(),
                 int(v.shape[0]), indexed_at),
            )
        conn.commit()
    finally:
        conn.close()


def _raekkevis(qv: np.ndarray, v: np.ndarray) -> float:
    """Præcis den formel `search_brain_scored` brugte før vektoriseringen."""
    denom = float(np.linalg.norm(qv) * np.linalg.norm(v)) or 1e-9
    return float(np.dot(qv, v) / denom)


class TestSammeSvarSomFoer:
    def test_cosinus_matcher_den_raekkevise_formel(self, brain_db) -> None:
        rng = np.random.default_rng(7)
        vektorer = {
            f"brn_{i}": rng.standard_normal(768).astype(np.float32)
            for i in range(20)
        }
        _indsaet(vektorer)
        qv = rng.standard_normal(768).astype(np.float32)

        noegler = [(eid, "2026-01-01T00:00:00+00:00") for eid in vektorer]
        faaet = bvc.cosinus(noegler, qv)
        ventet = np.array([_raekkevis(qv, vektorer[eid]) for eid, _ in noegler])

        assert faaet.shape == (20,)
        np.testing.assert_allclose(faaet, ventet, rtol=1e-5, atol=1e-6)

    def test_raekkefoelgen_foelger_noeglerne(self, brain_db) -> None:
        """Kalderen parrer resultatet med sin egen liste — rækkefølgen ER kontrakten."""
        a = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        b = np.array([0.0, 1.0, 0.0], dtype=np.float32)
        _indsaet({"brn_a": a, "brn_b": b})
        qv = np.array([1.0, 0.0, 0.0], dtype=np.float32)

        frem = bvc.cosinus([("brn_a", "2026-01-01T00:00:00+00:00"),
                            ("brn_b", "2026-01-01T00:00:00+00:00")], qv)
        bagud = bvc.cosinus([("brn_b", "2026-01-01T00:00:00+00:00"),
                             ("brn_a", "2026-01-01T00:00:00+00:00")], qv)

        assert frem[0] == pytest.approx(1.0, abs=1e-6)
        assert frem[1] == pytest.approx(0.0, abs=1e-6)
        assert bagud[0] == pytest.approx(0.0, abs=1e-6)
        assert bagud[1] == pytest.approx(1.0, abs=1e-6)

    def test_tom_noegleliste(self, brain_db) -> None:
        assert bvc.cosinus([], np.ones(3, dtype=np.float32)).shape == (0,)


class TestCachenHolder:
    def test_andet_kald_roerer_ikke_databasen(self, brain_db, monkeypatch) -> None:
        """Hele pointen: vektorerne må kun hentes én gang."""
        _indsaet({"brn_a": np.array([1.0, 2.0, 3.0], dtype=np.float32)})
        qv = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        noegler = [("brn_a", "2026-01-01T00:00:00+00:00")]
        foerste = bvc.cosinus(noegler, qv)

        aegte_connect = jb.connect_index
        kald: list[int] = []

        def taeller():
            kald.append(1)
            return aegte_connect()

        monkeypatch.setattr(jb, "connect_index", taeller)
        andet = bvc.cosinus(noegler, qv)

        assert kald == []
        np.testing.assert_allclose(andet, foerste)

    def test_en_ny_post_henter_kun_den_nye(self, brain_db, monkeypatch) -> None:
        _indsaet({"brn_a": np.array([1.0, 0.0, 0.0], dtype=np.float32)})
        qv = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        bvc.cosinus([("brn_a", "2026-01-01T00:00:00+00:00")], qv)

        _indsaet({"brn_b": np.array([0.0, 1.0, 0.0], dtype=np.float32)})
        aegte_execute_ider: list[list] = []
        aegte_connect = jb.connect_index

        class Opsnapper:
            """`sqlite3.Connection.execute` er skrivebeskyttet — derfor en proxy."""

            def __init__(self, conn):
                self._conn = conn

            def execute(self, sql, params=()):
                if "SELECT" in sql and "embedding" in sql:
                    aegte_execute_ider.append(list(params))
                return self._conn.execute(sql, params)

            def __getattr__(self, navn):
                return getattr(self._conn, navn)

        monkeypatch.setattr(jb, "connect_index", lambda: Opsnapper(aegte_connect()))
        ud = bvc.cosinus([("brn_a", "2026-01-01T00:00:00+00:00"),
                          ("brn_b", "2026-01-01T00:00:00+00:00")], qv)

        assert aegte_execute_ider == [["brn_b"]], aegte_execute_ider
        assert ud[0] == pytest.approx(1.0, abs=1e-6)
        assert ud[1] == pytest.approx(0.0, abs=1e-6)


class TestCachenKanIkkeServereNogetForaeldet:
    def test_ny_indexed_at_henter_vektoren_igen(self, brain_db) -> None:
        """Nøglen er (id, indexed_at) — ikke bare id. Var den bare id'et,
        ville en omskrevet post blive serveret med sin gamle vektor for evigt."""
        qv = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        _indsaet({"brn_a": np.array([0.0, 1.0, 0.0], dtype=np.float32)},
                 indexed_at="2026-01-01T00:00:00+00:00")
        foer = bvc.cosinus([("brn_a", "2026-01-01T00:00:00+00:00")], qv)
        assert foer[0] == pytest.approx(0.0, abs=1e-6)

        _indsaet({"brn_a": np.array([1.0, 0.0, 0.0], dtype=np.float32)},
                 indexed_at="2026-02-02T00:00:00+00:00")
        efter = bvc.cosinus([("brn_a", "2026-02-02T00:00:00+00:00")], qv)
        assert efter[0] == pytest.approx(1.0, abs=1e-6)

    def test_cachen_nulstilles_naar_databasen_skifter(
        self, tmp_path, monkeypatch
    ) -> None:
        """Værn mod at modul-tilstand lækker mellem tests med genbrugte id'er."""
        bvc.ryd()
        qv = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        noegle = [("brn_a", "2026-01-01T00:00:00+00:00")]

        en = tmp_path / "en.sqlite"
        monkeypatch.setattr(jb, "index_db_path", lambda: en)
        _indsaet({"brn_a": np.array([0.0, 1.0, 0.0], dtype=np.float32)})
        assert bvc.cosinus(noegle, qv)[0] == pytest.approx(0.0, abs=1e-6)

        to = tmp_path / "to.sqlite"
        monkeypatch.setattr(jb, "index_db_path", lambda: to)
        _indsaet({"brn_a": np.array([1.0, 0.0, 0.0], dtype=np.float32)})
        assert bvc.cosinus(noegle, qv)[0] == pytest.approx(1.0, abs=1e-6)
        bvc.ryd()


class TestDetDerKanGaaGalt:
    def test_ukendt_noegle_giver_nul_og_vaelter_ikke(self, brain_db) -> None:
        """Rækken kan være slettet mellem kalderens SELECT og cachens hentning."""
        _indsaet({"brn_a": np.array([1.0, 0.0, 0.0], dtype=np.float32)})
        qv = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        ud = bvc.cosinus([("brn_a", "2026-01-01T00:00:00+00:00"),
                          ("brn_findes-ikke", "2026-01-01T00:00:00+00:00")], qv)
        assert ud[0] == pytest.approx(1.0, abs=1e-6)
        assert ud[1] == 0.0

    def test_kun_ukendte_noegler(self, brain_db) -> None:
        qv = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        ud = bvc.cosinus([("brn_x", "t"), ("brn_y", "t")], qv)
        assert list(ud) == [0.0, 0.0]

    def test_nulvektor_giver_nul_og_ikke_nan(self, brain_db) -> None:
        """Den gamle formel havde `or 1e-9` på nævneren; det skal overleve."""
        _indsaet({"brn_nul": np.zeros(3, dtype=np.float32)})
        qv = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        ud = bvc.cosinus([("brn_nul", "2026-01-01T00:00:00+00:00")], qv)
        assert np.isfinite(ud).all()
        assert ud[0] == pytest.approx(0.0, abs=1e-9)

    def test_afvigende_dimension_udelades_i_stedet_for_at_vaelte(
        self, brain_db
    ) -> None:
        _indsaet({"brn_3": np.array([1.0, 0.0, 0.0], dtype=np.float32)})
        _indsaet({"brn_4": np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)})
        qv = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        ud = bvc.cosinus([("brn_3", "2026-01-01T00:00:00+00:00"),
                          ("brn_4", "2026-01-01T00:00:00+00:00")], qv)
        assert ud[0] == pytest.approx(1.0, abs=1e-6)
        assert ud[1] == 0.0


class TestBeggeHentevejeVirker:
    """Der er to: `IN (...)` for de få, og en fuld hentning for de mange.

    Uden en test pr. vej kan den ene være brækket uden at noget bliver rødt —
    og hvilken vej der tages afhænger af hvor kold cachen er, ikke af koden.
    """

    def _tre(self) -> dict[str, np.ndarray]:
        return {
            "brn_a": np.array([1.0, 0.0, 0.0], dtype=np.float32),
            "brn_b": np.array([0.0, 1.0, 0.0], dtype=np.float32),
            "brn_c": np.array([0.0, 0.0, 1.0], dtype=np.float32),
        }

    def _noegler(self):
        return [(e, "2026-01-01T00:00:00+00:00") for e in ("brn_a", "brn_b", "brn_c")]

    def test_faa_manglende_gaar_gennem_in_listen(self, brain_db, monkeypatch) -> None:
        monkeypatch.setattr(bvc, "_FULD_HENTNING_GRAENSE", 100)
        _indsaet(self._tre())
        qv = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        ud = bvc.cosinus(self._noegler(), qv)
        np.testing.assert_allclose(ud, [1.0, 0.0, 0.0], atol=1e-6)

    def test_mange_manglende_gaar_gennem_fuld_hentning(
        self, brain_db, monkeypatch
    ) -> None:
        monkeypatch.setattr(bvc, "_FULD_HENTNING_GRAENSE", 1)
        _indsaet(self._tre())
        qv = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        ud = bvc.cosinus(self._noegler(), qv)
        np.testing.assert_allclose(ud, [1.0, 0.0, 0.0], atol=1e-6)

    def test_fuld_hentning_varmer_ogsaa_de_upurgte(
        self, brain_db, monkeypatch
    ) -> None:
        """En fuld hentning har allerede læst alle blob'er — de skal beholdes,
        ellers henter næste søgning med et andet filter alt forfra."""
        monkeypatch.setattr(bvc, "_FULD_HENTNING_GRAENSE", 1)
        _indsaet(self._tre())
        qv = np.array([1.0, 0.0, 0.0], dtype=np.float32)
        bvc.cosinus(self._noegler()[:2], qv)

        aegte_connect = jb.connect_index
        kald: list[int] = []
        monkeypatch.setattr(
            jb, "connect_index", lambda: (kald.append(1), aegte_connect())[1]
        )
        ud = bvc.cosinus([("brn_c", "2026-01-01T00:00:00+00:00")], qv)
        assert kald == []
        assert ud[0] == pytest.approx(0.0, abs=1e-6)


class TestLoftet:
    def test_over_loftet_bygges_cachen_forfra(self, brain_db, monkeypatch) -> None:
        """Cachen lever i en dæmon der kører i ugevis. Uden loft er den en lækage."""
        monkeypatch.setattr(bvc, "_MAKS_RAEKKER", 2)
        monkeypatch.setattr(bvc, "_FULD_HENTNING_GRAENSE", 100)
        qv = np.array([1.0, 0.0, 0.0], dtype=np.float32)

        _indsaet({"brn_a": np.array([1.0, 0.0, 0.0], dtype=np.float32),
                  "brn_b": np.array([0.0, 1.0, 0.0], dtype=np.float32)})
        bvc.cosinus([("brn_a", "2026-01-01T00:00:00+00:00"),
                     ("brn_b", "2026-01-01T00:00:00+00:00")], qv)
        assert bvc.status()["raekker"] == 2

        _indsaet({"brn_c": np.array([0.0, 0.0, 1.0], dtype=np.float32)})
        ud = bvc.cosinus([("brn_c", "2026-01-01T00:00:00+00:00")], qv)

        # Bygget forfra: kun den nye nøgle er tilbage — og svaret er rigtigt.
        assert bvc.status()["raekker"] == 1
        assert ud[0] == pytest.approx(0.0, abs=1e-6)

    def test_status_rapporterer_hvad_der_ligger(self, brain_db) -> None:
        _indsaet({"brn_a": np.array([1.0, 2.0, 3.0], dtype=np.float32)})
        bvc.cosinus([("brn_a", "2026-01-01T00:00:00+00:00")],
                    np.ones(3, dtype=np.float32))
        st = bvc.status()
        assert st["raekker"] == 1
        assert st["dim"] == 3
        assert st["bytes"] == 12
        assert str(st["db"]).endswith("brain_index.sqlite")

    def test_ryd_toemmer_alt(self, brain_db) -> None:
        _indsaet({"brn_a": np.array([1.0, 2.0, 3.0], dtype=np.float32)})
        bvc.cosinus([("brn_a", "2026-01-01T00:00:00+00:00")],
                    np.ones(3, dtype=np.float32))
        bvc.ryd()
        assert bvc.status() == {"raekker": 0, "dim": 0, "bytes": 0, "db": None}


@pytest.fixture
def prepared_owner(brain_db, monkeypatch, isolated_runtime):
    from core.identity import users, workspace_context as wc
    from core.services import assembly_prewarm as warm
    from types import SimpleNamespace
    monkeypatch.setenv("JARVIS_ENABLE_RUNTIME_SERVICES", "0")
    monkeypatch.setattr(users, "get_owner", lambda: SimpleNamespace(discord_id="u", workspace="w"))
    monkeypatch.setattr(warm, "assembly_prewarm_enabled", lambda: True)
    vals = {"i" + str(i): np.array([i + 1., 1., 0., 0.]) for i in range(520)}
    _indsaet(vals, indexed_at="original")
    token = wc.set_context(workspace_name="w", user_id="u", role="owner", session_id="s")
    try:
        yield warm
    finally:
        wc.reset_context(token)


def test_api_preparation_serves_only_numeric_work_and_preserves_every_score(prepared_owner, monkeypatch):
    keys = [(f"i{i}", "original") for i in range(520)]
    q = np.array([1., 2., 3., 4.], np.float32)
    expected = bvc.cosinus(keys, q)
    bvc.ryd()
    assert prepared_owner.prepare_brain_index()
    assert not prepared_owner.prepare_brain_index()
    # Reading an already prepared matrix must not need a second blob scan.
    monkeypatch.setattr(bvc, "_hent_ind", lambda *a: pytest.fail("redundant query"))
    np.testing.assert_array_equal(expected, bvc.cosinus(keys, q))
    np.testing.assert_array_equal(expected[::-1], bvc.cosinus(keys[::-1], q))


@pytest.mark.parametrize("event", [
    "rewrite", "delete", "owner_epoch", "member", "replace", "reset", "disabled",
    "index_off", "daemon", "subset",
])
def test_warm_source_change_falls_back_to_live_index(prepared_owner, brain_db, monkeypatch, event):
    from core.identity import workspace_context as wc
    from core.services.prompt_owner_cache_epoch import bump_owner_prompt_cache_epoch

    assert prepared_owner.prepare_brain_index()
    if event == "owner_epoch":
        bump_owner_prompt_cache_epoch("u")
    elif event == "member":
        monkeypatch.setattr(wc, "current_role", lambda: "member")
    elif event == "reset":
        bvc.ryd()
    elif event == "disabled":
        monkeypatch.setattr(prepared_owner, "assembly_prewarm_enabled", lambda: False)
    elif event == "index_off":
        monkeypatch.setenv("JARVIS_ASSEMBLY_INDEX_READS", "0")
    elif event == "daemon":
        monkeypatch.setenv("JARVIS_ENABLE_RUNTIME_SERVICES", "1")
    elif event == "subset":
        pass
    else:
        if event == "replace":
            brain_db.rename(brain_db.with_suffix(".old"))
        if event == "delete":
            c = jb.connect_index()
            c.execute("DELETE FROM brain_index WHERE id='i0'")
            c.commit()
            c.close()
        else:
            _indsaet({"i0": np.array([0., 1., 0., 0.])}, indexed_at="original")
    actual = bvc._hent_ind
    seen = []
    def fetch(keys, dim):
        seen.append(len(keys))
        return actual(keys, dim)
    monkeypatch.setattr(bvc, "_hent_ind", fetch)
    keys = [(f"i{i}", "original") for i in range(1 if event == "subset" else 520)]
    value = bvc.cosinus(keys, np.array([1., 0., 0., 0.], np.float32))
    assert seen == [len(keys)]
    assert value[0] == pytest.approx(0. if event in ("delete", "rewrite", "replace") else 2**-0.5)


def test_preparation_does_not_run_on_daemon_or_when_disabled(prepared_owner, monkeypatch):
    monkeypatch.setenv("JARVIS_ENABLE_RUNTIME_SERVICES", "1")
    assert not prepared_owner.prepare_brain_index()
    monkeypatch.setenv("JARVIS_ENABLE_RUNTIME_SERVICES", "0")
    monkeypatch.setattr(prepared_owner, "assembly_prewarm_enabled", lambda: False)
    assert not prepared_owner.prepare_brain_index()
    assert bvc.status()["bytes"] == 0


@pytest.mark.parametrize("change", ["write", "reset", "revoke", "foreground"])
def test_concurrent_change_never_publishes_old_scan(prepared_owner, monkeypatch, change):
    from core.services.prompt_owner_cache_epoch import bump_owner_prompt_cache_epoch

    read = bvc._read_base
    keys = [(f"i{i}", "original") for i in range(520)]
    q = np.array([1., 0., 0., 0.], np.float32)

    def competing(*args):
        result = read(*args)
        assert result is not None
        assert not bvc._LAAS.locked()
        if change == "write":
            _indsaet({"i0": np.array([0., 1., 0., 0.])}, indexed_at="original")
        elif change == "reset":
            bvc.ryd()
        elif change == "revoke":
            bump_owner_prompt_cache_epoch("u")
        else:
            assert bvc.cosinus(keys, q)[0] == pytest.approx(2**-0.5)
        return result

    monkeypatch.setattr(bvc, "_read_base", competing)
    assert not bvc.prepare_base()
    assert bvc._PENDING is None
    assert bvc.cosinus(keys, q)[0] == pytest.approx(0. if change == "write" else 2**-0.5)


def test_new_stamp_rechecks_live_bytes_without_copying_unchanged_matrix(brain_db):
    x = np.array([3., 4., 1.], dtype=np.float32)
    y = np.array([-1., 2., 4.], dtype=np.float32)
    _indsaet({"x": x, "y": y}, indexed_at="a")
    original = bvc.cosinus([("x", "a"), ("y", "a")], x)
    base = bvc._M
    for size, stamp in enumerate(("b", "c", "d"), 3):
        _indsaet({"x": x}, indexed_at=stamp)
        scores = bvc.cosinus([("x", stamp), ("y", "a")], x)
        np.testing.assert_array_equal(scores, original)
        assert np.shares_memory(bvc._M, base)
        assert len(bvc._M) == size and len(base) == 2
        np.testing.assert_array_equal(base, [x, y])
        assert not base.flags.writeable and not bvc._M.flags.writeable
    _indsaet({"x": y}, indexed_at="e")
    updated = bvc.cosinus([("x", "e"), ("x", "d")], x)
    np.testing.assert_allclose(updated, original[::-1])
    assert len(bvc._M) == 6


def test_identical_key_after_replacing_database_or_changing_dimension(brain_db, monkeypatch):
    x = np.array([1., 0.], dtype=np.float32)
    keys = [("a", "t")]
    _indsaet({"a": x}, indexed_at="t")
    np.testing.assert_array_equal(bvc.cosinus(keys, x), [1.])
    with monkeypatch.context() as m:
        alt = brain_db.with_name("new.sqlite")
        m.setattr(jb, "index_db_path", lambda: alt)
        _indsaet({"a": x[::-1]}, indexed_at="t")
    alt.replace(brain_db)
    np.testing.assert_array_equal(bvc.cosinus(keys, x), [0.])
    z = np.array([0., 0., 1.], dtype=np.float32)
    _indsaet({"a": z}, indexed_at="t")
    np.testing.assert_array_equal(bvc.cosinus(keys, z), [1.])
    np.testing.assert_array_equal(bvc.cosinus(keys, x), [0.])


def test_growth_keeps_exact_layout_and_matmul_when_capacity_is_exhausted(brain_db, monkeypatch):
    rng = np.random.default_rng(42)
    query = rng.standard_normal(3072, dtype=np.float32)
    rows = rng.standard_normal((17, 3072), dtype=np.float32)
    allocate = bvc._allocate
    monkeypatch.setattr(bvc, "_allocate", lambda n, dim: tuple(a[:n + 1] for a in allocate(n, dim)))
    _indsaet({f"{i:02}": x for i, x in enumerate(rows)}, indexed_at="t")
    keys = [(f"{i:02}", "t") for i in range(len(rows))]
    bvc.cosinus(keys, query)
    first = bvc._M
    np.testing.assert_array_equal(first, rows)
    for stamp, vector in (("u", rows[0]), ("v", -rows[0])):
        _indsaet({"00": vector}, indexed_at=stamp)
        keys.append(("00", stamp))
        rows = np.concatenate([rows, vector[None, :]])
        expected = (rows @ query) / (np.linalg.norm(rows, axis=1) * float(np.linalg.norm(query)))
        np.testing.assert_array_equal(bvc.cosinus(keys, query), expected)
        np.testing.assert_array_equal(first, rows[:17])
        assert not bvc._M.flags.writeable and not bvc._NORMER.flags.writeable
    assert not np.shares_memory(first, bvc._M)
