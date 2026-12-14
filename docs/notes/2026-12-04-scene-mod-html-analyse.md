# `scene` mod `html`: hvornår slår den ene den anden?

*4/12-2026 · D-skiven af «Creative Presentation Runtime». Målt i koden, ikke synset.
Ingen ny præsentationsmotor — dokumentet peger kun på hvornår den ene af to
eksisterende flader er det rigtige valg.*

## Tommelfingerregel

> **Er svaret en figur der flytter sig når ét eller få tal ændres → `scene`.**
> **Er svaret typografi, layout, CSS, egen logik eller noget `scene`s fem
> primitiver ikke kan tegne → `html`.**
> Kan begge, vælg `scene`: den er billigere, guardet og virker ens på begge klienter.

`vaelg_flade` er allerede formuleret sådan: `scene` = «svaret ER geometrien»
(`core/tools/surface_tools.py`, tool-beskrivelsen), `html` = «formen er pointen og
de andre typer kan ikke bære den» (`core/services/chat_response_policy.py`,
`decide_surface`). `vis_widget` er den tredje vej og er reserveret til DATA-
interaktion (sortér/filtrér/regn) — politikken siger eksplicit «ikke flytte en
kontrol der driver en tegnet figur (det er scene)».

## Hvad hver flade kan (målt)

| | `scene` | `html` |
|---|---|---|
| Form | deklarativ JSON | fri HTML/CSS/JS-fragment |
| Primitiver | `rect`, `circle`, `line`, `text`, `polygon` (`_SCENE_KINDS`) | alt browseren kan |
| Koordinater | normaliseret 0–100 på begge akser, `viewBox` | frit |
| Egenskaber | `hue` 0–360, `opacity` 0–1, `stroke` 0,1–10, `fill` solid\|none, `rotation` ±360, `scale` 0,1–4 | frit |
| Polygon | 3–12 punkter | frit |
| Tilstand | 1–8 slidere (`_SCENE_MAX_FELTER`) | egen JS-state |
| Omfang | højst 40 elementer (`_SCENE_MAX_ELEMENTER`) | 256 KB (`MAX_HTML_BYTES`) |
| Reaktivitet | `{udtryk}` over slider-navne, evalueret af samme `_eval_udtryk` som `{#if}` | egen JS |
| Animation / tid / drag / canvas / tekststil | **nej** | ja |
| Kører | lokalt, ingen script | model-skrevet JS |
| Klienter | Desk (`NativeRichBlock.tsx`) **og** mobil (`NativeRichBlock.tsx`), samme kontrakt | Desk: iframe `sandbox="allow-scripts"` uden `allow-same-origin`; mobil: WebView med eksplicitte flag (`WidgetFlade.tsx`), samme server-pakkede dokument |
| Vej tilbage i samtalen | nej | `jarvis.sendPrompt`, takt: max 5 beskeder, ≥2 s imellem, ≤2000 tegn (`WidgetBlock.tsx`) |

## Hvem vogter hvad

**`scene`** vogtes ved *byggetid* af `_diagnosticér` (`core/services/jarvis_ui_guard.py`):
guarden sampler min, max, start og mellemtrin for hver slider (`_scene_tilstande`, loft
64 kombinationer) og måler hvert felt i hele rummet (`_scene_maal`, `_scene_punkter`).
`{s * 2}` med max 100 afvises, selv om startværdien er lovlig. Klienten klemmer
bagefter og markerer med `data-justeret` — et backstop, ikke primærforsvaret.

**`html`** vogtes af to uafhængige lag, ingen sanitering:
1. Server: `pak()` pakker et FRAGMENT i et dokument med CSP
   `default-src 'none'; img-src data:; media-src data:; font-src data:; form-action 'none'; base-uri 'none'`.
   Fremmede dokumenter (`<!doctype>`/`<html>`) afvises, og kun et dokument der
   begynder med serverens eget hoved (`er_vores_pakning`) står urørt.
2. Klient: ugennemsigtig origin. `allow-same-origin` må aldrig stå sammen med
   `allow-scripts`.

Begge grænser er nu låst af `tests/test_flade_negative_porter.py` (40 tests).

## Målt størrelse for samme figur

En rektangel hvis bredde følger en slider + en tekst med værdien:

- `scene`-JSON: **267 tegn**
- samme som `html`-fragment (inline SVG + `<input type=range>` + 1 linje JS): **212 tegn**,
  men **2.756 tegn** efter `pak()` (CSP, palet-script, `sendPrompt`-script).

Det er ikke token-forskellen der afgør valget (modellen skriver fragmentet, ikke
dokumentet), men: i `html` bærer modellen selv rendering, slider-binding og
fejlhåndtering; i `scene` bærer runtime dem. Hver linje JS er en fejl guarden
ikke kan se ved byggetid — guarden validerer for `html` kun at pakningen kan
lykkes (størrelse, ikke-helt-dokument), ikke at scriptet virker.

## Hvornår slår `scene`

- Figuren er en funktion af få tal (areal, fordeling, vinkel, skala, farve).
- Der er ≤ 8 slidere og ≤ 40 enkle former.
- Den skal virke identisk på mobil og Desk uden WebView.
- Den skal kunne gennemgå guardens bevis («ingen tilstand sprænger rammen»).
- Den skal være sikker uden at nogen skal tænke på CSP.

## Hvornår slår `html`

- Der er typografi, layout, tabeller med stil, gradienter, CSS-animation.
- Der er tid, drag, klik-logik, canvas, eller en lille beregner med egen state.
- Indholdet bærer billeder/video som `data:` (se `img-src`/`media-src`).
- Der er behov for at sende noget tilbage i samtalen (`sendPrompt`).
- Figuren overskrider scene-loftet (polygon > 12 punkter, > 40 elementer,
  rotation/scale uden for intervallerne er *afvist*, ikke klippet).

## Grænsetilfælde

| Ønske | Valg | Begrundelse |
|---|---|---|
| Cirkel der vokser med en slider | `scene` | én primitiv, ét udtryk |
| Cirkeldiagram med 20 udsnit | `html` | polygon max 12 punkter |
| Linjediagram over data | `chart` / `vis_graf` | ingen af de to |
| Sortérbar tabel | `vis_widget` | data-interaktion, ikke geometri |
| Figur med SVG-gradient / filter | `html` | ikke i scenens ordforråd |
| Pil der roterer 0–360° med slider | `scene` | `rotation` + udtryk |
| Spil / ur / animation | `html` | tid findes ikke i scene |

## Hvad analysen IKKE gør

Foreslår ikke flere scene-primitiver. Hver ny primitiv ville flytte grænsen mod
`html` og kræve implementering i begge klienter plus guard — tre steder, hvor
`html` allerede dækker behovet med ét. Er et behov tilbagevendende (fx gradient),
er det en sag til en ny skive med egen port, ikke en udvidelse af denne regel.

## Åbent / ikke målt

- Ingen runtime-benchmark af render-tid eller WebView-opstartstid på mobil; kun
  struktur og størrelser er målt.
- `html`-guarden validerer ikke at scriptet virker — kun at det kan pakkes.
