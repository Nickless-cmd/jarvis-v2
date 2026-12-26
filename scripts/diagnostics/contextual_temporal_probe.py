#!/usr/bin/env python3
"""Reproducerbar probe: tidslækage, tilgængelighed og HOLD-tab.

Offline mod de frosne corpora (LONG + HOLD) i throwaway-DB. Ingen modelkald,
ingen ændringer i runtime, harness eller facit. Kun runtime-data som input;
facit-baserede filtre er markeret diagnostiske.

Tre spørgsmål:

  1. Ændrer tilføjelsen af SENERE beskeder eller tråde et TIDLIGERE valg?
     (inkrementel seeding vs fuld seeding — samme ``now`` og samme
     ``current_message_id``; kun mængden af seedede rækker varierer)
  2. Hvad er faktisk tilgængeligt ved resolution ifølge runtime-data — og hvad
     er kun facits trådstart?
  3. Hvorfor taber HOLD h12/h41 og får 7 flere FP? Spor fra kilde gennem
     rangering og dedup til endeligt valg.

Kør:
  python scripts/diagnostics/contextual_temporal_probe.py \
      --out /tmp/contextual_temporal_probe.json
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import tempfile
from datetime import datetime
from pathlib import Path

WT = Path(__file__).resolve().parents[2]
if str(WT) not in sys.path:
    sys.path.insert(0, str(WT))
os.chdir(WT)

from scripts import eval_contextual_resolution as ev  # noqa: E402

CORPORA_DIR = WT / "tests" / "fixtures" / "contextual_resolution"
LONG_PATH = CORPORA_DIR / "2026-12-24-contextual-resolution-longitudinal-corpus.json"
HOLD_PATH = CORPORA_DIR / "2026-12-25-contextual-resolution-holdout-corpus.json"

SOURCES = ("samtalespor", "forpligtelse", "runtime-tråd", "informationsrelation")


def setup() -> None:
    db_path = Path(tempfile.mkdtemp(prefix="tprobe-db-")) / "eval.db"
    tmp_home = Path(tempfile.mkdtemp(prefix="tprobe-home-"))
    ev.isoler_home(tmp_home)
    (tmp_home / ".jarvis-v2" / "config").mkdir(parents=True, exist_ok=True)
    from core.runtime import db_core

    db_core.DB_PATH = db_path
    from core.runtime.db import init_db

    init_db()
    from core.identity import users as users_mod

    users_mod.add_user(
        discord_id=ev.EVAL_OWNER, name="p5-eval", role="owner", workspace="bjorn"
    )
    from core.identity import workspace_context as wc

    wc.set_context(
        workspace_name="bjorn",
        user_id=ev.EVAL_OWNER,
        role="owner",
        session_id=ev.EVAL_SESSION,
    )
    from core.services import scoped_recall_policy as policy

    policy.require_private_scope = lambda session_id="": ev.EVAL_OWNER


def _clear_milestone_cache() -> None:
    """Milepæls-cachen er SQLite-baseret og ryddes IKKE af _seed_sources.

    get_session_milestones returnerer cachen når |turns - prev_count| < 3, så
    et nyt seeding-kald med et par færre/flere turns kan få milepæle fra det
    forrige kald. Proben rydder den ved hvert seeding-kald.
    """
    from core.services import shared_cache

    try:
        shared_cache.invalidate_prefix("session_milestones:")
    except Exception as exc:  # cachen er en optimering — rydning må ikke vælte proben
        print(f"advarsel: milestone-cache kunne ikke ryddes: {exc}")


def seed(corpus: dict, *, messages: list | None = None, threads: list | None = None) -> dict[str, str]:
    sub = {
        "created_at": corpus.get("created_at"),
        "threads": list(threads if threads is not None else corpus.get("threads", [])),
        "messages": list(messages if messages is not None else corpus.get("messages", [])),
    }
    r2t = ev._seed_sources(sub)
    _clear_milestone_cache()
    return r2t


def trace(corpus: dict, msg: dict, *, r2t: dict[str, str]) -> dict:
    """Kør den faktiske valgkæde (kilder → select_candidates) og returnér sporet."""
    from core.services import contextual_resolution as cr

    query = " ".join(str(msg.get("content") or "").split()).strip()
    ts = str(msg.get("ts") or "")
    now = datetime.fromisoformat(ts)
    cands = []
    cands.extend(cr._milestone_candidates(query, ev.EVAL_SESSION))
    cands.extend(cr._open_loop_candidates(query, now))
    cands.extend(cr._thread_candidates(query, now))
    cands.extend(cr._recall_candidates(query, ev.EVAL_SESSION, now))
    items = []
    for c in cands:
        items.append(
            {
                "obj": c,
                "kind": c.kind,
                "ref": str(c.ref),
                "title": str(c.title or "")[:80],
                "thread": r2t.get(str(c.ref)),
                "dedup": cr._er_aktuelt_besked(
                    c, str(msg.get("id")), cr._norm_tekst(query), tillad_tekst_fallback=False
                ),
            }
        )
    res = cr.select_candidates(
        cands,
        user_message=query,
        session_id=ev.EVAL_SESSION,
        current_message_id=str(msg.get("id")),
        budget=cr.DEFAULT_TOKEN_BUDGET,
        consulted=list(SOURCES),
    )
    selected = {(c.kind, str(c.ref)) for c in (res.candidates or [])}
    out_cands = []
    for it in items:
        c = it["obj"]
        axes = c.axes or {}
        out_cands.append(
            {
                "kind": it["kind"],
                "ref": it["ref"],
                "title": it["title"],
                "thread": it["thread"],
                "dedup": bool(it["dedup"]),
                "selected": (it["kind"], it["ref"]) in selected,
                "score": round(float(c.score or 0.0), 4),
                "sem": round(float(axes.get("semantics", 0.0)), 4),
                "rec": round(float(axes.get("recency", 0.0)), 4),
                "prov": round(float(axes.get("provenance", 0.0)), 4),
            }
        )
    out_cands.sort(key=lambda c: c["score"], reverse=True)
    return {
        "id": str(msg.get("id")),
        "ts": ts,
        "query": query,
        "wanted": ev._expected_threads(msg),
        "refs": [str(c.ref) for c in (res.candidates or [])],
        "abstain": bool(res.abstain),
        "uncertain": bool(res.uncertain),
        "cands": out_cands,
    }


def _prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "P": round(p, 4), "R": round(r, 4), "F1": round(f, 4)}


def score_rows(rows: list[dict], r2t: dict[str, str]) -> tuple[dict, list[dict]]:
    tp = fp = fn = hit = 0
    per = []
    for r in rows:
        w = set(r["wanted"])
        if not w:
            continue
        sel = {r2t.get(ref) for ref in r["refs"] if r2t.get(ref)}
        inter = sel & w
        m_tp, m_fp, m_fn = len(inter), len(sel - w), len(w - sel)
        tp += m_tp
        fp += m_fp
        fn += m_fn
        if inter:
            hit += 1
        per.append(
            {
                "id": r["id"],
                "hit": bool(inter),
                "tp": m_tp,
                "fp": m_fp,
                "fn": m_fn,
                "sel": sorted(sel),
                "wanted": sorted(w),
            }
        )
    return {"hit": hit, **_prf(tp, fp, fn)}, per


def leakage(corpus: dict) -> dict:
    """Del 1: ændrer senere beskeder eller tråde et tidligere valg?"""
    msgs = corpus["messages"]
    order = sorted(msgs, key=lambda m: m.get("ts") or "")
    ts_sorted = order == msgs
    r2t_full = seed(corpus)
    full_rows = [trace(corpus, m, r2t=r2t_full) for m in order]
    start_ts = {str(m["id"]): str(m.get("ts") or "") for m in msgs}
    threads = list(corpus.get("threads", []))

    changed_msgs = []
    changed_tsf = []
    for i, m in enumerate(order):
        ts = str(m.get("ts") or "")
        inc_msgs = [x for x in msgs if x.get("ts") and x["ts"] < ts]
        r2t_inc = seed(corpus, messages=inc_msgs, threads=threads)
        inc = trace(corpus, m, r2t=r2t_inc)
        fut_threads = [t for t in threads if start_ts.get(str(t.get("start")), "9999") <= ts]
        r2t_tsf = seed(corpus, messages=inc_msgs, threads=fut_threads)
        tsf = trace(corpus, m, r2t=r2t_tsf)
        f = full_rows[i]

        def view(row: dict, mp: dict[str, str]) -> dict:
            # Runtime-tråd-id'er er tilfældige pr. seeding-kald — sammenlign
            # derfor på mappet corpus-tråd og på milepæls-id'er, ikke rå refs.
            sel = [c for c in row["cands"] if c["selected"]]
            return {
                "threads": sorted({mp.get(c["ref"]) for c in sel if mp.get(c["ref"])}),
                "milestones": sorted(c["ref"] for c in sel if c["kind"] == "samtalespor"),
                "kinds": sorted({c["kind"] for c in sel}),
            }

        fv, iv, tv = view(f, r2t_full), view(inc, r2t_inc), view(tsf, r2t_tsf)
        if fv != iv:
            extra = [
                c
                for c in f["cands"]
                if c["selected"] and c["ref"] not in inc["refs"] and c["kind"] == "samtalespor"
            ]
            changed_msgs.append(
                {
                    "id": m["id"],
                    "ts": ts,
                    "n_seeded_inc": len(inc_msgs),
                    "full": fv,
                    "inc": iv,
                    "extra_milestones_in_full": extra,
                    "refs_full": f["refs"],
                    "refs_inc": inc["refs"],
                    "wanted": f["wanted"],
                }
            )
        if iv != tv:
            changed_tsf.append(
                {
                    "id": m["id"],
                    "ts": ts,
                    "inc": iv,
                    "inc_tsf": tv,
                }
            )
    return {
        "corpus": corpus.get("corpus_id"),
        "ts_sorted_same_as_list": ts_sorted,
        "n_messages": len(msgs),
        "n_changed_refs_full_vs_inc": len(changed_msgs),
        "changed_msgs": changed_msgs,
        "n_changed_refs_inc_vs_inc_tsf": len(changed_tsf),
        "changed_tsf": changed_tsf,
    }


def availability(corpus: dict) -> dict:
    """Del 2: runtime-tilgængelighed vs facit-trådstart."""
    from core.services import cross_session_threads as cst
    from core.services import session_milestones as sm

    msgs = corpus["messages"]
    ts_by_id = {str(m["id"]): str(m.get("ts") or "") for m in msgs}
    seed(corpus)
    runtime_threads = []
    for t in cst.list_threads(status="active") + cst.list_threads(status="paused"):
        runtime_threads.append(
            {
                "runtime_thread_id": str(t.get("thread_id")),
                "created_at": str(t.get("created_at") or ""),
                "last_pickup_at": str(t.get("last_pickup_at") or ""),
            }
        )
    facit = []
    for t in corpus.get("threads", []):
        facit.append(
            {
                "corpus_thread_id": str(t.get("thread_id")),
                "facit_start_msg": str(t.get("start") or ""),
                "facit_start_ts": ts_by_id.get(str(t.get("start")), ""),
            }
        )
    # Runtime-tråde: findes nogen med created_at <= en corpus-ts?
    ts_values = [str(m.get("ts") or "") for m in msgs if m.get("ts")]
    earliest_ts = min(ts_values) if ts_values else ""
    runtime_created = [r["created_at"] for r in runtime_threads if r["created_at"]]
    runtime_before_earliest = sum(1 for c in runtime_created if c and earliest_ts and c <= earliest_ts)
    turns = sm._user_turns(ev.EVAL_SESSION)
    ms = sm.get_session_milestones(ev.EVAL_SESSION, tillad_llm=False)
    return {
        "corpus": corpus.get("corpus_id"),
        "earliest_corpus_ts": earliest_ts,
        "runtime_thread_created_at": runtime_created,
        "runtime_threads_before_earliest_corpus_ts": runtime_before_earliest,
        "runtime_thread_temporal_order": "unknown (created_at er seed-tid, ikke trådens start)",
        "facit_thread_starts": facit,
        "runtime_turns_in_session": len(turns),
        "milestones_returned_tillad_llm_false": len(ms),
        "milestone_anchors": [m.get("anchor_id") for m in ms],
        "max_milestones_konstant": sm._MAX_MILESTONES,
        "per_turn_max_konstant": sm._PER_TURN_MAX,
    }


def hold_trace(corpus: dict) -> dict:
    """Del 3: h12/h41 og HOLD's ekstra FP — før/efter-spor."""
    msgs = corpus["messages"]
    order = sorted(msgs, key=lambda m: m.get("ts") or "")
    ids_in_list_order = [m["id"] for m in msgs]
    ids_in_ts_order = [m["id"] for m in order]
    anomalies = []
    for i in range(1, len(msgs)):
        a, b = msgs[i - 1], msgs[i]
        if (a.get("ts") or "") > (b.get("ts") or ""):
            anomalies.append({"prev": a["id"], "prev_ts": a["ts"], "next": b["id"], "next_ts": b["ts"]})

    r2t_full = seed(corpus)
    base_rows = [trace(corpus, m, r2t=r2t_full) for m in order]
    inc_rows = []
    for m in order:
        ts = str(m.get("ts") or "")
        inc_msgs = [x for x in msgs if x.get("ts") and x["ts"] < ts]
        r2t_inc = seed(corpus, messages=inc_msgs, threads=list(corpus.get("threads", [])))
        inc_rows.append(trace(corpus, m, r2t=r2t_inc))

    base_score, base_per = score_rows(base_rows, r2t_full)
    # inc-rækkerne har hver deres r2t; map ref→tråd pr. række fra cands
    def row_map(row: dict) -> dict[str, str]:
        return {c["ref"]: c["thread"] for c in row["cands"] if c.get("thread")}

    inc_score, inc_per = score_rows(inc_rows, {})
    # genberegn inc med rækkens egen map
    tp = fp = fn = hit = 0
    inc_per = []
    for r in inc_rows:
        w = set(r["wanted"])
        if not w:
            continue
        m_ = row_map(r)
        sel = {m_.get(ref) for ref in r["refs"] if m_.get(ref)}
        inter = sel & w
        m_tp, m_fp, m_fn = len(inter), len(sel - w), len(w - sel)
        tp += m_tp
        fp += m_fp
        fn += m_fn
        if inter:
            hit += 1
        inc_per.append(
            {
                "id": r["id"],
                "hit": bool(inter),
                "tp": m_tp,
                "fp": m_fp,
                "fn": m_fn,
                "sel": sorted(sel),
                "wanted": sorted(w),
            }
        )
    inc_score = {"hit": hit, **_prf(tp, fp, fn)}

    diffs = []
    for b, d in zip(base_per, inc_per):
        if b["sel"] != d["sel"] or b["hit"] != d["hit"]:
            diffs.append({"id": b["id"], "base": b, "d": d})

    focus = {}
    by_id_base = {r["id"]: r for r in base_rows}
    by_id_inc = {r["id"]: r for r in inc_rows}
    for mid in ("h12", "h41"):
        if mid in by_id_base:
            focus[mid] = {
                "base": by_id_base[mid],
                "inc": by_id_inc[mid],
                "inc_map": row_map(by_id_inc[mid]),
            }
    return {
        "corpus": corpus.get("corpus_id"),
        "ids_in_list_order": ids_in_list_order,
        "ids_in_ts_order": ids_in_ts_order,
        "ts_anomalies_in_id_order": anomalies,
        "baseline_full_cmid": base_score,
        "d_inc_cmid": inc_score,
        "diff_count": len(diffs),
        "diffs": diffs,
        "focus_h12_h41": focus,
    }


def long_relations(corpus: dict) -> dict:
    """Del 4: LONG — hvilke relationer flytter sig trods uændret tur-hit?"""
    msgs = corpus["messages"]
    order = sorted(msgs, key=lambda m: m.get("ts") or "")
    r2t_full = seed(corpus)
    base_rows = [trace(corpus, m, r2t=r2t_full) for m in order]
    inc_rows = []
    for m in order:
        ts = str(m.get("ts") or "")
        inc_msgs = [x for x in msgs if x.get("ts") and x["ts"] < ts]
        r2t_inc = seed(corpus, messages=inc_msgs, threads=list(corpus.get("threads", [])))
        inc_rows.append((trace(corpus, m, r2t=r2t_inc), r2t_inc))

    def per_with_map(rows, maps):
        out = []
        tp = fp = fn = hit = 0
        for r, mp in zip(rows, maps):
            w = set(r["wanted"])
            if not w:
                continue
            sel = {mp.get(ref) for ref in r["refs"] if mp.get(ref)}
            inter = sel & w
            m_tp, m_fp, m_fn = len(inter), len(sel - w), len(w - sel)
            tp += m_tp
            fp += m_fp
            fn += m_fn
            if inter:
                hit += 1
            out.append({"id": r["id"], "hit": bool(inter), "tp": m_tp, "fp": m_fp, "fn": m_fn, "sel": sorted(sel), "wanted": sorted(w), "refs": r["refs"]})
        return {"hit": hit, **_prf(tp, fp, fn)}, out

    base_score, base_per = per_with_map(base_rows, [r2t_full] * len(base_rows))
    inc_score, inc_per = per_with_map([r for r, _ in inc_rows], [mp for _, mp in inc_rows])

    lost_rel, won_rel, fp_delta = [], [], []
    for b, d in zip(base_per, inc_per):
        if b["tp"] != d["tp"] or b["fn"] != d["fn"]:
            lost_rel.append({"id": b["id"], "base": b, "d": d})
        if b["fp"] != d["fp"] or b["sel"] != d["sel"]:
            fp_delta.append({"id": b["id"], "base": b, "d": d})
    return {
        "corpus": corpus.get("corpus_id"),
        "baseline_full_cmid": base_score,
        "d_inc_cmid": inc_score,
        "correct_relations_changed": lost_rel,
        "fp_or_selection_changed": fp_delta,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="/tmp/contextual_temporal_probe.json")
    args = parser.parse_args(argv)
    setup()
    long_c = ev._load_corpus(LONG_PATH)
    hold_c = ev._load_corpus(HOLD_PATH)

    result = {
        "config": {
            "worktree": str(WT),
            "python": platform.python_version(),
            "long_corpus": str(LONG_PATH),
            "hold_corpus": str(HOLD_PATH),
            "milestone_cache_cleared_per_seed": True,
            "model_calls": 0,
        },
        "leakage_long": leakage(long_c),
        "availability_long": availability(long_c),
        "hold_trace": hold_trace(hold_c),
        "long_relations": long_relations(long_c),
    }
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(
        json.dumps(
            {
                "out": args.out,
                "leakage_changed_full_vs_inc": result["leakage_long"]["n_changed_refs_full_vs_inc"],
                "leakage_changed_inc_vs_tsf": result["leakage_long"]["n_changed_refs_inc_vs_inc_tsf"],
                "leakage_ids": [x["id"] for x in result["leakage_long"]["changed_msgs"]],
                "hold_baseline": result["hold_trace"]["baseline_full_cmid"],
                "hold_d": result["hold_trace"]["d_inc_cmid"],
                "hold_ts_anomalies": len(result["hold_trace"]["ts_anomalies_in_id_order"]),
                "long_baseline": result["long_relations"]["baseline_full_cmid"],
                "long_d": result["long_relations"]["d_inc_cmid"],
                "long_correct_rel_changed": [x["id"] for x in result["long_relations"]["correct_relations_changed"]],
                "long_fp_changed": [x["id"] for x in result["long_relations"]["fp_or_selection_changed"]],
            },
            ensure_ascii=False,
            indent=1,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
