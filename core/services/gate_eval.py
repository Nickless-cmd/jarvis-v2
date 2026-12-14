"""Gate-eval & paritets-harness (unified-gate Task 0.2).

To formål:
1. **Paritet** (B-H): bevis at en NY cluster-gate giver SAMME beslutning som de gamle
   gates på et fixtursæt, FØR de gamle fjernes. `parity(turns, old_fn, new_fn)`.
2. **Måling** (TruthGate): kør en gate over mærkede turns og mål ramt/forbi mod
   ground-truth. `score(turns, gate_fn, key="confab")`.

En "turn" er en dict med mindst `ctx` (det gates får) + valgfri forventninger
(`expect_decision`, ground-truth-labels). Holdes bevidst simpelt og afhængigheds-frit.

## Fejl er ikke en beslutning

En gate der kaster, traf INGEN beslutning. `replay()` isolerer fejlen som en SKIP
med `reason="error:<type>"` — men SKIP er også en ægte beslutning ("gaten kørte
ikke"). Derfor bærer replay-laget et eksplicit fejl-flag pr. turn, og både
`parity()` og `score()` læser det:

* To gates der BEGGE kaster er ikke enige — de er begge uden svar.
* En fejl er aldrig et hit, uanset hvilket label turnen har.

MÅLT 28/11-2026: før rettelsen gav `parity(braek, braek)` → `parity: True`, og
`score` med label `skip` gav `hit: 1, accuracy: 1.0`. Målingen var grøn på et
input ingen af gaterne kunne behandle.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from core.services.gate_kernel import Decision, Verdict, _normalize, _Gate, GateClass


def _as_verdict(name: str, raw: Any) -> Verdict:
    """Normalisér en gate-returværdi til Verdict (genbruger kernens parser)."""
    return _normalize(_Gate(name, "", lambda c: raw, GateClass.COGNITIVE, 1000, ""), raw)


def _replay_marked(turns: list[dict], gate_fn: Callable[[dict], Any], *,
                   name: str = "gate") -> tuple[list[Verdict], list[bool]]:
    """Kør gate_fn over hver turns `ctx`. Returnér verdicts + ét fejl-flag pr. turn.

    Flaget er den eneste pålidelige forskel mellem "gaten kastede" og "gaten
    svarede SKIP": begge ender som `Decision.SKIP`, og kun flaget ved det.
    """
    out: list[Verdict] = []
    errored: list[bool] = []
    for t in turns:
        ctx = t.get("ctx", t)
        try:
            out.append(_as_verdict(name, gate_fn(ctx)))
            errored.append(False)
        except Exception as e:
            out.append(Verdict(name, Decision.SKIP, f"error:{type(e).__name__}"))
            errored.append(True)
    return out, errored


def replay(turns: list[dict], gate_fn: Callable[[dict], Any], *, name: str = "gate") -> list[Verdict]:
    """Kør gate_fn over hver turns `ctx` og returnér normaliserede verdicts."""
    return _replay_marked(turns, gate_fn, name=name)[0]


def parity(turns: list[dict], old_fn: Callable[[dict], Any],
           new_fn: Callable[[dict], Any]) -> dict[str, Any]:
    """Sammenlign to gate-implementeringer pr. turn. Grøn paritet = nul mismatches
    OG nul fejl — en gate uden svar kan ikke være enig med noget."""
    old, old_err = _replay_marked(turns, old_fn, name="old")
    new, new_err = _replay_marked(turns, new_fn, name="new")
    mismatches = []
    errors = []
    for i, (o, n) in enumerate(zip(old, new)):
        if old_err[i] or new_err[i]:
            errors.append({"index": i,
                           "old": "error" if old_err[i] else o.decision.value,
                           "new": "error" if new_err[i] else n.decision.value,
                           "ctx": turns[i].get("ctx", turns[i])})
            continue
        if o.decision is not n.decision:
            mismatches.append({"index": i, "old": o.decision.value, "new": n.decision.value,
                               "ctx": turns[i].get("ctx", turns[i])})
    return {"total": len(turns), "matches": len(turns) - len(mismatches) - len(errors),
            "mismatches": mismatches, "errors": errors,
            "parity": not mismatches and not errors}


def score(turns: list[dict], gate_fn: Callable[[dict], Any], *,
          label_key: str = "expect_decision") -> dict[str, Any]:
    """Mål en gates beslutning mod ground-truth-labels pr. turn.

    En turn hvor gaten kastede tælles som forbi — ikke som ramt. At udelade den
    ville puste accuracy op ved at fjerne præcis de turns gaten ikke kunne klare.
    """
    verdicts, errored = _replay_marked(turns, gate_fn)
    hit = miss = labeled = 0
    confusion: list[dict] = []
    errors: list[dict] = []
    for i, (v, t) in enumerate(zip(verdicts, turns)):
        want = t.get(label_key)
        if want is None:
            continue
        labeled += 1
        if errored[i]:
            miss += 1
            errors.append({"index": i, "want": str(want), "reason": v.reason,
                           "ctx": t.get("ctx", t)})
            continue
        if v.decision.value == str(want):
            hit += 1
        else:
            miss += 1
            confusion.append({"want": str(want), "got": v.decision.value,
                              "ctx": t.get("ctx", t)})
    rate = (hit / labeled) if labeled else 0.0
    return {"labeled": labeled, "hit": hit, "miss": miss,
            "accuracy": round(rate, 3), "confusion": confusion, "errors": errors}


def load_fixtures(path: str | Path) -> list[dict]:
    """Læs et jsonl-fixturset (én turn pr. linje). Tomme/kommenterede linjer ignoreres."""
    rows: list[dict] = []
    p = Path(path)
    if not p.exists():
        return rows
    for line in p.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        try:
            rows.append(json.loads(s))
        except Exception:
            continue
    return rows
