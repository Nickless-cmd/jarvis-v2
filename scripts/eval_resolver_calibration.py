#!/usr/bin/env python3
"""Kalibrerings- og fejlanalyse for Contextual Resolution (L4).

Reproducerbart måleapparat bag P5-kalibreringen. Kører offline mod det frosne
corpus uden modelkald og uden produktionsberøring.

Indhold
-------
1. Måleenheder — ref-enhed (kandidat-ref) vs relationel enhed (besked→tråd,
   micro) vs macro pr. besked, og tokenvolumen for kandidater, valgte og den
   injicerede blok. De to precisionstal (42,25 % og 34,48 %) er IKKE i modstrid:
   de måler forskellige enheder. 258 refs dækker 203 unikke (besked→tråd)-par;
   ref-enheden vægter par med mange refs (fx T1 med 41 refs) tungere.
2. FP-analyse — fordeling af falske relationer efter kilde (kind), alder
   (recency), intention (beskedens expected-type), semantisk lighed og faktisk
   samtaletilknytning (thread_refs), på tre niveauer: kandidater, valgte,
   injicerede.
3. Kalibreringsforsøg — obligation-skala, semantisk floor, tærskel og
   kombinationer, målt på ALLE kandidater før valg (ikke kun de valgte).
4. Negative resultater — IDF-vægtet semantik, relations-aksen som redning,
   soft/kind-floor, og fælden hvor re-scoring af de VALGTE gav nul effekt
   fordi resolve_context allerede har filtreret.
5. Intern robusthedskontrol — lige/ulige seq-halvdele. Dette er IKKE et
   uafhængigt holdout: samme samtaler og samme relationer, blot delt i to.
   Et reelt uafhængigt holdout kræver andre samtaler og relationer.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import scripts.eval_contextual_resolution as ev  # noqa: E402
import scripts.eval_resolver_precision as ep  # noqa: E402


def _setup(db_path_arg: str | None = None):
    db_path = ev.resolve_db_path(db_path_arg)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_home = Path(tempfile.mkdtemp(prefix="jarvis-cal-home-"))
    os.environ["HOME"] = str(tmp_home)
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

    policy.require_private_scope = lambda session_id="": ev.EVAL_OWNER  # type: ignore[assignment]


def _intention(msg: dict) -> str:
    exp = msg.get("expected") or {}
    if exp.get("must_abstain"):
        return "abstention"
    if exp.get("conflict_to_resolve"):
        return "konflikt"
    if exp.get("mandate_change"):
        return "mandat"
    if exp.get("ask_question"):
        return "spoergsmaal"
    return "fortsaettelse"


def _prepare(corpus: dict) -> tuple[list[dict], dict[str, str]]:
    from core.services import contextual_resolution as cr

    ref_to_thread = ev._seed_sources(corpus)
    data: list[dict] = []
    for m in corpus.get("messages", []):
        content = str(m.get("content") or "")
        ts = m.get("ts")
        now = datetime.fromisoformat(ts) if ts else None
        res = cr.resolve_context(content, session_id=ev.EVAL_SESSION, now=now)
        kand = ep._alle_kandidater(cr, content, ev.EVAL_SESSION, now)
        wanted = set(ev._expected_threads(m))
        exp = m.get("expected") or {}
        blok = cr.format_resolution(res)
        data.append(
            {
                "id": m.get("id"),
                "seq": int(m.get("seq") or 0),
                "ts": ts,
                "sender": m.get("sender"),
                "content": content,
                "intention": _intention(m),
                "wanted": wanted,
                "must_abstain": bool(exp.get("must_abstain")),
                "thread_refs": set(m.get("thread_refs") or []),
                "kand": kand,
                "valgte": list(res.candidates or []),
                "abstain": bool(res.abstain),
                "blok": blok,
            }
        )
    return data, ref_to_thread


def _info(c, ref_to_thread, wanted, thread_refs) -> dict:
    th = ref_to_thread.get(str(c.ref))
    return {
        "kind": c.kind,
        "ref": str(c.ref),
        "thread": th,
        "correct": th in wanted if th else False,
        "attached": th in thread_refs if th else False,
        "score": round(float(c.score), 3),
        "axes": {k: round(float(v), 3) for k, v in (c.axes or {}).items()},
    }


def _bucket_sem(v: float) -> str:
    if v == 0:
        return "0"
    if v < 0.25:
        return "0-0.25"
    if v < 0.5:
        return "0.25-0.5"
    if v < 0.75:
        return "0.5-0.75"
    return "0.75-1"


def _bucket_obl(v: float) -> str:
    if v == 0:
        return "0"
    if v < 0.5:
        return "0-0.5"
    if v < 1:
        return "0.5-1"
    return "1"


def _bucket_rec(v: float) -> str:
    if v < 0.3:
        return "<0.3"
    if v < 0.6:
        return "0.3-0.6"
    if v < 0.9:
        return "0.6-0.9"
    return ">=0.9"


def _fp_niveau(items: list[dict]) -> dict:
    falske = [c for c in items if not c["correct"]]
    korrekte = [c for c in items if c["correct"]]
    return {
        "antal": len(items),
        "korrekte": len(korrekte),
        "falske": len(falske),
        "by_kind_falsk": dict(Counter(c["kind"] for c in falske)),
        "by_kind_korrekt": dict(Counter(c["kind"] for c in korrekte)),
        "falsk_semantik": dict(Counter(_bucket_sem(c["axes"].get("semantics", 0.0)) for c in falske)),
        "falsk_obligation": dict(Counter(_bucket_obl(c["axes"].get("obligation", 0.0)) for c in falske)),
        "falsk_recency": dict(Counter(_bucket_rec(c["axes"].get("recency", 0.0)) for c in falske)),
        "falsk_relations": dict(
            Counter("0" if c["axes"].get("relations", 0.0) == 0 else ">0" for c in falske)
        ),
        "falsk_attached": sum(1 for c in falske if c["attached"]),
        "korrekt_attached": sum(1 for c in korrekte if c["attached"]),
    }


def fp_analyse(data: list[dict], ref_to_thread: dict[str, str]) -> dict:
    rows = []
    for d in data:
        wanted = d["wanted"]
        tref = d["thread_refs"]
        kandidater = [_info(c, ref_to_thread, wanted, tref) for c in d["kand"]]
        valgte = [_info(c, ref_to_thread, wanted, tref) for c in d["valgte"]]
        inj = [
            i
            for i, c in zip(valgte, d["valgte"])
            if c.title and c.title in d["blok"]
        ]
        rows.append(
            {
                "id": d["id"],
                "intention": d["intention"],
                "wanted": sorted(wanted),
                "thread_refs": sorted(tref),
                "kandidater": kandidater,
                "valgte": valgte,
                "injicerede": inj,
            }
        )

    # Intention: falske pr. valgte pr. besked-type
    intent: dict[str, dict] = {}
    for r in rows:
        it = r["intention"]
        slot = intent.setdefault(it, {"beskeder": 0, "valgte": 0, "falske": 0})
        slot["beskeder"] += 1
        slot["valgte"] += len(r["valgte"])
        slot["falske"] += sum(1 for c in r["valgte"] if not c["correct"])
    for slot in intent.values():
        slot["fp_rate"] = (
            round(slot["falske"] / slot["valgte"], 3) if slot["valgte"] else None
        )

    fp_threads = Counter(
        c["thread"] or "NO_THREAD"
        for r in rows
        for c in r["valgte"]
        if not c["correct"]
    )
    valgte_pr_besked = Counter(len(r["valgte"]) for r in rows)
    return {
        "nivaaer": {
            "kandidater": _fp_niveau([c for r in rows for c in r["kandidater"]]),
            "valgte": _fp_niveau([c for r in rows for c in r["valgte"]]),
            "injicerede": _fp_niveau([c for r in rows for c in r["injicerede"]]),
        },
        "intention": intent,
        "fp_threads_top": fp_threads.most_common(15),
        "valgte_pr_besked": {str(k): v for k, v in sorted(valgte_pr_besked.items())},
    }


def _enheder(data: list[dict], ref_to_thread: dict[str, str]) -> dict:
    refs_total = sum(len(d["valgte"]) for d in data)
    refs_ok = sum(
        1
        for d in data
        for c in d["valgte"]
        if ref_to_thread.get(str(c.ref)) in d["wanted"]
    )
    par_total = 0
    par_ok = 0
    per_besked: list[float] = []
    refs_pr_par: Counter = Counter()
    for d in data:
        par = {
            ref_to_thread.get(str(c.ref))
            for c in d["valgte"]
            if ref_to_thread.get(str(c.ref))
        }
        par_total += len(par)
        par_ok += len(par & d["wanted"])
        if par:
            per_besked.append(len(par & d["wanted"]) / len(par))
        for c in d["valgte"]:
            th = ref_to_thread.get(str(c.ref))
            if th:
                refs_pr_par[th] += 1
    tok_valgte = sum(
        sum(max(1, len(f"{c.title} {c.text}".strip()) // 4) for c in d["valgte"])
        for d in data
    )
    tok_kand = sum(
        sum(max(1, len(f"{c.title} {c.text}".strip()) // 4) for c in d["kand"])
        for d in data
    )
    tok_blok = sum(len(d["blok"]) // 4 for d in data)
    return {
        "ref_enhed": {
            "korrekte": refs_ok,
            "total": refs_total,
            "precision": round(refs_ok / refs_total, 4) if refs_total else None,
        },
        "relationel_enhed_micro": {
            "korrekte": par_ok,
            "total": par_total,
            "precision": round(par_ok / par_total, 4) if par_total else None,
        },
        "relationel_enhed_macro": {
            "beskeder": len(per_besked),
            "precision": round(sum(per_besked) / len(per_besked), 4)
            if per_besked
            else None,
        },
        "refs_pr_par": {
            "par": len(refs_pr_par),
            "par_med_flere_refs": sum(1 for v in refs_pr_par.values() if v > 1),
            "top": refs_pr_par.most_common(9),
        },
        "tokenvolumen": {
            "kandidater_est": tok_kand,
            "valgte_est": tok_valgte,
            "injiceret_blok_est": tok_blok,
            "kandidat_refs": sum(len(d["kand"]) for d in data),
            "valgte_refs": refs_total,
        },
    }


def _idf_map(docs: list[str], terms) -> dict[str, float]:
    df: Counter = Counter()
    for d in docs:
        for t in terms(d):
            df[t] += 1
    n = len(docs) or 1
    return {t: math.log((n + 1) / (c + 1)) + 1.0 for t, c in df.items()}


def _idf_coverage(query: str, text: str, idf: dict[str, float], terms) -> float:
    q = terms(query)
    if not q:
        return 0.0
    qs = sorted(q, key=lambda t: idf.get(t, 1.0), reverse=True)[:5]
    den = sum(idf.get(t, 1.0) for t in qs) or 1.0
    shared = set(qs) & terms(text)
    return min(1.0, sum(idf.get(t, 1.0) for t in shared) / den)


def _evaluate(
    data: list[dict],
    ref_to_thread: dict[str, str],
    *,
    score_fn=None,
    threshold: float | None = None,
    sem_floor: float = 0.0,
    relations_floor: float | None = None,
    kind_floor: dict[str, float] | None = None,
    max_c: int = 6,
) -> dict:
    from core.services import contextual_resolution as cr

    th = cr.ABSTAIN_THRESHOLD if threshold is None else threshold
    base = (lambda c, d: cr._weighted(c.axes)) if score_fn is None else score_fn
    tp = fp = fn = 0
    abst_ok = abst_exp = wrong_abst = 0
    tok = 0
    for d in data:
        scored = []
        for c in d["kand"]:
            sem = c.axes.get("semantics", 0.0)
            if sem < sem_floor:
                continue
            if relations_floor is not None and c.axes.get("relations", 0.0) < relations_floor:
                continue
            if kind_floor and sem < kind_floor.get(c.kind, 0.0):
                continue
            s = base(c, d)
            if s is None:
                continue
            scored.append((s, c))
        scored.sort(key=lambda x: -x[0])
        top = scored[0][0] if scored else 0.0
        if top < th:
            abst = True
            sel = []
        else:
            abst = False
            sel = [c for s, c in scored[:max_c] if s >= th]
        if d["must_abstain"]:
            abst_exp += 1
            if abst:
                abst_ok += 1
        elif abst:
            wrong_abst += 1
        rel_sel = {ref_to_thread.get(str(c.ref)) for c in sel} - {None}
        rel_ok = rel_sel & d["wanted"]
        tp += len(rel_ok)
        fp += len(rel_sel - d["wanted"])
        fn += len(d["wanted"] - rel_sel)
        tok += sum(max(1, len(f"{c.title} {c.text}".strip()) // 4) for c in sel)
    P = tp / (tp + fp) if tp + fp else 0.0
    R = tp / (tp + fn) if tp + fn else 0.0
    F1 = 2 * P * R / (P + R) if P + R else 0.0
    return {
        "P": round(P, 3),
        "R": round(R, 3),
        "F1": round(F1, 3),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "abst": f"{abst_ok}/{abst_exp}",
        "wrong_abst": wrong_abst,
        "tok": tok,
    }


def kalibrering(data: list[dict], ref_to_thread: dict[str, str], corpus: dict) -> dict:
    from core.services import contextual_resolution as cr

    def _obl(scale: float):
        def f(c, d):
            ax = dict(c.axes)
            ax["obligation"] = ax.get("obligation", 0.0) * scale
            return cr._weighted(ax)

        return f

    out: dict[str, dict] = {}
    out["baseline"] = _evaluate(data, ref_to_thread)
    out["obligation_skala"] = {
        str(s): _evaluate(data, ref_to_thread, score_fn=_obl(s))
        for s in (1.0, 0.75, 0.5, 0.25, 0.0)
    }
    out["semantisk_floor"] = {
        str(f): _evaluate(data, ref_to_thread, sem_floor=f)
        for f in (0.0, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5)
    }
    out["taerskel"] = {
        str(t): _evaluate(data, ref_to_thread, threshold=t)
        for t in (0.22, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5)
    }
    out["kombinationer"] = {
        f"obl={s},floor={f},th={t}": _evaluate(
            data, ref_to_thread, score_fn=_obl(s), sem_floor=f, threshold=t
        )
        for s, f, t in ((0.5, 0.3, 0.22), (0.5, 0.3, 0.30), (0.5, 0.0, 0.34), (0.0, 0.3, 0.22))
    }

    # Negative resultater -------------------------------------------------
    docs = [str(m.get("content") or "") for m in corpus.get("messages", [])]
    docs += [
        f"{t.get('navn', '')} {t.get('beskrivelse', '')}"
        for t in corpus.get("threads", [])
        if isinstance(t, dict)
    ]
    idf = _idf_map(docs, cr._dansk_terms)

    def _idf_score(c, d):
        ax = dict(c.axes)
        ax["semantics"] = _idf_coverage(d["content"], f"{c.title} {c.text}", idf, cr._dansk_terms)
        return cr._weighted(ax)

    out["negativt_idf_semantik"] = {
        "uden_floor": _evaluate(data, ref_to_thread, score_fn=_idf_score),
        "floor_0.25": _evaluate(data, ref_to_thread, score_fn=_idf_score, sem_floor=0.25),
    }
    out["negativt_relations_floor"] = {
        str(r): _evaluate(data, ref_to_thread, relations_floor=r)
        for r in (0.0, 0.2, 0.4)
    }
    out["negativt_kind_floor"] = _evaluate(
        data, ref_to_thread, kind_floor={"samtalespor": 0.25, "runtime-tråd": 0.2}
    )
    out["negativt_soft_floor"] = {
        "floor0.25+obligation>=0.5": _evaluate(
            data,
            ref_to_thread,
            score_fn=lambda c, d: None
            if (
                c.axes.get("semantics", 0.0) < 0.25
                and c.axes.get("obligation", 0.0) < 0.5
            )
            else cr._weighted(c.axes),
        )
    }
    # Fælden: re-scoring af de VALGTE flytter intet, fordi resolve_context
    # allerede har filtreret. Det var den oprindelige «obl_scale nul effekt».
    out["faelde_rescoring_af_valgte"] = {
        "note": "re-scoring kun af res.candidates: obligation-skala flytter intet, "
        "fordi valget allerede er gjort i resolve_context",
        "valgte_antal": sum(len(d["valgte"]) for d in data),
    }
    return out


def intern_robusthedskontrol(data: list[dict], ref_to_thread: dict[str, str]) -> dict:
    """Lige/ulige seq-halvdele — samme samtaler og relationer, blot delt i to.

    Dette er en intern robusthedskontrol, IKKE et uafhængigt holdout.
    """
    dev = [d for d in data if d["seq"] % 2 == 0]
    ho = [d for d in data if d["seq"] % 2 == 1]
    out = {"note": "intern robusthedskontrol (lige/ulige seq) — ikke uafhængigt holdout", "n_dev": len(dev), "n_ulige": len(ho)}
    for floor in (0.0, 0.2, 0.25, 0.3):
        out[f"floor={floor}"] = {
            "lige": _evaluate(dev, ref_to_thread, sem_floor=floor),
            "ulige": _evaluate(ho, ref_to_thread, sem_floor=floor),
        }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=os.environ.get("JARVIS_ISOLATED_DB"))
    parser.add_argument("--json", dest="json_out", default="")
    parser.add_argument("--corpus", default="")
    args = parser.parse_args(argv)

    _setup(args.db)
    corpus = ev._load_corpus(args.corpus or None)
    data, ref_to_thread = _prepare(corpus)

    result = {
        "enheder": _enheder(data, ref_to_thread),
        "fp_analyse": fp_analyse(data, ref_to_thread),
        "kalibrering": kalibrering(data, ref_to_thread, corpus),
        "intern_robusthedskontrol": intern_robusthedskontrol(data, ref_to_thread),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
