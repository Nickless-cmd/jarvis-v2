# Regression: to fodnote-tests fejler på main efter merge 9cc8ff163

**Status: registreret, ikke rettet, ikke en del af målearbejdet.** Opdaget da den fulde
klientsuite blev kørt for kontinuitets-harnessen (1/12-2026). Harnessen rører ingen
produktionsfil og er ikke årsag.

## Symptom

`apps/jarvis-desk/src/components/rich/MarkdownRenderer.codeFodnoter.test.tsx`: 2 af 6 fejler.

1. *nummererer globalt, tåler gentagne referencer og flere noter* (linje 49):
   `expect(dubletter(container)).toEqual([])` får `['user-content-fnref-1']` — to
   referencer til samme note har fået samme `id`.
2. *giver samme DOM som hel-parse* (linje 111): hel-parse-DOM'en indeholder
   `<sup node="[object Object]" id="user-content-fnref-1">`, den gruppe-parsede har ingen
   `node`-attribut.

Fuld suite på `9cc8ff163`: 3837 bestået / 2 fejlet / 33 sprunget (499 filer bestået, 1 fejlet,
12 sprunget). Genskab: `cd apps/jarvis-desk && npx vitest run src/components/rich/MarkdownRenderer.codeFodnoter.test.tsx`.

## Lokalisering (kørt, ikke gættet)

| commit | resultat |
|---|---|
| `71c2b5ec6` (testen indføres, 30/11 16:45) | 6 / 6 |
| `e87ef7c57` | 6 / 6 |
| `64936f1dc` (merge'ens 2. forælder, codex-linjen) | 6 / 6 |
| `aefc390a2` (merge'ens 1. forælder, main-linjen) | testfilen findes ikke her |
| **`9cc8ff163`** (merge, 1/12 13:28) | **2 fejlet / 4 bestået** |

Regressionen opstår altså i selve merge-commit'en. Begge forældre er hver for sig i orden;
main-linjen har bare ikke testen. Kun merge-commit'en rører `MarkdownRenderer.tsx`.

## Sandsynlig årsag (afledt af diff'en, ikke bekræftet ved en rettelse)

`git diff 64936f1dc 9cc8ff163 -- MarkdownRenderer.tsx` viser, at merge'en bragte main-linjens
`sup`-override fra `c4c98b35c` ind i codex-linjens dokument-globale fodnote-semantik
(`71c2b5ec6`):

- Overriden udleder `id="user-content-fnref-N"` **alene af barnets `href`**. Gentagne
  referencer til samme note får dermed samme id → fejl 1.
- Den spreder `...props` videre til `<sup>`, så `node` (hast-noden) lander som DOM-attribut i
  hel-parse-vejen → fejl 2.

To uafhængige rettelser af samme område (`c4c98b35c` og `71c2b5ec6`) mødtes altså uden en
fælles test på main-linjen.

## Ikke gjort

- Ingen rettelse, ingen skip og ingen ændring af testen.
- Ikke afprøvet om en rettelse af de to punkter får testen grøn; årsagen er læst af diff'en.
- Ikke undersøgt om `c4c98b35c`s egne tests (`MarkdownRenderer.links.test.tsx`) stadig er grønne
  sammen med en rettelse af codeFodnoter. De er grønne i dag.
- Release `jarvis-desktop-v0.6.466` (30/11 21:30) er **før** merge'en og berøres ikke.
