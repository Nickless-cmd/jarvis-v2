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

from dataclasses import dataclass
import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


# --- Målt forskel (skema vs guard vs begge klienter, 4/12-2026) --------------
#
# Guard (`core/services/jarvis_ui_guard.py::_diagnosticér`) og begge klienter
# (`apps/jarvis-desk/src/components/rich/NativeRichBlock.tsx` og
# `apps/mobile/src/components/NativeRichBlock.tsx`) kender 21 bladtyper:
#   box, callout, chart, choices, code, comparison, control, diff, form, html,
#   keyvalue, location, progress, quote, scene, stats, table, tabs, timeline,
#   tool, tree.
# (Dertil 4 navngivne skabeloner/aliaser i guarden uden for de 21: `fil-diff`
# -> diff, `maaling-over-tid` -> chart, `beslutningsvalg` -> choices, samt
# `leverance-status`.)
#
# Før udvidelsen nåede `vaelg_flade` kun 8 af de 21 (via `decide_surface` i
# `core/services/chat_response_policy.py`):
#   callout, stats, timeline, comparison, choices, location, scene, html.
# (Desuden angav skemaet for `scene` feltet `text?`, hvor guarden og begge
# klienter kræver `label` på `kind: "text"` — rettet her.)
#
# Udvidelsen nedenfor gør yderligere 10 bladtyper nåbare (i alt 18 af 21):
#   keyvalue, progress, quote, code, table, chart, tree, diff, control, form.
# Alle 10 validerer i guarden og renderes i både desk og mobil (`control` og
# `form` er i desk bevidst gated til chat-visning via `FladeKontrolContext`,
# og er altid aktive i mobil).
#
# De sidste 3 af de 21 er bevidst UDELADT fordi `vaelg_flade` er en router for
# læseopgaver — ikke en komponist og ikke en værktøjs-allowlist:
UDELADTE_FLADER: dict[str, str] = {
    "box": (
        "Kompositions-container der kræver indlejrede børne-flader (`children`, "
        "maks dybde 3). Brug opgave=compose for komposition; ikke en bladtype."
    ),
    "tabs": (
        "Kompositions-container med mindst 2 faner der hver bærer indlejrede "
        "børne-flader (`tabs[].children`). Brug opgave=compose med type=tabs."
    ),
    "tool": (
        "Udskudt server-værktøjsknap (`{tool, label, arguments}`), ikke en visuel "
        "læseopgave: guarden validerer ikke deferred-turn-allowlisten, og i "
        "mobil-klienten er `FladeDeferredTurnContext` uden provider (knappen "
        "renderes permanent disabled)."
    ),
}


@dataclass(frozen=True)
class _UdvidetFladeRegel:
    flade: str
    navn: str
    min_antal: int
    grund_ok: str
    grund_prosa: str


# Udvidet routing for de 10 bladtyper der ikke ligger i `decide_surface` endnu.
# Holdes her for at respektere fil-ejerskab uden at ændre eksisterende tærskler
# i `chat_response_policy.py`.
_UDVIDEDE_OPGAVER: dict[str, _UdvidetFladeRegel] = {
    "facts": _UdvidetFladeRegel(
        flade="keyvalue",
        navn="fakta",
        min_antal=2,
        grund_ok="{antal} nøgle/værdi-par — tæt faktaliste der skal skannes",
        grund_prosa="fakta-flade kræver mindst to nøgle/værdi-par; her er {antal}",
    ),
    "progress": _UdvidetFladeRegel(
        flade="progress",
        navn="fremdrift",
        min_antal=1,
        grund_ok="{antal} fremdriftsmål — andel af maksimum skal aflæses",
        grund_prosa="fremdriftsflade kræver mindst ét mål med værdi og maksimum",
    ),
    "quote": _UdvidetFladeRegel(
        flade="quote",
        navn="citat",
        min_antal=1,
        grund_ok="et centralt citat med kilde skal træde frem fra prosaen",
        grund_prosa="citatflade kræver en citattekst",
    ),
    "code": _UdvidetFladeRegel(
        flade="code",
        navn="kodeuddrag",
        min_antal=1,
        grund_ok="kodeuddrag bundet til konkret filsti og linjenummer",
        grund_prosa="kodeflade kræver kodeindhold",
    ),
    "table": _UdvidetFladeRegel(
        flade="table",
        navn="tabel",
        min_antal=2,
        grund_ok="{antal} rækker i kolonner — læseren kan sortere lokalt",
        grund_prosa="tabel kræver mindst to rækker at sortere; her er {antal}",
    ),
    "chart": _UdvidetFladeRegel(
        flade="chart",
        navn="graf",
        min_antal=2,
        grund_ok="{antal} datapunkter — inline graf fra data du allerede har",
        grund_prosa="inline graf kræver mindst to datapunkter; her er {antal}",
    ),
    "tree": _UdvidetFladeRegel(
        flade="tree",
        navn="strukturtræ",
        min_antal=2,
        grund_ok="{antal} punkter i hierarki — indrykning bærer strukturen",
        grund_prosa="strukturtræ kræver mindst to punkter; her er {antal}",
    ),
    "diff": _UdvidetFladeRegel(
        flade="diff",
        navn="ændring",
        min_antal=1,
        grund_ok="før/efter-ændring skal aflæses linje for linje",
        grund_prosa="diff-flade kræver før- eller efter-tekst",
    ),
    "control": _UdvidetFladeRegel(
        flade="control",
        navn="kontrol",
        min_antal=1,
        grund_ok="brugeren skal justere en tal-skyder og se teksten regne om lokalt",
        grund_prosa="kontrolflade kræver mindst én slider",
    ),
    "form": _UdvidetFladeRegel(
        flade="form",
        navn="formular",
        min_antal=1,
        grund_ok="brugeren skal prøve kombinationer med valg/til-fra/skyder lokalt",
        grund_prosa="formularflade kræver mindst ét bundet felt",
    ),
    "gauge": _UdvidetFladeRegel(
        flade="gauge",
        navn="måler",
        min_antal=1,
        grund_ok="{antal} radialt mål — ét tal mod en grænse skal aflæses",
        grund_prosa="målerflade kræver mindst ét tal med en grænse",
    ),
    "heatmap": _UdvidetFladeRegel(
        flade="heatmap",
        navn="varmekort",
        min_antal=2,
        grund_ok="{antal} rækker i et gitter — tæthed på tværs af tid",
        grund_prosa="varmekort kræver mindst to rækker; her er {antal}",
    ),
    "board": _UdvidetFladeRegel(
        flade="board",
        navn="tavle",
        min_antal=2,
        grund_ok="{antal} kolonner — poster fordelt på tilstande",
        grund_prosa="tavle kræver mindst to kolonner; her er {antal}",
    ),
    "checklist": _UdvidetFladeRegel(
        flade="checklist",
        navn="tjekliste",
        min_antal=1,
        grund_ok="{antal} punkter — læseren kan krydse af lokalt",
        grund_prosa="tjekliste kræver mindst ét punkt; her er {antal}",
    ),
    "searchtable": _UdvidetFladeRegel(
        flade="searchtable",
        navn="søgetabel",
        min_antal=2,
        grund_ok="{antal} rækker — læseren kan søge i dem lokalt",
        grund_prosa="søgetabel kræver mindst to rækker; her er {antal}",
    ),
    "calendar": _UdvidetFladeRegel(
        flade="calendar",
        navn="kalender",
        min_antal=1,
        grund_ok="måned med {antal} markerede dage — datoer i et gitter",
        grund_prosa="kalender kræver år og måned",
    ),
    "network": _UdvidetFladeRegel(
        flade="network",
        navn="netværk",
        min_antal=2,
        grund_ok="{antal} noder — forbindelser tegnet som graf",
        grund_prosa="netværksgraf kræver mindst to noder; her er {antal}",
    ),
    "map": _UdvidetFladeRegel(
        flade="map",
        navn="kort",
        min_antal=2,
        grund_ok="{antal} punkter — flere steder på ét kort",
        grund_prosa="kortflade kræver mindst to punkter; her er {antal}",
    ),
    "sparkline": _UdvidetFladeRegel(
        flade="sparkline",
        navn="gnistlinje",
        min_antal=1,
        grund_ok="{antal} rækker med tal-historie — retningen skal ses i ét blik",
        grund_prosa="gnistlinje kræver mindst én række med to tal; her er {antal}",
    ),
    "statdelta": _UdvidetFladeRegel(
        flade="statdelta",
        navn="tal med retning",
        min_antal=2,
        grund_ok="{antal} tal med delta — retningen er pointen",
        grund_prosa="tal med retning kræver mindst to tal; her er {antal}",
    ),
    "emptystate": _UdvidetFladeRegel(
        flade="emptystate",
        navn="tom-tilstand",
        min_antal=1,
        grund_ok="tom data forklaret — så den ikke ligner en fejl",
        grund_prosa="tom-tilstand kræver en forklarende tekst",
    ),
    "citation": _UdvidetFladeRegel(
        flade="citation",
        navn="kilder",
        min_antal=1,
        grund_ok="{antal} kilder — henvisningerne samlet ét sted",
        grund_prosa="kilder kræver mindst én kilde; her er {antal}",
    ),
    "followup": _UdvidetFladeRegel(
        flade="followup",
        navn="næste skridt",
        min_antal=2,
        grund_ok="{antal} klikbare næste skridt",
        grund_prosa="næste skridt kræver mindst to forslag; her er {antal}",
    ),
    "agenda": _UdvidetFladeRegel(
        flade="agenda",
        navn="dagsorden",
        min_antal=1,
        grund_ok="{antal} aftaler med klokkeslæt",
        grund_prosa="dagsorden kræver mindst én aftale; her er {antal}",
    ),
    "mapview": _UdvidetFladeRegel(
        flade="mapview",
        navn="kortvisning",
        min_antal=2,
        grund_ok="{antal} punkter med position — og eventuelt en rute",
        grund_prosa="kortvisning kræver mindst to punkter; her er {antal}",
    ),
    "image": _UdvidetFladeRegel(
        flade="image",
        navn="billede",
        min_antal=1,
        grund_ok="et billede med kilde og tekst",
        grund_prosa="billedflade kræver en billedkilde",
    ),
    "lottie": _UdvidetFladeRegel(
        flade="lottie",
        navn="animation",
        min_antal=1,
        grund_ok="en Lottie-animation med kilde",
        grund_prosa="lottie-flade kræver en animationskilde",
    ),
    "youtube": _UdvidetFladeRegel(
        flade="youtube",
        navn="video",
        min_antal=1,
        grund_ok="en YouTube-video med video-id",
        grund_prosa="youtube-flade kræver et video-id",
    ),
    "carousel": _UdvidetFladeRegel(
        flade="carousel",
        navn="galleri",
        min_antal=1,
        grund_ok="{antal} kort i et galleri",
        grund_prosa="galleri kræver mindst ét kort; her er {antal}",
    ),
    "icon": _UdvidetFladeRegel(
        flade="icon",
        navn="ikon",
        min_antal=1,
        grund_ok="et ikon med et kendt navn",
        grund_prosa="ikonflade kræver et ikonnavn",
    ),
    "badge": _UdvidetFladeRegel(
        flade="badge",
        navn="mærkater",
        min_antal=1,
        grund_ok="{antal} mærkater",
        grund_prosa="mærkatflade kræver mindst én mærkat; her er {antal}",
    ),
    "list": _UdvidetFladeRegel(
        flade="list",
        navn="liste",
        min_antal=2,
        grund_ok="{antal} punkter i en liste",
        grund_prosa="listeflade kræver mindst to punkter; her er {antal}",
    ),
    "flashcard": _UdvidetFladeRegel(
        flade="flashcard",
        navn="vendekort",
        min_antal=1,
        grund_ok="et kort med for- og bagside",
        grund_prosa="vendekort kræver både for- og bagside",
    ),
    "tooltip": _UdvidetFladeRegel(
        flade="tooltip",
        navn="tip",
        min_antal=1,
        grund_ok="et tip med etiket og tekst",
        grund_prosa="tipflade kræver en etiket og en tekst",
    ),
    "popover": _UdvidetFladeRegel(
        flade="popover",
        navn="popover",
        min_antal=1,
        grund_ok="et panel der åbnes ved klik",
        grund_prosa="popoverflade kræver en etiket og et indhold",
    ),
}

# Alle 18 bladtyper der kan nås gennem `vaelg_flade` (8 i `decide_surface` + 10 her).
VALGBARE_FLADER: frozenset[str] = frozenset(
    {
        "callout",
        "stats",
        "timeline",
        "comparison",
        "choices",
        "location",
        "scene",
        "html",
        *(r.flade for r in _UDVIDEDE_OPGAVER.values()),
    }
)


def _as_int(value: Any) -> int:
    """Negative og ikke-numeriske tal betyder «ved det ikke», ikke en fejl."""
    try:
        return max(0, int(value))
    except (TypeError, ValueError):  # «ved det ikke» er et gyldigt svar, ikke en fejl at logge
        return 0


def _udled_antal_fra_indhold(opgave: str, indhold: Any) -> int:
    """Udled `antal` fra `indhold` når kalderen sendte data men udelod `antal`."""
    if not isinstance(indhold, dict):
        return 0
    if opgave in {"facts", "progress", "tree", "gauge", "checklist"}:
        items = indhold.get("items")
        return len(items) if isinstance(items, list) else 0
    if opgave == "heatmap":
        rows = indhold.get("rows")
        return len(rows) if isinstance(rows, list) else 0
    if opgave == "board":
        cols = indhold.get("columns")
        return len(cols) if isinstance(cols, list) else 0
    if opgave == "searchtable":
        rows = indhold.get("rows")
        return len(rows) if isinstance(rows, list) else 0
    if opgave == "calendar":
        marks = indhold.get("marks")
        return len(marks) if isinstance(marks, list) else 1
    if opgave == "network":
        nodes = indhold.get("nodes")
        return len(nodes) if isinstance(nodes, list) else 0
    if opgave == "map":
        points = indhold.get("points")
        return len(points) if isinstance(points, list) else 0
    if opgave in {"sparkline", "statdelta", "citation", "followup", "agenda"}:
        items = indhold.get("items")
        return len(items) if isinstance(items, list) else 0
    if opgave == "emptystate":
        har_tekst = any(
            isinstance(indhold.get(k), str) and indhold[k].strip() for k in ("title", "body")
        )
        return 1 if har_tekst else 0
    if opgave == "mapview":
        points = indhold.get("points")
        return len(points) if isinstance(points, list) else 0
    if opgave in {"carousel", "badge", "list"}:
        items = indhold.get("items")
        return len(items) if isinstance(items, list) else 0
    if opgave == "image":
        src = indhold.get("src")
        return 1 if isinstance(src, str) and src.strip() else 0
    if opgave == "lottie":
        src = indhold.get("src")
        return 1 if isinstance(src, str) and src.strip() else 0
    if opgave == "youtube":
        vid = indhold.get("video_id")
        return 1 if isinstance(vid, str) and vid.strip() else 0
    if opgave == "icon":
        navn = indhold.get("name")
        return 1 if isinstance(navn, str) and navn.strip() else 0
    if opgave == "flashcard":
        f, b = indhold.get("front"), indhold.get("back")
        return 1 if all(isinstance(v, str) and v.strip() for v in (f, b)) else 0
    if opgave == "tooltip":
        l, t = indhold.get("label"), indhold.get("text")
        return 1 if all(isinstance(v, str) and v.strip() for v in (l, t)) else 0
    if opgave == "popover":
        l, b = indhold.get("label"), indhold.get("body")
        return 1 if all(isinstance(v, str) and v.strip() for v in (l, b)) else 0
    if opgave == "quote":
        txt = indhold.get("text")
        return 1 if isinstance(txt, str) and txt.strip() else 0
    if opgave == "code":
        kode = indhold.get("code")
        return 1 if isinstance(kode, str) and kode.strip() else 0
    if opgave == "table":
        rows = indhold.get("rows")
        return len(rows) if isinstance(rows, list) else 0
    if opgave == "chart":
        serier = indhold.get("series")
        if not isinstance(serier, list):
            return 0
        bedste = 0
        for s in serier:
            if not isinstance(s, dict):
                continue
            vals = s.get("values") if isinstance(s.get("values"), list) else s.get("points")
            if isinstance(vals, list):
                bedste = max(bedste, len(vals))
        return bedste
    if opgave == "diff":
        old = indhold.get("old")
        new = indhold.get("new")
        har_old = isinstance(old, str) and bool(old.strip())
        har_new = isinstance(new, str) and bool(new.strip())
        return 1 if (har_old or har_new) else 0
    if opgave in {"control", "form"}:
        felter = indhold.get("fields")
        return len(felter) if isinstance(felter, list) else 0
    return 0


def _afgoer_udvidet(
    opgave: str,
    *,
    antal: int,
    allerede_vist: bool,
) -> dict[str, object] | None:
    """Afgør én af de 10 udvidede opgaver. Returnerer None for opgaver ejet af `decide_surface`."""
    regel = _UDVIDEDE_OPGAVER.get(opgave)
    if regel is None:
        return None
    if allerede_vist:
        return {
            "flade": None,
            "vaerktoej": None,
            "navn": "prosa",
            "reason": "indholdet er allerede vist på en flade",
            "next": "skriv prosa der læser fladen — ikke en kopi af den",
        }
    if antal < regel.min_antal:
        return {
            "flade": None,
            "vaerktoej": None,
            "navn": "prosa",
            "reason": regel.grund_prosa.format(antal=antal),
            "next": "skriv prosa; en flade ville være dekoration her",
        }
    return {
        "flade": regel.flade,
        "vaerktoej": None,
        "navn": regel.navn,
        "reason": regel.grund_ok.format(antal=antal),
        "next": (
            f"brug en jarvis-ui-blok af typen «{regel.flade}» inline hvor begrebet "
            "behandles, og lad prosaen bære pointen selv"
        ),
    }


def _fejlgrund(raa: str) -> str:
    """Guardens fejldetalje som tekst til modellen — tom når den ikke kan gives."""
    from core.services.jarvis_ui_guard import _validér

    ok, fejl_tekst = _validér(raa)
    if not ok and fejl_tekst:
        return f" ({fejl_tekst})"
    return ""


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
        # The public normalisér wrapper deliberately swallows guard errors and
        # returns its input. A tool must not mistake that raw input for a
        # validated surface, even when the surface contains only data.
        from core.services.jarvis_ui_guard import _normalisér_indre
        from core.services.run_autonomy_context import current_run_id

        renset = _normalisér_indre(blok, run_id=current_run_id() or "", tool_results=None)
    except Exception:
        logger.debug("vaelg_flade: kunne ikke validere blokken")
        return None, "fladen kunne ikke valideres og pakkes; prøv igen"
    if not renset.startswith("```jarvis-ui"):
        try:
            grund = _fejlgrund(raa)
        except Exception:  # kun fejldetaljen: svaret nedenfor står uden den
            grund = ""
        return None, (
            f"felterne opfylder ikke fladens skema{grund}, så den ville blive vist som rå "
            "kode. Ret felterne efter typen og kald igen"
        )
    return renset, ""


def _opgave_ordforraad() -> frozenset[str]:
    """Det lukkede ordforråd = værktøjsskemaets egen `opgave`-enum (én sandhed, ingen kopi der kan skride)."""
    try:
        return frozenset(SURFACE_TOOL_DEFINITIONS[0]["function"]["parameters"]["properties"]["opgave"]["enum"])
    except (KeyError, IndexError, TypeError):  # skemaet er ikke som forventet: kun de rene kerne-ord
        return frozenset({"none", "compose", "catalog", "compare", "sequence", "scan_numbers", "choose", "locate", "warn", "html"})


def _laes_opgave(ord_: Any) -> str:
    """Et ord → en kendt opgave, ud fra de EKSISTERENDE metadata: selve ordforrådet, flade-typenavne (``stats``), de syv native fladers danske navne
    (``nøgletal``) og de udvidede reglers flade-typenavne (``keyvalue``). Intet gæt: ukendt → tom streng."""
    from core.services.chat_response_policy import _SURFACE_NAMES_DA, SURFACE_READING_TASKS
    t = str(ord_ or "").strip().lower()
    if not t:
        return ""
    ordforraad = _opgave_ordforraad()
    if t in ordforraad:
        return t
    if t in SURFACE_READING_TASKS:
        return SURFACE_READING_TASKS[t]
    for flade, navn in _SURFACE_NAMES_DA.items():
        if t == navn:
            return SURFACE_READING_TASKS.get(flade) or (flade if flade in ordforraad else "")
    for noegle, regel in _UDVIDEDE_OPGAVER.items():
        if t == regel.flade:          # kun flade-TYPENAVNET (keyvalue→facts); de danske ext-navne («video») er ikke aliaser — de kan betyde andet
            return noegle
    return ""


def _laes_opgave_med_hint(opgave: str, fladetype: Any) -> tuple[str, str]:
    """(opgave, forklaringspraefiks). Selve `opgave` foerst; ellers modellens egen `fladetype`-hint."""
    direkte = _laes_opgave(opgave)
    if direkte == (opgave or "").strip().lower() and direkte:
        return direkte, ""
    if direkte:
        return direkte, f"«{opgave[:40]}» læst som {direkte}. "
    hint = _laes_opgave(fladetype)
    if hint:
        return hint, f"Opgaven var ikke et kendt ord; din fladetype «{str(fladetype)[:30]}» er læst som {hint}. "
    return "", ""


def _uafklaret_svar(opgave_raa: str, args: dict[str, Any]) -> dict[str, Any]:
    """Ærligt «ved ikke» frem for en falsk prosa-anbefaling: nævner hvad der blev modtaget, ordforrådet og at valget stadig er modellens."""
    ordforraad = ", ".join(sorted(_opgave_ordforraad() - {"catalog"}))
    modtaget = [f"opgave=«{opgave_raa.strip()[:60]}»"] + [f"{k}={str(args[k])[:20]}" for k in ("fladetype", "antal", "delte_akser") if args.get(k) is not None]
    try:
        from core.services.flade_adoption import noter_valg as _noter_valg
        _noter_valg(opgave=opgave_raa, valg="uafklaret", bygget=False, flade=None, uafklaret=True)
    except Exception:  # noqa: BLE001 — en måling må ikke røre svaret
        logger.debug("vaelg_flade: kunne ikke tælle uafklaret", exc_info=True)
    return {
        "status": "ok", "valg": "uafklaret", "flade": None, "vaerktoej": None,
        "text": (
            f"Uafklaret: jeg genkender ikke læseopgaven ({'; '.join(modtaget)}). Det er IKKE en anbefaling om prosa — værktøjet kunne bare ikke læse "
            f"opgaven. Kendte opgaver: {ordforraad}. Kald igen med den der passer (fladetype-navnet, fx «stats», eller dets danske navn dur også), "
            "kald opgave=catalog for at se fladerne, eller vælg selv: prosa eller en flade direkte. Tærsklerne er rådgivende, ikke et forbud. "
            "Nævn ikke dette kald i svaret."
        ),
    }


def _exec_vaelg_flade(args: dict[str, Any]) -> dict[str, Any]:
    """Afgør fladen, og byg den når data følger med. Kaster aldrig."""
    from core.services.chat_response_policy import decide_surface

    opgave_raa = str(args.get("opgave") or "")
    opgave = opgave_raa.strip().lower()
    if opgave == "catalog":
        from core.tools.surface_catalog import discover_surface
        return discover_surface(args.get("fladetype"))
    # Ukendt input er UAFKLARET, ikke «prosa» (25/12-2026): maalt med en rigtig model — friløbende/danske opgaver faldt igennem til
    # «læseopgaven udløser ingen flade», også naar modellen gav fladetype, antal og indhold. Kendte aliaser (flade-typenavne, de danske
    # navne, `fladetype`-hintet) laeses ud fra de EKSISTERENDE metadata; resten faar et aerligt «uafklaret» med ordforraadet.
    laest, alias_note = _laes_opgave_med_hint(opgave, args.get("fladetype"))
    if not laest:
        return _uafklaret_svar(opgave_raa, args)
    opgave = laest
    indhold = args.get("indhold")
    har_eksplicit_antal = "antal" in args and args.get("antal") is not None
    antal = _as_int(args.get("antal"))
    if opgave == "html":
        # Porten spørger «følger der et fragment med?» — og svaret står i
        # `indhold`, ikke i `antal`. Uden denne linje ville html-grenen altid
        # svare prosa, uanset hvor godt fragmentet var.
        fragment = indhold.get("html") if isinstance(indhold, dict) else None
        antal = 1 if isinstance(fragment, str) and fragment.strip() else 0
    elif opgave in _UDVIDEDE_OPGAVER and not har_eksplicit_antal:
        antal = _udled_antal_fra_indhold(opgave, indhold)

    try:
        dom = _afgoer_udvidet(
            opgave,
            antal=antal,
            allerede_vist=bool(args.get("allerede_vist") or False),
        )
        if opgave == "compose":
            from core.tools.surface_composition import decide_composition
            dom = decide_composition(indhold, bool(args.get("allerede_vist")))
        if dom is None:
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

    praeference_tilpasning: dict[str, Any] | None = None
    valgt_flade = dom.get("flade")
    if valgt_flade:
        try:
            from core.identity.workspace_context import current_user_id
            from core.services.message_feedback import flade_praeferencer_for_bruger

            uid = (current_user_id() or "").strip()
            if uid:
                prefs = flade_praeferencer_for_bruger(user_id=uid)
                flade_navn = str(valgt_flade).strip().lower()
                if opgave == "compose" and isinstance(indhold, dict):
                    from core.tools.surface_composition import composition_types
                    opted_out = sorted(composition_types(indhold) & set(prefs["fravalgte"]))
                    if opted_out:
                        flade_navn = opted_out[0]
                stat = prefs["pr_type"].get(flade_navn)
                if flade_navn in prefs["fravalgte"] and stat:
                    dom = {
                        **dom,
                        "flade": None,
                        "vaerktoej": None,
                        "navn": "prosa",
                        "reason": (
                            f"Brugerens tidligere flade-feedback fravælger '{flade_navn}' "
                            f"({stat['up']} op / {stat['down']} ned)"
                        ),
                        "next": "skriv svaret som enkel, velstruktureret prosa i stedet for denne flade",
                    }
                    praeference_tilpasning = {
                        "surface_type": flade_navn,
                        "handling": "fravalgt_til_prosa",
                        "up": stat["up"],
                        "down": stat["down"],
                    }
                elif flade_navn in prefs["foretrukne"] and stat:
                    praeference_tilpasning = {
                        "surface_type": flade_navn,
                        "handling": "foretrukket",
                        "up": stat["up"],
                        "down": stat["down"],
                    }
        except Exception:  # noqa: BLE001 — præferenceopslag må aldrig vælte fladevalget
            logger.debug("vaelg_flade: kunne ikke læse brugerens flade-præferencer", exc_info=True)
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
    if alias_note:
        ud["opgave_laest_som"] = opgave
    if praeference_tilpasning is not None:
        ud["tilpasset_af_praeference"] = praeference_tilpasning
    try:
        from core.services.flade_adoption import noter_valg as _noter_valg
        _noter_valg(opgave=opgave, valg=str(valg), bygget=bool(blok),
                    flade=dom.get("flade"))
    except Exception:  # noqa: BLE001 — en måling må ikke røre valget
        logger.debug("vaelg_flade: kunne ikke tælle valg", exc_info=True)
    if blok:
        # (2/12-2026) Blokken skal staa i `text` OG i `blok`. Maalt: executoren
        # byggede 2.712 tegn og `format_tool_result_for_model` sendte 276 videre
        # — den laeser `text` og intet andet, saa instruksen bad modellen
        # indsaette en blok den aldrig fik. Samme fejlform som de otte tavse
        # klipsteder: leverancen blev bygget og kastet vaek et lag senere.
        ud["blok"] = blok
        ud["text"] = (
            f"{alias_note}Valg: {dom.get('navn')}. {dom.get('reason')}. "
            "Fladen er bygget — indsæt blokken nedenfor ordret i svaret dér hvor "
            "begrebet behandles, og lad prosaen bære pointen. Ret ikke JSON'en, "
            "og nævn ikke dette kald i svaret.\n\n"
            f"{blok}"
        )
        return ud
    if blok_fejl:
        ud["blok_fejl"] = blok_fejl
        ud["text"] = (
            f"{alias_note}Valg: {dom.get('navn')}. {dom.get('reason')}. "
            f"Fladen kunne ikke bygges: {blok_fejl}. "
            "Nævn ikke dette kald i svaret."
        )
        return ud

    # Teksten er til HAM, ikke til brugeren: den siger hvad valget blev og
    # hvorfor, så han ikke skal gætte — og ikke nævner kaldet i svaret.
    ud["text"] = (
        f"{alias_note}Valg: {dom.get('navn')}. {dom.get('reason')}. "
        f"Næste skridt: {dom.get('next')}. "
        "Nævn ikke dette kald i svaret."
    )
    return ud


_INDHOLD_BESKRIVELSE = (
    "The surface's own fields. Supply them and the runtime builds and guard-validates "
    "the finished block for you — you never write JSON or fences yourself. Per type: "
    "callout {tone?: info|success|warning|danger, title?, body?} (title or body required); "
    "stats {title?, items: [{label, value: string, detail?}]} (max 8, label+value required); "
    "timeline {title?, items: [{time?, title, detail?, status?: done|current|next}]} (max 12, title required); "
    "comparison {title?, columns: [string], rows: [{label, values: [string]}]} (2-4 cols, max 12 rows, len(values)==len(columns)); "
    "choices {title?, options: [{label, prompt}]} (max 6, label+prompt required); "
    "location {title?, address?, latitude?, longitude?} (address or valid lat -90..90 & lon -180..180); "
    "keyvalue {title?, items: [{key, value: string, detail?}]} (max 12, key+value required); "
    "progress {title?, items: [{label, value: number, max?: number, detail?}]} (max 8, finite number value, max > 0 default 100); "
    "quote {title?, text, source?, href?} (text required); "
    "code {title?, path?, language?, start?: int, code} (code required, start >= 1 default 1); "
    "table {title?, columns: [string], rows: [[string]]} (1-12 non-empty cols, 1-100 rows, each row has len(columns) strings); "
    "chart {title?, kind?: line|bar|scatter|pie, xLabels?: [string], series: [{name?, values: [number|null]}], mode?: grouped|stacked (bar only), xAxis?: {type: category|number|date, values: [number|string], unit?}, yAxis?: {unit?, count?: boolean, domain?: [min,max]}, referenceBands?: [{from,to,label?}]} (1-4 series, max 40 positions; line/bar require 2 finite values, null keeps gaps; pie one nonnegative complete series with positive sum; domain must contain data); "
    "tree {title?, items: [{name, kind?: dir|file, depth?: 0..8, note?}]} (max 60, name required, int depth 0-8); "
    "diff {title?, path?, old?, new?} (old or new non-empty string required); "
    "gauge {title?, items: [{label, value: number, max?: number, detail?}]} (max 4, finite number value, max > 0 default 100); "
    "heatmap {title?, xLabels?: [string], rows: [{label, values: [number|null]}]} (max 12 rows, 24 cols; null = tom celle); "
    "board {title?, columns: [{label, items: [{title, detail?}]}]} (max 5 columns, 20 cards each); "
    "checklist {title?, items: [{label, checked?}]} (max 12, label required); "
    "searchtable {title?, columns: [string], rows: [[string]]} (1-12 cols, 1-100 rows; local search field); "
    "calendar {title?, year, month, marks?: [{day, label?}]} (year 1970-2100, month 1-12, max 31 marks); "
    "network {title?, nodes: [{id, label?}], edges: [{from, to, label?}]} (max 12 nodes, 20 edges; edges must reference existing ids); "
    "map {title?, points: [{label, address?, latitude?, longitude?}]} (max 8 points, each needs address or valid lat/lon); "
    "sparkline {title?, items: [{label, values: [number], detail?}]} (max 6 rows, 2-30 finite numbers each); "
    "statdelta {title?, items: [{label, value, delta?, direction?: up|down|flat, detail?}]} (max 8, label+value required); "
    "emptystate {title?, body?, loading?: bool} (title or body required); "
    "citation {title?, items: [{source, id?, quote?, href?}]} (max 12, source required); "
    "followup {title?, items: [{label, prompt}]} (max 6, label+prompt required); "
    "agenda {title?, items: [{time, title, detail?}]} (max 12, time+title required); "
    "mapview {title?, points: [{label, latitude, longitude, address?}], route?: [label]} (max 8 points, valid coordinates required, route entries must match point labels; named points are NOT road geometry. Optional routeData copied from authorized route_directions OSRM result: provider:osrm,profile:driving,geometry_status:available,attribution,distance_km,duration_min,geometry:{type:LineString,coordinates:[[lon,lat]]},2-2048 points. Missing/unsupported routes use prose fallback); "
    "image {title?, src, alt?, caption?} (src must be a relative path, https, or a raster data URL); "
    "lottie {title?, src, loop?} (src must be a relative path or https to a Lottie JSON); "
    "youtube {title?, video_id, caption?} (video_id is exactly 11 chars, never a URL); "
    "carousel {title?, items: [{label, detail?, src?}]} (max 12, label required); "
    "icon {title?, name, label?} (name is one of: check, alert, info, star, flag, clock, user, folder, file, link, pin, heart, bolt, shield, book, mail); "
    "badge {title?, items: [{label, tone?: info|success|warning|danger}]} (max 8, label required); "
    "list {title?, items: [{label, detail?}], ordered?: bool} (max 24, label required); "
    "flashcard {title?, front, back} or {title?, cards:[{front,back}]} (1-20 cards, front <=1200/back <=2400 characters; local self-assessment); "
    "tooltip {title?, label, text} (both required); "
    "popover {title?, label, body} (both required); "
    "control {title?, fields: [{kind: \"slider\", bind, label, min, max, step?, value?} | {kind: \"text\", text}]} "
    "(max 8, >=1 slider with min < max; chat view on desk, always on mobile); "
    "form {title?, fields: [{kind: \"slider\", bind, label, min, max, step?, value?} | "
    "{kind: \"select\", bind, label, options: [string], value?} | "
    "{kind: \"toggle\", bind, label, value?: bool} | "
    "{kind: \"input\", bind, label, value?, placeholder?, required?, numeric?, email?, "
    "pattern?, minLength?, maxLength?} | {kind: \"text\", text}]} "
    "(max 10, >=1 bound field, select needs >=2 options; input validates locally against "
    "required/pattern/minLength/maxLength/numeric/email; chat view on desk, always on mobile); "
    "scene {title?, fields: [{kind: \"slider\", bind, label, min, max, step?, value?}], "
    "elements: [{kind: rect|circle|line|text|polygon, x, y, w?, h?, r?, hue?, opacity?, label?, "
    "stroke?, fill?, rotation?, scale?, points?}]} "
    "(1-8 sliders, 1-40 elements; required: rect/line x,y,w,h; circle x,y,r; text x,y,label; "
    "polygon points [[x,y],...] 3-12 pairs; coords 0-100, hue 0-360, opacity 0-1, stroke 0.1-10, "
    "fill solid|none, rotation -360-360 degrees about the centre, scale 0.1-4; "
    "numeric fields may be \"{udtryk}\" over a bind name); "
    "html {title?, html} — `html` is the FRAGMENT only: no doctype, no <html>, "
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
                "key figures, compact key/value facts, progress bars, a sortable table, "
                "an inline chart, a hierarchy tree, a code excerpt or diff, a quote, "
                "actionable choices, a local slider/form/scene, or a custom HTML fragment. "
                "Use compose for a report with complementary parts: one conclusion, then evidence in reading order. "
                "Use a table for exact values; label units, sources and missing data. Never invent data. "
                "Keep trivial conversation as prose; do not decorate or duplicate an answer. "
                "It returns prose, one native jarvis-ui surface, or one drawing tool — with the reason. "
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
                            "compose",
                            "catalog",
                            "compare",
                            "sequence",
                            "scan_numbers",
                            "choose",
                            "locate",
                            "warn",
                            "facts",
                            "progress",
                            "quote",
                            "code",
                            "table",
                            "chart",
                            "tree",
                            "diff",
                            "control",
                            "form",
                            "gauge",
                            "heatmap",
                            "board",
                            "checklist",
                            "searchtable",
                            "calendar",
                            "network",
                            "map",
                            "sparkline",
                            "statdelta",
                            "emptystate",
                            "citation",
                            "followup",
                            "agenda",
                            "mapview",
                            "image",
                            "lottie",
                            "youtube",
                            "carousel",
                            "icon",
                            "badge",
                            "list",
                            "flashcard",
                            "tooltip",
                            "popover",
                            "numbers",
                            "flow",
                            "interactive",
                            "adjust",
                            "html",
                        ],
                        "description": (
                            "compose = complementary parts in one answer using box or tabs; supply indhold. "
                            "catalog = read available types or a single schema via fladetype; no rendering. "
                            "none = a plain answer needs no surface. "
                            "compare = 2-4 alternatives on >=2 shared axes (comparison). "
                            "sequence = >=3 ordered steps (timeline). "
                            "scan_numbers = 3-8 independent key figures (stats). "
                            "choose = 2-6 actionable options sent back as prompts (choices). "
                            "locate = a concrete place (location). "
                            "warn = exactly one risk or decision (callout). "
                            "facts = 2-12 compact key/value facts on tight rows (keyvalue). "
                            "progress = 1-8 completion or capacity bars against a max (progress). "
                            "quote = a highlighted quote with optional source/link (quote). "
                            "code = a code excerpt tied to a concrete file path and line numbers (code). "
                            "table = >=2 structured rows the reader benefits from sorting locally (table). "
                            "chart = inline SVG line/bar chart from >=2 numbers you already have, no tool call (chart). "
                            "tree = >=2 hierarchical directory/module nodes with depth indentation (tree). "
                            "diff = before/after line diff on code or text (diff). "
                            "control = local numeric slider(s) updating calculated text without server round-trip (control). "
                            "form = local interactive slider/select/toggle form updating text without server round-trip (form). "
                            "gauge = 1-4 radial meters: one number against a limit (gauge). "
                            "heatmap = grid of numbers across time (heatmap). "
                            "board = kanban columns with cards (board). "
                            "checklist = items the reader can tick off locally (checklist). "
                            "searchtable = table with a local search field (searchtable). "
                            "calendar = month grid with marked days (calendar). "
                            "network = nodes and edges drawn as a graph (network). "
                            "map = several places, each opening in a map (map). "
                            "sparkline = 1-6 tight number series with a trend line, no axes (sparkline). "
                            "statdelta = 1-8 key figures with a direction and delta (statdelta). "
                            "emptystate = explains empty data, or a skeleton while loading (emptystate). "
                            "citation = numbered sources behind the claims (citation). "
                            "followup = 2-6 clickable next steps (followup). "
                            "agenda = schedule with clock times (agenda). "
                            "mapview = positioned points and an optional route (mapview). "
                            "image = a picture with a source and a caption (image). "
                            "carousel = 1-12 cards the reader steps through (carousel). "
                            "icon = one icon from the closed name list (icon). "
                            "badge = 1-8 short status tags (badge). "
                            "list = 2-24 points with optional detail (list). "
                            "flashcard = one card the reader flips to see the back (flashcard). "
                            "tooltip = a short explanation behind a label (tooltip). "
                            "popover = a panel opened by a label (popover). "
                            "numbers = complex chart needing matplotlib drawing tool (vis_graf). "
                            "flow = architecture/process diagram needing Mermaid tool (render_mermaid). "
                            "adjust = a FIGURE whose shape, size or colour is driven by a slider the reader moves "
                            "— rendered locally, no server round-trip, use this whenever the answer IS the geometry (scene). "
                            "interactive = a full custom DATA widget via vis_widget — never for a drawn figure. "
                            "html = free HTML/CSS fragment wrapped server-side with CSP (html)."
                        ),
                    },
                    "fladetype": {
                        "type": "string",
                        "description": "For catalog only: optional surface type whose fields you need.",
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
                        "description": (
                            "Known fields of the chosen type; optional catalog+fladetype returns its full schema. "
                            "No discovery call needed when you already know the fields. "
                            "compose: {type?: box|tabs, title?, retning?: grid|kolonne|raekke, "
                            "children?: [typed surfaces], layout?: {columns: 1|2|3, spans?: [integer]}, "
                            "tabs?: [{label, children: [typed surfaces]}]}. "
                            "box: 2-8 children; tabs: 2-5 tabs, each 1-8 children; max depth 3, 40 nodes, "
                            "20000 chars; no html or tool nodes. layout requires grid, "
                            "spans match children and are 1..columns. "
                            "stats {title?, items:[{label,value:string,detail?}]}; "
                            "chart {title?,kind?:line|bar,xLabels?:[string],series:[{name?,values:[number]}]}; "
                            "table {title?,columns:[string],rows:[[string]]}. "
                            "Use measured data, units and sources; never invent missing values."
                        ),
                    },
                },
                "required": ["opgave"],
            },
        },
    },
]
