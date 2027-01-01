"""Append the dynamic memory inputs in their original order, before chat and Code."""
from __future__ import annotations

from core.services.frame_timing import section


def append_memory_inputs(
    _dyn_memory_recall: list[str], _dyn_tail: list[str], derived_inputs: list[str], *,
    user_message, workspace_dir, session_id, _tail_add, _sec_err, _timed_result,
    _decision_due, _future_decision_memory,
) -> None:
    # ── MEMORY group (audit #3, 2026-07-22): MEMORY.md + recall bundle together,
    # right after the diagnostics. He speaks from his state, not from recall — so
    # recall sits here, not at the top (Jarvis-review 2026-06-22).
    # 2026-09-04 (memory repair, R4): lektier fra rettelser/tool-fejl/self-review
    # — de mest lignende først, så de stærkeste. Ind i hukommelsesgruppen.
    try:
        from core.services.lessons import build_lessons_section as _bls
        with section("tail_lessons"):
            _lessons_text = _bls(user_message)
        if _lessons_text:
            _dyn_memory_recall.append(_lessons_text)
            derived_inputs.append("lessons (memory group)")
    except Exception as _e:
        _sec_err("lessons", _e)
    # ── LÆRT OM BJØRN (lærings-sløjfe 4/9, blok A) ──────────────────────────
    # `## Lært` i USER.md er læsesiden for alt konsolideringen har lært om ham.
    # Målt 4/9: 146 lærte præferencer stod i `## Durable Preferences` (linje 70
    # af 202) og nåede ALDRIG prompten — hverken via "første 40 linjer" eller
    # via Kerne. Her udvælges de 3 mest relevante for det han lige skrev.
    try:
        from core.services.prompt_sections.learned_about_user import (
            build_learned_section as _bls_learned,
            build_profile_section as _bps_profile,
        )
        with section("tail_learned"):
            _learned_text = _bls_learned(user_message, workspace_dir=workspace_dir)
        if _learned_text:
            _dyn_memory_recall.append(_learned_text)
            derived_inputs.append("learned about user (memory group)")
        # 15/11-2026: `## Personal` + `## People` havde nul læsere — familien og
        # de biografiske fakta var usynlige medmindre brain tilfældigt dækkede
        # dem. Fast sektion med eget budget, uafhængig af Lært-tærsklen.
        with section("tail_profile"):
            _profile_text = _bps_profile(workspace_dir=workspace_dir)
        if _profile_text:
            _dyn_memory_recall.append(_profile_text)
            derived_inputs.append("user profile personal+people (memory group)")
    except Exception as _e:
        _sec_err("learned about user", _e)
    # Bruger-modellen (kommunikationsstil, målt hvert 10. minut) nåede kun
    # heartbeat-prompten. Den hører til i samtalen — det er DER stilen bruges.
    try:
        from core.services.user_model_daemon import build_user_model_prompt_line as _bump
        with section("tail_user_model"):
            _um_line = _bump()
        if _um_line:
            _dyn_memory_recall.append(_um_line)
            derived_inputs.append("user model (memory group)")
    except Exception as _e:
        _sec_err("user model", _e)
    # ── BRUGER-HENSYN (25/10-2026) ──────────────────────────────────────────
    # `## Kerne` injiceres fast og `## Lært` relevans-udvalgt, men et HENSYN som
    # «foreslå ikke kød — medmindre han selv spørger om madvaner» findes ikke som
    # kategori nogen af stederne: det er en handling, ikke en biografisk note.
    # `user_model_daemon` måler kun stil. Sektionen har varig/situationel levetid
    # og bærer sin egen grænse, så den ikke bliver et absolut forbud.
    # Denne fil er FÆLLES for chat og code — derfor virker hensynene i begge
    # laner uden en særskilt kobling pr. mode.
    try:
        from core.services.user_hensyn import byg_hensyn_sektion as _bhs
        with section("tail_hensyn"):
            _hensyn_text = _bhs()
        if _hensyn_text:
            _dyn_memory_recall.append(_hensyn_text)
            derived_inputs.append("user hensyn (memory group)")
    except Exception as _e:
        _sec_err("user hensyn", _e)
    # Redesign 4/9: én "Siden sidst"-linje når en proaktiv kandidat er relevant.
    try:
        from core.services.proactive_candidates import build_since_last_line as _bsl
        with section("tail_candidates"):
            _since_line = _bsl(user_message, session_id=str(session_id or ""))
        if _since_line:
            _dyn_memory_recall.append(_since_line)
            derived_inputs.append("since-last candidate (memory group)")
    except Exception as _e:
        _sec_err("since-last candidate", _e)
    # Morgentråden (session_continuity) havde ingen læser i nogen prompt-builder.
    try:
        from core.services.session_continuity import get_latest_morning_thread as _glmt
        with section("tail_morning"):
            _mt = _glmt() or {}
        _mt_text = str(_mt.get("thread_text") or "").strip()
        if _mt_text:
            import datetime as _mt_dt
            _mt_created = _mt_dt.datetime.fromisoformat(
                str(_mt.get("created_at") or "").replace("Z", "+00:00")
            )
            if _mt_created.tzinfo is None:
                _mt_created = _mt_created.replace(tzinfo=_mt_dt.timezone.utc)
            if (_mt_dt.datetime.now(_mt_dt.timezone.utc) - _mt_created) < _mt_dt.timedelta(hours=6):
                _tail_add("morning thread", f"[morgentråd]: {_mt_text[:200]}")
    except Exception as _e:
        _sec_err("morning thread", _e)
    # 2026-09-04 (memory repair, R2): én overskrift for hele gruppen, så
    # hukommelsen ikke arver diagnostik-blokkens "citér det ALDRIG".
    try:
        from core.services.decision_action_gate import action_section, record_opportunities
        from core.services.run_autonomy_context import current_run_id

        with section("tail_decision"):
            _current_recall = _timed_result(
                _future_decision_memory, "decision_current_recall", default=None, max_s=0.8,
            )
            _action_text = action_section(user_message, recall_text=_current_recall) if _decision_due else ""
            if _action_text:
                _dyn_tail.append(_action_text)
                record_opportunities(
                    current_run_id(), user_message, memory_recalled=bool(_current_recall),
                )
    except Exception as _e:
        _sec_err("current-turn decision action", _e)
    # Trin 2 i undren-kaeden (Bjoern 3/11-2026): spoergsmaalet skal MOEDES, ikke
    # sendes. Det ligger her — foer hukommelsesgruppen — fordi det er en
    # vurdering jeg skal foretage FOER jeg svarer, ikke et minde jeg slaar op.
    # Blokken er cache-stabil: den aendrer sig kun naar en undren rejses eller
    # vurderes, ikke med brugerens besked. Self-safe → ingen sektion.
    try:
        from core.services.existential_wonder_daemon import build_wonder_prompt_section

        with section("tail_wonder"):
            _wonder_text = build_wonder_prompt_section()
        if _wonder_text:
            _dyn_tail.append(_wonder_text)
            derived_inputs.append("undren (user-msg tail)")
    except Exception as _e:
        _sec_err("undren", _e)
