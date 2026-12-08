"""Femdelt benchmark: native værktøjsvej vs. PTC run_code.

Krav (Bjørn 8/12-2026): individuelle deadlines og persistens af HVERT
delresultat, så én fejl ikke taber hele målingen. Hver (opgave, arm, kørsel)
skrives til disk straks den er færdig, og en genstart springer færdige over.

Kold/varm cache måles ved at køre hver arm to gange med identisk prompt:
kørsel 1 er kold, kørsel 2 rammer samme prefix og skal vise hit i runde 1.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import time
import traceback
import urllib.request

_REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO))
os.environ.setdefault("JARVIS_HOME", os.path.expanduser("~/.jarvis-v2"))

BASE = "https://api.deepseek.com/v1"
MODEL = "deepseek-v4-flash"
ROOT = pathlib.Path(os.environ.get("PTC_BENCH_ROOT") or "/tmp/ptc_bench")
OUT = ROOT / "results.json"
DEADLINE_S = 150.0          # pr. måling (én opgave, én arm, én kørsel)
HTTP_TIMEOUT_S = 60.0


def _opsaet():
    ROOT.mkdir(parents=True, exist_ok=True)
    data = ROOT / "data"
    data.mkdir(exist_ok=True)
    (data / "one.txt").write_text("tal: 17\n")
    (data / "two.txt").write_text("tal: 25\n")
    (data / "three.txt").write_text("tal: 40\n")
    (data / "index.txt").write_text(str(data / "two.txt") + "\n")
    linjer = ["ERROR noget gik galt" if (i % 13 == 0 and i < 481) else "INFO alt er fint"
              for i in range(500)]
    (data / "big.txt").write_text("\n".join(linjer) + "\n")
    return str(data), sum(1 for l in linjer if l.startswith("ERROR"))


DATA, ERROR_FORVENTET = _opsaet()

TASKS = [
    ("1-simpelt-opslag",
     f"Læs filen {DATA}/one.txt og svar KUN med tallet.", "17"),
    ("2-uafhaengige-kald",
     f"Læs {DATA}/one.txt, {DATA}/two.txt og {DATA}/three.txt og svar KUN med summen.", "82"),
    ("3-afhaengige-kald",
     f"Læs {DATA}/index.txt. Den indeholder en sti til en anden fil. "
     "Læs den fil og svar KUN med tallet i den.", "25"),
    ("4-filtrering",
     f"Læs {DATA}/big.txt og svar KUN med antallet af linjer der starter med ERROR.",
     str(ERROR_FORVENTET)),
    ("5-fri-beslutning",
     f"Læs {DATA}/one.txt, {DATA}/two.txt og {DATA}/three.txt og svar KUN med summen.", "82"),
]


def _key() -> str:
    from core.runtime.secrets import read_runtime_key
    return str(read_runtime_key("deepseek_api_key", env_override="DEEPSEEK_API_KEY") or "")


def http(messages, tools, timeout=None):
    """Ét modelkald. ``timeout`` er kalderens restbudget, ikke en fast konstant.

    Målt 8/12-2026: fristen blev kun kontrolleret MELLEM runder, mens kaldet
    havde sin egen 60 s-timeout. En kørsel på 160,8 s slap derfor gennem en
    frist på 150 s med ``deadline_ramt=False``. Fristen skal bæres af det
    enkelte kald, ellers er den en påstand om et loft den ikke håndhæver.
    """
    krop = json.dumps({"model": MODEL, "messages": messages, "tools": tools,
                       "temperature": 0, "stream": False}).encode()
    req = urllib.request.Request(
        BASE + "/chat/completions", data=krop,
        headers={"Authorization": "Bearer " + _key(), "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout or HTTP_TIMEOUT_S) as resp:
        return json.loads(resp.read())


def _pris_tabel():
    """Tabellen bor i cheap_provider_runtime_adapters, ikke central_cost_surface.

    Målt 8/12-2026: det forkerte modul gav `None` for ALLE 15 målinger, så
    priskolonnen var tom og merprisen kunne ikke afgøres.
    """
    try:
        from core.services.cheap_provider_runtime_adapters import _deepseek_price_table
        return _deepseek_price_table(MODEL)
    except Exception:  # pristabellen er telemetri; en manglende tabel må ikke vælte målingen
        return None


def _cost(u, tabel):
    """Pris ud fra tabellens EGNE noegler: cache_hit, cache_miss, output."""
    if not tabel:
        return None
    return (u["hit"] * float(tabel["cache_hit"])
            + u["miss"] * float(tabel["cache_miss"])
            + u["out"] * float(tabel["output"])) / 1_000_000.0


def _load():
    if OUT.exists():
        try:
            return json.loads(OUT.read_text())
        except ValueError:  # en afbrudt skrivning efterlader ugyldig JSON; start forfra frem for at kaste
            return {}
    return {}


def _save(results):
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(results, indent=2, ensure_ascii=False))
    tmp.replace(OUT)   # atomisk: en afbrudt kørsel efterlader aldrig halv JSON


def _korrekt(svar, forventet):
    return str(forventet) in (svar or "")


_REPO_STATE_KEY = "_repo_state"


def _rens_repo_state(obj):
    """Fjern Jarvis' egen ``_repo_state``-blok fra et vaerktoejssvar.

    Maalt 8/12-2026: blokken baerer ved >=10 mutationskald en ``warning`` med
    teksten «Commit NU. Du blokerer din egen traad.» Den tekst er Jarvis' EGEN
    commit-enforcement (core/tools/simple_tools_enforcement.py), ikke data fra
    vaerktoejet. I benchmarken landede den i modelkonteksten i BEGGE arme — 19
    forekomster over 15 af 20 maalinger — og blev fejlagtigt rapporteret som en
    ekstern prompt-injektion. Et maalevaerktoej maa ikke injicere sin egen
    scaffolding i det den maaler.

    Raasvaret bevares i ``sidste_tool`` og i ``trace``, saa forureningen kan
    dokumenteres og efterproeves i stedet for at forsvinde.
    """
    if isinstance(obj, dict):
        if _REPO_STATE_KEY not in obj:
            return obj
        return {k: _rens_repo_state(v) for k, v in obj.items() if k != _REPO_STATE_KEY}
    if isinstance(obj, list):
        return [_rens_repo_state(v) for v in obj]
    return obj


def _runde_loop(prompt, tools, kald, system=None, max_runder=6):
    """Kør én arm. Returnerer rå måling; kaster ikke — fejl bæres i resultatet."""
    messages = ([{"role": "system", "content": system}] if system else []) + \
               [{"role": "user", "content": prompt}]
    u = {"in": 0, "out": 0, "hit": 0, "miss": 0}
    per_runde, runder, tk = [], 0, 0
    started = time.monotonic()
    svar, fejl, deadline_ramt = "", None, False
    sidste_tool = ""
    forurenede_svar, trace = 0, []
    for _ in range(max_runder):
        rest = DEADLINE_S - (time.monotonic() - started)
        if rest <= 1.0:
            deadline_ramt = True
            fejl = f"deadline {DEADLINE_S:.0f}s ramt efter {runder} runder"
            break
        runder += 1
        try:
            data = http(messages, tools, timeout=min(HTTP_TIMEOUT_S, rest))
        except Exception as exc:  # kaldet ramte fristen eller nettet; maalingen gemmes stadig
            if time.monotonic() - started >= DEADLINE_S - 1.0:
                deadline_ramt = True
                fejl = f"deadline {DEADLINE_S:.0f}s ramt i modelkald efter {runder} runder"
            else:
                fejl = f"{type(exc).__name__}: {exc}"
            break
        usage = data.get("usage") or {}
        r = {"in": int(usage.get("prompt_tokens") or 0),
             "out": int(usage.get("completion_tokens") or 0),
             "hit": int(usage.get("prompt_cache_hit_tokens") or 0),
             "miss": int(usage.get("prompt_cache_miss_tokens") or 0)}
        per_runde.append(r)
        for k in u:
            u[k] += r[k]
        msg = (data.get("choices") or [{}])[0].get("message") or {}
        calls = msg.get("tool_calls") or []
        messages.append({"role": "assistant", "content": msg.get("content") or "",
                         "tool_calls": calls})
        if not calls:
            svar = msg.get("content") or ""
            break
        for call in calls:
            if time.monotonic() - started >= DEADLINE_S - 1.0:
                deadline_ramt = True
                fejl = f"deadline {DEADLINE_S:.0f}s ramt i vaerktoejskald efter {runder} runder"
                break
            tk += 1
            try:
                args = json.loads(call["function"].get("arguments") or "{}")
            except ValueError:  # modellen kan sende ugyldig JSON; det er et svar, ikke en krasch
                args = {}
            try:
                out = kald(call["function"]["name"], args)
            except Exception as exc:  # et værktøj der kaster må ikke stoppe målingen
                out = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
            raa = json.dumps(out, ensure_ascii=False)
            sidste_tool = raa[:6000]
            renset = _rens_repo_state(out)
            if renset is not out:
                forurenede_svar += 1
            # Fuld execution-trace: baade det modellen SAA og det raa svar, saa en
            # aarsag kan isoleres bagefter i stedet for at blive gaettet.
            trace.append({"runde": runder, "tool": call["function"]["name"],
                          "raa": raa[:20000],
                          "kontekst": json.dumps(renset, ensure_ascii=False)[:20000]})
            messages.append({"role": "tool", "tool_call_id": call["id"],
                             "content": json.dumps(renset, ensure_ascii=False)[:6000]})
        if deadline_ramt:
            break
        # Fristen skal ogsaa tjekkes EFTER runden, ikke kun i toppen af den.
        # Maalt 8/12-2026: loopet sluttede paa max_runder, saa en koersel paa
        # 156,8 s slap gennem en frist paa 150 s med deadline_ramt=False.
        if time.monotonic() - started >= DEADLINE_S:
            deadline_ramt = True
            fejl = f"deadline {DEADLINE_S:.0f}s overskredet efter {runder} runder"
            break
    return {"runder": runder, "vaerktoejskald": tk, **u,
            "sidste_tool": sidste_tool,
            "sek": round(time.monotonic() - started, 1),
            "per_runde": per_runde, "svar": (svar or "")[:120].replace("\n", " "),
            "deadline_ramt": deadline_ramt, "fejl": fejl,
            "forurenede_svar": forurenede_svar, "trace": trace}


def maal(navn, prompt, forventet, arm, koersel, tools, toolbox_tekst):
    from core.tools.simple_tools import execute_tool
    from core.services.ptc_run_code import _exec_run_code

    if arm == "A":
        def kald(name, args):
            return execute_tool(name, args)
        system = None
    else:
        from core.eventbus.context import with_actor_context
        from core.services import execution_budget as eb
        from core.services.run_autonomy_context import set_round_key, set_run_identity
        run_id = f"bench-{int(time.time()*1000) % 10_000_000}"
        round_key = run_id + ":round:0"
        try:
            eb.aabn_runde(run_id, round_key, bestilt=64)
        except Exception:  # runden findes allerede (RundeFindes); det er den ønskede tilstand
            pass
        set_run_identity(run_id, "bench")
        set_round_key(round_key)
        tæller = {"n": 0}
        def kald(name, args):
            tæller["n"] += 1
            # Runtime stempler dette felt; benchmarken gør det samme, fordi
            # `_exec_run_code` afviser uden et autoritativt overordnet kald-id.
            args = dict(args or {})
            args["_runtime_tool_use_id"] = f"call-bench-{tæller['n']}"
            return _exec_run_code(args)
        system = ("Du har ét værktøj: run_code. Skriv et lille TypeScript-program der "
                  "kalder værktøjerne som tools.<navn>({...}) og sender KUN svaret til "
                  "inspect(). Brug await og Promise.all for uafhængige kald.\n\n" + toolbox_tekst)

    started = time.monotonic()
    try:
        if arm == "B":
            from core.eventbus.context import with_actor_context
            with with_actor_context({"principal_id": "bench", "state": "authenticated"}):
                res = _runde_loop(prompt, tools, kald, system=system)
        else:
            res = _runde_loop(prompt, tools, kald, system=system)
    except Exception as exc:  # hele målingen fejlede; delresultatet skrives stadig
        res = {"runder": 0, "vaerktoejskald": 0, "in": 0, "out": 0, "hit": 0, "miss": 0,
               "sek": round(time.monotonic() - started, 1), "per_runde": [], "svar": "",
               "deadline_ramt": False, "fejl": f"{type(exc).__name__}: {exc}",
               "traceback": traceback.format_exc()[-800:]}
    res.update({"opgave": navn, "arm": arm, "koersel": koersel, "forventet": forventet,
                "korrekt": _korrekt(res.get("svar"), forventet),
                "pris_usd": _cost(res, _pris_tabel())})
    if res["pris_usd"] is not None:
        res["pris_usd"] = round(res["pris_usd"], 8)
    return res


def main():
    from core.tools.simple_tools import get_tool_definitions
    from core.services.prompt_sections.ptc_toolbox import ptc_toolbox_section

    defs = {d["function"]["name"]: d for d in get_tool_definitions()}
    read_def, run_def = defs["read_file"], defs["run_code"]
    toolbox = ptc_toolbox_section("", None)
    print(f"toolbox: {len(toolbox)} tegn | pris-tabel: {bool(_pris_tabel())}", flush=True)

    results = _load()
    for navn, prompt, forventet in TASKS:
        for arm in ("A", "B"):
            for koersel in (1, 2):
                key = f"{navn}|{arm}|{koersel}"
                if key in results and not results[key].get("fejl"):
                    print(f"springer over (findes): {key}", flush=True)
                    continue
                tools = [read_def, run_def] if (arm == "A" and navn.startswith("5")) else \
                        ([run_def] if arm == "B" else [read_def])
                print(f"kører {key} …", flush=True)
                results[key] = maal(navn, prompt, forventet, arm, koersel, tools, toolbox)
                _save(results)
                r = results[key]
                print(f"   {key}: runder={r['runder']} tool={r['vaerktoejskald']} "
                      f"in={r['in']} out={r['out']} hit={r['hit']} miss={r['miss']} "
                      f"{r['sek']}s korrekt={r['korrekt']} pris={r['pris_usd']}"
                      f"{' FEJL=' + str(r['fejl']) if r['fejl'] else ''}", flush=True)
    _opsummer_alt(results)
    print("FÆRDIG", flush=True)


def _opsummer_alt(results):
    """Genberegn pris for ALLE raekker (ogsaa dem uden) og skriv tabellen."""
    tabel = _pris_tabel()
    for r in results.values():
        if r.get("in") is not None:
            pris = _cost(r, tabel)
            r["pris_usd"] = round(pris, 8) if pris is not None else None
    _save(results)
    print(f"\n{'opgave':24} {'arm':3} {'k':2} {'rund':4} {'tool':4} "
          f"{'in':>7} {'out':>5} {'hit':>7} {'miss':>6} {'sek':>5} {'ok':4} {'pris_usd':>10}",
          flush=True)
    totalt = {"A": 0.0, "B": 0.0}
    for key in sorted(results):
        r = results[key]
        p = r.get("pris_usd")
        if p:
            totalt[r["arm"]] += p
        print(f"{r['opgave']:24} {r['arm']:3} {r['koersel']:<2} {r['runder']:<4} "
              f"{r['vaerktoejskald']:<4} {r['in']:>7} {r['out']:>5} {r['hit']:>7} "
              f"{r['miss']:>6} {r['sek']:>5} {str(r['korrekt']):5} "
              f"{(f'{p:.6f}' if p is not None else 'None'):>10}"
              f"{'  FEJL=' + str(r['fejl'])[:60] if r.get('fejl') else ''}", flush=True)
    print(f"\nSUM arm A = ${totalt['A']:.6f} | arm B = ${totalt['B']:.6f}", flush=True)
    for arm in ("A", "B"):
        rows = [r for r in results.values() if r["arm"] == arm]
        ok = sum(1 for r in rows if r["korrekt"])
        print(f"arm {arm}: {len(rows)} maalinger, korrekt {ok}/{len(rows)}, "
              f"gennemsnit in={sum(r['in'] for r in rows)//max(len(rows),1)} "
              f"out={sum(r['out'] for r in rows)//max(len(rows),1)} "
              f"tool={sum(r['vaerktoejskald'] for r in rows)/max(len(rows),1):.1f}",
              flush=True)


if __name__ == "__main__":
    main()
