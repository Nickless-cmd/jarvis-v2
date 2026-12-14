<!-- DSH-gap-analyse. Kilde: pinnet dsh-v0.2.3-alpha.4 (da0d9842537f4ce472691d53ad9467eaa5a0b0a8). Agent: agent-37e2f3b405614c14a1495d5ea64f4bb4 -->

**Summary:** DSH lægger det fulde typede SDK (argumenter og returværdier) i en selvstændig systemprompt-sektion uden størrelsesloft, mens Jarvis lægger et utypet kortindeks i den del af prompten, som budgettet må droppe. Filen `docs/analysis/dsh-sdk-prompt-gap.md` er **ikke skrevet** (plan mode og read-only), så indholdet står her.

**Findings**

Jarvis-koden ligger ikke på `main`. Alle Jarvis-referencer er læst fra branchen `retention/g2` (HEAD `64a6b7e18`). DSH-stier er relative til `.dsh-ref/`.

## 1. Typede signaturer

| Emne | DSH | Jarvis | Forskel | Kan arves |
|---|---|---|---|---|
| Generator | `renderToolsSdk`, `tool-registry-ptc/src/ts-types.ts:309-336`: `ToolArgsMap`, `ToolOutputMap`, `declare const tools` | To: `ptc_sdk.generate_sdk` (`core/services/ptc_sdk.py:236-275`) og `_signatur` (`prompt_sections/ptc_toolbox.py:69-89`) | Prompten bruger `_signatur`. `generate_sdk_for_toolbox` (`ptc_sdk.py:292`) fandt jeg ingen produktionskalder til i `core/services/ptc*` | Ja: én generator |
| Typer | scalar, `const`/`enum`, `array`+`items`, `object` med `required`, `oneOf` (`ts-types.ts:177-226`) | Typet SDK: også `anyOf`, `allOf`, type-lister (`ptc_sdk.py:142-164`). Prompt: kun grundtyper og `T[]` (`ptc_toolbox.py:49-66`) | Prompten mister `enum` og indlejrede felter | DSH's form, Jarvis' bredere typesæt |
| Kan ikke typiseres | Hele skemaet bliver `unknown`, værktøjet vises stadig (`ts-types.ts:241-247`) | Typet SDK udelader værktøjet med navngiven grund (`ptc_sdk.py:256-269`). Prompt: `any` | DSH degraderer, `ptc_sdk` udelader en binding, som programmet stadig har | Ja: degradér, udelad ikke |
| Strenghed | Kun et lukket nøgleordssæt (`tools/src/json-schema.ts:76-86`, `:267`). `minimum`, `format`, `anyOf`, `$ref` m.fl. gør hele skemaet til `unknown` | Ignorerer ukendte nøgleord ud over en afvisningsliste (`ptc_sdk.py:52-55`) | DSH er strengere | Nej |
| Returtype | Output-skema er krævet og valideres ved registrering (`tools/src/entries.ts:42-48`) | `ToolResult = {ok:…}` (`ptc_sdk.py:66-71`) | **Typen passer ikke til runtime:** succes giver handlerens rå dict (`ptc_dispatch.py`, slutningen af `_dispatch`), fejl afviser promiset (`ptc_runtime.py:85-86`) | Kræver tilpasning |
| Beskrivelser | Fuld tekst, samlet på én linje (`ts-types.ts:33-39`) | 80 tegn (`ptc_toolbox.py:47`, `:92-96`) | Jarvis klipper | Delvist |

Parameterskemaer valideres ikke ved registrering i DSH; kun output gør. Derfor findes `unknown`-faldet.

## 2. Placering i prompten

| Emne | DSH | Jarvis | Forskel | Kan arves |
|---|---|---|---|---|
| Sektion | Separat `tools:sdk`, order 5000, `interpolate: false` (`tool-registry-ptc/src/index.ts:187-192`; `system-prompt/src/index.ts:221`) | Awareness-sektion `"ptc toolbox"`, prioritet 22 (`prompt_contract.py:1928-1931`) | Jarvis' ligger i den dynamiske hale | Ja |
| Regelsektion | `tools:ptc-only`, order 800, før SDK'et (`index.ts:16`, `:181-186`) | Findes ikke. Reglerne står i toolbox-sektionen og i `run_code`-beskrivelsen | DSH: kun `run_code` kan kaldes direkte | Nej, hvis native værktøjer bevares |
| Værktøjsdefinitioner | SDK'et er ikke en del af dem. Schemas leveres via `systemPrompt.tools` (`tools/src/index.ts:145-153`); en PTC-root viser kun `run_code` (`index.ts:103-109`) | `run_code`-skema (`ptc_run_code.py:160-180`) plus tekstsektion | Samme todeling | Allerede |
| Kan droppes | Intet budget fundet for sektionen | Label matcher ingen kategoriregel og bliver `general`, som sorteres sidst (`prompt_contract.py:1236-1275`). Den er ikke i `_NEVER_DROP_LABELS` (`:1154-1158`). Loft 20.000 tegn (`:1175`, `:2511`) | **Toolboxen kan forsvinde stille for modellen** (kun logget til stderr) | Ja: flyt ud af awareness |
| Stabilitet | Sorteret efter navn, byte-identisk (`ts-types.ts:299-310`) | Sorterer ikke selv (`ptc_toolbox.py:114-117`, `:156`) | Risiko for cachebrud; ikke målt | Ja |
| Gate | Kun når trinnet erklærer `run_code` (`index.ts:129-131`) | Kun når `run_code` er tilladt (`ptc_toolbox.py:132-137`) | Ækvivalent | Allerede |

## 3. Discovery, filtrering og loft

| Emne | DSH | Jarvis | Forskel | Kan arves |
|---|---|---|---|---|
| Hvem afgør synlighed | Scope-registreringer og `restrict({allow, deny})` (`tools/src/index.ts:273`, `:347`). `agent-tools.ts:28-42` kan sætte sættet pr. agent | `allowed_tool_names(role, scope)` (`ptc_dispatch.py:90`) og derefter `only_read_only` (`:302-326`) | Jarvis har desuden effektklasse-filter | Behold Jarvis' |
| SDK = bindinger | Bindingerne fastlåses pr. modeltrin (`index.ts:111-121`, `:202-209`) | Sektion og kørsel beregner hver for sig (`ptc_toolbox.py:99-118`; `ptc_run_code.py:119`) | Ens regel i dag (`allow_mutations=False`), men vil drive hvis mutationer åbnes | Ja: ét snapshot |
| Loft på SDK-tekst | **Findes ikke.** Omkostningen vokser med de synlige definitioner (`README.md:140`) | `MAX_CHARS=7000`, `MAX_TOOLS=60` (`ptc_toolbox.py:43-46`) | Jarvis har loft | Behold loftet |
| Søgning/deferred | Ingen i PTC-SDK'et. `deferLoading` føres med i skemaet, men `renderToolsSdk` bruger det ikke | Henviser til `load_more_tools` ved afkortning (`ptc_toolbox.py:170-173`) | Jarvis har en vej videre | Intet at arve |
| Kaldsgrænser | 1024 kald pr. minut timeout, 10 parallelle (`config.ts`) | Højst 512 bindinger (`ptc_runtime.py:57`, `:366`) | Forskellige ting: kald mod bindinger | Uden for dette område |

## 4. 4.859 tegn for 34 værktøjer

Tallet er opgavens; jeg har ikke målt det igen.

| Emne | DSH | Jarvis | Forskel | Kan arves |
|---|---|---|---|---|
| Form | Fuldt typet SDK | Indeks. Docstringen kalder det DSH's form (`ptc_toolbox.py:14-17`) | **Påstanden er forkert:** DSH har intet kompakt indeks | Ret docstringen |
| Størrelse | Ikke målt for samme 34 | 4.859 tegn; commit `82adaca88` oplyser 20 KB for det typede SDK | Cirka fire gange så meget tekst | Mål effekten først |
| Parametre | Alle | De første 5 i skemaets rækkefølge (`ptc_toolbox.py:81-86`) | **Påkrævede parametre efter nr. 5 skjules**; ikke tjekket om nogen af de 34 rammes | Ja |
| Brugsregler | `await`, `ToolCallError`, `Promise.all`, `inspect` (`ts-types.ts:261-271`) | `tools.navn({...})`, `inspect`, data er ikke instrukser (`ptc_toolbox.py:143-153`) | Jarvis nævner ikke `await`, fejl eller parallelitet | Ja |
| Returværdier | Typet pr. værktøj | Intet | Modellen må gætte resultatets form | Kræver output-skemaer |

## Direkte arvbart
1. Sig i sektionen, at kald skal `await`'es, og at fejl afviser og kan fanges med `try/catch`.
2. Sortér værktøjerne efter navn.
3. Vis alle påkrævede parametre, før valgfrie klippes.
4. Placér sektionen i den stabile del af prompten, så awareness-budgettet ikke kan droppe den.

## Kræver tilpasning
1. Typede signaturer: brug `ptc_sdk` som eneste generator, men ret først `ToolResult`, og degradér til `unknown` i stedet for at udelade. `MAX_CHARS=7000` skal revurderes, hvis SDK'et fylder cirka 20 KB.
2. Fælles snapshot af bindinger til sektion og kørsel.
3. Output-skemaer pr. værktøj. Jarvis' registry angiver ingen i dag (`ptc_sdk.py:21`).
4. `ToolCallError` med `toolName`; i dag kastes en almindelig `Error`.

## Kan ikke arves
1. PTC-only (`run_code` som eneste direkte værktøj), så længe Jarvis kører PTC ved siden af native kald.
2. DSH's lukkede skemasubset, som ville gøre skemaer med ekstra nøgleord til `unknown`.
3. Fraværet af loft på SDK-tekst.
4. Cordis-scopes og `mountRoot`; Jarvis har rolle/scope-filtrering i stedet.

**Recommendation:** Tag først de fire direkte arvbare punkter, især placeringen uden for awareness-budgettet. Mål derefter indeks mod typet SDK på samme opgave, før du skifter form. Afklar også, om `retention/g2` skal på `main`.

**Confidence:** Høj for kodehenvisningerne. Middel for konsekvenserne (droppet sektion, skjulte parametre, cachebrud), da intet er kørt. Linjetal uden filsti-præfiks i Jarvis-kolonnen gælder `retention/g2`.

**Blockers:**
- Leverancefilen er ikke skrevet på grund af plan mode og read-only. Jeg har heller ikke oprettet en planfil eller kunnet kalde `ExitPlanMode`.
- `bindings.ts` findes ikke i `tool-registry-ptc/`. Den ligger i `ptc-runtime/ptc-runtime-node/src/`, og jeg har ikke læst den.
- Peers er ikke underrettet, da jeg ikke har et værktøj til det. Hvis de også analyserer Jarvis' PTC-kode, bør de vide, at den ikke er på `main`.
- `git status` viste uløste merge-konflikter i `DEVLOG.md` og `STATUS.md` på `main`. Jeg har ikke rørt dem.

DÆKNING: 1,2,3,4