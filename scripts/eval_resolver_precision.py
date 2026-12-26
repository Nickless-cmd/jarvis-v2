#!/usr/bin/env python3
"""Præcision, recall, falske relationer og korrekt abstention for resolveren.

Rapporterer på tre niveauer — kandidater (alle kilder, før valg), valgte
(Resolution.candidates) og injicerede (det format_resolution faktisk sender
ind i prompten) — og med to enheder:

- relationel enhed (besked→tråd, micro): precision = unikke valgte forventede
  relationer / alle unikke valgte relationer; recall = unikke valgte forventede
  relationer / alle forventede relationer.
- ref-enhed (kandidat-ref): precision = korrekte refs / valgte refs. 44,3 % er
  bevaret som baseline for selektivitet.

De to precisionstal er IKKE i modstrid — de måler forskellige enheder. Målt
25/12-2026 på det frosne corpus: ref-enhed 109/258 = 42,25 %,
relationel enhed 70/203 = 34,48 %, macro pr. besked 47,08 %. 258 refs dækker
203 unikke (besked→tråd)-par; ref-enheden vægter par med mange refs tungere
(fx T1 med 41 refs). Recall er kun meningsfuld på relationel enhed — 109
korrekte refs mod 74 forventede relationer ville give >100 %.

Tokenvolumen måles som ``len(titel + tekst) // 4`` pr. kandidat: kandidater
(alle, før valg), valgte (``Resolution.candidates``) og den injicerede
``format_resolution``-blok (tegn // 4, inkl. header).

Suppleret med beskedbaseret hit-rate og abstention.

Simuleret tid: resolveren får corpus' eget tidsstempel som ``now``; i den
kørende runtime sættes samme tid via JARVIS_SIMULATED_NOW(_FILE).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import scripts.eval_contextual_resolution as ev  # noqa: E402


def _dedupe(cands) -> list:
    seen: set[tuple[str, str, str]] = set()
    out = []
    for c in cands:
        key = (c.kind, c.ref, c.title[:80])
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


def _alle_kandidater(cr, content: str, session_id: str, now) -> list:
    """Alle kandidater fra de fire kilder — FØR valg/abstention."""
    cands = []
    for fn in (
        lambda: cr._milestone_candidates(content, session_id),
        lambda: cr._open_loop_candidates(content, now),
        lambda: cr._thread_candidates(content, now),
        lambda: cr._recall_candidates(content, session_id, now),
    ):
        try:
            cands.extend(fn())
        except Exception:  # én kandidatkilde der fejler må ikke stoppe målingen
            continue
    return _dedupe(cands)


def _niveau(refs: list[str], ref_to_thread: dict[str, str], wanted: set[str]) -> dict:
    threads = [ref_to_thread.get(r) for r in refs]
    korrekt = [r for r, t in zip(refs, threads) if t in wanted]
    falsk = [r for r, t in zip(refs, threads) if t not in wanted]
    rel_valgte = {t for t in threads if t}
    rel_korrekt = rel_valgte & wanted
    return {
        "refs": len(refs),
        "refs_correct": len(korrekt),
        "refs_false": len(falsk),
        "ref_precision": round(len(korrekt) / len(refs), 4) if refs else None,
        "relationer_valgte": sorted(rel_valgte),
        "relationer_korrekte": sorted(rel_korrekt),
    }


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--db", default=os.environ.get("JARVIS_ISOLATED_DB"))
    p.add_argument("--json", dest="json_out", default="")
    p.add_argument("--corpus", default="")
    args = p.parse_args()

    db_path = ev.resolve_db_path(args.db)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_home = Path(tempfile.mkdtemp(prefix="jarvis-p5-home-"))
    os.environ["HOME"] = str(tmp_home)
    (tmp_home / ".jarvis-v2" / "config").mkdir(parents=True, exist_ok=True)

    from core.runtime import db_core
    db_core.DB_PATH = db_path
    from core.runtime.db import init_db
    init_db()

    from core.identity import users as users_mod
    users_mod.add_user(discord_id=ev.EVAL_OWNER, name="p5-eval", role="owner", workspace="bjorn")
    from core.identity import workspace_context as wc
    wc.set_context(workspace_name="bjorn", user_id=ev.EVAL_OWNER, role="owner", session_id=ev.EVAL_SESSION)
    from core.services import scoped_recall_policy as policy
    policy.require_private_scope = lambda session_id="": ev.EVAL_OWNER  # syntetisk principal

    corpus = ev._load_corpus(args.corpus or None)
    ref_to_thread = ev._seed_sources(corpus)
    from core.services import contextual_resolution as cr

    rows = []
    for m in corpus.get("messages", []):
        content = str(m.get("content") or "")
        ts = m.get("ts")
        now = datetime.fromisoformat(ts) if ts else None
        res = cr.resolve_context(content, session_id=ev.EVAL_SESSION, now=now)
        refs = ev._selected_refs(res)
        wanted = set(ev._expected_threads(m))
        exp = m.get("expected") or {}

        kandidater = _alle_kandidater(cr, content, ev.EVAL_SESSION, now)
        kand_refs = [str(c.ref) for c in kandidater]
        blok = cr.format_resolution(res)
        injicerede = [c for c in (res.candidates or []) if c.title and c.title in blok]
        inj_refs = [str(c.ref) for c in injicerede]

        valgt_niv = _niveau(refs, ref_to_thread, wanted)
        kand_niv = _niveau(kand_refs, ref_to_thread, wanted)
        inj_niv = _niveau(inj_refs, ref_to_thread, wanted)

        tok_valgte = sum(
            max(1, len(f"{c.title} {c.text}".strip()) // 4)
            for c in (res.candidates or [])
        )
        tok_kand = sum(
            max(1, len(f"{c.title} {c.text}".strip()) // 4) for c in kandidater
        )

        rows.append({
            "id": m.get("id"),
            "abstain": bool(res.abstain),
            "must_abstain": bool(exp.get("must_abstain")),
            "refs": refs,
            "wanted": sorted(wanted),
            "retrieval": bool(wanted),
            "hit": bool(valgt_niv["relationer_korrekte"]),
            "kandidater": kand_niv,
            "valgte": valgt_niv,
            "injicerede": inj_niv,
            "tokens_valgte": tok_valgte,
            "tokens_kandidater": tok_kand,
            "tokens_blok": len(blok) // 4,
        })

    # Ref-enhed (bevaret baseline)
    tp = sum(r["valgte"]["refs_correct"] for r in rows)
    fp = sum(r["valgte"]["refs_false"] for r in rows)
    total_refs = tp + fp

    # Relationel enhed (besked→tråd), samme enhed for precision og recall
    rel_valgte = sum(len(r["valgte"]["relationer_valgte"]) for r in rows)
    rel_korrekt = sum(len(r["valgte"]["relationer_korrekte"]) for r in rows)
    rel_forventede = sum(len(r["wanted"]) for r in rows)

    retrieval_total = sum(1 for r in rows if r["retrieval"])
    retrieval_hits = sum(1 for r in rows if r["hit"])
    abstain_expected = sum(1 for r in rows if r["must_abstain"])
    abstain_correct = sum(1 for r in rows if r["must_abstain"] and r["abstain"])
    abstained_wrongly = sum(1 for r in rows if not r["must_abstain"] and r["abstain"])

    def _agg(niveau: str) -> dict:
        refs = sum(r[niveau]["refs"] for r in rows)
        korr = sum(r[niveau]["refs_correct"] for r in rows)
        falsk = sum(r[niveau]["refs_false"] for r in rows)
        return {
            "refs": refs,
            "refs_correct": korr,
            "refs_false": falsk,
            "ref_precision": round(korr / refs, 4) if refs else None,
        }

    summary = {
        "total": len(rows),
        # ref-enhed — baseline for selektivitet (44,3 %)
        "refs_total": total_refs,
        "refs_correct": tp,
        "refs_false": fp,
        "precision": round(tp / total_refs, 4) if total_refs else None,
        # relationel enhed (besked→tråd)
        "relationer_valgte": rel_valgte,
        "relationer_korrekte": rel_korrekt,
        "relationer_forventede": rel_forventede,
        "relation_precision": round(rel_korrekt / rel_valgte, 4) if rel_valgte else None,
        "relation_recall": round(rel_korrekt / rel_forventede, 4) if rel_forventede else None,
        "relation_precision_macro": (
            round(
                sum(
                    len(set(r["valgte"]["relationer_valgte"]) & set(r["wanted"]))
                    / len(r["valgte"]["relationer_valgte"])
                    for r in rows
                    if r["valgte"]["relationer_valgte"]
                )
                / sum(1 for r in rows if r["valgte"]["relationer_valgte"]),
                4,
            )
            if any(r["valgte"]["relationer_valgte"] for r in rows)
            else None
        ),
        "tokenvolumen": {
            "kandidater_est": sum(r["tokens_kandidater"] for r in rows),
            "valgte_est": sum(r["tokens_valgte"] for r in rows),
            "injiceret_blok_est": sum(r["tokens_blok"] for r in rows),
            "kandidat_refs": sum(r["kandidater"]["refs"] for r in rows),
            "valgte_refs": total_refs,
        },
        # beskedbaseret hit-rate
        "retrieval_total": retrieval_total,
        "retrieval_hits": retrieval_hits,
        "hit_rate": round(retrieval_hits / retrieval_total, 4) if retrieval_total else None,
        # abstention
        "abstain_expected": abstain_expected,
        "abstain_correct": abstain_correct,
        "abstention_correct_rate": round(abstain_correct / abstain_expected, 4) if abstain_expected else None,
        "abstained_when_not_expected": abstained_wrongly,
        "misses": [r["id"] for r in rows if r["retrieval"] and not r["hit"]],
        "false_relation_turns": sum(1 for r in rows if r["valgte"]["refs_false"]),
        # niveauer: kandidater (før valg) vs valgte vs injicerede
        "niveauer": {
            "kandidater": _agg("kandidater"),
            "valgte": _agg("valgte"),
            "injicerede": _agg("injicerede"),
        },
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
