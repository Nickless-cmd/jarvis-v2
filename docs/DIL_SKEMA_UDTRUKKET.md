# DIL-skemaet — udtrukket af Valdi-runtime (målt 2/12-2026)

Kilde: de 12 `dil_*.bin`-moduler fra GPT-appens APK, hentet til
`~/.jarvis-v2/uploads/rea-jadx/dil/` (11 MB), samt `app.asar` fra
`/opt/codex-desktop/` på CheifOne.

**Metode:** strengtabeller i Valdi-bytecode + compilerens egne fejlbeskeder.
Fejlbeskederne er den mest præcise kilde, fordi de navngiver det felt de afviser.

**Hvad dette dokument IKKE er:** en fuld egenskabstabel pr. node-type. Bytecode
bærer vokabularet og de strukturelle krav, men ikke hver enkelt props-nøgle for
hver af de 47 elementer. Det der står nedenfor er målt; det er markeret hvor det
er udledt.

*(19/12-2026: den del der kan måles — props læst via `getPropertyValue` — er
udtrukket til `docs/DIL_EGENSKABSTABEL.md`.)*

---

## 1. Envelope — DIL v2-roden

| Felt | Krav | Bevis (ordret fra compileren) |
|---|---|---|
| `code` | **påkrævet**, streng | `Expected DIL v2 JSON root to include a string code property.` |
| `initialState` | **påkrævet**, JSON-objekt | `Expected DIL entry point initialState to be a JSON object.` |
| `propertiesSchema` | påkrævet for properties | `Invalid DIL properties schema: dynamic properties must map to static properties by index.` |

Rodens `code` er altså ikke en versionstekst men en **streng der bærer selve
widgettræet**. Det er den der kompileres.

## 2. Node — det fælles formkrav

| Felt | Krav | Bevis |
|---|---|---|
| `type` | **påkrævet**, streng | `Invalid DIL node: expected string "type".` |
| `children` | array, valgfri | `Invalid DIL children: expected an array.` |
| `props` | objekt | `Invalid DIL node: expected an object.` (node uden objektform afvises) |

`a DIL widget object, string, or array of widgets` — et barn må være et objekt,
en streng eller et array. Det er derfor ren tekst kan stå blandet med noder.

Yderligere nøgler bekræftet i compilerens strengtabel: `attributes`, `items`,
`expression`, `visible`.

## 3. Tre special-noder med egne krav

### Scope
```
Invalid Scope node: expected "values" or "$values" prop as an object.
```
Bærer `values` **eller** `$values`. `$`-præfikset er initial-state-varianten
(`isDILInitialStateScopeValueProperty`, `isDILInitialStateScopeWrapperProperty`).

### Show
```
Invalid Show node: "visible" must be a boolean, breakpoint token, or breakpoint map.
```
`visible` tager tre former: boolean, breakpoint-token, eller et breakpoint-map.
Der findes en partner-renderer `ShowElseWidgetRenderer` — altså `Show`/`ShowElse`.

### Each
```
Invalid Each node: "items" or "of" must be an array.
Invalid Each node: "&" must be a string.
```
`&` er **alias-navnet** for det aktuelle element. Det er CEL-syntaks, ikke JSON-konvention.

## 4. Property-modellen — tre klasser

| Symbol | Betydning |
|---|---|
| `DILStaticProperty` | fast værdi |
| `DILDynamicProperty` | udtryk, evalueret ved render |
| `DILActionProperty` | handling (tap, submit) |

`DILNodePath` adresserer en position i træet. `isCELMap` bekræfter at
dynamiske værdier er **CEL-udtryk** (Google Common Expression Language), ikke
JavaScript.

**Indeksreglen er den vigtige:** dynamiske properties mapper til statiske
**efter indeks**. Skemaet er altså positionsbaseret, ikke nøglebaseret — det er
derfor det kan kompileres til en fast bytecode-struktur.

## 5. Node-vokabular — 47 elementtyper

Målt som `DIL*ElementRenderer` i `dil_widgets.bin`:

```
Text · Markdown · TextOnlyMarkdown · Table · TableRow · TableCell · TableSection
List · ListItem · Card · Box · Button · Badge · Carousel · CarouselItem
CarouselMediaItem · Checkbox · Radio · Choice · Form · Icon · Image · Svg
Math · Tooltip · Popover · PopoverContent · PopoverTrigger · Pressable
Transition · Animate · AnimateGroup · AnimateItem · FlowItem · Lottie
YouTube · CitationPill · ShimmerText · Blockquote · FlashcardFlip
Component · ComponentContent · ClientDefinedWidget · RenderedProp · Transparent
```

Sammenlignet med vores `jarvis-ui`-katalog (22 fladetyper) er det her et
**widget-vokabular**, ikke et flade-vokabular: DIL beskriver byggeklodser
(`Card`, `Button`, `List`), hvor vi beskriver færdige læseopgaver
(`comparison`, `stats`, `timeline`).

## 6. Inkrementel opdatering

`ApplyJSONPatch` + fejlbeskederne om `add`/`remove`/`replace` på ikke-container
værdier viser at flader opdateres som **JSON Patch mod træet**, ikke som fuld
gendannelse. `Expected a DIL incremental compile result.` bekræfter at
compileren har en inkrementel vej.

## 7. Sandkasse

`dil_sandbox.bin` bærer `DILSandbox` og `DILSandboxTimeoutError` — udtryk
evalueres med timeout. Det er hvad der gør CEL-bindings forsvarlige at køre.

## 8. Hvad der IKKE kunne findes

- **Ingen læsbar DIL-kilde i desktop-appen.** `app.asar` indeholder kun tre
  DIL-filer: `dil_core/src/Strings.js`, `dil_text/src/Strings.js`,
  `dil_widgets/src/Strings.js`. Resten er kompileret.
- **Ingen DIL-payload i appens cache.** De tre cache-filer der matchede
  `initialState` var React's egen bundt — `initialState` er et React-felt, ikke
  et DIL-felt. Det var en falsk positiv.
- **Telefonen er en lukket dør.** `com.openai.chatgpt` er ikke debuggable
  (`run-as` afvist), der er ingen `su`, og appens data-mappe ligger ikke på
  `/sdcard`.
- **`~/rea/out` indeholder ingen DIL.** Det er dekompileret Kotlin/Java;
  DIL er Valdi-TypeScript og ligger ikke der.

## 9. Konsekvens for B

Min tidligere påstand om at DIL er «Markdown + JSX-lignende tags + JavaScript»
er **modbevist**. DIL er JSON med et positionsbaseret egenskabsskema, CEL som
dynamiske værdier og JSON Patch til opdatering.

Vores `jarvis-ui` er også JSON. Forskellen er tre ting:

1. **Strengere skema** — properties er indeksbaserede klasser, ikke frie nøgler
2. **CEL-bindings** — værdier kan være udtryk, ikke kun literaler
3. **Inkrementelle patches** — fladen kan opdateres uden genrendering

Det er tre udvidelser af noget vi har, ikke et sprogskifte.
