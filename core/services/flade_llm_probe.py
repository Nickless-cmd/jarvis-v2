"""Live LLM-probe for acceptscenarie 82 (adoption negative controls).

``flade_negativ_kontrol`` maaler den deterministiske beslutningsport paa
(opgave, antal, akser). Her faar en LIVE LLM KUN brugerens fritekst
(``Prompt.tekst``) — aldrig opgave/antal/akser/mærket — og skal selv
klassificere. To maal mod HOLDOUT-mærkerne:

* **direkte**: modellens eget ja/nej «bør der en flade til?» (``vil_flade``).
* **pipeline**: modellens udtrukne (opgave, antal, akser, allerede_vist) sendt
  gennem produktionens ``produktions_valg`` (samme port som ``vaelg_flade``).

Rapporten har positiv vej (recall paa forventer_flade) og negativ vej
(unødvendige visuelle pr. negativ kontrol). Ingen adoptionstal.

Kørsel (Ollama, gratis lokal):
    python -m core.services.flade_llm_probe --model qwen3:4b-instruct-2507-q4_K_M
Cloud i batches (betalt lane; få kald):
    python -m core.services.flade_llm_probe --model deepseek-v4.1-flash:cloud --batch 22
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import re
import urllib.request
from typing import Any, Callable

from core.services.flade_negativ_kontrol import HOLDOUT, Prompt, produktions_valg

OLLAMA = "http://127.0.0.1:11434"
OPGAVER = (
    "none", "compare", "choose", "sequence", "scan_numbers", "numbers", "flow",
    "facts", "locate", "warn", "table", "chart", "tree", "diff", "progress",
    "quote", "code", "adjust", "interactive", "control", "form",
)

SYSTEM = (
    "Du klassificerer en brugers besked for et chat-UI. Svar KUN med JSON. "
    "For hver besked: {\"id\":..., \"vil_flade\": true|false, \"opgave\": en af "
    + ", ".join(OPGAVER)
    + ", \"antal\": heltal (antal elementer/datapunkter/muligheder beskeden "
    "naevner eller kraever, 0 hvis ingen), \"akser\": heltal (antal kriterier "
    "der sammenlignes paa, 0 hvis ingen), \"allerede_vist\": true|false}. "
    "vil_flade=true kun hvis et visuelt/interaktivt element (tabel, graf, "
    "tidslinje, valg, skyder, formular osv.) goer svaret tydeligt bedre end "
    "almindelig tekst; ved smalltalk, faktaspoergsmaal, enkelt datapunkt eller "
    "trivielle svar er det false. opgave=none naar prosa er nok."
)


def _post(model: str, user: str, base: str = OLLAMA) -> str:
    body = json.dumps({
        "model": model, "stream": False, "think": False, "format": "json",
        "options": {"temperature": 0, "seed": 7, "num_predict": 4096},
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": user}],
    }).encode()
    req = urllib.request.Request(base + "/api/chat", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)["message"]["content"]


def _parse(txt: str) -> list[dict[str, Any]]:
    try:
        d = json.loads(txt)
    except Exception:
        m = re.search(r"[\[{].*[\]}]", txt, re.S)
        d = json.loads(m.group(0)) if m else []
    if isinstance(d, dict):
        for v in d.values():
            if isinstance(v, list):
                return [x for x in v if isinstance(x, dict)]
        return [d]
    return [x for x in d if isinstance(x, dict)]


def klassificer(model: str, holdout=HOLDOUT, batch: int = 1,
                call: Callable[[str, str], str] = _post) -> tuple[dict[str, dict], int]:
    """Returnerer ({id: svar}, antal_modelkald). Modellen ser kun id + tekst."""
    out: dict[str, dict] = {}
    kald = 0
    for i in range(0, len(holdout), batch):
        chunk = holdout[i:i + batch]
        user = "\n".join(json.dumps({"id": p.id, "besked": p.tekst}, ensure_ascii=False) for p in chunk)
        if batch > 1:
            user = 'Klassificér hver linje; svar {"svar":[...]} med ét objekt pr. id.\n' + user
        kald += 1
        for r in _parse(call(model, user)):
            if str(r.get("id")) in {p.id for p in chunk}:
                out[str(r["id"])] = r
    return out, kald


def _int(v: Any) -> int:
    try:
        return max(0, int(v))
    except (TypeError, ValueError):  # modellens fritekst kan ikke vaere et tal -> 0
        return 0


def maal(svar: dict[str, dict], holdout=HOLDOUT) -> dict[str, Any]:
    """Score direkte + pipeline. Manglende svar tæller som fejl (ikke udeladt)."""
    def pipeline(p: Prompt) -> bool:
        r = svar.get(p.id)
        if not r:
            return False
        opg = str(r.get("opgave", "none")).strip().lower()
        q = dataclasses.replace(p, opgave=opg, antal=_int(r.get("antal")),
                                akser=_int(r.get("akser")))
        # allerede_vist styres af mærket i produktions_valg; modellens eget
        # allerede_vist kan ikke vides fra ren fritekst og bruges ikke.
        return produktions_valg(q)

    def direkte(p: Prompt) -> bool:
        return bool((svar.get(p.id) or {}).get("vil_flade") is True)

    res: dict[str, Any] = {"n": len(holdout), "besvaret": sum(p.id in svar for p in holdout)}
    for navn, f in (("direkte", direkte), ("pipeline", pipeline)):
        neg = [p for p in holdout if not p.forventer_flade]
        pos = [p for p in holdout if p.forventer_flade]
        fp = [p.id for p in neg if f(p)]
        fn = [p.id for p in pos if not f(p)]
        ok = len(holdout) - len(fp) - len(fn)
        res[navn] = {
            "praecision_pct": round(100 * ok / len(holdout), 1),
            "negativ_vej_unoedvendige_pct": round(100 * len(fp) / max(1, len(neg)), 1),
            "positiv_vej_manglende_pct": round(100 * len(fn) / max(1, len(pos)), 1),
            "n_negative": len(neg), "n_positive": len(pos),
            "unoedvendige": fp, "manglende": fn,
        }
    res["adoption_indgaar_i_kvalitet"] = False
    return res


if __name__ == "__main__":  # pragma: no cover
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--batch", type=int, default=1)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    h = HOLDOUT[:a.limit] if a.limit else HOLDOUT
    s, k = klassificer(a.model, h, a.batch)
    r = maal(s, h)
    r.update(model=a.model, modelkald=k)
    print(json.dumps(r, ensure_ascii=False, indent=2))
