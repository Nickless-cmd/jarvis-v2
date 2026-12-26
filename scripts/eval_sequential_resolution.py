#!/usr/bin/env python3
"""Sekventiel offline-evaluering af relationel arv og bløde signaler (L4).

Hvad dette script måler — og hvad det ikke gør
----------------------------------------------
Hver besked i corpus køres i rækkefølge, og hver besked kan arve resolverens
EGNE tidligere VALGTE relationer — aldrig corpus' ``thread_refs`` eller
``genoptagelser`` (de er facit/oracle og bruges kun til at måle mod).

Ingen ændring af resolveren: valglogikken simuleres her med konfigurerbare
gates, så signalerne måles individuelt og kombineret FØR nogen adfærd ændres.

Målt 25/12-2026: recency og provenance er KONSTANTER i det seedede corpus
(alle tråde er friske, alle refs ikke-tomme) og giver tilsammen 0.25 —
over ABSTAIN_THRESHOLD 0.22. Derfor måles også en «støjfri» score, hvor kun
de akser der faktisk varierer (semantik, relationer, obligation) bærer.

Filtrering: den faktiske kæde er ``resolve_context`` → ``filtrer_dubletter``
→ ``format_resolution`` (chat-kontrakten). Den aktuelle besked som milepæl
fjernes der af identitet (``current_message_id``). Uden filtreringen står
m03's egen milepæl med sem=1.0 og blokerer abstention — derfor måles
abstention efter filtrering.

Signaler
--------
- arv: forrige turs valgte tråde, decayende med alder. Blødt additivt signal —
  ingen hård afsenderregel. Varianter: «flat», «lav_sem» (arv vægter mest når
  beskeden selv har lav semantik), «kort» (blød korthedsfaktor).
- entitet: delte entiteter mellem besked og trådtekst (blødt: 0 / 0.5 / 1.0).
- obligation: tråd-obligationen (nuværende 0.4 ved blot ét delt ord) kan
  slås fra, så ét fælles ord ikke i sig selv etablerer en forpligtelse.
- gate: semantik > 0 er nuværende hård gate; sem_floor er en konfigurerbar
  hård floor; gate_mode «sem_eller_arv» lader en arvet tråd bære uden overlap.

Fejlpropagering
---------------
For hver falsk valgt tråd måles SAMMENHÆNGENDE levetid: hvor mange ture i træk
den bliver ved med at være valgt, og hvad der bryder den (decay under
tærsklen, en anden tråd med højere score, eller at tråden bliver korrekt).

Brug:
    python scripts/eval_sequential_resolution.py
    python scripts/eval_sequential_resolution.py --json /tmp/seq.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import scripts.eval_contextual_resolution as ev  # noqa: E402
import scripts.eval_relational_signals as ers  # noqa: E402
import scripts.eval_resolver_calibration as ec  # noqa: E402

HOLDOUT = (
    _REPO_ROOT
    / "tests"
    / "fixtures"
    / "contextual_resolution"
    / "2026-12-25-contextual-resolution-holdout-corpus.json"
)

KORT_GRÆNSE = 60


def _entitet_signal(kandidat, content: str) -> float:
    """Blødt entitetssignal: 0 delt → 0, 1 delt → 0.5, ≥2 delte → 1.0."""
    tekst = f"{kandidat.title} {kandidat.text}".strip()
    delt = ers._entiteter(content) & ers._entiteter(tekst)
    n = len(delt)
    if n >= 2:
        return 1.0
    if n == 1:
        return 0.5
    return 0.0


def _tråd_for(kandidat, ref_to_thread: dict[str, str]) -> str | None:
    return ref_to_thread.get(str(kandidat.ref))


def _score_støjfri(ax: dict, cr) -> float:
    """Kun de akser der varierer i corpus: semantik, relationer, obligation."""
    keys = ("semantics", "relations", "obligation")
    total = sum(cr.AXIS_WEIGHTS[k] for k in keys) or 1.0
    return sum(
        cr.AXIS_WEIGHTS[k] * max(0.0, min(1.0, float(ax.get(k, 0.0)))) for k in keys
    ) / total


def kør_sekventiel(
    data: list[dict],
    ref_to_thread: dict[str, str],
    *,
    filtrer: bool = True,
    prior_entydig: bool = True,
) -> dict:
    """Kør én fuld sekventiel række og mål P/R/F1, abstention og fejlpropagering.

    Valget sker gennem ``contextual_resolution.select_candidates`` — SAMME
    funktion som runtime bruger. Ingen lokal scoring, ingen lokale vægte,
    ingen lokale tærskler: evalueringen kan derfor ikke måle en anden kæde
    end den der faktisk kører.

    Prior til næste tur er DENNE kædes egne valgte runtime-tråde (``ref =
    thr-…``) — aldrig corpus' ``thread_refs`` eller ``ref_to_thread``.
    ``prior_entydig=False`` genskaber den målte negative evidens (rå variant).
    """
    import copy

    from core.services import contextual_resolution as cr

    aktiv_falsk: dict[str, dict] = {}
    afsluttet_falsk: list[dict] = []
    tur = 0
    prior_ids: tuple[str, ...] = ()

    tp = fp = fn = 0
    abst_ok = abst_exp = wrong_abst = 0
    tok = 0
    per_tur: list[dict] = []

    for d in data:
        tur += 1
        content = d["content"]
        wanted = set(d["wanted"])
        prior = (
            cr.PriorResolution(injected_thread_ids=prior_ids, message_id="")
            if prior_ids
            else None
        )
        res = cr.select_candidates(
            copy.deepcopy(list(d["kand"])),
            user_message=content,
            session_id=ev.EVAL_SESSION,
            current_message_id=str(d["id"]),
            prior=prior,
            timings={},
            prior_entydig=prior_entydig,
        )
        # Filtrering: den aktuelle besked som milepæl fjernes af identitet —
        # samme trin som chat-kontrakten kalder efter resolve_context.
        if filtrer and not res.abstain and res.candidates:
            res = cr.filtrer_dubletter(
                res,
                user_message=content,
                session_id=ev.EVAL_SESSION,
                current_message_id=str(d["id"]),
            )
        abst = bool(res.abstain or not res.candidates)
        sel = [] if abst else list(res.candidates)

        if d["must_abstain"]:
            abst_exp += 1
            if abst:
                abst_ok += 1
        elif abst:
            wrong_abst += 1

        rel_sel = {t for t in (_tråd_for(c, ref_to_thread) for c in sel) if t}
        rel_ok = rel_sel & wanted
        tp += len(rel_ok)
        fp += len(rel_sel - wanted)
        fn += len(wanted - rel_sel)
        tok += sum(max(1, len(f"{c.title} {c.text}".strip()) // 4) for c in sel)

        falske_nu = rel_sel - wanted
        for t in falske_nu:
            if t not in aktiv_falsk:
                aktiv_falsk[t] = {"født": tur, "længde": 0}
            aktiv_falsk[t]["længde"] += 1
        for t in list(aktiv_falsk):
            if t in falske_nu:
                continue
            årsag = (
                "blev_korrekt"
                if t in rel_ok
                else ("droppet_abstain" if abst else "droppet_anden_valgt")
            )
            afsluttet_falsk.append(
                {
                    "tråd": t,
                    "født": aktiv_falsk[t]["født"],
                    "længde": aktiv_falsk[t]["længde"],
                    "brudt_tur": tur,
                    "årsag": årsag,
                }
            )
            del aktiv_falsk[t]

        prior_ids = (
            ()
            if abst
            else tuple(
                str(c.ref)
                for c in sel
                if c.kind == "runtime-tråd" and str(c.ref).startswith("thr-")
            )
        )

        per_tur.append(
            {
                "id": d["id"],
                "abstain": abst,
                "valgte": sorted(rel_sel),
                "wanted": sorted(wanted),
                "tp": sorted(rel_ok),
                "fp": sorted(rel_sel - wanted),
                "fn": sorted(wanted - rel_sel),
            }
        )

    for t, info in aktiv_falsk.items():
        afsluttet_falsk.append(
            {
                "tråd": t,
                "født": info["født"],
                "længde": info["længde"],
                "brudt_tur": None,
                "årsag": "overlever_til_slut",
            }
        )

    P = tp / (tp + fp) if tp + fp else 0.0
    R = tp / (tp + fn) if tp + fn else 0.0
    F1 = 2 * P * R / (P + R) if P + R else 0.0
    leve = [x["længde"] for x in afsluttet_falsk]
    årsager: dict[str, int] = {}
    for x in afsluttet_falsk:
        årsager[x["årsag"]] = årsager.get(x["årsag"], 0) + 1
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
        "fejlpropagering": {
            "falske_forløb": len(afsluttet_falsk),
            "levetid_gns": round(sum(leve) / len(leve), 2) if leve else 0.0,
            "levetid_max": max(leve) if leve else 0,
            "levetid_fordeling": {str(k): leve.count(k) for k in sorted(set(leve))},
            "brudårsager": årsager,
            "forløb": afsluttet_falsk[:20],
        },
        "per_tur": per_tur,
    }


def _kronologisk_prepare(corpus: dict) -> tuple[list[dict], dict[str, str]]:
    """Som ``ec._prepare``, men hver tur ser KUN det der fandtes på tidspunktet.

    ``ev._seed_sources`` lægger alle beskeder og alle tråde ind på én gang, så
    m01 kan se tråde der først erklæres ved m31 og milepæle fra fremtidige
    beskeder. Her indlæses besked for besked i seq-rækkefølge: en tråd bliver
    først synlig når dens ``start``-besked er nået. ``expected`` og
    ``thread_refs`` bruges KUN til måling (facit/oracle) — aldrig som input.
    """
    from datetime import datetime

    from core.runtime.db_core import connect
    from core.services import contextual_resolution as cr
    from core.services import cross_session_threads as cst

    import scripts.eval_resolver_precision as ep

    messages = sorted(
        corpus.get("messages", []), key=lambda m: int(m.get("seq") or 0)
    )
    threads_by_start: dict[str, list[dict]] = {}
    for t in corpus.get("threads", []):
        if isinstance(t, dict) and t.get("start"):
            threads_by_start.setdefault(str(t["start"]), []).append(t)

    with connect() as conn:
        conn.execute("DELETE FROM chat_messages WHERE session_id = ?", (ev.EVAL_SESSION,))
        conn.execute("DELETE FROM chat_sessions WHERE session_id = ?", (ev.EVAL_SESSION,))
        conn.execute(
            "INSERT INTO chat_sessions "
            "(session_id, title, created_at, updated_at, owner_user_id) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                ev.EVAL_SESSION,
                "p5-eval",
                str(corpus.get("created_at") or ""),
                str(corpus.get("created_at") or ""),
                ev.EVAL_OWNER,
            ),
        )
    try:
        cst.delete_threads_by_session(ev.EVAL_SESSION)
    except Exception as exc:
        print(f"advarsel: eval-tråde kunne ikke ryddes: {exc}")

    ref_to_thread: dict[str, str] = {}
    data: list[dict] = []
    for m in messages:
        mid = str(m.get("id"))
        if m.get("sender") == "bjorn":
            with connect() as conn:
                conn.execute(
                    "INSERT INTO chat_messages "
                    "(message_id, session_id, role, content, user_id, workspace_name, created_at) "
                    "VALUES (?, ?, 'user', ?, ?, ?, ?)",
                    (
                        mid,
                        ev.EVAL_SESSION,
                        str(m.get("content") or ""),
                        ev.EVAL_OWNER,
                        "bjorn",
                        str(m.get("ts") or ""),
                    ),
                )
            for tid in m.get("thread_refs") or []:
                ref_to_thread[mid] = str(tid)
        for t in threads_by_start.get(mid, []):
            th = cst.create_thread(
                topic=str(t.get("navn") or ""),
                synopsis=str(t.get("beskrivelse") or ""),
                status="active",
                opened_in_session=ev.EVAL_SESSION,
            )
            ref_to_thread[str(th.get("thread_id"))] = str(t.get("thread_id"))
        content = str(m.get("content") or "")
        ts = m.get("ts")
        now = datetime.fromisoformat(ts) if ts else None
        res = cr.resolve_context(content, session_id=ev.EVAL_SESSION, now=now)
        kand = ep._alle_kandidater(cr, content, ev.EVAL_SESSION, now)
        exp = m.get("expected") or {}
        data.append(
            {
                "id": mid,
                "seq": int(m.get("seq") or 0),
                "ts": ts,
                "sender": m.get("sender"),
                "content": content,
                "intention": ec._intention(m),
                "wanted": set(ev._expected_threads(m)),
                "must_abstain": bool(exp.get("must_abstain")),
                "thread_refs": set(m.get("thread_refs") or []),
                "kand": kand,
                "valgte": list(res.candidates or []),
                "abstain": bool(res.abstain),
                "blok": cr.format_resolution(res),
            }
        )
    return data, ref_to_thread


def kør_kronologisk(corpus: dict) -> dict:
    """Kronologisk evaluering — samme kæde, men tidsisoleret seeding."""
    data, ref_to_thread = _kronologisk_prepare(corpus)
    res = kør_sekventiel(data, ref_to_thread)
    per_tur = res.pop("per_tur")
    return {
        "corpus": corpus.get("corpus_id") or "longitudinal",
        "kronologisk": res,
        "kategorier": kategorier(data, per_tur),
    }


def kør_kontinuitet(
    data: list[dict],
    ref_to_thread: dict[str, str],
    *,
    threshold: float | None = None,
    max_c: int = 6,
    filtrer: bool = True,
    entydig: bool = True,
) -> dict:
    """Mål den afgrænsede kontinuitetsmekanisme med FAKTISKE runtime-thread-id'er.

    Forrige turs valgte runtime-tråde (``ref = thr-…``) er EKSPLICIT input til
    næste turs scoring — samme formel som ``resolve_context`` bruger
    (``cr._continuity_score``). Eval-mappingen (``ref_to_thread``) bruges KUN
    til at måle mod facit, aldrig som input til valget. Ingen facit, ingen
    ``thread_refs``, ingen ``genoptagelser``.

    ``entydig=True`` kræver at netop ÉN prior-tråd har semantisk støtte i
    beskeden — ellers er kontinuiteten tvetydig og tilføjer ingen information.
    """
    from core.services import contextual_resolution as cr

    th = cr.ABSTAIN_THRESHOLD if threshold is None else threshold
    prior_ids: set[str] = set()
    tp = fp = fn = 0
    abst_ok = abst_exp = wrong_abst = 0
    tok = 0
    per_tur: list[dict] = []
    genvundne: list[dict] = []
    nye_falske: list[dict] = []
    aktiv_falsk: dict[str, dict] = {}
    afsluttet_falsk: list[dict] = []
    ture_med_prior = 0
    ture_hvor_prior_valgt = 0
    tur = 0

    def _vælg(d: dict, prior: set[str]) -> tuple[bool, list]:
        import copy

        res = cr.select_candidates(
            copy.deepcopy(list(d["kand"])),
            user_message=d["content"],
            session_id=ev.EVAL_SESSION,
            current_message_id=str(d["id"]),
            prior=(
                cr.PriorResolution(
                    injected_thread_ids=tuple(sorted(prior)), message_id=""
                )
                if prior
                else None
            ),
            timings={},
            prior_entydig=entydig,
        )
        if filtrer and not res.abstain and res.candidates:
            res = cr.filtrer_dubletter(
                res,
                user_message=d["content"],
                session_id=ev.EVAL_SESSION,
                current_message_id=str(d["id"]),
            )
        if res.abstain or not res.candidates:
            return True, []
        return False, [(0.0, c) for c in res.candidates]

    for d in data:
        tur += 1
        wanted = set(d["wanted"])
        if prior_ids:
            ture_med_prior += 1
        abst, sel = _vælg(d, prior_ids)
        _, sel_b = _vælg(d, set())

        rel_sel = {ref_to_thread.get(str(c.ref)) for _, c in sel} - {None}
        rel_base = {ref_to_thread.get(str(c.ref)) for _, c in sel_b} - {None}
        rel_ok = rel_sel & wanted
        tp += len(rel_ok)
        fp += len(rel_sel - wanted)
        fn += len(wanted - rel_sel)
        tok += sum(max(1, len(f"{c.title} {c.text}".strip()) // 4) for _, c in sel)

        if d["must_abstain"]:
            abst_exp += 1
            if abst:
                abst_ok += 1
        elif abst:
            wrong_abst += 1

        nye = sorted(rel_sel - rel_base)
        if nye:
            genvundne.append(
                {
                    "id": d["id"],
                    "nye": nye,
                    "genvundet_korrekt": sorted((rel_sel - rel_base) & wanted),
                    "nye_falske": sorted((rel_sel - rel_base) - wanted),
                    "mistet": sorted(rel_base - rel_sel),
                }
            )
            if (rel_sel - rel_base) & wanted:
                ture_hvor_prior_valgt += 1

        falske_nu = rel_sel - wanted
        for t in falske_nu:
            if t not in aktiv_falsk:
                aktiv_falsk[t] = {"født": tur, "længde": 0}
            aktiv_falsk[t]["længde"] += 1
        for t in list(aktiv_falsk):
            if t in falske_nu:
                continue
            årsag = (
                "blev_korrekt"
                if t in rel_ok
                else ("droppet_abstain" if abst else "droppet_anden_valgt")
            )
            afsluttet_falsk.append(
                {
                    "tråd": t,
                    "født": aktiv_falsk[t]["født"],
                    "længde": aktiv_falsk[t]["længde"],
                    "brudt_tur": tur,
                    "årsag": årsag,
                }
            )
            del aktiv_falsk[t]

        prior_ids = (
            set()
            if abst
            else {
                str(c.ref)
                for _, c in sel
                if c.kind == "runtime-tråd" and str(c.ref).startswith("thr-")
            }
        )

        per_tur.append(
            {
                "id": d["id"],
                "abstain": abst,
                "valgte": sorted(rel_sel),
                "wanted": sorted(wanted),
                "tp": sorted(rel_ok),
                "fp": sorted(rel_sel - wanted),
                "fn": sorted(wanted - rel_sel),
                "prior": sorted(prior_ids),
            }
        )

    for t, info in aktiv_falsk.items():
        afsluttet_falsk.append(
            {
                "tråd": t,
                "født": info["født"],
                "længde": info["længde"],
                "brudt_tur": None,
                "årsag": "overlever_til_slut",
            }
        )

    P = tp / (tp + fp) if tp + fp else 0.0
    R = tp / (tp + fn) if tp + fn else 0.0
    F1 = 2 * P * R / (P + R) if P + R else 0.0
    leve = [x["længde"] for x in afsluttet_falsk]
    årsager: dict[str, int] = {}
    for x in afsluttet_falsk:
        årsager[x["årsag"]] = årsager.get(x["årsag"], 0) + 1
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
        "ture_med_prior": ture_med_prior,
        "ture_hvor_prior_valgt": ture_hvor_prior_valgt,
        "genvundne": genvundne,
        "fejlpropagering": {
            "falske_forløb": len(afsluttet_falsk),
            "levetid_gns": round(sum(leve) / len(leve), 2) if leve else 0.0,
            "levetid_max": max(leve) if leve else 0,
            "levetid_fordeling": {str(k): leve.count(k) for k in sorted(set(leve))},
            "brudårsager": årsager,
        },
        "per_tur": per_tur,
    }


def kategorier(data: list[dict], per_tur: list[dict]) -> dict:
    """Opdel turene i de krævede kategorier og mål P/R/F1 pr. kategori."""
    msgs = {d["id"]: d for d in data}
    order = [d["id"] for d in data]
    kat: dict[str, list[dict]] = {
        "jarvis_emneskift": [],
        "blandede_afsendere": [],
        "autonome_resultater": [],
        "flere_relationer": [],
        "korte_brugerbekræftelser": [],
        "abstention": [],
    }
    for i, r in enumerate(per_tur):
        d = msgs[r["id"]]
        prev = msgs[order[i - 1]] if i > 0 else None
        if d["sender"] == "jarvis":
            if prev and prev["sender"] == "bjorn":
                kat["blandede_afsendere"].append(r)
            if prev and prev["sender"] == "jarvis":
                kat["autonome_resultater"].append(r)
            if prev and set(prev["wanted"]) and set(r["wanted"]) != set(prev["wanted"]):
                kat["jarvis_emneskift"].append(r)
        if len(d["wanted"]) > 1:
            kat["flere_relationer"].append(r)
        if d["sender"] == "bjorn" and len(d["content"]) < KORT_GRÆNSE:
            kat["korte_brugerbekræftelser"].append(r)
        if d["must_abstain"]:
            kat["abstention"].append(r)

    ud = {}
    for navn, rows in kat.items():
        tp = sum(len(r["tp"]) for r in rows)
        fp = sum(len(r["fp"]) for r in rows)
        fn = sum(len(r["fn"]) for r in rows)
        P = tp / (tp + fp) if tp + fp else 0.0
        R = tp / (tp + fn) if tp + fn else 0.0
        F1 = 2 * P * R / (P + R) if P + R else 0.0
        ud[navn] = {
            "ture": len(rows),
            "tp": tp, "fp": fp, "fn": fn,
            "P": round(P, 3), "R": round(R, 3), "F1": round(F1, 3),
            "abstain": sum(1 for r in rows if r["abstain"]),
        }
    return ud


def konfigurationer() -> list[tuple[str, dict]]:
    """De to varianter der stadig måles: runtime-kæden og den negative evidens.

    De brede tærskel- og vægtsweeps er stoppet (25/12-2026): de eksisterende
    akser skelner ikke de svage korrekte fra de falske relationer, og
    ``kør_sekventiel`` bruger nu runtime'ens ``select_candidates`` uden lokale
    knapper. Den rå kontinuitetsvariant bevares som negativ evidens.
    """
    return [
        ("runtime", {}),
        ("rå_kontinuitet", {"prior_entydig": False}),
    ]


def segmenter_analyse(data: list[dict], ref_to_thread: dict[str, str]) -> dict:
    """Måler om resolveren scorer hele beskeden som én semantisk enhed.

    Hypotese: en besked med flere meningsbærende segmenter (flere spor) taber
    recall fordi ``_coverage`` måler overlap mod HELE beskeden. Måler hvor
    mange flerrelationelle ture der har >1 segment, og hvor meget per-segment
    scoring (max over segmenter) ville løfte semantikken.
    """
    import re

    from core.services import contextual_resolution as cr

    def segmenter(text: str) -> list[str]:
        segs = [x.strip() for x in re.split(r"[.;!?]|\s+—\s+", text) if x.strip()]
        return segs or [text]

    flere = [d for d in data if len(d["wanted"]) > 1]
    løft = 0
    for d in flere:
        for c in d["kand"]:
            th = ref_to_thread.get(str(c.ref))
            if th not in d["wanted"]:
                continue
            hel = float(c.axes.get("semantics", 0.0))
            seg = max(
                (cr._coverage(x, f"{c.title} {c.text}") for x in segmenter(d["content"])),
                default=0.0,
            )
            if seg > hel + 0.05:
                løft += 1
    return {
        "flerrelationelle_ture": len(flere),
        "ture_med_flere_segmenter": sum(
            1 for d in flere if len(segmenter(d["content"])) > 1
        ),
        "semantik_loeft_ved_segmentering": løft,
    }


def abstention_analyse(data: list[dict]) -> dict:
    """Abstention FØR og EFTER filtrering, og om den aktuelle besked optager
    en kandidatplads og fortrænger relevante relationer før filtreringen.
    """
    from core.services import contextual_resolution as cr

    før = efter = fortrængt = 0
    for d in data:
        res = cr.resolve_context(d["content"], session_id=ev.EVAL_SESSION)
        if res.abstain:
            før += 1
        if any(
            c.kind == "samtalespor" and str(c.ref) == str(d["id"])
            for c in res.candidates
        ):
            fortrængt += 1
        res2 = cr.filtrer_dubletter(
            res,
            user_message=d["content"],
            session_id=ev.EVAL_SESSION,
            current_message_id=str(d["id"]),
        )
        if res2.abstain:
            efter += 1
    return {
        "abstain_foer_filtrering": før,
        "abstain_efter_filtrering": efter,
        "ture_hvor_aktuel_besked_optog_plads": fortrængt,
    }


def recency_provenance_analyse(data: list[dict], ref_to_thread: dict[str, str]) -> dict:
    """Recency og provenance som BETINGEDE støttesignaler.

    Måler om recency er et signal der hjælper: gennemsnitlig recency for
    korrekte vs falske kandidater ved lav og høj semantik. Er falske højere
    end korrekte ved lav semantik, peger recency den forkerte vej.
    """
    import statistics as st

    def gns(xs: list[float]) -> float:
        return round(st.mean(xs), 2) if xs else 0.0

    lav_k, lav_f, høj_k, høj_f = [], [], [], []
    prov = set()
    for d in data:
        wanted = set(d["wanted"])
        for c in d["kand"]:
            prov.add(round(float(c.axes.get("provenance", 0.0)), 2))
            sem = float(c.axes.get("semantics", 0.0))
            r = float(c.axes.get("recency", 0.0))
            korrekt = ref_to_thread.get(str(c.ref)) in wanted
            if sem < 0.25:
                (lav_k if korrekt else lav_f).append(r)
            elif sem >= 0.5:
                (høj_k if korrekt else høj_f).append(r)
    return {
        "provenance_unikke_vaerdier": sorted(prov),
        "lav_sem_korrekte_recency": gns(lav_k),
        "lav_sem_falske_recency": gns(lav_f),
        "hoej_sem_korrekte_recency": gns(høj_k),
        "hoej_sem_falske_recency": gns(høj_f),
    }


def dedup_foer_efter_analyse(
    corpus: dict, data: list[dict], ref_to_thread: dict[str, str]
) -> dict:
    """Identitets-baseret deduplikering FØR vs EFTER kandidatudvælgelse.

    Måler den RIGTIGE kæde på begge sider med uændret scoringsmodel:

    - ``før``: ``resolve_context`` (uden identitet) → ``filtrer_dubletter`` —
      den gamle kæde, hvor den aktuelle besked først fjernes efter udvælgelsen.
    - ``efter``: ``resolve_context(..., current_message_id=…)`` — den nye kæde,
      hvor identiteten udelukker den aktuelle besked FØR ``top``/``MAX_CANDIDATES``.

    Hver besked køres med corpus' eget tidsstempel, så recency er identisk på
    begge sider. Rapporterer P/R/F1, korrekt og falsk abstention samt
    tokenvolumen, og hvilke relationer der genvindes i de berørte ture (ture
    hvor den aktuelle besked optog en kandidatplads i den gamle kæde).
    """
    from datetime import datetime

    from core.services import contextual_resolution as cr

    ts_for = {str(m.get("id")): m.get("ts") for m in corpus.get("messages", [])}

    def _akk():
        return {"tp": 0, "fp": 0, "fn": 0, "abst_ok": 0, "abst_exp": 0,
                "wrong_abst": 0, "tok": 0}

    def _m(akk: dict) -> dict:
        P = akk["tp"] / (akk["tp"] + akk["fp"]) if akk["tp"] + akk["fp"] else 0.0
        R = akk["tp"] / (akk["tp"] + akk["fn"]) if akk["tp"] + akk["fn"] else 0.0
        F1 = 2 * P * R / (P + R) if P + R else 0.0
        return {
            "P": round(P, 3), "R": round(R, 3), "F1": round(F1, 3),
            "tp": akk["tp"], "fp": akk["fp"], "fn": akk["fn"],
            "korrekt_abstention": f"{akk['abst_ok']}/{akk['abst_exp']}",
            "falsk_abstention": akk["wrong_abst"],
            "tokenvolumen": akk["tok"],
        }

    før, efter = _akk(), _akk()
    berørte: list[dict] = []
    genvundet: list[dict] = []

    for d in data:
        mid = str(d["id"])
        ts = ts_for.get(mid) or d.get("ts")
        now = datetime.fromisoformat(ts) if ts else None
        wanted = set(d["wanted"])

        rb_pre = cr.resolve_context(d["content"], session_id=ev.EVAL_SESSION, now=now)
        optog_plads = any(
            c.kind == "samtalespor" and str(c.ref) == mid for c in rb_pre.candidates
        )
        rb = cr.filtrer_dubletter(
            rb_pre,
            user_message=d["content"],
            session_id=ev.EVAL_SESSION,
            current_message_id=mid,
        )
        ra = cr.resolve_context(
            d["content"],
            session_id=ev.EVAL_SESSION,
            now=now,
            current_message_id=mid,
        )

        for akk, res in ((før, rb), (efter, ra)):
            rel = {ref_to_thread.get(str(c.ref)) for c in res.candidates} - {None}
            akk["tp"] += len(rel & wanted)
            akk["fp"] += len(rel - wanted)
            akk["fn"] += len(wanted - rel)
            akk["tok"] += int(res.tokens_used or 0)
            if d["must_abstain"]:
                akk["abst_exp"] += 1
                if res.abstain:
                    akk["abst_ok"] += 1
            elif res.abstain:
                akk["wrong_abst"] += 1

        rel_b = {ref_to_thread.get(str(c.ref)) for c in rb.candidates} - {None}
        rel_a = {ref_to_thread.get(str(c.ref)) for c in ra.candidates} - {None}
        if optog_plads:
            berørte.append({
                "id": mid,
                "wanted": sorted(wanted),
                "før": sorted(rel_b),
                "efter": sorted(rel_a),
                "genvundet": sorted(rel_a - rel_b),
                "genvundet_korrekt": sorted((rel_a - rel_b) & wanted),
                "tabt": sorted(rel_b - rel_a),
            })
        if rel_a != rel_b:
            genvundet.append({
                "id": mid,
                "wanted": sorted(wanted),
                "før": sorted(rel_b),
                "efter": sorted(rel_a),
                "genvundet": sorted(rel_a - rel_b),
                "genvundet_korrekt": sorted((rel_a - rel_b) & wanted),
                "tabt": sorted(rel_b - rel_a),
            })

    return {
        "foer": _m(før),
        "efter": _m(efter),
        "beroerte_ture": berørte,
        "genvundne_relationer": genvundet,
    }


def evaluer_corpus(corpus: dict) -> dict:
    data, ref_to_thread = ec._prepare(corpus)
    ud: dict = {
        "corpus": corpus.get("corpus_id") or "longitudinal",
        "beskeder": len(data),
        "tråde": len(corpus.get("threads", [])),
        "segmentering": segmenter_analyse(data, ref_to_thread),
        "abstention": abstention_analyse(data),
        "recency_provenance": recency_provenance_analyse(data, ref_to_thread),
        "dedup_foer_efter": dedup_foer_efter_analyse(corpus, data, ref_to_thread),
        "konfigurationer": {},
    }
    for navn, kw in konfigurationer():
        res = kør_sekventiel(data, ref_to_thread, **kw)
        per_tur = res.pop("per_tur")
        ud["konfigurationer"][navn] = res
        if navn == "runtime":
            ud.setdefault("kategorier", {})[navn] = kategorier(data, per_tur)
    kont = kør_kontinuitet(data, ref_to_thread)
    kont.pop("per_tur", None)
    ud["kontinuitet"] = kont
    return ud


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=os.environ.get("JARVIS_ISOLATED_DB"))
    parser.add_argument("--json", dest="json_out", default="")
    parser.add_argument("--corpus", default="", help="kør kun ét corpus (sti)")
    args = parser.parse_args(argv)

    ec._setup(args.db)
    if args.corpus:
        corpora = [ev._load_corpus(args.corpus)]
    else:
        corpora = [ev._load_corpus(None), ev._load_corpus(HOLDOUT)]

    ud = {"corpora": [evaluer_corpus(c) for c in corpora]}
    print(json.dumps(ud, ensure_ascii=False, indent=2))
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(ud, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
