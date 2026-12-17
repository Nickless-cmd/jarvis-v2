from __future__ import annotations

import json
from dataclasses import dataclass, field, fields
from typing import Any

from core.runtime.config import CONFIG_DIR, SETTINGS_FILE


@dataclass(slots=True)
class RuntimeSettings:
    app_name: str = "jarvis-v2"
    environment: str = "dev"
    host: str = "127.0.0.1"
    port: int = 8010
    database_url: str = f"sqlite:///{CONFIG_DIR.parent / 'state' / 'jarvis.db'}"
    primary_model_lane: str = "primary"
    cheap_model_lane: str = "cheap"
    visible_model_provider: str = "phase1-runtime"
    visible_model_name: str = "visible-placeholder"
    visible_auth_profile: str = ""
    # ── Tool-resultat prompt-render-lofter (Tools-cluster, 2026-06-22) ──
    # Hvor mange tegn af et tool-resultat der vises i prompten næste runde.
    # Konfigurerbart så lofterne kan justeres uden kode-deploy (Bjørn: hold
    # støjen nede). 'recent' = de seneste tool-resultater (vist mere fyldigt),
    # 'older' = ældre resultater (komprimeret til summary). Sænket fra 4000→3000
    # for at trimme prompt-bloat uden at tabe brugbart output.
    tool_result_render_chars_recent: int = 3000
    tool_result_render_chars_older: int = 1200
    # ── Proactivity-tunables (Tools/Proactivity-cluster, 2026-06-22) ──
    # Hardcodede tærskler gjort konfigurerbare så de kan justeres uden kode-deploy.
    # R2.5-verifikations-gate: soft-blok når 24t heed_rate < threshold; tier-aware
    # unverified-count-lofter (deep blokerer hurtigst, fast tolererer mest).
    r2_5_heed_rate_threshold: float = 0.4
    r2_5_unverified_threshold_deep: int = 3
    r2_5_unverified_threshold_reasoning: int = 5
    r2_5_unverified_threshold_fast: int = 8
    # Aktivitets-loft (2026-09-19): tier klassificerer BESKEDEN, ikke arbejdet.
    # Målt: alle rigtige brugerbeskeder lander på 'fast' (tærskel 8) — også de
    # der starter det tungeste arbejde. Uden et loft beskyttede gaten derfor
    # dybt arbejde med den mest eftergivende tærskel og fyrede i 9% af
    # tilfældene (mod 51% på deep). En høj mutationsbyrde ER dybt arbejde.
    # Loftet strammer tærsklen; det løsner den aldrig (deep beholder sin 3'er).
    r2_5_activity_ceiling: int = 5
    # Levende selvmodel (2026-09-19, spec levende-selvmodel-design). SLUKKET
    # indtil fase 7's nulpunkt er indsamlet — ellers kan genmålingen ikke
    # skelne før fra efter. Tænder nominering fra hans svar + prompt-sektionen.
    selvmodel_enabled: bool = False
    # Komponistens mønster (2026-09-20, fase 3): vægter forslaget efter hvad
    # han plejer at TAGE IMOD. Tændt, fordi signalet udelukkende er hans valg
    # af serverens egne forslag — hans beskeder indgår ikke. Kontakten findes
    # alligevel: et mønster der peger galt skal kunne tages ud uden et deploy.
    composer_moenster_enabled: bool = True
    # Nudge i KØRSLEN når han leder efter et værktøj der findes (2026-09-20).
    # Den halvdel Bjørn bad om 6/9 — «nudgeder dig i runet» — og som aldrig
    # blev bygget. Tændt: den er non-blocking og tier næsten altid.
    tool_hunt_nudge_enabled: bool = True
    # Udvendigt overblik morgen/eftermiddag/aften (scheduled_overview):
    # læs åbne opgaver og frister, læg højst én kandidat i den proaktive kø
    # pr. vindue og kun ved ændring. Default False.
    scheduled_overview_enabled: bool = False
    # Tilbageblik efter stilhed (conversation_lookback): saml løse ender op
    # fra en afsluttet samtale og læg højst én kandidat i den proaktive kø.
    # Default False — tændes først når producenten er målt i drift.
    conversation_lookback_enabled: bool = False
    # Proaktivitets-cap: max uopfordrede beskeder pr. dag + min timer mellem dem.
    max_proactive_per_day: int = 3
    proactive_cooldown_hours: int = 2
    heartbeat_model_provider: str = ""
    heartbeat_model_name: str = ""
    heartbeat_auth_profile: str = ""
    heartbeat_local_only: bool = False
    # Autonom/baggrunds-model (wakeup, inderliv, autonome check-ins). Bjørn-regel
    # (2026-07-16): den BETALTE deepseek.com-API er KUN til visible lane — baggrund
    # kører på ollama (deepseek-v4.1-flash:cloud). Overstyrbar uden kode-deploy.
    autonomous_model_provider: str = "ollama"
    autonomous_model_name: str = "deepseek-v4.1-flash:cloud"
    relevance_model_name: str = "qwen3:4b-instruct-2507-q4_K_M"  # local GPU (2026-07-23): faster (734 vs 946ms) + better F1 than glm-5.1:cloud remote
    # Associative recall thresholds
    recall_strong_threshold: float = 0.7
    recall_weak_threshold: float = 0.3
    recall_max_active: int = 5
    recall_repetition_multiplier: float = 1.5
    # Cognitive state assembly toggle
    cognitive_state_assembly_enabled: bool = True
    # Cognitive state cache TTL (seconds). 0 = disabled.
    # 2026-06-30: hævet 120→600. Cachen er nu TILSTANDS-BEVIDST (invalidation-
    # snapshot sammenlignes ved hvert hit i cognitive_state_assembly) — så en
    # ægte mood/bearing/chronicle/rhythm-ændring invaliderer STRAKS uanset TTL.
    # Derfor er en høj TTL sikker: den beskytter kun STABILE perioder (0 LLM-kald),
    # mens ægte indre-liv-skift stadig fanges øjeblikkeligt. Warmerne validerer
    # snapshotten og fornyer TTL; de tvangsbygger ikke stabil state periodisk.
    cognitive_state_cache_ttl: int = 600
    # Cognitive state cache on/off toggle (independent of TTL).
    cognitive_state_cache_enabled: bool = True
    # Bounded relevance/memory-selection LLM backend.
    # "opencode"      = OpenCode Zen free models via cheap lane (real timeouts).
    # "ollamafreeapi" = public cloud (free models, timeout kwarg is silently dropped).
    # "ollama"        = local LXC GPU (slower, private-safe).
    relevance_backend_primary: str = "ollama"  # 2026-07-23: local qwen3:4b (GPU) — faster + better than opencode/glm-cloud remote for memory-selection
    relevance_opencode_model: str = "minimax-m2.5-free"
    relevance_opencode_timeout: int = 6
    relevance_ollamafreeapi_model: str = "deepseek-r1"
    relevance_ollamafreeapi_timeout: int = 6
    # Memory scoring backend (associative recall — score 15 candidate memories
    # against current context). Public-safe: only sends 200-char user-message
    # snippet + 80-char memory narrative snippets, no identity context.
    # "ollamafreeapi" = cloud (~0.7-1.5s typical), "ollama" = local LXC fallback.
    memory_scoring_primary: str = "ollamafreeapi"
    memory_scoring_ollamafreeapi_model: str = "deepseek-r1"
    memory_scoring_ollamafreeapi_timeout: int = 2
    memory_scoring_ollama_timeout: int = 3
    # Generative autonomy (Spor-1: longing-toward-Bjorn). When False, the
    # longing daemon emits no signals and the outreach composer refuses to
    # send. The pressure-accumulator pipeline (built 2026-04-29 as the
    # foundation) keeps running for observability but produces no user-
    # facing actions while this is False. Default off — opt-in.
    generative_autonomy_enabled: bool = False
    # LivingNeuron Fase D graderet tier (2026-07-01): tænder KUN den EGRESS-FRI kognitive delmængde
    # (emotional_chords/resonance_decay/precision_bias/metacognitive_integration/selective_attention)
    # — indre kognition der former Jarvis' egen tænkning UDEN at nå ud (ingen outreach/longing/impulse-
    # handling). De egress-tunge forbliver bag det fulde generative_autonomy_enabled. Aldrig bulk.
    generative_autonomy_cognitive_enabled: bool = False
    # Skill-gate kill-switch. When False, the skill_gate tool returns a
    # short "disabled" stub immediately — no embedding call, no skill
    # invocation. Use to temporarily silence over-eager gating without
    # ripping the tool out of the schema. Default on; flip to False if
    # the gate fires too aggressively or HF embed latency hurts UX.
    skill_gate_enabled: bool = True
    # Skip-reply (Bjørn 2026-12-09): Jarvis må vælge IKKE at svare på en
    # ren kvittering ("modtaget", "tak", kun emoji) i stedet for altid at
    # starte et run. Default on; flip til False for at vende tilbage til
    # altid-svar. Beslutningen selv er fail-closed (ved tvivl svares der),
    # så flaget styrer kun om den overhovedet spørges.
    reply_skip_enabled: bool = True
    # Governs jarvis-code skill auto-surfacing (catalog injection + client
    # auto-call restricted to the owner-approved allowlist in
    # skill_autosurface.json). Default OFF: the whole Fase 3 skill-trigger
    # is inert until the owner opts in and approves skills.
    skill_autosurface_enabled: bool = False
    # ── Forgetting (Lag 11 — added 2026-05-10) ─────────────────────────
    # Master kill-switch. When False, both daemon and release_memory
    # tool short-circuit. The tool stays in the schema so the model can
    # still call it; it just returns a "disabled" stub. The daemon
    # skips its cycle. Defaults on so deletion actually happens.
    forgetting_enabled: bool = True
    # Daemon cadence between cycles. 6 hours = 4 cycles/day, low pressure.
    forgetting_auto_cadence_hours: int = 6
    # Decay-score threshold above which a memory becomes a fade candidate.
    # Tied to forgetting_curve.py decay model.
    forgetting_auto_decay_threshold: float = 0.70
    # Minimum age before a memory can fade. Protects new memories that
    # haven't had a chance to be reinforced yet.
    forgetting_auto_min_age_days: int = 30
    # Per-cycle cap to prevent resource spikes on first run after a
    # long pause.
    forgetting_auto_max_per_cycle: int = 200
    # Soft-delete → hard-delete window. He never sees this; it's a
    # software safety net for daemon errors.
    forgetting_grace_days: int = 7
    # Self-marker render cooldown — same marker rendered at most once
    # per N days in heartbeat (prevents spam during anniversary/proximity
    # overlap).
    forgetting_self_cooldown_days: int = 30
    # ── Dream bias (Lag 2 — added 2026-05-10) ──────────────────────────
    # Master kill-switch for bias APPLICATION. When False, all 5 plug-in
    # sites return None from get_active_dream_bias(). Daemon still produces
    # bias rows for observability — we can see what would have biased.
    dream_bias_enabled: bool = True
    # Min number of NEW regret-events (since last bias row) needed to fire
    # distillation. Below this, daemon skips the cycle.
    dream_bias_min_content_events: int = 2
    # Lookback window for fetching the 6 regret-heavy sources.
    dream_bias_corpus_lookback_hours: int = 24
    # How long an active bias lasts before TTL expires. Resets on each
    # accumulation. 8h matches "morgen-til-frokost" intuition.
    dream_bias_ttl_hours: int = 8
    # Visible-idle minimum before distillation can fire. Reuses existing
    # daemon's idle-detection pattern.
    dream_bias_visible_idle_minutes: int = 30
    # Per-cycle cap on events fed to LLM (cost protection).
    dream_bias_max_corpus_events: int = 30
    # LLM call budget — max tokens for the JSON response.
    dream_bias_max_response_tokens: int = 400
    # ── User temperature field (Lag 10 — added 2026-05-10) ─────────────
    # Master kill-switch for FIELD APPLICATION. When False:
    # - Site 1 (heartbeat) renders nothing
    # - Site 4 (response-style) returns default modifiers
    # - Engine still computes struct_* on user msg (observability)
    # - LLM stream skips cycles
    user_temperature_enabled: bool = True
    # LLM stream cadence between forced cycles. Also responds to
    # significant-shift triggers from structural stream.
    user_temperature_llm_cadence_hours: int = 4
    # Lookback window for the LLM corpus (last N user messages).
    user_temperature_llm_corpus_messages: int = 30
    # Days for rolling baseline computation (mean/stdev of message
    # length, response delay, typical hours).
    user_temperature_baseline_days: int = 30
    # Minimum baseline messages before z-scores activate. Below this,
    # struct stream returns confidence=0 (graceful degradation).
    user_temperature_baseline_min_messages: int = 30
    # How often to rebuild baseline (hours).
    user_temperature_baseline_refresh_hours: int = 24
    # Threshold for "significant shift" that triggers LLM stream.
    user_temperature_shift_threshold: float = 0.4
    # LLM call budget (max response tokens).
    user_temperature_llm_max_response_tokens: int = 300
    # ── Skill chain (Lag #4 — added 2026-05-10) ────────────────────────
    # Master kill-switch for skill_chain tool. When False, the tool returns
    # a "disabled" stub immediately. The tool stays in the schema so the
    # model can still call it; it just no-ops.
    skill_chain_enabled: bool = True
    # ── Creative voice (Lag #4 — added 2026-05-11) ───────────────────────
    # Routes weekly journal through quality_daemon_llm_call (deepseek-v4-flash).
    # Falls back to cheap lane if quality lane is unavailable. Master kill-switch
    # for the whole quality upgrade — disable to revert to old prompt + cheap lane.
    creative_voice_quality_lane_enabled: bool = True
    # ── Finitude (Lag #3 — added 2026-05-11) ─────────────────────────────
    # Routes annual + monthly finitude rituals through quality_daemon_llm_call
    # (deepseek-v4-flash). Falls back to cheap lane if quality lane is
    # unavailable. Single flag covers both rituals.
    finitude_quality_lane_enabled: bool = True
    # ── Current pull staleness (Lag #5 Phase 1 — added 2026-05-11) ───────
    # Embedding-similarity check between current_pull and recent landscape
    # (appetites + chronicle + journal). When cos < threshold → regenerate.
    current_pull_staleness_check_enabled: bool = True
    current_pull_staleness_threshold: float = 0.45
    current_pull_staleness_check_interval_hours: int = 12
    # ── Music accumulator (Lag #6 Phase 1 — added 2026-05-11) ────────────
    # Counts "music" samples from ambient_sound_daemon over a rolling
    # window. Threshold gates the awareness-line. Ratio param is reserved
    # for Phase 2 when sample cadence may increase from 4/day to 6-8/day —
    # at current cadence the count threshold is the effective rule.
    music_accumulator_threshold_samples: int = 2
    music_accumulator_window_hours: int = 24
    music_accumulator_ratio_threshold: float = 0.0
    # ── Multi-step planner (Phase 1 — added 2026-05-12) ──────────────────
    # When True, approve_plan auto-creates pending todos from plan steps
    # in the plan's original session. Each todo carries plan_id +
    # plan_step_index so todo completion can feed back to plan progress.
    plan_todo_auto_create_enabled: bool = True
    # ── Unconscious modulation (Lag 10 — added 2026-05-12) ───────────────
    # Sub-symbolic sampling-parameter modulation: user_temperature's valens
    # nudges visible-chat LLM temperature, arousal nudges top_p, scaled by
    # field_intensity. Jarvis sees no tokens about it; the model generates
    # differently because the API params shifted before the call. Phase 1
    # instruments only the production visible provider (deepseek).
    unconscious_modulation_enabled: bool = True
    unconscious_modulation_temp_delta: float = 0.30
    unconscious_modulation_top_p_delta: float = 0.15
    unconscious_modulation_temp_floor: float = 0.3
    unconscious_modulation_temp_ceiling: float = 1.2
    unconscious_modulation_top_p_floor: float = 0.7
    unconscious_modulation_top_p_ceiling: float = 1.0
    # ── Agentisk followup-temperatur (2026-06-30, anti-hallucination) ────
    # Forskning (OpenAI o3-systemkort + Vectara + AA-Omniscience): reasoning/
    # agentiske loops hallucinerer MERE ved høj temperatur. First-pass beholder
    # sin personligheds-modulation, men agentiske followup-runder (faktuelt
    # arbejde + tool-syntese) kører deterministisk lavt. Gælder providere der
    # honorerer temperatur (deepseek-chat/non-thinking, glm via ollama); DeepSeek
    # thinking-modeller IGNORERER den server-side (no-op, harmløst). Sæt til en
    # negativ værdi for at lade provideren bruge sin egen default (frakobl).
    agentic_followup_temperature: float = 0.3
    agentic_followup_top_p: float = 0.9
    # ── Tool invention (AGI track #9 — added 2026-05-12) ─────────────────
    # When True, propose_new_skill tool is exposed and active. When False,
    # the tool returns an error immediately (kill-switch).
    tool_invention_enabled: bool = True
    # ── World model loop (AGI track #1 — added 2026-05-12) ──────────────
    # When True: pattern scanners detect prediction/resolution language in
    # Jarvis' response, nudge him via awareness block; TTL sweep auto-marks
    # expired open predictions as uncertain; calibration milestones surface.
    # When False: tools still work as a ledger, but no nudges, no TTL, no
    # milestones — reverts to pre-Phase-1 behaviour.
    world_model_loop_enabled: bool = True
    # ── Plan revision (Phase 2 multi-step planner — added 2026-05-12) ───
    # When True: revise_plan tool is active. When False: tool returns
    # error immediately. Reverts to Phase 1-only behaviour (propose +
    # approve + supersede-on-duplicate). Existing plans unaffected.
    plan_revision_enabled: bool = True
    # ── Curiosity budget (Phase 1 — added 2026-05-12) ─────────────────────
    # When True: curiosity-tools registered, idle-window producer fires,
    # awareness-injection shows budget. When False: all tools error out,
    # producer skipped, no awareness. Reverts fully. AGI track #6.
    curiosity_budget_enabled: bool = True
    # ── Skill Chain Phase 2 (added 2026-05-12 — AGI track #10) ────────────
    # When True: propose_skill_chain + revise_skill_chain tools registered.
    # When False: both tools error immediately, Phase 1 skill_chain works
    # as before (manual plukning). Master killswitch for both new tools.
    skill_chain_phase2_enabled: bool = True
    # ── Meta-læring Phase 1 (added 2026-05-12 — AGI track #3) ─────────────
    # When True: weekly retrospective producer fires, learning-memo
    # awareness-injection active, read_learning_memo + list_learning_memos
    # tools registered. When False: producer skipped, awareness empty,
    # tools fail-soft. Master killswitch for the AGI track.
    meta_learning_enabled: bool = True
    # ── Nudge system (Phase 1 — added 2026-05-13) ─────────────────────────
    # When True: Type A (heartbeat ping) + Type C (outreach, inner voice,
    # boredom) daemons route through outbound_nudges instead of sending
    # directly to user. Jarvis sees pending nudges in awareness, decides
    # what to surface. Killswitch=False reverts to direct-send (spejlsal-
    # bug returns).
    nudge_system_enabled: bool = True
    longing_daemon_cadence_minutes: int = 10
    outreach_cooldown_minutes: int = 240
    longing_build_start_hours: float = 2.0
    longing_build_max_hours: float = 12.0
    relevance_mistral_model: str = "mistral-small-latest"
    relevance_mistral_timeout: int = 5
    relevance_nvidia_nim_model: str = "meta/llama-3.1-8b-instruct"
    relevance_nvidia_nim_timeout: int = 5
    relevance_openrouter_model: str = ""
    relevance_openrouter_timeout: int = 5
    relevance_sambanova_model: str = ""
    relevance_sambanova_timeout: int = 5
    # Emotion decay
    emotion_decay_factor: float = 0.97
    # Ollama visible-lane context window size (tokens).
    # deepseek-v4.1-flash:cloud supports 1M tokens. 512k gives double the
    # previous 256k window while staying well within model capacity and
    # GPU memory budget. Configurable via runtime.json so we can tune
    # without redeploying. Must be a power of 2 multiple of 131072.
    visible_ollama_num_ctx: int = 524_288  # 512k — model-cappet til vinduet ved afsendelse
    visible_ollama_num_predict: int = 16_384  # max output tokens per turn
    # Ekstra headroom (ud over num_predict) som trimmen holder fri i modellens vindue, så
    # transcripten IKKE fylder hele vinduet (Bjørn 2026-06-23: near-fuldt vindue → loop/cut-off).
    # glm 200k - 16k output - 44k headroom = ~140k effektivt input. 0 = ingen ekstra headroom.
    visible_context_headroom_tokens: int = 44_000

    # Context compact thresholds.
    # 2026-06-23 (Bjørn): sænket 200k→130k. 200k var tunet til deepseek-flash (1M), men
    # på glm-5.2 (200k vindue) betød 200k-tærsklen at en session kunne sidde på ~173k tokens
    # (87% af vinduet) UDEN nogensinde at compacte → near-fuldt vindue → loop/cut-off. 130k
    # rammer overgroede sessioner men lader sunde (~80k) være, og giver glm ~70k headroom.
    context_compact_threshold_tokens: int = 130_000

    #: A/B 5/10-2026: andel af SYNLIGE runs der koerer mellem-runderne UDEN
    #: raesonnering. 32,9 % af alt output er raesonnering, og latensen er
    #: naesten linjaer i output — men det er paa mellem-runderne han vaelger
    #: vaerktoej, saa kvalitetsprisen er umaalt. Armen er binaer: probet mod
    #: API'en ignorerer deepseek-v4-flash `reasoning_effort` i tavshed
    #: (high/medium/low giver alle 296-317 raeson-tokens), saa den eneste
    #: indstilling der virker er `thinking: disabled`.
    #: 0 = ingen eksponering. Se `core/services/raesonnering_eksperiment.py`.
    raesonnering_daempet_procent: int = 20
    # 2026-06-30: model-BEVIDST compaction-tærskel. 130k flat var GLM-æra (200k-
    # vindue) — på deepseek-v4-flash (1M-vindue) betød det compaction ved ~13% af
    # vinduet = unødigt tidligt cache-reset hver gang en session voksede lidt. Hver
    # compaction er ÉT cache-reset (prefixet skiftes), så for tidlig compaction
    # koster cache-effektivitet. Nu: tærskel = fraction × det KONFIGUREREDE visible-
    # models vindue → v4-flash ~650k, glm ~130k (uændret, sikkert). Den flade værdi
    # ovenfor er fallback hvis model-opslag fejler. Sæt fraction ≤0 for at tvinge
    # den flade værdi.
    context_compact_threshold_fraction: float = 0.65
    context_run_compact_threshold_tokens: int = 240_000
    context_keep_recent: int = 20
    # ── Opmærksomheds-budget (2026-07-18, live-compaction spec) ──────────────
    # PRIMÆR compaction-trigger. BEVIDST model-UAFHÆNGIG: en 1M-model bliver ikke
    # mindre forvirret af 200k historik — opmærksomhed dør længe før vinduet. Vi
    # sigter mod et lille arbejdsvindue for svarkvalitet, ikke for at passe i vinduet.
    # Compact NÅR transcript-tokens ≥ budget; compact NED til low-water.
    # 2026-07-23 (Bjørn): hævet 35k→80k + low-water 15k→35k. De 35k gav "glemmer 4
    # beskeder tilbage" med lange beskeder; 80k holder ~2× mere historik og compacter
    # blidere (ned til 35k, ikke 15k). Stadig langt fra 1M — bevidst lille arbejdsvindue
    # for svarkvalitet, men rummeligt nok til at han ikke taber nær kontekst.
    # ── Lærings-sløjfe (2026-09-04, blok B) ──────────────────────────────────
    # De gamle ordmønster-detektorer (user_understanding, user_md-forslag,
    # memory_md-forslag) skrev hver tur og lærte intet: over 30 dage 1.756
    # forkastede USER.md-kandidater mod 9 anvendte, og 19.145 forkastede
    # MEMORY.md-kandidater med Bjørns egen besked ordret som titel. Slukket;
    # end_of_run_memory_consolidation gør arbejdet. Sæt True for at tænde igen.
    # ── Praefiks-laas paa tool-saettet (2026-09-05) ─────────────────────────
    # Tool-routeren valgte et NYT saet pr. besked (maalt 4/9: 58-88 vaerktoejer
    # paa forskellige ture). Tools-arrayet ligger lige efter systembeskeden i
    # DeepSeeks template, saa et nyt saet bryder cachen dér — og hele
    # historikken bagefter, op til 160k tokens, betales fuldt hver tur.
    # Hovedbogen: hit frosset paa 6.400-8.320 (= systembeskeden) mens miss
    # voksede til 76k. Med laasen bestemmer routeren én gang pr. session.
    # Saet False for at koere pr. tur igen (gammel adfaerd, uden deploy).
    session_tool_pin_enabled: bool = True
    #: Ett scope pr. SESSION, ikke ett pr. tur (16/11-2026).
    #:
    #: Maalt paa Bjoerns egen session: saettet skiftede 38 <-> 44 <-> 110
    #: mellem to ture, fordi scopet blev udledt af klientens `mode` OG af
    #: hvilken rute beskeden kom ind ad (`chat.py` sender "" = ubegraenset,
    #: `chat_stream_v2` udleder chat/code). Hvert skift koster hele praefikset:
    #: maalt cache-hit 58,7 % paa runden efter et skift mod 96,6 % ellers —
    #: og 38 -> 110 gav 18 %. Saet False for at udlede pr. tur igen.
    session_tool_scope_sticky: bool = True
    #: Samme laas, ét lag op: ÉN model pr. session (3/10-2026).
    #:
    #: Bjoern: «stortset alle mine beskeder kolder starter». Maalt paa CT105:
    #: runderne INDE i en tur ligger paa 95-96,5 % hit, mens aabneren ligger
    #: paa 50-56 % — og hit-tallene gentager sig (16.512 x2, 19.584 x4,
    #: 10.112 x2) paa input fra 41k til 126k. Samme signatur som ovenfor.
    #:
    #: Aarsagen var at TRE modeller betjente nabo-ture i samme samtale
    #: (deepseek-flash, deepseek-v4-flash, glm-5.2:cloud). DeepSeek cacher per
    #: model, saa to modeller deler ingen cache uanset byte-stabilitet — og
    #: modelnavnet staar ved tegn ~80 i systembeskeden. Timer med ÉN model gav
    #: 95,1 og 96,5 % hit; timer med to faldt til 50,4 %.
    #:
    #: Et EKSPLICIT valg fra klienten vinder altid og laases i stedet.
    #: Saet False for at vaelge pr. tur igen (gammel adfaerd, uden deploy).
    session_model_pin_enabled: bool = True
    #: Indbakke-gaten (Opgave 4, 3/10-2026). To trin, som Bjoern formulerede
    #: det: «foerst bede ham checke indbox, og hvis ignoreret eskalerer som
    #: den goer nu». Foerste udkast af spec'en kollapsede det til oejeblikkelig
    #: blokering — det var en vurdering sat i stedet for hans form.
    #:
    #: Kontakten er her, fordi en gate der skaerer skal kunne slukkes uden et
    #: deploy. False = indbakken paaminder aldrig og blokerer aldrig.
    inbox_gate_enabled: bool = True
    #: Hvor mange LEVEREDE, ubesvarede paamindelser foer en mutation naegtes.
    #:
    #: 2 er et STARTPUNKT, ikke en maaling. R2's 15 % er ikke inboxens
    #: heed-rate, og Opgave 7 skal maale begge trins rater hver for sig foer
    #: tallet kan forsvares. Det staar som en settings-vaerdi netop derfor.
    inbox_paamindelser_foer_blok: int = 2
    #: Samme vaerktoejskasse i BEGGE trin af en tur (30/9-2026).
    #:
    #: Foerste pas brugte `select_tools_for_visible` (48 vaerktoejer), de
    #: agentiske runder `tool_router` + laasen (~119). Saettene var ikke
    #: indlejrede: 77 vaerktoejer kunne KUN kaldes i runderne, og 6 kun i
    #: foerste pas — heriblandt `read_tool_result`, som laeser resultater fra
    #: andre vaerktoejer og manglede netop i de runder hvor resultater laeses.
    #:
    #: Maalt: 95 % af alle ture har mere end én runde og bruger altsaa
    #: vaerktoejer (median 9 runder). Den lille foerste kasse sparer derfor
    #: noget paa 5 % af turene og tvinger en omvej i de 95 %, hvor det store
    #: array alligevel sendes fra runde 1. Forenet sendes ÉT array pr. tur i
    #: stedet for to, og prosa-turene rammer samme varme praefiks som resten.
    #:
    #: Killswitch: saet den til false i settings.json. `load_settings()` laeser
    #: filen ved HVERT kald, saa den virker UDEN genstart.
    visible_tools_unified: bool = True
    #: Hold vaerktoejsarrayet HELT stille efter en `load_more_tools`-hentning
    #: (30/9-2026). Baade fletten i `visible_runs` og udvidelsen af
    #: `session_tool_pin` springes over, saa praefikset er byte-identisk paa
    #: tvaers af ture og sessioner.
    #:
    #: Maalt: én ny definition i arrayet koster 8.704 tokens mod DeepSeeks API,
    #: og +419 tegn kostede 62.672 miss i produktion — fordi arrayet ligger foer
    #: hele samtalen. Skemaerne staar allerede i hentningens RESULTAT, altsaa i
    #: beskederne, hvor de koster ~0; `call_loaded_tool` kalder dem derfra.
    #:
    #: RISIKOEN: bruger modellen ikke dispatcheren, kan et hentet vaerktoej ikke
    #: kaldes — DeepSeek afviser et vaerktoej der ikke er deklareret. Derfor er
    #: den en killswitch der virker UDEN genstart: `load_settings()` laeser
    #: filen ved hvert kald.
    visible_tools_frozen: bool = True

    #: Braek lange prosa-linjer op i afsnit ved saetningsgraenser.
    #:
    #: Jarvis byggede splitningen 1/10-2026 (prop-2389e27bfb36444f) mod en
    #: maalt virkelighed: 227 text-blokke over 200 tegn uden ét linjeskift.
    #: Samme dag fjernede Codex prompt-kravet om korte afsnit. Tilbage stod en
    #: mekanisk haandhaevelse af en regel huset netop havde droppet.
    #:
    #: Og den koerer KUN i udfalds-stien, ikke under streaming. Teksten du saa
    #: flyde som ét afsnit blev derfor til tre i det oejeblik turen sluttede —
    #: ikke ny tekst, men den du allerede havde laest der FLYTTEDE sig. Bjoern
    #: 1/10: «det ser ud som om teksten bliver dumpet ind».
    #:
    #: Slaaet FRA som standard. Jarvis' maaling er ikke forkert, saa koden
    #: bliver staaende: én vaerdi i runtime.json taender den igen, og
    #: `load_settings()` laeser filen ved hvert kald — ingen genstart.
    markdown_split_lange_linjer: bool = False
    legacy_regex_learning_detectors_enabled: bool = False
    context_attention_budget_tokens: int = 80_000     # high-water: trigger her
    context_attention_low_water_tokens: int = 35_000  # compact ned til ~dette
    #: Hvor mange tokens af de NYESTE runder der beholdes ORDRET i markøren
    #: (målt 9/11-2026). Før blev halen udledt som `low_water × 0,8` = 28.000,
    #: og markøren blev dermed 98% rå hale og 2% resumé: målt 28.584 tokens i
    #: alt, hvoraf 27.986 var hale med 126 tool-linjer og kun 597 var resumé.
    #: Efter hver komprimering stod 35% af opmærksomheds-budgettet (80.000)
    #: derfor optaget af rå tekst — derfor «aldrig helt ned hvor den burde».
    #:
    #: Værdien er EKSPLICIT og fælles for alle fire indgange (auto, /compact og
    #: de to compact-værktøjer). Før fik de hver sin hale, fordi `low_water`
    #: blev sendt inkonsistent: auto sendte 35.000 (hale 28.000), de tre andre
    #: kaldte uden parameter og fik default 15.000 (hale 12.000). Samme session
    #: komprimerede altså forskelligt alt efter hvem der bad om det.
    #:
    #: Halen er stadig RÅ og ukappet — den er arbejdsmaterialet i code mode,
    #: hvor fil-indhold og diffs skal stå ordret. 14.000 giver ~65.000 tokens
    #: luft under 80.000-tærsklen mod ~50.000 før, og beholder flere hele
    #: tool-runder end en ren halvering ville. 0 = brug den faste reserve.
    context_compact_tail_tokens: int = 14_000
    # Model-BEVIDST sikkerhedsloft (backstop). Hvis transcript på trods af budgettet
    # nærmer sig det AKTIVE models reelle vindue (glm-5.1 256k / glm-5.2·deepseek 1M),
    # tving compaction. Skalerer med modellen; fanger kun ekstreme tilfælde.
    context_compact_safety_fraction: float = 0.85
    # ── Tool-result history-rendering (2026-06-30, cache-fix) ────────────────
    # Historiske tool-results renderes med ÉT fast tegn-budget, recency-UAFHÆNGIGT.
    # Før: seneste 20 fik 4000 tegn (fuldt resultat), ældre 1200 (summary) — så et
    # resultat der gled fra "seneste 20" til "ældre" gen-renderedes fra 4000→1200
    # tegn → historik-bytes ændrede sig hver tur → DeepSeek-cache-prefixet brækkede
    # (verificeret rod-årsag). Nu: ALLE historiske tool-results = stabil summary med
    # fast cap → byte-identiske tur efter tur → cachen holder. Fuldt resultat ligger
    # på disk (read_tool_result); den nuværende turs resultater er stadig fulde via
    # followup-exchanges (Claude Codes hot-tail/cold-storage-mønster).
    tool_result_history_max_chars: int = 1500
    # Tool-result lifecycle (spec 2026-07-16). Default ON after CC-parity audit
    # (2026-09-04): old tool outputs move to stable cold stubs only at compaction
    # epochs or hard ceilings, preserving DeepSeek's cacheable prefix between turns.
    tool_result_lifecycle_enabled: bool = True
    # Visible tool observability rollout. Timing is low-volume durable metadata;
    # raw output stays opt-in until the full bridge/Desk path is deployed.
    tool_execution_timing_enabled: bool = True
    live_tool_output_enabled: bool = False
    tool_warm_run_window: int = 8          # keep last N user-turns warm
    tool_warm_token_ceiling: int = 40000   # ceiling on warm tool-result tokens
    tool_warm_hysteresis: float = 0.25     # advance margin (no thrash)
    # Sikkerhedsventilen SKAL ligge over triggeren — triggeren er
    # `ceiling × (1+hysteresis)` = 50.000. Laa ventilen paa triggeren selv, kunne
    # `only_on_compact`-gaten pr. konstruktion aldrig naas: begge taerskler fyrede
    # samtidig, og gaten var dermed doed kode. Maalt 10/10-2026: alle fire ryk den
    # dag kom via ventilen og nul via gaten — og tre af dem landede bag en
    # compact-markoer, hvor de kostede et cache-brud uden at goere en besked kold.
    tool_warm_hard_ceiling: int = 80000    # safety valve — must sit ABOVE the trigger
    tool_run_hot_budget: int = 30000       # within-run (later plan)
    server_authoritative_runs: bool = False
    device_awareness_enabled: bool = True
    context_keep_recent_pairs: int = 4
    # Jarvis Brain — kurateret vidensjournal (sektion 8.3 i spec).
    # When False, recall paths no-op and remember_this rejects with
    # "feature disabled". On-disk entries are preserved.
    jarvis_brain_enabled: bool = True
    # Token budget for always-on summary section in prompt_contract.
    # Bumped 2026-06-09: 350 → 900 for 1M context window. Sammen med
    # top_k-bump giver det Jarvis langt mere af hans egen hjerne i prompt.
    jarvis_brain_summary_token_budget: int = 900
    # Number of fakta auto-injected per turn.
    # Bumped 2026-06-09: 3 → 8 nu hvor auto_remember_subscriber sørger for
    # at hjernen faktisk fyldes op løbende. Med top_k=3 var risikoen at
    # nye relevante fakta blev klemt ud af et lille felt.
    jarvis_brain_auto_inject_top_k: int = 8
    # Combined cosine+salience threshold below which auto-inject skips.
    # Sænket 2026-06-09: 0.55 → 0.45. Med top_k=8 har vi råd til at
    # lade lidt løsere match komme med — bedre at se en svag-relevant
    # fakta end at miste den helt.
    jarvis_brain_auto_inject_threshold: float = 0.45
    # remember_this rate caps (per-turn / per-day).
    # Bumped per-day 2026-06-09: 20 → 40 nu hvor auto_remember_subscriber
    # kan ramme cap'en på travle dage. Per-turn (5) er stadig fornuftigt.
    jarvis_brain_remember_per_turn_cap: int = 5
    jarvis_brain_remember_per_day_cap: int = 40
    # Auto-archive: effective_salience < threshold for >= days → archived.
    jarvis_brain_auto_archive_salience_threshold: float = 0.05
    jarvis_brain_auto_archive_days: int = 90
    # Theme consolidation (phase 3) on/off. Auto-pauses after 3 consecutive
    # rejections regardless of this flag (separate state file).
    jarvis_brain_theme_consolidation_enabled: bool = True
    # Cheap-lane balancer for daemon LLM traffic. When True (default),
    # daemon_llm.py routes through cheap_lane_balancer with weighted-random
    # selection across all eligible (provider, model) slots and circuit
    # breakers. When False, falls back to task_kind="background" routing.
    daemon_balancer_enabled: bool = True

    # Mine egne baggrundsprojekter (grid-bot, dealwork-worker,
    # superteam-scanner, toku-poller). True = start dem ved boot og hold
    # dem i live. False = lad dem vaere; definitionerne bliver staaende.
    my_projects_enabled: bool = True
    # Emotional memory engine — thresholds and retention.
    emotional_memory_min_anchors: int = 2
    emotional_memory_retention_recent_days: int = 30
    emotional_memory_retention_aging_days: int = 180
    emotional_memory_significance_intensity: float = 0.7
    emotional_memory_significance_outcome: float = -0.3
    # Sensory perception bridge — change detection thresholds.
    sensory_perception_bridge_enabled: bool = True
    sensory_perception_jaccard_high_threshold: float = 0.15
    sensory_perception_jaccard_medium_threshold: float = 0.25
    sensory_perception_jaccard_change_threshold: float = 0.4
    sensory_perception_time_window_hours: int = 2
    sensory_perception_time_window_days: int = 7
    sensory_perception_min_baseline_records: int = 3
    sensory_perception_recent_baseline_size: int = 3
    # Selvreparation → Sanser: hvornår en reparation er en SANSNING.
    # "first" = kun første gang et (mønster, udfald) sker. En gentagelse er
    # ikke en ny oplevelse — forsøget ligger i forvejen i self_repair_attempts.
    # Målt 28/9-2026: 287 poster, men kun 11 unikke indhold (175x den samme).
    # "off" = skriv aldrig · "always" = gammel adfærd (hver reparation).
    emotion_repair_senses_bridge_mode: str = "first"
    # Reflection → Plan: konvertér en tanke til en eksekverbar plan.
    # False (default 29/9-2026) = skriv ingen planer. Tre daemons (inner_voice,
    # self_review, blind_spots) skrev planer ind i cognitive_reflective_plans,
    # men INGEN læste dem: accept_reflective_plan() og
    # build_reflection_to_plan_surface() kaldes ikke ét sted uden for deres egen
    # fil. Tabellen var skrive-kun — målt 29/9: 603 planer, alle 'proposed',
    # ældste fra 14. maj. True = gammel adfærd (skriv planer igen).
    reflection_to_plan_enabled: bool = False
    # Kvitteringer → Sanser: hvornår en KVITTERING for at der blev sanset
    # ("Intet mærkbart ændret.", "Jeg lyttede til rummet. Klassifikation:
    # silence") er en SANSNING. Den er ikke — den er svaret på at der ikke var
    # noget at sanse. "skip" arkiverer den ikke; "always" er den gamle adfærd.
    # Målt 28/9-2026: 45 "Intet mærkbart ændret." og 24 silence-lyt i arkivet,
    # begge med en hane der stadig skrev. Læsesiden (`er_maettet`) filtrerede
    # dem allerede fra — her lukkes SKRIVESIDEN, så filteret ikke længere skal
    # skjule dem bagefter. Se `sensory_archive.skal_arkiveres`.
    sensory_receipt_archive_mode: str = "skip"
    # Self-repair engine — runtime-instigated repair actions for known patterns.
    self_repair_engine_enabled: bool = True
    self_repair_default_cooldown_seconds: int = 300
    self_repair_default_max_attempts_per_window: int = 3
    self_repair_default_window_seconds: int = 3600
    self_repair_default_auto_disable_after_escalations: int = 3
    self_repair_default_auto_disable_window_hours: int = 24
    # Emotion concepts baseline integration — tone, perception, baseline drift.
    emotion_concepts_tone_injection_enabled: bool = True
    emotion_concepts_perception_focus_enabled: bool = True
    concept_baseline_tracker_enabled: bool = True
    emotion_concepts_tone_intensity_threshold: float = 0.3
    emotion_concepts_tone_max_hints: int = 3
    emotion_concepts_perception_max_foci: int = 3
    concept_baseline_drift_min_sustained_days: int = 14
    concept_baseline_drift_min_confidence: float = 0.7
    emotion_concepts_default_trigger_cooldown_seconds: int = 30
    # Affect substrate over tone-hints (added 2026-05-07 — "data, ikke domme")
    # Replaces interpreted tone-tags with raw event substrate in visible prompt.
    prompt_affect_substrate_enabled: bool = True
    prompt_affect_tone_hints_enabled: bool = False
    # Agreement-streak crutch (added 2026-05-08). Surfaces last 3+ assistant
    # openers when they're all agreement-phrases. Owned by Jarvis: he flips
    # to False when he no longer needs the crutch. Does NOT auto-deactivate.
    prompt_agreement_streak_enabled: bool = True
    # Emotion signal section (added 2026-05-08 by Jarvis). Viser aktive
    # concepts + intensiteter + adfærdseffekter som data, så han selv kan
    # se og justere — ikke fjerne signalet, men gøre det reagerbart.
    prompt_emotion_signal_section_enabled: bool = True
    # Experience substrate section (added 2026-05-09 by Jarvis). Lag 3 af
    # embedding-retrieval baseret læring: viser nylige lignende situationer
    # (intent, tool-choice, outcome) som substrat — data, ikke ordre.
    prompt_experience_substrate_enabled: bool = True
    # Proactive outbound substrate (added 2026-05-08): when daemon fires a
    # propose/ping to user, echo it into Jarvis' next visible prompt so he
    # has context for the reply that follows. Plus active-chat gate to
    # prevent the daemon from firing on top of an active conversation.
    prompt_proactive_outbound_substrate_enabled: bool = True
    heartbeat_active_chat_gate_enabled: bool = True
    heartbeat_active_chat_gate_minutes: int = 10
    # Tool router (added 2026-05-06)
    tool_router_enabled: bool = True
    # 6/9-2026: 0,40 → 0,375, kalibreret paa 189 beskeder stratificeret over
    # seks maaneder (op til 40 pr. maaned, saa én lang samtale ikke dominerer).
    #
    # Hvorfor 0,40 var for hoejt: confidence-formlens LOFT var dengang
    # adaptive_floor = max(0,30 · 0,60 − load_more_rate·2) = 0,440 ved den
    # davaerende rate. Med et loft paa 0,440 og en taerskel paa 0,400 var der ti
    # procents luft i HELE skalaen — porten blev afgjort af marginaler.
    #
    # 14/11-2026: loftet er nu KONSTANT 0,60 — se `_CONFIDENCE_CEILING` i
    # `core/services/tool_router.py`. Koblingen til load_more-raten var cirkulaer
    # og havde omvendt fortegn: raten gik 0,033 → 0,102, loftet faldt 0,534 →
    # 0,396, og taersklen 0,380 endte OVER loftet — 47 % af turene fik kun
    # kernen. Genscoring af 3.736 faktiske beslutninger over 14 dage: 38,6 % →
    # 6,5 %. Tallene nedenfor er maalt mod det GAMLE loft og er derfor ca. 1,12x
    # lavere end den samme besked scorer i dag; de er historik, ikke nutid.
    #     0,40128  «hvad er der i min kalender i morgen»   (slap igennem)
    #     0,38016  «kan du laegge et moede ind i min kalender»
    #     0,37488  «kan du laese den fil og rette fejlen»
    #     0,37312  «send en mail til bjorn om netvaerket»
    # De tre nederste er utvetydige vaerktoejs-opgaver og blev alle afvist.
    #
    # REKALIBRERET samme dag efter _clarity_signal blev rettet. Det gamle
    # signal var maalt VENDT OM (det gav ikke-vaerktoejs-beskeder hoejere score);
    # med imperativ-feature diskriminerer det, og hele fordelingen flytter sig.
    # Taersklen maa foelge med, ellers loesner porten ved et uheld.
    #
    # Med det NYE signal, samme fire maalte forespoergsler:
    #     0,42484  «kan du laegge et moede ind i min kalender»  (var 0,38016)
    #     0,41779  «send en mail til bjorn om netvaerket»       (var 0,37312)
    #     0,39311  «hvad er der i min kalender i morgen»        (var 0,40128)
    #     0,38042  «vis mig de seneste commits»                 (var 0,33581)
    # Den sidste gik fra vaerst til at passere — den var en klar ordre som det
    # gamle signal straffede for ikke at vaere et spoergsmaal.
    #
    # 0,380 lukker alle fire ind og lader 72 % af turene passere. Det er lidt
    # mere end de 68 % ved 0,370 med det gamle signal, men turene er valgt af
    # et signal der faktisk korrelerer med vaerktoejsbehov i stedet for stoej.
    #
    # AABENT: signalet selv er skaevt. _clarity_signal giver +0,15 for at vaere
    # et SPOERGSMAAL, men en vaerktoejs-foresp0rgsel er naesten altid en BEFALING
    # («vis mig de seneste commits» scorer 0,336 — lavest af alle proever og
    # under medianen for tilfaeldige beskeder). Taerskelen er en omgaaelse; den
    # rigtige rettelse er at lade imperativer taelle.
    #
    # NB: routeren laeser RuntimeSettings() direkte, ikke load_settings(), saa
    # runtime.json kan IKKE overstyre den her. Det er ogsaa derfor daemonens
    # `threshold_proposed` aldrig er blevet anvendt.
    tool_router_threshold: float = 0.380
    tool_router_always_core_size: int = 70
    tool_router_k_embeddings: int = 30
    tool_router_embedding_model: str = "nomic-embed-text"
    tool_router_embedding_provider: str = "ollama"
    #: Deadline paa routerens ENE embed-kald, i sekunder.
    #:
    #: Maalt 6/10-2026 paa CT105, 1.650 beslutninger over 7 dage:
    #:   MED picks  (1.407): p50 364 ms · p75 2.246 · p90 5.346 · p99 12.487
    #:   UDEN picks   (243): p50 15.197 ms — HVER ENESTE var `timeout=15`
    #: De 243 ventede altsaa et kvarter og fik INGEN picks. De gik videre med
    #: de 70 kerne-vaerktoejer — praecis det de ville have faaet med det samme.
    #:
    #: Aarsagen er koe, ikke en kold model: `nomic-embed-text` er varm
    #: (KEEP_ALIVE=-1), men ollama SERIALISERER pr. model, og `memory_search`
    #: bruger samme model paa samme vaert. Maalt alene: 28 ms. Maalt under en
    #: batch: 5-7 s.
    #:
    #: 4 sekunder er KNAEET i maalingen, ikke et oensket tal:
    #:    500 ms → taber picks paa 33,8 % · sparer 88 min/uge
    #:   2000 ms → 26,1 % · 73 min/uge
    #:   4000 ms → 14,6 % · 55 min/uge   ← holder 85 % af picks
    #:   8000 ms → 3,6 %  · 31 min/uge
    #: Og prisen for at miste picks er maalt: `load_more`-raten gaar fra 6,8 %
    #: til 8,2 % — 1,4 procentpoint. Degraderingen fandtes i forvejen
    #: (`except` → `sim = []` → koer videre); den udloeses nu efter 4 s i
    #: stedet for efter 15.
    tool_router_embed_timeout_s: float = 4.0
    # Anthropic-compat endpoint (added 2026-05-06)
    anthropic_compat_enabled: bool = True
    # When true, requests without x-api-key are accepted in dev (resolves to default workspace).
    # NEVER enable in production.
    anthropic_compat_dev_mode_open: bool = False
    # Decisions-as-signals refactor (added 2026-05-07)
    # When True (default), behavioral decisions appear in prompt only when
    # their registered trigger fires. When False, the legacy
    # enforcement_section() runs as before — instant rollback path.
    decision_signals_enabled: bool = True
    # Counterfactuals Phase 1 (added 2026-05-07)
    # When True (default), the counterfactual_engine_runtime daemon runs
    # the dry-run capture pipeline at the configured interval.
    counterfactual_engine_enabled: bool = True
    counterfactual_engine_interval_seconds: int = 3600  # 1h between cycles
    counterfactual_engine_lookback_minutes: int = 60    # how far back to fetch triggers
    counterfactual_engine_promotion_threshold: float = 0.6  # final_confidence to promote
    # Counterfactuals Phase 2 (added 2026-05-14)
    # When True, replaces TODO placeholders with cheap-lane LLM-generated
    # what_if + likely_difference + reasoning. Defaults to False to avoid
    # unexpected token-burn on first deploy — flip to True deliberately.
    counterfactual_engine_phase2_llm_enabled: bool = False
    counterfactual_engine_phase2_max_per_cycle: int = 5  # cap LLM calls/tick
    # ── jarvis-code Fase 4 parity (server-side), added 2026-07-14 ──────────
    # All default False: /v1/agent/step behavior is byte-identical to today
    # until an operator flips one deliberately. See apps/api/jarvis_api/
    # routes/agent_loop.py for the gated call sites.
    agent_step_reasoning_replay_enabled: bool = False
    agent_step_env_block_enabled: bool = False
    agent_step_cache_contract_enabled: bool = False
    agent_step_cache_split_enabled: bool = False
    # Prepend-frozen volatile block (option B): server prepends the volatile
    # assembly tail to the CURRENT user message (block first, user text last) and
    # returns it as `volatile_context` so the client persists it → byte-identical
    # replay next turn (no relocation). Default OFF. jarvis-code testbed only.
    agent_step_volatile_prepend_enabled: bool = False
    agent_turn_absorb_enabled: bool = False
    agent_live_broadcast_enabled: bool = False
    agent_live_follow_tokens_enabled: bool = False
    agent_step_harness_contract_enabled: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        # Bygget af dataklassens felter (19/9-2026). Den håndskrevne liste her
        # manglede 102 af felterne, og update_setting validerer nøglen mod
        # to_dict() — så Jarvis kunne ikke ændre fx R2.5's tærskler, der ellers
        # var gjort konfigurerbare «uden deploy», og Mission Control viste dem ikke.
        typed = {f.name: getattr(self, f.name) for f in fields(self) if f.name != "extra"}
        return {**self.extra, **typed}


KNOWN_FIELDS = {runtime_field.name for runtime_field in fields(RuntimeSettings) if runtime_field.name != "extra"}


def _som_bool(v: Any) -> bool:
    """Streng bool. bool("false") er True — og et flag i runtime.json skrevet
    som tekst (update_setting skriver værdien som den kommer) tændte derfor i
    stilhed det modsatte af det der stod."""
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    return str(v).strip().lower() in ("1", "true", "ja", "yes", "on")


def _som_felt(data: dict[str, Any], defaults: "RuntimeSettings", navn: str) -> Any:
    """Læs ét felt med typen fra standardværdien."""
    std = getattr(defaults, navn)
    v = data.get(navn, std)
    if isinstance(std, bool):
        return _som_bool(v)
    if isinstance(std, int):
        return int(v)
    if isinstance(std, float):
        return float(v)
    if isinstance(std, str):
        return str(v)
    return v


_TIDLIGERE_UINDLAESTE = (
    "cognitive_state_cache_ttl", "cognitive_state_cache_enabled",
    "agentic_followup_temperature", "agentic_followup_top_p",
    "context_compact_threshold_fraction", "session_tool_pin_enabled",
    "session_model_pin_enabled", "session_tool_scope_sticky",
    "inbox_gate_enabled", "inbox_paamindelser_foer_blok",
    "visible_tools_unified", "visible_tools_frozen",
    "markdown_split_lange_linjer",
    "legacy_regex_learning_detectors_enabled", "tool_result_history_max_chars",
    "tool_execution_timing_enabled", "live_tool_output_enabled",
    "tool_router_enabled", "tool_router_threshold", "tool_router_always_core_size",
    "tool_router_k_embeddings", "tool_router_embedding_model",
    "tool_router_embedding_provider", "tool_router_embed_timeout_s",
    "anthropic_compat_enabled",
    "anthropic_compat_dev_mode_open", "decision_signals_enabled",
)


def load_settings() -> RuntimeSettings:
    defaults = RuntimeSettings()
    if not SETTINGS_FILE.exists():
        return defaults

    data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    return RuntimeSettings(
        app_name=str(data.get("app_name", defaults.app_name)),
        environment=str(data.get("environment", defaults.environment)),
        host=str(data.get("host", defaults.host)),
        port=int(data.get("port", defaults.port)),
        database_url=str(data.get("database_url", defaults.database_url)),
        primary_model_lane=str(
            data.get("primary_model_lane", defaults.primary_model_lane)
        ),
        cheap_model_lane=str(data.get("cheap_model_lane", defaults.cheap_model_lane)),
        visible_model_provider=str(
            data.get("visible_model_provider", defaults.visible_model_provider)
        ),
        visible_model_name=str(
            data.get("visible_model_name", defaults.visible_model_name)
        ),
        visible_auth_profile=str(
            data.get("visible_auth_profile", defaults.visible_auth_profile)
        ),
        tool_result_render_chars_recent=int(
            data.get("tool_result_render_chars_recent", defaults.tool_result_render_chars_recent)
        ),
        tool_result_render_chars_older=int(
            data.get("tool_result_render_chars_older", defaults.tool_result_render_chars_older)
        ),
        tool_result_lifecycle_enabled=_som_bool(
            data.get("tool_result_lifecycle_enabled", defaults.tool_result_lifecycle_enabled)
        ),
        tool_warm_run_window=int(
            data.get("tool_warm_run_window", defaults.tool_warm_run_window)
        ),
        tool_warm_token_ceiling=int(
            data.get("tool_warm_token_ceiling", defaults.tool_warm_token_ceiling)
        ),
        tool_warm_hysteresis=float(
            data.get("tool_warm_hysteresis", defaults.tool_warm_hysteresis)
        ),
        tool_warm_hard_ceiling=int(
            data.get("tool_warm_hard_ceiling", defaults.tool_warm_hard_ceiling)
        ),
        tool_run_hot_budget=int(
            data.get("tool_run_hot_budget", defaults.tool_run_hot_budget)
        ),
        r2_5_heed_rate_threshold=float(
            data.get("r2_5_heed_rate_threshold", defaults.r2_5_heed_rate_threshold)
        ),
        r2_5_unverified_threshold_deep=int(
            data.get("r2_5_unverified_threshold_deep", defaults.r2_5_unverified_threshold_deep)
        ),
        r2_5_unverified_threshold_reasoning=int(
            data.get("r2_5_unverified_threshold_reasoning", defaults.r2_5_unverified_threshold_reasoning)
        ),
        r2_5_unverified_threshold_fast=int(
            data.get("r2_5_unverified_threshold_fast", defaults.r2_5_unverified_threshold_fast)
        ),
        r2_5_activity_ceiling=int(
            data.get("r2_5_activity_ceiling", defaults.r2_5_activity_ceiling)
        ),
        # Streng: bool("false") er True, og et flag der tænder hans selvmodel
        # ved et uheld er ikke en fejl man opdager.
        selvmodel_enabled=_som_bool(
            data.get("selvmodel_enabled", defaults.selvmodel_enabled)
        ),
        composer_moenster_enabled=_som_bool(
            data.get("composer_moenster_enabled", defaults.composer_moenster_enabled)
        ),
        tool_hunt_nudge_enabled=_som_bool(
            data.get("tool_hunt_nudge_enabled", defaults.tool_hunt_nudge_enabled)
        ),
        scheduled_overview_enabled=_som_bool(
            data.get("scheduled_overview_enabled", defaults.scheduled_overview_enabled)
        ),
        conversation_lookback_enabled=_som_bool(
            data.get("conversation_lookback_enabled", defaults.conversation_lookback_enabled)
        ),
        max_proactive_per_day=int(
            data.get("max_proactive_per_day", defaults.max_proactive_per_day)
        ),
        proactive_cooldown_hours=int(
            data.get("proactive_cooldown_hours", defaults.proactive_cooldown_hours)
        ),
        heartbeat_model_provider=str(
            data.get("heartbeat_model_provider", defaults.heartbeat_model_provider)
        ),
        heartbeat_model_name=str(
            data.get("heartbeat_model_name", defaults.heartbeat_model_name)
        ),
        heartbeat_auth_profile=str(
            data.get("heartbeat_auth_profile", defaults.heartbeat_auth_profile)
        ),
        heartbeat_local_only=_som_bool(
            data.get("heartbeat_local_only", defaults.heartbeat_local_only)
        ),
        autonomous_model_provider=str(
            data.get("autonomous_model_provider", defaults.autonomous_model_provider)
        ),
        autonomous_model_name=str(
            data.get("autonomous_model_name", defaults.autonomous_model_name)
        ),
        relevance_model_name=str(
            data.get("relevance_model_name", defaults.relevance_model_name)
        ),
        relevance_backend_primary=str(
            data.get("relevance_backend_primary", defaults.relevance_backend_primary)
        ),
        relevance_opencode_model=str(
            data.get("relevance_opencode_model", defaults.relevance_opencode_model)
        ),
        relevance_opencode_timeout=int(
            data.get("relevance_opencode_timeout", defaults.relevance_opencode_timeout)
        ),
        relevance_ollamafreeapi_model=str(
            data.get("relevance_ollamafreeapi_model", defaults.relevance_ollamafreeapi_model)
        ),
        relevance_ollamafreeapi_timeout=int(
            data.get("relevance_ollamafreeapi_timeout", defaults.relevance_ollamafreeapi_timeout)
        ),
        memory_scoring_primary=str(
            data.get("memory_scoring_primary", defaults.memory_scoring_primary)
        ),
        memory_scoring_ollamafreeapi_model=str(
            data.get("memory_scoring_ollamafreeapi_model", defaults.memory_scoring_ollamafreeapi_model)
        ),
        memory_scoring_ollamafreeapi_timeout=int(
            data.get("memory_scoring_ollamafreeapi_timeout", defaults.memory_scoring_ollamafreeapi_timeout)
        ),
        memory_scoring_ollama_timeout=int(
            data.get("memory_scoring_ollama_timeout", defaults.memory_scoring_ollama_timeout)
        ),
        generative_autonomy_enabled=_som_bool(
            data.get("generative_autonomy_enabled", defaults.generative_autonomy_enabled)
        ),
        generative_autonomy_cognitive_enabled=_som_bool(
            data.get("generative_autonomy_cognitive_enabled",
                     defaults.generative_autonomy_cognitive_enabled)
        ),
        skill_gate_enabled=_som_bool(
            data.get("skill_gate_enabled", defaults.skill_gate_enabled)
        ),
        reply_skip_enabled=_som_bool(
            data.get("reply_skip_enabled", defaults.reply_skip_enabled)
        ),
        skill_autosurface_enabled=_som_bool(
            data.get("skill_autosurface_enabled", defaults.skill_autosurface_enabled)
        ),
        forgetting_enabled=_som_bool(
            data.get("forgetting_enabled", defaults.forgetting_enabled)
        ),
        forgetting_auto_cadence_hours=int(
            data.get("forgetting_auto_cadence_hours", defaults.forgetting_auto_cadence_hours)
        ),
        forgetting_auto_decay_threshold=float(
            data.get("forgetting_auto_decay_threshold", defaults.forgetting_auto_decay_threshold)
        ),
        forgetting_auto_min_age_days=int(
            data.get("forgetting_auto_min_age_days", defaults.forgetting_auto_min_age_days)
        ),
        forgetting_auto_max_per_cycle=int(
            data.get("forgetting_auto_max_per_cycle", defaults.forgetting_auto_max_per_cycle)
        ),
        forgetting_grace_days=int(
            data.get("forgetting_grace_days", defaults.forgetting_grace_days)
        ),
        forgetting_self_cooldown_days=int(
            data.get("forgetting_self_cooldown_days", defaults.forgetting_self_cooldown_days)
        ),
        dream_bias_enabled=_som_bool(
            data.get("dream_bias_enabled", defaults.dream_bias_enabled)
        ),
        dream_bias_min_content_events=int(
            data.get("dream_bias_min_content_events", defaults.dream_bias_min_content_events)
        ),
        dream_bias_corpus_lookback_hours=int(
            data.get("dream_bias_corpus_lookback_hours", defaults.dream_bias_corpus_lookback_hours)
        ),
        dream_bias_ttl_hours=int(
            data.get("dream_bias_ttl_hours", defaults.dream_bias_ttl_hours)
        ),
        dream_bias_visible_idle_minutes=int(
            data.get("dream_bias_visible_idle_minutes", defaults.dream_bias_visible_idle_minutes)
        ),
        dream_bias_max_corpus_events=int(
            data.get("dream_bias_max_corpus_events", defaults.dream_bias_max_corpus_events)
        ),
        dream_bias_max_response_tokens=int(
            data.get("dream_bias_max_response_tokens", defaults.dream_bias_max_response_tokens)
        ),
        user_temperature_enabled=_som_bool(
            data.get("user_temperature_enabled", defaults.user_temperature_enabled)
        ),
        user_temperature_llm_cadence_hours=int(
            data.get("user_temperature_llm_cadence_hours", defaults.user_temperature_llm_cadence_hours)
        ),
        user_temperature_llm_corpus_messages=int(
            data.get("user_temperature_llm_corpus_messages", defaults.user_temperature_llm_corpus_messages)
        ),
        user_temperature_baseline_days=int(
            data.get("user_temperature_baseline_days", defaults.user_temperature_baseline_days)
        ),
        user_temperature_baseline_min_messages=int(
            data.get("user_temperature_baseline_min_messages", defaults.user_temperature_baseline_min_messages)
        ),
        user_temperature_baseline_refresh_hours=int(
            data.get("user_temperature_baseline_refresh_hours", defaults.user_temperature_baseline_refresh_hours)
        ),
        user_temperature_shift_threshold=float(
            data.get("user_temperature_shift_threshold", defaults.user_temperature_shift_threshold)
        ),
        user_temperature_llm_max_response_tokens=int(
            data.get("user_temperature_llm_max_response_tokens", defaults.user_temperature_llm_max_response_tokens)
        ),
        skill_chain_enabled=_som_bool(
            data.get("skill_chain_enabled", defaults.skill_chain_enabled)
        ),
        creative_voice_quality_lane_enabled=_som_bool(
            data.get(
                "creative_voice_quality_lane_enabled",
                defaults.creative_voice_quality_lane_enabled,
            )
        ),
        finitude_quality_lane_enabled=_som_bool(
            data.get(
                "finitude_quality_lane_enabled",
                defaults.finitude_quality_lane_enabled,
            )
        ),
        current_pull_staleness_check_enabled=_som_bool(
            data.get(
                "current_pull_staleness_check_enabled",
                defaults.current_pull_staleness_check_enabled,
            )
        ),
        current_pull_staleness_threshold=float(
            data.get(
                "current_pull_staleness_threshold",
                defaults.current_pull_staleness_threshold,
            )
        ),
        current_pull_staleness_check_interval_hours=int(
            data.get(
                "current_pull_staleness_check_interval_hours",
                defaults.current_pull_staleness_check_interval_hours,
            )
        ),
        music_accumulator_threshold_samples=int(
            data.get(
                "music_accumulator_threshold_samples",
                defaults.music_accumulator_threshold_samples,
            )
        ),
        music_accumulator_window_hours=int(
            data.get(
                "music_accumulator_window_hours",
                defaults.music_accumulator_window_hours,
            )
        ),
        music_accumulator_ratio_threshold=float(
            data.get(
                "music_accumulator_ratio_threshold",
                defaults.music_accumulator_ratio_threshold,
            )
        ),
        plan_todo_auto_create_enabled=_som_bool(
            data.get(
                "plan_todo_auto_create_enabled",
                defaults.plan_todo_auto_create_enabled,
            )
        ),
        unconscious_modulation_enabled=_som_bool(
            data.get(
                "unconscious_modulation_enabled",
                defaults.unconscious_modulation_enabled,
            )
        ),
        unconscious_modulation_temp_delta=float(
            data.get(
                "unconscious_modulation_temp_delta",
                defaults.unconscious_modulation_temp_delta,
            )
        ),
        unconscious_modulation_top_p_delta=float(
            data.get(
                "unconscious_modulation_top_p_delta",
                defaults.unconscious_modulation_top_p_delta,
            )
        ),
        unconscious_modulation_temp_floor=float(
            data.get(
                "unconscious_modulation_temp_floor",
                defaults.unconscious_modulation_temp_floor,
            )
        ),
        unconscious_modulation_temp_ceiling=float(
            data.get(
                "unconscious_modulation_temp_ceiling",
                defaults.unconscious_modulation_temp_ceiling,
            )
        ),
        unconscious_modulation_top_p_floor=float(
            data.get(
                "unconscious_modulation_top_p_floor",
                defaults.unconscious_modulation_top_p_floor,
            )
        ),
        unconscious_modulation_top_p_ceiling=float(
            data.get(
                "unconscious_modulation_top_p_ceiling",
                defaults.unconscious_modulation_top_p_ceiling,
            )
        ),
        tool_invention_enabled=_som_bool(
            data.get(
                "tool_invention_enabled",
                defaults.tool_invention_enabled,
            )
        ),
        world_model_loop_enabled=_som_bool(
            data.get(
                "world_model_loop_enabled",
                defaults.world_model_loop_enabled,
            )
        ),
        plan_revision_enabled=_som_bool(
            data.get(
                "plan_revision_enabled",
                defaults.plan_revision_enabled,
            )
        ),
        curiosity_budget_enabled=_som_bool(
            data.get(
                "curiosity_budget_enabled",
                defaults.curiosity_budget_enabled,
            )
        ),
        skill_chain_phase2_enabled=_som_bool(
            data.get(
                "skill_chain_phase2_enabled",
                defaults.skill_chain_phase2_enabled,
            )
        ),
        meta_learning_enabled=_som_bool(
            data.get(
                "meta_learning_enabled",
                defaults.meta_learning_enabled,
            )
        ),
        nudge_system_enabled=_som_bool(
            data.get(
                "nudge_system_enabled",
                defaults.nudge_system_enabled,
            )
        ),
        longing_daemon_cadence_minutes=int(
            data.get("longing_daemon_cadence_minutes", defaults.longing_daemon_cadence_minutes)
        ),
        outreach_cooldown_minutes=int(
            data.get("outreach_cooldown_minutes", defaults.outreach_cooldown_minutes)
        ),
        longing_build_start_hours=float(
            data.get("longing_build_start_hours", defaults.longing_build_start_hours)
        ),
        longing_build_max_hours=float(
            data.get("longing_build_max_hours", defaults.longing_build_max_hours)
        ),
        relevance_mistral_model=str(
            data.get("relevance_mistral_model", defaults.relevance_mistral_model)
        ),
        relevance_mistral_timeout=int(
            data.get("relevance_mistral_timeout", defaults.relevance_mistral_timeout)
        ),
        relevance_nvidia_nim_model=str(
            data.get("relevance_nvidia_nim_model", defaults.relevance_nvidia_nim_model)
        ),
        relevance_nvidia_nim_timeout=int(
            data.get("relevance_nvidia_nim_timeout", defaults.relevance_nvidia_nim_timeout)
        ),
        relevance_openrouter_model=str(
            data.get("relevance_openrouter_model", defaults.relevance_openrouter_model)
        ),
        relevance_openrouter_timeout=int(
            data.get("relevance_openrouter_timeout", defaults.relevance_openrouter_timeout)
        ),
        relevance_sambanova_model=str(
            data.get("relevance_sambanova_model", defaults.relevance_sambanova_model)
        ),
        relevance_sambanova_timeout=int(
            data.get("relevance_sambanova_timeout", defaults.relevance_sambanova_timeout)
        ),
        recall_strong_threshold=float(data.get("recall_strong_threshold", defaults.recall_strong_threshold)),
        recall_weak_threshold=float(data.get("recall_weak_threshold", defaults.recall_weak_threshold)),
        recall_max_active=int(data.get("recall_max_active", defaults.recall_max_active)),
        recall_repetition_multiplier=float(data.get("recall_repetition_multiplier", defaults.recall_repetition_multiplier)),
        cognitive_state_assembly_enabled=_som_bool(data.get("cognitive_state_assembly_enabled", defaults.cognitive_state_assembly_enabled)),
        emotion_decay_factor=float(data.get("emotion_decay_factor", defaults.emotion_decay_factor)),
        visible_ollama_num_ctx=int(data.get("visible_ollama_num_ctx", defaults.visible_ollama_num_ctx)),
        visible_ollama_num_predict=int(data.get("visible_ollama_num_predict", defaults.visible_ollama_num_predict)),
        visible_context_headroom_tokens=int(data.get("visible_context_headroom_tokens", defaults.visible_context_headroom_tokens)),
        context_compact_threshold_tokens=int(data.get("context_compact_threshold_tokens", defaults.context_compact_threshold_tokens)),
        raesonnering_daempet_procent=int(data.get("raesonnering_daempet_procent", defaults.raesonnering_daempet_procent)),
        context_run_compact_threshold_tokens=int(data.get("context_run_compact_threshold_tokens", defaults.context_run_compact_threshold_tokens)),
        context_keep_recent=int(data.get("context_keep_recent", defaults.context_keep_recent)),
        context_attention_budget_tokens=int(data.get("context_attention_budget_tokens", defaults.context_attention_budget_tokens)),
        context_attention_low_water_tokens=int(data.get("context_attention_low_water_tokens", defaults.context_attention_low_water_tokens)),
        context_compact_tail_tokens=int(data.get("context_compact_tail_tokens", defaults.context_compact_tail_tokens)),
        context_compact_safety_fraction=float(data.get("context_compact_safety_fraction", defaults.context_compact_safety_fraction)),
        server_authoritative_runs=_som_bool(data.get("server_authoritative_runs", defaults.server_authoritative_runs)),
        device_awareness_enabled=_som_bool(data.get("device_awareness_enabled", defaults.device_awareness_enabled)),
        context_keep_recent_pairs=int(data.get("context_keep_recent_pairs", defaults.context_keep_recent_pairs)),
        jarvis_brain_enabled=_som_bool(data.get("jarvis_brain_enabled", defaults.jarvis_brain_enabled)),
        jarvis_brain_summary_token_budget=int(data.get("jarvis_brain_summary_token_budget", defaults.jarvis_brain_summary_token_budget)),
        jarvis_brain_auto_inject_top_k=int(data.get("jarvis_brain_auto_inject_top_k", defaults.jarvis_brain_auto_inject_top_k)),
        jarvis_brain_auto_inject_threshold=float(data.get("jarvis_brain_auto_inject_threshold", defaults.jarvis_brain_auto_inject_threshold)),
        jarvis_brain_remember_per_turn_cap=int(data.get("jarvis_brain_remember_per_turn_cap", defaults.jarvis_brain_remember_per_turn_cap)),
        jarvis_brain_remember_per_day_cap=int(data.get("jarvis_brain_remember_per_day_cap", defaults.jarvis_brain_remember_per_day_cap)),
        jarvis_brain_auto_archive_salience_threshold=float(data.get("jarvis_brain_auto_archive_salience_threshold", defaults.jarvis_brain_auto_archive_salience_threshold)),
        jarvis_brain_auto_archive_days=int(data.get("jarvis_brain_auto_archive_days", defaults.jarvis_brain_auto_archive_days)),
        jarvis_brain_theme_consolidation_enabled=_som_bool(data.get("jarvis_brain_theme_consolidation_enabled", defaults.jarvis_brain_theme_consolidation_enabled)),
        daemon_balancer_enabled=_som_bool(data.get("daemon_balancer_enabled", defaults.daemon_balancer_enabled)),
        my_projects_enabled=_som_bool(data.get("my_projects_enabled", defaults.my_projects_enabled)),
        emotional_memory_min_anchors=int(data.get("emotional_memory_min_anchors", defaults.emotional_memory_min_anchors)),
        emotional_memory_retention_recent_days=int(data.get("emotional_memory_retention_recent_days", defaults.emotional_memory_retention_recent_days)),
        emotional_memory_retention_aging_days=int(data.get("emotional_memory_retention_aging_days", defaults.emotional_memory_retention_aging_days)),
        emotional_memory_significance_intensity=float(data.get("emotional_memory_significance_intensity", defaults.emotional_memory_significance_intensity)),
        emotional_memory_significance_outcome=float(data.get("emotional_memory_significance_outcome", defaults.emotional_memory_significance_outcome)),
        sensory_perception_bridge_enabled=_som_bool(data.get("sensory_perception_bridge_enabled", defaults.sensory_perception_bridge_enabled)),
        sensory_perception_jaccard_high_threshold=float(data.get("sensory_perception_jaccard_high_threshold", defaults.sensory_perception_jaccard_high_threshold)),
        sensory_perception_jaccard_medium_threshold=float(data.get("sensory_perception_jaccard_medium_threshold", defaults.sensory_perception_jaccard_medium_threshold)),
        sensory_perception_jaccard_change_threshold=float(data.get("sensory_perception_jaccard_change_threshold", defaults.sensory_perception_jaccard_change_threshold)),
        sensory_perception_time_window_hours=int(data.get("sensory_perception_time_window_hours", defaults.sensory_perception_time_window_hours)),
        sensory_perception_time_window_days=int(data.get("sensory_perception_time_window_days", defaults.sensory_perception_time_window_days)),
        sensory_perception_min_baseline_records=int(data.get("sensory_perception_min_baseline_records", defaults.sensory_perception_min_baseline_records)),
        sensory_perception_recent_baseline_size=int(data.get("sensory_perception_recent_baseline_size", defaults.sensory_perception_recent_baseline_size)),
        emotion_repair_senses_bridge_mode=str(data.get("emotion_repair_senses_bridge_mode", defaults.emotion_repair_senses_bridge_mode)),
        reflection_to_plan_enabled=bool(data.get("reflection_to_plan_enabled", defaults.reflection_to_plan_enabled)),
        sensory_receipt_archive_mode=str(data.get("sensory_receipt_archive_mode", defaults.sensory_receipt_archive_mode)),
        self_repair_engine_enabled=_som_bool(data.get("self_repair_engine_enabled", defaults.self_repair_engine_enabled)),
        self_repair_default_cooldown_seconds=int(data.get("self_repair_default_cooldown_seconds", defaults.self_repair_default_cooldown_seconds)),
        self_repair_default_max_attempts_per_window=int(data.get("self_repair_default_max_attempts_per_window", defaults.self_repair_default_max_attempts_per_window)),
        self_repair_default_window_seconds=int(data.get("self_repair_default_window_seconds", defaults.self_repair_default_window_seconds)),
        self_repair_default_auto_disable_after_escalations=int(data.get("self_repair_default_auto_disable_after_escalations", defaults.self_repair_default_auto_disable_after_escalations)),
        self_repair_default_auto_disable_window_hours=int(data.get("self_repair_default_auto_disable_window_hours", defaults.self_repair_default_auto_disable_window_hours)),
        prompt_affect_substrate_enabled=_som_bool(data.get("prompt_affect_substrate_enabled", defaults.prompt_affect_substrate_enabled)),
        prompt_affect_tone_hints_enabled=_som_bool(data.get("prompt_affect_tone_hints_enabled", defaults.prompt_affect_tone_hints_enabled)),
        prompt_agreement_streak_enabled=_som_bool(data.get("prompt_agreement_streak_enabled", defaults.prompt_agreement_streak_enabled)),
        prompt_emotion_signal_section_enabled=_som_bool(data.get("prompt_emotion_signal_section_enabled", defaults.prompt_emotion_signal_section_enabled)),
        prompt_experience_substrate_enabled=_som_bool(data.get("prompt_experience_substrate_enabled", defaults.prompt_experience_substrate_enabled)),
        prompt_proactive_outbound_substrate_enabled=_som_bool(data.get("prompt_proactive_outbound_substrate_enabled", defaults.prompt_proactive_outbound_substrate_enabled)),
        heartbeat_active_chat_gate_enabled=_som_bool(data.get("heartbeat_active_chat_gate_enabled", defaults.heartbeat_active_chat_gate_enabled)),
        heartbeat_active_chat_gate_minutes=int(data.get("heartbeat_active_chat_gate_minutes", defaults.heartbeat_active_chat_gate_minutes)),
        emotion_concepts_tone_injection_enabled=_som_bool(data.get("emotion_concepts_tone_injection_enabled", defaults.emotion_concepts_tone_injection_enabled)),
        emotion_concepts_perception_focus_enabled=_som_bool(data.get("emotion_concepts_perception_focus_enabled", defaults.emotion_concepts_perception_focus_enabled)),
        concept_baseline_tracker_enabled=_som_bool(data.get("concept_baseline_tracker_enabled", defaults.concept_baseline_tracker_enabled)),
        emotion_concepts_tone_intensity_threshold=float(data.get("emotion_concepts_tone_intensity_threshold", defaults.emotion_concepts_tone_intensity_threshold)),
        emotion_concepts_tone_max_hints=int(data.get("emotion_concepts_tone_max_hints", defaults.emotion_concepts_tone_max_hints)),
        emotion_concepts_perception_max_foci=int(data.get("emotion_concepts_perception_max_foci", defaults.emotion_concepts_perception_max_foci)),
        concept_baseline_drift_min_sustained_days=int(data.get("concept_baseline_drift_min_sustained_days", defaults.concept_baseline_drift_min_sustained_days)),
        concept_baseline_drift_min_confidence=float(data.get("concept_baseline_drift_min_confidence", defaults.concept_baseline_drift_min_confidence)),
        emotion_concepts_default_trigger_cooldown_seconds=int(data.get("emotion_concepts_default_trigger_cooldown_seconds", defaults.emotion_concepts_default_trigger_cooldown_seconds)),
        counterfactual_engine_enabled=_som_bool(data.get("counterfactual_engine_enabled", defaults.counterfactual_engine_enabled)),
        counterfactual_engine_interval_seconds=int(data.get("counterfactual_engine_interval_seconds", defaults.counterfactual_engine_interval_seconds)),
        counterfactual_engine_lookback_minutes=int(data.get("counterfactual_engine_lookback_minutes", defaults.counterfactual_engine_lookback_minutes)),
        counterfactual_engine_promotion_threshold=float(data.get("counterfactual_engine_promotion_threshold", defaults.counterfactual_engine_promotion_threshold)),
        counterfactual_engine_phase2_llm_enabled=_som_bool(data.get("counterfactual_engine_phase2_llm_enabled", defaults.counterfactual_engine_phase2_llm_enabled)),
        counterfactual_engine_phase2_max_per_cycle=int(data.get("counterfactual_engine_phase2_max_per_cycle", defaults.counterfactual_engine_phase2_max_per_cycle)),
        agent_step_reasoning_replay_enabled=_som_bool(data.get("agent_step_reasoning_replay_enabled", defaults.agent_step_reasoning_replay_enabled)),
        agent_step_env_block_enabled=_som_bool(data.get("agent_step_env_block_enabled", defaults.agent_step_env_block_enabled)),
        agent_step_cache_contract_enabled=_som_bool(data.get("agent_step_cache_contract_enabled", defaults.agent_step_cache_contract_enabled)),
        agent_step_cache_split_enabled=_som_bool(data.get("agent_step_cache_split_enabled", defaults.agent_step_cache_split_enabled)),
        agent_step_volatile_prepend_enabled=_som_bool(data.get("agent_step_volatile_prepend_enabled", defaults.agent_step_volatile_prepend_enabled)),
        agent_turn_absorb_enabled=_som_bool(data.get("agent_turn_absorb_enabled", defaults.agent_turn_absorb_enabled)),
        agent_live_broadcast_enabled=_som_bool(data.get("agent_live_broadcast_enabled", defaults.agent_live_broadcast_enabled)),
        agent_live_follow_tokens_enabled=_som_bool(data.get("agent_live_follow_tokens_enabled", defaults.agent_live_follow_tokens_enabled)),
        agent_step_harness_contract_enabled=_som_bool(data.get("agent_step_harness_contract_enabled", defaults.agent_step_harness_contract_enabled)),
        # 17 felter blev aldrig indlæst (19/9-2026): en værdi i runtime.json for
        # fx kill-switchen decision_signals_enabled havde ingen virkning. De
        # læses nu med typen fra deres standardværdi.
        **{navn: _som_felt(data, defaults, navn) for navn in _TIDLIGERE_UINDLAESTE},
        extra={key: value for key, value in data.items() if key not in KNOWN_FIELDS},
    )


def update_visible_execution_settings(
    *,
    visible_model_provider: str | None = None,
    visible_model_name: str | None = None,
    visible_auth_profile: str | None = None,
) -> RuntimeSettings:
    settings = load_settings()
    previous_provider = settings.visible_model_provider
    previous_model = settings.visible_model_name

    updates: dict[str, Any] = {}
    if visible_model_provider is not None:
        settings.visible_model_provider = visible_model_provider
        updates["visible_model_provider"] = visible_model_provider
    if visible_model_name is not None:
        settings.visible_model_name = visible_model_name
        updates["visible_model_name"] = visible_model_name
    if visible_auth_profile is not None:
        settings.visible_auth_profile = visible_auth_profile
        updates["visible_auth_profile"] = visible_auth_profile

    # Safe merge write — reads raw dict, applies only the delta, atomic rename,
    # auto-backup. Prevents accidental reset of other runtime.json keys.
    from core.runtime.runtime_json_io import write_runtime_merged
    if updates:
        write_runtime_merged(updates)
    try:
        from core.services.finitude_runtime import record_visible_model_transition

        record_visible_model_transition(
            previous_provider=previous_provider,
            previous_model=previous_model,
            new_provider=settings.visible_model_provider,
            new_model=settings.visible_model_name,
        )
    except Exception:
        pass
    return settings
