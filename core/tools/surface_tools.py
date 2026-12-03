"""`vaelg_flade` — fladebeslutningen, og fladens syntaks.

Reglen om at vælge flade efter læseopgaven stod i system-prompten og blev ikke
brugt: `vis_graf` var kaldt tre gange i hele runtime'ens levetid, mod 51.215
`bash`-kald. Årsagen var ikke at reglen var uklar, men at den skulle huskes midt
i formuleringen — langt fra det sted hvor valget træffes.

Dette værktøj flytter beslutningen ind i tool-skemaet, hvor den ses hver tur.
Det er DeepSeek-harnessens lærdom målt 24/10-2026: otte af ni kort-typer blev
fremkaldt gennem vores eget endpoint uden ét ord om formatering i deres
system-prompt, fordi værktøjerne erklærede deres egen visning.

Målt 2/12-2026 fulgte modellen beslutningen i 131 af 140 kald (93,6 %), men
den skulle selv skrive `jarvis-ui`-blokken bagefter — et separat skridt langt
fra beslutningen, og det er der de sidste kald faldt fra. Derfor kan værktøjet
nu BYGGE blokken: modellen sender fladens felter i `indhold`, runtime ejer
`type`, JSON-formen og fence-markøren. En syntaktisk fejl i en flade kan
dermed ikke opstå — kun et indhold der ikke opfylder skemaet, og det svarer
guarden på med det samme.

Uden `indhold` er adfærden uændret: beslutningen returneres som instruktion,
og modellen skriver blokken selv.
"""

from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


def _as_int(value: Any) -> int:
    """Negative og ikke-numeriske tal betyder «ved det ikke», ikke en fejl."""
    try:
        return max(0, int(value))
    except (TypeError, ValueError):  # «ved det ikke» er et gyldigt svar, ikke en fejl at logge
        return 0


def _byg_flade_blok(flade: str, indhold: Any) -> tuple[str | None, str]:
    """Byg den færdige `jarvis-ui`-blok af fladens type og modellens data.

    Returnerer ``(blok, fejl)``. Blokken er ``None`` når indholdet ikke kan
    bære fladen — så får modellen grunden og kan rette felterne frem for at
    skrive en flade der ville forsvinde i UI'en uden forklaring.

    ``type`` sættes af runtime og kan ikke overskrives: ellers kunne modellen
    erklære én flade og sende en anden.
    """
    if not isinstance(indhold, dict):
        return None, "indhold skal være et JSON-objekt med fladens felter"
    data = {n: v for n, v in indhold.items() if n != "type"}
    data["type"] = flade
    try:
        raa = json.dumps(data, ensure_ascii=False)
    except (TypeError, ValueError) as exc:  # userialiserbar payload er et svar, ikke en fejl at skjule
        return None, f"indholdet kan ikke serialiseres til JSON: {str(exc)[:80]}"

    blok = f"```jarvis-ui\n{raa}\n```"
    # (2/12-2026) Blokken returneres PAKKET for html-typen, så jeg ser præcis
    # hvad klienten får, og så en blok der slipper uden om normaliseringen
    # stadig bærer sit dokument og sin CSP. Det var ikke her hullet sad: fejlen
    # var at normaliseringen ØDELAGDE sit eget output når den kørte to gange
    # (`pak()` afviser `<!doctype>`), så 2.769 tegn blev til 86. Rettelsen er
    # `_er_pakket_dokument` i guarden — den gør normaliseringen idempotent.
    try:
        from core.services.jarvis_ui_guard import normalisér

        renset = normalisér(blok)
    except Exception:
        logger.debug("vaelg_flade: kunne ikke validere blokken", exc_info=True)
        if flade == "html":
            # html bærer kørbar kode: uden guardens pakning (CSP) må den ikke ud.
            return None, "fladen kunne ikke valideres og pakkes; prøv igen"
        return blok, ""  # øvrige typer er ren data: præsentationsfallback er acceptabel
    if not renset.startswith("```jarvis-ui"):
        return None, (
            "felterne opfylder ikke fladens skema, så den ville blive vist som rå "
            "kode. Ret felterne efter typen og kald igen"
        )
    return renset, ""


def _exec_vaelg_flade(args: dict[str, Any]) -> dict[str, Any]:
    """Afgør fladen, og byg den når data følger med. Kaster aldrig."""
    from core.services.chat_response_policy import decide_surface

    opgave = str(args.get("opgave") or "")
    indhold = args.get("indhold")
    antal = _as_int(args.get("antal"))
    if opgave.strip().lower() == "html":
        # Porten spørger «følger der et fragment med?» — og svaret står i
        # `indhold`, ikke i `antal`. Uden denne linje ville html-grenen altid
        # svare prosa, uanset hvor godt fragmentet var.
        fragment = indhold.get("html") if isinstance(indhold, dict) else None
        antal = 1 if isinstance(fragment, str) and fragment.strip() else 0

    try:
        dom = decide_surface(
            opgave,
            item_count=antal,
            shared_dimensions=_as_int(args.get("delte_akser")),
            already_rendered=bool(args.get("allerede_vist") or False),
        )
    except Exception as exc:  # uventet fejl i beslutningen må ikke stoppe svaret
        logger.warning("vaelg_flade: kunne ikke afgoere", exc_info=True)
        return {
            "status": "error",
            "error": f"kunne ikke afgøre fladen: {str(exc)[:120]}",
        }

    valg = dom.get("flade") or dom.get("vaerktoej") or "prosa"
    indhold = args.get("indhold")
    blok: str | None = None
    blok_fejl = ""
    if dom.get("flade") and indhold is not None:
        blok, blok_fejl = _byg_flade_blok(str(dom["flade"]), indhold)

    ud: dict[str, Any] = {
        "status": "ok",
        "valg": valg,
        "flade": dom.get("flade"),
        "vaerktoej": dom.get("vaerktoej"),
    }
    if blok:
        # (2/12-2026) Blokken skal staa i `text` OG i `blok`. Maalt: executoren
        # byggede 2.712 tegn og `format_tool_result_for_model` sendte 276 videre
        # — den laeser `text` og intet andet, saa instruksen bad modellen
        # indsaette en blok den aldrig fik. Samme fejlform som de otte tavse
        # klipsteder: leverancen blev bygget og kastet vaek et lag senere.
        ud["blok"] = blok
        ud["text"] = (
            f"Valg: {dom.get('navn')}. {dom.get('reason')}. "
            "Fladen er bygget — indsæt blokken nedenfor ordret i svaret dér hvor "
            "begrebet behandles, og lad prosaen bære pointen. Ret ikke JSON'en, "
            "og nævn ikke dette kald i svaret.\n\n"
            f"{blok}"
        )
        return ud
    if blok_fejl:
        ud["blok_fejl"] = blok_fejl
        ud["text"] = (
            f"Valg: {dom.get('navn')}. {dom.get('reason')}. "
            f"Fladen kunne ikke bygges: {blok_fejl}. "
            "Nævn ikke dette kald i svaret."
        )
        return ud

    # Teksten er til HAM, ikke til brugeren: den siger hvad valget blev og
    # hvorfor, så han ikke skal gætte — og ikke nævner kaldet i svaret.
    ud["text"] = (
        f"Valg: {dom.get('navn')}. {dom.get('reason')}. "
        f"Næste skridt: {dom.get('next')}. "
        "Nævn ikke dette kald i svaret."
    )
    return ud


_INDHOLD_BESKRIVELSE = (
    "The surface's own fields. Supply them and the runtime builds the finished "
    "block for you — you never write JSON or fences yourself. Per type: "
    "callout {tone: info|success|warning|danger, title, body}; "
    "stats {title, items: [{label, value, detail}]}; "
    "timeline {title, items: [{time, title, detail, status: done|current|next}]}; "
    "comparison {title, columns: [string], rows: [{label, values: [string]}]}; "
    "choices {title, options: [{label, prompt}]}; "
    "location {title, address, latitude?, longitude?}; "
    "scene {title, fields: [{kind: \"slider\", bind, label, min, max, step, value}], "
    "elements: [{kind: rect|circle|line|text, x, y, w?, h?, r?, hue?, opacity?, text?}]} "
    "— coordinates 0-100, hue 0-360, opacity 0-1; any numeric field may be a "
    "\"{udtryk}\" over a bind name. "
    "html {title, html} — `html` is the FRAGMENT only: no doctype, no <html>, "
    "no <head>. The server wraps it with CSP and a doctype. No background on "
    "your own wrapper (the surface melts into the message), no network — only "
    "data: URIs — and the numbers must be written in, not fetched. "
    "Only real values — omit a field rather than inventing one."
)


SURFACE_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "vaelg_flade",
            "description": (
                "Decide whether a reply needs a visual surface, BEFORE writing it. "
                "Call this when the answer could contain a comparison, an ordered sequence, "
                "a set of numbers, a choice between options, or a structure. It returns prose, "
                "one native jarvis-ui surface, or one drawing tool — with the reason. "
                "Pass the surface's fields in `indhold` and the finished block comes back in "
                "`blok`, ready to insert verbatim. Do not mention the call in the reply."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "opgave": {
                        "type": "string",
                        "enum": [
                            "none",
                            "compare",
                            "sequence",
                            "scan_numbers",
                            "choose",
                            "locate",
                            "warn",
                            "numbers",
                            "flow",
                            "interactive",
                            "adjust",
                            "html",
                        ],
                        "description": (
                            "none = a plain answer needs no surface. compare = several things on "
                            "shared axes. sequence = ordered steps. scan_numbers = independent key "
                            "figures. choose = actionable options. locate = a concrete place. "
                            "warn = exactly one risk. numbers = figures whose SHAPE is the point "
                            "(a trend, a before/after). flow = structure or process. adjust = a FIGURE "
                            "whose shape, size or colour is driven by a control the reader moves "
                            "(a slider that grows a bar, shifts a hue) — rendered locally, no "
                            "server round-trip, use this whenever the answer IS the geometry. "
                            "interactive = a DATA widget the reader manipulates — sort a table, "
                            "filter rows, calculate on inputs — never for a drawn figure."
                        ),
                    },
                    "antal": {
                        "type": "integer",
                        "description": "How many items the reading task covers.",
                    },
                    "delte_akser": {
                        "type": "integer",
                        "description": "For compare: how many dimensions the items genuinely share.",
                    },
                    "allerede_vist": {
                        "type": "boolean",
                        "description": "True when the content is already shown on a surface.",
                    },
                    "indhold": {
                        "type": "object",
                        "description": _INDHOLD_BESKRIVELSE,
                    },
                },
                "required": ["opgave"],
            },
        },
    },
]
