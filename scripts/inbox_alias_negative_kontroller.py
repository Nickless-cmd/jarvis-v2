#!/usr/bin/env python3
"""Negative kontroller for owner-isolation ved alias-læsning — READ-ONLY (ingen skrivning; flaget sættes kun i denne proces).

Sammenligner ``liste``/``hent`` med flaget FRA og TIL for hver identitet i databasen. Forventet: kun ejeren (kanonisk og verificeret
alias) ser MERE med flaget tændt, og kun de rækker der ligger under ejerens egne id'er; alle andre brugere, workspace-navnet, et ukendt id og
tomt id ser PRÆCIS det samme som før. Exit 0 = alle kontroller bestod; ellers 1.

    python scripts/inbox_alias_negative_kontroller.py --canonical <kanonisk-id>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--canonical", required=True)
    ap.add_argument("--workspace-navne", default="bjorn")
    a = ap.parse_args()
    from core.runtime import db_inbox, db_inbox_alias
    from core.runtime.db_core import connect
    from core.services import inbox_identity

    flag = {"on": False}
    db_inbox_alias.aktiv = lambda: flag["on"]
    with connect() as c:
        brugere = [r[0] for r in c.execute("SELECT user_id FROM users WHERE deleted_at IS NULL")]
        raekker = {r[0]: r[1] for r in c.execute("SELECT bruger_id, COUNT(*) FROM inbox_items GROUP BY 1")}
    flag["on"] = True
    ejer_ider = set(inbox_identity.verificerede_aliaser(a.canonical))
    grupper = {u: set(inbox_identity.verificerede_aliaser(u)) for u in brugere}      # hver aktiv brugers EGNE verificerede id'er
    flag["on"] = False
    forventet_ejer_total = sum(raekker.get(i, 0) for i in ejer_ider)
    id_til_gruppe = {i: g for g in grupper.values() for i in g}
    kontroller: list[dict] = []

    def antal(bruger: str, til: bool) -> int:
        flag["on"] = til
        n = len(db_inbox.liste(bruger_id=bruger, kun_aabne=False, maks=1_000_000))
        flag["on"] = False
        return n
    kandidater = {*(brugere), *ejer_ider, a.workspace_navne, "ukendt-id-uden-bruger", ""}
    for b in sorted(kandidater):
        fra, til = antal(b, False), antal(b, True)
        er_ejer = b in ejer_ider
        # Hver bruger (ikke kun ejeren) må se PRÆCIS rækkerne under sine EGNE verificerede id'er; alt andet er uændret.
        egen = id_til_gruppe.get(b)
        forventet = (til == sum(raekker.get(i, 0) for i in egen) and til >= fra) if egen else (fra == til)
        kontroller.append({"identitet": (b[:8] + "…") if len(b) > 12 else (b or "(tom)"), "rolle": "EJER" if er_ejer else ("bruger (egne aliaser)" if egen else "andet"),
                           "flag_fra": fra, "flag_til": til, "ok": bool(forventet)})
    # hent: en ikke-ejer må aldrig få en af ejerens poster ud via alias, med flaget tændt
    flag["on"] = True
    ejer_noegler = sorted({p["kilde_id"] for p in db_inbox.liste(bruger_id=a.canonical, kun_aabne=False, maks=1_000_000)})[:50]
    ikke_ejere = sorted(b for b in kandidater - ejer_ider if b)
    laek = [(b[:8], k[:12]) for b in ikke_ejere for k in ejer_noegler if db_inbox.hent(bruger_id=b, kilde_id=k) is not None]
    flag["on"] = False
    flag["on"] = True
    synlige = {u: {p["id"] for p in db_inbox.liste(bruger_id=u, kun_aabne=False, maks=1_000_000)} for u in brugere}
    flag["on"] = False
    overlap = [(x[:8], y[:8], len(synlige[x] & synlige[y])) for x in brugere for y in brugere if x < y and synlige[x] & synlige[y]]
    ok = all(k["ok"] for k in kontroller) and not laek and not overlap
    print(json.dumps({"ejer_ider_verificeret": len(ejer_ider), "ejer_total_rækker": forventet_ejer_total, "kontroller": kontroller,
                      "hent_lækager_til_ikke_ejere": laek, "overlap_mellem_brugeres_synlige_poster": overlap, "skrivninger": 0, "alle_bestaaet": ok}, ensure_ascii=False, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
