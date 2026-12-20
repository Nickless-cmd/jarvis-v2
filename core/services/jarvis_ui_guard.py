"""Normaliserer og validerer ``jarvis-ui``-blokke FØR de når chatten.

Baggrund (målt 24/10-2026, Bjørn): tre svar i træk fejlede i chatview, og
årsagen var ikke rendereren. To forskellige fejl, begge i MIN tekst:

1. id 220068 (21:43): ``],"}"`` hvor der skulle stå ``]}`` — ugyldig JSON.
   Parserens fejl: ``Expecting ':' delimiter: line 1 column 265``.
2. id 220247 (22:02): JSON'en var gyldig (2 kolonner, 4 rækker, alle
   ``values`` 2 lange), men den stod på SAMME LINJE som fence-markøren:
   ```` ```jarvis-ui {"type":… ````. I CommonMark bliver hele resten af
   linjen en del af info-stringen, så rendereren ser ikke sproget
   ``jarvis-ui`` — og blokken falder tilbage til rå kode.

Fejl nummer to er den farligste, fordi JSON'en er korrekt: enhver validering
der kun kigger på dataene siger «OK», mens brugeren ser rå tekst.

Derfor normaliserer dette modul FORMEN først (JSON på sin egen linje, lukke-
fence på sin egen linje), derefter retter det de entydige JSON-fejl, og
derefter validerer det. Rækkefølgen er ikke tilfældig: en validering der
kører før normaliseringen kan ikke se fejl nummer to.

Reparationerne er bevidst smalle. Kun mønstre der ALDRIG er gyldig JSON
rettes — ``],"}"``, dobbelt komma, trailing komma før ``}``/``]``. Alt andet
lader vi stå: en vagt der gætter forkert og «reparerer» ødelægger et svar der
var i orden, og det er værre end den fejl den skulle fange.

Fail-open overalt: enhver fejl her må aldrig påvirke et svar.
"""

from __future__ import annotations

import json
import logging
import math
import re
from collections.abc import Mapping

from core.services.flade_layout import layout_error, strict_descendants
from core.services.flade_guard_incidents import _registrér  # compatibility re-export

logger = logging.getLogger(__name__)

_FENCE_OPEN = re.compile(r"```jarvis-ui[ \t]*")
#: Et helt fence-område, uanset om JSON'en står på markørens linje.
_FENCE_BLOK = re.compile(r"```jarvis-ui[ \t]*(.*?)```", re.S)
#: En bar ``jarvis-ui {…}`` UDEN fence. Målt 25/10-2026: den form renderes som
#: rå tekst, og ``normalisér`` ser den slet ikke — den leder efter fence-markøren.
#: Mønstret er grådigt frem til den sidste ``}`` på linjen, fordi JSON'en kan
#: indeholde ``}`` i sine egne objekter.
_BAR_BLOK = re.compile(r"(?<!`)jarvis-ui[ \t]*(\{.*\})[ \t]*$", re.M)
#: Linjestarts-markører for en bar ``jarvis-ui``-blok uden ```-hegn (enkeltlinje
#: eller flerlinje). Linjestart forhindrer falske positiver i almindelig prosa
#: der nævner ``jarvis-ui {...}`` midt i en sætning.
_BAR_START_SAMME_LINJE = re.compile(r"^[ \t]*jarvis-ui[ \t]*(\{.*)$")
_BAR_START_KUN_NAVN = re.compile(r"^[ \t]*jarvis-ui[ \t]*$")
_JSON_FORTSAET_LIT = re.compile(
    r"^(?:-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null)[ \t]*[,\]\}]?[ \t]*$"
)
_REF = re.compile(
    r"^\{ref:(?P<tool>[A-Za-z0-9_-]+)\.(?P<sti>[^{}]+)\}$"
)

#: Mønstre der aldrig kan være gyldig JSON. Hver reparation er smal og entydig.
_REPARATIONER: tuple[tuple[re.Pattern[str], str], ...] = (
    # `],"}"` → `]}` — den målte fejl fra 220068 (citationstegn efter komma).
    (re.compile(r'\]\s*,\s*"\s*\}'), "]}"),
    # `},"}` → `}}` — samme fejl på objekt-niveau.
    (re.compile(r'\}\s*,\s*"\s*\}'), "}}"),
    # `,]` og `,}` — trailing komma.
    (re.compile(r",\s*\]"), "]"),
    (re.compile(r",\s*\}"), "}"),
    # `,,` — dobbelt komma.
    (re.compile(r",\s*,"), ","),
)

#: Hvad en uoprettelig blok erstattes med. Målt 24/10-2026: en degraderet blok
#: blev tidligere dumpet som ` ```text ` med rå JSON, så læseren så `]` og `]}`
#: uden at vide hvad det var. En flade der ikke kan parses skal ikke ligne en
#: flade — men den skal heller ikke ligne en fejl i systemet.
_DEGRADERET = "*(en flade kunne ikke vises — dataene passede ikke sammen)*"

#: Hvad en manglende celle udfyldes med. Målt 24/10-2026: den var en stille
#: ``—``, så en tabel med tre kolonner og to values SÅ komplet ud mens tredje
#: kolonne var tom hele vejen ned. En tavs fejl kan hverken ses eller rettes,
#: så markøren siger nu hvad den er.
_MANGLER = "— (mangler)"

from core.services.jarvis_ui_scene import (  # compatibility re-exports
    _endeligt_tal,
    _SCENE_MAX_FELTER,
    _SCENE_MAX_ELEMENTER,
    _SCENE_KINDS,
    _SCENE_GEOMETRI,
    _SCENE_NYE_TAL,
    _SCENE_FYLD,
    _SCENE_MIN_PUNKTER,
    _SCENE_MAX_PUNKTER,
    _scene_tal,
    _scene_tilstande,
    _scene_tilstand_tekst,
    _scene_maal,
    _scene_punkter,
)


#: Lofterne for de typer der bærer børn. De SKAL stå her og ikke kun i
#: rendereren: guarden erklærer en flade «ok» hvis den ikke kender loftet, og
#: så klipper klienten børnene væk uden at nogen ser det. Tallene er de samme
#: som `BOX_MAX_DYBDE` / `BOX_MAX_BOERN` i desk og mobil.
_BOX_MAX_DYBDE = 3
_BOX_MAX_BOERN = 8
#: Lofter for anden bølge (14/11-2026). Sat efter hvad der kan LÆSES, ikke
#: efter hvad der kan sendes: en tabel på 40 kolonner er ikke en flade, den er
#: et regneark presset ind i en samtale.
_TABLE_MAX_KOLONNER = 12
_TABLE_MAX_RAEKKER = 100
_CHART_MAX_SERIER = 4
_CHART_MAX_PUNKTER = 40
#: Hvor mange felter `control` og `form` viser. Tallene er de samme som
#: `list(raw.fields, 8)` / `list(raw.fields, 10)` i desk og mobil.
_CONTROL_MAX_FELTER = 8
_FORM_MAX_FELTER = 10
_TREE_MAX_DYBDE = 8
#: Tredje bølge (19/12-2026): gauge · heatmap · board. Tallene er de samme som
#: `GAUGE_MAX_ITEMS` m.fl. i desk og mobil — en guard der ikke kender loftet
#: erklærer fladen «ok» og lader klienten klippe uden at nogen ser det.
_GAUGE_MAX_ITEMS = 4
_HEATMAP_MAX_RAEKKER = 12
_HEATMAP_MAX_KOLONNER = 24
_BOARD_MAX_KOLONNER = 5
_BOARD_MAX_POSTER = 20
#: Fjerde bølge (19/12-2026): tjekliste · tabelsøgning · kalendergitter ·
#: netværksgraf · kort med flere punkter. Samme krav som de tre foregående:
#: loftet her og i klienten er det samme tal.
_CHECKLIST_MAX_ITEMS = 12
_SEARCHTABLE_MAX_KOLONNER = 12
_SEARCHTABLE_MAX_RAEKKER = 100
_CALENDAR_MAX_MARKS = 31
_NETWORK_MAX_NODER = 12
_NETWORK_MAX_KANTER = 20
_MAP_MAX_PUNKTER = 8
#: Femte bølge (19/12-2026): gnistlinje · tal med retning · tom-tilstand ·
#: kilder · næste skridt · dagsorden · kortvisning med rute. Samme krav som
#: bølgerne før: loftet her og i klienten er det samme tal.
_SPARKLINE_MAX_ITEMS = 6
_SPARKLINE_MAX_PUNKTER = 30
_STATDELTA_MAX_ITEMS = 8
_CITATION_MAX_ITEMS = 12
_FOLLOWUP_MAX_ITEMS = 6
_AGENDA_MAX_ITEMS = 12
_MAPVIEW_MAX_PUNKTER = 8
_MAPVIEW_MAX_RUTE = 8

_IMAGE_MAX_SRC = 2000
_CAROUSEL_MAX_ITEMS = 12
_BADGE_MAX_ITEMS = 8
_LIST_MAX_ITEMS = 24
# Lukket ikon-vokabular — samme 16 navne i desk og mobil. Et frit navn ville
# vaere et navn rendereren ikke kender, og saa tegnes intet.
_ICON_NAVNE = frozenset({
    "check", "alert", "info", "star", "flag", "clock", "user", "folder",
    "file", "link", "pin", "heart", "bolt", "shield", "book", "mail",
})


from core.services.jarvis_ui_format import (  # compatibility re-exports
    _normaliser_form, _reparer_json, _ret_laengder,
)


def _tekst(vaerdi: object) -> str:
    """Spejl rendererens ``text()``: kun strenge, trimmet, tom = falsk."""
    return vaerdi.strip() if isinstance(vaerdi, str) else ""


from core.services.jarvis_ui_control import (  # compatibility re-exports
    _NAVN,
    _sti_dele,
    _er_skalar,
    KONTROL_MAX_DYBDE,
    KONTROL_MAX_LISTE,
    KONTROL_MAX_TEGN,
    _KONTROL_TAG,
    _EACH,
    _UDTRYK_TOKEN,
    _KontrolFejl,
    _er_tal,
    _sandhed,
    _er_each_element,
    _indsaet_element,
    _skalar_tekst,
    _tokens,
    _eval_udtryk,
    _slaa_op,
    _pars_kontrol,
    _udfold_noder,
    udfold_kontrol,
    _udfold_indhold,
)


# Reference binding is extracted to keep this guard below the Boy Scout limit.
from core.services.jarvis_ui_binding import (
    _NY_REF_FORM, _oversaet_bind_fejl, _bind_vedvarende, _bind_refs,
)


def _bind_indhold(
    tekst: str,
    *,
    tool_results: Mapping[str, object] | None,
    run_id: str,
) -> tuple[str, list[str]]:
    """Lag 1 (``{ref:…}``) og derefter lag 2 (``{#each}``/``{#if}``)."""
    bundet, fejl = _bind_refs(tekst, tool_results=tool_results, run_id=run_id)
    if fejl:
        return tekst, fejl
    udfoldet, fejl = _udfold_indhold(bundet)
    if fejl:
        return tekst, fejl
    return udfoldet, []


def _liste(vaerdi: object, maks: int) -> list[dict]:
    """Spejl rendererens ``list()``: kun objekter, afkortet til ``maks``."""
    if not isinstance(vaerdi, list):
        return []
    return [x for x in vaerdi if isinstance(x, dict) and not isinstance(x, list)][:maks]


def _er_pakket_dokument(html: str) -> bool:
    """Er dette allerede et komplet dokument fra ``widget_dokument.pak``?

    (2/12-2026) Normaliseringen pakker ``html``-fragmenter på vejen ud. Kører
    den to gange på samme tekst — fx når porten har bygget blokken og svaret
    derefter normaliseres — ser anden kørsel sit eget output, og ``pak()``
    afviser ``<!doctype>``. Målt konsekvens: 2.769 tegn blev til 86, altså en
    tom ``_DEGRADERET`` hvor der var en færdig flade.

    Reglen (strammet 3/12-2026): kun et dokument der begynder med serverens EGET
    hoved inkl. CSP er pakket og står urørt. Før gjaldt «starter med doctype
    eller har <html>» — og det kan en model selv skrive, så et dokument uden CSP
    slap forbi pakningen med netværk åbent (målt). Et fremmed dokument går nu
    til ``pak()``, der afviser det, og blokken erklæres død.
    """
    from core.services.widget_dokument import er_vores_pakning

    return er_vores_pakning(html)


def _kendte_vaerktoejsnavne() -> set[str]:
    """Navnene på de definerede værktøjer. Registrerede pilot-værktøjer bor uden for de statiske definitioner."""
    from core.tools.simple_tools_definitions import TOOL_DEFINITIONS
    from core.services.tool_presentation_registry import REGISTRY
    kendte = {d.get("function", {}).get("name") for d in TOOL_DEFINITIONS if isinstance(d, dict)}
    return kendte | set(REGISTRY)


def _tool_findes(navn: str) -> bool | None:
    """True/False når værktøjsnavnet kan afgøres mod de definerede værktøjer, None ved opslagsfejl."""
    try:
        kendte = _kendte_vaerktoejsnavne()
    except Exception:  # noqa: BLE001 — opslagsfejl betyder «kan ikke afgøres»; None lader guarden bevare blokken
        return None
    return navn in kendte


def _diagnosticér(data: dict, dybde: int = 1) -> tuple[str, list[str]]:
    """Afgør om rendereren viser blokken. Returnerer (niveau, fejl).

    ``dybde`` tælles kun for de typer der bærer børn (``box``, ``tabs``).
    Rendereren afviser en box dybere end 3; guarden skal måle det samme tal,
    ellers erklærer den en flade «ok» som klienten returnerer ``null`` for.

    Niveau er ``"ok"``, ``"delvis"`` (nogle elementer filtreres væk, resten
    vises) eller ``"død"`` (rendereren returnerer ``null`` — intet vises).

    Skemaet er læst fra ``parseNativeRichSpec`` i både desk og mobil
    (identiske, verificeret 25/10-2026). Grænsen mellem ``delvis`` og ``død``
    er vigtig: en død blok skal degraderes, fordi brugeren ellers ser
    ingenting; en delvis blok skal BEVARES, fordi resten faktisk er læsbar —
    men tabet skal logges, så det kan rettes.
    """
    typ = _tekst(data.get("type"))
    fejl: list[str] = []

    if typ == "callout":
        if not (_tekst(data.get("title")) or _tekst(data.get("body"))):
            return "død", ["callout mangler både title og body"]
        return "ok", fejl

    if typ == "stats":
        alle = data.get("items") if isinstance(data.get("items"), list) else []
        brugbare = [x for x in alle if _tekst(x.get("label")) and _tekst(x.get("value"))]
        for i, x in enumerate(alle):
            if not isinstance(x, dict):
                fejl.append(f"stats item {i} er ikke et objekt")
            elif not _tekst(x.get("label")):
                fejl.append(f"stats item {i} mangler label")
            elif not _tekst(x.get("value")):
                fejl.append(f"stats item {i} mangler value")
        if not brugbare:
            return "død", fejl or ["stats har ingen brugbare items"]
        if len(alle) > 8:
            fejl.append(f"stats har {len(alle)} items, kun 8 vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "timeline":
        alle = data.get("items") if isinstance(data.get("items"), list) else []
        brugbare = [x for x in alle if _tekst(x.get("title"))]
        for i, x in enumerate(alle):
            if not isinstance(x, dict):
                fejl.append(f"timeline item {i} er ikke et objekt")
            elif not _tekst(x.get("title")):
                fejl.append(f"timeline item {i} mangler title")
        if not brugbare:
            return "død", fejl or ["timeline har ingen brugbare items"]
        if len(alle) > 12:
            fejl.append(f"timeline har {len(alle)} items, kun 12 vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "comparison":
        raa_kolonner = data.get("columns") if isinstance(data.get("columns"), list) else []
        kolonner = [k for k in (_tekst(k) for k in raa_kolonner) if k]
        alle = data.get("rows") if isinstance(data.get("rows"), list) else []
        if len(kolonner) < 2:
            return "død", [f"comparison har {len(kolonner)} brugbare kolonner, mindst 2 kræves"]
        brugbare = 0
        for i, r in enumerate(alle):
            if not isinstance(r, dict):
                fejl.append(f"række {i} er ikke et objekt")
                continue
            vaerdier = r.get("values") if isinstance(r.get("values"), list) else []
            if not _tekst(r.get("label")):
                fejl.append(f"række {i} mangler label")
            elif len(vaerdier) != len(kolonner):
                fejl.append(
                    f"række {i} har {len(vaerdier)} values til {len(kolonner)} kolonner"
                )
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["comparison har ingen brugbare rækker"]
        if len(kolonner) > 4:
            fejl.append(f"comparison har {len(kolonner)} kolonner, kun 4 vises")
        if len(alle) > 12:
            fejl.append(f"comparison har {len(alle)} rækker, kun 12 vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "choices":
        alle = data.get("options") if isinstance(data.get("options"), list) else []
        brugbare = [x for x in alle if _tekst(x.get("label")) and _tekst(x.get("prompt"))]
        for i, x in enumerate(alle):
            if not isinstance(x, dict):
                fejl.append(f"choices option {i} er ikke et objekt")
            elif not _tekst(x.get("label")):
                fejl.append(f"choices option {i} mangler label")
            elif not _tekst(x.get("prompt")):
                fejl.append(f"choices option {i} mangler prompt")
        if not brugbare:
            return "død", fejl or ["choices har ingen brugbare options"]
        if len(alle) > 6:
            fejl.append(f"choices har {len(alle)} options, kun 6 vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "tool":
        # Handlende chat-flade (14/11-2026). Guarden skal kende formen FØR
        # korrektionen ser den; ellers omskriver den en gyldig handling som en
        # ukendt flade bag modellens ryg. `arguments` er bevidst et objekt:
        # tool-gaten validerer det konkrete skema ved udførelse.
        if not _tekst(data.get("tool")):
            return "død", ["tool-flade mangler tool"]
        if not _tekst(data.get("label")):
            return "død", ["tool-flade mangler label"]
        if not isinstance(data.get("arguments"), dict):
            return "død", ["tool-flade arguments er ikke et objekt"]
        # Render-tid-afvisning (acceptscenarie 18): en knap til et værktøj der
        # ikke findes er opfundet UI. Opslagsfejl afviser ikke (kan ikke afgøres).
        if _tool_findes(_tekst(data.get("tool"))) is False:
            return "død", [f"tool-flade peger på utilgængeligt værktøj: {_tekst(data.get('tool'))[:60]}"]
        return "ok", fejl

    if typ == "control":
        # (14/11-2026) Den FØRSTE flade med lokal state: en slider der rykker
        # uden at et modelkald går ud. Grenen her er ikke kosmetisk.
        #
        # Uden den faldt typen til «ukendt flade-type» nedenfor, og dét er ikke
        # en harmløs degradering: `visible_runs.py` kæder fejl -> `korriger_flader`
        # (ET HELT MODELKALD) -> normalisér. Korrektionsmodellen ville omskrive
        # en gyldig slider til `choices` — teknisk gyldigt, derfor accepteret.
        # Funktionen forsvinder, fladen ser rigtig ud, og intet i loggen siger
        # det. Det er præcis den slags tavse tab denne fil findes for at fange.
        alle = data.get("fields") if isinstance(data.get("fields"), list) else []
        # MÅLT 4/12-2026: guarden talte ALLE felter da den afgjorde om der var
        # state, men rendereren klipper til 8 FØRST (`list(raw.fields, 8)`) og
        # kræver slideren blandt de overlevende. En slider som felt 9 gav
        # derfor «delvis» her og `null` i klienten — grøn vagt, død flade.
        # Guarden skal måle det samme som rendereren: kun de synlige felter.
        synlige = alle[:_CONTROL_MAX_FELTER]
        brugbare = 0
        # MÅLT 14/11-2026: guarden talte tekstfelter som «brugbare», men BEGGE
        # renderere kræver mindst én slider (`fields.some(f => f.kind ===
        # 'slider')`) — uden et `bind` er der ingen lokal state at justere.
        # En flade med kun tekst blev derfor erklæret «ok» her og returneret
        # som `null` i klienten: grøn vagt, død flade. Guarden skal måle det
        # samme som rendereren, ellers vogter den ingenting.
        har_slider = False
        for i, x in enumerate(synlige):
            if not isinstance(x, dict):
                fejl.append(f"control felt {i} er ikke et objekt")
                continue
            if _tekst(x.get("kind")) == "text":
                if _tekst(x.get("text")):
                    brugbare += 1
                else:
                    fejl.append(f"control felt {i} er text uden text")
                continue
            bind = _tekst(x.get("bind"))
            label = _tekst(x.get("label"))
            min_v, max_v = x.get("min"), x.get("max")
            if not bind:
                fejl.append(f"control felt {i} mangler bind")
            elif not label:
                fejl.append(f"control felt {i} mangler label")
            elif not (_endeligt_tal(min_v) and _endeligt_tal(max_v)) or max_v <= min_v:
                # Et ulovligt interval er en død slider: håndtaget kan ikke
                # trækkes, og `value={NaN}` giver en tavs tom kontrol.
                fejl.append(f"control felt {i} har ulovligt interval")
            else:
                brugbare += 1
                har_slider = True
        if not brugbare:
            return "død", fejl or ["control har ingen brugbare felter"]
        if not har_slider:
            # Er der en slider, men uden for det rendereren viser? Så er fladen
            # død i klienten uanset hvad guarden ellers synes, og beskeden skal
            # pege på loftet frem for at lyve om at der slet ingen slider er.
            udenfor = any(
                isinstance(x, dict)
                and _tekst(x.get("kind")) != "text"
                and _tekst(x.get("bind"))
                and _tekst(x.get("label"))
                and _endeligt_tal(x.get("min"))
                and _endeligt_tal(x.get("max"))
                and x["max"] > x["min"]
                for x in alle[_CONTROL_MAX_FELTER:]
            )
            if udenfor:
                return "død", fejl + [
                    f"control har {len(alle)} felter; slideren ligger uden for de "
                    f"{_CONTROL_MAX_FELTER} der vises — fladen ville være tom"
                ]
            return "død", fejl + ["control har ingen slider — uden bind er der ingen lokal state"]
        if len(alle) > _CONTROL_MAX_FELTER:
            fejl.append(f"control har {len(alle)} felter, kun {_CONTROL_MAX_FELTER} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "scene":
        # (2/12-2026) FRI GEOMETRI — den første flade hvor ÉN lokal tilstand
        # driver fire projektioner samtidigt: tekst, beregning, visuel egenskab
        # og placering. `control` kunne interpolere i tekst; her flyttes selve
        # formen. Det er den kapabilitet der ikke fandtes: målt 2/12-2026 havde
        # denne fil nul x/y/width/height-felter, og den eneste geometri i
        # rendereren lå hårdkodet inde i `chart`, beregnet fra datasættet.
        #
        # Serveren EVALUERER hvert udtryk med slidernes startværdi gennem
        # `_eval_udtryk` — samme evaluator som `{#if}`. Det er ikke kosmetisk:
        # en streng der ikke kan regnes ville ellers passere her og fejle tavst
        # i klienten. Det er præcis «grøn vagt, død flade»-fejlen som
        # `control`-kommentaren ovenfor blev skrevet for at fange.
        felter = data.get("fields") if isinstance(data.get("fields"), list) else []
        if len(felter) > _SCENE_MAX_FELTER:
            fejl.append(f"scene har {len(felter)} felter, kun {_SCENE_MAX_FELTER} vises")
        slidere: list[tuple[str, float, float, float]] = []
        brugbare_felter = 0
        for i, x in enumerate(felter):
            if not isinstance(x, dict):
                fejl.append(f"scene felt {i} er ikke et objekt")
                continue
            if _tekst(x.get("kind")) != "slider":
                # Kun en slider bærer tal-state. Et tekstfelt her ville se ud
                # som en kontrol uden at kunne flytte noget.
                fejl.append(f"scene felt {i} er ikke en slider")
                continue
            bind = _tekst(x.get("bind"))
            label = _tekst(x.get("label"))
            min_v, max_v = x.get("min"), x.get("max")
            if not bind:
                fejl.append(f"scene felt {i} mangler bind")
                continue
            if not label:
                fejl.append(f"scene felt {i} mangler label")
                continue
            if not (_endeligt_tal(min_v) and _endeligt_tal(max_v)) or max_v <= min_v:
                fejl.append(f"scene felt {i} har ulovligt interval")
                continue
            start = x.get("value")
            if not _endeligt_tal(start):
                start = min_v
            start_tal = min(max_v, max(min_v, start))
            slidere.append((bind, float(min_v), float(max_v), float(start_tal)))
            brugbare_felter += 1
        if not brugbare_felter:
            return "død", fejl or [
                "scene har ingen brugbare slider-felter — uden state er der intet at drive"
            ]

        # (2/12-2026, opfølgning) Guarden måler HELE det rum sliderne kan nå,
        # ikke kun startværdien. `{effekt * 2}` med max=100 giver 80 ved start
        # og 200 da brugeren trækker slideren i bund — en gyldig initialtilstand
        # er ikke bevis for en gyldig reaktiv tilstand.
        tilstande = _scene_tilstande(slidere)

        elementer = data.get("elements") if isinstance(data.get("elements"), list) else []
        if not elementer:
            return "død", fejl + ["scene har ingen elements"]
        if len(elementer) > _SCENE_MAX_ELEMENTER:
            fejl.append(
                f"scene har {len(elementer)} elementer, kun {_SCENE_MAX_ELEMENTER} vises"
            )
        brugbare_elementer = 0
        for i, el in enumerate(elementer[:_SCENE_MAX_ELEMENTER]):
            if not isinstance(el, dict):
                fejl.append(f"scene element {i} er ikke et objekt")
                continue
            art = _tekst(el.get("kind"))
            if art not in _SCENE_KINDS:
                fejl.append(f"scene element {i} har ukendt kind: {art or '(tom)'}")
                continue
            ok_el = True
            for felt in _SCENE_GEOMETRI[art]:
                grund = _scene_maal(el, felt, tilstande, lo=0.0, hi=100.0)
                if grund:
                    fejl.append(f"scene element {i} ({art}) {felt}: {grund}")
                    ok_el = False
            if art == "polygon":
                for grund in _scene_punkter(el, tilstande):
                    fejl.append(f"scene element {i} ({art}) {grund}")
                    ok_el = False
            fyld = el.get("fill")
            if fyld is not None and _tekst(fyld) not in _SCENE_FYLD:
                fejl.append(
                    f"scene element {i} ({art}) fill: {fyld!r} er ikke solid|none"
                )
                ok_el = False
            for felt, lav, hoej in (
                ("hue", 0.0, 360.0),
                ("opacity", 0.0, 1.0),
                *_SCENE_NYE_TAL,
            ):
                if el.get(felt) is None:
                    continue
                grund = _scene_maal(el, felt, tilstande, lo=lav, hi=hoej)
                if grund:
                    fejl.append(f"scene element {i} ({art}) {felt}: {grund}")
                    ok_el = False
            if art == "text" and not _tekst(el.get("label")):
                fejl.append(f"scene element {i} (text) mangler label")
                ok_el = False
            if ok_el:
                brugbare_elementer += 1
        if not brugbare_elementer:
            return "død", fejl or ["scene har ingen brugbare elementer"]
        return ("delvis" if fejl else "ok"), fejl

    if typ == "box":
        if problem := layout_error(data):
            return "død", [problem]
        if "layout" in data and not strict_descendants(data, dybde, _diagnosticér):
            return "død", ["layout har ugyldige efterkommere"]
        # (14/11-2026) Nesting landede i renderer og prompt, men IKKE her.
        # Målt: `_diagnosticér` faldt til «ukendt flade-type» for hver box, så
        # `_validér` sagde nej, blokken blev erstattet af `_DEGRADERET`, og
        # `fejl_i_flader` fyrede `korriger_flader` — et helt modelkald for en
        # flade der var korrekt skrevet. En guard der ikke kender en type er
        # ikke passiv: den ØDELÆGGER den.
        if dybde > _BOX_MAX_DYBDE:
            return "død", [f"box står i dybde {dybde}, højst {_BOX_MAX_DYBDE} tillades"]
        # `retning` (raekke|grid) er valgfri og rent visuel: guarden accepterer
        # feltet og afviser ALDRIG en box for en ukendt værdi — klienterne
        # falder selv tilbage til kolonne.
        born = data.get("children") if isinstance(data.get("children"), list) else []
        brugbare = 0
        for i, x in enumerate(born):
            if not isinstance(x, dict):
                fejl.append(f"box barn {i} er ikke et objekt")
                continue
            _n, _f = _diagnosticér(x, dybde + 1)
            if "layout" in data and _n != "ok":
                return "død", [f"layout barn {i} er ikke fuldt gyldigt"]
            if _n == "død":
                fejl.append(f"box barn {i} er dødt: {'; '.join(_f)[:120]}")
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["box har ingen brugbare børn"]
        if len(born) > _BOX_MAX_BOERN:
            fejl.append(f"box har {len(born)} børn, kun {_BOX_MAX_BOERN} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "tabs":
        # Faner bærer børn ligesom box, men viser ÉT barn ad gangen. Mindst to
        # faner: med én fane er der intet at skifte mellem, og fladen ville
        # være en box med en knap.
        alle = data.get("tabs") if isinstance(data.get("tabs"), list) else []
        if len(alle) < 2:
            return "død", [f"tabs har {len(alle)} faner, mindst 2 kræves"]
        brugbare = 0
        for i, x in enumerate(alle):
            if not isinstance(x, dict):
                fejl.append(f"tabs fane {i} er ikke et objekt")
                continue
            if not _tekst(x.get("label")):
                fejl.append(f"tabs fane {i} mangler label")
                continue
            born = x.get("children") if isinstance(x.get("children"), list) else []
            gyldige = 0
            for j, b in enumerate(born):
                if isinstance(b, dict) and _diagnosticér(b, dybde + 1)[0] != "død":
                    gyldige += 1
                elif not isinstance(b, dict):
                    fejl.append(f"tabs fane {i} barn {j} er ikke et objekt")
            if not gyldige:
                fejl.append(f"tabs fane {i} har ingen brugbare børn")
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["tabs har ingen brugbare faner"]
        if len(alle) > 5:
            fejl.append(f"tabs har {len(alle)} faner, kun 5 vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "keyvalue":
        # Kompakte fakta på rækker. Forskellen til `stats` er læseformen:
        # stats fremhæver få tal, keyvalue lister mange par tæt.
        alle = data.get("items") if isinstance(data.get("items"), list) else []
        brugbare = 0
        for i, x in enumerate(alle):
            if not isinstance(x, dict):
                fejl.append(f"keyvalue item {i} er ikke et objekt")
                continue
            if not (_tekst(x.get("key")) or _tekst(x.get("label"))):
                fejl.append(f"keyvalue item {i} mangler key/label")
            elif not _tekst(x.get("value")):
                fejl.append(f"keyvalue item {i} mangler value")
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["keyvalue har ingen brugbare items"]
        if len(alle) > 12:
            fejl.append(f"keyvalue har {len(alle)} items, kun 12 vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "progress":
        alle = data.get("items") if isinstance(data.get("items"), list) else []
        brugbare = 0
        for i, x in enumerate(alle):
            if not isinstance(x, dict):
                fejl.append(f"progress item {i} er ikke et objekt")
                continue
            maks = x.get("max")
            if not _tekst(x.get("label")):
                fejl.append(f"progress item {i} mangler label")
            elif not _endeligt_tal(x.get("value")):
                # Samme fælde som slideren: `NaN` er et tal for Python, men en
                # bredde på `NaN` giver en usynlig bjælke uden nogen fejl.
                fejl.append(f"progress item {i} mangler et gyldigt value")
            elif maks is not None and (not _endeligt_tal(maks) or maks <= 0):
                fejl.append(f"progress item {i} har ulovligt max")
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["progress har ingen brugbare items"]
        if len(alle) > 8:
            fejl.append(f"progress har {len(alle)} items, kun 8 vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "gauge":
        alle = data.get("items") if isinstance(data.get("items"), list) else []
        brugbare = 0
        for i, x in enumerate(alle):
            if not isinstance(x, dict):
                fejl.append(f"gauge item {i} er ikke et objekt")
                continue
            maks = x.get("max")
            if not _tekst(x.get("label")):
                fejl.append(f"gauge item {i} mangler label")
            elif not _endeligt_tal(x.get("value")):
                fejl.append(f"gauge item {i} mangler et gyldigt value")
            elif maks is not None and (not _endeligt_tal(maks) or maks <= 0):
                fejl.append(f"gauge item {i} har ulovligt max")
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["gauge har ingen brugbare items"]
        if len(alle) > _GAUGE_MAX_ITEMS:
            fejl.append(f"gauge har {len(alle)} items, kun {_GAUGE_MAX_ITEMS} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "heatmap":
        raekker = data.get("rows") if isinstance(data.get("rows"), list) else []
        if not raekker:
            return "død", ["heatmap mangler rows"]
        brugbare = 0
        for i, r in enumerate(raekker):
            if not isinstance(r, dict):
                fejl.append(f"heatmap række {i} er ikke et objekt")
                continue
            vaerdier = r.get("values") if isinstance(r.get("values"), list) else []
            if len(vaerdier) > _HEATMAP_MAX_KOLONNER:
                fejl.append(f"heatmap række {i} har {len(vaerdier)} kolonner, kun {_HEATMAP_MAX_KOLONNER} vises")
            if not _tekst(r.get("label")):
                fejl.append(f"heatmap række {i} mangler label")
            elif not any(_endeligt_tal(v) for v in vaerdier):
                fejl.append(f"heatmap række {i} har ingen gyldige tal")
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["heatmap har ingen brugbare rækker"]
        if len(raekker) > _HEATMAP_MAX_RAEKKER:
            fejl.append(f"heatmap har {len(raekker)} rækker, kun {_HEATMAP_MAX_RAEKKER} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "board":
        kolonner = data.get("columns") if isinstance(data.get("columns"), list) else []
        if not kolonner:
            return "død", ["board mangler columns"]
        brugbare = 0
        for i, k in enumerate(kolonner):
            if not isinstance(k, dict):
                fejl.append(f"board kolonne {i} er ikke et objekt")
                continue
            poster = k.get("items") if isinstance(k.get("items"), list) else []
            if not _tekst(k.get("label")):
                fejl.append(f"board kolonne {i} mangler label")
                continue
            gyldige = 0
            for j, p in enumerate(poster):
                if not isinstance(p, dict):
                    fejl.append(f"board kolonne {i} post {j} er ikke et objekt")
                elif not _tekst(p.get("title")):
                    fejl.append(f"board kolonne {i} post {j} mangler title")
                else:
                    gyldige += 1
            if len(poster) > _BOARD_MAX_POSTER:
                fejl.append(f"board kolonne {i} har {len(poster)} poster, kun {_BOARD_MAX_POSTER} vises")
            if poster and not gyldige:
                fejl.append(f"board kolonne {i} har ingen brugbare poster")
            else:
                brugbare += gyldige
        if not brugbare:
            return "død", fejl or ["board har ingen brugbare poster"]
        if len(kolonner) > _BOARD_MAX_KOLONNER:
            fejl.append(f"board har {len(kolonner)} kolonner, kun {_BOARD_MAX_KOLONNER} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "quote":
        if not _tekst(data.get("text")):
            return "død", ["quote mangler text"]
        return "ok", fejl

    if typ == "code":
        # Kodeblokken adskiller sig fra Markdown-fences ved at bære en STI, så
        # læseren ved hvor uddraget kommer fra. Uden indhold er den en tom ramme.
        if not _tekst(data.get("code")):
            return "død", ["code mangler code"]
        return "ok", fejl

    if typ == "table":
        # Sorterbar tabel. Forskellen til GFM-tabeller i prosa er ikke udseendet
        # men interaktionen: her kan læseren sortere efter en kolonne uden at
        # noget sendes afsted. Derfor er rækkerne en matrix, ikke færdige strenge.
        kolonner = data.get("columns") if isinstance(data.get("columns"), list) else []
        raekker = data.get("rows") if isinstance(data.get("rows"), list) else []
        if not kolonner:
            return "død", ["table mangler columns"]
        if not raekker:
            return "død", ["table mangler rows"]
        if not all(_tekst(k) for k in kolonner):
            fejl.append("table har en tom kolonne-titel")
        # En række med forkert længde ville forskubbe kolonnerne, så tal stod
        # under den forkerte overskrift — værre end at vise færre rækker.
        gode = 0
        for i, r in enumerate(raekker):
            if not isinstance(r, list):
                fejl.append(f"table række {i} er ikke en liste")
            elif len(r) != len(kolonner):
                fejl.append(f"table række {i} har {len(r)} celler, {len(kolonner)} kræves")
            else:
                gode += 1
        if not gode:
            return "død", fejl or ["table har ingen brugbare rækker"]
        if len(kolonner) > _TABLE_MAX_KOLONNER:
            fejl.append(f"table har {len(kolonner)} kolonner, kun {_TABLE_MAX_KOLONNER} vises")
        if len(raekker) > _TABLE_MAX_RAEKKER:
            fejl.append(f"table har {len(raekker)} rækker, kun {_TABLE_MAX_RAEKKER} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "checklist":
        alle = data.get("items") if isinstance(data.get("items"), list) else []
        brugbare = 0
        for i, x in enumerate(alle):
            if not isinstance(x, dict):
                fejl.append(f"checklist item {i} er ikke et objekt")
                continue
            if not _tekst(x.get("label")):
                fejl.append(f"checklist item {i} mangler label")
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["checklist har ingen brugbare items"]
        if len(alle) > _CHECKLIST_MAX_ITEMS:
            fejl.append(f"checklist har {len(alle)} items, kun {_CHECKLIST_MAX_ITEMS} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "searchtable":
        # Samme matrix-krav som `table` — forskellen er søgefeltet, ikke dataene.
        kolonner = data.get("columns") if isinstance(data.get("columns"), list) else []
        raekker = data.get("rows") if isinstance(data.get("rows"), list) else []
        if not kolonner:
            return "død", ["searchtable mangler columns"]
        if not raekker:
            return "død", ["searchtable mangler rows"]
        if not all(_tekst(k) for k in kolonner):
            fejl.append("searchtable har en tom kolonne-titel")
        gode = 0
        for i, r in enumerate(raekker):
            if not isinstance(r, list):
                fejl.append(f"searchtable række {i} er ikke en liste")
            elif len(r) != len(kolonner):
                fejl.append(f"searchtable række {i} har {len(r)} celler, {len(kolonner)} kræves")
            else:
                gode += 1
        if not gode:
            return "død", fejl or ["searchtable har ingen brugbare rækker"]
        if len(kolonner) > _SEARCHTABLE_MAX_KOLONNER:
            fejl.append(f"searchtable har {len(kolonner)} kolonner, kun {_SEARCHTABLE_MAX_KOLONNER} vises")
        if len(raekker) > _SEARCHTABLE_MAX_RAEKKER:
            fejl.append(f"searchtable har {len(raekker)} rækker, kun {_SEARCHTABLE_MAX_RAEKKER} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "calendar":
        aar = data.get("year")
        maaned = data.get("month")
        if not isinstance(aar, int) or isinstance(aar, bool) or not (1970 <= aar <= 2100):
            return "død", ["calendar mangler et gyldigt year (1970-2100)"]
        if not isinstance(maaned, int) or isinstance(maaned, bool) or not (1 <= maaned <= 12):
            return "død", ["calendar mangler et gyldigt month (1-12)"]
        marks = data.get("marks") if isinstance(data.get("marks"), list) else []
        brugbare = 0
        for i, m in enumerate(marks):
            if not isinstance(m, dict):
                fejl.append(f"calendar mark {i} er ikke et objekt")
                continue
            dag = m.get("day")
            if not isinstance(dag, int) or isinstance(dag, bool) or not (1 <= dag <= 31):
                fejl.append(f"calendar mark {i} mangler en gyldig day (1-31)")
            else:
                brugbare += 1
        if len(marks) > _CALENDAR_MAX_MARKS:
            fejl.append(f"calendar har {len(marks)} marks, kun {_CALENDAR_MAX_MARKS} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "network":
        noder = data.get("nodes") if isinstance(data.get("nodes"), list) else []
        kanter = data.get("edges") if isinstance(data.get("edges"), list) else []
        if not noder:
            return "død", ["network mangler nodes"]
        ids: set[str] = set()
        brugbare = 0
        for i, n in enumerate(noder):
            if not isinstance(n, dict):
                fejl.append(f"network node {i} er ikke et objekt")
                continue
            nid = _tekst(n.get("id"))
            if not nid:
                fejl.append(f"network node {i} mangler id")
            elif nid in ids:
                fejl.append(f"network node {i} gentager id «{nid}»")
            else:
                ids.add(nid)
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["network har ingen brugbare noder"]
        for i, e in enumerate(kanter):
            if not isinstance(e, dict):
                fejl.append(f"network edge {i} er ikke et objekt")
                continue
            fra, til = _tekst(e.get("from")), _tekst(e.get("to"))
            if not fra or not til:
                fejl.append(f"network edge {i} mangler from/to")
            elif fra not in ids or til not in ids:
                fejl.append(f"network edge {i} peger på et id der ikke findes")
        if len(noder) > _NETWORK_MAX_NODER:
            fejl.append(f"network har {len(noder)} noder, kun {_NETWORK_MAX_NODER} vises")
        if len(kanter) > _NETWORK_MAX_KANTER:
            fejl.append(f"network har {len(kanter)} kanter, kun {_NETWORK_MAX_KANTER} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "map":
        punkter = data.get("points") if isinstance(data.get("points"), list) else []
        if not punkter:
            return "død", ["map mangler points"]
        brugbare = 0
        for i, p in enumerate(punkter):
            if not isinstance(p, dict):
                fejl.append(f"map punkt {i} er ikke et objekt")
                continue
            if not _tekst(p.get("label")):
                fejl.append(f"map punkt {i} mangler label")
                continue
            lat, lon = p.get("latitude"), p.get("longitude")
            gyldig_lat = isinstance(lat, (int, float)) and not isinstance(lat, bool) and -90 <= lat <= 90
            gyldig_lon = isinstance(lon, (int, float)) and not isinstance(lon, bool) and -180 <= lon <= 180
            if not _tekst(p.get("address")) and not (gyldig_lat and gyldig_lon):
                fejl.append(f"map punkt {i} mangler address og gyldige koordinater")
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["map har ingen brugbare punkter"]
        if len(punkter) > _MAP_MAX_PUNKTER:
            fejl.append(f"map har {len(punkter)} punkter, kun {_MAP_MAX_PUNKTER} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "sparkline":
        # Tal med historie, uden akser: læseren skal se RETNINGEN, ikke aflæse
        # værdier. Derfor kræver hver række mindst to gyldige tal — ét tal er
        # ingen historie.
        items = data.get("items") if isinstance(data.get("items"), list) else []
        if not items:
            return "død", ["sparkline mangler items"]
        brugbare = 0
        for i, x in enumerate(items):
            if not isinstance(x, dict):
                fejl.append(f"sparkline item {i} er ikke et objekt")
                continue
            if not _tekst(x.get("label")):
                fejl.append(f"sparkline item {i} mangler label")
                continue
            vaerdier = x.get("values") if isinstance(x.get("values"), list) else []
            if len(vaerdier) > _SPARKLINE_MAX_PUNKTER:
                fejl.append(f"sparkline item {i} har {len(vaerdier)} punkter, kun {_SPARKLINE_MAX_PUNKTER} vises")
            if len([v for v in vaerdier if _endeligt_tal(v)]) < 2:
                fejl.append(f"sparkline item {i} har under 2 gyldige tal")
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["sparkline har ingen brugbare rækker"]
        if len(items) > _SPARKLINE_MAX_ITEMS:
            fejl.append(f"sparkline har {len(items)} items, kun {_SPARKLINE_MAX_ITEMS} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "statdelta":
        items = data.get("items") if isinstance(data.get("items"), list) else []
        if not items:
            return "død", ["statdelta mangler items"]
        brugbare = 0
        for i, x in enumerate(items):
            if not isinstance(x, dict):
                fejl.append(f"statdelta item {i} er ikke et objekt")
                continue
            if not _tekst(x.get("label")):
                fejl.append(f"statdelta item {i} mangler label")
            elif not (_tekst(x.get("value")) or _endeligt_tal(x.get("value"))):
                fejl.append(f"statdelta item {i} mangler value")
            else:
                brugbare += 1
            retning = x.get("direction")
            if retning not in (None, "", "up", "down", "flat"):
                fejl.append(f"statdelta item {i} har ukendt direction")
        if not brugbare:
            return "død", fejl or ["statdelta har ingen brugbare items"]
        if len(items) > _STATDELTA_MAX_ITEMS:
            fejl.append(f"statdelta har {len(items)} items, kun {_STATDELTA_MAX_ITEMS} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "emptystate":
        # Tom data må ikke ligne en fejl. Med `loading: true` tegner klienten
        # et skelett; uden viser den forklaringen. En tom flade uden tekst
        # ville være præcis den fejl den findes for at forhindre.
        if not (_tekst(data.get("title")) or _tekst(data.get("body"))):
            return "død", ["emptystate mangler title og body"]
        return "ok", []

    if typ == "citation":
        items = data.get("items") if isinstance(data.get("items"), list) else []
        if not items:
            return "død", ["citation mangler items"]
        brugbare = 0
        for i, x in enumerate(items):
            if not isinstance(x, dict):
                fejl.append(f"citation item {i} er ikke et objekt")
                continue
            if not _tekst(x.get("source")):
                fejl.append(f"citation item {i} mangler source")
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["citation har ingen brugbare kilder"]
        if len(items) > _CITATION_MAX_ITEMS:
            fejl.append(f"citation har {len(items)} items, kun {_CITATION_MAX_ITEMS} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "followup":
        items = data.get("items") if isinstance(data.get("items"), list) else []
        if not items:
            return "død", ["followup mangler items"]
        brugbare = 0
        for i, x in enumerate(items):
            if not isinstance(x, dict):
                fejl.append(f"followup item {i} er ikke et objekt")
                continue
            if not _tekst(x.get("label")):
                fejl.append(f"followup item {i} mangler label")
            elif not _tekst(x.get("prompt")):
                fejl.append(f"followup item {i} mangler prompt")
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["followup har ingen brugbare forslag"]
        if len(items) > _FOLLOWUP_MAX_ITEMS:
            fejl.append(f"followup har {len(items)} items, kun {_FOLLOWUP_MAX_ITEMS} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "agenda":
        items = data.get("items") if isinstance(data.get("items"), list) else []
        if not items:
            return "død", ["agenda mangler items"]
        brugbare = 0
        for i, x in enumerate(items):
            if not isinstance(x, dict):
                fejl.append(f"agenda item {i} er ikke et objekt")
                continue
            if not _tekst(x.get("time")):
                fejl.append(f"agenda item {i} mangler time")
            elif not _tekst(x.get("title")):
                fejl.append(f"agenda item {i} mangler title")
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["agenda har ingen brugbare punkter"]
        if len(items) > _AGENDA_MAX_ITEMS:
            fejl.append(f"agenda har {len(items)} punkter, kun {_AGENDA_MAX_ITEMS} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "mapview":
        # Forskellen til `map`: her TEGNES punkterne (lat/lon normaliseret i et
        # SVG-koordinatsystem), så hvert punkt skal have gyldige koordinater —
        # en adresse alene kan ikke placeres.
        punkter = data.get("points") if isinstance(data.get("points"), list) else []
        if not punkter:
            return "død", ["mapview mangler points"]
        brugbare = 0
        navne = set()
        for i, p in enumerate(punkter):
            if not isinstance(p, dict):
                fejl.append(f"mapview punkt {i} er ikke et objekt")
                continue
            lat, lon = p.get("latitude"), p.get("longitude")
            if not (_endeligt_tal(lat) and _endeligt_tal(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
                fejl.append(f"mapview punkt {i} mangler gyldige koordinater")
                continue
            label = _tekst(p.get("label"))
            if label:
                navne.add(label)
            brugbare += 1
        if not brugbare:
            return "død", fejl or ["mapview har ingen brugbare punkter"]
        if len(punkter) > _MAPVIEW_MAX_PUNKTER:
            fejl.append(f"mapview har {len(punkter)} punkter, kun {_MAPVIEW_MAX_PUNKTER} vises")
        rute = data.get("route") if isinstance(data.get("route"), list) else []
        if len(rute) > _MAPVIEW_MAX_RUTE:
            fejl.append(f"mapview rute har {len(rute)} punkter, kun {_MAPVIEW_MAX_RUTE} vises")
        for i, navn in enumerate(rute):
            if _tekst(navn) not in navne:
                fejl.append(f"mapview rute {i} peger på ukendt punkt")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "image":
        # `src` er en KILDE, ikke en sti: samme tilladte protokoller som
        # klientens `safeImageSrc` (relativ, https, raster-data-URL). En
        # file:- eller javascript:-streng er ikke et billede.
        src = _tekst(data.get("src"))
        if not src:
            return "død", ["image mangler src"]
        lav = src.lower()
        if lav.startswith(("http://", "file:", "blob:", "javascript:", "data:image/svg")):
            return "død", ["image src har en ikke-tilladt protokol"]
        if len(src) > _IMAGE_MAX_SRC:
            fejl.append(f"image src er {len(src)} tegn, kun {_IMAGE_MAX_SRC} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "carousel":
        items = data.get("items") if isinstance(data.get("items"), list) else []
        if not items:
            return "død", ["carousel mangler items"]
        brugbare = 0
        for i, x in enumerate(items):
            if not isinstance(x, dict):
                fejl.append(f"carousel item {i} er ikke et objekt")
                continue
            if not _tekst(x.get("label")):
                fejl.append(f"carousel item {i} mangler label")
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["carousel har ingen brugbare kort"]
        if len(items) > _CAROUSEL_MAX_ITEMS:
            fejl.append(f"carousel har {len(items)} items, kun {_CAROUSEL_MAX_ITEMS} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "icon":
        navn = _tekst(data.get("name"))
        if not navn:
            return "død", ["icon mangler name"]
        if navn not in _ICON_NAVNE:
            return "død", [f"icon har ukendt navn: {navn}"]
        return "ok", []

    if typ == "badge":
        items = data.get("items") if isinstance(data.get("items"), list) else []
        if not items:
            return "død", ["badge mangler items"]
        brugbare = 0
        for i, x in enumerate(items):
            if not isinstance(x, dict):
                fejl.append(f"badge item {i} er ikke et objekt")
                continue
            if not _tekst(x.get("label")):
                fejl.append(f"badge item {i} mangler label")
            else:
                brugbare += 1
            if x.get("tone") not in (None, "", "info", "success", "warning", "danger"):
                fejl.append(f"badge item {i} har ukendt tone")
        if not brugbare:
            return "død", fejl or ["badge har ingen brugbare mærkater"]
        if len(items) > _BADGE_MAX_ITEMS:
            fejl.append(f"badge har {len(items)} items, kun {_BADGE_MAX_ITEMS} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "list":
        items = data.get("items") if isinstance(data.get("items"), list) else []
        if not items:
            return "død", ["list mangler items"]
        brugbare = 0
        for i, x in enumerate(items):
            if not isinstance(x, dict):
                fejl.append(f"list item {i} er ikke et objekt")
                continue
            if not _tekst(x.get("label")):
                fejl.append(f"list item {i} mangler label")
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["list har ingen brugbare punkter"]
        if len(items) > _LIST_MAX_ITEMS:
            fejl.append(f"list har {len(items)} items, kun {_LIST_MAX_ITEMS} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "flashcard":
        if not _tekst(data.get("front")):
            return "død", ["flashcard mangler front"]
        if not _tekst(data.get("back")):
            return "død", ["flashcard mangler back"]
        return "ok", []

    if typ == "tooltip":
        if not _tekst(data.get("label")):
            return "død", ["tooltip mangler label"]
        if not _tekst(data.get("text")):
            return "død", ["tooltip mangler text"]
        return "ok", []

    if typ == "popover":
        if not _tekst(data.get("label")):
            return "død", ["popover mangler label"]
        if not _tekst(data.get("body")):
            return "død", ["popover mangler body"]
        return "ok", []

    if typ == "lottie":
        # En Lottie-animation er en JSON-fil, ikke et billede: samme
        # protokol-regel som `image`, men kilden skal pege på JSON.
        src = _tekst(data.get("src"))
        if not src:
            return "død", ["lottie mangler src"]
        lav = src.lower()
        if lav.startswith(("http://", "file:", "blob:", "javascript:", "data:image/svg")):
            return "død", ["lottie src har en ikke-tilladt protokol"]
        if len(src) > _IMAGE_MAX_SRC:
            fejl.append(f"lottie src er {len(src)} tegn, kun {_IMAGE_MAX_SRC} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "youtube":
        # STRAM ALLOWLIST: kun et 11-tegns video-id, aldrig en fri URL.
        # Id'et valideres mod YouTube's eget format og bygges til
        # youtube-nocookie.com/embed/<id> — én origin, ét id-format.
        vid = _tekst(data.get("video_id"))
        if not vid:
            return "død", ["youtube mangler video_id"]
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
            return "død", ["youtube video_id er ikke 11 gyldige tegn"]
        return "ok", []

    if typ == "chart":
        # En graf UDEN værktøjskald. `vis_graf` tegner et billede og koster et
        # run; denne type tegner inline fra data modellen allerede har. Det er
        # ikke den samme ting, og derfor er den ikke dubleret arbejde.
        # Ét kanonisk skema (1/12-2026): serien hedder `values`. `points`
        # accepteres som alias, så en model der skriver det ene ikke straffes —
        # samme alias som `maaling-over-tid` nedenfor.
        serier = data.get("series") if isinstance(data.get("series"), list) else []
        if not serier:
            return "død", ["chart mangler series"]
        brugbare = 0
        for i, s in enumerate(serier):
            if not isinstance(s, dict):
                fejl.append(f"chart serie {i} er ikke et objekt")
                continue
            vaerdier = s.get("values") if isinstance(s.get("values"), list) else (
                s.get("points") if isinstance(s.get("points"), list) else []
            )
            # Et punkt der ikke er et endeligt tal ville give en streg der
            # knækker usynligt: SVG tegner intet for NaN uden at fejle.
            if len(vaerdier) > _CHART_MAX_PUNKTER:
                fejl.append(f"chart serie {i} har {len(vaerdier)} punkter, kun {_CHART_MAX_PUNKTER} vises")
            if len([v for v in vaerdier if _endeligt_tal(v)]) < 2:
                fejl.append(f"chart serie {i} har under 2 gyldige tal")
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["chart har ingen brugbare serier"]
        if len(serier) > _CHART_MAX_SERIER:
            fejl.append(f"chart har {len(serier)} serier, kun {_CHART_MAX_SERIER} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "form":
        # Bygger videre på `control`s state-lag — samme `bind`, men flere
        # felt-typer: `select` (fast liste) og `toggle` (til/fra). Forskellen
        # til `choices` er stadig den samme: intet sendes afsted.
        felter = data.get("fields") if isinstance(data.get("fields"), list) else []
        if not felter:
            return "død", ["form mangler fields"]
        # MÅLT 4/12-2026: samme fejlform som `control`. Rendereren klipper til
        # 10 felter FØRST (`list(raw.fields, 10)`) og kræver det bundne felt
        # blandt de overlevende; guarden talte alle og sagde «delvis» for en
        # formular der blev `null` i klienten.
        synlige = felter[:_FORM_MAX_FELTER]
        bundne = 0
        for i, f in enumerate(synlige):
            if not isinstance(f, dict):
                fejl.append(f"form felt {i} er ikke et objekt")
                continue
            art = _tekst(f.get("kind"))
            if art == "text":
                if not _tekst(f.get("text")):
                    fejl.append(f"form felt {i} er text uden text")
                continue
            if not _tekst(f.get("bind")):
                fejl.append(f"form felt {i} mangler bind")
                continue
            if not _tekst(f.get("label")):
                fejl.append(f"form felt {i} mangler label")
                continue
            if art == "slider":
                min_v, max_v = f.get("min"), f.get("max")
                if not (_endeligt_tal(min_v) and _endeligt_tal(max_v)) or max_v <= min_v:
                    fejl.append(f"form felt {i} har ulovligt interval")
                    continue
            elif art == "select":
                valg = f.get("options") if isinstance(f.get("options"), list) else []
                if len([v for v in valg if _tekst(v)]) < 2:
                    fejl.append(f"form felt {i} har under 2 valgmuligheder")
                    continue
            elif art == "toggle":
                pass
            elif art == "input":
                # Arkitektur-gab 3 (19/12/2026): formen validerede intet.
                # `input` er det tekstfelt reglerne håndhæves på — guarden
                # afviser de regler den ikke selv kan efterprøve.
                regler: list[str] = []
                for flag in ("required", "numeric", "email"):
                    if flag in f and not isinstance(f.get(flag), bool):
                        regler.append(f"har {flag} der ikke er true/false")
                moenster = f.get("pattern")
                if moenster is not None:
                    if not isinstance(moenster, str) or not moenster or len(moenster) > 200:
                        regler.append("har et pattern der ikke er en tekst (max 200 tegn)")
                    else:
                        try:
                            re.compile(moenster)
                        except re.error:
                            regler.append("har et pattern der ikke er en gyldig regex")
                min_l, max_l = f.get("minLength"), f.get("maxLength")
                for navn, v in (("minLength", min_l), ("maxLength", max_l)):
                    if v is not None and (isinstance(v, bool) or not isinstance(v, int) or v < 0):
                        regler.append(f"har {navn} der ikke er et helt tal >= 0")
                if (
                    isinstance(min_l, int) and not isinstance(min_l, bool)
                    and isinstance(max_l, int) and not isinstance(max_l, bool)
                    and min_l > max_l
                ):
                    regler.append("har minLength større end maxLength")
                if "value" in f and not isinstance(f.get("value"), str):
                    regler.append("har en value der ikke er tekst")
                if regler:
                    fejl.append(f"form felt {i} " + "; ".join(regler))
                    continue
            else:
                fejl.append(f"form felt {i} har ukendt kind: {art or '(mangler)'}")
                continue
            bundne += 1
        if not bundne:
            # Samme præcisering som `control`: et bundet felt uden for loftet
            # giver en tom formular i klienten, og beskeden skal sige det.
            udenfor = any(
                isinstance(f, dict)
                and _tekst(f.get("kind")) not in ("text", "")
                and _tekst(f.get("bind"))
                for f in felter[_FORM_MAX_FELTER:]
            )
            if udenfor:
                return "død", fejl + [
                    f"form har {len(felter)} felter; det bundne felt ligger uden for de "
                    f"{_FORM_MAX_FELTER} der vises — fladen ville være tom"
                ]
            return "død", fejl or ["form har ingen brugbare felter"]
        if len(felter) > _FORM_MAX_FELTER:
            fejl.append(f"form har {len(felter)} felter, kun {_FORM_MAX_FELTER} vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "tree":
        # Mappestruktur som FLAD liste med `depth`, ikke indlejrede børn. Det er
        # et bevidst valg: en indlejret form ville kræve rekursion OG en
        # evaluator for at udlede indrykningen, og vi har netop undgået en
        # evaluator. `depth` gør formen eksplicit i data.
        items = data.get("items") if isinstance(data.get("items"), list) else []
        brugbare = 0
        for i, x in enumerate(items):
            if not isinstance(x, dict):
                fejl.append(f"tree item {i} er ikke et objekt")
                continue
            if not _tekst(x.get("name")):
                fejl.append(f"tree item {i} mangler name")
                continue
            d = x.get("depth")
            if d is not None and (not isinstance(d, int) or isinstance(d, bool) or d < 0 or d > _TREE_MAX_DYBDE):
                fejl.append(f"tree item {i} har ulovlig depth")
                continue
            brugbare += 1
        if not brugbare:
            return "død", fejl or ["tree har ingen brugbare items"]
        if len(items) > 60:
            fejl.append(f"tree har {len(items)} items, kun 60 vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "diff":
        # Genbruger `DiffView` i desk, som selv regner diffen med `lineDiff`.
        # Guarden skal derfor kun kræve at der ER to sider at sammenligne —
        # ikke selv forstå formatet.
        if not (_tekst(data.get("old")) or _tekst(data.get("new"))):
            return "død", ["diff mangler både old og new"]
        return "ok", fejl

    if typ == "leverance-status":
        # Katalogets første skabelon (14/11-2026): en TILSTAND pr. post, ikke et
        # forløb. `blokeret` er en førsteklasses tilstand med en årsag.
        #
        # Degraderingen er hele pointen her: parseren falder tilbage til
        # `naeste` for en ukendt status og viser posten uden `bevis`. Guarden
        # må derfor kun sige `delvis` — aldrig `død` — for de to fejl. Ellers
        # koster én tastefejl i ét felt hele fladen PLUS et modelkald for at
        # «rette» en flade der var korrekt skrevet.
        items = data.get("items") if isinstance(data.get("items"), list) else []
        gyldige = {"leveret", "igang", "blokeret", "naeste"}
        brugbare = 0
        for i, x in enumerate(items):
            if not isinstance(x, dict):
                fejl.append(f"leverance-status item {i} er ikke et objekt")
                continue
            if not _tekst(x.get("label")):
                fejl.append(f"leverance-status item {i} mangler label")
                continue
            st = _tekst(x.get("status"))
            if st and st not in gyldige:
                fejl.append(f"leverance-status item {i} har ukendt status: {st} (vises som naeste)")
            if not _tekst(x.get("bevis")):
                fejl.append(f"leverance-status item {i} mangler bevis")
            brugbare += 1
        if not brugbare:
            return "død", fejl or ["leverance-status har ingen brugbare items"]
        if len(items) > 12:
            fejl.append(f"leverance-status har {len(items)} items, kun 12 vises")
        return ("delvis" if fejl else "ok"), fejl

    if typ == "fil-diff":
        # Skabelon-alias (14/11-2026): navnet er genvejen, formen er `diff`s.
        # Guarden udfolder derfor til den primitive type i stedet for at
        # duplikere reglerne — ellers ville de to kunne drive fra hinanden, og
        # en flade der er korrekt som `diff` kunne blive «død» som `fil-diff`.
        if not (_tekst(data.get("old")) or _tekst(data.get("new"))):
            return "død", ["fil-diff mangler både old og new"]
        return "ok", fejl

    if typ == "maaling-over-tid":
        # Alias for `chart`. `points` er aliasets navn for `values`; begge
        # accepteres, så en model der skriver den ene ikke straffes for det.
        serier = data.get("series") if isinstance(data.get("series"), list) else []
        if not serier:
            return "død", ["maaling-over-tid mangler series"]
        brugbare = 0
        for i, s in enumerate(serier):
            if not isinstance(s, dict):
                fejl.append(f"maaling-over-tid serie {i} er ikke et objekt")
                continue
            vaerdier = s.get("values") if isinstance(s.get("values"), list) else (
                s.get("points") if isinstance(s.get("points"), list) else []
            )
            if len(vaerdier) > _CHART_MAX_PUNKTER:
                fejl.append(
                    f"maaling-over-tid serie {i} har {len(vaerdier)} punkter, "
                    f"kun {_CHART_MAX_PUNKTER} vises"
                )
            if len([v for v in vaerdier if _endeligt_tal(v)]) < 2:
                fejl.append(f"maaling-over-tid serie {i} har under 2 gyldige tal")
            else:
                brugbare += 1
        if not brugbare:
            return "død", fejl or ["maaling-over-tid har ingen brugbare serier"]
        x_labels = data.get("xLabels") if isinstance(data.get("xLabels"), list) else []
        if len(x_labels) > _CHART_MAX_PUNKTER:
            fejl.append(
                f"maaling-over-tid har {len(x_labels)} xLabels, "
                f"kun {_CHART_MAX_PUNKTER} vises"
            )
        return ("delvis" if fejl else "ok"), fejl

    if typ == "beslutningsvalg":
        # Alias for `choices`. Kræver mindst én valgmulighed med en etiket —
        # samme regel som den primitive gren, så de to ikke kan divergere.
        valg = data.get("options") if isinstance(data.get("options"), list) else []
        if not valg:
            return "død", ["beslutningsvalg mangler options"]
        brugbare = 0
        for i, x in enumerate(valg):
            if not isinstance(x, dict):
                fejl.append(f"beslutningsvalg option {i} er ikke et objekt")
                continue
            if not _tekst(x.get("label")):
                fejl.append(f"beslutningsvalg option {i} mangler label")
                continue
            brugbare += 1
        if not brugbare:
            return "død", fejl or ["beslutningsvalg har ingen brugbare options"]
        return ("delvis" if fejl else "ok"), fejl

    if typ == "location":
        adresse = _tekst(data.get("address"))
        lat, lon = data.get("latitude"), data.get("longitude")
        gyldig_lat = isinstance(lat, (int, float)) and not isinstance(lat, bool) and -90 <= lat <= 90
        gyldig_lon = isinstance(lon, (int, float)) and not isinstance(lon, bool) and -180 <= lon <= 180
        if not adresse and not (gyldig_lat and gyldig_lon):
            return "død", ["location mangler address og gyldige koordinater"]
        return "ok", fejl

    if typ == "html":
        # Schema diagnostics remain available, but _validér currently rejects
        # this type (including nested nodes) before any chat release.
        # (2/12-2026, Bjørn) «Giv DIL en html-type som widget kan». Indtil nu
        # kunne DIL kun tegne i et koordinatsystem med fire primitiver — den
        # kunne ikke bære typografi, layout eller CSS, og derfor så en DIL-flade
        # fattig ud ved siden af en widget. Typen her lukker det hul.
        #
        # `widget_dokument.pak` lægger CSP'en (`default-src 'none'`) og pakker
        # fragmentet, præcis som widget-vejen gør. CSP'en stopper ikke iframe-
        # selvnavigation; den vej mangler fortsat en netværksbarriere. Dokumentet
        # bliver til her på serveren, så
        # desk og mobil får samme bytes og ikke kan drive fra hinanden.
        #
        # Vi pakker IKKE her — vi VALIDERER at pakningen kan lykkes. Selve
        # pakningen sker i `_normalisér_indre`, så blokken i chatten bærer det
        # færdige dokument og klienten kun skal sætte det i en sandkasse.
        raa = data.get("html")
        if not isinstance(raa, str) or not raa.strip():
            return "død", ["html mangler html-fragmentet"]
        # (2/12-2026) Idempotens: et dokument der ALLEREDE er pakket er gyldigt
        # som det er. Uden denne gren ødelagde normaliseringen sit eget output —
        # første kørsel pakkede fragmentet, anden kørsel kaldte `pak()` på det
        # pakkede dokument, som afviser `<!doctype>`, og blokken blev erklæret
        # død. Målt: 2.769 tegn → 86 (`_DEGRADERET`). Normalisering skal kunne
        # køre to gange; ellers forsvinder en flade på vejen ud.
        if _er_pakket_dokument(raa):
            return "ok", fejl
        try:
            from core.services.widget_dokument import WidgetFejl, pak
            pak(raa, titel=_tekst(data.get("title")), luft=False)
        except WidgetFejl:
            from core.services.widget_dokument import MAX_HTML_BYTES
            if len(raa.encode("utf-8")) > MAX_HTML_BYTES:
                return "død", ["html overstiger grænsen for bytes"]
            return "død", ["html kan ikke pakkes"]
        except Exception:  # exception text may contain private input
            return "død", ["html kunne ikke valideres"]
        return "ok", fejl

    return "død", [f"ukendt flade-type: {typ or '(mangler)'}"]


def _validér(tekst: str) -> tuple[bool, str]:
    # Størrelsesloft (række 77): den levende stream-gate degraderer en blok over
    # `KONTROL_MAX_TEGN`, men persistens-vejen (`normalisér`) kendte intet loft og
    # gemte en 2 MB-blok som «ok». Samme loft begge steder, ellers er det
    # skærmen viser ikke det der gemmes.
    if len(tekst) > KONTROL_MAX_TEGN:
        return False, f"blokken er for stor ({len(tekst)} tegn, højst {KONTROL_MAX_TEGN})"
    try:
        data = json.loads(tekst)
    except Exception as fejl:  # ugyldig JSON er et svar til kalderen, ikke en fejl at skjule: grunden returneres
        return False, str(fejl)
    if not isinstance(data, dict):
        return False, "blokken er ikke et JSON-objekt"
    if not data.get("type"):
        return False, "blokken mangler 'type'"
    from core.services.flade_html_authority import contains_html_or_dynamic_type
    if contains_html_or_dynamic_type(data):
        return False, "interaktiv HTML er midlertidigt utilgængelig"
    # 25/10-2026 (målt): her stod KUN en comparison-længdekontrol. Rendereren
    # kræver felter for alle seks typer, og en blok der ikke opfylder dem
    # returnerer `null` — den forsvinder sporløst i UI. Guarden sagde «OK» på
    # en stats-blok uden `value` og en choices-blok uden `prompt`, og brugeren
    # så ingenting. Nu spejles rendererens skema.
    niveau, fejl = _diagnosticér(data)
    if niveau == "død":
        return False, "; ".join(fejl)[:300]
    return True, ""


def _opdater_json_dybde(linje: str, dybde: int, i_streng: bool) -> tuple[int, bool]:
    """Tæl ueskaperede ``{`` og ``}`` uden for JSON-strenge på én linje."""
    escape = False
    for ch in linje:
        if i_streng:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                i_streng = False
            continue
        if ch == '"':
            i_streng = True
        elif ch == "{":
            dybde += 1
        elif ch == "}":
            dybde -= 1
    return dybde, i_streng


def _ligner_json_fortsaettelse(linje: str) -> bool:
    """True hvis linjen kan være næste linje i en flerlinje-JSON-blok."""
    s = linje.lstrip()
    if not s or s.startswith(("```", "~~~")):
        return False
    if s[0] in '"{}[],:':
        return True
    return bool(_JSON_FORTSAET_LIT.match(s))


def _find_bar_blok_slut(linjer: list[str], start_idx: int, foerste_json: str) -> int:
    """Returnér eksklusivt slutindeks for en bar ``jarvis-ui``-blok."""
    dybde, i_streng = _opdater_json_dybde(foerste_json, 0, False)
    j = start_idx + 1
    while dybde > 0 and j < len(linjer):
        if not _ligner_json_fortsaettelse(linjer[j]):
            break
        dybde, i_streng = _opdater_json_dybde(linjer[j], dybde, i_streng)
        j += 1
    return j


def normalisér(
    text: str,
    *,
    run_id: str = "",
    tool_results: Mapping[str, object] | None = None,
) -> str:
    """Normalisér alle ``jarvis-ui``-blokke i teksten. Returnerer ny tekst.

    Kun formen ændres når JSON'en er gyldig (eller kan repareres). Kan den
    ikke repareres, degraderes blokken — både fencede ```` ```jarvis-ui ````
    og bare ``jarvis-ui {…}``-blokke uden hegn.
    """
    if not text or "jarvis-ui" not in text:
        return text
    if not run_id:
        try:
            from core.services.run_autonomy_context import current_run_id
        except ImportError:  # uden run-kontekst bindes kun via eksplicit tool_results
            current_run_id = None
        if current_run_id is not None:
            run_id = current_run_id()  # kaster aldrig (se run_autonomy_context)
    try:
        return _normalisér_indre(text, run_id=run_id, tool_results=tool_results)
    except Exception:
        logger.debug("jarvis_ui_guard: normalisering fejlede")
        return text


def _normalisér_indre(
    text: str,
    *,
    run_id: str,
    tool_results: Mapping[str, object] | None,
) -> str:
    aendringer: list[str] = []

    def _valider_og_normaliser(raa_indhold: str, *, fra_bar: bool) -> str:
        indhold = raa_indhold.strip()
        if not indhold:
            return raa_indhold
        indhold, bind_fejl = _bind_indhold(
            indhold, tool_results=tool_results, run_id=run_id,
        )
        if bind_fejl:
            aendringer.extend(bind_fejl)
            return _DEGRADERET
        gyldig, fejl = _validér(indhold)
        if not gyldig:
            repareret = _reparer_json(indhold)
            repareret, bind_fejl = _bind_indhold(
                repareret, tool_results=tool_results, run_id=run_id,
            )
            if bind_fejl:
                aendringer.extend(bind_fejl)
                return _DEGRADERET
            if not _validér(repareret)[0]:
                # JSON'en kan være syntaktisk gyldig mens data er inkonsistent
                # (values kortere end columns). Det rettes entydigt.
                justeret = _ret_laengder(repareret)
                if justeret != repareret and _validér(justeret)[0]:
                    repareret = justeret
            gyldig2, fejl2 = _validér(repareret)
            if gyldig2:
                aendringer.append(f"json repareret: {fejl}")
                indhold = repareret
            else:
                # Målt 24/10-2026 (Bjørn: "]!!!!"): en degraderet blok blev
                # dumpet som rå JSON i chatten, så læseren så `]` uden at vide
                # hvad det var. En flade der ikke kan parses skal forsvinde
                # som flade — ikke blive en JSON-mur.
                aendringer.append(f"død blok fjernet: {fejl2}")
                return _DEGRADERET
        elif not fra_bar and ("\n" in raa_indhold.strip() or raa_indhold.strip() != raa_indhold):
            aendringer.append("form normaliseret")
        # 25/10-2026: en blok kan være gyldig nok til at rendres, men stadig
        # tabe elementer (en stats-item uden `value` filtreres væk af
        # rendereren). Det er et TAVST tab: brugeren ser en kortere flade end
        # jeg skrev, og ingen ser forskellen. Blokken bevares — resten er
        # læsbar — men tabet logges, så det kan rettes.
        if gyldig:
            try:
                _data = json.loads(indhold)
                _niveau, _skema_fejl = _diagnosticér(_data)
                if _niveau == "delvis":
                    aendringer.append(
                        f"delvist tab i {_data.get('type')}: {'; '.join(_skema_fejl)[:200]}"
                    )
            except Exception:  # diagnosen er telemetri: kan den ikke køre, må den ikke røre teksten
                pass
        # (2/12-2026) `html`-typen pakkes HER, ikke i klienten: dokumentet og
        # dets CSP skal være identisk i desk og mobil, og en CSP glemt i én
        # klient ville være et hul kun på den flade. Blokken i chatten bærer
        # derfor det færdige dokument, og klienten sætter det blot i en
        # sandkasse. Fejler pakningen, er blokken allerede erklæret død af
        # `_diagnosticér` ovenfor, så vi når sjældent her — men hvis vi gør,
        # degraderes den frem for at sende et uindpakket fragment videre.
        try:
            _d = json.loads(indhold)
            if isinstance(_d, dict) and _d.get("type") == "html":
                _raa_html = _d.get("html") if isinstance(_d.get("html"), str) else ""
                # (2/12-2026) Pak kun et FRAGMENT. Er dokumentet allerede
                # pakket — fordi normaliseringen har kørt før — skal det stå
                # urørt; ellers pakker vi vores eget output og `pak()` afviser
                # det. Se `_er_pakket_dokument`.
                if not _er_pakket_dokument(_raa_html):
                    from core.services.widget_dokument import pak
                    _d["html"] = pak(
                        _raa_html,
                        titel=_tekst(_d.get("title")),
                        luft=False,
                    )
                    indhold = json.dumps(_d, ensure_ascii=False)
                    aendringer.append("html pakket med CSP")
        except Exception:
            logger.debug("jarvis_ui_guard: kunne ikke pakke html-blok")
            aendringer.append("flade kunne ikke pakkes")
            return _DEGRADERET
        if fra_bar:
            aendringer.append("form normaliseret (bar blok uden hegn)")
        elif raa_indhold and not raa_indhold.startswith("\n"):
            # Tjek om formen var skæv (JSON på markørens linje).
            aendringer.append("form normaliseret (json på markørens linje)")
        return _normaliser_form(indhold)

    def _erstat(match: re.Match[str]) -> str:
        if not match.group(1).strip():
            return match.group(0)
        return _valider_og_normaliser(match.group(1), fra_bar=False)

    def _normalisér_bare(tekst_efter_fence: str) -> str:
        if "jarvis-ui" not in tekst_efter_fence:
            return tekst_efter_fence
        linjer = tekst_efter_fence.split("\n")
        ud: list[str] = []
        i = 0
        inde_i_hegn = False
        hegn_tegn = ""
        while i < len(linjer):
            linje = linjer[i]
            strippet = linje.lstrip()
            if not inde_i_hegn:
                if strippet.startswith("```") and "`" not in strippet.lstrip("`"):
                    inde_i_hegn = True
                    hegn_tegn = "```"
                    ud.append(linje)
                    i += 1
                    continue
                if strippet.startswith("~~~") and "~" not in strippet.lstrip("~"):
                    inde_i_hegn = True
                    hegn_tegn = "~~~"
                    ud.append(linje)
                    i += 1
                    continue
            else:
                ud.append(linje)
                if (
                    strippet.startswith(hegn_tegn)
                    and strippet.strip(hegn_tegn[0]).strip() == ""
                ):
                    inde_i_hegn = False
                    hegn_tegn = ""
                i += 1
                continue

            m = _BAR_START_SAMME_LINJE.match(linje)
            if m:
                foerste_json = m.group(1)
                slut = _find_bar_blok_slut(linjer, i, foerste_json)
                raa_indhold = "\n".join([foerste_json, *linjer[i + 1 : slut]])
                ud.append(_valider_og_normaliser(raa_indhold, fra_bar=True))
                i = slut
                continue

            if (
                _BAR_START_KUN_NAVN.match(linje)
                and i + 1 < len(linjer)
                and linjer[i + 1].lstrip().startswith("{")
            ):
                foerste_json = linjer[i + 1].lstrip()
                slut = _find_bar_blok_slut(linjer, i + 1, foerste_json)
                raa_indhold = "\n".join([foerste_json, *linjer[i + 2 : slut]])
                ud.append(_valider_og_normaliser(raa_indhold, fra_bar=True))
                i = slut
                continue

            ud.append(linje)
            i += 1
        return "\n".join(ud)

    ny = _FENCE_BLOK.sub(_erstat, text)
    ny = _normalisér_bare(ny)
    # 25/10-2026 (målt): registreringen krævede at teksten ÆNDREDE sig. Et
    # delvist tab ændrer ikke teksten, så det blev aldrig logget — og et tab
    # ingen kan se, kan ingen rette. Nu logges hvert fund.
    if aendringer:
        _registrér(aendringer, run_id=run_id)
    # 2/12-2026: klientloggen kan ikke længere se en brudt blok — flade-værnet på
    # den fælles udgang degraderer den, før browseren ser den. Tællingen sker
    # her, hvor guarden selv ved hvad den fjernede eller reparerede.
    try:
        from core.services.flade_server_taeller import noter_fra_guard
        noter_fra_guard(foer=text, efter=ny, aendringer=aendringer, run_id=run_id)
    except Exception:
        logger.debug("jarvis_ui_guard: kunne ikke tælle flade-hændelse")
    return ny



from core.services.jarvis_ui_errors import fejl_i_flader  # compatibility re-export
