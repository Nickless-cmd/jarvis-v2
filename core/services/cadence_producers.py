"""Cadence Producers — central orchestration for waking up dead MC fields.

The problem: many tracker services have track_*_for_visible_turn() functions
that depend on chains of pre-existing signals. If the chain has no head,
nothing fires. This module bypasses the chain and produces baseline data
directly from accumulated cognitive state.

Run after each visible run + on heartbeat ticks.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from uuid import uuid4

from core.eventbus.bus import event_bus
from core.services.conversation_topics import record_conversation_topic
from core.services.signal_noise_guard import (
    build_bounded_hypothesis_text,
    is_noisy_signal_text,
    stable_signal_slug,
    strip_signal_wrappers,
)
from core.runtime.db import (
    upsert_runtime_self_model_signal,
    upsert_runtime_reflective_critic,
    upsert_runtime_reflection_signal,
    upsert_runtime_self_review_record,
    upsert_runtime_self_review_run,
    upsert_runtime_self_review_outcome,
    upsert_runtime_self_review_signal,
    upsert_runtime_witness_signal,
    upsert_runtime_development_focus,
    upsert_runtime_self_narrative_continuity_signal,
    upsert_runtime_metabolism_state_signal,
    upsert_runtime_release_marker_signal,
    upsert_runtime_chronicle_consolidation_brief,
    upsert_runtime_dream_hypothesis_signal,
    get_latest_cognitive_personality_vector,
    get_latest_cognitive_user_emotional_state,
    get_latest_cognitive_relationship_texture,
    list_cognitive_experiential_memories,
    list_cognitive_user_emotional_states,
    list_cognitive_habit_patterns,
    list_cognitive_friction_signals,
    recent_visible_runs,
)

from core.runtime.db_world_self_truth import quarantine_legacy_world_topics

logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _meaningful_run_topic(user_message: str) -> str:
    topic = strip_signal_wrappers(user_message)
    return "" if is_noisy_signal_text(topic) else topic


def _klippet(tekst: str, bredde: int) -> str:
    """Klip ved ORDGRÆNSE og markér at noget mangler.

    Målt 5/11-2026: ``bearing[:80]`` skar midt i ordet, så alle 51
    open-loop-titler læste som færdige sætninger men sluttede i et
    ordfragment («… og bekræfter det med»). En tavs afskæring er en løgn om at
    tanken er hel; «…» gør ufuldstændigheden synlig, og ordgrænsen gør resten
    læsbar.
    """
    rent = " ".join(str(tekst or "").split())
    if len(rent) <= bredde:
        return rent
    udsnit = rent[:bredde]
    skaer = udsnit.rfind(" ")
    if skaer > 0:
        udsnit = udsnit[:skaer]
    return udsnit.rstrip(" ,.;:—-") + "…"


def produce_signals_from_run(
    *,
    run_id: str,
    session_id: str | None,
    user_message: str,
    assistant_response: str,
    outcome_status: str,
    user_mood: str = "neutral",
) -> dict[str, int]:
    """Fire all relevant signals after a visible run, bypassing chain dependencies."""
    counts = {
        "self_model": 0, "reflective_critic": 0, "reflection": 0,
        "self_review_record": 0, "self_review_run": 0, "witness": 0,
        "development_focus": 0, "self_review_outcome": 0,
        "world_model": 0, "self_review_signal": 0, "conversation_rhythm": 0,
    }

    # ÉN AFGRAENSET KARANTAENE-BATCH PR. TUR. Migreringen af gamle
    # samtale-emner ud af verdensmodellen koerer med turene i stedet for som en
    # stor engangs-koersel: den kan ikke laase DB'en, og den kan tages op igen
    # naar en raekke bliver berettiget paa ny. Fail-safe — en migrering maa
    # aldrig kunne vaelte en tur.
    try:
        quarantine_legacy_world_topics(batch_size=200)
    except Exception:
        logger.warning("karantaene-batch fejlede — turen fortsaetter",
                       exc_info=True)

    msg_lower = user_message.lower()
    meaningful_topic = _meaningful_run_topic(user_message)
    topic_slug = stable_signal_slug(meaningful_topic, fallback="")
    was_corrected = any(m in msg_lower for m in (
        "nej", "forkert", "ikke det", "stadig samme", "prøv igen", "hold nu"
    ))

    # 1. Witness signal — only for substantive run topics
    if topic_slug:
        try:
            upsert_runtime_witness_signal(
                signal_id=f"wit-{uuid4().hex[:10]}",
                signal_type="visible_run_observed",
                canonical_key=f"witness:run-topic:{topic_slug}",
                status="fresh",
                title=f"Visible run observed: {meaningful_topic[:60]}",
                summary=f"Observed bounded runtime topic: {meaningful_topic[:80]}",
                rationale="Observation of a substantive visible run topic for witness lifecycle",
                source_kind="visible_run",
                confidence="medium",
                evidence_summary=meaningful_topic[:200],
                support_summary=f"outcome={outcome_status}",
                support_count=1,
                session_count=1,
                run_id=run_id,
                session_id=str(session_id or ""),
                created_at=_now(),
                updated_at=_now(),
            )
            counts["witness"] += 1
        except Exception as exc:
            logger.debug("witness signal failed: %s", exc)

    # 2. Self-review record — always fire after run
    try:
        score = 0.7 if outcome_status in ("completed", "success") else 0.3
        upsert_runtime_self_review_record(
            record_id=f"srr-{uuid4().hex[:10]}",
            record_type="visible_run_review",
            canonical_key=f"self-review:record:{run_id}",
            status="active",
            title=f"Review of run {run_id[:12]}",
            summary=f"Run outcome: {outcome_status}, mood: {user_mood}",
            rationale="Post-run automated self-assessment",
            source_kind="visible_run",
            confidence="medium",
            evidence_summary=user_message[:200],
            support_summary=f"score={score}",
            support_count=1,
            session_count=1,
            run_id=run_id,
            session_id=str(session_id or ""),
            created_at=_now(),
            updated_at=_now(),
        )
        counts["self_review_record"] += 1
    except Exception as exc:
        logger.debug("self review record failed: %s", exc)

    # 3. Self-review run — track the review itself
    try:
        srrun_id = f"srrun-{uuid4().hex[:10]}"
        upsert_runtime_self_review_run(
            run_id=srrun_id,
            run_type="auto_post_run",
            canonical_key=f"self-review:run:{run_id}",
            status="completed",
            title=f"Auto self-review of {run_id[:12]}",
            summary=f"Outcome={outcome_status}",
            rationale="Auto-fired after visible run",
            source_kind="cadence_producer",
            confidence="medium",
            evidence_summary=f"mood={user_mood}",
            support_summary=outcome_status,
            support_count=1,
            session_count=1,
            record_run_id=run_id,
            session_id=str(session_id or ""),
            created_at=_now(),
            updated_at=_now(),
        )
        counts["self_review_run"] += 1
    except Exception as exc:
        logger.debug("self review run failed: %s", exc)

    # 4. Self-review outcome
    try:
        # 4/11-2026: `summary` var skabelonen "Run <id> completed with completed" —
        # den gentog status to gange og sagde intet om hvad turen handlede om.
        # `evidence_summary` bærer brugerens faktiske besked, så den rige tekst
        # findes allerede; den skal bare bæres videre i stedet for at kastes.
        _run_summary = " ".join(str(user_message or "").split())[:160]
        upsert_runtime_self_review_outcome(
            outcome_id=f"sro-{uuid4().hex[:10]}",
            outcome_type="post_run_outcome",
            canonical_key=f"self-review:outcome:{run_id}",
            status="active",
            title=f"Outcome: {outcome_status}",
            summary=(
                f"{outcome_status}: {_run_summary}"
                if _run_summary
                else f"Run {run_id[:12]} ended {outcome_status}"
            ),
            rationale="Tracking outcome for self-review lifecycle",
            source_kind="visible_run",
            confidence="high",
            evidence_summary=user_message[:200],
            support_summary=f"mood={user_mood}",
            support_count=1,
            session_count=1,
            review_run_id=run_id,
            session_id=str(session_id or ""),
            created_at=_now(),
            updated_at=_now(),
        )
        counts["self_review_outcome"] += 1
    except Exception as exc:
        logger.debug("self review outcome failed: %s", exc)

    # 5. Reflective critic — fire on failure or correction
    if was_corrected or outcome_status in ("failed", "error"):
        try:
            critic_type = "user_correction" if was_corrected else "outcome_failure"
            upsert_runtime_reflective_critic(
                critic_id=f"crit-{uuid4().hex[:10]}",
                critic_type=critic_type,
                # 2026-09-05: run_id UD af noeglen. Med den var hver kritiker en ny
                # INSERT i stedet for en merge, saa `support_count` kunne matematisk
                # aldrig naa 2 — maalt: 965 af 967 kritikere staar paa 1. Og netop
                # `support_count >= 2` er porten i self_model_signal_tracking:212 der
                # skal aabne for at et selvmodel-signal overhovedet kan skabes.
                # Derfor 5 raekker i runtime_self_model_signals paa fem maaneder.
                # Samme fejlform som verdensmodellens canonical_key.
                canonical_key=f"critic:{critic_type}",
                status="active",
                title=f"Critic: {critic_type}",
                summary=f"Should have verified before responding to: {user_message[:60]}",
                rationale="Auto-fired after correction or failure",
                source_kind="cadence_producer",
                confidence="medium",
                evidence_summary=user_message[:200],
                support_summary=f"outcome={outcome_status}, corrected={was_corrected}",
                support_count=1,
                session_count=1,
                run_id=run_id,
                session_id=str(session_id or ""),
                created_at=_now(),
                updated_at=_now(),
            )
            counts["reflective_critic"] += 1
        except Exception as exc:
            logger.debug("reflective critic failed: %s", exc)

    # 6. Reflection signal — meaningful runs
    if topic_slug and len(meaningful_topic) > 20:
        try:
            upsert_runtime_reflection_signal(
                signal_id=f"refl-{uuid4().hex[:10]}",
                signal_type="post_run_reflection",
                canonical_key=f"reflection:topic:{topic_slug}",
                status="active",
                title=f"Reflected on: {meaningful_topic[:50]}",
                summary=f"Reflection thread around {meaningful_topic[:80]}",
                rationale="Meta-cognitive reflection after a substantive visible run topic",
                source_kind="cadence_producer",
                confidence="medium",
                evidence_summary=meaningful_topic[:200],
                support_summary=f"outcome={outcome_status} | mood={user_mood}",
                support_count=1,
                session_count=1,
                run_id=run_id,
                session_id=str(session_id or ""),
                created_at=_now(),
                updated_at=_now(),
            )
            counts["reflection"] += 1
        except Exception as exc:
            logger.debug("reflection signal failed: %s", exc)

    # 7. Self-model signal — fire from personality_vector confidence
    try:
        pv = get_latest_cognitive_personality_vector()
        if pv:
            confidence_by_domain = json.loads(str(pv.get("confidence_by_domain") or "{}"))
            # Pick lowest confidence domain as a "limitation" signal
            if confidence_by_domain:
                weak_domain = min(confidence_by_domain, key=confidence_by_domain.get)
                weak_conf = confidence_by_domain[weak_domain]
                upsert_runtime_self_model_signal(
                    signal_id=f"sm-{uuid4().hex[:10]}",
                    signal_type="confidence_baseline",
                    canonical_key=f"self-model:domain:{weak_domain}",
                    status="active",
                    title=f"Confidence in {weak_domain}: {weak_conf:.0%}",
                    summary=f"Personality vector v{pv.get('version', 0)} tracks confidence in {weak_domain}",
                    rationale="Auto-tracked from personality vector",
                    source_kind="personality_vector",
                    confidence="high",
                    evidence_summary=f"v{pv.get('version', 0)}",
                    support_summary=f"score={weak_conf:.2f}",
                    # MAALT 4/11-2026: her stod `int(pv.get("version", 1))` —
                    # personality-vektorens VERSIONSNUMMER brugt som «antal gange
                    # set». Det gav support_count op til 51.808 med session_count=1,
                    # altsaa 51.808 observationer i én session. Et versionsnummer
                    # er ikke en observation; én vektor-version er ét datapunkt.
                    support_count=1,
                    session_count=1,
                    run_id=run_id,
                    session_id=str(session_id or ""),
                    created_at=_now(),
                    updated_at=_now(),
                )
                counts["self_model"] += 1
    except Exception as exc:
        logger.debug("self model signal failed: %s", exc)

    # 8. Development focus — derive from current bearing
    try:
        pv = get_latest_cognitive_personality_vector()
        if pv:
            bearing = str(pv.get("current_bearing") or "")
            if bearing:
                upsert_runtime_development_focus(
                    focus_id=f"foc-{uuid4().hex[:10]}",
                    focus_type="current_bearing",
                    canonical_key=f"focus:bearing:{bearing[:30]}",
                    status="active",
                    title=_klippet(bearing, 80),
                    summary=f"Current strategic focus: {_klippet(bearing, 120)}",
                    rationale="Derived from personality vector bearing",
                    source_kind="personality_vector",
                    confidence="high",
                    evidence_summary=bearing[:200],
                    support_summary=f"v{pv.get('version', 0)}",
                    support_count=1,
                    session_count=1,
                    run_id=run_id,
                    session_id=str(session_id or ""),
                    created_at=_now(),
                    updated_at=_now(),
                )
                counts["development_focus"] += 1
    except Exception as exc:
        logger.debug("development focus failed: %s", exc)

    # 9. Conversation topic — continuity context, never world truth
    #
    # 2026-09-05: canonical_key var `world-model:run:{run_id}` — UNIK pr. tur.
    # Merge-logikken i db_runtime_executive_signals slår op på canonical_key og
    # kunne derfor ALDRIG finde en eksisterende række. Hver tur gav en ny
    # `active` post, og tabellen voksede til 16.747 rækker hvor 16.746 var samme
    # boilerplate: brugerens besked med status=active påklistret. Det var ikke en
    # verdensmodel, det var en append-only kopi af chat-loggen — og 16.707 af
    # rækkerne kunne ikke nås af nogen kodesti overhovedet (alle læsninger
    # bruger limit 3-40 med ORDER BY id DESC).
    #
    # Topics now live in their own store and merge on the bounded subject key.
    # Keep the historical count key for callers, but never expose these rows as
    # facts or assumptions about the world. Trivial messages remain excluded.
    try:
        if topic_slug:
            record_conversation_topic(
                canonical_key=f"world-model:topic:{topic_slug}",
                # Emnet, ikke beskeden. Titlen blev serveret tilbage til ham som
                # «dominerende verdenstråd» — altså hans samtalepartners sidste
                # sætning præsenteret som en uafhængig observation.
                title=meaningful_topic[:80],
                summary=f"Tilbagevendende emne i samtalen: {meaningful_topic[:120]}",
                source_kind="visible_run",
                run_id=run_id,
                session_id=str(session_id or ""),
            )
            counts["world_model"] += 1
    except Exception as exc:
        logger.debug("world model signal failed: %s", exc)

    # 10. Self-review need signal (different from records — these are trigger signals)
    try:
        upsert_runtime_self_review_signal(
            signal_id=f"srs-{uuid4().hex[:10]}",
            signal_type="post_run_review_need",
            canonical_key=f"self-review-need:{run_id}",
            status="active",
            title=f"Review needed for run {run_id[:12]}",
            summary=f"Outcome: {outcome_status}, mood: {user_mood}",
            rationale="Auto-fired post-run for review tracking",
            source_kind="cadence_producer",
            confidence="medium",
            evidence_summary=user_message[:200],
            support_summary=f"outcome={outcome_status}",
            support_count=1,
            session_count=1,
            run_id=run_id,
            session_id=str(session_id or ""),
            created_at=_now(),
            updated_at=_now(),
        )
        counts["self_review_signal"] += 1
    except Exception as exc:
        logger.debug("self review signal failed: %s", exc)

    # 11. Conversation rhythm tracking
    try:
        from core.services.conversation_rhythm import track_conversation_rhythm
        was_corrected = any(m in msg_lower for m in (
            "nej", "forkert", "ikke det", "stadig samme", "prøv igen", "hold nu"
        ))
        track_conversation_rhythm(
            run_id=run_id,
            session_id=str(session_id or ""),
            turn_count=1,
            correction_count=1 if was_corrected else 0,
            avg_message_length=len(user_message),
            duration_minutes=1.0,
            outcome_status=outcome_status,
        )
        counts["conversation_rhythm"] += 1
    except Exception as exc:
        logger.debug("conversation rhythm failed: %s", exc)

    # 12. Update relationship texture (humor + trust + corrections)
    try:
        from core.services.relationship_texture import update_relationship_from_run
        update_relationship_from_run(
            run_id=run_id,
            user_message=user_message,
            assistant_response=assistant_response,
            outcome_status=outcome_status,
            turn_count=1,
        )
    except Exception as exc:
        logger.debug("relationship texture update failed: %s", exc)

    # 13a. Self-narrative continuity signal
    try:
        upsert_runtime_self_narrative_continuity_signal(
            signal_id=f"snc-{uuid4().hex[:10]}",
            signal_type="post_run_continuity",
            canonical_key=f"narrative-continuity:{run_id}",
            status="active",
            title=f"Continuity from run {run_id[:12]}",
            summary=f"Narrative thread continues with mood={user_mood}",
            rationale="Bounded narrative continuity tracking from visible turn",
            source_kind="visible_run",
            confidence="medium",
            evidence_summary=user_message[:200],
            support_summary=f"outcome={outcome_status}",
            support_count=1,
            session_count=1,
            run_id=run_id,
            session_id=str(session_id or ""),
            created_at=_now(),
            updated_at=_now(),
        )
    except Exception as exc:
        logger.debug("self narrative continuity failed: %s", exc)

    # 13b. Metabolism state signal
    try:
        upsert_runtime_metabolism_state_signal(
            signal_id=f"met-{uuid4().hex[:10]}",
            signal_type="post_run_metabolism",
            canonical_key=f"metabolism:{run_id}",
            status="active",
            title=f"Metabolism after run {run_id[:12]}",
            summary=f"Processing {outcome_status} outcome",
            rationale="Bounded metabolism tracking",
            source_kind="visible_run",
            confidence="medium",
            evidence_summary=f"mood={user_mood}",
            support_summary=outcome_status,
            support_count=1,
            session_count=1,
            run_id=run_id,
            session_id=str(session_id or ""),
            created_at=_now(),
            updated_at=_now(),
        )
    except Exception as exc:
        logger.debug("metabolism failed: %s", exc)

    # 13c. Release marker (only on completion)
    if outcome_status in ("completed", "success"):
        try:
            upsert_runtime_release_marker_signal(
                signal_id=f"rel-{uuid4().hex[:10]}",
                signal_type="completion_release",
                canonical_key=f"release:{run_id}",
                status="active",
                title=f"Release after {run_id[:12]}",
                summary=f"Completed: {user_message[:60]}",
                rationale="Release marker on successful completion",
                source_kind="visible_run",
                confidence="medium",
                evidence_summary=user_message[:200],
                support_summary="completed",
                support_count=1,
                session_count=1,
                run_id=run_id,
                session_id=str(session_id or ""),
                created_at=_now(),
                updated_at=_now(),
            )
        except Exception as exc:
            logger.debug("release marker failed: %s", exc)

    # 13d. Chronicle consolidation brief (periodic)
    #
    # 1/10-2026: noeglen bar RUN-ID'et (`chronicle-brief:{run_id}`), saa hver
    # eneste tur skrev en ny raekke. Maalt: 22.103 briefs med 15.468 unikke
    # noegler — og kaeden brief → proposal → chronicle_draft-kandidat arvede
    # run-id'et hele vejen, saa kandidaterne fik 524 unikke noegler paa 524
    # raekker. `_upsert_signal` matcher netop paa `canonical_key`, saa dedup'en
    # kunne pr. konstruktion aldrig fange noget.
    #
    # Noeglen er nu DAG + SESSION: gentagne ture samme dag i samme session
    # merger, mens en ny dag giver en ny raekke. Det binder tilvaeksten til
    # ~1/dag/session i stedet for ~1/tur.
    #
    # VIGTIGT: dette virker KUN sammen med at `briefed` foeres til
    # `lookup_statuses` i `upsert_runtime_chronicle_consolidation_brief`
    # (db_runtime_chronicle.py). Uden den halvdel matcher opslaget aldrig, og
    # noegle-aendringen alene goer ingen forskel — maalt: 2 upserts med samme
    # noegle gav 2 raekker ved status='briefed'.
    try:
        upsert_runtime_chronicle_consolidation_brief(
            brief_id=f"brief-{uuid4().hex[:10]}",
            brief_type="post_run_brief",
            canonical_key=f"chronicle-brief:{_now()[:10]}:{session_id or 'no-session'}",
            status="briefed",
            title=f"Brief: {user_message[:60]}",
            summary=f"Run brief: {outcome_status}, mood={user_mood}",
            rationale="Bounded chronicle consolidation brief from visible turn",
            source_kind="visible_run",
            confidence="medium",
            evidence_summary=user_message[:200],
            support_summary=f"outcome={outcome_status}",
            support_count=1,
            session_count=1,
            run_id=run_id,
            session_id=str(session_id or ""),
            created_at=_now(),
            updated_at=_now(),
        )
    except Exception as exc:
        logger.debug("chronicle brief failed: %s", exc)

    # 13e. Dream hypothesis (during dreaming/reflection phases or randomly)
    try:
        from core.services.living_heartbeat_cycle import determine_life_phase
        phase = determine_life_phase()
        # EMNET skal komme fra det faelles ordforraad, ikke fra beskeden.
        #
        # Indtil 25/9-2026 stod her `dream:topic:{topic_slug}`, hvor slug'en var
        # Bjoerns besked. Droemme-kaeden foejer paa emne — hypotese moeder maal
        # eller fokus i SAMME emne — saa en samtale-slug kan aldrig moede noget.
        # Maalt: 42 hypoteser paa den form siden 9/6, nul adoptions-kandidater,
        # og de fyldte alle tolv pladser i overfladen saa de fire der HAVDE et
        # rigtigt emne ikke kunne ses.
        #
        # Det var ikke en forkert form, men en anden betydning af ordet «emne»:
        # her «hvad Bjoern lige sagde», i kaeden «hvilket staaende omraade af
        # Jarvis' udvikling». Samme fejl ryddes allerede ud af verdensmodellen
        # af `quarantine_legacy_world_topics` tolv linjer over.
        #
        # Domaenet vaelges af en model, ikke af en ordliste — begrundelsen og
        # maalingen staar i `dream_domains`. Kan turen ikke navngives, skrives
        # der INGEN hypotese. Det er svaret det meste af tiden, med vilje.
        # Spoerges der foerst naar fasen eller run-id'et er rigtigt, koster det
        # ét billigt kald paa ~20 % af turene, i en baggrundstraad.
        # 13e spoerger IKKE stoejvagten foerst.
        #
        # `is_noisy_signal_text` kraever TEKNISKE signalord — den er bygget til
        # at holde snak ude af verdensmodellen, og det er rigtigt dér. Men de
        # tekster der baerer et staaende domaene er netop de ikke-tekniske.
        # Maalt 25/9-2026: «Du glemmer hele tiden hvad vi aftalte» kasseres,
        # «din hukommelse paa tvaers af sessioner i runtime» slipper igennem.
        # 13e sad altsaa bag en port bygget til det modsatte af hvad
        # droemme-kaeden vil have.
        #
        # Modellen ER filteret her, og et bedre et: den svarede «none» paa alle
        # 14 rigtige produktions-tekster (byg-ordrer, natrutiner,
        # selv-vaekninger) uden at skulle laere hvad et signalord er. Derfor
        # faar den turen som den er — det rensede emne naar det findes, ellers
        # beskeden selv.
        #
        # Vagten er uroert for de seks andre moduler der bruger den.
        # Omkostning: ~60-120 synlige runs pr. dag gange ~20 % = 12-25 billige
        # kald, i en baggrundstraad.
        domaene = None
        if (
            phase.get("phase") in ("dreaming", "reflection")
            or (run_id.endswith("0") or run_id.endswith("5"))
        ):
            from core.services.dream_domains import domaene_for_tur
            domaene = domaene_for_tur(meaningful_topic or user_message)
        if domaene:
            upsert_runtime_dream_hypothesis_signal(
                signal_id=f"dh-{uuid4().hex[:10]}",
                signal_type="post_run_hypothesis",
                canonical_key=f"dream-hypothesis:post_run_hypothesis:{domaene}",
                status="active",
                title=f"Dream hypothesis: {meaningful_topic[:40]}",
                summary=build_bounded_hypothesis_text(meaningful_topic[:80]),
                rationale="Bounded dream hypothesis from a substantive runtime topic",
                source_kind="visible_run",
                confidence="medium",
                evidence_summary=meaningful_topic[:200],
                support_summary=f"phase={phase.get('phase', '?')}",
                support_count=1,
                session_count=1,
                run_id=run_id,
                session_id=str(session_id or ""),
                created_at=_now(),
                updated_at=_now(),
            )
    except Exception as exc:
        logger.debug("dream hypothesis failed: %s", exc)

    # 13f. Diary synthesis (now that prerequisites exist)
    try:
        from core.services.diary_synthesis_signal_tracking import (
            track_diary_synthesis_signals_for_visible_turn,
        )
        track_diary_synthesis_signals_for_visible_turn(
            session_id=str(session_id or ""),
            run_id=run_id,
        )
    except Exception as exc:
        logger.debug("diary synthesis failed: %s", exc)

    # 14. Counterfactual auto-generation (broader triggers)
    try:
        from core.services.counterfactual_engine import generate_counterfactual
        if outcome_status in ("failed", "error"):
            generate_counterfactual(
                trigger_type="failed_run",
                anchor=user_message[:80],
                source="auto",
                confidence=0.5,
            )
        elif was_corrected:
            generate_counterfactual(
                trigger_type="correction",
                anchor=user_message[:80],
                source="auto",
                confidence=0.4,
            )
        elif outcome_status in ("completed", "success") and len(user_message) > 100:
            # Even successful long messages: speculate about alternatives
            generate_counterfactual(
                trigger_type="decision",
                anchor=user_message[:80],
                source="auto",
                confidence=0.3,
            )
    except Exception as exc:
        logger.debug("counterfactual failed: %s", exc)

    event_bus.publish("cognitive_state.cadence_producers_fired",
                     {"run_id": run_id, "counts": counts})
    # B-batch 2: heartbeat-producer-helbred pr. tick synligt i Centralen. Cadence-frysning
    # ([[reference_cadence_scheduler_frozen]]: én hængende producer dræbte hele kadencen) var
    # før helt stille — nu ser vi hvor mange signaler hver fire producerede. Self-safe.
    try:
        from core.services.central_core import central
        _produced = sum(int(v) for v in (counts or {}).values()
                        if isinstance(v, (int, float)))
        central().observe({"cluster": "stream", "nerve": "cadence_producers",
                           "run_id": run_id, "produced": _produced, "counts": counts})
    except Exception:
        pass
    return counts


def produce_emergent_signals_from_history() -> dict[str, int]:
    """Run the emergent signal daemon to scan timeline for patterns."""
    counts = {"emergent": 0, "candidates": 0}
    try:
        from core.services.emergent_signal_tracking import run_emergent_signal_daemon
        result = run_emergent_signal_daemon(trigger="cadence_producer")
        counts["emergent"] = int(result.get("active_count", 0))
        counts["candidates"] = int(result.get("created", 0)) + int(result.get("strengthened", 0))
        if counts["emergent"]:
            event_bus.publish("cognitive_state.emergent_signals_produced", counts)
    except Exception as exc:
        logger.debug("emergent signal daemon failed: %s", exc)
    return counts


def detect_decision_in_message(
    *, user_message: str, assistant_response: str, run_id: str,
) -> dict[str, object] | None:
    """Detect decisions in conversation and log them."""
    msg_lower = user_message.lower()
    # Tightened 2026-05-03: previous list was too broad — generic
    # phrases like "lad os" / "skal vi" / "i stedet for" triggered on
    # every productive conversation, polluting cognitive_decisions
    # with chat noise (and previously poisoning adherence metrics).
    # Now we require explicit commitment-language only.
    decision_markers = [
        "vi vælger", "lad os bruge", "beslutningen er", "vi går med",
        "decided", "let's use", "going with",
    ]
    if not any(m in msg_lower for m in decision_markers):
        return None
    try:
        from core.services.decision_log import record_decision
        # Find which marker triggered
        marker_found = next((m for m in decision_markers if m in msg_lower), "")
        idx = msg_lower.find(marker_found)
        context = user_message[max(0, idx - 30):idx + 100].strip()
        return record_decision(
            title=context[:80],
            context=user_message[:200],
            decision=context[:100],
            why=f"Detected via marker '{marker_found}' in conversation",
            options=[],
            refs=[run_id],
        )
    except Exception:
        return None


def run_adoption_pipelines() -> dict[str, int]:
    """Move things from candidate → adopted state."""
    counts = {"dreams_adopted": 0, "values_strengthened": 0, "memories_reinforced": 0}

    # 1. Dreams: confirmed multi-session high-confidence dreams → identity proposals
    try:
        from core.services.dream_carry_over import maybe_auto_promote_dreams
        promoted = maybe_auto_promote_dreams()
        counts["dreams_adopted"] = len(promoted)
    except Exception as exc:
        logger.debug("dream adoption failed: %s", exc)

    # 2. Auto-apply safe contract candidates
    try:
        from core.identity.candidate_workflow import (
            auto_apply_safe_user_md_candidates,
            auto_apply_safe_memory_md_candidates,
        )
        user_result = auto_apply_safe_user_md_candidates()
        memory_result = auto_apply_safe_memory_md_candidates()
        counts["values_strengthened"] = (
            int(user_result.get("applied", 0)) + int(memory_result.get("applied", 0))
        )
    except Exception as exc:
        logger.debug("contract auto-apply failed: %s", exc)

    if counts["dreams_adopted"] or counts["values_strengthened"]:
        event_bus.publish("cognitive_state.adoption_pipelines_fired", counts)
    return counts


def sync_personality_to_self_model() -> dict[str, int]:
    """Bridge: sync personality_vector changes to self_model_signal."""
    counts = {"signals_created": 0}
    try:
        pv = get_latest_cognitive_personality_vector()
        if not pv:
            return counts
        confidence_by_domain = json.loads(str(pv.get("confidence_by_domain") or "{}"))
        strengths = json.loads(str(pv.get("strengths_discovered") or "[]"))
        mistakes = json.loads(str(pv.get("recurring_mistakes") or "[]"))

        # Fire one signal per strong area
        for strength in strengths[:3]:
            s = str(strength).strip()
            # Afvis log/event-navne (snake_case maskin-id som
            # 'plugin_container_process_kill_load_reduction_success') — de er IKKE
            # menneskelæsbare selv-egenskaber og lækkede til den synlige prompt.
            if " " not in s and s.count("_") >= 2:
                continue
            try:
                upsert_runtime_self_model_signal(
                    signal_id=f"sm-{uuid4().hex[:10]}",
                    signal_type="recognized_strength",
                    canonical_key=f"self-model:strength:{s[:30]}",
                    status="active",
                    title=f"Strength: {s[:60]}",
                    summary=s[:200],
                    rationale="From personality_vector strengths_discovered",
                    source_kind="personality_vector",
                    confidence="high",
                    evidence_summary=f"v{pv.get('version', 0)}",
                    support_summary="Discovered through experience",
                    # MAALT 4/11-2026: her stod `int(pv.get("version", 1))` —
                    # personality-vektorens VERSIONSNUMMER brugt som «antal gange
                    # set». Det gav support_count op til 51.808 med session_count=1,
                    # altsaa 51.808 observationer i én session. Et versionsnummer
                    # er ikke en observation; én vektor-version er ét datapunkt.
                    support_count=1,
                    session_count=1,
                    run_id="",
                    session_id="heartbeat",
                    created_at=_now(),
                    updated_at=_now(),
                )
                counts["signals_created"] += 1
            except Exception:
                pass

        # And one per recurring mistake (as limitation)
        for mistake in mistakes[:3]:
            m = str(mistake).strip()
            # Samme guard som strengths: afvis snake_case maskin-id (fx
            # 'forgetting_to_stage_changes_before_commit') — ikke menneskelæsbart.
            if " " not in m and m.count("_") >= 2:
                continue
            try:
                upsert_runtime_self_model_signal(
                    signal_id=f"sm-{uuid4().hex[:10]}",
                    signal_type="known_limitation",
                    canonical_key=f"self-model:limitation:{m[:30]}",
                    status="active",
                    title=f"Known limitation: {m[:60]}",
                    summary=m[:200],
                    rationale="From personality_vector recurring_mistakes",
                    source_kind="personality_vector",
                    confidence="medium",
                    evidence_summary=f"v{pv.get('version', 0)}",
                    support_summary="Pattern observed across sessions",
                    # MAALT 4/11-2026: her stod `int(pv.get("version", 1))` —
                    # personality-vektorens VERSIONSNUMMER brugt som «antal gange
                    # set». Det gav support_count op til 51.808 med session_count=1,
                    # altsaa 51.808 observationer i én session. Et versionsnummer
                    # er ikke en observation; én vektor-version er ét datapunkt.
                    support_count=1,
                    session_count=1,
                    run_id="",
                    session_id="heartbeat",
                    created_at=_now(),
                    updated_at=_now(),
                )
                counts["signals_created"] += 1
            except Exception:
                pass
    except Exception as exc:
        logger.debug("self_model bridge failed: %s", exc)
    return counts


def progress_signal_lifecycles() -> dict[str, int]:
    """Move signals through lifecycle stages: active → carried → fading → released."""
    counts = {"carried": 0, "fading": 0, "released": 0, "stale": 0}
    try:
        # Refresh witness signal statuses
        from core.services.witness_signal_tracking import refresh_runtime_witness_signal_statuses
        result = refresh_runtime_witness_signal_statuses()
        counts["stale"] += int(result.get("stale_marked", 0))
    except Exception:
        pass

    try:
        from core.services.reflective_critic_tracking import refresh_runtime_reflective_critic_statuses
        result = refresh_runtime_reflective_critic_statuses()
        counts["stale"] += int(result.get("stale_marked", 0))
    except Exception:
        pass

    try:
        from core.services.self_model_signal_tracking import refresh_runtime_self_model_signal_statuses
        result = refresh_runtime_self_model_signal_statuses()
        counts["stale"] += int(result.get("stale_marked", 0))
    except Exception:
        pass

    try:
        from core.services.development_focus_tracking import refresh_runtime_development_focus_statuses
        result = refresh_runtime_development_focus_statuses()
        counts["stale"] += int(result.get("stale_marked", 0))
    except Exception:
        pass

    return counts


def _observe_frozen(nerve: str, meta: dict[str, object]) -> None:
    """EGRESS-FRI liveness for en vækket frossen detektor (rettet 2026-07-01: var central().observe)."""
    try:
        from core.services.central_private_observe import observe_hub
        observe_hub(nerve, meta=dict(meta), cluster="cognition")
    except Exception:
        pass


MONOTONY_WINDOW = 10


def _measure_tick_monotony(window: int = MONOTONY_WINDOW) -> int | None:
    """Return how many of the last ``window`` decided heartbeat ticks share the
    most common (decision_type, action_type), or None when there is not enough
    history to say (unknown, never 0).

    Basis (verified 2026-11-29 against jarvis.db): heartbeat_runtime_ticks DOES
    carry started_at/finished_at plus decision_type and action_type; the rows
    are recorded per tick, so repetition is directly observable.
    ``tick_dispatched`` rows are dispatch markers, not decisions, and are
    skipped.

    NOT a validated monotony measure (measured 2026-11-29). The count is the
    same for 5+5 blocks and for strict alternation — A A A A A B B B B B and
    A B A B A B A B A B both return 5 — so it observes how often the DOMINANT
    category repeats, not how repetitive the sequence is. Identical category
    pairs can also cover different work, and different pairs can cover the same
    work. The window's 10 ticks spanned 146 minutes on the live DB, so a fresh
    computation is not automatically a recent observation. The engine's ">= 5"
    threshold and the 12-hour validity are HYPOTHESES, not calibrated values.
    """
    from core.runtime.db_heartbeat import recent_heartbeat_runtime_ticks

    rows = [
        r for r in recent_heartbeat_runtime_ticks(limit=window * 4)
        if str(r.get("decision_type") or "") not in ("", "tick_dispatched")
    ][:window]
    if len(rows) < window:
        return None
    counts: dict[tuple[str, str], int] = {}
    for r in rows:
        key = (str(r.get("decision_type") or ""), str(r.get("action_type") or ""))
        counts[key] = counts.get(key, 0) + 1
    return max(counts.values())


def tick_frozen_detectors(tick_count: int) -> dict[str, int]:
    """LivingNeuron Fase B: væk de frosne detektorer på LAV cadence (deres consumers sultede på
    tom surface — 'ligger stille og dør'). Bevidst sjælden (tunge queries) + fuldt self-safe efter
    dagens CPU-brand. Egress-fri observe. Emergence hver 30. tick, contradiction hver 20.

    - emergence.detect_and_score_patterns: frossen writer; build_emergence_surface-consumers
      (visible_inner_life/identity) fik konstant tom data indtil nu.
    - contradiction_engine.run_contradiction_tick: defineret+publisher men aldrig kaldt; detekterer
      Jarvis' EGNE beslutnings-modsigelser (decision vs self-review). Read-only detektion.
    """
    out = {"emergence": 0, "contradiction": 0}
    if tick_count % 30 == 0:
        try:
            from core.services.emergence import detect_and_score_patterns
            pats = detect_and_score_patterns(window_days=21)
            out["emergence"] = len(pats) if isinstance(pats, list) else 0
            _observe_frozen("emergence", {"patterns": out["emergence"]})
            # Konsekvensen følger observationen (Bjørn, 13/11-2026). Uden dette
            # kald gik motorens output kun til en visning: 5 mønstre, heraf ét
            # med 115 beviser, førte aldrig til en handling. Broen gør dem til
            # initiativer gennem den EKSISTERENDE kø — ikke en ny tabel.
            try:
                from core.services.emergence_initiative_bridge import (
                    push_emergents_to_queue,
                )
                bro = push_emergents_to_queue(pats)
                out["emergence_initiativer"] = len(bro.get("pushet") or [])
                _observe_frozen("emergence_initiative", {
                    "pushet": out["emergence_initiativer"],
                    "afvist": len(bro.get("afvist") or []),
                })
            except Exception:
                logger.debug(
                    "tick_frozen_detectors: emergence→initiative bridge failed",
                    exc_info=True,
                )
        except Exception:
            logger.debug("tick_frozen_detectors: emergence failed", exc_info=True)
    if tick_count % 20 == 0:
        try:
            from core.services.contradiction_engine import run_contradiction_tick
            res = run_contradiction_tick()
            out["contradiction"] = int((res or {}).get("contradictions", 0)) if isinstance(res, dict) else 0
            _observe_frozen("contradiction", {"found": out["contradiction"]})
            # Resolver: detektion → handling (spec 2026-07-10). Self-safe; live vs
            # shadow afgoeres inde i run_resolver_tick via gate_enforcement.
            try:
                from core.services.contradiction_resolver import run_resolver_tick
                run_resolver_tick()
            except Exception:
                logger.debug("tick_frozen_detectors: contradiction resolver failed", exc_info=True)
        except Exception:
            logger.debug("tick_frozen_detectors: contradiction failed", exc_info=True)
    if tick_count % 15 == 0:
        # boredom_engine: forced tick + synlighed. Beregner rig restlessness men døde i module-global
        # (heartbeat-LLM valgte den kun tilfældigt). Centralen ser nu rastløsheden (metadata: restlessness/
        # desire-flag, ALDRIG desire-teksten). NB: desire-output har endnu ingen action-consumer (Fase D).
        try:
            from core.services.boredom_engine import update_boredom_state, get_boredom_state
            # tick_monotony is OBSERVED from recorded ticks, never derived from the
            # tick counter (the old `tick_count % 100` was a counter remainder,
            # >= 5 about 95 % of the time, i.e. a near-constant +0.2).
            try:
                monotony = _measure_tick_monotony()
                # The scheduled producer did run: None means this attempt could
                # not measure, so an older value must not remain apparently fresh.
                failed: tuple[str, ...] = (() if monotony is not None
                                           else ("tick_monotony",))
            except Exception:
                logger.debug("tick_frozen_detectors: monotony source failed", exc_info=True)
                monotony, failed = None, ("tick_monotony",)
            update_boredom_state(tick_monotony=monotony, unavailable=failed,
                                 source="cadence_producers")
            # idle_hours og open_loop_count havde kun én leverandoer:
            # action-typen update_boredom_state, som heartbeat-LLM'en aldrig har
            # valgt (maalt 30/11-2026: 0 forekomster nogensinde). Den tvungne
            # kadence maaler dem nu, saa motoren ikke regner paa tomt grundlag.
            # execute_boredom_update sender ikke monotony, saa den bevares.
            try:
                from core.services.heartbeat_boredom_action import execute_boredom_update
                execute_boredom_update()
            except Exception:
                logger.debug(
                    "tick_frozen_detectors: boredom idle/loops source failed",
                    exc_info=True,
                )
            st = get_boredom_state() or {}
            out["boredom"] = 1
            _observe_frozen("boredom", {"restlessness": st.get("restlessness"), "has_desire": bool(st.get("desire"))})
        except Exception:
            logger.debug("tick_frozen_detectors: boredom failed", exc_info=True)
    if tick_count % 60 == 0:
        # doc_repair: watch→repair (spec 2026-07-10 Del 2). Docs aendrer sig langsomt →
        # lav frekvens. Self-safe; live vs shadow afgoeres inde i run_doc_repair_tick.
        try:
            from core.services.doc_repair_agent import run_doc_repair_tick
            run_doc_repair_tick()
        except Exception:
            logger.debug("tick_frozen_detectors: doc repair failed", exc_info=True)
    return out


def build_cadence_producers_surface() -> dict[str, object]:
    """MC surface for cadence producer status.

    ## Det levende register, ikke en liste (15/9-2026)

    Fladen viste en HAARDKODET liste paa 11 navne. Maalt 13/9: registret har
    119 producenter. En operatoer der laeste fladen troede der var 11 — den
    viste 9 % af sandheden. `producers` beholder sin form (en liste af navne),
    saa ingen laeser braekker; den fyldes bare fra registret nu.
    """
    registret = _levende_register()
    return {
        "active": True,
        "summary": "Cadence producers fire signals after visible runs and heartbeat ticks",
        "producers": [p["name"] for p in registret],
        "antal": len(registret),
        "producer_detaljer": registret,
        # Fase 9: «plugin boot rejects missing/cyclic dependencies». Rapporten
        # skrives ved bootstrap; uden den her kunne den kun ses i loggen, og en
        # fejl man skal vide at man skal lede efter er halvt tavs.
        #
        # Uden validering giver en tastefejl i et `depends_on`-navn
        # ('blocked', 'dependency-not-met:...') FOR EVIGT — og `blocked` er
        # ikke til at skelne fra det lovlige «foraelderen har ikke koert endnu».
        "afhaengighedsgraf": _graf_rapport(),
    }


def _levende_register() -> list[dict[str, object]]:
    """Registrets producenter i prioritetsraekkefoelge. Selv-sikker: tomt ved
    fejl, saa fladen ikke vaelter paa det den rapporterer om."""
    try:
        from core.services import internal_cadence as ic
        ic._ensure_producers_registered()   # tomt foer bootstrap
        specs = sorted(ic._producers.values(), key=lambda sp: (sp.priority, sp.name))
    except Exception:
        return []
    return [
        {
            "name": sp.name,
            "priority": sp.priority,
            "cooldown_minutes": sp.cooldown_minutes,
            "visible_grace_minutes": sp.visible_grace_minutes,
            "depends_on": list(sp.depends_on),
        }
        for sp in specs
    ]


def _graf_rapport() -> dict[str, object]:
    """Sidste validering af producent-grafen. Selv-sikker: en flade maa ikke
    kunne vaeltes af det den rapporterer om."""
    try:
        from core.services.internal_cadence import sidste_graf_rapport
        return dict(sidste_graf_rapport) or {"rask": None,
                                             "note": "ikke valideret endnu"}
    except Exception:
        return {"rask": None, "note": "kunne ikke laeses"}
