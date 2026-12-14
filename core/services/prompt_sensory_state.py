"""Chat sensory state from bounded recorded fields, never mood-to-fact inference."""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any, Callable

logger = logging.getLogger(__name__)
_AUDIO_CLASSES = frozenset({'silence', 'talk', 'music', 'noise', 'mixed'})
_UNCHANGED_REPORTS = frozenset({'intet mærkbart ændret', 'ingen mærkbar ændring'})


def _age(timestamp: object, now: datetime) -> tuple[str, bool]:
    from core.services.visual_memory import _coarse_age_label
    try:
        stamp = datetime.fromisoformat(str(timestamp).replace('Z', '+00:00'))
    except ValueError:  # Unparseable timestamps must not turn old observations into current facts.
        return 'tidspunkt ukendt', False
    if stamp.tzinfo is None:
        return 'tidszone ukendt', False
    minutes = (now - stamp.astimezone(UTC)).total_seconds() / 60
    if minutes < 0:
        return 'tidspunkt i fremtiden', False
    return _coarse_age_label(int(minutes)), minutes <= 720


def render_sensory_state(*, visual: dict[str, Any] | None,
                         audio: dict[str, Any] | None,
                         now: datetime | None = None) -> str:
    """Project known status and freshness, without claiming motion or room contents.

    Visual descriptions have no structured room-state fields. Only explicit
    no-change reports are recognized; any other prose leaves change unknown.
    Audio categories are amplitude classifications, not verified speech/music.
    """
    now = now or datetime.now(UTC)
    sight = 'syn: ukendt'
    sound = 'lydklasse: ukendt'
    if visual:
        age, fresh = _age(visual.get('captured_at'), now)
        description = str(visual.get('description') or '').strip().lower().rstrip('.!')
        if fresh and description in _UNCHANGED_REPORTS:
            sight = f'syn: uændret rapporteret {age}'
        elif fresh and description:
            sight = f'syn: indtryk registreret, ændring ukendt {age}'
        else:
            sight = f'syn: ukendt ({age})'
    if audio:
        age, fresh = _age(audio.get('last_sample_at'), now)
        category = str(audio.get('last_category') or '')
        if fresh and category in _AUDIO_CLASSES:
            sound = f'lydklasse: {category} {age} (amplitude)'
        else:
            sound = f'lydklasse: ukendt ({age})'
    return f'{sight}; {sound}'


def build_sensory_state() -> str:
    """Read existing observations only; never capture, infer or write runtime state."""
    visual = audio = None
    try:
        from core.services import visual_memory
        if visual_memory._enabled():
            records = visual_memory._load_records()
            visual = records[-1] if records else None
    except Exception:
        logger.exception('chat sensory state: visual observation unavailable')
    try:
        from core.services import ambient_sound_daemon
        if ambient_sound_daemon._experiment_enabled():
            audio = ambient_sound_daemon._state()
    except Exception:
        logger.exception('chat sensory state: audio observation unavailable')
    return render_sensory_state(visual=visual, audio=audio)


def append_sensory_context(*, mode: str, add: Callable, on_error: Callable) -> None:
    """Extracted orchestrator call, keeping producer exceptions observable."""
    try:
        from core.services.prompt_sections.private_layer_sections import _visible_visual_memory_section
        add('senses and continuity', _visible_visual_memory_section(mode=mode))
    except Exception as exc:
        on_error('senses and continuity', exc)
