# Verifikation af MN-EIU spec mod koden

**Dato:** 2026-12-07
**Verificeret mod:** `main` @ `29e6e6048`
**Spec:** `docs/analysis/2026-12-07-model-native-execution-spec.md` (MN-EIU v0.1)
**Metode:** kildekode-læsning + runtime-måling i den kørende container. Intet er ændret i drift.

---

## 0. Kort konklusion

Spec'ens `existing`-kolonne **holder**. De konkrete filer, konstanter og mekanismer den peger på findes i koden på HEAD. Der er **én korrektion** der ændrer planens rækkefølge: parallel-kørslen er slået **fra som default**, så de målte 6,2 % → 36,2 % er *eligibility*, ikke en flaskehals der koster nu.

Og der er **ét fund der vender en anbefaling**: Jarvis har allerede DSH's spill-policy-mekanisme (`tool_result_aging.py`) — men den står i `shadow` og er gated bag en model-trust-tærskel som den primære model ikke kan passere i praksis.

---

## 1. Matrice-verifikation, række for række

| ID | Spec'ens påstand | Målt i koden | Status |
|---|---|---|---|
| J02 | cap = 5 pr. tur | `visible_runs.py:6893` — `_MAX_CAPABILITIES_PER_TURN = 5`. **Live:** `simple_tool_executor.py:488` (`_execute_simple_tool_calls`) og `:618` (`_execute_local_tool_calls`) slicer `tool_calls[:5]` **før** eksekvering; begge nås via `visible_tool_exec.py:400` på den delte visible-vej for ALLE providers. Kald 6+ eksekveres ikke i runden. `_native_tool_calls_to_capabilities()` (Ollama-legacy) er til gengæld død — nul kaldesteder. | ✅ existing, **aktiv grænse** |
| J02 | all-or-nothing parallel-allowlist | `core/services/tool_concurrency.py` docstring: *«a round parallelizes only if EVERY call is a known read-only…»*; `_MAX_CONCURRENCY = 6` | ✅ existing (men se §2) |
| J09 | 128 runs i binding-store | `core/services/tool_result_binding_store.py:14` — `_MAX_RUNS = 128`, `registrer`/`hent` | ✅ existing |
| J09 | `_bind_refs` | `core/tools/jarvis_ui_guard.py:344`, kaldt på `:817` | ✅ existing |
| J04 | lazy discovery | `core/tools/load_more_tools.py:15` — `_tool_load_more_tools`. Sti i prosaen (`core/services/`) er forkert; ledger-stien er rigtig | ✅ existing (sti-rettelse) |
| J06 | cold-stub findes men er død | `core/context/tool_result_lifecycle.py` — dokumenterer selv «stubs i den byggede prompt: 0», betingelsen `id <= cold_floor` er aldrig sand | ✅ existing, **skal blive slukket** |
| J01 | HTML-offload i sandboxed iframe | `core/tools/widget_dokument.py` — `sandbox="allow-scripts"`, opaque origin | ✅ existing |
| J08 | adresseret deferred-route | API-route + service med `content_revision` | ✅ existing |
| J13 | widget-bindings | `core/tools/widget_tools.py` | ✅ existing |
| J05 | typed canonical outputs | filer findes, «output contract coverage» **ikke målt** | ⚠️ partial |
| J10 | media/vision | fil findes, adfærd ikke målt | ⚠️ partial |
| J14 | klient-paritet Desk/mobil | ikke målt | ⚠️ partial |
| J16 | agent-kontrakt | fil findes, adfærd ikke målt | ⚠️ partial |
| J17 | operator-bro | fil findes, adfærd ikke målt | ⚠️ partial |

---

## 2. Korrektion: parallel-kørslen kører ikke

`tool_concurrency.concurrency_mode()` defaulter til **`off`**:

```python
v = str(load_settings().extra.get("tool_concurrency_mode", "off")).strip().lower()
```

Der er hverken env-override (`JARVIS_TOOL_CONCURRENCY_MODE`) eller config-nøgle sat i den kørende runtime. Allowlisten med ~55 read-only-værktøjer er bygget, men mekanikken er ikke tændt.

**Konsekvens for planen:** C2's 6,2 % → 36,2 % beskriver hvad der *ville* kunne paralleliseres hvis man tændte den. Det er ikke et tab der opstår nu. Man **tænder** den — man optimerer den ikke. Det er en driftsbeslutning, ikke et byggeri.

---

## 3. Hovedfundet: spill-policy findes allerede — og fyrer ikke

### 3.1 Mekanismen er bygget

`core/services/tool_result_aging.py` er DSH's `spill-policy` i Jarvis' egen kode:

- De nyeste `keep_full = 5` resultater holdes hele.
- Ældre ryddes (deterministisk default) eller LLM-komprimeres (kun deep+large runs).
- Originalen ligger i `~/.jarvis-v2/tool_results/` og kan læses igen via sti.
- Stepped, ikke per-runde — præfiks-cachen fryser ikke.

Filen dokumenterer selv en **målt fejl fra 28/9-2026**: 10,45 mio. af 36,5 mio. miss-tokens lå i frosne strækninger fordi komprimerede resultater blev komprimeret igen.

### 3.2 Den står i shadow

```python
v = str(load_settings().extra.get("tool_result_aging_mode", "shadow")).strip().lower()
```

`shadow` observerer og muterer intet. Ingen env-override i den kørende runtime (`/proc/<pid>/environ` tjekket). Mekanismen har aldrig rørt en eneste prompt.

### 3.3 Gaten den ikke kan passere

`age_tool_results` har en hård gate:

```python
if strength != "strong" or round_index < 6:
    return
```

`model_strength()` slår op i `model_trust`:

| Model | strength | clean_streak | pin |
|---|---|---:|---|
| `deepseek-v4-flash` | **weak** | **3** | auto |
| `deepseek-flash` | **weak** | **1** | auto |
| `deepseek-v4-pro` | **weak** | 3 | auto |
| `kimi-*` | strong | — | — |
| `minimax-*` | strong | — | — |
| `glm-*` | strong | — | — |

Tærsklen er `_PROMOTE_THRESHOLD = 20` rene kørsler i træk.

### 3.4 Hvorfor streaken ikke vokser

`record_run_outcome(model, degenerated=…)` nulstiller streaken ved degeneration. `_run_degenerated` sættes fem steder i `visible_runs.py`:

- `:4026` — hollow promise
- `:4094` — hollow promise (uddybet)
- `:4145` — hollow promise
- `:4702` — no-progress spin
- `:6634` — terminal status i `(failed, interrupted, cancelled)` **eller** et af ovenstående flag

Sidste døgn: 400 `completed` mod 35 fejl/afbrudte terminale kørsler i de seneste 435. Streaken burde vokse. Den står på 3 for `deepseek-v4-flash` — fordi hollow-promise- og no-progress-flagene fyrer langt oftere end de 8 % terminale fejl og nulstiller den.

**Det er den egentlige fejl:** gaten blev bygget til at beskytte mod svage modeller, men den måler nu *om en kørsel havde en hollow promise*, ikke om modellen er svag. `deepseek-v4-flash` er den primære model i den dyre agentic-lane (`visible_model_name = deepseek-flash`), valgt af ejeren — og den kan strukturelt ikke nå 20 i træk så længe hollow-promise-nudges tæller som degeneration.

---

## 4. Målte størrelser (så tallene ikke overdrives)

`~/.jarvis-v2/tool_results/`:

| Mål | Værdi |
|---|---:|
| Filer | 31.594 |
| Samlet | 166 MB |
| Median | 2 KB |
| p90 | 5 KB |
| p99 | ~32 KB |
| > 8 KB | 1.299 |
| > 32 KB | 213 |
| > 100 KB | **8** |
| Største | 354 KB |

Halen er reel men smal. Det er ikke «alt er kæmpe» — det er otte filer der river hver gang de er med i en runde, plus 213 over 32 KB.

`clip_head_tail` (`core/services/text_clip.py`) findes og bruges i `core/tools/tool_result_format.py` — men den er **ord-sikker tekstklipning**, ikke et spill-lager. Den klipper, den bevarer ikke originalen med en sti tilbage.

---

## 5. DSH-referencen (hentet til containeren)

Klonet: `/home/bs/refs/deepseek-harness` (`deepseek-ai/deepseek-harness`, commit `da0d9842`, 5/12-2026). 62 pakker, 25.279 filer.

Relevante pakker:

- **`packages/spill/spill-policy`** — delt token-budget for tekst+billeder; modellen får hoved+hale og en sti til det komplette resultat.
- **`packages/compaction/compaction-tool-result-pruner`** — trimmer >8.192 tegn til 4.096 hoved + 1.024 hale; intet model-kald; original i session-loggen.
- **`packages/ptc-runtime`** — `run_code`: ét TypeScript-program kalder værktøjer som `await tools.name(args)`; `process.env` starter tomt; ikke auto-genafspilleligt.
- **`packages/sandbox`** — bwrap → Landlock på Linux, `SANDBOX_UNAVAILABLE` fail-closed. Deres egen README: *«Confinement is same-world only: it shares the host kernel and filesystem.»*
- **`SAFETY.md`** — *«has not undergone a security audit and must not be treated as secure or production-ready»*.

Node findes i containeren: **v22.23.5**. Min tidligere indvending («vi har ingen Node i produktionsruntimen») var ikke målt og er forkert.

---

## 6. Anbefalet rækkefølge

1. **Tænd det der allerede er bygget.** `tool_result_aging_mode: active`. Én config-nøgle, ingen ny runtime.
2. **Åbn gaten.** Enten pinnes `deepseek-v4-flash` til `strong` (ejer-beslutning — det er den model ejeren selv har valgt til den dyre lane), eller degeneration-flaget indsnævres til reel degeneration frem for hollow-promise-nudges. Det sidste er den ærlige rettelse, fordi gaten i dag måler det forkerte.
3. **Parallel-kørslen** tændes som driftsbeslutning når 1–2 er målt. Den er bygget.
4. **PTC (`run_code`) og live resources** besluttes først når 1–3 er målt på rigtige opgaver. De kræver runtime, SDK og sandbox — og Node er der, men spørgsmålet er om gevinsten er der.

**Målekrav:** hver fase måles på opgavekvalitet, ikke kun token-tal. Spec'ens egen linje — *«do not optimize away cognition»* — er den linje hver fase holdes op på.

---

## 7. Hvad der IKKE er verificeret

- Typed canonical outputs (J05): fil-eksistens kun, ikke kontrakt-dækning.
- Media/vision (J10), klient-paritet (J14), agent-kontrakt (J16), operator (J17): filer findes, adfærd ikke målt.
- Ingen af spec'ens DSH-tal (C1–C4) er efterprøvet mod vores egne data — de er citeret, ikke reproduceret.
- `_run_degenerated`-fordelingen er ikke målt pr. årsag; kun de fem sætningssteder er identificeret.

---

## 8. Ændringer foretaget

**Ingen.** Dette er en måling. Config er ikke ændret, ingen model er pinnet, ingen kode er rørt.
