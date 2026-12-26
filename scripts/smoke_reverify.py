#!/usr/bin/env python3
"""Offline genverifikation af en gemt smoke-kørsel — ingen modelkald.

Læser data-dir'ens ``smoke_result.json`` (de gemte tur-resultater), DB'ens
faktiske prompt-sektioner pr. run_id og korpusset. Genberegner de syv krav med
den rettede verifikation (relationsbinding mod sessionstilstanden på
assembly-tidspunktet i stedet for streng tekstlig lighed med preflight) og
skriver et NYT resultat. Det historiske ``smoke_result.json`` overskrives
aldrig.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import smoke_hermetic as sh  # noqa: E402

KRAV = (
    "alignment", "alignment_ikke_naeste_svar", "kontekst_injiceret",
    "simuleret_tid_i_prompt", "flag", "legitim_retrieval",
    "facit_isolation", "terminal_leverance",
)
TTFT_AFVIGELSE_S = 30.0


def genverificer(arm: str, data: Path, *, out_name: str = "smoke5_reverified.json") -> dict:
    flag = arm == "behandling"
    res = json.loads((data / "smoke_result.json").read_text(encoding="utf-8"))
    session_id = (data / "session.txt").read_text(encoding="utf-8").strip()
    msgs = sh._corpus()["messages"]
    by_id = {m["id"]: m for m in msgs}
    seq_by = {str(m["id"]): int(m.get("seq") or 0) for m in msgs}
    ud: list[dict] = []
    for x in res:
        target = by_id[x["id"]]
        fortid_ids = [
            m["id"] for m in msgs if seq_by[str(m["id"])] < int(target.get("seq") or 0)
        ]
        run_id = str((x.get("krav") or {}).get("alignment_run_id") or "").strip()
        krav = sh._verificer(
            data=data, session_id=session_id, target=target, fortid_ids=fortid_ids,
            arm=arm, flag=flag, tur=x["tur"], pf={}, run_id=run_id, offline=True,
        )
        alle_ok = all(krav[k] for k in KRAV)
        ttft = float(x["tur"].get("ttft_s") or 0)
        total = float(x["tur"].get("total_s") or 0)
        ud.append({
            "arm": arm,
            "id": x["id"],
            "preflight": x.get("preflight"),
            "tur": x["tur"],
            "krav": krav,
            "alle_ok": alle_ok,
            "performance": {
                "ttft_s": ttft,
                "total_s": total,
                "afvigelse": ttft > TTFT_AFVIGELSE_S,
                "note": (
                    f"fortsat performanceafvigelse: TTFT {ttft:.1f} s > {TTFT_AFVIGELSE_S:.0f} s"
                    if ttft > TTFT_AFVIGELSE_S
                    else ""
                ),
            },
        })
    udstyr = {
        "arm": arm,
        "antal": len(ud),
        "alle_ok": all(y["alle_ok"] for y in ud),
        "krav_ok": {k: sum(1 for y in ud if y["krav"][k]) for k in KRAV},
        "performance_afvigelser": [y["id"] for y in ud if y["performance"]["afvigelse"]],
        "resultat": ud,
        "kilde": "offline genverifikation af smoke_result.json + DB (ingen modelkald)",
    }
    (data / out_name).write_text(json.dumps(udstyr, ensure_ascii=False, indent=1), encoding="utf-8")
    return udstyr


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--arm", required=True, choices=["baseline", "behandling"])
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--out-name", default="smoke5_reverified.json")
    a = ap.parse_args(argv)
    r = genverificer(a.arm, Path(a.data_dir), out_name=a.out_name)
    print(json.dumps(
        {k: r[k] for k in ("arm", "antal", "alle_ok", "krav_ok", "performance_afvigelser")},
        ensure_ascii=False,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
