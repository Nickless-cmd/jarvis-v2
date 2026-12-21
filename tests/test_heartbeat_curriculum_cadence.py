"""Tests for curriculum-kadencen — materialisering uden om action-vaelgeren.

Maalt 20/11-2026: `generate_curriculum` blev aldrig valgt som action (nul
raekker i heartbeat_runtime_ticks), saa materialiseringen var doed kode og
confidence_by_domain stod fast paa 0,32.
"""
from __future__ import annotations

import pytest


def test_hjerteslaget_kalder_curriculum_kadencen():
    """Tik-funktionen skal kalde kadencen — uanset hvilken action der vaelges.

    Maalt 20/11-2026: `generate_curriculum` blev aldrig valgt som action, saa
    materialiseringen var doed kode. Denne test beviser WIRING: kaldet staar i
    `_run_heartbeat_tick_locked` selv, ikke i en action-gren.

    Den parses frem for at koere tikket: et fuldt tik kalder LLM-providers, og
    husets test-vagt standser netadgang — det ville maale nettet, ikke wiringen.
    """
    import ast
    import inspect
    import textwrap

    import core.services.heartbeat_runtime as hr

    kilde = textwrap.dedent(inspect.getsource(hr._run_heartbeat_tick_locked))
    trae = ast.parse(kilde)
    kald = [
        n
        for n in ast.walk(trae)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and n.func.id == "tick_curriculum_cadence"
    ]
    assert kald, "tik-funktionen kalder ikke curriculum-kadencen"


def test_kadencen_fyrer_paa_tid_ikke_paa_tik(tmp_path, monkeypatch):
    """Gaten maaler TID siden sidste materialisering — ikke et tik-tal.

    Et tik tager ~8,2 min (maalt), og `_HEARTBEAT_TICK_COUNTER` nulstilles ved
    genstart. En tik-baseret gate naar derfor aldrig sin graense i drift.
    """
    import sqlite3 as _sql
    from datetime import UTC, datetime, timedelta

    from core.services import heartbeat_curriculum_cadence as cad
    from core.services import self_experiments as se

    import core.runtime.db_core as db_core

    db = tmp_path / "kadence.db"
    monkeypatch.setattr(db_core, "DB_PATH", db)  # db_path skal matche db_core
    with _sql.connect(db) as conn:
        conn.execute(
            "CREATE TABLE runtime_tasks (id TEXT, origin TEXT, created_at TEXT)"
        )

    kald: list[dict] = []
    monkeypatch.setattr(
        se,
        "materialize_learning_curriculum_tasks",
        lambda **kw: kald.append(kw) or {"created": 1, "task_ids": ["x"]},
    )

    t0 = datetime(2026, 11, 20, 4, 0, tzinfo=UTC)

    # 1) Ingen tidligere koersel -> fyrer.
    assert cad.tick_curriculum_cadence(now=t0, db_path=str(db)) is not None
    assert len(kald) == 1

    # 2) Netop materialiseret -> fyrer IKKE, heller ikke efter 30 min.
    with _sql.connect(db) as conn:
        conn.execute(
            "INSERT INTO runtime_tasks VALUES ('a','heartbeat:curriculum-cadence',?)",
            (t0.isoformat(),),
        )
    assert cad.tick_curriculum_cadence(now=t0 + timedelta(minutes=30), db_path=str(db)) is None
    assert len(kald) == 1

    # 3) Over intervallet -> fyrer igen.
    assert cad.tick_curriculum_cadence(now=t0 + timedelta(minutes=61), db_path=str(db)) is not None
    assert len(kald) == 2


# ---------------------------------------------------------------------------
# side-58f35cc7cf — `db_path` maa aldrig styre kun LAESNINGEN.
# ---------------------------------------------------------------------------


def _to_baser(tmp_path, monkeypatch):
    """To skema-komplette baser: `aktiv` er den db_core peger paa, `fremmed`
    er den kalderen angiver som `db_path`. Curriculum-planen er stubbet til
    ét item, saa kun skrive-stien afproeves."""
    import core.runtime.db_core as db_core
    from core.runtime.db_schema import init_db
    from core.services import self_experiments as se

    aktiv = tmp_path / "aktiv.db"
    fremmed = tmp_path / "fremmed.db"
    for sti in (aktiv, fremmed):
        monkeypatch.setattr(db_core, "DB_PATH", sti)
        init_db()
    monkeypatch.setattr(db_core, "DB_PATH", aktiv)
    monkeypatch.setattr(
        se,
        "generate_learning_curriculum",
        lambda **_kw: {
            "candidates": [
                {"focus": "f", "suggestion": "s", "priority": 0.5, "domain": "testdomaene-x"}
            ]
        },
    )
    return aktiv, fremmed


def _antal_curriculum_tasks(sti) -> int:
    import sqlite3 as _sql

    with _sql.connect(f"file:{sti}?mode=ro", uri=True) as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM runtime_tasks WHERE origin='heartbeat:curriculum-cadence'"
        ).fetchone()[0]


def test_eksplicit_db_path_skriver_aldrig_i_en_anden_base(tmp_path, monkeypatch):
    """Maalt 20/11-2026 04:24Z: et kald med teststi skrev tre tasks i den
    levende base. Nu: db_path != db_core's base -> afvist, intet skrevet."""
    from datetime import UTC, datetime

    from core.services import heartbeat_curriculum_cadence as cad

    aktiv, fremmed = _to_baser(tmp_path, monkeypatch)
    res = cad.tick_curriculum_cadence(
        now=datetime(2026, 11, 20, 4, 0, tzinfo=UTC), db_path=str(fremmed)
    )
    assert res is not None and res.get("refused") == "db_path_mismatch"
    assert _antal_curriculum_tasks(aktiv) == 0, "skrev i db_core's base trods anden db_path"
    assert _antal_curriculum_tasks(fremmed) == 0


def test_matchende_db_path_skriver_i_den_laeste_base(tmp_path, monkeypatch):
    from datetime import UTC, datetime

    from core.services import heartbeat_curriculum_cadence as cad

    aktiv, _ = _to_baser(tmp_path, monkeypatch)
    res = cad.tick_curriculum_cadence(
        now=datetime(2026, 11, 20, 4, 0, tzinfo=UTC), db_path=str(aktiv)
    )
    assert res is not None and res["created"] == 1
    assert _antal_curriculum_tasks(aktiv) == 1


# ---------------------------------------------------------------------------
# side-695d95f252 — desk-maalingen skal fyres af kadencen, ikke af hånden.
# ---------------------------------------------------------------------------


def test_desk_kadencen_kalder_record_uden_manuelt_kald(tmp_path, monkeypatch):
    from datetime import UTC, datetime, timedelta

    import core.runtime.db_core as db_core
    from core.services import desk_render_capability as drc
    from core.services import heartbeat_curriculum_cadence as cad

    monkeypatch.setattr(db_core, "DB_PATH", tmp_path / "x.db")
    monkeypatch.setattr(cad, "_spawn", lambda fn: fn())  # synkront i testen
    # RAM-vagten maaler vaertsmaskinen; uden denne patch afhaenger testen af
    # hvor meget der er ledigt hvor den koerer.
    monkeypatch.setattr(cad, "_tilgaengelig_ram_bytes", lambda: 64 * 1024**3)
    kald: list[int] = []
    monkeypatch.setattr(drc, "record", lambda **kw: kald.append(1) or {"measured": True, "ok": True})
    # 23/11-2026: de to målere deler ÉN vitest-kørsel. Uden denne patch kører
    # `_maal_desk` den ægte suite her (~140 s) — og testen måler ingenting.
    koersler: list[int] = []
    monkeypatch.setattr(
        drc,
        "koer_suiten",
        lambda **kw: koersler.append(1) or (0, "      Tests  9 passed (9)\n", None),
    )
    # 23/11-2026: kadencen kalder NU ogsaa pacing-maalingen (underdomaenerne).
    # Uden denne patch koerer den aegte vitest-suite i testen (~45 s) og timer ud.
    from core.services import desk_pacing_capability as dpc

    monkeypatch.setattr(dpc, "record", lambda **kw: {"ok": True, "skrevet": {}})

    t0 = datetime(2026, 11, 20, 4, 0, tzinfo=UTC)
    assert cad.tick_desk_measurement_cadence(now=t0) == {"started": True, "at": t0.isoformat(timespec="seconds")}
    assert kald == [1], "kadencen kaldte ikke record()"

    # Inden for intervallet: ingen ny maaling.
    assert cad.tick_desk_measurement_cadence(now=t0 + timedelta(hours=1)) is None
    assert kald == [1]

    # Efter intervallet: igen.
    cad.tick_desk_measurement_cadence(
        now=t0 + timedelta(seconds=cad.DESK_MEASUREMENT_INTERVAL_SECONDS + 1)
    )
    assert kald == [1, 1]
    assert koersler == [1, 1], (
        "hver kadence-kørsel skal dele ÉN vitest-kørsel mellem de to målere"
    )


def test_hjerteslaget_kalder_desk_kadencen():
    import ast
    import inspect
    import textwrap

    import core.services.heartbeat_runtime as hr

    trae = ast.parse(textwrap.dedent(inspect.getsource(hr._run_heartbeat_tick_locked)))
    assert any(
        isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and n.func.id == "tick_desk_measurement_cadence"
        for n in ast.walk(trae)
    )


# ---------------------------------------------------------------------------
# 21/12-2026 — desk-maalingen maa ikke starte naar der ikke er RAM til den.
#
# MAALT: kl. 10:09 startede kadencen `npx vitest run` (5-6 GB peak, plus fire
# Chromium) med ~8-9 GB `MemAvailable`. Containeren thrashede (iowait 73 %,
# load 212) og maatte genstartes. De tre kørsler der gik godt startede med
# 10, 11 og 14 GB. Graensen er 10 GiB.
# ---------------------------------------------------------------------------

GIB = 1024**3


def _desk_kadence(tmp_path, monkeypatch, tilgaengelig):
    """Opsaet kadencen med en falsk RAM-maaling; returnér (modul, koersler)."""
    import core.runtime.db_core as db_core
    from core.services import desk_pacing_capability as dpc
    from core.services import desk_render_capability as drc
    from core.services import heartbeat_curriculum_cadence as cad

    monkeypatch.setattr(db_core, "DB_PATH", tmp_path / "x.db")
    monkeypatch.setattr(cad, "_spawn", lambda fn: fn())
    monkeypatch.setattr(cad, "_tilgaengelig_ram_bytes", lambda: tilgaengelig[0])
    koersler: list[int] = []
    monkeypatch.setattr(
        drc, "koer_suiten",
        lambda **kw: koersler.append(1) or (0, "      Tests  9 passed (9)\n", None),
    )
    monkeypatch.setattr(drc, "record", lambda **kw: {"measured": True, "ok": True})
    monkeypatch.setattr(dpc, "record", lambda **kw: {"ok": True, "skrevet": {}})
    return cad, koersler


def test_desk_kadencen_venter_naar_ram_er_for_lavt_og_proever_igen(tmp_path, monkeypatch):
    from datetime import UTC, datetime, timedelta

    tilgaengelig = [int(8.5 * GIB)]  # 21/12 10:09: den maaling der toemte containeren
    cad, koersler = _desk_kadence(tmp_path, monkeypatch, tilgaengelig)
    t0 = datetime(2026, 12, 21, 10, 9, tzinfo=UTC)

    # For lidt RAM: ingen vitest, intet resultat.
    assert cad.tick_desk_measurement_cadence(now=t0) is None
    assert koersler == []

    # Ingen stempel skrevet — ellers ville maalingen vente 6 timer paa et tik
    # der aldrig koerte. Naeste tik (8 min senere) proever igen.
    tilgaengelig[0] = 12 * GIB
    assert cad.tick_desk_measurement_cadence(now=t0 + timedelta(minutes=8)) == {
        "started": True,
        "at": (t0 + timedelta(minutes=8)).isoformat(timespec="seconds"),
    }
    assert koersler == [1]


@pytest.mark.parametrize(
    "tilgaengelig, forventet_start",
    [
        (10 * GIB - 1, False),  # en byte under graensen
        (10 * GIB, True),  # praecis paa graensen
        (None, True),  # /proc/meminfo ulaeseligt: vagten maa ikke lamme maalingen
    ],
)
def test_desk_kadencens_ram_graense(tmp_path, monkeypatch, tilgaengelig, forventet_start):
    from datetime import UTC, datetime

    cad, koersler = _desk_kadence(tmp_path, monkeypatch, [tilgaengelig])
    t0 = datetime(2026, 12, 21, 10, 9, tzinfo=UTC)

    res = cad.tick_desk_measurement_cadence(now=t0)

    assert (res is not None) is forventet_start
    assert koersler == ([1] if forventet_start else [])
    assert cad.DESK_MEASUREMENT_MIN_AVAILABLE_BYTES == 10 * GIB


def test_tilgaengelig_ram_laeser_memavailable(tmp_path, monkeypatch):
    from core.services import heartbeat_curriculum_cadence as cad

    fil = tmp_path / "meminfo"
    fil.write_text("MemTotal:       26214400 kB\nMemFree:         1000 kB\nMemAvailable:   17000000 kB\n")
    monkeypatch.setattr(cad, "_MEMINFO_PATH", fil)
    assert cad._tilgaengelig_ram_bytes() == 17000000 * 1024

    fil.write_text("MemTotal:       26214400 kB\n")  # ingen MemAvailable
    assert cad._tilgaengelig_ram_bytes() is None

    monkeypatch.setattr(cad, "_MEMINFO_PATH", tmp_path / "findes-ikke")
    assert cad._tilgaengelig_ram_bytes() is None
