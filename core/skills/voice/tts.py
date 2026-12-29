"""Text-to-speech — ElevenLabs (primary) with edge-tts fallback."""

import asyncio
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

# Default: Jesper — Danish, calm, deep, professional (rigsdansk).
# Switched 2026-09-06 by Bjørn's request after voice-channel debut on mobile:
# Mads (the previous default) came across too bright/light over the phone, and
# Bjørn wanted the deeper, more "classic Jarvis" character. Jesper is the same
# calm/deep profile he originally favored on 2026-09-03 when Mads was picked.
# Voice-id history:
#   Mads = BIWC0507fYMfhPcAEIRP  (2026-09-03 → 2026-09-06, first identity-choice)
#   Jesper = Bl1YwS3uJac5zEOSNESn (default from 2026-09-06)
#   Mathias = ygiXC2Oa1BiHksD3WkJZ (prior default, 2026-05-09, jutlandic)
#   George = JBFqnCBsd6RMkjVDRZzb (English, prior default)
# Override via env JARVIS_TTS_VOICE_ID for quick swaps without code change.
# Alternatives: Constantin=Hp07ONf6C5qlCKOeB4oo (calm soothing, rigsdansk),
#               Søren=xj6X4BCUsv9oxohm1E8o (confident versatile, rigsdansk),
#               Thomas Hansen (warm deep), Silas=zxOsfOSiCmMzuDwp7o8G (young).
ELEVENLABS_VOICE_ID = os.environ.get(
    "JARVIS_TTS_VOICE_ID", "Bl1YwS3uJac5zEOSNESn"
)
# edge-tts fallback voices — Danish primary, English fallback
EDGE_VOICES = ["da-DK-JeppeNeural", "en-GB-RyanNeural"]

# Resolve audio-playback binaries dynamically (conda env vs system PATH).
# Fallback paths for the conda ai environment where these are installed.
_CONDA_BIN = Path("/home/bs/miniconda3/envs/ai/bin")
_FFMPEG = shutil.which("ffmpeg") or str(_CONDA_BIN / "ffmpeg")
_PAPLAY = shutil.which("paplay") or str(_CONDA_BIN / "paplay")
_FFPLAY = shutil.which("ffplay") or str(_CONDA_BIN / "ffplay")
_APLAY = shutil.which("aplay") or "/usr/bin/aplay"


def _get_elevenlabs_key() -> str | None:
    try:
        from core.runtime.secrets import read_runtime_key
        return str(read_runtime_key("elevenlabs_api_key") or "").strip() or None
    except Exception:
        return None


def _synthesize_elevenlabs(text: str) -> str:
    """Generate MP3 via ElevenLabs API. Returns path to temp file."""
    from elevenlabs.client import ElevenLabs
    key = _get_elevenlabs_key()
    if not key:
        raise RuntimeError("No ElevenLabs API key")
    client = ElevenLabs(api_key=key)
    audio = client.text_to_speech.convert(
        voice_id=ELEVENLABS_VOICE_ID,
        text=text,
        model_id="eleven_flash_v2_5",
        output_format="mp3_44100_128",
    )
    with tempfile.NamedTemporaryFile(suffix=".mp3", prefix="jarvis_el_", delete=False) as handle:
        try:
            for chunk in audio:
                handle.write(chunk)
            if not handle.tell():
                raise RuntimeError("Empty ElevenLabs response")
            return handle.name
        except BaseException:
            Path(handle.name).unlink(missing_ok=True)
            raise


async def _synthesize_edge(text: str) -> str:
    """Generate MP3 via edge-tts. Returns path to temp file."""
    import edge_tts
    with tempfile.NamedTemporaryFile(suffix=".mp3", prefix="jarvis_edge_", delete=False) as handle:
        path = handle.name
    try:
        communicate = edge_tts.Communicate(text, EDGE_VOICES[0])
        await communicate.save(path)
        return path
    except BaseException:
        Path(path).unlink(missing_ok=True)
        raise


def _pipewire_env() -> dict:
    import os
    return {**os.environ, "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}"}


def play_audio(path: str) -> None:
    """Play an audio file: PipeWire/PulseAudio, then SDL, then ALSA direkte.

    Containeren har hverken PulseAudio eller PipeWire (målt 19/12-2026):
    `paplay` og `ffplay` giver begge exit 1, mens `aplay` på kort 0 virker.
    Uden det tredje led fejlede `speak` på hver eneste container-kørsel.
    """
    wav_path = path + ".play.wav"
    subprocess.run(
        [_FFMPEG, "-y", "-i", path, "-ar", "48000", "-ac", "2", wav_path],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )
    try:
        for argv, env in (
            ([_PAPLAY, wav_path], _pipewire_env()),
            ([_FFPLAY, "-nodisp", "-autoexit", wav_path], None),
            ([_APLAY, "-q", wav_path], None),
        ):
            try:
                subprocess.run(
                    argv,
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    env=env,
                )
                return
            except (FileNotFoundError, subprocess.CalledProcessError):  # mangler eller fejler her — prøv den næste
                continue
        raise RuntimeError(f"ingen afspiller kunne spille {path}")
    finally:
        try:
            Path(wav_path).unlink()
        except OSError:
            pass


def _run_edge_tts_in_thread(text: str) -> str:
    """Run edge-tts in a dedicated thread+loop (handles both sync/async callers)."""
    import threading
    result: list[str | None] = [None]
    exc: list[Exception | None] = [None]

    def _target():
        new_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(new_loop)
        try:
            result[0] = new_loop.run_until_complete(_synthesize_edge(text))
        except Exception as e:
            exc[0] = e
        finally:
            new_loop.close()

    t = threading.Thread(target=_target, daemon=True)
    t.start()
    t.join()
    if exc[0]:
        raise exc[0]
    return result[0]  # type: ignore[return-value]


def _edge_fallback(text: str) -> str:
    """Synthesize via edge-tts, handling both sync and async callers."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        # No running loop — normal sync caller
        return asyncio.run(_synthesize_edge(text))
    # Running loop exists — use dedicated thread
    return _run_edge_tts_in_thread(text)


def say(text: str, blocking: bool = True) -> str:
    """Synthesize and play text. ElevenLabs primary, edge-tts fallback."""
    try:
        path = _synthesize_elevenlabs(text)
    except Exception as exc:
        print(f"[tts] ElevenLabs failed ({type(exc).__name__}), falling back to edge-tts")
        path = _edge_fallback(text)

    def _play_and_cleanup():
        try:
            play_audio(path)
        finally:
            Path(path).unlink(missing_ok=True)

    if blocking:
        _play_and_cleanup()
    else:
        import threading
        threading.Thread(target=_play_and_cleanup, daemon=True).start()

    return path
