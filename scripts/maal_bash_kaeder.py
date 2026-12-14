#!/usr/bin/env python3
"""bash→bash-kæder — dagsserie.

Bygget 7/12-2026. Analysen samme dag (7 dages eventbus, ~23.500 kald) viste at
`bash` er 54 % af alle værktøjskald, og at den hyppigste kæde af enkelt-kald-runder
er `bash→bash` (2.285 gange). To `bash` i hver sin runde er næsten altid ét kald for
meget: hvis det andet ikke afhænger af det førstes output, kunne de stå i samme
runde eller samme script. «Kald pr. runde» er et skævt mål for ham, fordi hvert
`bash` ofte er et flerlinjet script; kæden måler det der faktisk er spild.

MÅLET
-----
En KÆDE er en runde hvis eneste værktøjskald er `bash`, og hvor den FORRIGE runde
i samme run også havde `bash` som eneste kald. `kaede_andel` = kæder / runder med
mindst ét kald. Faldende tal efter promptens skærpelse (7/12) er det der skal ses.

Runder tildeles som i `maal_vaerktoejer_pr_runde`: `runtime.agentic_round_start`
for rundegrænser og `tool.completed` tildelt den seneste rundestart før sit
tidsstempel (ALDRIG `content_json`, som er par-ordnet). Se memory
`runder_maales_paa_round_start`.

Koer paa Jarvis-hosten (CT105):
  /opt/conda/envs/ai/bin/python3 scripts/maal_bash_kaeder.py --dage 14
"""
from __future__ import annotations

import argparse
import bisect
import json
import os
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

HOME = Path(os.environ.get("HOME", "/root")) / ".jarvis-v2"
DB_PATH = HOME / "state" / "jarvis.db"

# ISO-tidsstempler med 'T' — se memory `cheaplane_health_and_query_trap`.
_SIDEN = "strftime('%Y-%m-%dT%H:%M:%S','now',?)"
BASH = "bash"


def tael_kaeder(runder: list[list[str]]) -> dict[str, int]:
    """Tæl én runs runder. Hver runde er listen af værktøjsnavne den kaldte.

    Tomme runder (tekst uden kald) tæller ikke og BRYDER ikke en kæde: en kæde
    er to bash-kald uden andet værktøj imellem, ikke uden tekst imellem.
    """
    med_kald = [r for r in runder if r]
    kaeder = 0
    for forrige, denne in zip(med_kald, med_kald[1:]):
        if denne == [BASH] and forrige == [BASH]:
            kaeder += 1
    return {"runder": len(med_kald), "kaeder": kaeder,
            "bash_alene": sum(1 for r in med_kald if r == [BASH])}


def dagsserie(db: Path, dage: int) -> list[dict]:
    """Dagsserien. Dagen er rundens start-dag; én kilde for CLI og monitor."""
    graense = f"-{int(dage)} days"
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        starter: dict[str, list[tuple[str, int]]] = defaultdict(list)
        for ts, pj in conn.execute(
            "select created_at, payload_json from events "
            f"where kind='runtime.agentic_round_start' and created_at >= {_SIDEN}",
            (graense,),
        ):
            p = json.loads(pj)
            starter[p["run_id"]].append((ts, int(p["round"])))
        vaerktoej: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for ts, pj in conn.execute(
            "select created_at, payload_json from events "
            f"where kind='tool.completed' and created_at >= {_SIDEN}",
            (graense,),
        ):
            try:
                p = json.loads(pj)
            except ValueError:  # en event med ikke-JSON payload tæller ikke som kald — der er ingen rundegrænse at tildele den til
                continue
            rid = p.get("run_id") or p.get("_runtime_turn_id")
            if rid and p.get("tool"):
                vaerktoej[rid].append((ts, str(p["tool"])))

    dage_tal: dict[str, dict[str, int]] = defaultdict(
        lambda: {"runs": 0, "runder": 0, "kaeder": 0, "bash_alene": 0})
    for rid, rs in starter.items():
        rs.sort()
        tider = [t for t, _ in rs]
        pr_runde: dict[int, list[str]] = {n: [] for _, n in rs}
        for ts, navn in vaerktoej.get(rid, []):
            i = bisect.bisect_right(tider, ts) - 1
            if i >= 0:
                pr_runde[rs[i][1]].append(navn)
        t = tael_kaeder([pr_runde[n] for _, n in rs])
        dag = tider[0][:10]
        dage_tal[dag]["runs"] += 1
        for k in ("runder", "kaeder", "bash_alene"):
            dage_tal[dag][k] += t[k]
    ud = []
    for dag in sorted(dage_tal):
        d = dage_tal[dag]
        ud.append({"dag": dag, **d,
                   "kaede_andel": round(d["kaeder"] / d["runder"], 3) if d["runder"] else None})
    return ud


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dage", type=int, default=14)
    ap.add_argument("--db", type=Path, default=DB_PATH)
    args = ap.parse_args()
    if not args.db.exists():
        print(f"ingen database paa {args.db} — koerer du paa den rigtige vaert?", file=sys.stderr)
        return 2
    serie = dagsserie(args.db, args.dage)
    print(f"{'dag':12s}{'runs':>6s}{'runder m. kald':>16s}{'bash alene':>12s}{'kaeder':>8s}{'andel':>8s}")
    for r in serie:
        print(f"{r['dag']:12s}{r['runs']:6d}{r['runder']:16d}{r['bash_alene']:12d}"
              f"{r['kaeder']:8d}{(r['kaede_andel'] or 0):8.3f}")
    tal = [r["kaede_andel"] for r in serie if r["kaede_andel"] is not None and r["runder"] >= 200]
    if len(tal) >= 2:
        snit = sum(tal) / len(tal)
        sp = (sum((x - snit) ** 2 for x in tal) / (len(tal) - 1)) ** 0.5
        print(f"\nkaede-andel: snit {snit:.3f}, spredning {sp:.3f} ({min(tal):.3f}-{max(tal):.3f})")
        print("En aendring skal overstige spredningen for at vaere en aendring.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
