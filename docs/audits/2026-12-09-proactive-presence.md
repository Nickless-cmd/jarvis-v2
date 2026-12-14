# Proactive Presence — dataflow audit

Dato: 2026-12-09. Auditgrundlag: denne worktrees `HEAD` før ændringerne i samme
commit.

## Operationel definition

En *mekanisme* er her et genbrugeligt producer-, beslutnings- eller delivery-trin,
der skaber, vælger eller leverer et selv-initieret presence-signal. Kildespecifikke
kaldere til den fælles candidate-kø (`development_ritual`, `kerne_curator`,
`repeated_requests` m.fl.) tælles samlet som kandidatoptag; ellers bliver samme
transportmekanisme talt én gang pr. caller. Rene helpers, read-only Mission Control-
projektioner, reaktive sikkerheds/infra-alarmer og brugerplanlagte tasks er uden for
scope. `peak_varsel` er med, fordi den selv vælger et tidsvindue og tager kontakt;
den er ikke et svar på en observeret fejl eller et eksplicit task-tick.

- **Teater:** producerens output læses ikke af en beslutning, promptsektion eller
  handling. Eventbus-lagring/observability alene er ikke en konsument.
- **Delvis:** outputtet når en beslutning eller prompt, men mekanismen tager ikke
  selv en brugerrettet handling.
- **Ægte:** outputtet ændrer durabel tilstand eller når en brugerrettet handling.

## Efterprøvede grundtal

- `ambient_presence.py` 158 linjer, `proactive_candidates.py` 572 og
  `proactivity_bridge.py` 466: **1.196 linjer** i alt.
- `rg -l -i proactiv core | wc -l`: **104 filer**, ikke 103.
- Den aktuelle checkout har desuden `core/services/proactive_presence.py` på 84
  linjer. Den er live fra `apps/api/jarvis_api/routes/presence.py:214-215` og kan
  derfor ikke udelades fra en nutidig audit.

## De 22 mekanismer før ændringen

| # | Mekanisme | Klasse | Producent → verificeret konsument/ende |
|---:|---|---|---|
| 1 | Ambient faseskift | Teater | `ambient_presence.py:63-92,114-151` publicerede `runtime.ambient_presence_signal`. `eventbus_central_bridge.py:41,735-739` konsumerer hele `runtime`-familien, men videresender kun event-metadata til Central-observability, aldrig payload til beslutning/prompt/handling. |
| 2 | Ambient timepuls | Teater | `ambient_presence.py:95-111` publicerede `runtime.ambient_presence_rhythm`; samme metadata-only familie-bro er eneste semantiske konsument. |
| 3 | Bekræftet drøm som ambient indsigt | Teater | `dream_carry_over.py:389-392` kaldte `ambient_presence.py:154-156`; output endte i samme ulæste ambient-event. |
| 4 | Kandidatoptag/dedup | Ægte | `proactive_candidates.py:283-367` skriver køen durabelt; alle source-specifikke producenter samles her, og `proactivity_bridge.py:182-203` samt `prompt_contract.py:3310` læser den. |
| 5 | Kandidat-expiry | Ægte | `proactive_candidates.py:415-434` ændrer status; produktionskalder i `approval_expiry_daemon.py:130-137`, som køres af `cluster_daemon_families.py:_infra_approval_expiry_live`. |
| 6 | Samtalerelevant “Siden sidst” | Delvis | `proactive_candidates.py:493-509` → prompt-assembly i `prompt_contract.py:3310`; den tager ikke selv en handling. |
| 7 | Mention-closure | Ægte | `proactive_candidates.py:512-537` → kaldes efter synligt svar i `visible_runs_learning_signals.py:105-107` og skriver terminal status. |
| 8 | Urgent bridge-outreach | Ægte | `proactivity_bridge.py:182-203,408-419` samler både `initiative_queue` og `proactive_candidates`, derefter `_route`, chat-persistens og source-status. |
| 9 | Fraværs-digest | Ægte | `proactivity_bridge.py:182-203,421-434` samler de samme to køer, derefter `_route`, chat-persistens og source-status efter ≥1 times fravær. |
| 10 | Opening/return claim | Ægte | `proactive_presence.py:35-84` → API-route `presence.py:214-215`; atomisk cross-device claim og feed-snapshot. |
| 11 | Nylig outbound prompt-substrate | Delvis | `proactive_outbound_substrate.py:101-129` → `prompt_contract.py:4605-4607`. |
| 12 | Graderet proactivity/verification-gate | Delvis | `gate_proactivity.py:26-56` → `reasoning_detectors.py:90`; påvirker beslutningsverdict. |
| 13 | Proactive question-gates | Ægte | `proactive_question_gate_tracking.py:52-147` persisterer og opdaterer status; self-report/conductor læser i `runtime_self_knowledge.py:350-351` og `prompt_sections/runtime_self_report.py:63-80`. |
| 14 | Proactive loop-lifecycle | Ægte | `proactive_loop_lifecycle_tracking.py:74-214` persisterer og lukker durable loops; loop runtime og prompt-self-report læser (`loop_runtime.py:29-37`, `runtime_self_report.py:63-80`). |
| 15 | Proaktiv context compaction | Ægte | `proactive_context_governor.py:145-187` → kaldt fra `prompt_contract.py:2177-2178`; udfører durabel snapshot+compact efter turen. |
| 16 | Initiative-wants i prompt | Delvis | `initiative_accumulator.py:247-253` → `prompt_sections/heartbeat_sections.py:530-533`. |
| 17 | Autonomous outreach | Ægte | `autonomous_outreach_daemon.py:252-350` → heartbeat-kalder i `heartbeat_daemon_ticks.py:193`; router til faktisk kanal. |
| 18 | Inner-voice notification | Ægte | `inner_voice_notifier.py:91-167`; subscriber startes i `apps/api/jarvis_api/app.py:367`, og succes går via candidate/session delivery. |
| 19 | Eksistentiel undren i prompt | Delvis | `existential_wonder_daemon.py:469-507` før ændringen → `prompt_contract.py:3356-3358`. |
| 20 | Eksistentiel convene-proposal | Teater | `existential_wonder_daemon.py:133-174` sagde selv “kun en måling” og “ingen aktør i den anden ende”. Kaldet skrev også `cognition/convene_judge`-timeserie og `_PREV_LEVELS_KEY`-reference (`central_convene_judge.py:230-272,341-353`), men intet af det nåede beslutning/prompt/handling; registry'et påmindede stadig om eksperimentet. |
| 21 | Longing-pressure | Delvis | `longing_signal_daemon.py:215-279` → `signal_pressure_accumulator.ingest_signal`; når visible inner-life, men sender ikke selv. |
| 22 | Peak-varsel | Ægte | `peak_varsel_daemon.py:98-155` vælger selv det kommende vindue, deduper durabelt og kalder `route_proactive_notification(..., importance="critical")`. |

Målt klassifikation før ændring: **4 teater, 6 delvise, 12 ægte**. Det matcher
ikke snapshot-påstanden 9/7/6. Den vigtigste forklaring kan ses direkte i koden:
kandidat-expiry, der tidligere havde nul produktionskaldere, er nu eksplicit wired i
`approval_expiry_daemon.py:120-137`; opening-mekanismen er også nyere end den opgivne
tre-filskerne.

## Fjernelsesbevis og resultat

De fire teaterkæder blev fjernet:

1. Hele `ambient_presence.py` og dens tre producenter.
2. Kaldet fra `heartbeat_daemon_ticks.py` og indsigt-kaldet fra
   `dream_carry_over.py`.
3. `_maybe_propose_convening` og `convene_proposed`-returflaget fra
   `existential_wonder_daemon.py`.
4. `convene_judge` er fjernet fra live shadow-seeding. Eksisterende registry-
   historik bevares med `retired=true`, men kan ikke længere blive `ripe` eller
   udløse review-påmindelser; `event_trigger` forbliver aktivt.

Efter fjernelsen giver eksakt søgning efter `runtime.ambient_presence`,
`_maybe_propose_convening` og `convene_proposed` ingen hits i `core/`, `apps/api/`
eller `tests/`. De resterende 18 mekanismer klassificeres **0 teater, 6 delvise,
12 ægte** efter definitionen ovenfor. `rg -il proactiv core | wc -l` falder fra
104 til **102**: ambient-modulet indeholdt ikke ordstammen, men oprydningen af to
stale proactivity-konsumentkommentarer fjernede de sidste matches fra
`existential_wonder_daemon.py` og `heartbeat_runtime_influence.py`. Den oprindelige
tre-filskerne falder fra 1.196 til **1.038** linjer (`proactive_candidates.py` +
`proactivity_bridge.py`). Med den nyere live `proactive_presence.py` er den aktuelle
kerneflade **1.122** linjer.

Regressionstesten
`test_generation_does_not_consult_actorless_convene_judge` fejlede før ændringen
på det ekstra `convene_proposed=False` og passer efter ændringen. Den asserterer
også at dommerens entrypoint ikke kaldes, så den fejler igen hvis den tavse
dommerkæde eller det falske handlingsflag genindføres.
