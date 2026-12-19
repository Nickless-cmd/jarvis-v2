"""Filer Jarvis har udgivet i en tur — så de kan hæfte sig på svaret.

## Hvorfor den findes

`publish_file` lagde filen i `~/.jarvis-v2/files/` og returnerede en URL. Men
turen bar den aldrig: målt 12/9-2026 over 3.653 beskeder med `content_json`
havde **nul** assistent-beskeder en `image`- eller `file`-blok (mod fire
bruger-beskeder). Klienten renderer efter blokke, så en fil Jarvis lavede
kunne ikke vises i tråden — kun nævnes i prosa, med en adresse man selv skulle
skrive af.

Det er samme hul som tænkningen havde: gemt ét sted, men ikke dér hvor nogen
kigger. Løsningen er den samme og med vilje: `visible_thinking_trace` lægger
sin måling fra sig under turen, og `visible_runs_outcomes` tager den når svaret
persisteres. Denne gør præcis det for filer.

## Hvorfor «læg og tag» og ikke en parsning af værktøjssvaret

Blokkene indeholder allerede `tool_result` med publish_file's JSON, så man
KUNNE læse URL'en ud derfra. Men så ville visningen afhænge af at et svar
bliver ved med at se ud på en bestemt måde — en streng-aftale ingen har skrevet
ned. Her siger værktøjet det selv, én gang, og persisteringen tager imod.

## Grænsen

Kun det turen faktisk udgav. Poster tages ÉN gang (`take`) og ryddes, så en
efterfølgende tur ikke arver en fil fra den forrige. Og der er et loft: en tur
der udgiver hundredvis af filer er en fejl i sig selv, og blok-arrayet skal
ikke vokse ubegrænset fordi den fejl findes.
"""
from __future__ import annotations

import logging
import threading
from typing import Any

logger = logging.getLogger(__name__)

#: Flere filer end dette i én tur er ikke en visning, det er støj.
MAKS_PR_TUR = 12

_laas = threading.Lock()
_pr_run: dict[str, list[dict[str, Any]]] = {}


def _nulstil_for_tests() -> None:
    with _laas:
        _pr_run.clear()


def note(run_id: str, *, filename: str, url: str = "", mime_type: str = "",
         size_bytes: int = 0, attachment_id: str = "",
         tool_use_id: str = "", metadata: dict[str, Any] | None = None) -> None:
    """Registrér at turen udgav en fil eller et billede. Kaster aldrig.

    `run_id` tom → gør ingenting. En post uden tur kan ikke hæftes på noget,
    og at gemme den ville bare lade den ligge til den forkerte tur.

    To slags kilder, to slags referencer:
    - **publiceret fil** (`publish_file`): ligger i `files/`, hentes over
      `/files/{navn}` → `url` bæres.
    - **genereret billede** (`openrouter_image`, `pollinations_image`): ligger
      i `memory/generated/`, hentes over det user-scopede
      `/attachments/image/{id}` → `attachment_id` bæres.

    Referencen SKAL være den rigtige af slagsen: en genereret fil har ingen
    `/files/`-adresse, og et attachment-id kan ikke hentes fra `/files/`.
    Klienten renderer begge som `image`/`file`-blokke — den kender formen fra
    brugerbeskeder — men adressen den henter på er forskellig.
    """
    rid = str(run_id or "").strip()
    navn = str(filename or "").strip()
    aid = str(attachment_id or "").strip()
    if not rid or not navn:
        return
    # En post uden nogen hentbar reference er en blok klienten ikke kan fylde.
    if not aid and not str(url or "").strip():
        return
    try:
        with _laas:
            liste = _pr_run.setdefault(rid, [])
            if len(liste) >= MAKS_PR_TUR:
                return
            # Stabil medieidentitet: samme reference (attachment_id)
            # fra samme værktøjskald noteres kun én gang. Retry/polling i
            # video- og billedværktøjerne må ikke give dublet-blokke i beskeden.
            tid_ny = str(tool_use_id or "")
            for eks in liste:
                if str(eks.get("tool_use_id") or "") != tid_ny:
                    continue
                if aid and eks.get("attachment_id") == aid:
                    return
            liste.append({
                "filename": navn,
                "url": str(url or ""),
                "mime_type": str(mime_type or ""),
                "size_bytes": int(size_bytes or 0),
                "attachment_id": aid,
                # Ankeret. Blokken indsaettes efter den `progress`-blok med
                # samme id, saa billedet staar DÉR hvor det blev lavet — ikke
                # bagerst efter fyrre andre blokke.
                "tool_use_id": str(tool_use_id or ""),
                # Renderer-specifik metadata. Bruges bl.a. af MCP Apps til at
                # bære server/tool/input/result sammen med HTML-referencen.
                # Det ligger i beskedblokken, ikke inde i modelhistorikken.
                "metadata": dict(metadata or {}),
            })
    except Exception:
        logger.warning("published_files: kunne ikke notere %s", navn, exc_info=True)


def take(run_id: str) -> list[dict[str, Any]]:
    """Hent og RYD turens udgivne filer. Tom liste hvis ingen."""
    rid = str(run_id or "").strip()
    if not rid:
        return []
    with _laas:
        return _pr_run.pop(rid, [])


def peek(run_id: str, *, tool_use_id: str = "") -> list[dict[str, Any]]:
    """Se turens poster UDEN at rydde dem. Tom liste hvis ingen.

    `take` popper, fordi den kaldes når svaret persisteres og posten skal
    hæftes på præcis én besked. Den levende stream skal se de samme poster
    MENS turen kører — og må derfor ikke tage dem fra den der gemmer bagefter.

    `tool_use_id` afgrænser til ét værktøjskald, så et billede kan sendes ud i
    samme øjeblik dets eget `tool_result` passerer, i stedet for at turens
    øvrige filer følger med.
    """
    rid = str(run_id or "").strip()
    if not rid:
        return []
    tid = str(tool_use_id or "").strip()
    with _laas:
        poster = list(_pr_run.get(rid) or [])
    if not tid:
        return poster
    return [p for p in poster if str(p.get("tool_use_id") or "") == tid]


def peek_efter_tool_use(tool_use_id: str) -> list[dict[str, Any]]:
    """Turens poster for ÉT værktøjskald — uden at vide hvilket run de ligger i.

    Målt i drift 27/9-2026 med logning i begge ender: noten blev skrevet under
    `run_id='visible-a75f…'` mens den levende stream stod med
    `run_id='visible-8fa4…'`. Samme proces, samme sekund, samme
    `tool_use_id` — men to forskellige run'er. `visible_runs_sse_v2` sætter
    `_state["run_id"]` ÉN gang (`_state["run_id"] or …`) og opdaterer den
    aldrig, så spænder turen over mere end ét visible run, står streamen med
    det første mens værktøjerne kører under et senere.

    `tool_use_id` er derimod det samme i begge ender — det er modellens eget
    kald-id. Derfor slår denne op på DET og ikke på run'et.

    Rydder ikke: `take` popper, og den der persisterer svaret bagefter skal
    stadig kunne finde posterne.
    """
    tid = str(tool_use_id or "").strip()
    if not tid:
        return []
    with _laas:
        alle = [p for poster in _pr_run.values() for p in list(poster)]
    return [p for p in alle if str(p.get("tool_use_id") or "") == tid]


def _bloktype(mime: str) -> str:
    """Hvilken renderer skal klienten bruge?

    `file` er et download-kort. Det er rigtigt for en zip og forkert for en
    video: indtil 28/9-2026 endte enhver genereret video som et kort man kunne
    hente, ikke som noget man kunne se. Video faar sin egen type, saa begge
    klienter kan tegne en afspiller — samme reference-felter som `image`,
    saa der ikke skal findes en ny hente-vej op.
    """
    if mime.startswith("image/"):
        return "image"
    if mime.startswith("video/"):
        return "video"
    return "file"


def as_blocks(poster: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Oversæt til content_json-blokke i samme form som vedhæftninger.

    Klienten kender allerede `image`/`file` fra brugerbeskeder, så en udgivet
    fil kan genbruge den renderer i stedet for at kræve en ny bloktype.
    `video` kom til 28/9-2026 — se :func:`_bloktype`.

    `attachment_id` frem for `url` når billedet er GENERERET: en genereret fil
    ligger i `memory/generated/` og hentes over det user-scopede
    `/attachments/image/{id}` — den har ingen `/files/`-adresse. En publiceret
    fil har omvendt ingen attachment-række. Klienten skal kunne se forskel,
    for de to har hver sin adresse; derfor bærer blokken `kilde`.
    """
    ud: list[dict[str, Any]] = []
    for p in poster or []:
        navn = str(p.get("filename") or "").strip()
        if not navn:
            continue
        mime = str(p.get("mime_type") or "")
        metadata = p.get("metadata")
        from core.services.mcp_app_legacy_redaction import is_mcp_profile
        if ((isinstance(metadata, dict) and isinstance(metadata.get("mcp_app"), dict))
                or is_mcp_profile(mime)):
            ud.append({"type": "text", "text": "MCP App er midlertidigt utilgængelig."})
            continue
        blok: dict[str, Any] = {
            "type": _bloktype(mime),
            "filename": navn,
            "mime_type": mime or "application/octet-stream",
            # Publication records that the artifact exists; it is not the
            # authoritative answer delivery. Preserve the same fact in live
            # and saved blocks so the presentation can distinguish the two.
            "delivery": "published",
        }
        if p.get("tool_use_id"):
            blok["tool_use_id"] = str(p["tool_use_id"])
        aid = str(p.get("attachment_id") or "").strip()
        if aid:
            blok["attachment_id"] = aid
            blok["kilde"] = "generated"
        else:
            blok["url"] = str(p.get("url") or "")
            blok["kilde"] = "published"
        stoerrelse = p.get("size_bytes")
        if isinstance(stoerrelse, int) and stoerrelse > 0:
            blok["size_bytes"] = stoerrelse
        ud.append(blok)
    return ud
