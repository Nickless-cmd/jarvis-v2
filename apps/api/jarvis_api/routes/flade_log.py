"""Klientlog ved renderbeslutningen — fire målepunkter, ingen guard.

## Hvorfor den findes (25/10-2026)

`MarkdownRenderer.tsx` falder lydløst tilbage til `ChatCodeBlock` når en
`jarvis-ui`-blok ikke kan blive en flade. Intet blev logget, og derfor kunne
fire diagnoser i træk pege forkert: fejlen var usynlig præcis dér hvor
beslutningen blev truffet.

Ruten bærer et ØJEBLIKSBILLEDE. Den retter intet, blokerer intet og afviser
intet — den skriver hvad browseren så, så spørgsmålet kan besvares med data i
stedet for gæt.

## Hvorfor ikke `POST /internal-errors/report`

Målt 25/10-2026: den rute er `loopback-only` og afviser enhver request med
`x-forwarded-for` eller `forwarded` (403). Desk'en taler med `api.srvlab.dk`
gennem Caddy, så den kan pr. konstruktion ikke bruge den. At lempe dens
loopback-krav ville svække en sikkerhedsgrænse for at løse et
observabilitets-behov; derfor en smal rute med samme auth som resten.

## Fire målepunkter

`foer` og `efter` er teksten før og efter `stabilizeStreamingMarkdown`.
`blok` er den konkrete markdown-blok ReactMarkdown modtog. `className`, `lang`
og `kode` er hvad `pre`-grenen så. `udfald` er én af:

  - `native`       — blokken blev en flade
  - `native-delvis` — en flade tegnet af en HALV blok under streaming (afvist af
                     serveren indtil DIL lag 4: klienten sendte den allerede)
  - `settle-afvigelse` — S3: efterkontrol af det tegnede resultat fandt en afvigelse
  - `parse-null`   — `lang` var rigtig, men `parseNativeRichSpec` gav null
  - `wrong-lang`   — teksten nævner jarvis-ui, men `lang` blev ikke `jarvis-ui`
  - `no-pre-node`  — blokken blev aldrig et `<pre>`, så `pre`-grenen så den aldrig

`no-pre-node` er den vigtigste: en log inde i `pre`-grenen ser ikke en fejl der
betyder at grenen aldrig blev kørt.
"""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from core.runtime.config import STATE_DIR

logger = logging.getLogger(__name__)

router = APIRouter()

#: Filen er append-only JSONL. Den ligger i `state/` og er registreret i
#: `docs/persistens/register.json` — husets regel: et varigt format skal stå
#: i registret, ellers ved den næste ikke hvad filen er.
_LOG_PATH = STATE_DIR / "flade_log.jsonl"

#: Et loft pr. dag, ikke pr. request. Streaming kan kalde loggen mange gange i
#: sekundet, og en log der vokser uden grænse bliver selv et problem.
_MAKS_PR_DAG = 2000


class FladeSnapshot(BaseModel):
    """Ét øjebliksbillede af en renderbeslutning."""

    udfald: Literal[
        "native", "native-delvis", "settle-afvigelse", "parse-null", "wrong-lang", "no-pre-node"
    ]
    run_id: str = Field(default="", max_length=200)
    besked_id: str = Field(default="", max_length=200)
    blok: str = Field(default="", max_length=8000)
    foer: str = Field(default="", max_length=2000)
    efter: str = Field(default="", max_length=2000)
    className: str = Field(default="", max_length=300)
    lang: str = Field(default="", max_length=100)
    kode: str = Field(default="", max_length=4000)
    build: str = Field(default="", max_length=100)


#: Dagens tælling holdes i hukommelsen. Målt 2/12-2026: filen var 10,7 MB /
#: 7334 linjer, og den gamle tælling læste HELE filen for hver request — inde i
#: en async-handler, hvor den blokerer event-loopet. Ved hver renderbeslutning.
#: Tællingen nulstilles når datoen skifter; den er kun et loft, ikke en facit.
_dag_cache: tuple[str, int] | None = None

#: Filen er append-only og vokser med ~1,4 KB pr. linje. Uden et loft ville den
#: før eller siden være større end den disk den ligger på. Roteres ved første
#: skrivning i en ny dag, så dagens linjer aldrig deles over to filer.
_MAKS_FIL_BYTES = 8 * 1024 * 1024


def _tael_i_dag_fra_halen(dato: str, loft: int) -> int:
    """Tæl dagens linjer bagfra — filen er kronologisk, så de ligger i halen.

    Stopper ved første linje fra en tidligere dag. Læser derfor kun det sidste
    stykke af filen, uanset hvor stor den er blevet.
    """
    if not _LOG_PATH.exists():
        return 0
    dato_b = dato.encode()
    blok = 64 * 1024
    antal = 0
    try:
        with _LOG_PATH.open("rb") as fh:
            fh.seek(0, 2)
            pos = fh.tell()
            rest = b""
            while pos > 0 and antal < loft:
                laes = min(blok, pos)
                pos -= laes
                fh.seek(pos)
                dele = (fh.read(laes) + rest).split(b"\n")
                rest = dele.pop(0) if pos > 0 else b""
                for linje in reversed(dele):
                    if not linje.strip():
                        continue
                    if dato_b in linje[:40]:
                        antal += 1
                        if antal >= loft:
                            break
                    else:
                        return antal
    except Exception:
        # fail-open: et loft der ikke kan måles må ikke blokere en log-linje
        return antal
    return antal


def _antal_i_dag() -> int:
    """Antal linjer skrevet i dag — talt én gang pr. dag, ikke pr. request."""
    global _dag_cache
    i_dag = datetime.now(UTC).date().isoformat()
    if _dag_cache is not None and _dag_cache[0] == i_dag:
        return _dag_cache[1]
    antal = _tael_i_dag_fra_halen(i_dag, _MAKS_PR_DAG)
    _dag_cache = (i_dag, antal)
    return antal


def _noter_skrivning() -> None:
    """Hold dagens tælling ajour uden at læse filen igen."""
    global _dag_cache
    i_dag = datetime.now(UTC).date().isoformat()
    if _dag_cache is not None and _dag_cache[0] == i_dag:
        _dag_cache = (i_dag, _dag_cache[1] + 1)


def _rotér_hvis_stor() -> None:
    """Rotér en fyldt fil væk — men kun hvis dens sidste linje er fra i går.

    Uden den kontrol ville en rotation midt på dagen flytte dagens linjer og
    gøre dagens tælling forkert. Filen er kronologisk, så den sidste linje
    afgør hvilken dag filen hører til.
    """
    try:
        if not _LOG_PATH.exists() or _LOG_PATH.stat().st_size <= _MAKS_FIL_BYTES:
            return
        i_dag = datetime.now(UTC).date().isoformat()
        with _LOG_PATH.open("rb") as fh:
            fh.seek(max(0, _LOG_PATH.stat().st_size - 4096))
            hale = fh.read()
        sidste = hale.rstrip().split(b"\n")[-1]
        if i_dag.encode() in sidste[:40]:
            return
        _LOG_PATH.replace(_LOG_PATH.with_suffix(".jsonl.1"))
    except Exception:
        logger.debug("flade-log: kunne ikke rotere", exc_info=True)


@router.post("/flade-log")
async def flade_log(snapshot: FladeSnapshot) -> JSONResponse:
    """Modtag ét snapshot og skriv det. Svarer altid 202.

    Fail-open med vilje: en observabilitets-rute der kan fejle for brugeren
    ville gøre den til et nyt problem i stedet for et svar på det gamle.
    """
    if _antal_i_dag() >= _MAKS_PR_DAG:
        return JSONResponse({"status": "accepted", "skrevet": False,
                             "grund": "dagligt loft nået"}, status_code=202)

    _rotér_hvis_stor()

    post: dict[str, Any] = {
        "tid": datetime.now(UTC).isoformat(),
        **snapshot.model_dump(),
    }
    try:
        _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with _LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(post, ensure_ascii=False) + "\n")
        _noter_skrivning()
    except Exception:
        # fail-open: en manglende log-linje må aldrig koste klienten noget
        logger.debug("flade-log: kunne ikke skrive", exc_info=True)
        return JSONResponse({"status": "accepted", "skrevet": False}, status_code=202)

    return JSONResponse({"status": "accepted", "skrevet": True}, status_code=202)
