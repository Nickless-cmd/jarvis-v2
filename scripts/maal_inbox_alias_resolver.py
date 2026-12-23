#!/usr/bin/env python3
"""Måler alias-resolverens pris på den RIGTIGE database — read-only (ingen skrivninger; flaget sættes kun i denne proces).

p50/p95/p99 (ms, vægur), CPU-tid pr. kald (thread_time), SQL-sætninger pr. kald (sqlite trace), og effekten på de læsestier
alias-bevidstheden berører: ``liste_aktiv``, ``hent`` (miss-stien), og ``decision_for_item`` over de bundne poster (visning/gate-kernen).
Frisk autorisationskontrol erstattes ALDRIG af en cache for at gøre tallene pænere: resolveren måles som den kører.

    python scripts/maal_inbox_alias_resolver.py --canonical <kanonisk-id> --alias <legacy-id> [--n 300]
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _pct(v: list[float], p: float) -> float:
    s = sorted(v)
    return round(s[min(len(s) - 1, max(0, -(-int(p * len(s)) // 100) - 1))], 3) if s else 0.0


def _maal_parallelt(fn, n: int, traade: int) -> dict:
    """Samme funktion fra ``traade`` samtidige tråde (hver tråd egen tråd-forbindelse). Vægur pr. kald; CPU måles for hele kørslen."""
    import threading
    ms: list[float] = []
    lock = threading.Lock()

    def arbejder():
        lokal = []
        for _ in range(n):
            t0 = time.perf_counter()
            fn()
            lokal.append((time.perf_counter() - t0) * 1000.0)
        with lock:
            ms.extend(lokal)
    c0, w0 = time.process_time(), time.perf_counter()
    ts = [threading.Thread(target=arbejder) for _ in range(traade)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    wall = time.perf_counter() - w0
    return {"traade": traade, "kald": len(ms), "p50_ms": _pct(ms, 50), "p95_ms": _pct(ms, 95), "p99_ms": _pct(ms, 99),
            "kald_pr_sek": round(len(ms) / wall, 1), "proces_cpu_ms_pr_kald": round((time.process_time() - c0) * 1000.0 / max(len(ms), 1), 3)}


def _maal(fn, n: int, conn_trace: list[int]) -> dict:
    ms, cpu, sql = [], [], []
    for _ in range(n):
        s0 = len(conn_trace)
        c0 = time.thread_time()
        t0 = time.perf_counter()
        fn()
        ms.append((time.perf_counter() - t0) * 1000.0)
        cpu.append((time.thread_time() - c0) * 1000.0)
        sql.append(len(conn_trace) - s0)
    return {"n": n, "p50_ms": _pct(ms, 50), "p95_ms": _pct(ms, 95), "p99_ms": _pct(ms, 99), "cpu_ms_pr_kald": round(statistics.mean(cpu), 3),
            "sql_pr_kald": round(statistics.mean(sql), 2)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--canonical", required=True)
    ap.add_argument("--alias", required=True)
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--traade", type=int, default=0, help="kør også resolver- og læsestierne fra N samtidige tråde (belastning)")
    a = ap.parse_args()
    from core.runtime import db_inbox, db_inbox_alias
    from core.runtime.db_core import connect
    from core.services import inbox_binding, inbox_identity

    trace: list[int] = []
    conn = connect()
    conn.set_trace_callback(lambda s: trace.append(1))
    flag = {"on": False}
    db_inbox_alias.aktiv = lambda: flag["on"]                              # kun denne proces; ingen runtime.json-ændring
    ud: dict = {"canonical": a.canonical[:8] + "…", "n": a.n}

    flag["on"] = True
    ud["resolver"] = {
        "kanonisk_ejer(alias) frisk": _maal(lambda: inbox_identity.kanonisk_ejer(a.alias), a.n, trace),
        "kanonisk_ejer(kanonisk) frisk": _maal(lambda: inbox_identity.kanonisk_ejer(a.canonical), a.n, trace),
        "verificerede_aliaser(kanonisk)": _maal(lambda: inbox_identity.verificerede_aliaser(a.canonical), a.n, trace),
        "kandidater(alias)": _maal(lambda: db_inbox_alias.kandidater(a.alias), a.n, trace),
        "kandidater(kanonisk)": _maal(lambda: db_inbox_alias.kandidater(a.canonical), a.n, trace),
        "kandidater(ukendt)": _maal(lambda: db_inbox_alias.kandidater("ukendt-id"), a.n, trace),
    }
    ud["effekt_paa_laesestier"] = {}
    for navn, fn in (
        ("liste_aktiv(kanonisk)", lambda: db_inbox.liste_aktiv(bruger_id=a.canonical, maks=200)),
        ("hent(miss) kanonisk", lambda: db_inbox.hent(bruger_id=a.canonical, kilde_id="findes-ikke-måling")),
    ):
        r = {}
        for lbl, on in (("flag_fra", False), ("flag_til", True)):
            flag["on"] = on
            r[lbl] = _maal(fn, max(30, a.n // 6), trace)
        ud["effekt_paa_laesestier"][navn] = r
    flag["on"] = False
    poster = [p for p in db_inbox.liste_aktiv(bruger_id=a.alias, maks=500) if p.get("binding")] + \
             [p for p in db_inbox.liste_aktiv(bruger_id=a.canonical, maks=500) if p.get("binding")]
    ud["bundne_poster_maalt"] = len(poster)

    def beslut():
        for p in poster:
            inbox_binding.decision_for_item(p, action="read")
    r = {}
    for lbl, on in (("flag_fra", False), ("flag_til", True)):
        flag["on"] = on
        r[lbl] = _maal(beslut, 20, trace)
    ud["effekt_paa_laesestier"]["decision_for_item over alle bundne poster (visning/gate-kernen)"] = r
    if a.traade > 1:
        flag["on"] = True
        ud["belastning"] = {
            "kandidater(alias)": _maal_parallelt(lambda: db_inbox_alias.kandidater(a.alias), max(20, a.n // 3), a.traade),
            "liste_aktiv(kanonisk) flag_til": _maal_parallelt(lambda: db_inbox.liste_aktiv(bruger_id=a.canonical, maks=200), 20, a.traade),
            "hent(miss) flag_til": _maal_parallelt(lambda: db_inbox.hent(bruger_id=a.canonical, kilde_id="findes-ikke-måling"), 100, a.traade),
        }
        flag["on"] = False
        ud["belastning_flag_fra"] = {
            "liste_aktiv(kanonisk) flag_fra": _maal_parallelt(lambda: db_inbox.liste_aktiv(bruger_id=a.canonical, maks=200), 20, a.traade),
            "hent(miss) flag_fra": _maal_parallelt(lambda: db_inbox.hent(bruger_id=a.canonical, kilde_id="findes-ikke-måling"), 100, a.traade),
        }
    ud["skrivninger_foretaget"] = 0
    print(json.dumps(ud, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
