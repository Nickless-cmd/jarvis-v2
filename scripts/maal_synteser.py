"""Mål formen på mellemregningerne — referat eller beslutning.

## Hvorfor (2/12-2026)

Workflow-kontrakten kræver en syntese på 2–3 linjer der bærer et fund, en
beslutning, en blokering eller en næste handling. Målt 2/12-2026 på 4.432
mellemregninger: median 207 tegn, **0 %** startede med en beslutning og
**13 %** med et referat af hvad der blev fundet. Kontrakten fandtes hele
tiden; intet målte om den blev fulgt, og testen for den greppede en streng.

Dette er målingen, ikke dommen. Den klassificerer den FØRSTE sætning efter
hvilke signaler der står i den — det er en heuristik, og den kan tage fejl
af enkelte linjer. Den er brugbar til at følge en andel over tid, ikke til
at dømme et enkelt svar.

Kør:  python scripts/maal_synteser.py [--limit 600] [--siden 2026-11-01]
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

DB = Path.home() / ".jarvis-v2" / "state" / "jarvis.db"

#: Åbner med at gengive hvad der blev fundet. Brugeren har set resultatet.
REFERAT = (
    "jeg skal først",
    "jeg har målt",
    "jeg har læst",
    "jeg fandt",
    "jeg ser",
    "jeg har fundet",
    "søgningen",
    "målingen",
    "tallene",
    "resultatet",
    "fundet",
    "der findes",
    "det viser",
    "det ser ud",
    "det betyder",
)

#: Åbner med hvad der nu sker, eller hvad fundet ændrer.
BESLUTNING = (
    "jeg retter",
    "jeg bygger",
    "jeg fjerner",
    "jeg tilføjer",
    "jeg vælger",
    "jeg lukker",
    "jeg beholder",
    "jeg rører ikke",
    "jeg går videre",
    "jeg prøver",
    "beslutning",
    "nu ",
    "så ",
    "derfor",
    "fejlen er",
    "det er",
    "nej",
    "ja",
)

_SAETNING = re.compile(r"[.!?]\s")


@dataclass
class Maaling:
    antal: int
    median: int
    p90: int
    referat: int
    beslutning: int
    ukendt: int

    def som_dict(self) -> dict[str, object]:
        return {
            "antal": self.antal,
            "median_tegn": self.median,
            "p90_tegn": self.p90,
            "referat": self.referat,
            "beslutning": self.beslutning,
            "ukendt": self.ukendt,
            "referat_pct": round(100 * self.referat / self.antal, 1) if self.antal else 0.0,
            "beslutning_pct": round(100 * self.beslutning / self.antal, 1) if self.antal else 0.0,
        }


def _foerste_saetning(text: str) -> str:
    text = text.strip()
    if not text:
        return ""
    m = _SAETNING.search(text)
    return (text[: m.start()] if m else text)[:200]


def klassificer(text: str) -> str:
    """`referat`, `beslutning` eller `ukendt` — heuristik på første sætning."""
    start = _foerste_saetning(text).lower()
    if not start:
        return "ukendt"
    # Beslutnings-signaler tjekkes først: «Så jeg retter» er en beslutning
    # selv om den bærer et referat-ord senere i sætningen.
    if any(start.startswith(m) or f" {m}" in start[:40] for m in BESLUTNING):
        return "beslutning"
    if any(m in start for m in REFERAT):
        return "referat"
    return "ukendt"


def _mellemregninger(limit: int, siden: str) -> list[str]:
    """Tekstblokke der ligger FØR et værktøjskald — samme definition som Desk."""
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT content_json FROM chat_messages "
            "WHERE role='assistant' AND content_json IS NOT NULL "
            "AND created_at >= ? ORDER BY id DESC LIMIT ?",
            (siden, limit),
        ).fetchall()
    finally:
        conn.close()

    ud: list[str] = []
    for (raw,) in rows:
        try:
            blokke = json.loads(raw)
        except (TypeError, ValueError):  # ældre rækker kan bære rå tekst i stedet for JSON-blokke — de er ikke mellemregninger og skal ikke tælle
            continue
        if not isinstance(blokke, list):
            continue
        for i, blok in enumerate(blokke):
            if not isinstance(blok, dict) or blok.get("type") != "text":
                continue
            if i + 1 < len(blokke) and blokke[i + 1].get("type") == "tool_use":
                tekst = str(blok.get("text") or "")
                if tekst.strip():
                    ud.append(tekst)
    return ud


def maal(tekster: list[str]) -> Maaling:
    if not tekster:
        return Maaling(0, 0, 0, 0, 0, 0)
    laengder = sorted(len(t) for t in tekster)
    klasser = [klassificer(t) for t in tekster]
    return Maaling(
        antal=len(tekster),
        median=laengder[len(laengder) // 2],
        p90=laengder[int(len(laengder) * 0.9)],
        referat=klasser.count("referat"),
        beslutning=klasser.count("beslutning"),
        ukendt=klasser.count("ukendt"),
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int, default=600)
    ap.add_argument("--siden", default="2026-11-01")
    args = ap.parse_args()

    tekster = _mellemregninger(args.limit, args.siden)
    if not tekster:
        print(json.dumps({"fejl": "ingen mellemregninger fundet", "db": str(DB)}))
        return 1
    print(json.dumps(maal(tekster).som_dict(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
