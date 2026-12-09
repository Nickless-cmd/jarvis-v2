"""Ambient Sound daemon — Layer 6½: background acoustic context.

Per roadmap v6/v7 (Jarvis' forslag, bekræftet af Claude):
  "Lag 6½: 4 gange om dagen, 10 sekunders lydniveau-sample, metadata-only.
  Ingen indhold gemmes — kun nøgle-ratio (talk/silence/music/noise)."

PRIVACY: The daemon is opt-in (ambient_sound_experiment_enabled, default
False). When enabled AND category == "talk" AND
ambient_sound_transcribe_enabled is True (default True), the 10s buffer
is written to a temp WAV, transcribed via HF Whisper, and the temp file
is deleted immediately after. Non-talk samples remain metadata-only.
Every sample (with or without transcript) is mirrored into Sansernes
Arkiv so Jarvis has a recallable audio timeline.

Requires `sounddevice` (optional dep). If unavailable, daemon silently skips.
If microphone is not accessible (permission denied, no device), same.

Categories: talk, music, silence, noise, mixed, intet_signal (input below the
instrument floor — says nothing about the room)
"""
from __future__ import annotations

import logging
import os
import tempfile
import wave
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from core.eventbus.bus import event_bus
from core.runtime.db import get_runtime_state_value, insert_private_brain_record, set_runtime_state_value
from core.runtime.settings import load_settings
from core.services.sensory_archive import INSTRUMENT_GULV

logger = logging.getLogger(__name__)

_STATE_KEY = "ambient_sound_daemon.state"
_SAMPLE_DURATION_SECONDS = 10
_SAMPLES_PER_DAY = 4
_COOLDOWN_HOURS = 24 / _SAMPLES_PER_DAY  # 6 hours between samples
_BUFFER_MAX = 50
_TRANSCRIBE_AMPLITUDE_FLOOR = 0.015  # below this, never bother transcribing
_SAMPLE_RATE = 44100

#: Hvor meget af en lyd-beskrivelse der maa arkiveres. Samme graense som
#: vision-vejen bruger (`visual_memory._MAX_DESC_CHARS`), saa de to kanaler
#: klipper ens — det er samme slags indtryk og samme slags fejl.
_MAX_DESC_CHARS = 300

#: Kategori og tekst for et input under instrumentets gulv. Teksten er fast:
#: der er intet for en model at beskrive.
_NO_SIGNAL = "intet_signal"
_NO_SIGNAL_DESCRIPTION = (
    "Mikrofonen gav intet læsbart signal — det siger intet om, hvorvidt rummet var stille."
)


def tick_ambient_sound_daemon() -> dict[str, object]:
    """Sample ambient audio level and classify. Runs 4x/day."""
    if not _experiment_enabled():
        return {"generated": False, "reason": "disabled"}

    state = _state()
    now = datetime.now(UTC)
    last_sample = _parse_iso(str(state.get("last_sample_at") or ""))
    if last_sample is not None:
        if (now - last_sample) < timedelta(hours=_COOLDOWN_HOURS):
            return {"generated": False, "reason": "cooldown"}

    category, amplitude_mean, amplitude_std, wav_path = _capture_sample()
    if category is None:
        return {"generated": False, "reason": "no_audio_device"}

    transcript = ""
    try:
        if (
            wav_path
            and category == "talk"
            and amplitude_mean >= _TRANSCRIBE_AMPLITUDE_FLOOR
            and _ambient_transcribe_enabled()
        ):
            transcript = _transcribe_sample(wav_path)
    finally:
        if wav_path:
            try:
                os.unlink(wav_path)
            except Exception:
                pass

    if category == _NO_SIGNAL:
        question = None
        description = _NO_SIGNAL_DESCRIPTION
    else:
        question = _sound_question(
            category=category,
            amplitude_mean=amplitude_mean,
            amplitude_std=amplitude_std,
            now=now,
        )
        description = _interpret_sound(
            category=category,
            amplitude_mean=amplitude_mean,
            amplitude_std=amplitude_std,
            now=now,
            question=question,
        )

    sample = {
        "sampled_at": now.isoformat(),
        "category": category,
        "amplitude_mean": round(amplitude_mean, 4),
        "amplitude_std": round(amplitude_std, 4),
        "description": description,
        "transcript": transcript,
        "question": question,
    }

    history = list(state.get("history") or [])
    history.insert(0, sample)
    if len(history) > _BUFFER_MAX:
        history = history[:_BUFFER_MAX]

    new_state = {
        "last_sample_at": now.isoformat(),
        "last_category": category,
        "last_description": description,
        "last_transcript": transcript,
        "history": history,
    }
    set_runtime_state_value(_STATE_KEY, new_state)

    _store_sample(sample, now)
    _archive_sensory(sample, now)

    return {
        "generated": True,
        "category": category,
        "amplitude_mean": amplitude_mean,
        "transcribed": bool(transcript),
    }


def _capture_sample(*, save_wav: bool = True) -> tuple[str | None, float, float, str | None]:
    """Record 10 seconds of audio, classify, optionally save to temp WAV.

    Returns (category, mean, std, wav_path) on success; (None, 0, 0, None) if
    the mic/device is unavailable. Caller is responsible for deleting the
    WAV file after transcription (or not) — see tick_ambient_sound_daemon.

    ``save_wav=False`` springer temp-WAV-skrivningen helt over (wav_path=None).
    Bruges af active_sensing, der kun skal have metadata til Sansernes Arkiv —
    ikke en transskriptions-fil.
    """
    try:
        import numpy as np
        import sounddevice as sd

        # Samme enhedsvalg som mic_listen: den indgang der MÅLES mest signal på.
        # Før valgte daemonen kun «Camera» og faldt ellers til ALSA default
        # (plughw:0, headsettet — rms 2 målt 9/12-2026).
        from core.tools.mic_listen_tool import _pick_input_device

        device, _name, rate = _pick_input_device(sd)
        if device is None:
            logger.warning("ambient_sound: no usable input device")
            return None, 0.0, 0.0, None
        # Kassér det første sekund: kameraets mic har et systematisk
        # opstarts-pop (målt 15/10-2026 over tre optagelser: rms 0.22-0.40 i
        # sekund 0 mod 0.009-0.016 derefter). Uden dette ville _classify se
        # peak 1.0 og kalde transienten for "tale".
        _warmup_s = 1.0
        samples = sd.rec(
            int((_SAMPLE_DURATION_SECONDS + _warmup_s) * rate),
            samplerate=rate,
            channels=1,
            dtype="float32",
            device=device,
            blocking=True,
        )
        samples = samples[int(_warmup_s * rate):]
        amplitude = np.abs(samples.flatten())
        mean = float(amplitude.mean())
        std = float(amplitude.std())
        peak = float(amplitude.max())
        # Under instrumentets gulv ved vi intet om rummet — heller ikke at der
        # er stille.
        category = _NO_SIGNAL if mean < INSTRUMENT_GULV else _classify(mean, std, peak)
        wav_path = _save_wav(samples, rate) if save_wav else None
        return category, mean, std, wav_path
    except ImportError:
        logger.debug("ambient_sound: sounddevice not available")
        return None, 0.0, 0.0, None
    except Exception as exc:
        logger.debug("ambient_sound: capture failed: %s", exc)
        return None, 0.0, 0.0, None


def _save_wav(samples, rate: int = _SAMPLE_RATE) -> str | None:
    """Write float32 mono samples to a temp 16-bit PCM WAV. Returns path or None."""
    try:
        import numpy as np

        fd, path = tempfile.mkstemp(prefix="jarvis-ambient-", suffix=".wav")
        os.close(fd)
        pcm = np.clip(samples.flatten() * 32767.0, -32768, 32767).astype("<i2")
        with wave.open(path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(pcm.tobytes())
        return path
    except Exception as exc:
        logger.debug("ambient_sound: wav save failed: %s", exc)
        return None


def _transcribe_sample(wav_path: str) -> str:
    """Transcribe a WAV via HF Whisper. Returns empty string on failure."""
    try:
        from core.tools.hf_inference_tools import transcribe_audio
        result = transcribe_audio(audio_source=wav_path, language="da")
        text = str(result.get("text") or "").strip()
        if result.get("status") == "error":
            logger.debug("ambient_sound: transcribe error: %s", text)
            return ""
        return text[:2000]
    except Exception as exc:
        logger.debug("ambient_sound: transcribe raised: %s", exc)
        return ""


def _ambient_transcribe_enabled() -> bool:
    try:
        from core.runtime.settings import load_settings
        settings = load_settings()
        return bool(settings.extra.get("ambient_sound_transcribe_enabled", True))
    except Exception:
        return True


def _classify(mean: float, std: float, peak: float = 0.0) -> str:
    """Classify amplitude stats into acoustic category. No content analysis.

    Peak-aware (rekalibreret 11. jul til USB-mic'en): tale er BURSTET — mest stilhed
    mellem lydene — så gennemsnittet kan ikke skelne stilhed (mean 0.008) fra tale
    (mean 0.010). PEAK adskiller rent: stille rum ~0.05 (op til ~0.17 ved klik), tale
    ~0.30. Falder tilbage til den gamle mean-baserede logik hvis peak ikke gives (0)."""
    if peak > 0.0:
        if peak < 0.15:
            return "silence"
        # Høj peak: skeln tale (variabel + energi) fra vedvarende tone / enkelt klik.
        if std >= 0.012 and mean >= 0.004:
            return "talk"
        if std < 0.006 and mean >= 0.02:
            return "music"
        return "noise"
    # Legacy mean-baseret (bevaret for bagud-kompatibilitet / andre kilder)
    if mean < 0.005:
        return "silence"
    if mean < 0.02:
        return "silence" if std < 0.01 else "noise"
    if std / (mean + 1e-9) < 0.5:
        return "music"
    if mean > 0.05:
        return "talk"
    return "mixed"


def _store_sample(sample: dict, now: datetime) -> None:
    now_iso = now.isoformat()
    category = str(sample.get("category") or "")
    amplitude = float(sample.get("amplitude_mean") or 0)
    transcript = str(sample.get("transcript") or "").strip()
    detail = f"amplitude_mean={amplitude:.4f} category={category}"
    if transcript:
        detail += f" transcript={transcript[:400]}"
    summary = f"Ambient: {category}"
    if transcript:
        summary = f"Ambient talk: {transcript[:120]}"
    try:
        insert_private_brain_record(
            record_id=f"pb-ambient-{uuid4().hex[:12]}",
            record_type="ambient-sound",
            layer="lag_6_half",
            session_id="heartbeat",
            run_id=f"ambient-sound-{uuid4().hex[:12]}",
            focus="ambient_acoustics",
            summary=summary,
            detail=detail,
            source_signals="ambient_sound_daemon",
            confidence="high",
            created_at=now_iso,
        )
    except Exception:
        pass
    try:
        event_bus.publish(
            "ambient_sound.sampled",
            {
                "category": category,
                "amplitude_mean": amplitude,
                "sampled_at": now_iso,
                "has_transcript": bool(transcript),
            },
        )
    except Exception:
        pass


def _archive_sensory(sample: dict, now: datetime) -> None:
    """Mirror every ambient sample into Sansernes Arkiv. Silent on failure."""
    category = str(sample.get("category") or "")
    description = str(sample.get("description") or "").strip()
    transcript = str(sample.get("transcript") or "").strip()
    amplitude_mean = float(sample.get("amplitude_mean") or 0)
    amplitude_std = float(sample.get("amplitude_std") or 0)
    if transcript:
        content = f"[hørt tale]: {transcript}"
        if description:
            content += f"\n\n(rumstemning: {description})"
    elif description:
        content = description
    else:
        content = f"Lydbillede: {category}"
    try:
        from core.services.sensory_archive import record_audio
        record_audio(
            content,
            metadata={
                "source": "ambient_sound_daemon",
                "category": category,
                "amplitude_mean": round(amplitude_mean, 4),
                "amplitude_std": round(amplitude_std, 4),
                "transcribed": bool(transcript),
                "sampled_at": now.isoformat(),
                "question": sample.get("question"),
                "frame_hash": None,
            },
        )
    except Exception as exc:
        logger.warning("ambient_sound: archive mirror failed: %s", exc)


def get_latest_ambient_sound_for_prompt() -> str:
    """Return a nuanced description of recent ambient sound for prompt injection."""
    if not _experiment_enabled():
        return ""
    state = _state()
    last_at = state.get("last_sample_at") or ""
    if not last_at:
        return ""
    dt = _parse_iso(str(last_at))
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    minutes_ago = int((datetime.now(UTC) - dt).total_seconds() / 60)
    if minutes_ago > 12 * 60:
        return ""
    # Coarse bucketed age — see visual_memory._coarse_age_label for rationale
    # (per-hour labels were the worst pre-catalog prompt-cache breaker).
    from core.services.visual_memory import _coarse_age_label
    time_label = " " + _coarse_age_label(minutes_ago)
    transcript = str(state.get("last_transcript") or "").strip()
    description = str(state.get("last_description") or "").strip()
    if not description:
        _LABELS = {
            "talk": "der var tale i rummet",
            "music": "der var musik",
            "silence": "det var stille",
            "noise": "der var baggrundsstøj",
            "mixed": "blandet lyd — tale + musik/støj",
        }
        last_cat = str(state.get("last_category") or "").strip()
        description = _LABELS.get(last_cat, last_cat)
    if transcript:
        return f"[lyd{time_label}]: {description} — hørte: \"{transcript[:140]}\""
    return f"[lyd{time_label}]: {description}"


def build_ambient_sound_surface() -> dict:
    state = _state()
    return {
        "enabled": _experiment_enabled(),
        "last_sample_at": state.get("last_sample_at") or "",
        "last_category": state.get("last_category") or "",
        "history": list(state.get("history") or [])[:10],
        "sample_count": len(list(state.get("history") or [])),
    }


_SOUND_PROMPTS = [
    (
        "Lydbilledet er klassificeret som '{category}' "
        "(amplitude: gennemsnit={mean:.4f}, variation={std:.4f}, tidspunkt={hour}:xx). "
        "Output: én kort linje på dansk der beskriver stemningen i rummet. "
        "Tænk på tidspunkt og intensitet — ikke blot kategorien. "
        "Undgå: 'det er stille', 'der er musik'. Vær konkret og sanselig."
    ),
    (
        "Lydniveauet er '{category}' (mean={mean:.4f}, std={std:.4f}) klokken ~{hour}. "
        "Hvad fortæller dette lydmønster om hvad der foregår i rummet? "
        "Output: én linje på dansk — fokus på energi og tilstedeværelse."
    ),
    (
        "Akustisk snapshot: kategori='{category}', amplitude={mean:.4f}, tid={hour}:xx. "
        "Beskriv på dansk hvad øret ville bemærke. "
        "Kontrast med stilhed eller larm — hvad er karakteristisk ved netop dette?"
    ),
    (
        "Lydklassifikation: '{category}' (variation={std:.4f} ift. niveau={mean:.4f}). "
        "Output: én linje på dansk om den akustiske stemning — "
        "beskrevet til én der ikke er i rummet."
    ),
]


def _sound_question(
    *,
    category: str,
    amplitude_mean: float,
    amplitude_std: float,
    now: datetime,
) -> str:
    """Return the exact rotating prompt used to interpret one audio sample."""
    import time as _time
    prompt_template = _SOUND_PROMPTS[int(_time.time() // 3600) % len(_SOUND_PROMPTS)]
    return prompt_template.format(
        category=category,
        mean=amplitude_mean,
        std=amplitude_std,
        hour=now.hour,
    )


def _interpret_sound(
    *,
    category: str,
    amplitude_mean: float,
    amplitude_std: float,
    now: datetime,
    question: str | None = None,
) -> str:
    """Generate a nuanced Danish description from acoustic metadata via LLM."""
    prompt = question or _sound_question(
        category=category,
        amplitude_mean=amplitude_mean,
        amplitude_std=amplitude_std,
        now=now,
    )
    try:
        from core.services.daemon_llm import daemon_llm_call
        # `max_len` er TEGN, ikke tokens, og `daemon_llm_call` klipper haardt
        # (`text[:max_len]`). Maalt 7/11-2026: 83 af 99 lyd-poster i 30 dage
        # sluttede midt i et ord, og den laengste var praecis 80 tegn — fordi
        # 80 ikke kan baere en dansk saetning. Graensen skal vaere over hvad en
        # saetning fylder, ellers klipper vi foer der findes noget at klippe ved.
        raw = daemon_llm_call(prompt, max_len=240, fallback="", daemon_name="ambient_sound")
        text = str(raw or "").strip()
        if text:
            # Lækage-værn (målt 7/11-2026): modellen gentager af og til sin egen
            # instruktion eller gengiver promptens metadata i stedet for at
            # beskrive lyden. Teksten ender to steder — i `last_description`,
            # som `get_latest_ambient_sound_for_prompt()` injicerer i prompten
            # (så Jarvis læser sin egen instruktion som en sansning), og i
            # Sansernes Arkiv. Arkiv-gaten fangede det ikke, fordi dens mønstre
            # er bygget på billed-prompter. Returnér tom tekst: så skriver
            # arkivet «Lydbillede: <kategori>», som er ærlig metadata.
            from core.services.sensory_archive import er_prompt_ekko

            if er_prompt_ekko(text):
                logger.warning(
                    "ambient_sound: LLM echoed its own prompt, dropped: %s",
                    text[:80],
                )
                return ""
            # Klip ved en SAETNINGSGRAENSE — ikke blindt ved tegnet.
            #
            # Vision-vejen fik samme fejl rettet 7/10-2026, og detektoren sad
            # samme sted: i daemonen, ikke i arkivet. `return text[:200]` var
            # desuden DOED kode indtil nu, fordi `max_len=80` allerede havde
            # klippet ved 80. Et halvt led LIGNER et indtryk — det har laengde
            # — men det er et svar der aldrig blev faerdigt.
            from core.services.sensory_archive import klip_ved_saetningsgraense

            hel = klip_ved_saetningsgraense(text, _MAX_DESC_CHARS)
            return hel if hel else text[:_MAX_DESC_CHARS].rstrip() + "…"
    except Exception as exc:
        logger.debug("ambient_sound: LLM interpretation failed: %s", exc)
    return ""


def _experiment_enabled() -> bool:
    try:
        from core.runtime.settings import load_settings
        settings = load_settings()
        return bool(settings.extra.get("ambient_sound_experiment_enabled", False))
    except Exception:
        return False


def count_music_samples_last_hours(hours: int = 24) -> tuple[int, int]:
    """Return (music_count, total_count) for samples in the last `hours` hours.

    Reads from the persisted history buffer in runtime_state. Samples without
    a parseable `sampled_at` are skipped. Returns (0, 0) on any error.
    """
    try:
        state = _state()
    except Exception:
        return 0, 0
    history = state.get("history") or []
    if not isinstance(history, list):
        return 0, 0

    cutoff = datetime.now(UTC) - timedelta(hours=max(int(hours), 1))
    total = 0
    music = 0
    for sample in history:
        if not isinstance(sample, dict):
            continue
        sampled_at_iso = str(sample.get("sampled_at") or "").strip()
        if not sampled_at_iso:
            continue
        try:
            sampled_at = datetime.fromisoformat(sampled_at_iso.replace("Z", "+00:00"))
            if sampled_at.tzinfo is None:
                sampled_at = sampled_at.replace(tzinfo=UTC)
        except Exception:
            continue
        if sampled_at < cutoff:
            continue
        total += 1
        if str(sample.get("category") or "").strip().lower() == "music":
            music += 1
    return music, total


def _select_music_influence_phrase(*, ratio: float) -> str:
    """3-tier rotating phrase based on music-to-total ratio.

    No LLM. 30-day review may expand to more variants if these feel rote.
    """
    if ratio >= 1.0:
        return "Musikken har haft dig hele dagen."
    if ratio > 0.5:
        return "Rytmen kan bære dig."
    return "Musik har været i rummet."


def get_music_accumulator_for_prompt() -> str:
    """Return prompt fragment if music threshold met, else empty string.

    Format: "Musik (sidste {h}h): {music}/{total} samples — {phrase}"
    Empty if music_count below settings threshold OR total == 0.
    """
    try:
        settings = load_settings()
        threshold = int(settings.music_accumulator_threshold_samples)
        window = int(settings.music_accumulator_window_hours)
    except Exception:
        threshold = 2
        window = 24

    music, total = count_music_samples_last_hours(hours=window)
    if music < threshold or total == 0:
        return ""

    ratio = music / total
    phrase = _select_music_influence_phrase(ratio=ratio)
    return f"Musik (sidste {window}h): {music}/{total} samples — {phrase}"


def _state() -> dict:
    val = get_runtime_state_value(_STATE_KEY, default={})
    return dict(val) if isinstance(val, dict) else {}


def _parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except Exception:
        return None
