"""Observatør: hvor ofte en besked bærer nær-identisk gentaget tekst.

## Hvorfor den findes (målt 2/12-2026)

Besked 333021 havde 19 tekstblokke over 40 værktøjsrunder. Tre af dem var det
samme afsluttende svar: 2.402, 2.359 og 2.428 tegn, med parvis lighed
0,978–0,991. Brugeren så svaret tre gange.

Den første udgave af denne vagt talt ``final_answer``-blokke. Den fangede
intet — og målingen viste hvorfor: beskeden har **ét** ``final_answer``. De to
første kopier er ``commentary``. Fasen er derfor ikke signaturen; gentaget
tekst er. Det er den samme fejlform som en mekanisme hvis indgangsbetingelse
den faktiske sag ikke kan opfylde, og den blev fanget ved at køre vagten mod
den virkelige besked før den blev meldt færdig.

## Hvorfor teksten bliver stående

``WorkContentProjection._append`` åbner en ny tekstblok når ``text_index`` ikke
peger på en blok med samme fase, og ``announce_tool()`` nulstiller den pegepind
før hvert værktøjskald. Det er tilsigtet — to fortællinger omkring et kald skal
ikke smelte sammen. Men det betyder også at hver gentaget syntese bliver
stående, fordi der ingen regel er der fjerner den forrige.

``_promote_earlier_answer_block`` og ``_promote_last_text_block_to_answer`` i
``visible_runs_sse_v2`` VÆLGER hvilken blok der er svaret; de sletter intet, og
kommentaren i koden siger det eksplicit: «den skjuler aldrig tekst». Det er et
forsvar mod at klippe et svar væk, og det skal blive stående.

## Hvad denne gør — og ikke gør

Den MÅLER. Den rører ikke blokkene, den ændrer ikke ``phase``, og den kan ikke
fjerne tekst. Når to tekstblokke over tærsklen ligner hinanden, skrives én
linje pr. besked med run, runder, faser og længder, så andelen kan ses uden at
nogen scroller gennem dubletterne først.

**Dækningen er målt, ikke antaget.** Den fanger næsten-identiske kopier. Den
fanger IKKE en omskrivning af det samme svar: i besked 333021 havde blok 84 og
126 præcis lighed 0,985 (fanges), mens blok 127 — den faktiske ``final_answer``
— havde 0,412 mod begge. Det er en ny formulering af samme indhold, ikke en
kopi, og at fange den kræver semantisk lighed frem for streng-lighed.

Bemærk også at ``quick_ratio`` gav 0,979 for det par der har præcis 0,412.
Den er en multiset-overlapning uden ordenssans og må derfor kun være filter,
aldrig dom — tærsklen afgøres af ``ratio``.

Rettelsen hører i prompten (``code_mode`` punkt 16: skriv svaret én gang) —
ikke her. En tæller der kollapsede teksten ville gøre den samme fejl som den
«skjul aldrig tekst»-kontrakt er bygget til at forhindre.

## Format

JSONL i ``state/visible_svar_dublet_log.jsonl``, samme form som
``flade_server_log.jsonl``. Loft pr. dag, rotation kun når filens sidste linje er
fra en tidligere dag, og alle fejl er fail-open: en observatør der fejler må
aldrig røre svaret.
"""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.runtime.config import STATE_DIR

logger = logging.getLogger(__name__)

_LOG_PATH: Path = STATE_DIR / "visible_svar_dublet_log.jsonl"

#: Et loft pr. dag, så filen ikke selv bliver et problem.
_MAKS_PR_DAG = 500

#: Roteres væk når filen er større end dette OG dens sidste linje er fra i går.
_MAKS_FIL_BYTES = 4 * 1024 * 1024

#: Under denne længde er en gentagelse almindelig tale («Nu kører jeg testene»),
#: ikke et gentaget svar. Målt: de tre kopier i 333021 var 2.359–2.428 tegn.
_MIN_TEKST = 300

#: To blokke over tærsklen der ligner hinanden mere end dette er samme svar.
#: Målt 0,978–0,991 for den virkelige sag — 0,90 giver luft uden at ramme
#: almindelige gentagelser af korte vendinger.
_LIGHED = 0.90

_dag_cache: tuple[str, int] | None = None

#: Signaturen for den seneste notering. Projiceringen kan kalde os flere gange
#: for samme blokstak, og én besked skal give én linje — ikke én pr. kald.
_sidste_signatur: tuple[str, int, str] | None = None


def _i_dag() -> str:
    return datetime.now(UTC).date().isoformat()


def _tael_i_dag() -> int:
    global _dag_cache
    d = _i_dag()
    if _dag_cache is not None and _dag_cache[0] == d:
        return _dag_cache[1]
    antal = 0
    try:
        if _LOG_PATH.exists():
            d_b = d.encode()
            with _LOG_PATH.open("rb") as fh:
                fh.seek(0, 2)
                pos = fh.tell()
                rest = b""
                faerdig = False
                while pos > 0 and not faerdig and antal < _MAKS_PR_DAG:
                    laes = min(64 * 1024, pos)
                    pos -= laes
                    fh.seek(pos)
                    dele = (fh.read(laes) + rest).split(b"\n")
                    rest = dele.pop(0) if pos > 0 else b""
                    for linje in reversed(dele):
                        if not linje.strip():
                            continue
                        if d_b in linje[:40]:
                            antal += 1
                        else:
                            faerdig = True
                            break
    except Exception:
        # fail-open: et loft der ikke kan måles må ikke blokere en linje
        return antal
    _dag_cache = (d, antal)
    return antal


def _rotér_hvis_stor() -> None:
    global _dag_cache
    try:
        if not _LOG_PATH.exists() or _LOG_PATH.stat().st_size <= _MAKS_FIL_BYTES:
            return
        d_b = _i_dag().encode()
        with _LOG_PATH.open("rb") as fh:
            fh.seek(max(0, _LOG_PATH.stat().st_size - 4096))
            sidste = fh.read().rstrip().split(b"\n")[-1]
        if d_b in sidste[:40]:
            return
        _LOG_PATH.replace(_LOG_PATH.with_suffix(".jsonl.1"))
        _dag_cache = None
    except Exception:
        logger.debug("svar-dublet: kunne ikke rotere", exc_info=True)


def run_id_fra(round_key: str | None) -> str:
    """Udled run-id fra en round_key som ``visible-<run>:round:<n>``.

    `WorkContentProjection` kender ikke run-id'et selv — kun den runde den står
    i. Rundens nøgle bærer run-id'et som præfiks, så det kan læses derfra uden
    at projiceringen skal have en ny parameter.
    """
    tekst = str(round_key or "")
    hoved, _, _ = tekst.partition(":round:")
    return hoved or tekst


def find_gentagne(blokke: list[dict]) -> list[int]:
    """Indekser for de tekstblokke der indgår i en nær-identisk gentagelse.

    Ren funktion uden sideeffekter, så den kan måles mod en hvilken som helst
    persisteret besked. ``quick_ratio`` er en billig over-estimering og bruges
    som filter før den præcise ``ratio``.
    """
    from difflib import SequenceMatcher

    kandidater = [
        (i, str(b.get('text') or ''))
        for i, b in enumerate(blokke)
        if b.get('type') == 'text' and len(str(b.get('text') or '')) >= _MIN_TEKST
    ]
    ramte: set[int] = set()
    for a in range(len(kandidater)):
        for b in range(a + 1, len(kandidater)):
            ia, ta = kandidater[a]
            ib, tb = kandidater[b]
            matcher = SequenceMatcher(None, ta, tb)
            if matcher.quick_ratio() < _LIGHED:
                continue
            if matcher.ratio() >= _LIGHED:
                ramte.update((ia, ib))
    return sorted(ramte)


def noter(*, round_key: str | None, blokke: list[dict]) -> None:
    """Skriv én linje når beskeden bærer nær-identisk gentaget tekst.

    Fail-open: en observatør der fejler må ikke røre svaret. Signaturen
    deduplikerer gentagne kald for den samme besked.
    """
    global _dag_cache, _sidste_signatur
    try:
        ramte = find_gentagne(blokke)
        if len(ramte) < 2:
            return
        run_id = run_id_fra(round_key or str(blokke[ramte[-1]].get('round_key') or ''))
        # Én linje pr. besked: signaturen er run-id'et, så en tredje gentagelse
        # i samme tur ikke tælles som en ny hændelse. Er run-id ukendt, falder
        # vi tilbage til indekssættet — ellers ville tom run-id deduplikerere alt.
        signatur = (run_id, 0, "") if run_id else ("", len(ramte), ','.join(map(str, ramte)))
        if _sidste_signatur == signatur:
            return
        _sidste_signatur = signatur
        if _tael_i_dag() >= _MAKS_PR_DAG:
            return
        _rotér_hvis_stor()
        post: dict[str, Any] = {
            "tid": datetime.now(UTC).isoformat(),
            "run_id": run_id[:200],
            "antal": len(ramte),
            "runder": [str(blokke[i].get('round_key') or '')[-40:] for i in ramte],
            "faser": [str(blokke[i].get('phase') or '') for i in ramte],
            "laengder": [len(str(blokke[i].get('text') or '')) for i in ramte],
        }
        _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with _LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(post, ensure_ascii=False) + "\n")
        d = _i_dag()
        if _dag_cache is not None and _dag_cache[0] == d:
            _dag_cache = (d, _dag_cache[1] + 1)
        logger.warning(
            "svar-dublet: %d tekstblokke gentager næsten samme svar i én besked "
            "(run=%s, faser=%s) — svaret blev skrevet mere end én gang",
            len(ramte), run_id, post["faser"],
        )
    except Exception:
        logger.debug("svar-dublet: kunne ikke skrive", exc_info=True)


def taelling(dage: int = 7) -> dict[str, Any]:
    """Aggregér de seneste ``dage``: berørte beskeder pr. dag og fordelingen."""
    pr_dag: dict[str, int] = {}
    fordeling: dict[str, int] = {}
    i_alt = 0
    if not _LOG_PATH.exists():
        return {"dage": dage, "i_alt": 0, "pr_dag": {}, "fordeling": {}}
    try:
        with _LOG_PATH.open("r", encoding="utf-8", errors="replace") as fh:
            for linje in fh:
                linje = linje.strip()
                if not linje:
                    continue
                try:
                    post = json.loads(linje)
                except Exception:  # én korrupt linje må ikke dræbe optællingen
                    continue
                i_alt += 1
                dag = str(post.get("tid", ""))[:10] or "ukendt"
                pr_dag[dag] = pr_dag.get(dag, 0) + 1
                n = str(int(post.get("antal") or 0))
                fordeling[n] = fordeling.get(n, 0) + 1
    except Exception:
        logger.debug("svar-dublet: kunne ikke læse", exc_info=True)

    valgte = sorted(pr_dag)[-max(1, int(dage or 7)):]
    return {
        "dage": dage,
        "i_alt": i_alt,
        "pr_dag": {d: pr_dag[d] for d in valgte},
        "fordeling": dict(sorted(fordeling.items())),
    }


__all__ = ["noter", "taelling", "find_gentagne", "run_id_fra"]
