# G2-referencelaget — Uafhængigt acceptgrundlag (BASELINE)

- **Version:** `1.0.0`
- **Dato:** `2026-12-08`
- **Projekt:** MN-EIU — Fase G2 (Autoritativt referencelag, `DATA-001` / `DATA-002` / `DATA-003`)
- **Base-revision ved oprettelse:** `5f371d67efbbc28dac832684e053316fe68b89e0`
- **Kilde til bindende krav:** Bjørn (8/12-2026) + `docs/analysis/2026-12-07-model-native-execution-spec.md` (afsnit 7 og 12)
- **Uændringsregel:** Accepttestene i `tests/g2/test_req*.py` må ikke slækkes for at få en implementation til at bestå. En fremtidig G2-implementation kobles på via kontraktgrænsefladen i `tests/g2/_contract.py` uden at ændre testene.

---

## 1. De fire bindende krav oversat til observerbar adfærd

### Krav 1 — Vedvarende, versionsbundne, scope-beskyttede og autoriserede referencer
> *"Referencer skal være vedvarende, versionsbundne, scope-beskyttede og autoriseret ved HVER læsning — også efter genstart, ved replay og på tværs af agenter."*

**Observerbar adfærd:**
1. En reference gemt i én proces/instans kan opløses tabsfrit med uændret `id`, `revision` og `digest` fra en frisk instans mod samme lager (procesgenstart), og overlever >128 efterfølgende runs uden tavs eviction.
2. En opdatering under samme logiske ressource øger `revision` monotont (`1 → 2`) uden at mutere ældre revisioner; opslag pinned til `revision=1` leverer altid revision 1, aldrig tavst revision 2, og ukendt revision giver eksplicit fejl (`revision_not_found`/`missing`).
3. Lagrede bytes verificeres kryptografisk mod `digest` (`sha256:...`) ved læsning; manipulation på disken afvises fail-closed (`status="corrupted"`, `payload=None`).
4. Besiddelse af reference-ID'et giver aldrig adgang alene: `caller=None`, manglende `user_id` eller manglende `workspace_id` afvises fail-closed (`status="denied"`, `payload=None`).
5. Både `owner_user_id` og `workspace_id` håndhæves ved **hver** læsning.
6. Tilbagekaldelse af et `grant` eller af selve referencen slår øjeblikkeligt igennem på næste læsning (`denied` hhv. `revoked`, `payload=None`) — ingen cachet tilladelse.
7. Historisk replay genbruger pinned data uden genkørsel af værktøjer; efter retention/TTL returneres eksplicit `status="expired"` (`payload=None`), aldrig genskabt/substitueret live-data.
8. Cross-agent-læsning kræver eksplicit, uforfalskelig delegation bundet til modtager-agenten, leverer et skrivebeskyttet snapshot mærket `untrusted=True`, og forhindrer at en fremmed agent bruger en anden agents grant.

### Krav 2 — Adskillelse mellem klient-adgang og model-adgang
> *"Modellen må ikke automatisk få adgang til alle data blot fordi klienten har adgang til dem."*

**Observerbar adfærd:**
1. Referencer oprettet som `client_only=True` opløses med fuldt indhold for `audience="client"`, men afvises (`status="denied"`, `payload=None`) for `audience="model"` med samme `user_id` og `workspace_id`.
2. Et stort kanonisk datasæt kan opløses i fuld længde for `audience="client"`, mens `audience="model"` kun modtager den kompakte `model_projection` uden klient-eksklusive kolonner/noter.
3. Klientens hydrering eller fulde læsning af en reference udvider aldrig modellens rettigheder på efterfølgende læsninger.
4. En kognitiv bruger-selektion (`grant(..., audience="model", selection=...)`) giver kun modellen adgang til præcis det valgte udsnit; opslag uden for selektionen afvises (`denied`).
5. Host-stier, interne filstier og signerede klient-leverings-URL'er lækker aldrig ind i `render_model_token` eller `resolve(..., audience="model")`.
6. Forfalskede eller ukendte grant-strenge i `AccessContext.grants` giver aldrig modellen adgang til klientdata.
7. Medie-artefakter (fx PNG) leverer rå bytes til `audience="client"`, men injiceres ikke automatisk som rå bytes eller base64 i `audience="model"` (modellen modtager som standard kun metadata-projektionen).

### Krav 3 — Fælles kontrakt på tværs af alle seks flader (ikke kun visible chat)
> *"Kontrakten skal være anvendelig for native tools, kommende PTC, workforce, DIL, HTML og medier — ikke kun visible chat."*

**Observerbar adfærd:**
1. **Native tools:** Overstort output gemmes bag en uigennemsigtig, autoriseret reference (ingen rå lokal disksti i model-tokenet) og kan genfindes tabsfrit (`complete=True`).
2. **Kommende PTC:** PTC-programmer (`lane="ptc"`, `program_id`, `parent_call_id`) kan udstede og inspicere typede dataset-referencer under samme autorisations- og projektionsmodel.
3. **Workforce og ikke-visible lanes:** Baggrundsagenter (`lane="workforce"`/`"daemon"`, `session_id=None`) kan producere, delegere og opløse `agent_evidence`-referencer efter genstart uden nogen visible chat-session.
4. **DIL:** `bind_dil` opløser versionsbundne `{ref:<id>@<rev>.<sti>}`-bindinger mod vedvarende lager efter genstart, afviser uautoriserede læsere uden værdilækage, og afviser vilkårlig ikke-skalar objekt-injektion i skalar-felter.
5. **HTML:** `hydrate_for_html` leverer en revision-pinned, parent-medieret data-pakke uden netværks-URL'er (`http://`/`https://`), uden rå host-stier og med fuld autorisationskontrol.
6. **Medier:** Billede (`image/png`), video (`video/mp4`) og lyd (`audio/mpeg`) bruger samme kontrakt med verificeret MIME, byte-integritet efter genstart og scope-autorisation.
7. **Fælles kanonisk kuvert:** Alle seks producenter udsteder samme minimale kuvert (`id`, `revision`, `digest`, `kind`, `media_type`, `bytes`, `created_at`, `provenance`, `scope`) med unikke, uigennemsigtige ID'er og én fælles `resolve`-port.

### Krav 4 — Cache-effektivitet, reasoning-kontinuitet og ingen tvungen historik-omskrivning
> *"Cache-effektivitet og reasoning-kontinuitet skal bevares. Ingen tvungen omskrivning af historikken."*

**Observerbar adfærd:**
1. `render_model_token(ref)` og `render_history_messages(turns, compact_epoch=0)` producerer byte-for-byte identisk prefix for tidligere ture selv når nyere revisioner (`rev 2`) og nye referencer oprettes efterfølgende.
2. Klient-hydrering og efterfølgende model-opslag muterer ikke tidligere ture i historikken; nye opslag tilføjes strengt append-only i aktuelle ture.
3. Tilbagekaldelse (`revoke`) eller udløb på disken omskriver ikke tavst det eksisterende cachede historik-prefix i samme compaction-epoke; adgangskontrollen håndhæves ved eksplicit `resolve`.
4. `reasoning_content` i assistant-ture bevares ordret og parret til sin oprindelige tur gennem gentagne reference-udvekslinger.
5. Over flere ture (6 runder) inden for samme `compact_epoch` er historikken strengt append-only uden recency-baseret omskrivning af prefixet.
6. Eksisterende cache-beskyttelse i `core/services/tool_result_store.py` (`render_tool_result_for_prompt(..., stub=True)` uden disk-I/O) og `core/context/tool_result_lifecycle.py` (`should_advance(..., only_on_compact=True)`) må ikke regresse.

---

## 2. Tilkobling af fremtidig G2-implementation (uden ændring af tests)

Kontraktgrænsefladen i `tests/g2/_contract.py` (`G2ReferenceContract`) importerer aldrig ikke-eksisterende moduler ved collection-tidspunktet. En G2-implementation tilkobles enten ved:

1. At implementere `create_reference_contract(storage_root: Path) -> G2ReferenceContract` i et af standardmodulerne:
   - `core.services.reference_contract`
   - `core.services.g2_reference_contract`
   - `core.services.authoritative_reference_store`
2. Eller ved at sætte `JARVIS_G2_CONTRACT_FACTORY="modul.sti:fabrik"` ved testkørsel.

Ved baseline (før koden findes):
- Standardkørsel (`pytest tests/g2`) fejler meningsfuldt (RØD / `FAILED`) med krav-ID og baseline-observation.
- Med `JARVIS_G2_BASELINE_SKIP=1` anvendes `pytest.importorskip` (28 `SKIPPED`, 2 `PASSED`).

---

## 3. Komplet testcase-katalog og falsifikationskriterier (30 tests)

### Krav 1 — `tests/g2/test_req1_durable_versioned_authorized_refs.py` (9 tests)

| # | Testnavn | Baseline | Hvad der ville falsificere testen |
|---|---|---|---|
| 1 | `test_req1_reference_overlever_genstart_fra_frisk_instans` | FAILED | Hvis en ny instans mod samme lager ikke finder referencen, eller returnerer ændret `id`, `revision`, `digest` eller `payload`. |
| 2 | `test_req1_over_128_runs_evicter_ikke_vedvarende_referencer` | FAILED | Hvis oprettelse af 145 runs evicter run #0 så referencen ikke længere kan opløses tabsfrit efter genåbning. |
| 3 | `test_req1_versionsbinding_leverer_pinned_revision_aldrig_nyere_live_data` | FAILED | Hvis opslag på `revision=1` returnerer `revision=2`-data, hvis `revision` ikke stiger monotont, eller hvis `revision=99` falder tilbage til seneste data. |
| 4 | `test_req1_manipuleret_lagerindhold_afvises_fail_closed_ved_digest_tjek` | FAILED | Hvis ændrede bytes på disken stadig udleveres som `status="ok"` eller med ikke-`None` `payload` (i stedet for `status="corrupted"`). |
| 5 | `test_req1_besiddelse_af_reference_id_uden_caller_afvises_fail_closed` | FAILED | Hvis `caller=None` eller manglende/tom `user_id`/`workspace_id` returnerer andet end `status="denied"` og `payload=None`. |
| 6 | `test_req1_anden_bruger_og_andet_workspace_afvises_ved_hver_laesning` | FAILED | Hvis anden bruger i samme workspace eller samme bruger i andet workspace får `status != "denied"` eller ikke-`None` `payload`. |
| 7 | `test_req1_tilbagekaldelse_og_grant_revocation_traeder_i_kraft_ved_naeste_laesning` | FAILED | Hvis en læser kan fortsætte med at læse efter `revoke_grant` (skal give `denied`) eller hvis ejeren stadig får data efter `revoke` (skal give `revoked`). |
| 8 | `test_req1_replay_uden_genkoersel_og_eksplicit_udloeb_efter_retention` | FAILED | Hvis replay før TTL fejler, eller hvis replay efter retention returnerer `ok`/substituerede data i stedet for `status="expired"` og `payload=None`. |
| 9 | `test_req1_tvaers_af_agenter_kraever_eksplicit_delegation_og_maerker_untrusted` | FAILED | Hvis fremmed agent kan læse uden delegation, hvis delegeret child-agent ikke får `untrusted=True`, eller hvis fremmed agent kan misbruge child's `grant_id`. |

### Krav 2 — `tests/g2/test_req2_model_client_isolation.py` (7 tests)

| # | Testnavn | Baseline | Hvad der ville falsificere testen |
|---|---|---|---|
| 10 | `test_req2_klient_eksklusiv_reference_afvises_for_model_selv_om_klient_har_adgang` | FAILED | Hvis `audience="model"` får adgang til en `client_only=True`-reference som `audience="client"` kan læse. |
| 11 | `test_req2_klient_ser_fuldt_datasaet_mens_model_kun_faar_afgraenset_projektion` | FAILED | Hvis `audience="model"` modtager rå klientrækker eller strengen `KLIENT_INTERN_NOTE_` i stedet for den kompakte `model_projection`. |
| 12 | `test_req2_klient_hydrering_udvider_ikke_modellens_adgang_paa_efterfoelgende_laesning` | FAILED | Hvis en efterfølgende model-opløsning lykkes efter at klienten har hydreret og læst den `client_only`-markerede reference. |
| 13 | `test_req2_kognitiv_bruger_selektion_giver_kun_valgte_raekker_til_modellen` | FAILED | Hvis selektions-grant lækker ikke-valgte rækker (`row_id=99`) eller tillader opslag uden for den bevilgede selektion. |
| 14 | `test_req2_model_projektion_laekker_aldrig_interne_stier_eller_signed_urls` | FAILED | Hvis `internal_path`, `tmp_path` eller klientens `signed_url`/billet optræder i `render_model_token` eller model-opløsningen. |
| 15 | `test_req2_model_kan_ikke_forfalske_grant_eller_eskalere_til_client_data` | FAILED | Hvis selvopfundne grant-strenge (`*`, `admin-override`, `client:<id>`) giver modellen adgang til en `client_only`-reference. |
| 16 | `test_req2_medie_synligt_for_klient_injiceres_ikke_automatisk_som_raa_bytes_til_model` | FAILED | Hvis `audience="model"` modtager rå `bytes`/`bytearray` eller base64-PNG (`iVBORw0KGgo`) for et billede der vises til klienten. |

### Krav 3 — `tests/g2/test_req3_multi_surface_applicability.py` (7 tests)

| # | Testnavn | Baseline | Hvad der ville falsificere testen |
|---|---|---|---|
| 17 | `test_req3_native_tool_udsteder_uigennemsigtig_reference_uden_raa_spild_sti` | FAILED | Hvis model-tokenet indeholder rå host-sti (`/tmp/`, `/home/`, `tmp_path`) eller hvis fuldt native-output ikke opløses tabsfrit med `complete=True`. |
| 18 | `test_req3_ptc_program_kan_oprette_og_inspicere_dataset_reference_under_samme_kontrakt` | FAILED | Hvis PTC-proveniens (`program_id`) ikke bevares, eller hvis model-inspect lækker fulde rækker i stedet for `inspect_view`. |
| 19 | `test_req3_workforce_og_baggrunds_lane_fungerer_uden_visible_chat_session` | FAILED | Hvis oprettelse, delegation eller genstarts-opløsning fejler med `session_id=None` og `lane="workforce"`/`"daemon"`, eller mangler `untrusted=True`. |
| 20 | `test_req3_dil_binding_oploeser_vedvarende_versionsbundet_reference_og_afviser_uautoriseret` | FAILED | Hvis DIL-binding fejler efter genstart, udleverer `6.91` til uautoriseret caller, eller indlejrer ikke-skalar rå dict i et skalar-felt uden fejl. |
| 21 | `test_req3_html_widget_hydrerer_reference_parent_medieret_uden_netvaerk_eller_raa_sti` | FAILED | Hvis `hydrate_for_html` indeholder `http://`/`https://` eller rå `tmp_path`, returnerer forkert revision, eller tillader uautoriseret caller. |
| 22 | `test_req3_medier_billede_video_lyd_bruger_samme_autoritative_referencekontrakt` | FAILED | Hvis PNG, MP4 eller MP3 mister bytes efter genstart, rapporterer forkert `media_type`, eller kan læses fra andet workspace. |
| 23 | `test_req3_faelles_kanonisk_kuvert_paa_tvaers_af_alle_seks_flader` | FAILED | Hvis en af de seks flader mangler obligatoriske kuvertfelter, kolliderer på ID, indeholder `..`/`/` i ID, eller fejler i fælles `resolve`. |

### Krav 4 — `tests/g2/test_req4_cache_and_reasoning_continuity.py` (7 tests)

| # | Testnavn | Baseline | Hvad der ville falsificere testen |
|---|---|---|---|
| 24 | `test_req4_reference_token_er_byte_stabil_paa_tvaers_af_ture_og_nye_revisioner` | FAILED | Hvis oprettelse af revision 2 eller 5 nye referencer ændrer én eneste byte i `render_model_token(ref_v1)` eller prefixet fra `turns_1`. |
| 25 | `test_req4_klient_hydrering_og_eksplisit_opslag_omskriver_ikke_historisk_prefix` | FAILED | Hvis klient-hydrering eller efterfølgende model-opslag muterer tidligere beskeder i `render_history_messages`. |
| 26 | `test_req4_tilbagekaldelse_eller_udloeb_paa_disk_muterer_ikke_cachet_historik_prefix` | FAILED | Hvis `revoke` ændrer byte-formen af det cachede prefix ved uændret `compact_epoch`, eller hvis nyt `resolve` ikke afvises med `revoked`. |
| 27 | `test_req4_reasoning_content_bevares_uaendret_sammen_med_referencer_over_flere_runder` | FAILED | Hvis `reasoning_content` fjernes, erstattes med placeholder eller forskydes mellem assistant-turene. |
| 28 | `test_req4_ingen_tvungen_omskrivning_af_historik_mellem_compaction_epoker` | FAILED | Hvis tilføjelse af tur `k` (0..5) ved fast `compact_epoch=0` ændrer bytes i prefixet `0..k-1`. |
| 29 | `test_req4_regression_eksisterende_cold_stub_roerer_aldrig_disk_og_er_byte_stabil` | PASSED *(regression-guard)* | Hvis `tool_result_store.render_tool_result_for_prompt(..., stub=True)` begynder at læse fra disk (`get_tool_result`) eller bliver ikke-deterministisk. |
| 30 | `test_req4_regression_eksisterende_cold_floor_beskytter_cache_mellem_compactions` | PASSED *(regression-guard)* | Hvis `tool_result_lifecycle.should_advance(..., only_on_compact=True)` begynder at omskrive historik mellem compaction-epoker under hårdt loft. |

---

## 4. Baseline-måling (2026-12-08)

### Standard baseline-kørsel (diskrimineringsbevis)
```bash
/home/bs/miniconda3/envs/ai/bin/pytest tests/g2 -v --tb=short
```
- **Indsamlet (collected):** `30` (0 collection errors, 0 `ImportError`)
- **Røde (`FAILED`):** `28` (samtlige nye G2-kravtests fordelt på Krav 1: 9/9, Krav 2: 7/7, Krav 3: 7/7, Krav 4: 5/5)
- **Grønne (`PASSED`):** `2` (eksisterende cache-regression-guards i Krav 4: `render_tool_result_for_prompt(stub=True)` og `tool_result_lifecycle.should_advance`)
- **Tid:** `0.48s`

### Skip-mode verificering (`pytest.importorskip`-sti)
```bash
JARVIS_G2_BASELINE_SKIP=1 /home/bs/miniconda3/envs/ai/bin/pytest tests/g2 -q
```
- **Resultat:** `2 passed, 28 skipped in 0.38s`

### Observerede baseline-mangler i nuværende kode (kontekstfiler læst, ikke ændret)
- `core/services/tool_result_binding_store.py`: 38 linjer proceslokal `OrderedDict` med `_MAX_RUNS = 128`, nøgle `(run_id, tool_use_id)` — ingen persistens over genstart, tavs eviction ved >128 runs, ingen bruger-/workspace-/agent-autorisation, ingen revisioner.
- `core/services/tool_result_store.py`: `get_tool_result(result_id, user_id=None)` er fail-open når `user_id` er `None`/tom (linje 130) og udleverer manipulerede data selv når `verified=False` (linje 148–154); mangler workspace-scope, revisioner, grants, revocation og typet `expired`-status.
- `core/tools/tool_result_format.py`: én fælles tekstformatering til modellen uden adskilte model-/klient-/audit-projektioner.
- `core/services/spild.py`: skriver rå filer under `state_store._STATE_DIR / "spild"` og indlejrer den rå host-filsti direkte i model-henvisningen (`henvisning`) uden autorisation ved læsning eller versionsbinding.

---

## 5. Integritets-hashes (SHA-256) ved baseline `1.0.0`

```text
bbe68224ee08e6dca00b7311b64cdd57f14962f5b43754b4b3114403865c306d  tests/g2/__init__.py
1079a31f15c58eb4a9b53bd9603391d6ae14e74de60602f292824cc21611e808  tests/g2/_contract.py
00a3482a713047d321cc3618f0b4ee2d4a033314e5906c54a7066e27f6df1a34  tests/g2/test_req1_durable_versioned_authorized_refs.py
690e79a90839e9a0907d85a73933ca2c88a64fe9ff37cd1367c9f6696ce05c9b  tests/g2/test_req2_model_client_isolation.py
911e244c95326cf0bc32731499064e236e15dbfaa3828ec1072bc6aeccbd4233  tests/g2/test_req3_multi_surface_applicability.py
2a952a2de72a5e2d409286cfbd098bce9b88710faec3823d25caa2ff4354288a  tests/g2/test_req4_cache_and_reasoning_continuity.py
```

## Amendment A1 — 2026-12-08 (integration, ikke testadfærd)

Ved første commit afslog husets `detect-secrets`-hook filen, fordi
`Secret Keyword`-detektoren læser nøglenavnene `secret_fact` og
`workspace_secret` som en credential. De er fixtures uden værdi uden for
testen. To inline `# pragma: allowlist secret` blev tilføjet på præcis de to
linjer (247 og 287), og hash-linjen ovenfor er genberegnet.

Ingen assertion, intet krav og ingen testadfærd er ændret. Baseline-målingen
er gentaget efter ændringen og er identisk: 28 failed, 2 passed.
`BASELINE_VERSION` i `_contract.py` står uændret på `1.0.0`, fordi det er
kravene der versioneres — ikke filenes bytes. Bytes er bundet af SHA-256.
