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
from core.services.visible_round_identity import round_key as _round_key
from core.services.visible_run_wire import _sse, round_complete, round_start

UD = _REPO_ROOT / "apps" / "jarvis-desk" / "src" / "lib" / "__fixtures__" / "streamFrames.json"


RUN_ID = "run-fixture-1"


def _stempl_round_key(frames: list[str], key: str) -> list[str]:
    """Saet rundens noegle paa content_block_start som serverens translator goer.

    `visible_content_phases._stamp` skriver `round_key` paa nye blokke, og
    klientens reducer laeser den derfra. Emitteren kender ikke runder — den
    kender kun Anthropic-formatet — saa stemplingen goeres her, praecis som
    serverens eget lag goer den.
    """
    ud: list[str] = []
    for f in frames:
        if f.startswith("event: content_block_start"):
            data = json.loads(f.split("data: ", 1)[1])
            data["content_block"]["round_key"] = key
            ud.append(f"event: content_block_start\ndata: {json.dumps(data, ensure_ascii=False)}\n\n")
        else:
            ud.append(f)
    return ud


def _wrap(kind: str, frame: str) -> str:
    """Wrap en legacy-frame som `system_event`, praecis som sse_v2 goer.

    `visible_runs_sse_v2` sender ikke `round_start` raat: alt der ikke er en
    Anthropic-ramme gaar gennem `SystemEvent(kind=..., payload=...)`, hvis
    wire-format er `{"type": "system_event", "kind": ..., "payload": ...}`.
    Klienten afviser en frame uden `type`-felt (maalt 9/12-2026: `StreamError:
    Event round_start payload missing 'type' field`), saa uden wrappen maaler
    fixturen et format serveren ikke sender.
    """
    data = json.loads(frame.split("data: ", 1)[1])
    return _sse("system_event", {"type": "system_event", "kind": kind, "payload": data})


def _frames() -> list[str]:
    """Den kanoniske sekvens — runde 1 med vaerktoej, runde 2 med syntese.

    Rundeidentiteten kommer fra serverens EGNE wire-funktioner
    (`visible_run_wire.round_start` / `round_complete`) og noeglen fra
    `visible_round_identity.round_key`, wrappet som `system_event` ligesom
    sse_v2 goer det. Run-id-eventet er det samme `system_event(kind='run')`
    som `run_event_log` genkender — det er den frame der giver klienten et run
    at genoptage paa.
    """
    e = AnthropicSSEEmitter(message_id=RUN_ID, model="fixture-model")
    rk1 = _round_key(RUN_ID, 0)
    rk2 = _round_key(RUN_ID, 1)

    ud: list[str] = []
    # Run-identitet FOER message_start: uden den har klienten intet run at
    # genforbinde til, og reconnect-stien kan ikke maales.
    ud.append(_sse("system_event", {
        "type": "system_event", "kind": "run", "payload": {"run_id": RUN_ID},
    }))
    ud += list(e.begin_message())

    # Runde 1: en kort syntese, derefter et vaerktoejskald og dets resultat.
    ud.append(_wrap("round_start", round_start(RUN_ID, rk1, 0)))
    runde1 = list(e.text_delta("Jeg tjekker filen."))
    runde1 += list(e.tool_use_start("tool-1", "bash"))
    runde1 += list(e.tool_use_input_delta('{"command": "ls"}'))
    runde1 += list(e.tool_result_block(tool_use_id="tool-1", status="ok", content="fil.txt"))
    ud += _stempl_round_key(runde1, rk1)
    ud.append(_wrap("round_complete", round_complete(RUN_ID, [{"id": "tool-1"}])))

    # Runde 2: den endelige syntese i en NY tekstblok.
    ud.append(_wrap("round_start", round_start(RUN_ID, rk2, 1)))
    ud += _stempl_round_key(list(e.text_delta("Der ligger én fil.")), rk2)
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
