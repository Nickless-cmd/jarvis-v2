#!/usr/bin/env python3
"""Individuel måling af relationelle signaler for Contextual Resolution (L4).

Måler fem deterministiske signaler hver for sig mod et corporas facit
(``expected.relevant_threads``), uden modelkald og uden at ændre resolveren:

- entitetsrelation: delte entiteter (navne, koder, sammensatte ord) mellem
  besked og trådtekst.
- referentiel kontinuitet: anaforiske markører i beskeden.
- intentionel kontinuitet: beskedens mandatændring vs trådens ændrede mandat.
- tilstandsrelation: tilstands-/tidsmarkør i beskeden + entitet i trådens
  beskrivelse.
- konversationelle overgange: overgangsmarkør eller genoptagelses-gap.

Hver måles: aktiv, tp, fp, fn, P, R, F1 og dækning af «miss» (forventede
tråde uden kandidat med semantik >= 0.25). Ingen hård semantisk floor
tilføjes — signalerne måles som bløde indikatorer.

Brug:
    python scripts/eval_relational_signals.py
    python scripts/eval_relational_signals.py --corpus <sti>
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import scripts.eval_contextual_resolution as ev  # noqa: E402
import scripts.eval_resolver_calibration as ec  # noqa: E402

_STOP = set(
    """og i til fra med for som jeg mig du dig vi os det der den dette denne disse de dem
har havde er var blev bliver kan kunne skal skulle må måtte vil ville ikke ja nå men og så
at en et den det her hvor hvad hvornår hvordan hvilken hvilket hvilke the a an of to in on""".split()
)

_ANAFOR = re.compile(
    r"\b(den|det|de|denne|dette|disse|samme|igen|fortsæt|fortsætter|tilbage|status|hvad med|efter|nu|også|forresten|nå)\b",
    re.I,
)
_OVERGANG = re.compile(
    r"\b(tilbage|fortsæt|igen|hvad med|status|efter|nu|forresten|nå|skift)\b", re.I
)
_MANDAT = re.compile(
    r"\b(kør|deploy|vent|ændr|ændres|tilføj|skriv|bump|push|verificér|luk|evalkriterier|mangler|proveniens|mandat|sat på hold)\b",
    re.I,
)
_TILSTAND = re.compile(
    r"\b(status|efter|vindue|på hold|blokeret|nu|vækning|verificér|slutrapport|23:06|23:00|22:30|genstart)\b",
    re.I,
)


def _tokens(text: str) -> list[str]:
    return re.findall(r"[0-9A-Za-zÆØÅæøå_]+(?:[-–][0-9A-Za-zÆØÅæøå_]+)*", str(text or ""))


def _stam(t: str) -> str:
    t = t.lower()
    for suf in ("en", "et", "er", "e", "s"):
        if t.endswith(suf) and len(t) - len(suf) >= 3:
            return t[: -len(suf)]
    return t


def _entiteter(text: str) -> set[str]:
    out: set[str] = set()
    for i, t in enumerate(_tokens(text)):
        tl = t.lower()
        if tl in _STOP or len(t) < 2:
            continue
        mark = (
            "-" in t
            or "_" in t
            or any(ch.isdigit() for ch in t)
            or (t[0].isupper() and i > 0)
            or (t.isupper() and len(t) >= 2)
        )
        if mark:
            out.add(_stam(t))
    return out


def _tråd_tekst(t: dict) -> str:
    return f"{t.get('navn', '')} {t.get('beskrivelse', '')}"


def signal_rows(data: list[dict], corpus: dict) -> list[dict]:
    threads = {t["thread_id"]: t for t in corpus.get("threads", [])}
    msgs = {m["id"]: m for m in corpus.get("messages", [])}
    gen = {
        g["msg"]: (g["thread"], g["gap"])
        for g in (corpus.get("expected_results") or {}).get("genoptagelser", [])
    }
    rows = []
    for d in data:
        m = msgs[d["id"]]
        content = str(m.get("content") or "")
        ents = _entiteter(content)
        ma = bool((m.get("expected") or {}).get("mandate_change"))
        for tid, t in threads.items():
            delt = ents & _entiteter(_tråd_tekst(t))
            g = gen.get(d["id"])
            rows.append(
                {
                    "mid": d["id"],
                    "tid": tid,
                    "wanted": tid in d["wanted"],
                    "ent_n": len(delt),
                    "entitet": len(delt) >= 1,
                    "entitet2": len(delt) >= 2,
                    "referentiel": bool(_ANAFOR.search(content)),
                    "intentionel": ma
                    and (
                        d["id"] in (t.get("changed_mandate") or [])
                        or bool(_MANDAT.search(content))
                    ),
                    "tilstand": bool(_TILSTAND.search(content))
                    and bool(_entiteter(str(t.get("beskrivelse") or "")) & ents),
                    "overgang": bool(_OVERGANG.search(content))
                    or (g is not None and g[0] == tid and g[1] >= 10),
                    "gen": g is not None and g[0] == tid,
                }
            )
    return rows


def _mål(rows, miss, want_total, navn, fn) -> dict:
    aktiv = [r for r in rows if fn(r)]
    tp = sum(1 for r in aktiv if r["wanted"])
    P = tp / len(aktiv) if aktiv else 0.0
    R = tp / want_total if want_total else 0.0
    F1 = 2 * P * R / (P + R) if P + R else 0.0
    miss_dæk = sum(
        1
        for mid, tid in miss
        if any(r["mid"] == mid and r["tid"] == tid and fn(r) for r in rows)
    )
    return {
        "aktiv": len(aktiv),
        "tp": tp,
        "P": round(P, 3),
        "R": round(R, 3),
        "F1": round(F1, 3),
        "miss_dækket": miss_dæk,
    }


def _miss(data, ref_to_thread) -> list[tuple[str, str]]:
    out = []
    for d in data:
        for tid in d["wanted"]:
            best = max(
                (
                    c.axes.get("semantics", 0.0)
                    for c in d["kand"]
                    if ref_to_thread.get(str(c.ref)) == tid
                ),
                default=0.0,
            )
            if best < 0.25:
                out.append((d["id"], tid))
    return out


def måling(data: list[dict], ref_to_thread: dict[str, str], corpus: dict) -> dict:
    rows = signal_rows(data, corpus)
    miss = _miss(data, ref_to_thread)
    want_total = sum(1 for r in rows if r["wanted"])
    signaler = {
        "entitet": lambda r: r["entitet"],
        "entitet2": lambda r: r["entitet2"],
        "referentiel": lambda r: r["referentiel"],
        "intentionel": lambda r: r["intentionel"],
        "tilstand": lambda r: r["tilstand"],
        "overgang": lambda r: r["overgang"],
        "genoptagelse_facit": lambda r: r["gen"],
    }
    out = {navn: _mål(rows, miss, want_total, navn, fn) for navn, fn in signaler.items()}
    return {
        "corpus": corpus.get("corpus_id") or "longitudinal",
        "beskeder": len(corpus.get("messages", [])),
        "tråde": len(corpus.get("threads", [])),
        "forventede_par": want_total,
        "miss": [list(x) for x in miss],
        "signaler": out,
        "entitet_fordeling": {
            "wanted": dict(Counter(r["ent_n"] for r in rows if r["wanted"])),
            "falsk": dict(Counter(r["ent_n"] for r in rows if not r["wanted"])),
        },
    }



def arv_rows(data: list[dict], corpus: dict) -> list[dict]:
    """Relationel arv: bærer den forrige besked tråden (thread_refs)?

    ``thread_refs`` og ``genoptagelser`` er ORACLE-referencer fra facit —
    de bruges kun til at MÅLE arv, aldrig som runtime-signal.
    """
    msgs = {m["id"]: m for m in corpus.get("messages", [])}
    order = [m["id"] for m in corpus.get("messages", [])]
    gen = {
        g["msg"]: g
        for g in (corpus.get("expected_results") or {}).get("genoptagelser", [])
    }
    out = []
    for i, mid in enumerate(order):
        m = msgs[mid]
        wanted = set((m.get("expected") or {}).get("relevant_threads") or [])
        prev = msgs[order[i - 1]] if i > 0 else None
        prev_refs = set(prev.get("thread_refs") or []) if prev else set()
        out.append(
            {
                "mid": mid,
                "sender": m.get("sender"),
                "kort": len(str(m.get("content") or "")) < 60,
                "wanted": sorted(wanted),
                "prev_refs": sorted(prev_refs),
                "arv_tp": sorted(prev_refs & wanted),
                "arv_fp": sorted(prev_refs - wanted),
                "arv_fn": sorted(wanted - prev_refs),
                "gen": gen.get(mid),
            }
        )
    return out


def arv_maal(data: list[dict], corpus: dict) -> dict:
    """Betinget relationel arv — målt, ikke implementeret."""
    rows = arv_rows(data, corpus)
    msgs = {m["id"]: m for m in corpus.get("messages", [])}
    order = [m["id"] for m in corpus.get("messages", [])]

    def _kriterie(navn: str):
        if navn == "alle":
            return lambda m, p: True
        if navn == "kun_jarvis":
            return lambda m, p: m.get("sender") == "jarvis"
        if navn == "kun_jarvis_paa_bjorn":
            return lambda m, p: m.get("sender") == "jarvis" and p.get("sender") == "bjorn"
        if navn == "kun_kort":
            return lambda m, p: len(str(m.get("content") or "")) < 60
        if navn == "kun_kort_jarvis":
            return lambda m, p: (
                len(str(m.get("content") or "")) < 60 and m.get("sender") == "jarvis"
            )
        return lambda m, p: False

    ud = {}
    for navn in ("alle", "kun_jarvis", "kun_jarvis_paa_bjorn", "kun_kort", "kun_kort_jarvis"):
        k = _kriterie(navn)
        tp = fp = fn = 0
        for i, mid in enumerate(order):
            m = msgs[mid]
            prev = msgs[order[i - 1]] if i > 0 else None
            if not prev or not k(m, prev):
                continue
            wanted = set((m.get("expected") or {}).get("relevant_threads") or [])
            arv = set(prev.get("thread_refs") or [])
            tp += len(arv & wanted)
            fp += len(arv - wanted)
            fn += len(wanted - arv)
        P = tp / (tp + fp) if tp + fp else 0.0
        R = tp / (tp + fn) if tp + fn else 0.0
        F1 = 2 * P * R / (P + R) if P + R else 0.0
        ud[navn] = {
            "tp": tp, "fp": fp, "fn": fn,
            "P": round(P, 3), "R": round(R, 3), "F1": round(F1, 3),
        }
    return ud


def abstention_maal(data: list[dict], corpus: dict) -> dict:
    """Hvor ofte abstenérer resolveren, og er det korrekt?"""
    msgs = {m["id"]: m for m in corpus.get("messages", [])}
    abst = [d["id"] for d in data if d.get("abstain")]
    tomme = [
        m["id"] for m in corpus.get("messages", [])
        if not ((m.get("expected") or {}).get("relevant_threads") or [])
    ]
    must = [
        m["id"] for m in corpus.get("messages", [])
        if (m.get("expected") or {}).get("must_abstain")
    ]
    return {
        "resolver_abstention": len(abst),
        "beskeder": len(data),
        "abstention_ids": abst,
        "wanted_tomt": tomme,
        "must_abstain": must,
        "korrekt_abstention": len(set(abst) & set(must)),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=os.environ.get("JARVIS_ISOLATED_DB"))
    parser.add_argument("--corpus", default="")
    parser.add_argument("--json", dest="json_out", default="")
    args = parser.parse_args(argv)

    ec._setup(args.db)
    corpus = ev._load_corpus(args.corpus or None)
    data, ref_to_thread = ec._prepare(corpus)
    result = måling(data, ref_to_thread, corpus)
    result["relationel_arv"] = arv_maal(data, corpus)
    result["abstention"] = abstention_maal(data, corpus)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
