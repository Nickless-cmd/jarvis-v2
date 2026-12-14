#!/usr/bin/env python3
"""Sammenlign arme på tværs af analyserede kørsler — med usikkerhed, ikke kun gennemsnit.

Input: json fra ``maal_arbejdsdisciplin_analyse.py --json`` (en eller flere filer).
Bootstrap sker på KØRSELS-niveau (en kørsels synteser er afhængige af hinanden og af
scenariet), så konfidensintervallerne ikke bliver kunstigt smalle. 90 % CI.

  python scripts/maal_arbejdsdisciplin_sammenlign.py analyse.json [...] [--basis A]
"""
from __future__ import annotations

import argparse
import json
import random
import statistics as st

LOFT, MAAL = 180, (90, 150)


def _syn(runs):
    return [n for x in runs for n in x["synteser"]]


METRIKKER = {
    "syntese-median (tegn)": lambda r: st.median(_syn(r)) if _syn(r) else 0,
    "synteser > 180 (%)": lambda r: 100 * sum(1 for n in _syn(r) if n > LOFT) / max(len(_syn(r)), 1),
    "synteser 90-150 (%)": lambda r: 100 * sum(1 for n in _syn(r) if MAAL[0] <= n <= MAAL[1]) / max(len(_syn(r)), 1),
    "synteser pr. runde med værktøj": lambda r: len(_syn(r)) / max(sum(x["runder_med_tools_efter_aabning"] for x in r), 1),
    "stille runder (%)": lambda r: 100 * sum(x["stille_runder"] for x in r) / max(sum(x["runder_med_tools_efter_aabning"] for x in r), 1),
    "kald pr. runde": lambda r: sum(x["vaerktoejskald"] for x in r) / max(sum(x["runder"] for x in r), 1),
    "runder pr. kørsel": lambda r: st.mean(x["runder"] for x in r) if r else 0,
    "kørsler m. værktøj efter første slutbesked (%)": lambda r: 100 * sum(1 for x in r if x["faser"]["tools_efter_final"]) / max(len(r), 1),
    "run_code-kald i alt": lambda r: sum(x["run_code_kald"] for x in r),
    "usd pr. kørsel": lambda r: st.mean(x["ledger"]["usd"] for x in r if x["ledger"]) if any(x["ledger"] for x in r) else 0,
    "output-tokens pr. kørsel": lambda r: st.mean(x["ledger"]["output"] for x in r if x["ledger"]) if any(x["ledger"] for x in r) else 0,
    "reasoning-tokens pr. kørsel": lambda r: st.mean(x["ledger"]["reasoning"] for x in r if x["ledger"]) if any(x["ledger"] for x in r) else 0,
    "cache-hit (%)": lambda r: 100 * sum(x["ledger"]["cache_hit"] for x in r if x["ledger"]) / max(sum(x["ledger"]["cache_hit"] + x["ledger"]["cache_miss"] for x in r if x["ledger"]), 1),
}


def boot(runs, f, n=2000, rng=None):
    rng = rng or random.Random(11)
    vals = sorted(f([rng.choice(runs) for _ in runs]) for _ in range(n))
    return vals[int(.05 * n)], vals[int(.95 * n)]


def diff(a, b, f, n=2000, rng=None):
    rng = rng or random.Random(13)
    ds = sorted(f([rng.choice(b) for _ in b]) - f([rng.choice(a) for _ in a]) for _ in range(n))
    return f(b) - f(a), ds[int(.05 * n)], ds[int(.95 * n)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("filer", nargs="+")
    ap.add_argument("--basis", default="A")
    ap.add_argument("--mode", choices=("chat", "code"))
    a = ap.parse_args()
    K = [x for fil in a.filer for x in json.load(open(fil))["koersler"] if x["gyldig"]]
    if a.mode:
        K = [x for x in K if x["mode"] == a.mode]
    arme = sorted({x["arm"] for x in K})
    grp = {arm: [x for x in K if x["arm"] == arm] for arm in arme}
    print(f"kørsler pr. arm: { {k: len(v) for k, v in grp.items()} }  (mode={a.mode or 'chat+code'})\n")
    print(f"{'metrik':48}" + "".join(f"{arm:>22}" for arm in arme))
    for navn, f in METRIKKER.items():
        raekke = f"{navn:48}"
        for arm in arme:
            r = grp[arm]
            if not r:
                raekke += f"{'-':>22}"
                continue
            v = f(r)
            lo, hi = boot(r, f)
            raekke += f"{v:>10.2f} [{lo:.1f},{hi:.1f}]".rjust(22)
        print(raekke)
    print(f"\nΔ mod {a.basis} (middel [90% CI]); et CI der ikke krydser 0 er en forskel ud over støjen:")
    for navn, f in METRIKKER.items():
        raekke = f"{navn:48}"
        for arm in arme:
            if arm == a.basis or not grp.get(a.basis) or not grp[arm]:
                raekke += f"{'':>22}"
                continue
            d, lo, hi = diff(grp[a.basis], grp[arm], f)
            tegn = "*" if (lo > 0 or hi < 0) else " "
            raekke += f"{d:>+9.2f} [{lo:+.1f},{hi:+.1f}]{tegn}".rjust(22)
        print(raekke)


if __name__ == "__main__":
    main()
