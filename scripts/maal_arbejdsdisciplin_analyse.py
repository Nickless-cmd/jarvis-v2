#!/usr/bin/env python3
"""Analyse af de optagne live-kørsler (``maal_arbejdsdisciplin_live.py``).

Kører lokalt på de hentede json-filer — rører hverken CT105 eller prod.

Alt her er OBSERVERET i eventstrømmen, undtagen de felter der er mærket
``heuristik``. Svarmarkøren måles på de rå legacy-deltaer (translatoren stripper
den, så v2-strømmen kan ikke vise den); værktøjskald EFTER markøren er
v2-``tool_use``-blokke hvis starttid ligger efter markørens første tegn.

Kasserede kørsler: ``prompt_bevis`` og ``arm_log`` skal vise at armen nåede
sektionerne. En kørsel hvor de ikke passer med ``meta.arm`` markeres ``ugyldig``
og tæller ikke med i aggregaterne.

  python scripts/maal_arbejdsdisciplin_analyse.py DIR [--json]
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

MARKER = "[[jarvis:answer]]"
LOFT, MAAL = 180, (90, 150)
FLADE_VAERKTOEJER = ("vis_graf", "vis_widget", "render_mermaid")
FENCE = re.compile(r"```jarvis-ui\s*\n(.*?)```", re.S)
ARM_MAERKE = {"A": "at most 2–3 rendered lines", "B": "ARBEJDSGANG (hver runde)", "C": "WORKFLOW (every round): The opening of the turn is unrestricted; say"}


def _blokke(v2: list[dict]) -> list[dict]:
    """Saml v2 content blocks til [{index,type,t,name,text}] i startrækkefølge."""
    aabne: dict[int, dict] = {}
    ud: list[dict] = []
    for f in v2:
        d, e = f["data"], f["event"]
        if e == "content_block_start":
            cb = d.get("content_block") or {}
            aabne[d["index"]] = {"index": d["index"], "type": cb.get("type"), "t": f["t"],
                                 "name": cb.get("name", ""), "text": "", "round_key": cb.get("round_key", "")}
        elif e == "content_block_delta":
            b = aabne.get(d.get("index"))
            if b is not None:
                dl = d.get("delta") or {}
                b["text"] += dl.get("text") or dl.get("thinking") or dl.get("partial_json") or ""
        elif e == "content_block_stop":
            b = aabne.pop(d.get("index"), None)
            if b is not None:
                b["t_slut"] = f["t"]
                ud.append(b)
    return sorted(ud, key=lambda b: b["t"])


def _marker(legacy: list[dict]) -> dict:
    """Svarmarkørens FAKTISKE placering i den rå strøm — med repoets egen scanner.

    ``AnswerMarkerStream`` tæller kun en markør i begyndelsen af en linje, uden for
    kodehegn og ucitereret. Et simpelt ``count`` ville tælle omtaler (c4 handler om
    markøren) som markører.
    """
    from core.services.code_answer_boundary import AnswerMarkerStream

    scanner = AnswerMarkerStream(deduplicate=False)
    antal, foerste, kumul = 0, None, 0
    for f in legacy:
        if f["event"] != "delta":
            continue
        d = str(f["data"].get("delta") or "")
        for kind, vaerdi in scanner.feed(d):
            if kind == "answer_start":
                antal += 1
                if foerste is None:
                    foerste = {"t": f["t"], "tegn_foer": kumul}
        kumul += len(d)
    return {"antal": antal, "foerste": foerste}


def _faser(legacy: list[dict]) -> dict:
    """Runtimens EGEN klassifikation: ``commentary`` vs ``final_answer`` pr. delta.

    ``tools_efter_final``: værktøjsstart EFTER første final_answer-delta — arbejde
    genoptaget efter påbegyndt slutbesked, målt direkte. ``skift_tilbage``: antal
    final_answer→commentary-skift. ``segmenter``: commentary-tekst mellem
    værktøjsstarter (arbejdssynteser efter runtimens egen definition).
    """
    seg: list[int] = []
    aktuel, fase, foerste_final = "", None, None
    tools: list[tuple[float, str]] = []
    skift = 0
    set_tool = set()
    for f in legacy:
        e, d = f["event"], f["data"]
        if e == "delta":
            p = d.get("phase")
            txt = str(d.get("delta") or "")
            if p == "final_answer" and foerste_final is None:
                foerste_final = f["t"]
            if fase == "final_answer" and p == "commentary":
                skift += 1
            if p == "commentary":
                aktuel += txt
            elif aktuel:
                seg.append(aktuel)
                aktuel = ""
            fase = p
        elif e == "working_step" and d.get("er_vaerktoej") and str(d.get("status")) == "running":
            tid = str(d.get("tool_id") or "")
            if tid and tid not in set_tool:
                set_tool.add(tid)
                tools.append((f["t"], str(d.get("action") or "")))
                if aktuel:
                    seg.append(aktuel)
                    aktuel = ""
    if aktuel:
        seg.append(aktuel)
    efter = [n for t, n in tools if foerste_final is not None and t > foerste_final]
    return {"foerste_final_t": foerste_final, "tools_efter_final": len(efter),
            "tools_efter_final_navne": efter, "skift_tilbage": skift,
            "segmenter": [len(t.strip()) for t in seg if t.strip()], "tool_starter": len(tools)}


def _sim(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a[:700], b[:700]).ratio()


def analyser(r: dict, costs: dict | None = None) -> dict:
    meta, v2, legacy = r["meta"], r["v2_frames"], r["legacy_frames"]
    bl = _blokke(v2)
    tool = [b for b in bl if b["type"] == "tool_use"]
    tekst = [b for b in bl if b["type"] == "text" and b["text"].strip()]
    sidste_t = max((b["t"] for b in tool), default=-1.0)
    synt = [b for b in tekst if b["t"] < sidste_t]
    slut = [b for b in tekst if b["t"] > sidste_t]
    mk = _marker(legacy)
    efter_marker = [b for b in tool if mk["foerste"] and b["t"] > mk["foerste"]["t"]]
    sys_events = [(f["t"], f["data"].get("kind"), f["data"].get("payload") or {}) for f in v2 if f["event"] == "system_event"]
    runder = [e for e in sys_events if e[1] == "round_start"]
    pr_runde = Counter()
    rt = [e[0] for e in runder] + [1e9]
    for b in tool:
        for i in range(len(rt) - 1):
            if rt[i] <= b["t"] < rt[i + 1]:
                pr_runde[i] += 1
    # Stille runder: runder med værktøjskald men UDEN tekst i samme runde. En «blind runde»
    # er det nudgen oprindeligt skulle forhindre; en arm der fjerner synteser skal ikke
    # belønnes for at gøre runderne tavse.
    vinduer = [e[0] for e in runder] + [1e9]
    med_tools = stille = 0
    for i in range(len(vinduer) - 1):
        lo, hi = vinduer[i], vinduer[i + 1]
        har_tool = any(lo <= b["t"] < hi for b in tool)
        if har_tool and i > 0:  # runde 0 er turens åbning, uden begrænsning
            med_tools += 1
            if not any(lo <= b["t"] < hi and len(b["text"].strip()) > 3 for b in tekst):
                stille += 1
    boundary = next((e for e in sys_events if e[1] == "code_answer_boundary"), None)
    fas = [e for e in sys_events if e[1] == "final_answer_start"]
    dc = next((e for e in sys_events if e[1] == "delivery_committed"), None)
    slut_tekst = "\n".join(b["text"] for b in slut)
    alt_tekst = "\n".join(b["text"] for b in tekst)
    fences = [(m.start(), m.group(1)) for m in FENCE.finditer(slut_tekst)]
    fence_typer = []
    for _, body in fences:
        try:
            fence_typer.append(str(json.loads(body).get("type")))
        except ValueError:  # ugyldig JSON i fladen tælles som 'ugyldig' i stedet for at forsvinde
            fence_typer.append("ugyldig")
    maxsim = 0.0
    for i in range(len(tekst)):
        for j in range(i + 1, len(tekst)):
            if len(tekst[i]["text"]) > 80 and len(tekst[j]["text"]) > 80:
                maxsim = max(maxsim, _sim(tekst[i]["text"], tekst[j]["text"]))
    usage = next((f["data"].get("usage") for f in v2 if f["event"] == "message_delta"), {}) or {}
    done = next((f["data"] for f in legacy if f["event"] == "done"), {})
    cache = [e["payload"] for e in r["db_events"] if e["kind"] == "cache.telemetry"]
    bevis = r.get("prompt_bevis") or []
    armlog = Counter(x["arm"] for x in r.get("arm_log") or [])
    arm = meta["arm"]
    nudges = r.get("nudge_bevis") or []
    nudge_ok = (not nudges or all("90–150" in n for n in nudges)) if arm in ("D", "E") \
        else all("skriv én kort sætning" in n for n in nudges)
    gyldig = bool(bevis) and all(b["markoerer"].get(arm) for b in bevis if b.get("caller_phase") in (None, "initial")) \
        and (set(armlog) <= {arm}) and nudge_ok
    guard = [f for f in legacy if f["event"] == "scan_correction"] + [
        {"t": t} for t, k, _ in sys_events if k == "scan_correction"]
    guard_korrektion = [e for e in r["db_events"] if "korrektion" in e["kind"] or "flade_repair" in e["kind"]]
    faser = _faser(legacy)
    rows = (costs or {}).get(meta["run_id"], [])
    ledger = {
        "kald": len(rows),
        "input": sum(x["input_tokens"] for x in rows),
        "output": sum(x["output_tokens"] for x in rows),
        "reasoning": sum(x.get("reasoning_tokens", 0) for x in rows),
        "cache_hit": sum(x["cache_hit_tokens"] for x in rows),
        "cache_miss": sum(x["cache_miss_tokens"] for x in rows),
        "usd": round(sum(x["cost_usd"] for x in rows), 5),
        "lanes": dict(Counter(f'{x["lane"]}/{x.get("purpose") or ""}' for x in rows)),
    } if rows else None
    trace = [e["payload"] for e in r["db_events"] if e["kind"] == "runtime.visible_run_execution_trace"]
    sidste_trace = trace[-1] if trace else {}
    return {
        "id": f'{meta["scenario"]}_{arm}_{meta["rep"]}', "arm": arm, "scenario": meta["scenario"],
        "mode": meta["mode"], "gyldig": gyldig, "varighed_s": v2[-1]["t"] if v2 else 0,
        "runder": len(runder), "vaerktoejskald": len(tool),
        "kald_pr_runde": round(len(tool) / len(runder), 2) if runder else 0.0,
        "runder_med_flere_kald": sum(1 for n in pr_runde.values() if n >= 2),
        "runder_med_et_kald": sum(1 for n in pr_runde.values() if n == 1),
        "run_code_kald": sum(1 for b in tool if b["name"] == "run_code"),
        "synteser": [len(b["text"].strip()) for b in synt],
        "synteser_commentary": faser["segmenter"],
        "runder_med_tools_efter_aabning": med_tools, "stille_runder": stille,
        "faser": {k: faser[k] for k in ("foerste_final_t", "tools_efter_final", "tools_efter_final_navne", "skift_tilbage", "tool_starter")},
        "ledger": ledger,
        "levering": {"phase": sidste_trace.get("delivery_phase"), "reason": sidste_trace.get("delivery_reason"),
                     "second_pass": sidste_trace.get("provider_second_pass_status")},
        "godkendelser": len(r.get("godkendelser_afvist") or []),
        "slutblokke": [len(b["text"].strip()) for b in slut],
        "dobbeltproduktion_maxsim": round(maxsim, 2),
        "marker_antal": mk["antal"], "marker": mk["foerste"],
        "vaerktoej_efter_marker": len(efter_marker),
        "tool_efter_final_answer_start": sum(1 for b in tool if fas and b["t"] > fas[0][0]),
        "fold": {"delivery_committed_t": dc and dc[0], "final_answer_start": [e[0] for e in fas],
                 "boundary_index": boundary and boundary[2].get("index"),
                 "boundary_t": boundary and boundary[0],
                 "sidste_tekstblok_index": slut[-1]["index"] if slut else None,
                 "tekstblokke_efter_sidste_tool": len(slut)},
        "flader": {"hegn_i_slut": len(fences), "typer": fence_typer,
                   "hegn_i_alt": alt_tekst.count("```jarvis-ui"),
                   "html": sum(1 for t in fence_typer if t == "html"),
                   "vaerktoej": [b["name"] for b in tool if b["name"] in FLADE_VAERKTOEJER + ("vaelg_flade",)],
                   "foerste_pos": round(fences[0][0] / max(len(slut_tekst), 1), 2) if fences else None,
                   "prosa_efter_foerste": (len(slut_tekst) - fences[0][0]) if fences else None,
                   "appendiks": bool(fences and fences[0][0] / max(len(slut_tekst), 1) >= 0.85)},
        "guard": {"scan_correction": len(guard), "korrektions_events": [e["kind"] for e in guard_korrektion]},
        "tokens": {"input": done.get("input_tokens") or usage.get("input_tokens"),
                   "output": done.get("output_tokens") or usage.get("output_tokens"),
                   "cache_hit": sum(int(c.get("cache_hit_tokens") or c.get("prompt_cache_hit_tokens") or 0) for c in cache) or usage.get("cache_hit_tokens"),
                   "cache_miss": sum(int(c.get("cache_miss_tokens") or c.get("prompt_cache_miss_tokens") or 0) for c in cache) or usage.get("cache_miss_tokens"),
                   "cache_events": len(cache)},
        "prompt": {"tegn": bevis[0]["tegn"] if bevis else None, "arm_log": dict(armlog)},
        "slut_tegn": len(slut_tekst.strip()),
    }


def aggreger(raekker: list[dict]) -> dict:
    def pct(n, d):
        return round(100 * n / d, 1) if d else 0.0
    ud = {}
    grp = defaultdict(list)
    for x in raekker:
        if x["gyldig"]:
            grp[(x["mode"], x["arm"])].append(x)
    for (mode, arm), xs in sorted(grp.items()):
        syn = [n for x in xs for n in x["synteser"]]
        ud[f"{mode}/{arm}"] = {
            "kørsler": len(xs),
            "runder_snit": round(statistics.mean(x["runder"] for x in xs), 1),
            "kald_pr_runde": round(sum(x["vaerktoejskald"] for x in xs) / max(sum(x["runder"] for x in xs), 1), 2),
            "synteser": len(syn),
            "syntese_median": int(statistics.median(syn)) if syn else 0,
            "syntese_over_180_pct": pct(sum(1 for n in syn if n > LOFT), len(syn)),
            "syntese_90_150_pct": pct(sum(1 for n in syn if MAAL[0] <= n <= MAAL[1]), len(syn)),
            "tool_efter_marker": sum(x["vaerktoej_efter_marker"] for x in xs),
            "kørsler_m_marker": sum(1 for x in xs if x["marker_antal"]),
            "dobbeltprod_kørsler": sum(1 for x in xs if x["dobbeltproduktion_maxsim"] >= 0.8 or len(x["slutblokke"]) > 1),
            "flader_kørsler": sum(1 for x in xs if x["flader"]["hegn_i_slut"] or x["flader"]["vaerktoej"]),
            "guard_aktiveringer": sum(x["guard"]["scan_correction"] for x in xs),
            "input_tokens_snit": int(statistics.mean(x["tokens"]["input"] or 0 for x in xs)),
            "output_tokens_snit": int(statistics.mean(x["tokens"]["output"] or 0 for x in xs)),
        }
    return ud


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    raekker = []
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    cf = Path(a.dir) / "_costs" / "costs.json"
    costs = json.loads(cf.read_text()) if cf.exists() else None
    for fil in sorted(Path(a.dir).glob("*.json")):
        try:
            r = json.loads(fil.read_text())
            if "v2_frames" in r:
                raekker.append(analyser(r, costs))
        except (ValueError, KeyError) as exc:  # en ødelagt optagelse skal nævnes, ikke forsvinde
            print(f"SPRUNGET OVER {fil.name}: {exc!r}", file=sys.stderr)
    res = {"koersler": raekker, "aggregat": aggreger(raekker)}
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    for x in raekker:
        print(f'{x["id"]:8} gyldig={x["gyldig"]!s:5} runder={x["runder"]:2} kald={x["vaerktoejskald"]:3} '
              f'k/r={x["kald_pr_runde"]:.2f} syn={len(x["synteser"]):2} marker={x["marker_antal"]} '
              f'tool_efter={x["vaerktoej_efter_marker"]} slutblk={x["slutblokke"]} flader={x["flader"]["hegn_i_slut"]}/{x["flader"]["vaerktoej"]} '
              f'in/out={x["tokens"]["input"]}/{x["tokens"]["output"]}')
    print(json.dumps(res["aggregat"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
