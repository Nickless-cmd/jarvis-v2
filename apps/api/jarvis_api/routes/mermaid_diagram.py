"""`POST /api/mermaid/render` — mermaid-fence som PNG til mobilen.

Desk tegner ```mermaid selv (MermaidBlock, lazy mermaid.js). Mobilen kan
ikke: ingen mermaid i dens package.json, og dens WebView er fail-closed
(ubevist native navigations-/netværksgrænse, se WidgetFlade.tsx) — at
montere en WebView for et diagram ville åbne den grænse bag om den
beslutning. Serveren rendrer allerede mermaid til PNG for
`render_mermaid`-værktøjet (`core/services/mermaid_render.py` +
`core/tools/mermaid_tool.py`); denne rute er samme rendering som et
klient-kald, så en fence i et svar bliver et diagram på telefonen uden
at modellen skal vælge værktøjet.

Prisen er ærlig og den samme som værktøjets: hvert ucachet diagram
starter en chromium (~1-2 s). Derfor caches på kildens hash i hukommelsen
— samme diagram i samme tråd, eller tråden genåbnet, koster ét render.
Cachen er bevidst lille og flygtig: den er en fartbump, ikke et arkiv.

Ved cache-miss er renders desuden begrænsede: højst
``_MAKS_SAMTIDIGE_RENDER`` ad gangen (hver er to chromium-kørsler på en
maskine, hvor RAM i forvejen er stram), og samtidige kald med SAMME kilde
deler ét render i stedet for at starte hver sin chromium for det samme
diagram. Resten venter i kø frem for at blive afvist — en afvisning ville
klienten cache som «kan ikke tegnes» og aldrig prøve igen.

Auth: enhver verificeret bruger må se diagrammerne i sine egne svar.
Det er ikke owner-only som den delte browser (et styrehåndtag); det her
er en visning af tekst brugeren allerede har fået. Uverificeret afvises.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import struct
import threading
from collections import OrderedDict
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter(prefix="/api/mermaid", tags=["mermaid"])

#: Samme mål som render_mermaid-værktøjet (core/tools/mermaid_tool.py).
_BREDDE = 1400
_MAKS_HOEJDE = 1600
_MAKS_PNG_BYTES = 4_000_000

#: Hash → (png, bredde, hoejde). LRU med loft: 32 diagrammer er rigeligt
#: til en tråd, og loftet holder hukommelsen ærlig (hvert PNG ≤ 4 MB).
_CACHE_MAKS = 32
_cache: OrderedDict[str, tuple[bytes, int, int]] = OrderedDict()
_cache_laas = threading.Lock()

#: Loft over samtidige renders ved cache-miss. Hvert render er to
#: chromium-processer (SVG + rasterisering); uden loft kunne en tråd med
#: mange diagrammer — eller mange brugere på én gang — starte dem alle
#: samtidig. To ad gangen holder både RAM og ventetid ærlige.
_MAKS_SAMTIDIGE_RENDER = 2
_render_semafor = threading.BoundedSemaphore(_MAKS_SAMTIDIGE_RENDER)

#: Igangværende renders pr. kilde-hash: [lås, antal ventende]. Samme
#: kilde samtidig = ét render; de øvrige venter på låsen og rammer
#: cachen bagefter. Antallet holder posten i live, så længe nogen venter
#: på den — ellers kunne en ny ankomst oprette en anden lås for samme
#: kilde, mens en ventende stadig holdt den gamle.
_undervejs: dict[str, list[Any]] = {}
_undervejs_laas = threading.Lock()


class RenderAnmodning(BaseModel):
    kilde: str


def _kraev_bruger(request: Request) -> None:
    from core.runtime.jarvisx_auth import verify_token

    auth = request.headers.get("authorization") or ""
    if not auth.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="bearer token required")
    try:
        verify_token(auth)
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"invalid token: {exc!s}"[:200])


def _png_maal(png: bytes) -> tuple[int, int]:
    """Bredde/højde fra PNG'ens IHDR — klienten skal kende forholdet."""
    if len(png) >= 24 and png[:8] == b"\x89PNG\r\n\x1a\n":
        bredde, hoejde = struct.unpack(">II", png[16:24])
        return int(bredde), int(hoejde)
    return 0, 0


def _cachet(noegle: str) -> tuple[bytes, int, int] | None:
    with _cache_laas:
        ramt = _cache.get(noegle)
        if ramt is not None:
            _cache.move_to_end(noegle)
        return ramt


def _render_png(kilde: str) -> tuple[bytes, int, int]:
    """Kilde → PNG (cachet, begrænset samtidighed).

    Rejser MermaidFejl ved ugyldig kilde. Ved cache-miss deles ét render
    mellem samtidige kald med samme kilde, og højst
    ``_MAKS_SAMTIDIGE_RENDER`` forskellige kilder rendres ad gangen —
    resten venter. Rækkefølgen er bevidst: kilde-låsen først, så
    ventende på samme diagram ikke optager render-pladser, mens de venter.
    """
    noegle = hashlib.sha256(kilde.encode("utf-8")).hexdigest()
    ramt = _cachet(noegle)
    if ramt is not None:
        return ramt

    with _undervejs_laas:
        post = _undervejs.get(noegle)
        if post is None:
            post = [threading.Lock(), 0]
            _undervejs[noegle] = post
        post[1] += 1
    try:
        with post[0]:
            # En anden tråd kan have rendret samme kilde, mens vi ventede.
            ramt = _cachet(noegle)
            if ramt is not None:
                return ramt

            from core.services.mermaid_render import MermaidFejl, rasteriser, render

            with _render_semafor:
                svg = render(kilde)
                png = rasteriser(svg, bredde=_BREDDE, maks_hoejde=_MAKS_HOEJDE)
            if not png:
                raise MermaidFejl("rasteriseringen gav en tom fil")
            if len(png) > _MAKS_PNG_BYTES:
                raise MermaidFejl(
                    f"diagrammet blev {len(png)} bytes (højst {_MAKS_PNG_BYTES}) — "
                    "forenkl diagrammet"
                )
            svar = (png, *_png_maal(png))
            with _cache_laas:
                _cache[noegle] = svar
                _cache.move_to_end(noegle)
                while len(_cache) > _CACHE_MAKS:
                    _cache.popitem(last=False)
            return svar
    finally:
        with _undervejs_laas:
            post[1] -= 1
            if post[1] <= 0 and _undervejs.get(noegle) is post:
                del _undervejs[noegle]


@router.post("/render")
async def render_diagram(anmodning: RenderAnmodning, request: Request) -> dict[str, Any]:
    """Mermaid-kilde → PNG som base64 + mål. Fejl er 422 med årsag.

    Base64 i JSON frem for binær krop: mobilens fetch-veje er JSON-formede,
    og et diagram er en visning, ikke en filoverførsel. Klienten falder
    tilbage til rå kodeblok ved enhver fejl — et dårligt diagram bliver
    kode, ikke en tom rude (samme regel som desk).
    """
    _kraev_bruger(request)
    kilde = (anmodning.kilde or "").strip()
    if not kilde:
        raise HTTPException(status_code=422, detail="kilde er påkrævet (mermaid-syntaks)")

    from core.services.mermaid_render import MermaidFejl

    try:
        png, bredde, hoejde = await asyncio.to_thread(_render_png, kilde)
    except MermaidFejl as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {
        "png_base64": base64.b64encode(png).decode("ascii"),
        "bredde": bredde,
        "hoejde": hoejde,
    }
