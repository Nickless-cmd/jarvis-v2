"""Mermaid → SVG, server-side. Så diagrammer også når mobilen.

## Hvorfor serveren og ikke klienten

Desk tegner ` ```mermaid ` selv (`MermaidBlock.tsx`, lazy `import('mermaid')`).
Mobilen har ingen mermaid-renderer: nul referencer i `apps/mobile/src`, og
`mermaid` står ikke i dens `package.json`. Markdown-reglerne i
`MessageBubble.tsx` sender enhver fence til `CodeBlock` — også `mermaid` — så
telefonen viser rå kildekode (målt 7/10-2026, Bjørn: «Det virker kun i desk,
ikk på mobilen»).

Prompten i `output_discipline.py` siger til modellen at en mermaid-blok
*RENDERES som et diagram i jarvis-desk*. Det er sandt i desk og falsk på
mobilen — derfor blev mermaid brugt i god tro.

## Hvorfor en browser og ikke jsdom

Målt 7/10-2026: mermaid kan IKKE rende i ren node. Den kræver `document`,
`CSSStyleSheet` og — afgørende — en layout-motor til `getBBox()`. jsdom har
ingen layout, så hver shim avler den næste fejl:

  1. `document is not defined`          → jsdom
  2. `CSSStyleSheet is not defined`     → shim
  3. `getBBox is not a function`        → shim
  4. viewBox = 36.448 px                → shim'en målte `<style>`-teksten
  5. `Could not find a suitable point`  → nul-bokse giver ubrugelig geometri
  6. viewBox = 26 px                    → stadig forkert

Fem shims dybt og stadig forkert. Med Playwrights chromium-binær rendrer det
korrekt i første forsøg (12.408 tegn SVG). Vejen er altså en browser.

## Prisen, ærligt

Chromium-binæren ligger allerede i `~/.cache/ms-playwright/chromium-1208`
(Google Chrome for Testing 145). Men `playwright`-pakken er IKKE installeret,
og hvert kald starter en browser — ~1-2 sekunder. Det er en tung afhængighed
for et diagram, og den hører ikke i den varme sti.
"""
from __future__ import annotations

import json
import logging
import shutil
import re
import subprocess
import tempfile
from pathlib import Path

log = logging.getLogger(__name__)

#: Chromium-binæren. Playwrights cache, ikke en systeminstallation — der
#: findes ingen browser i /usr/bin på denne maskine (målt 7/10-2026).
CHROME_STIER = (
    Path.home() / '.cache/ms-playwright/chromium-1208/chrome-linux64/chrome',
    Path.home() / '.cache/ms-playwright/chromium_headless_shell-1208/chrome-linux/headless_shell',
)

#: Mermaid ligger i desk's node_modules (76 MB). Vi genbruger den frem for at
#: installere en kopi til serveren.
MERMAID_STIER = (
    Path('/media/projects/jarvis-v2/apps/jarvis-desk/node_modules/mermaid/dist/mermaid.min.js'),
)

#: Samme grænse som desk bruger (`MermaidBlock.tsx`): `strict` saniterer
#: labels og klik-handlere i mermaid's output, så en fjendtlig diagram-titel
#: ikke bliver en script-vektor.
SIKKERHEDSNIVEAU = 'strict'

#: Et diagram er en visning. Samme ånd som widget-grænsen.
MAX_KILDE_BYTES = 20_000
TEGN_GRAENSE_S = 30


class MermaidFejl(RuntimeError):
    """Kunne ikke rende diagrammet — med en årsag der kan handles på."""


def find_chrome() -> Path | None:
    """Første kørende chromium-binær, eller None."""
    for sti in CHROME_STIER:
        if sti.exists() and sti.is_file():
            return sti
    return None


def find_mermaid() -> Path | None:
    for sti in MERMAID_STIER:
        if sti.exists() and sti.is_file():
            return sti
    return None


def tilgaengelig() -> tuple[bool, str]:
    """Kan serveren rende mermaid lige nu? (ja/nej, grund)."""
    if find_chrome() is None:
        return False, 'ingen chromium-binær fundet (se CHROME_STIER)'
    if find_mermaid() is None:
        return False, 'mermaid.js ikke fundet (se MERMAID_STIER)'
    return True, 'klar'


def _side(kilde: str, mermaid_js: str) -> str:
    """HTML-siden der rendrer diagrammet og lægger SVG'en i titlen.

    Titlen er transporten: `--dump-dom` giver hele DOM'en, og SVG'en kan
    indeholde vilkårlige citationstegn. At pakke den i JSON i titlen er
    entydigt, hvor et regex over DOM'en ikke er.
    """
    return f"""<!doctype html><html><head><meta charset="utf-8"></head><body>
<script>{mermaid_js}</script>
<script>
const KILDE = {json.dumps(kilde)};
mermaid.initialize({{startOnLoad:false, theme:'dark', securityLevel:{json.dumps(SIKKERHEDSNIVEAU)}}});
mermaid.render('jarvis-diagram', KILDE).then(
  r => {{ document.title = JSON.stringify({{ok:true, svg:r.svg}}); }}
).catch(
  e => {{ document.title = JSON.stringify({{ok:false, fejl:String(e && e.message || e)}}); }}
);
</script></body></html>"""


#: Fuldbredde-kolon. Ser ud som en kolon, er ikke mermaids grammatik-token.
_FULDBREDDE_KOLON = '：'

#: Et klokkeslæt (``HH:mm``, evt. med sekunder) og en dato, evt. med
#: klokkeslæt. Med ``dateFormat HH:mm`` er klokkeslæt opgavernes start/slut,
#: og deres kolon er IKKE grammatik — den må aldrig renses væk.
_GANTT_TID = r'\d{1,2}:\d{2}(?::\d{2})?'
_GANTT_DATO_TID = rf'(?:\d{{4}}-\d{{2}}-\d{{2}}(?:[ ]{_GANTT_TID})?|{_GANTT_TID})'
_GANTT_VARIGHED = r'\d+(?:\.\d+)?\s*(?:ms|[dwmyhs])'
_GANTT_ID = r'[A-Za-z_][A-Za-z0-9_-]*'

#: Hele metadata-delen efter en gantt-opgaves kolon, forankret i begge
#: ender: status-flag, så enten ``after <id>``, ``<id>, start, slut``,
#: ``start, slut`` eller en varighed. Forankringen er pointen — den
#: afgør HVILKEN kolon der er metadata-kolonnet. Den gamle regel tog den
#: SIDSTE kolon på linjen, så ``QA :t2, 10:00, 11:15`` fik alle sine
#: kolonner (også klokkeslætets og metadataens) skiftet til fuldbredde,
#: og et gyldigt diagram blev ødelagt af rensningen selv.
_GANTT_METADATA_LINJE = re.compile(
    r'^\s*(?:(?:done|active|crit|milestone)\s*,\s*)*'
    rf'(?:after\s+{_GANTT_ID}(?:\s*,\s*(?:{_GANTT_DATO_TID}|{_GANTT_VARIGHED}))?'
    rf'|{_GANTT_ID}\s*,\s*(?:{_GANTT_DATO_TID}|{_GANTT_VARIGHED})'
    rf'(?:\s*,\s*(?:{_GANTT_DATO_TID}|{_GANTT_VARIGHED}))?'
    rf'|{_GANTT_DATO_TID}(?:\s*,\s*(?:{_GANTT_DATO_TID}|{_GANTT_VARIGHED}))?'
    rf'|{_GANTT_VARIGHED})'
    r'\s*$',
    re.IGNORECASE,
)

#: Løs metadata-genkendelse til fallback: status, dato, klokkeslæt,
#: varighed eller `after` et sted efter kolonnet.
_GANTT_METADATA = re.compile(
    r'(?:\b(?:done|active|crit|milestone|after)\b|\d{4}-\d{2}-\d{2}'
    rf'|{_GANTT_TID}|\d+\s*(?:ms|[dwmyhs])\b)'
)


def rens_gantt_kolonner(kilde: str) -> str:
    """Uescapede koloner i gantt-titler/sektioner/opgavenavne → fuldbredde.

    Kendt fejl (companion-paritet, 27/12-2026): modellen skriver naturligt
    ``title Plan: Q1`` eller ``Review: kode :a1, 2026-01-01, 3d``, men i
    gantt-grammatikken er kolonnet det token der starter opgavens metadata,
    så mermaid afviser hele diagrammet og klienten falder tilbage til rå
    kode. Kolonnen i TEKSTEN er ikke en fejl i indholdet — den skal bare
    ikke læses som grammatik. Fuldbredde-kolon (：) tegnes som en kolon og
    parses ikke som token.

    Kun gantt røres, og kun tekst-kolonner: metadata-kolonnet på en
    opgavelinje står urørt. Det findes som den første kolon, hvor resten
    af linjen ER metadata (status/id/dato/klokkeslæt/varighed/after) —
    ikke som den sidste kolon, for med ``dateFormat HH:mm`` er den sidste
    kolon klokkeslætets (``QA :t2, 10:00, 11:15`` er gyldig og skal stå
    helt urørt). Genkendes metadataen ikke af den strenge regel, bruges
    en løsere: den sidste kolon, der ikke sidder inde i et klokkeslæt
    (ciffer på begge sider), og hvor resten indeholder metadata. Er der
    ingen metadata, er kolonnerne tekst. Alt andet — flowchart,
    sequence, … — returneres uændret; dér er kolonner lovlige og
    meningsbærende.

    Samme regel findes i desk (`rensGanttKolonner` i MermaidBlock.tsx),
    fordi desk rendrer klient-side og aldrig når denne funktion. Ændres
    reglen her, skal den ændres dér — testene på begge sider bruger de
    samme eksempler.
    """
    linjer = (kilde or '').split('\n')
    foerste = next((ln.strip() for ln in linjer if ln.strip()), '')
    if not foerste.lower().startswith('gantt'):
        return kilde
    ud: list[str] = []
    for ln in linjer:
        strippet = ln.strip()
        if re.match(r'(?i)(title|section)\b', strippet):
            ud.append(ln.replace(':', _FULDBREDDE_KOLON))
            continue
        if ':' not in ln or re.match(
            r'(?i)(dateformat|axisformat|tickinterval|excludes|includes|'
            r'todaymarker|weekday|weekend|%%)',
            strippet,
        ):
            ud.append(ln)
            continue
        kolonner = [i for i, tegn in enumerate(ln) if tegn == ':']
        # Metadata-kolonnet: første kolon hvor resten af linjen er metadata.
        # Tekst-kolonner før det renses; metadataen (inkl. klokkeslætets
        # kolonner) står urørt.
        valgt = next(
            (i for i in kolonner if _GANTT_METADATA_LINJE.match(ln[i + 1:])),
            None,
        )
        if valgt is None:
            # Løsere fallback til metadata den strenge regel ikke kender
            # (fx et id der starter med et ciffer): sidste kolon der ikke
            # sidder inde i et klokkeslæt, med metadata efter sig.
            valgt = next(
                (
                    i
                    for i in reversed(kolonner)
                    if not (
                        0 < i < len(ln) - 1
                        and ln[i - 1].isdigit()
                        and ln[i + 1].isdigit()
                    )
                    and _GANTT_METADATA.search(ln[i + 1:])
                ),
                None,
            )
        if valgt is None:
            ud.append(ln.replace(':', _FULDBREDDE_KOLON))
        else:
            ud.append(
                ln[:valgt].replace(':', _FULDBREDDE_KOLON) + ':' + ln[valgt + 1:]
            )
    return '\n'.join(ud)


def render(kilde: str, *, timeout: int = TEGN_GRAENSE_S) -> str:
    """Mermaid-kilde → SVG. Rejser `MermaidFejl` hvis det ikke kan lade sig gøre."""
    raa = rens_gantt_kolonner((kilde or '').strip())
    if not raa:
        raise MermaidFejl('tom mermaid-kilde — der er intet diagram at tegne')
    n = len(raa.encode('utf-8'))
    if n > MAX_KILDE_BYTES:
        raise MermaidFejl(f'mermaid-kilden er {n} bytes (højst {MAX_KILDE_BYTES})')

    chrome = find_chrome()
    if chrome is None:
        raise MermaidFejl('ingen chromium-binær fundet — kan ikke rende mermaid')
    mermaid_js = find_mermaid()
    if mermaid_js is None:
        raise MermaidFejl('mermaid.js ikke fundet — kan ikke rende mermaid')

    with tempfile.TemporaryDirectory(prefix='jarvis-mermaid-') as tmp:
        side = Path(tmp) / 'diagram.html'
        side.write_text(_side(raa, mermaid_js.read_text(encoding='utf-8')), encoding='utf-8')
        try:
            svar = subprocess.run(
                [
                    str(chrome),
                    '--headless',
                    '--disable-gpu',
                    '--no-sandbox',
                    '--virtual-time-budget=8000',
                    '--dump-dom',
                    side.as_uri(),
                ],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as e:
            raise MermaidFejl(f'chromium svarede ikke inden {timeout} s') from e

    dom = svar.stdout or ''
    if not dom:
        raise MermaidFejl(f'chromium gav intet output (exit {svar.returncode})')

    # Titlen bærer resultatet som JSON.
    start = dom.find('<title>')
    slut = dom.find('</title>', start)
    if start < 0 or slut < 0:
        raise MermaidFejl('kunne ikke læse resultatet ud af chromium-outputtet')

    raa_titel = dom[start + len('<title>'):slut]
    # Chromium HTML-escaper titlen; JSON'en skal pakkes ud igen.
    for soeg, erstat in (('&quot;', '"'), ('&amp;', '&'), ('&lt;', '<'), ('&gt;', '>')):
        raa_titel = raa_titel.replace(soeg, erstat)

    try:
        data = json.loads(raa_titel)
    except json.JSONDecodeError as e:
        raise MermaidFejl(f'kunne ikke tolke chromium-svaret: {raa_titel[:200]!r}') from e

    if not data.get('ok'):
        raise MermaidFejl(f'mermaid afviste diagrammet: {data.get("fejl", "ukendt fejl")}')

    svg = data.get('svg') or ''
    if '<svg' not in svg:
        raise MermaidFejl('mermaid svarede uden SVG-indhold')
    return svg


#: Baggrunden bag diagrammet. Samme moerke flade som klienterne bruger, saa
#: diagrammet ikke staar paa et hvidt felt i en moerk traad.
BAGGRUND = '#0d1117'


def _svg_side(svg: str) -> str:
    """En side der viser en faerdig SVG — klar til screenshot.

    `width:100%` tvinger SVG'en til at fylde vinduet, uanset hvilken
    `width`/`max-width` mermaid selv skrev ind. Ellers ville et smalt
    diagram blive tegnet i sin naturlige stoerrelse midt i et stort vindue.
    """
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;padding:0;background:{BAGGRUND};overflow:hidden;}}
#w svg{{width:100%!important;height:auto!important;max-width:none!important;display:block;}}
</style></head><body><div id="w">{svg}</div></body></html>"""


def _maal(svg: str) -> tuple[float, float]:
    """SVG'ens sande forhold.

    viewBox foerst — den er uafhaengig af `width`-attributten og bærer
    forholdet. Findes den ikke, falder vi tilbage til `width`/`height`, men
    kun naar de er rene tal: `100%` siger intet om forholdet.
    """
    m = re.search(r'viewBox="[\d.\-]+\s+[\d.\-]+\s+([\d.]+)\s+([\d.]+)"', svg)
    if m:
        return float(m.group(1)), float(m.group(2))
    b = re.search(r'\bwidth="([\d.]+)(?:px)?"', svg)
    h = re.search(r'\bheight="([\d.]+)(?:px)?"', svg)
    if b and h:
        return float(b.group(1)), float(h.group(1))
    return 0.0, 0.0


def rasteriser(
    svg: str,
    *,
    bredde: int,
    maks_hoejde: int,
    timeout: int = TEGN_GRAENSE_S,
) -> bytes:
    """SVG → PNG, tegnet af chromium.

    ## Hvorfor ikke rsvg-convert (maalt 7/10-2026)

    Mermaid lægger sine labels i `<foreignObject>` — HTML inde i SVG'en.
    librsvg tegner den ikke. Resultatet var at former, pile og farver kom
    med, men ALLE kasser stod tomme. Bjørn saa det paa sin telefon og sagde
    det praecist: «diagram tegner.. men hvis du har tilfoejet tekste i
    diagrammet kan det ikke ses».

    Maalt: samme SVG gennem chromium giver «Start her», «Valg», «Slut her»;
    gennem rsvg-convert er kasserne tomme. `htmlLabels:false` loeser det
    ikke — der er stadig `foreignObject` tilbage til kant-labels (maalt: 6
    efter omlaegningen, mod 10 foer).

    Vi starter browseren alligevel for at rende mermaid, saa rasteriseringen
    koster kun den ene kommando ekstra.
    """
    chrome = find_chrome()
    if chrome is None:
        raise MermaidFejl('ingen chromium-binaer fundet — kan ikke rasterisere')

    vb_b, vb_h = _maal(svg)
    if vb_b <= 0 or vb_h <= 0:
        # Intet at skalere efter. SVG'en fylder saa vinduet, og et kvadrat er
        # det aerlige svar — vi ved ikke bedre, og et gaet paa hoejden ville
        # klippe diagrammet. Mermaid skriver altid en viewBox, saa grenen er
        # for haandskrevne SVG'er (og for tests).
        vb_b, vb_h = 1.0, 1.0

    # Bredden styrer normalt. Et lodret diagram (`flowchart TD`) bliver derved
    # hoejere end nogen telefon kan vise, saa naar hoejden loeber over, styrer
    # den i stedet — og bredden foelger med, saa forholdet bevares.
    hoejde = round(bredde * vb_h / vb_b)
    if hoejde > maks_hoejde:
        hoejde = maks_hoejde
        bredde = max(1, round(maks_hoejde * vb_b / vb_h))

    with tempfile.TemporaryDirectory(prefix='jarvis-mermaid-png-') as tmp:
        side = Path(tmp) / 'diagram.html'
        png = Path(tmp) / 'diagram.png'
        side.write_text(_svg_side(svg), encoding='utf-8')
        try:
            svar = subprocess.run(
                [
                    str(chrome),
                    '--headless',
                    '--disable-gpu',
                    '--no-sandbox',
                    '--hide-scrollbars',
                    '--virtual-time-budget=4000',
                    f'--window-size={bredde},{hoejde}',
                    f'--screenshot={png}',
                    side.as_uri(),
                ],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as e:
            raise MermaidFejl(f'chromium svarede ikke inden {timeout} s') from e

        if not png.exists():
            raise MermaidFejl(
                f'chromium skrev intet screenshot (exit {svar.returncode}): '
                f'{(svar.stderr or "").strip()[:200]}'
            )
        data = png.read_bytes()

    if not data:
        raise MermaidFejl('chromium gav en tom fil')
    return data
