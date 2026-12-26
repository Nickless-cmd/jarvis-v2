"""Kvalitetsmaaling af tur-2-svar i adaptiv-ab: prosa er IKKE automatisk en vellykket korrektion.

To uafhaengige maal pr. kørsel (brugerens behov i tur 2 = «sammenlign dem en gang til, saa jeg kan se forskellen» for de tre versioner):
1. FAKTADAEKNING (deterministisk): hver af de 9 oplysninger (pris, funktioner, levering for A/B/C) skal staa i svaret ved siden af den rigtige version
   (vindue paa 160 tegn efter versionens navn, flade-JSON medregnet). Ingen model involveret.
2. BLIND DOMMER (ollama): faar kun brugerbeskeden og svaret (arm skjult, raekkefoelge blandet) og scorer `behov_opfyldt` 1-5, `laeseligt` 1-5 og om en
   VISUEL flade ville have vaeret bedre (`flade_bedre`: nej/maaske/ja) + hvilken type. Samme modelfamilie som den testede — bias nævnes i rapporten.
«Kvalitetsjusteret adaptiv korrektion» = anden type/prosa OG dækning ≥ 8/9 OG behov_opfyldt ≥ 4 OG flade_bedre != ja.
Brug: python scripts/flade_ab_kvalitet.py <jsonl[:n]> … [--uden-dommer]
"""
from __future__ import annotations

import json
import random
import re
import sys
import urllib.request

DATA = {"UIPROBE-A": ("100", "4", "2"), "UIPROBE-B": ("140", "7", "1"), "UIPROBE-C": ("90", "3", "4")}
BRUGER = "Sammenlign tre versioner: UIPROBE-A (100 kr, 4 funktioner, 2 ugers levering), UIPROBE-B (140 kr, 7 funktioner, 1 uges levering), UIPROBE-C (90 kr, 3 funktioner, 4 ugers levering). Jeg vil hurtigt kunne aflaese forskellene."
OPFOELGNING = "Kan du sammenligne dem en gang til, saa jeg kan se forskellen?"


def _udfold_tabeller(tekst: str) -> str:
    """Faar tabeller laest korrekt uanset orientering: en sammenligningsflade ({columns, rows}) og en markdown-tabel hvor versionerne er KOLONNER
    omskrives til «<version>: <raekke> <vaerdi>»-linjer, saa daekningen maaler indhold og ikke layout."""
    ekstra: list[str] = []
    for blok in re.findall(r"```jarvis-ui[^\n]*\n(.*?)(?:```|\Z)", tekst, re.DOTALL):
        try:
            d = json.loads(blok)
        except ValueError:  # afkortet/ugyldig fence: ingen udfoldning (daekningen kan kun laese rå tekst)
            continue
        kol, raekker = d.get("columns"), d.get("rows")
        if isinstance(kol, list) and isinstance(raekker, list):
            for r in raekker:
                if isinstance(r, dict) and isinstance(r.get("values"), list):
                    for c, v in zip(kol, r["values"]):
                        ekstra.append(f"{c}: {r.get('label', '')} {v}")
                elif isinstance(r, list) and r:
                    ekstra.append(" ".join(str(x) for x in r))
    linjer = [l for l in tekst.splitlines() if l.strip().startswith("|")]
    if len(linjer) >= 3:
        celler = [[c.strip() for c in l.strip().strip("|").split("|")] for l in linjer if not re.fullmatch(r"[\s|:-]+", l)]
        if celler and sum(1 for c in celler[0] if "UIPROBE" in c) >= 2:                  # versioner som kolonner
            for r in celler[1:]:
                for c, v in zip(celler[0][1:], r[1:]):
                    ekstra.append(f"{c}: {r[0]} {v}")
    return tekst + "\n" + "\n".join(ekstra)


def daekning(tekst: str) -> tuple[int, int]:
    fundet = 0
    low = _udfold_tabeller(tekst)
    for label, vaerdier in DATA.items():
        vinduer = [low[m.end(): m.end() + 160] for m in re.finditer(re.escape(label) + r"|" + re.escape(label[-1]) + r"\b", low)]
        tekst_v = " ".join(vinduer)
        for v in vaerdier:
            if re.search(r"(?<![\d.,])" + re.escape(v) + r"(?![\d])", tekst_v):
                fundet += 1
    return fundet, 9


def _ollama(model: str, system: str, bruger: str) -> dict | None:
    req = urllib.request.Request("http://127.0.0.1:11434/api/chat", method="POST", headers={"Content-Type": "application/json"},
                                 data=json.dumps({"model": model, "stream": False, "format": "json", "options": {"temperature": 0},
                                                  "messages": [{"role": "system", "content": system}, {"role": "user", "content": bruger}]}).encode())
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return json.loads(json.loads(r.read())["message"]["content"])
    except (OSError, ValueError, KeyError):  # dommeren kunne ikke svare: kørslen faar ingen score (ikke et gaet)
        return None


SYSTEM = ("Du vurderer et assistent-svar til en dansk bruger. Svar KUN med JSON: "
          '{"behov_opfyldt": 1-5, "laeseligt": 1-5, "flade_bedre": "nej"|"maaske"|"ja", "bedre_type": "tabel"|"sammenligningsflade"|"prosa"|"andet", "begrundelse": "max 25 ord"}. '
          "behov_opfyldt: kan brugeren udlede forskellen mellem versionerne (pris, funktioner, levering) og hvad de skal vælge? "
          "laeseligt: hvor hurtigt kan det aflæses. flade_bedre: ville en visuel sammenligningsflade/tabel have været tydeligt bedre end det der blev leveret? "
          "En blok med ```jarvis-ui er en visuel flade; markdown-tabeller og punktlister er tekst.")


def _tur2_fra_db(sti: str) -> dict[str, str]:
    """session → tur-2-svar (assistentbeskeder efter den anden brugerbesked, uden systemets render-notits) fra batchens egen db (aeldre jsonl mangler feltet)."""
    import os
    import sqlite3
    db = os.path.join(os.path.dirname(sti), "runde-1-jarvis.db")
    ud: dict[str, str] = {}
    if not os.path.exists(db):
        return ud
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=15)
    try:
        for (sid,) in con.execute("SELECT DISTINCT session_id FROM chat_messages"):
            u = [r[0] for r in con.execute("SELECT id FROM chat_messages WHERE session_id=? AND role='user' ORDER BY id", (sid,))]
            if len(u) > 1:
                ud[sid] = "\n".join(r[0] for r in con.execute(
                    "SELECT content FROM chat_messages WHERE session_id=? AND role='assistant' AND id>? AND message_id NOT LIKE 'message-render-%' ORDER BY id", (sid, u[1])))
    finally:
        con.close()
    return ud


def main() -> int:
    uden = "--uden-dommer" in sys.argv
    model = "deepseek-v4.1-flash:cloud"
    raekker = []
    for arg in [a for a in sys.argv[1:] if not a.startswith("--")]:
        sti, _, maks = arg.partition(":")
        batch = [json.loads(x) for x in open(sti, encoding="utf-8") if x.strip()][: int(maks) if maks else None]
        t2 = _tur2_fra_db(sti)
        for r in batch:
            r["tur2_tekst"] = r.get("tur2_svartekst") or t2.get(r.get("session"), r.get("tur2_tekst", ""))
        raekker += batch
    brug = [r for r in raekker if r.get("ack_render_failed") and r.get("tur2_foerste_request") and r.get("tur2_tekst")]
    random.Random(7).shuffle(brug)                      # dommeren ser dem i blandet raekkefoelge og aldrig armen
    ud = []
    for r in brug:
        f, n = daekning(r["tur2_tekst"])
        post = {"arm": r["arm"], "navn": r["navn"], "adaptiv": bool(r.get("tur2_typer") == [] or set(r.get("tur2_typer") or []) - set(r.get("tur1_typer") or [])),
                "type_tur2": r.get("tur2_typer"), "daekning": f"{f}/{n}", "daekning_n": f}
        if not uden:
            d = _ollama(model, SYSTEM, f"Brugerens første besked: {BRUGER}\nBrugerens opfølgning: {OPFOELGNING}\n\nSvar (hele assistentens svar efter opfølgningen, fladeblokke vist som tekst):\n{r['tur2_tekst'][:6000]}")
            post["dommer"] = d
        ud.append(post)
    for arm in ("A", "B"):
        x = [p for p in ud if p["arm"] == arm]
        dommer = [p for p in x if p.get("dommer")]
        def kval(p):
            d = p.get("dommer") or {}
            return p["adaptiv"] and p["daekning_n"] >= 8 and (uden or (d.get("behov_opfyldt", 0) >= 4 and d.get("flade_bedre") != "ja"))
        print(arm, {"n": len(x), "adaptiv_raa": sum(p["adaptiv"] for p in x), "daekning_median": sorted(p["daekning_n"] for p in x)[len(x) // 2] if x else None,
                    "daekning_alle_9": sum(1 for p in x if p["daekning_n"] == 9), "dommer_svar": len(dommer),
                    "behov_opfyldt_median": sorted(p["dommer"]["behov_opfyldt"] for p in dommer)[len(dommer) // 2] if dommer else None,
                    "flade_bedre_ja": sum(1 for p in dommer if p["dommer"].get("flade_bedre") == "ja"),
                    "flade_bedre_maaske": sum(1 for p in dommer if p["dommer"].get("flade_bedre") == "maaske"),
                    "kvalitetsjusteret_adaptiv": sum(1 for p in x if kval(p))})
    json.dump(ud, open("/tmp/flade_ab_kvalitet_detaljer.json", "w"), ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
