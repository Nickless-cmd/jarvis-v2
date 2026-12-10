# Skip-reply v2, del B — Jarvis skal selv vide det (prompt-vejledning om no-reply)

> **RETTELSE 2026-12-10 (GPT's PR #29-review, P1):** §5.2 punkt 2 i dette dokument
> lod runtime genbruge den deterministiske gates sentinel-lukning
> (`message_start(run_id="skipped")`) også for model-valgt `no_reply` inde i en
> allerede startet tur. Det er forkert: en startet tur har et autoritativt
> `run_id`, livscyklus, usage og evt. allerede streamet tekst/tools, og den
> beholder sin reelle run-identitet — ingen anden `message_start`, ingen
> phantom-run. Den rettede lukning står i
> `docs/specs/2026-12-10-skip-reply-v2-no-reply-design.md`, afsnittet "Rettet
> lukning for model-valgt no-reply". Resten af dokumentet er uændret fra
> undersøgelsen 2026-12-09.

**Status:** READ-ONLY undersøgelse + udkast. Intet er ændret i repoet, ingen push, ingen PR.
**Dato:** 2026-12-09. **Merge-basis:** PR #28 merget i main (merge `c01e94a2b35a`).
**Læst via:** GitHub read-tools på `Nickless-cmd/jarvis-v2` (main) + lokale base-filer i
`~/workspace/jarvis-skip-reply-v2/base/` og `~/workspace/jarvis-skip-reply-pr/`.

## 1. Konklusion

Jarvis har i dag **én vag stilheds-regel og ingen brugbar stilheds-mekanisme**:

- `workspace/default/VISIBLE_CHAT_RULES.md` siger "Stilhed er et gyldigt svar", men giver
  ingen kriterier, ingen reaktions-semantik og ingen måde at udføre stilheden på.
- Den deterministiske gate fra PR #28 (`core/services/reply_decision.py`) kan tie stille
  **før** et run starter — men når først et run er startet, har modellen ingen typet vej
  til at ende turen uden svar. Tom tekst er ikke en vej (den ligner trunkering/fejl, og
  tekstløse ture har allerede livscyklus-farer — se STATUS.md 2026-12-09 om tool-less
  waves der aldrig nåede `afgoer_segment_udfald`).
- `react_to_message`-værktøjet kan **ikke** bruges som stilheds-mekanisme: det kræver et
  aktivt kørende run og siger selv "Never start another turn merely to react"
  (`core/tools/message_reaction_tools.py`).

**Anbefalingen:** ét kort regelblok, ét sted — i den globale `output_discipline.py`
(begge modes, se §4) — plus et eksplicit typet terminalt udfald (`no_reply`-værktøjskald,
se §5) der genbruger PR #28's lukning (`reply_skipped`). Ingen ny sektionsfil, ingen
konkurrerende regelblok, ingen ændring i `code_mode.py` (golden-frosset).

## 2. Fund: prompt-infrastrukturen

### 2.1 Samling og cache-grænse

| Sted | Hvad det gør | Kilde |
|---|---|---|
| `core/services/prompt_contract.py:479` | `build_visible_stable_prefix()` — bygger KUN det stabile, cachebare præfiks | repo, main |
| `core/services/prompt_contract.py:706` | `build_visible_chat_prompt_assembly()` — fuld tur-samling (turn-scoped cache) | repo, main |
| `core/services/prompt_contract.py:58` | `DYNAMIC_TAIL_SENTINEL = "⟦◆DYNAMIC-TAIL-DO-NOT-CACHE◆⟧"` — dynamisk hale, aldrig cachet | repo, main |
| `core/services/prompt_contract.py:4352` | `_visible_chat_rules_instruction()` — loader `VISIBLE_CHAT_RULES.md` fra workspace, fallback til `workspace/templates/` | repo, main |
| `core/services/prompt_contract.py:2949-2950` | `placer_sektioner()` fra `core/services/prompt_sections/section_placement.py` — ejerskab af hvilken sektion der ligger hvor | repo, main |
| `core/services/prompt_contract.py:2910` | `_run_budget_selection()` — budgetstyring; ny sektion uden budgetpost fejler (`tests/test_prompt_section_contract.py`) | repo + `docs/analysis/2026-12-09-capability-awareness-afsluttende-accept.md` §2 |
| `core/services/prompt_mode_layout.py` | V2: stabile mode-kontrakter i det cachebare præfiks, dynamik i halen. Kill switch via env/config. V3 scope-stabile blokke (default fra) | repo, main |
| `core/services/prompt_mode_layout.py` | `filter_visible_rules()` — filtrerer chat-only linjer ud af code mode og omvendt | repo, main |
| `core/services/prompt_mode_layout.py` | `recency_anchor()` — kort cache-sen påmindelse pr. tur (chat/code) | repo, main |

Målt tilstand (capability-awareness fase A/B, 2026-12-09): sammensat prompt 126.299 tegn /
31.574 tokens / 77 sektioner; `prompt_sections/` ~50 filer, 406.151 bytes. Største sektion:
Code Mode-rammen 20.321 tegn. Cache-præfiks målt 64.147 tegn, byte-identisk præfiks af live
(afsluttende accept §5).

### 2.2 Hvor chat- vs. code-mode prompten lever

**Chat mode** — `core/services/prompt_sections/chat_mode.py`:

- `_visible_mode_orientation_instruction()` — "Du er i CHAT MODE — samtalen er rummet,
  ikke en arbejdsstation." Førsteprioritet: svar, forklar, undersøg og rådgiv.
- Toneblokken `## Tone (chat)` (`_chat_tone_content()`): "Reager først, når en reaktion
  giver mening" — den nærmeste eksisterende formulering af selektiv reaktion, men den
  handler om *hvordan* der reageres, ikke *om* der skal svares.
- Samme sektion hænger `chat_conversation_rules.section()` på ("## Sådan taler jeg
  (samtale)") og `CHAT_MODE_HOW_I_TALK` fra `visible_chat_pragmatics.py`.
- Ingen mode uden signal (ældre klient/mobil uden mode) behandles som chat mode.

**Code mode** — `core/services/prompt_sections/code_mode.py`:

- `base_section()` — "## Code mode: arbejdsadfærd". Kun code scope; "Runtime-policy,
  approvals og repositoryets AGENTS.md står over den; chat mode arver intet herfra."
- Regel 1: "**Opgaven betyder handling.** … udfør arbejdet i stedet for kun at bekræfte,
  foreslå en plan eller tilbyde at fortsætte." — **denne regel står over enhver
  stilheds-regel i code mode**: en åben opgave må aldrig ties ihjel.
- `CODE_ANSWER_PRESENTATION` — `[[jarvis:answer]]`-markøren før det afsluttende svar
  (samme markør-mekanik som `output_discipline.py`).

**Begge modes** — `core/services/prompt_sections/output_discipline.py`:

- `_output_discipline_instruction(*, strength, scope="chat")` — global output-disciplin.
- "Your terminal, tool-free response completes the current turn." — den eksisterende
  terminal-begrebsramme, som no-reply skal hænges på (se §5).
- `suggest_next_task` / `pause_and_ask`-reglerne (fase A/B: linje 86-108) — præcedens for
  en værktøjskald-der-afslutter-turen: "call pause_and_ask and END your turn there".
- `scope`-parameteren: i code mode udelades de to blokke der duplikeres af `code_mode.py`
  regel 15-16 ("i code mode bærer kontrakten dem allerede"). **En no-reply-blok skal
  ligge uden for den scope-betingede del, så den når begge modes.**

**Chat-only samtale-regler** — `core/services/chat_conversation_rules.py`:

- `section()` — "## Sådan taler jeg (samtale)". Gælder KUN chat-scope; code mode returnerer
  `None`. Live killswitch via `state/chat_conversation_rules.json` (`enabled()`
  læses ved hver prompt-build; `kill()`/`revive()` uden genstart).
- "Svaret er færdigt, når det er givet." — ejer i dag afslutnings-semantikken i chat.
  No-reply må ikke konkurrere med denne linje; den skal henvise til den samme
  afslutnings-forståelse (se §4).

### 2.3 Capabilities / scope — hvad modellen må

| Sted | Fund |
|---|---|
| `core/tools/tool_scoping.py` | `react_to_message` står i **både** chat- og code-scope-listerne; kommentar: "reglen staar i prompten" |
| `core/tools/message_reaction_tools.py` | `react_to_message`: kræver aktivt kørende run (`visible_runs … status='running'`, scope chat/code); beskrivelsen siger "Optionally express one emoji … alongside existing work in this turn. No reaction is valid. … Never start another turn merely to react." |
| `docs/reference/CAPABILITIES.md` | `react_to_message` listet som native capability |
| `core/services/prompt_sections/visible_capability_truth.py` + `chat_capability.py` | Capability-sandhed genereres fra det faktiske katalog (`allowed_tool_names(scope=…)`), så prompt og katalog ikke kan skilles (fase D, lag 3) |

**Konsekvens:** En prompt-regel må ikke love modellen en reaktions-vej den ikke har.
Reaktionen ved stilhed registreres af **runtime** via `registrer_jarvis_reaktion`
(som PR #28 gør), ikke af modellen via `react_to_message`.

### 2.4 Eksisterende stilheds-regel — vag, ufuldstændig, delvist mode-filtreret

`workspace/default/VISIBLE_CHAT_RULES.md` (indlæses i det stabile præfiks):

```markdown
## Stilhed som kommunikation

Jeg har lov til at svare med stilhed eller en kort pause-sætning.
Stilhed er et gyldigt svar — kommunikation, ikke fejl.
Ikke alt behøver et svar lige nu.
```

Problemer:

1. **Ingen kriterier** — hvornår? Hvad er en kvittering, hvad er en opgave? Modellen kan
   ikke skelne, og PR #28's deterministiske whitelist findes ikke i prompten.
2. **"eller en kort pause-sætning"** — modsiger PR #28's ægte stilhed (ingen
   assistent-række, ingen boble). En pause-sætning er et svar, ikke stilhed.
3. **Ingen udførelse** — der står ikke hvordan stilhed udtrykkes; tom tekst er ikke
   defineret som gyldig.
4. **Ingen reaktions-semantik** — om stilheden må/kal kvitteres med emoji, og med hvilken.
5. **Mode-uklarhed** — `filter_visible_rules()` (`prompt_mode_layout.py`) dropper
   template-filens engelske "**Silence and authenticity:**"-linje i code mode, men den
   danske "## Stilhed som kommunikation" i `workspace/default/` står ikke på drop-listen.
   Om den når code mode, afhænger af hvilken fil der loades som kilde — **skal verificeres
   ved implementering, ikke antages her.**

Denne sektion skal **erstattes/præciseres, ikke suppleres** — ellers står der to
stilheds-regler med forskellig strenghed.

## 3. Codex' fælles workflow/promptdesign A–D — fund og afgrænsning

**Ærligt fund: intet dokument i repoet matcher navnet "promptdesign A–D".** Søgt
(2026-12-09, GitHub code search, scope `repo:Nickless-cmd/jarvis-v2`):

- `promptdesign` → 0 hits. `prompt-design` → 0 hits. `promptdesign A` → 0 hits.
- `fælles workflow` → 17 hits, alle urelaterede (lexical, CI-watch, desk-specs m.m.).
- `Mulighed A` / `Variant A` → kun støj, ingen promptdesign-dokumenter.
- `jarvis-desk prompt design` → generelle desk-designspecs (foundation, conversation UI,
  visible runs), ingen promptdesign A–D.
- `workflow prompt` → `core/services/prompt_workflow_contract.py` m.fl., men intet
  A–D-dokument.

**Nærmeste match — og det koordineringsgrundlag dette udkast bruger — er Codex'
capability-awareness-serie, sideopgave `side-42c956ef7a` (2026-12-09):**

- `docs/analysis/2026-12-09-capability-awareness-fase-a-b.md` — **A**: kildeinventar,
  **B**: prompt-audit (126.299 tegn / 77 sektioner, dublet-audit).
- `docs/analysis/2026-12-09-capability-awareness-fase-c-f.md` — **C**: kompetencer,
  **D**: de fire lag, **E**: accept, **F**: leverancer.
- `docs/analysis/2026-12-09-capability-awareness-afsluttende-accept.md` — accept med
  sektionkontrakt og cache-måling.

**Fase D's fire lag — her hører no-reply hjemme:**

| Lag | Indhold | No-reply's plads |
|---|---|---|
| Lag 1: Core Rules | dedupliceret, ingen identiske instrukser (≥45 tegn) | Ingen ny core-regel |
| Lag 2: Operational Guidelines | hvordan arbejdet udføres; her står `suggest_next_task`/`pause_and_ask` | **Her: no-reply-reglen, som én guideline i `output_discipline.py`** |
| Lag 3: Capability Awareness | scope-afledt sandhed (`visible_capability_truth.py`, `chat_capability.py`) | Reaktions-muligheden beskrives kun så langt kataloget rækker; ingen opdigtet capability |
| Lag 4: Runtime Enforcement | gater, budget, leases, approval-claims | **Her: den deterministiske gate (`reply_decision.py`) + det terminale udfald (§5)** |

**Koordineringspunkter fra fase D, der direkte styrer dette udkast:**

1. **Dubletten:** `suggest_next_task`/`pause_and_ask` står i både `output_discipline.py`
   og `code_mode.py` regel 15-16. Fase D's anbefaling: konsolider i `output_discipline`,
   lad `code_mode` pege med én linje — men det er **blokeret af golden-gaten** (se §6).
   No-reply må ikke gentage den fejl: **én formulering, ét sted, krydshenvisning højst
   én linje andre steder.**
2. **"Der skal ikke bygges noget nyt her"** (lag 3): ingen ny registry, ingen ny
   sektionsfil, ingen ny parallel arkitektur. No-reply genbruger eksisterende sektion,
   eksisterende reaktions-lagring og eksisterende `reply_skipped`-event.
3. **Adfærd vs. viden:** fase E skelner målt viden fra ændret adfærd. Dette udkast ændrer
   ingen adfærd — det er tekst + terminalt udfald, og adfærden skal måles bagefter
   (se §7).

**Forbehold:** hvis "promptdesign A–D" findes uden for repoet (fx i Nexus-fællesrummet),
er det ikke læst her. Parent bedes bekræfte, om serien ovenfor er det mente grundlag,
eller om et A–D-dokument skal hentes fra Nexus før implementering.

## 4. Placering — hvor reglen hører hjemme

### 4.1 Primær placering (én sandhed)

**`core/services/prompt_sections/output_discipline.py`, i `_output_discipline_instruction()`,
uden for den scope-betingede del** — så den når både chat og code. Begrundelse:

- Den er allerede den globale sektion i begge modes (chat: 5.364 tegn, code: 3.773 tegn
  efter dedup — afsluttende accept §5) og ejer terminal-semantikken ("Your terminal,
  tool-free response completes the current turn") og `pause_and_ask`-præcedensen for
  "kald der afslutter turen".
- Udvidelse af en eksisterende sektion kræver **ingen ny budgetpost** i
  `_run_budget_selection` (sektionskontrakten i `tests/test_prompt_section_contract.py`
  fælder kun *nye* sektioner uden budgetpost). En ny sektionsfil ville kræve budgetpost
  + manifest-opdatering + ny cache-epoke uden gevinst.
- Den ligger i det cachebare præfiks (output-disciplinen er "inden for det varmede
  område", afsluttende accept §5), så reglen er stabil på tværs af ture — ikke
  hale-afhængig.

### 4.2 Hvad der IKKE røres — og hvorfor

| Fil / sted | Grund |
|---|---|
| `core/services/prompt_sections/code_mode.py` | **Golden-frosset.** `tests/golden/code_mode_request.json` fryser Code Mode byte-identisk via `system_sha256`. Testens docstring: "Fejler en test her, har en Chat-ændring rørt Code — ret Chat-ændringen, opdatér IKKE golden uden at Bjørn har accepteret at Code Mode må ændres." (fase C–F, §BLOKERING). Enhver ændring — også en rettelse — kræver Bjørns accept + golden-regenerering. |
| `core/services/prompt_sections/chat_mode.py` | Ingen ny regelblok her; chat-nuancen dækkes af den globale regel + den eksisterende tone-linje "Reager først, når en reaktion giver mening". Højst én krydshenvisning ved implementering. |
| `core/services/chat_conversation_rules.py` | Chat-only, ejer afslutning/spørgsmål. Ingen dublet; den globale regel er overordnet. Killswitch-mønsteret herfra (live `enabled()` pr. prompt-build) bør genbruges som reversibilitet for no-reply-reglen. |
| `workspace/default/VISIBLE_CHAT_RULES.md` | **Erstat** "## Stilhed som kommunikation" med den præcise regel (eller lad den pege på den globale regel) — men det er en workspace-fil i runtime-hjemmet, ikke kun repoet: `workspace/default/` loades før, `workspace/templates/` er fallback. Begge filer skal holdes ens, ellers divergerer fallback. |
| `core/services/selective_attention.py` | Udtrykkeligt uden for scope (PR #28: fokus-modulation, ikke svar-gate). |
| `core/services/prompt_contract.py` (samlingsrækkefølge) | Rækkefølgen er cache-bærende: warmer-præfiks skal være byte-identisk præfiks af live (`test_warmer_prefix_is_byte_identical_prefix_of_live`). Ingen omrokering. |
| `core/services/prompt_mode_layout.py` | Layout-politik røres ikke; V2/V3-killswitches genbruges som de er. |

### 4.3 Beskyttede / låste filer — noteret, ikke rørt

- `AGENTS.md` (repo-root) — styrer Codex-arbejde, commit-attribution, boy-scout-regel
  (ingen fil over 1.500 linjer uden undtagelse; `prompt_contract.py` er 3.776 linjer og
  står på listen over filer der skal splittes ved berøring). **En prompt-ændring her er
  ikke en AGENTS.md-ændring.**
- `STATUS.md` — løbende changelog med daterede release-noter (218 KB). Opdateres kun
  gennem den normale release-proces, ikke som del af denne opgave.
- `DEVLOG.md` — **ingen DEVLOG.md-fil fundet i repo-root ved denne søgning** (kun
  omtaler i andre docs). Behandles som beskyttet efter opgavebeskrivelsen: oprettes
  eller redigeres ikke her.
- `docs/JARVIS_V2_LOCKED_CHARTER.md` — låst charter. Røres ikke.
- `tests/golden/code_mode_request.json`, `tests/test_code_mode_unchanged.py`,
  `tests/code_mode_source_guard.py` — golden-vagter for Code Mode. Røres ikke uden
  Bjørns accept.
- `state/tool_tags.pinned.json` — et værktøj prompten beder om SKAL stå her
  (`output_discipline.py`-kommentarer om `vis_graf`/`vis_widget`). **Hvis det terminale
  udfald (§5) bliver et værktøj, skal det pinnes her** — ellers kan prompten bede om
  noget værktøjssættet ikke kan indfri.

## 5. Terminalt udfald — model-valgt no-reply under eksisterende runtime

### 5.1 Problemet med de tre forbudte former

| Forbudt form | Hvorfor den fejler |
|---|---|
| **Tom tekst** | Kan ikke skelnes fra trunkering, streaming-fejl eller et afbrudt run. Tekstløse ture har allerede livscyklus-farer (STATUS.md 2026-12-09: tool-less waves nåede aldrig `afgoer_segment_udfald`, opgaven blev hængende som `running`). En tom assistent-række er desuden præcis det PR #28 undgår ("stilhed er stilhed, ikke et tomt svar"). |
| **Falsk failure** | En fejl ville udløse retry/recovery, forurene diagnostik og `execution_budget_calls` med falske `unknown_outcome`-rækker (fase C: `reconciled` er i forvejen 0 for alle 6.169 kald). Stilhed er et gyldigt udfald, ikke en fejl. |
| **Hemmelig magic marker i prosa** | En prosa-markør kan lække til brugeren, strippes forkert, konkurrere med `[[jarvis:answer]]` og omgås ved at modellen skriver markøren som almindelig tekst. Den er ikke typet og ikke validerbar. |

### 5.2 Designet: ét typet værktøjskald, der lukker turen

**Repræsentation:** et dedikeret, typet værktøjskald — arbejdsnavn `no_reply` (endeligt
navn fastlægges ved implementering; det skal pinnes i `state/tool_tags.pinned.json`
og stå i tool-kataloget, så prompt og katalog ikke skilles, jf. lag 3).

```json
{
  "name": "no_reply",
  "arguments": {
    "reason": "acknowledgement | already_answered | nothing_to_add",
    "reaction": "🙂 | 🙏 | <ét emoji fra SUPPORTED_REACTIONS> | \"\""
  }
}
```

- `reason` er en **enum**, ikke fri tekst: lukket mængde, logbar, målbar. Samme
  lukkethedsprincip som `reply_decision.py`s whitelist.
- `reaction` er valgfri og bundet til det kuraterede repertoire
  (`SUPPORTED_REACTIONS` fra `message_feedback.py`, samme som PR #28). Tom streng =
  ingen reaktion. "Ingen reaktion er gyldig" — samme semantik som `react_to_message`.
- Kaldet er **den eneste output i turen**. Skriver modellen prosa ved siden af kaldet,
  er det en modsigelse, og kaldet er ugyldigt: turen leveres som et normalt svar
  (fail-closed — prosa vinder over stilhed).

**Hvem der må vælge det:** kun den synlige model, kun i en allerede startet synlig tur
(chat- eller code-scope), kun efter at den deterministiske gate har ladet beskeden
passere (dvs. beskeden var *ikke* en ren kvittering efter PR #28's whitelist — modellens
valg tilføjer det gaten ikke kan: historik og kontekst, fx tier-2 "ok" efter et udsagn).
Aldrig i autonome/agent-runs, aldrig som erstatning for `pause_and_ask` (et spørgsmål der
kræver Bjørns beslutning skal stadig ende i `pause_and_ask`, ikke i stilhed), aldrig når
der ligger en åben opgave (code mode regel 1: "Opgaven betyder handling" står over
stilheds-reglen).

**Hvordan det terminerer rent:**

1. Runtime genkender kaldet som terminalt — samme mekanisme-familie som `pause_and_ask`
   ("call pause_and_ask and END your turn there"): **ingen tool-resultat-runde retur til
   modellen, ingen ny runde, ingen retry**.
2. Runtime lukker turen med den eksisterende lukning fra PR #28
   (`_skipped_v2_response` i `apps/api/jarvis_api/routes/chat_stream_v2.py:250-283`):
   `message_start(run_id="skipped")` → `system_event(kind="reply_skipped",
   payload={reason: "model_no_reply:<grund>", reaction})` →
   `message_delta(stop_reason="end_turn")` → `message_stop`. **Ingen content-blok,
   ingen assistent-række persisteres, ingen boble i Desk/PWA/mobil.**
3. Discord: samme lukning som den deterministiske gate
   (`core/services/discord_gateway.py:1485-1510`): `return` fra `on_message` efter
   valgfri `registrer_jarvis_reaktion` + Discord-reaktion på beskeden.
4. Stop-årsagen registreres som `end_turn` / udfald `no_reply` — **ikke** som fejl,
   ikke som `unknown_outcome`, ikke som afbrudt. Turn-trace/ledger skal kunne skelne
   `deterministic_skip` fra `model_no_reply` via `reason`-feltet.
5. Reaktionen registreres af **runtime** via `registrer_jarvis_reaktion` (som PR #28),
   ikke af modellen via `react_to_message` — fordi det værktøj kræver et kørende run
   og forbyder at starte en tur blot for at reagere.

**Fail-closed-regler for udfaldet:**

- Ukendt `reason`, ukendt emoji, kald uden for en synlig tur, eller runtime der ikke
  genkender kaldet → **normalt svar**. En fejl må aldrig spærre en tur (samme princip
  som PR #28).
- Ved enhver tvivl om beskeden bærer spørgsmål, opgave, beslutning eller ny information
  → **svar**. Modellens skøn er underlagt samme fail-closed-regel som gaten.
- `reply_skip_enabled = False` slår både gate og model-valgt stilhed fra (ét flag,
  én tilbagevenden til altid-svar).

### 5.3 Hvorfor dette ikke er en konkurrerende regelblok

Det terminale udfald er **den samme lukning** som PR #28's gate bruger (`reply_skipped`
+ `end_turn` + ingen række). Der indføres ingen ny event-kind, ingen ny klient-sti og
ingen ny lagring. Forskellen er kun *hvem* der træffer beslutningen (deterministisk gate
før run vs. model med historik under run) — og den forskel bæres af `reason`-feltet,
ikke af en ny mekanisme. Prompt-reglen (§4 + udkastet i `prompt_no_reply_draft.md`)
beskriver valget; runtime håndhæver lukningen. Det er lag 2 + lag 4, ikke to lag 2'er.

## 6. Acceptkriterier (inkl. DeepSeek-cache-gaten)

Disse er **krav, ikke claims**. Intet af dem er opfyldt af dette udkast.

### 6.1 DeepSeek-cache: promptændring er en ny prefix-epoke (hård gate)

Enhver ændring i det stabile præfiks — også få linjer i `output_discipline.py` — er en
ny cache-epoke. Før rollout skal alle fire være målt og grønne:

1. **Golden-review:** `tests/golden/code_mode_request.json` (`system_sha256`) + kildevagten
   `tests/test_code_mode_unchanged.py` + `tests/code_mode_source_guard.py`. En chat-ændring
   må ikke røre Code-golden; en code-ændring kræver **Bjørns accept før golden
   regenereres**. (Baggrund: golden-suiten stod 3 passed / 1 failed allerede før denne
   opgave, med et pre-eksisterende mismatch — observed `570a1f36…`, expected `c47bf781…`,
   `docs/analysis/2026-12-09-prompt-capture-implementation.md`. Golden er ikke
   regenereret. En ny ændring må ikke gemme sig bag det gamle mismatch.)
2. **Warm/live-paritet:** `test_warmer_prefix_is_byte_identical_prefix_of_live` grøn;
   warmer-cron forvarmer **begge** scope-varianter (chat + code) med den nye epoke, så
   den varmede cache rammer den tur den skal varme op til. (`prompt_contract.py:512-514,
   601-602`: byttes samlingsrækkefølgen, er præfikset ikke længere et præfiks af live.)
3. **Måling, ikke mavefornemmelse:** cache-hit-rate måles på matchede gentagelser
   (almindelig chat, reflekterende chat, substantiel code, tool-followup, kompakteret
   fortsættelse, autonom envelope — de seks scenarier fra prompt-capture-dokumentet)
   mod baseline fra før ændringen, med en støjbaseret accept-tærskel aftalt med Bjørn
   **før** rollout. Historisk reference: Time Pin i præfikset gav 0 % hit over 20 kald;
   levende tal i præfikset gav ~12 % (`prompt_contract.py:955-968, 1095-1097`). En ny
   epoke uden måling er ikke godkendt.
4. **Sektions-reconciliation:** prompt-capture + manifest (`visible_prompt_manifest.py`)
   afstemmes mod sektions-inventaret; den nye regel skal optræde præcis ét sted i den
   sammensatte prompt, i begge modes, og ingen anden sektion må være forsvundet lydløst
   (sektionskontrakten, `tests/test_prompt_section_contract.py`).

### 6.2 Adfærd

5. **Deterministisk gate uændret:** `tests/test_reply_decision.py` (17 tests) grøn;
   ingen ændring i `reply_decision.py`, `selective_attention.py` eller gate-placering.
6. **Ingen slugte opgaver:** spørgsmål, opgaver, beslutninger og ny information efter
   stilheds-kandidater besvares stadig (fail-closed-tests for model-valgt stilhed:
   "ok" efter spørgsmål = svar; "ok" efter udsagn = må tie stille).
7. **Ingen tomme bobler / hængende tilstand:** Desk/PWA/mobil viser ingen assistent-boble
   ved model-valgt stilhed; `streamReducer` forlader `working` på `message_stop`;
   ingen tool-less-wave livscyklus-fare (turen når sin terminale lukning, ingen
   hængende `running`).
8. **Terminalt udfald rent:** `reply_skipped` med `reason=model_no_reply:*` kan skelnes
   fra deterministisk skip i logs; ingen retry, ingen ekstra runde, ingen
   assistent-række persisteret; reaktion højst én emoji fra repertoiret.
9. **Capability-reconciliation:** ændres et værktøjsnavn i promptlaget, kræver
   commit-msg-hooken (`scripts/verify_capability_reconciliation.py`) en `Capability:`-linje.
10. **Reversibilitet:** reglen kan slås fra uden code-rollback (killswitch-mønster fra
    `chat_conversation_rules.py` og/eller `reply_skip_enabled`-flaget); default ved fejl
    er at svare.

## 7. Åbne verifikationspunkter (ikke afgjort i denne undersøgelse)

1. **"Promptdesign A–D":** bekræft om capability-awareness-serien (§3) er det mente
   grundlag, eller om et A–D-dokument skal hentes fra Nexus.
2. **Code-mode-rækkevidde af "Stilhed som kommunikation":** når den danske sektion i
   `workspace/default/VISIBLE_CHAT_RULES.md` loades via `_visible_chat_rules_instruction`,
   og `filter_visible_rules` kun dropper template-filens engelske linje — når den danske
   stilheds-regel så code mode i dag? Afgør om erstatningen skal ske ét eller to steder.
3. **Sprog i `output_discipline.py`:** filens regler er engelske, mode-sektionerne er
   danske. Udkastet er dansk (Jarvis' stemme, Bjørns default). Ved implementering:
   dansk som skrevet, eller engelsk for at matche filen? Anbefaling: dansk — det matcher
   `chat_mode.py`/`code_mode.py` og Bjørns dansk-by-default.
4. **Navn på det terminale værktøj** (`no_reply` er arbejdsnavn) + pinning i
   `state/tool_tags.pinned.json` + eventuel `Capability:`-linje.
5. **Tier-2-historik:** PR #28 noterede som opfølgning at "ok" efter et udsagn er
   kvittering, efter et spørgsmål et go-ahead. Model-valgt stilhed er netop tier 2 —
   men den deterministiske gate må ikke udvides med historik i samme ombæring uden
   særskilt beslutning.

## 8. Kilder (alle læst 2026-12-09, main)

- `core/services/prompt_contract.py` (231.941 bytes hentet; linjer citeret ovenfor)
- `core/services/prompt_sections/chat_mode.py`, `code_mode.py`, `output_discipline.py`
- `core/services/prompt_mode_layout.py`, `core/services/chat_conversation_rules.py`
- `core/services/prompt_sections/section_placement.py` (via `prompt_contract.py:2949`)
- `core/tools/tool_scoping.py`, `core/tools/message_reaction_tools.py`
- `workspace/default/VISIBLE_CHAT_RULES.md`, `workspace/templates/VISIBLE_CHAT_RULES.md`
  (via søgning), `docs/reference/CAPABILITIES.md` (via søgning)
- `docs/analysis/2026-12-09-capability-awareness-fase-a-b.md`,
  `2026-12-09-capability-awareness-fase-c-f.md`,
  `2026-12-09-capability-awareness-afsluttende-accept.md`,
  `2026-12-09-prompt-capture-implementation.md`
- `docs/JARVIS_V2_LOCKED_CHARTER.md` (via søgning), `AGENTS.md`, `STATUS.md` (uddrag)
- Lokalt: `core/services/reply_decision.py`,
  `tests/test_reply_decision.py`; PR-beskrivelsen i denne patch
  (`PR_BODY_WIP2.md`),
  `apps/api/jarvis_api/routes/chat_stream_v2.py` (gate + `_skipped_v2_response`),
  `core/services/discord_gateway.py` (gate), `core/runtime/settings.py`
  (`reply_skip_enabled`, default True)
- `~/workspace/jarvis-deep-dive/2026-12-09-jarvis-deep-dive.md` (baggrund: identitet
  som system, SOUL/IDENTITY loades ens uanset kanal)
