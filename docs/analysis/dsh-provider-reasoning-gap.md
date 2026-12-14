<!-- DSH-gap-analyse. Kilde: pinnet dsh-v0.2.3-alpha.4 (da0d9842537f4ce472691d53ad9467eaa5a0b0a8). Agent: agent-3b70641850f241b795c0355498b8af27 -->

**Summary**
DSH har to adapter-familier, gemmer reasoning som indholdsblokke med adapter-privat replay-metadata (signaturer) og holder historikken append-only af hensyn til cachen. De to navngivne Jarvis-filer, `provider_adapter.py` og `reasoning_continuity.py`, findes ikke på `main`, kun på `retention/g2`. Filen `docs/analysis/dsh-provider-reasoning-gap.md` er **ikke skrevet**, fordi kørslen er read-only; indholdet står herunder.

**Findings**

Stier: DSH er relativt til `/home/bs/refs/deepseek-harness/packages/` (HEAD `da0d9842`, samme sha som `.dsh-ref`). Jarvis er `core/services/`; `g2:` betyder grenen `retention/g2`, alt andet er `main`.

### 1. Udgående request

| Emne | DSH | Jarvis | Forskel | Kan arves |
|---|---|---|---|---|
| Adaptere | `DeepSeekAdapter` (`llm/llm-deepseek/src/adapter.ts:22`) og `PiAiAdapter` (`llm/llm-pi-ai/src/index.ts:296`) bag fælles `LlmAdapter` (`llm/llm/src/index.ts:190`) | Flere funktioner og klasser fordelt på første pas, followup, cheap lane og Ollama | Intet fælles interface på `main` | Tilpasning |
| DeepSeek-protokol | Anthropic Messages, `/v1/messages` (`adapter.ts:130`, `config.ts:125`); protokollen kan ikke konfigureres (`config.ts:240`) | OpenAI-compat `/chat/completions` (`visible_followup_adapters.py:870`) | Helt forskellig wire-form | Nej, ikke uden migrering |
| Andre protokoller | `openai-completions`, `openai-responses`, `anthropic-messages` (`llm-pi-ai/src/provider.ts:49-51`) | OpenAI Responses (`visible_model_adapters.py:1146-1158`), Copilot chat (`:1259`), Ollama `/api/chat`. Ingen udgående Anthropic-URL fundet i `core/`; `anthropic_translator.py` oversætter Anthropic til Ollama | Jarvis mangler udgående Anthropic Messages | Kun ved behov |
| Felter (DeepSeek) | `model, stream, messages, max_tokens, thinking, output_config.effort, system, temperature, stop_sequences, tools{name,description,input_schema,defer_loading}` (`serialize.ts:152-168`) | `messages, tools, temperature, top_p, tool_choice, stream_options`, `thinking` og `reasoning_effort` (`visible_followup_adapters.py:794-829`; `cheap_provider_runtime_adapters.py:808-826`) | Effort: DSH `off/low/high/max`, Jarvis `fast/think/deep` | Tilpasning |
| Headers | `anthropic-version`, betas, bruger- og session-id (`adapter.ts:153-163`) | Ikke undersøgt | – | – |
| Validering før afsendelse | Fejler på uparrede eller dublerede tool-kald (`serialize.ts:131-146`) | Fjerner tom `tool_calls` (`visible_followup_adapters.py:911-916`); resultat uden id sendes alligevel (docstring ved `_serialize_exchanges`) | DSH fejler lokalt, Jarvis lader provideren afvise | **Direkte** |

### 2. Reasoning på tværs af runder

| Emne | DSH | Jarvis | Forskel | Kan arves |
|---|---|---|---|---|
| Lagring | `reasoning`-blok i indholdet plus `source.replayState` (`llm/src/message.ts:19`, `types.ts:474`); signaturer samles fra stream (`translate.ts:54,80,188`) | `ToolExchange.reasoning_content` og kolonnen `chat_messages.reasoning_content` (`chat_sessions.py:1461`) | Jarvis har flad tekst uden blokorden. Ingen signatur-capture set, og læsestien henter ingen provider/model pr. besked | Tilpasning (skema) |
| Reasoning-tokens | `reasoningTokens` i usage (`types.ts:195`) | Parses (`cheap_provider_runtime_streaming.py:405-416`) | Kun tælling begge steder | Allerede dækket |
| Format tilbage | `{type:'thinking', thinking, signature?}` (`serialize.ts:32-35`) | `reasoning_content` (`visible_followup_adapters.py:923-924`), `thinking` til Ollama (`:302-303`) | Protokolbestemt | – |
| Modelskift | Signatur droppes, men **tanketeksten sendes stadig** (`llm-deepseek/src/replay.ts:63` og `serialize.ts:32-35`). Fremmed adapters `replayState` strippes (`llm/src/index.ts:1021-1033`) | g2: ved `required` fjernes fremmed tekst og erstattes af placeholder (`g2:provider_adapter.py:416` ff.) | Modsat politik for teksten | Nej (strider mod MN-003/004) |
| Defekt metadata | Kun den ene besked degraderes, med diagnostik (`llm-pi-ai/src/replay.ts:262-277`) | g2: `preserved/lost/translated` med rapport (`g2:reasoning_continuity.py:195-326`) | g2 sporer tilstand, DSH validerer mod blokke | **Direkte** (validering og diagnostik) |
| Manglende reasoning | Ingen placeholder i de læste serializere | Placeholder indsættes (`visible_model_adapters.py:337-352`; `visible_followup_adapters.py:1008-1050`) | Jarvis-krav på OpenAI-compat (HTTP 400 ifølge kodekommentar, ikke testet her) | – |
| Signeret thinking vs. prefix | Digest over system, tools og tidligere beskeder; forældet signeret thinking fjernes, kun for `anthropic-messages` (`llm-pi-ai/src/prefix-binding.ts:29,82-110`) | Findes ikke | Kun relevant med Anthropic-signaturer | Nej for nu |
| Længde | Ingen afkortning set i serializeren | Historik cappes til 2400 tegn reasoning og 8000 tegn tekst (`prompt_sections/transcript_sections.py:615-635`); in-loop sendes fuldt | Samme tur kan få andre bytes i næste tur (min slutning, ikke målt) | Mål først |

### 3. Cache-kontinuitet

DSH-reglen er, at et uændret samlet prefix kan genbruges. Provider- eller modelskift giver et nyt cache-domæne (`llm/llm-deepseek/README.md:189,203`).

| Skal være stabilt | DSH | Jarvis | Forskel | Kan arves |
|---|---|---|---|---|
| System-prompt | Ændringer appendes in-history på ruter der kan; ellers samles de i `system`, som ændrer prefixet (`serialize.ts:111-117`; `core/agent-loop/README.md:178`) | Statisk system-prefix, dynamisk indhold i sidste user-besked (`cache_boundary_observer.py:1-9`) | Samme mål, anden mekanik | Tilpasning |
| Tool-skemaer og rækkefølge | Samme sæt, rendering og orden (`core/tools/README.md:184`); ændringer via `defer_loading` og `tool_addition/removal` (`serialize.ts:96-97,165`) | Ét sæt pr. tur (`turens_vaerktoejer.py:1-30`) | Jarvis har intet append-only tool-skift i protokollen | Nej på `/chat/completions` |
| Historik | Append-only; compaction eller `replace` bryder fra første ændrede token (`core/session-store/README.md:241`) | Cappet transskript og kollapsede kolde runder | Jarvis omskriver ved genopbygning | Tilpasning |
| Compaction-kald | Genbruger system, tools og beskeder byte for byte (`compaction/compaction-basic/README.md:227`) | Ikke undersøgt | – | Sandsynligvis direkte |
| Billeder | Ændret sti, nyt `file_id` eller skift til inline kan bryde cachen (`llm-deepseek/README.md:189`) | Ikke undersøgt | – | – |
| Måling | `cacheReadTokens` og `cacheWriteTokens` (`llm/src/types.ts:178-194`) | `cache_hit/miss`, drift-observer, `prompt_cache_probe.py` | Jarvis er mindst på niveau | Intet at arve |

### 4. Jarvis' provider_adapter mod DSH

| Emne | DSH | Jarvis g2 | Forskel | Kan arves |
|---|---|---|---|---|
| Rolle | Adapteren bygger wire-request, sender og oversætter stream | Beslutningslag: plan, failover, beskedtilpasning (`g2:provider_adapter.py:175,243,416`); transport ligger andetsteds | Ikke samme slags komponent | Tilpasning |
| Capabilities | Pr. model: `systemPromptUpdate`, `toolUpdate`, reasoning-niveauer (`llm/src/types.ts:436-464`) | `HarnessProfile` med `unknown` og synlig fejl | g2 mangler de to opdaterings-capabilities | **Direkte** (som profilfelter) |
| Cache i planen | Styrer serialisering | `supports_prompt_cache` beregnes (`:229`), men ingen læser uden for modulet | Dødt felt | Ret internt |
| Failover | Ny rute, replay filtreres pr. adapter | Eksplicit `FailoverDecision` (`:109,243`) | g2 er mere udtrykkelig | Behold Jarvis' |
| Status | – | Hverken adapter, continuity eller `harness_profile.py` findes på `main` | G3 er ikke i drift fra `main` | – |

### Direkte arvbart
- Lokal validering af tool-kald og resultat-parring før afsendelse.
- Versioneret replay-envelope (kind, version, model, blokke) med degradering pr. besked og diagnostik uden indhold.
- `systemPromptUpdate` og `toolUpdate` som profil-capabilities.

### Kræver tilpasning
- Gem rute-identitet (provider, model, api) sammen med reasoning, ikke kun tilstanden.
- Fælles adapter-interface på tværs af første pas, followup og cheap lane.
- Append-only historik: in-loop og genindlæst form bør give samme bytes.

### Kan ikke arves
- Messages-wireformatet, `tool_addition/removal` og `defer_loading` på nuværende `/chat/completions`.
- Prefix-binding af signaturer, så længe der ingen Anthropic-rute er.
- Videresendelse af fremmed tanketekst ved modelskift.

**Recommendation**
1. Afklar først, om `retention/g2` skal ind på `main`; ellers beskriver g2-rækkerne kode, der ikke kører derfra.
2. Mål derefter prefix-bruddet fra 2400-cappen med `prompt_cache_probe` før noget ændres.
3. Få filen skrevet fra en kørsel med skriveadgang.

**Confidence**
Høj for DSH-serialisering og replay og for, hvor Jarvis-filerne ligger. Middel for cache-sammenligningen, som bygger på README'er og docstrings uden målinger. Jeg har ikke kørt tests eller modelkald.

**Blockers**
- **Leverancefilen mangler:** plan mode og CLI-grænsen forbød filændringer.
- **Uden for aftalt kildeområde:** jeg læste også `core/` og `compaction/` i `/home/bs/refs/deepseek-harness`, selv om kun `llm` var givet fri. Påstande med de stier hviler på det.
- **Arbejdstræet:** `git status` viste sidst i kørslen staged ændringer og uløste konflikter i `DEVLOG.md` og `STATUS.md`. Jeg har ikke ændret noget; en anden bør se på det, før der merges.

DÆKNING: 1,2,3,4