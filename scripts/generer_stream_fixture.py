#!/usr/bin/env python3
"""Genererer en deterministisk SSE-fixture fra den AEGTE server-emitter.

Hvorfor
-------
Streaming-accepten maa ikke afhaenge af et betalt modelkald: et modelkald
svarer forskelligt hver gang, og en accept der er groen i dag og roed i
morgen maaler modellen, ikke transporten. Men den maa heller ikke maale en
efterligning. Derfor genereres frames her af ``AnthropicSSEEmitter`` —
samme klasse som serveren bruger — og gemmes som JSON. Klient-testen foerer
dem derefter gennem ``startStream`` og ``streamReducer``.

Fixturen indeholder bevidst:
  * to runder (vaerktoejskald foerst, syntese bagefter),
  * en tekstblok FOER vaerktoejet (syntese mellem runder),
  * et tool_result som foerste-klasses blok,
  * ``message_stop`` som terminal frame,
  * et eksplicit afbrudspunkt, saa reconnect kan maales fra et offset.

Kør: python scripts/generer_stream_fixture.py
Skriver: apps/jarvis-desk/src/lib/__fixtures__/streamFrames.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from core.services.anthropic_sse_emitter import AnthropicSSEEmitter

UD = _REPO_ROOT / "apps" / "jarvis-desk" / "src" / "lib" / "__fixtures__" / "streamFrames.json"


def _frames() -> list[str]:
    """Den kanoniske sekvens — runde 1 med vaerktoej, runde 2 med syntese."""
    e = AnthropicSSEEmitter(message_id="run-fixture-1", model="fixture-model")

    ud: list[str] = []
    ud += list(e.begin_message())

    # Runde 1: en kort syntese, derefter et vaerktoejskald og dets resultat.
    ud += list(e.text_delta("Jeg tjekker filen."))
    ud += list(e.tool_use_start("tool-1", "bash"))
    ud += list(e.tool_use_input_delta('{"command": "ls"}'))
    ud += list(e.tool_result_block(tool_use_id="tool-1", status="ok", content="fil.txt"))

    # Runde 2: den endelige syntese i en NY tekstblok.
    ud += list(e.text_delta("Der ligger én fil."))
    ud += list(e.end_message(stop_reason="end_turn", output_tokens=42))
    return ud


def _afbrudspunkt(frames: list[str]) -> int:
    """Indeks efter tool_result — her klippes forbindelsen i reconnect-testen."""
    for i, f in enumerate(frames):
        if '"type": "tool_result"' in f or '"type":"tool_result"' in f:
            return i + 1
    return max(1, len(frames) // 2)


def main() -> int:
    frames = _frames()
    data = {
        "beskrivelse": (
            "Deterministisk SSE-sekvens genereret af AnthropicSSEEmitter. "
            "Ændrer du emitterens wire-format, skal denne fil regenereres."
        ),
        "generator": "scripts/generer_stream_fixture.py",
        "message_id": "run-fixture-1",
        "frames": frames,
        "afbrudspunkt": _afbrudspunkt(frames),
    }
    UD.parent.mkdir(parents=True, exist_ok=True)
    UD.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"skrev {len(frames)} frames → {UD.relative_to(_REPO_ROOT)}")
    print(f"afbrudspunkt efter frame {data['afbrudspunkt']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
