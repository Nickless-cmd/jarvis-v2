"""`render_mermaid` — et diagram der også når telefonen.

## Hvorfor værktøjet findes

Desk tegner ` ```mermaid ` selv (`MermaidBlock.tsx`, lazy `import('mermaid')`).
Mobilen har ingen mermaid-renderer: nul referencer i `apps/mobile/src`, og
`mermaid` står ikke i dens `package.json`. Markdown-reglerne i
`MessageBubble.tsx` sender enhver fence til `CodeBlock` — også `mermaid` — så
telefonen viser rå kildekode (målt 7/10-2026, Bjørn: «Det virker kun i desk,
ikk på mobilen»).

Prompten i `output_discipline.py` siger til modellen at en mermaid-blok
*RENDERES som et diagram i jarvis-desk*. Det er sandt i desk og falsk på
mobilen — derfor blev mermaid brugt i god tro, og Bjørn så kildekode.

## Hvorfor serveren rendrer og sender et BILLEDE

Den billige vej havde været at lære mobilen at tegne mermaid. Det kræver en
ny APK, og Bjørn skal bygge den på sin egen maskine. Denne vej kræver intet
build: serveren rendrer SVG'en, raster den til PNG og lægger den på turen som
et genereret billede — præcis den vej `openrouter_image` allerede bruger, og
som begge klienter tegner i dag.

Prisen er ærlig: et diagram bliver et billede, ikke levende markup. Det kan
ikke klikkes, og teksten kan ikke markeres. For et diagram er det en rimelig
handel — og det er den eneste der virker på telefonen uden et build.

## Hvorfor en browser og ikke jsdom

Målt 7/10-2026: mermaid kan IKKE rende i ren node. Den kræver `document`,
`CSSStyleSheet` og — afgørende — en layout-motor til `getBBox()`. jsdom har
ingen layout, så hver shim avler den næste fejl (seks forsøg, sidste viewBox
26 px i stedet for 115). Med Playwrights chromium-binær rendrede det korrekt i
første forsøg. Se `core/services/mermaid_render.py`.

## Hvorfor den ikke ligger i den varme sti

Hvert kald starter en browser: ~1-2 sekunder. Det er for dyrt til at gøre
automatisk for hver mermaid-blok i hvert svar. Værktøjet er derfor noget
modellen VÆLGER, når diagrammet skal kunne ses på telefonen — ikke en
automatisk omskrivning af alle svar.
"""
from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

#: Bredde i pixels. Et diagram er bredt; 1400 giver skarp tekst på en telefon
#: uden at filen bliver stor.
BREDDE = 1400

#: Loft over HØJDEN. `--width` skalerer proportionalt, så et lodret diagram
#: (`flowchart TD`) bliver 2,7 gange så højt som bredt — målt 7/10-2026:
#: 1400×3797 px for tre knuder. Det er ubrugeligt på en telefon, hvor man så
#: skal scrolle gennem et diagram der kunne være 700 px højt. `--height` lader
#: rsvg-convert begrænse den anden akse, så forholdet bevares.
MAKS_HOEJDE = 1600

#: Et loft over hvad vi vil lægge i tråden. Et diagram over 4 MB er ikke et
#: diagram, det er en fejl.
MAKS_PNG_BYTES = 4_000_000


def _generated_dir() -> Path:
    """Samme mappe som `openrouter_image` skriver i — den er allerede synlig.

    `shared_dir()`, ikke `workspace_dir()`: den sidste kræver en bruger i
    konteksten og rejser `NoUserContextError` i autonome kørsler. Målt
    7/10-2026 ved at læse `openrouter_image_tools._generated_dir` — de
    genererede billeder ligger i `shared/memory/generated/`, og et diagram
    skal ligge samme sted som dem der virker.
    """
    from core.runtime.workspace_paths import shared_dir

    mappe = Path(shared_dir()) / "memory" / "generated"
    mappe.mkdir(parents=True, exist_ok=True)
    return mappe


def _svg_til_png(svg: str) -> bytes:
    """Kompatibilitetsvej for tests; samme sandbox/admission som facaden."""
    from core.services.mermaid_render import MermaidFejl, rasteriser

    try:
        data = rasteriser(svg, bredde=BREDDE, maks_hoejde=MAKS_HOEJDE)
    except MermaidFejl as exc:
        raise RuntimeError(f"kunne ikke rasterisere diagrammet: {exc}") from exc
    if not data or len(data) > MAKS_PNG_BYTES:
        raise RuntimeError("rasteriseringen gav en ugyldig PNG")
    return data


def _exec_render_mermaid(args: dict[str, Any]) -> dict[str, Any]:
    """Mermaid-kilde → PNG i tråden, så diagrammet også ses på mobilen."""
    kilde = str(args.get("kilde") or args.get("mermaid") or "")
    if not kilde.strip():
        return {"status": "error", "error": "kilde er påkrævet (mermaid-syntaks)"}
    titel = str(args.get("titel") or "").strip()

    from core.services.mermaid_render import MermaidFejl, render_png

    try:
        png, _bredde, _hoejde = render_png(
            kilde,
            principal="tool:render_mermaid",
            caller="tool",
            bredde=BREDDE,
            maks_hoejde=MAKS_HOEJDE,
        )
    except MermaidFejl as exc:  # typed rendererfejl returneres med offentlig kode/retryable
        return {
            "status": "error",
            "error": f"mermaid-rendering fejlede ({exc.code}): {exc}",
            "code": exc.code,
            "retryable": exc.retryable,
        }

    navn = f"diagram-{datetime.now(UTC).strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}.png"
    sti = _generated_dir() / navn
    try:
        sti.write_bytes(png)
    except OSError as exc:  # filskrivningsfejl returneres uden intern sti
        return {"status": "error", "error": f"kunne ikke skrive diagrammet: {exc}"}

    attachment_id = ""
    try:
        from core.services.attachment_service import register_generated_image

        attachment_id = register_generated_image(
            local_path=str(sti), mime_type="image/png", source_url="",
        )
    except Exception as exc:
        logger.warning("render_mermaid: kunne ikke registrere %s: %s", sti, exc)

    if not attachment_id:
        return {
            "status": "error",
            "error": "diagrammet blev tegnet, men kunne ikke lægges i tråden "
                     "(ingen aktiv session) — det ligger på disken",
            "path": str(sti),
        }

    try:
        from core.services.published_files import note as _note

        _note(
            str(args.get("_runtime_turn_id") or args.get("_runtime_run_id") or ""),
            filename=navn,
            mime_type="image/png",
            size_bytes=len(png),
            attachment_id=attachment_id,
            tool_use_id=str(args.get("_runtime_tool_use_id") or ""),
        )
    except Exception:
        logger.debug("render_mermaid: kunne ikke haefte paa turen", exc_info=True)

    return {
        "status": "ok",
        "attachment_id": attachment_id,
        "path": str(sti),
        "size_bytes": len(png),
        "titel": titel,
        "plads": f"⟦flade:{attachment_id}⟧",
        "text": (
            "Diagrammet er tegnet og lagt i tråden som billede — det ses nu på "
            "både desk og mobil. Skriv ikke mermaid-kilden i svaret; den er "
            "allerede vist. Placér diagrammet ved at skrive "
            f"⟦flade:{attachment_id}⟧ på sin egen linje én gang i slutsvaret."
        ),
    }


MERMAID_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "render_mermaid",
            "description": (
                "Tegn et mermaid-diagram og læg det i tråden som billede. "
                "Brug dette i stedet for et ```mermaid-hegn når diagrammet skal "
                "kunne ses på MOBILEN: desk tegner mermaid selv, men telefonen "
                "har ingen mermaid-renderer og viser rå kildekode. Serveren "
                "rendrer her, raster til PNG og lægger billedet på turen — "
                "så virker det på begge klienter uden et nyt app-build. "
                "Koster ~1-2 sekunder (en browser startes), så brug det når "
                "diagrammet faktisk skal ses, ikke for hvert svar."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "kilde": {
                        "type": "string",
                        "description": (
                            "Mermaid-syntaksen, fx 'flowchart TD\\n  A[Start] --> B{Valg}'. "
                            "Uden ```-hegn."
                        ),
                    },
                    "titel": {
                        "type": "string",
                        "description": "Kort titel til logning. Valgfri.",
                    },
                },
                "required": ["kilde"],
            },
        },
    },
]
