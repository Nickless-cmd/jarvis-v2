"""Translator integration tests — legacy SSE → v2 protokol.

Mocker en sekvens af legacy SSE-events fra start_visible_run() og
verificerer at translate_to_v2() udsender Anthropic-formaterede events
i den rigtige rækkefølge.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from typing import AsyncIterator

import pytest

from core.services.visible_runs_sse_v2 import translate_to_v2


def _legacy_sse(event: str, data: dict) -> str:
    """Byg en legacy SSE-streng som start_visible_run yielder."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _parse_v2_events(stream_output: list[str]) -> list[tuple[str, dict]]:
    """Parse v2 SSE-strenge til liste af (event_name, payload)."""
    events: list[tuple[str, dict]] = []
    for line in stream_output:
        if not line.strip():
            continue
        m = re.match(
            r"event:\s*(\S+)\ndata:\s*([^\n]+)\n\n", line,
        )
        if not m:
            continue
        events.append((m.group(1), json.loads(m.group(2))))
    return events


async def _collect(gen: AsyncIterator[str]) -> list[str]:
    return [item async for item in gen]


@pytest.mark.asyncio
async def test_svarmarkoer_efter_rundeseparator_beholder_producentens_blokidentitet():
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse('delta', {'type': 'delta', 'run_id': 'r', 'delta': '\n\n', 'round_separator': True})
        yield _legacy_sse('delta', {'type': 'delta', 'run_id': 'r',
                                    'delta': '[[jarvis:answer]]Svaret', 'blok_id': 'blk_svar'})
        yield _legacy_sse('done', {'type': 'done', 'run_id': 'r', 'status': 'completed'})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id='r', session_id='s', ping_interval_s=999)))
    answer_index = next(data['index'] for kind, data in events
                        if kind == 'content_block_delta' and 'Svaret' in data['delta'].get('text', ''))
    answer = next(data['content_block'] for kind, data in events
                  if kind == 'content_block_start' and data['index'] == answer_index)
    assert answer['blok_id'] == 'blk_svar'
    assert not any(kind == 'content_block_delta' and data['delta'].get('text') == '\n\n'
                   for kind, data in events)


@pytest.mark.asyncio
async def test_rundeseparator_bevares_naar_tekstblokken_stadig_er_aaben():
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse('delta', {'type': 'delta', 'run_id': 'r', 'delta': 'Første.'})
        yield _legacy_sse('delta', {'type': 'delta', 'run_id': 'r', 'delta': '\n\n', 'round_separator': True})
        yield _legacy_sse('delta', {'type': 'delta', 'run_id': 'r', 'delta': 'Næste.'})
        yield _legacy_sse('done', {'type': 'done', 'run_id': 'r', 'status': 'completed'})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id='r', session_id='s', ping_interval_s=999)))
    text = ''.join(data['delta'].get('text', '') for kind, data in events if kind == 'content_block_delta')
    assert text == 'Første.\n\nNæste.'


@pytest.mark.asyncio
async def test_basic_text_flow():
    """Standard: delta'er + done → message_start, text-block, deltas, stop."""
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("run", {"type": "run", "run_id": "visible-1", "origin": "wakeup"})
        yield _legacy_sse("delta", {"type": "delta", "run_id": "visible-1", "delta": "Hej "})
        yield _legacy_sse("delta", {"type": "delta", "run_id": "visible-1", "delta": "verden"})
        yield _legacy_sse("done", {
            "type": "done", "run_id": "visible-1", "status": "completed",
            "input_tokens": 100, "output_tokens": 5,
        })

    output = await _collect(translate_to_v2(
        legacy(), run_id="visible-1", model="m", provider="p", lane="l",
        session_id="sess", ping_interval_s=999.0,  # disable ping for test
    ))
    events = _parse_v2_events(output)
    event_names = [e[0] for e in events]

    # Forventet sekvens
    assert event_names[0] == "message_start"
    assert events[0][1]["message"]["origin"] == "wakeup"
    assert "content_block_start" in event_names
    # Delta-events ind imellem
    delta_events = [e for e in events if e[0] == "content_block_delta"]
    assert len(delta_events) == 2
    assert delta_events[0][1]["delta"]["text"] == "Hej "
    assert delta_events[1][1]["delta"]["text"] == "verden"
    # Afslutning
    assert "content_block_stop" in event_names
    assert "message_delta" in event_names
    assert "message_stop" in event_names
    assert not any(
        kind == "system_event" and data.get("kind") == "provisional_text_delta"
        for kind, data in events
    )

    # message_delta indeholder usage
    msg_delta = next(e for e in events if e[0] == "message_delta")
    assert msg_delta[1]["usage"]["input_tokens"] == 100
    assert msg_delta[1]["usage"]["output_tokens"] == 5


@pytest.mark.asyncio
async def test_surface_correction_resolves_identity_to_earlier_wire_block(monkeypatch):
    from core.services import flade_render_ack_state as ack
    from core.services.flade_surface_provenance import provenance

    monkeypatch.setattr(ack, 'enabled', lambda: True)
    marker = '*(en flade kunne ikke vises — dataene passede ikke sammen)*'
    source = 'Prosa før.\n' + marker + '\nProsa efter.'
    start = source.index(marker)
    surface_id = 'targeted-degraded-surface'
    assert provenance.remember('producer-run', surface_id, marker)

    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse('delta', {
            'type':'delta', 'run_id':'producer-run', 'delta':source,
            'flade_degradation':[{'surface_id':surface_id, 'revision':1,
                                  'start':start, 'end':start + len(marker)}],
        })
        yield _legacy_sse('working_step', {
            'type':'working_step', 'run_id':'producer-run', 'action':'bash',
            'status':'running', 'tool_id':'tool-1',
        })
        yield _legacy_sse('scan_correction', {
            'type':'scan_correction', 'run_id':'producer-run', 'surface_id':surface_id,
            'revision':1, 'previous':marker, 'corrected':'```jarvis-ui\n{"type":"stats","title":"T","items":[]}\n```',
            'reason':'server_validation',
        })
        yield _legacy_sse('delta', {'type':'delta', 'run_id':'producer-run',
                                    'delta':'Senere tekst.'})
        yield _legacy_sse('done', {'type':'done', 'run_id':'producer-run', 'status':'completed'})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id='wire-run', session_id='s', ping_interval_s=999)))
    corrections = [data['payload'] for kind, data in events
                   if kind == 'system_event' and data.get('kind') == 'scan_correction']
    foerste = next(data['content_block'] for kind, data in events
                   if kind == 'content_block_start' and data['index'] == 0)
    assert foerste['blok_id'].startswith('blk_')
    assert corrections == [{
        'run_id':'wire-run', 'surface_id':surface_id, 'revision':1,
        'block_id':foerste['blok_id'], 'block_index':0, 'start':start, 'end':start + len(marker),
        'previous':marker,
        'corrected':'```jarvis-ui\n{"type":"stats","title":"T","items":[]}\n```',
        'reason':'server_validation',
    }]


@pytest.mark.asyncio
async def test_working_step_wrapped_as_system_event():
    """working_step → system_event(kind=working_step, payload=...)."""
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("delta", {"type": "delta", "run_id": "v1", "delta": "starter"})
        yield _legacy_sse("working_step", {
            "type": "working_step", "run_id": "v1", "action": "bash_session_run",
            "step": 1, "status": "running",
        })
        yield _legacy_sse("done", {"type": "done", "run_id": "v1", "status": "completed"})

    output = await _collect(translate_to_v2(
        legacy(), session_id="s", ping_interval_s=999.0,
    ))
    events = _parse_v2_events(output)
    sys_events = [
        e for e in events
        if e[0] == "system_event" and e[1].get("kind") == "working_step"
    ]
    assert len(sys_events) == 1
    assert sys_events[0][1]["kind"] == "working_step"
    assert sys_events[0][1]["payload"]["action"] == "bash_session_run"


@pytest.mark.asyncio
async def test_tool_output_delta_is_an_explicit_system_event():
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("tool_output_delta", {
            "run_id": "v1", "tool_use_id": "call-1", "stream": "stdout",
            "seq": 1, "chunk": "nu\n", "truncated": False,
        })
        yield _legacy_sse("done", {"run_id": "v1", "status": "completed"})

    events = _parse_v2_events(await _collect(translate_to_v2(legacy(), session_id="s")))
    matching = [payload for name, payload in events
                if name == "system_event" and payload.get("kind") == "tool_output_delta"]
    assert matching[0]["payload"]["chunk"] == "nu\n"


@pytest.mark.asyncio
@pytest.mark.parametrize('name,payload', [
    ('tool_output_delta', {'chunk': 'SECRET_V2_OUTPUT'}),
    ('tool_call', {'name': 'bash', 'arguments': {'command': 'SECRET_V2_OUTPUT'}}),
    ('unknown_event', {'value': 'SECRET_V2_OUTPUT'}),
    ('capability', {'type': 'tool_result', 'result_text': 'SECRET_V2_OUTPUT', 'capability_id': 'id'}),
    ('capability', {'type': 'tool_denied', 'message': 'SECRET_V2_OUTPUT', 'capability_id': 'id'}),
    ('working_step', {'er_vaerktoej': True, 'status': 'running', 'tool_id': 'id', 'arguments': {'x': 'SECRET_V2_OUTPUT'}}),
    ('working_step', {'action': 'thinking', 'detail': 'SECRET_V2_OUTPUT'}),
])
async def test_projection_pilot_blocks_unclassified_v2_events(monkeypatch, name, payload):
    from core.services import tool_client_projection
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    async def legacy():
        yield _legacy_sse(name, payload)
        yield _legacy_sse('done', {'run_id': 'v1', 'status': 'completed'})
    output = await _collect(translate_to_v2(legacy(), session_id='s', ping_interval_s=999))
    assert 'SECRET_V2_OUTPUT' not in repr(output)


@pytest.mark.asyncio
async def test_projection_pilot_off_keeps_legacy_v2_tool_output(monkeypatch):
    from core.services import tool_client_projection
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: False)
    async def legacy():
        yield _legacy_sse('tool_output_delta', {'chunk': 'LEGACY_OUTPUT'})
        yield _legacy_sse('done', {'status': 'completed'})
    output = await _collect(translate_to_v2(legacy(), session_id='s', ping_interval_s=999))
    assert 'LEGACY_OUTPUT' in repr(output)


@pytest.mark.asyncio
async def test_legacy_heartbeat_dropped():
    """Legacy heartbeat events skal IKKE komme ud — v2 har sin egen ping."""
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("delta", {"type": "delta", "run_id": "v1", "delta": "a"})
        yield _legacy_sse("heartbeat", {
            "type": "heartbeat", "run_id": "v1",
            "phase": "agentic_tools", "elapsed_s": 30, "beat": 2,
        })
        yield _legacy_sse("done", {"type": "done", "run_id": "v1", "status": "completed"})

    output = await _collect(translate_to_v2(
        legacy(), session_id="s", ping_interval_s=999.0,
    ))
    events = _parse_v2_events(output)
    assert not any(e[0] == "ping" for e in events), "ping skal ikke komme i denne test (interval=999)"
    assert not any(
        e[0] == "system_event" and e[1]["kind"] == "heartbeat"
        for e in events
    ), "legacy heartbeat skal ikke wrappes som system_event"


@pytest.mark.asyncio
async def test_capability_event_passes_through():
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("delta", {"type": "delta", "run_id": "v1", "delta": "x"})
        yield _legacy_sse("capability", {
            "type": "tool_approved", "tool": "operator_bash", "auto": True,
        })
        yield _legacy_sse("done", {"type": "done", "run_id": "v1", "status": "completed"})

    output = await _collect(translate_to_v2(
        legacy(), session_id="s", ping_interval_s=999.0,
    ))
    events = _parse_v2_events(output)
    cap_events = [
        e for e in events if e[0] == "system_event" and e[1]["kind"] == "capability"
    ]
    assert len(cap_events) == 1
    assert cap_events[0][1]["payload"]["tool"] == "operator_bash"


@pytest.mark.asyncio
async def test_ping_emitted_on_interval():
    """Når ping_interval_s er lav (eg. 0.05), skal vi se ping events."""
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("delta", {"type": "delta", "run_id": "v1", "delta": "a"})
        await asyncio.sleep(0.2)  # give ping-loop tid til at fire 2-3 gange
        yield _legacy_sse("done", {"type": "done", "run_id": "v1", "status": "completed"})

    output = await _collect(translate_to_v2(
        legacy(), session_id="s", ping_interval_s=0.05,
    ))
    events = _parse_v2_events(output)
    pings = [e for e in events if e[0] == "ping"]
    assert len(pings) >= 1, f"Forventede mindst 1 ping, så {len(pings)}"


# ---------------------------------------------------------------------------
# ToolEchoFilter — backstop mod model-ekko af rå tool-output ([read_file]: …)
# ---------------------------------------------------------------------------
class TestToolEchoFilter:
    """Streaming-filter: dropper hele linjer der starter med [kendt_tool]:,
    beholder al anden tekst token-for-token. Bygger echo-mønstret fra de
    faktisk registrerede tool-navne."""

    def _filter(self, names=None):
        from core.services.visible_runs_sse_v2 import ToolEchoFilter
        return ToolEchoFilter(tool_names=names or ["read_file", "search", "bash"])

    def _run(self, chunks, names=None):
        f = self._filter(names)
        out = "".join(f.feed(c) for c in chunks)
        out += f.flush()
        return out

    def test_plain_text_passthrough(self):
        assert self._run(["Hej Bjørn, alt er grønt."]) == "Hej Bjørn, alt er grønt."

    def test_token_by_token_low_latency(self):
        # Almindelig tekst må ikke bufres til newline — den skal flyde ud.
        f = self._filter()
        emitted = [f.feed(c) for c in ["H", "e", "j"]]
        assert "".join(emitted) + f.flush() == "Hej"
        assert emitted[0] == "H"  # første token kom straks ud (ingen hold)

    def test_drops_echo_line(self):
        chunks = ["Jeg læste filen.\n", "[read_file]: kæmpe indhold her\n", "Færdig.\n"]
        assert self._run(chunks) == "Jeg læste filen.\nFærdig.\n"

    def test_echo_line_split_across_chunks(self):
        chunks = ["[read_", "file]: ", "noget rod\n", "rest"]
        assert self._run(chunks) == "rest"

    def test_echo_at_end_without_newline(self):
        assert self._run(["[read_file]: ", "dump uden newline"]) == ""

    def test_markdown_link_not_dropped(self):
        # [docs](url) er IKKE en tool-echo — skal bevares.
        assert self._run(["Se [docs](url) her\n"]) == "Se [docs](url) her\n"

    def test_unknown_bracket_tag_not_dropped(self):
        # [note]: er ikke et kendt tool-navn → bevares.
        assert self._run(["[note]: vigtig pointe\n"]) == "[note]: vigtig pointe\n"

    def test_bracket_at_line_start_then_normal(self):
        # En linje der starter med [ men diverger fra echo-mønstret.
        assert self._run(["[vigtigt] husk dette\n"]) == "[vigtigt] husk dette\n"

    def test_multiple_echo_lines(self):
        chunks = ["[read_file]: a\n", "[search]: b\n", "Svar: 42\n"]
        assert self._run(chunks) == "Svar: 42\n"

    def test_echo_with_leading_whitespace(self):
        assert self._run(["  [bash]: rm -rf\n", "ok\n"]) == "ok\n"


# ---------------------------------------------------------------------------
# Phase 2 — capability → tool_use content blocks + echo-filter integration
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_tool_result_becomes_tool_use_block():
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("delta", {"type": "delta", "run_id": "v1", "delta": "Læser fil."})
        yield _legacy_sse("capability", {"type": "tool_result", "tool": "read_file", "status": "ok"})
        yield _legacy_sse("done", {"type": "done", "run_id": "v1", "status": "completed"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), session_id="s", ping_interval_s=999.0,
    )))
    starts = [e for e in events if e[0] == "content_block_start"]
    tool_starts = [e for e in starts if e[1]["content_block"]["type"] == "tool_use"]
    assert len(tool_starts) == 1
    assert tool_starts[0][1]["content_block"]["name"] == "read_file"
    # status formidles via system_event tool_result
    tr = [e for e in events if e[0] == "system_event" and e[1]["kind"] == "tool_result"]
    assert tr and tr[0][1]["payload"]["status"] == "ok"


@pytest.mark.asyncio
async def test_capability_exec_becomes_tool_use_with_input():
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("delta", {"type": "delta", "run_id": "v1", "delta": "x"})
        yield _legacy_sse("capability", {
            "type": "capability", "run_id": "v1",
            "capability_id": "cap_42", "capability_name": "read_file",
            "target_path": "docs/x.md", "command_text": None, "status": "executed",
        })
        yield _legacy_sse("done", {"type": "done", "run_id": "v1", "status": "completed"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), session_id="s", ping_interval_s=999.0,
    )))
    tool_starts = [
        e for e in events
        if e[0] == "content_block_start" and e[1]["content_block"]["type"] == "tool_use"
    ]
    assert len(tool_starts) == 1
    assert tool_starts[0][1]["content_block"]["id"] == "cap_42"
    # input leveres via input_json_delta
    input_deltas = [
        e for e in events
        if e[0] == "content_block_delta" and e[1]["delta"].get("type") == "input_json_delta"
    ]
    assert input_deltas
    assert "docs/x.md" in input_deltas[0][1]["delta"]["partial_json"]


@pytest.mark.asyncio
async def test_text_block_reopens_after_tool():
    """Tekst før og efter et tool-kald skal lande i SEPARATE text-blocks
    med stigende index, så klienten kan rekonstruere interleaving."""
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("delta", {"type": "delta", "run_id": "v1", "delta": "før"})
        yield _legacy_sse("capability", {"type": "tool_result", "tool": "search", "status": "ok"})
        yield _legacy_sse("delta", {"type": "delta", "run_id": "v1", "delta": "efter"})
        yield _legacy_sse("done", {"type": "done", "run_id": "v1", "status": "completed"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), session_id="s", ping_interval_s=999.0,
    )))
    text_starts = [
        e for e in events
        if e[0] == "content_block_start" and e[1]["content_block"]["type"] == "text"
    ]
    assert len(text_starts) == 2
    assert text_starts[0][1]["index"] != text_starts[1][1]["index"]
    assert "phase" not in text_starts[0][1]["content_block"]
    # Livscyklus-kontrakten: uden runtime's leveringsloefte er teksten efter
    # kaldet stadig arbejde. Transporten maa ikke goere den til svar selv.
    assert "phase" not in text_starts[1][1]["content_block"]
    phase_updates = [
        data["payload"] for kind, data in events
        if kind == "system_event" and data.get("kind") == "text_phase_update"
    ]
    # BEGGE blokke afgoeres som arbejde — ogsaa den efter kaldet. Blok 0
    # afgoeres ved kaldet, blok 1 ved `done`; ingen af dem bliver svar.
    assert [p["phase"] for p in phase_updates] == ["commentary", "commentary"]
    assert [p["index"] for p in phase_updates] == [
        text_starts[0][1]["index"], text_starts[1][1]["index"],
    ]


@pytest.mark.asyncio
async def test_direct_text_is_live_and_done_never_invents_delivery():
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("delta", {"run_id": "v1", "delta": "Direkte svar"})
        yield _legacy_sse("done", {"run_id": "v1", "status": "completed"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id="v1", session_id="s", ping_interval_s=999.0,
    )))
    start_at = next(i for i, (kind, data) in enumerate(events)
                    if kind == "content_block_start" and data["content_block"]["type"] == "text")
    assert "phase" not in events[start_at][1]["content_block"]
    # Uden et leveringsloefte maa `done` IKKE opfinde graensen. Teksten er
    # leveret live i sin blok; klienten faar message_stop som terminalsignal.
    assert not any(kind == "system_event" and data.get("kind") == "final_answer_start"
                   for kind, data in events)
    tekst = "".join(d["delta"]["text"] for kind, d in events
                    if kind == "content_block_delta" and d["delta"].get("type") == "text_delta")
    assert tekst == "Direkte svar"


@pytest.mark.asyncio
async def test_final_answer_boundary_precedes_answer_text_without_folding_intermediate_summary():
    """Mellemsyntesen leveres live som arbejde; svaret i sin EGEN blok efter
    graensen — og graensen ejes af runtime's loefte, ikke af tekstlaengden.

    Kontrakten (`visible_content_phases`) bufferer ingen prosa og har ingen
    foreloebig visning at erstatte: mellemsyntesen er allerede leveret i sin
    blok da graensen kommer. Den maa derfor ikke flyttes ind i folden, og
    svaret maa ikke arve dens blok.
    """
    svar = "Det endelige svar med målinger, tabeller og konklusioner."
    assert len(svar) > 40, "svaret skal vaere over pacing-minimum for at kunne rulles"

    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("working_step", _annoncering())
        yield _legacy_sse("capability", {"type": "tool_result", "tool": "bash", "capability_id": "call-1", "status": "ok"})
        yield _legacy_sse("delta", {"run_id": "v1", "delta": "Mellemresultat."})
        yield _legacy_sse("working_step", {"run_id": "v1", "action": "thinking", "detail": "Tænker videre · runde 2"})
        yield _d_terminal(svar)
        yield _legacy_sse("done", {"run_id": "v1", "status": "completed"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id="v1", session_id="s", ping_interval_s=999.0,
    )))
    boundaries = [i for i, (kind, data) in enumerate(events)
                  if kind == "system_event" and data.get("kind") == "final_answer_start"]
    assert len(boundaries) == 1, "praecis ét fold-signal"
    boundary_at = boundaries[0]

    tekst = [(i, data["delta"]["text"], data["index"]) for i, (kind, data) in enumerate(events)
             if kind == "content_block_delta" and data["delta"].get("type") == "text_delta"]
    foer = "".join(t for i, t, _ in tekst if i < boundary_at)
    efter = [(i, t, ix) for i, t, ix in tekst if i > boundary_at]

    assert foer == "Mellemresultat.", "mellemsyntesen skal vaere leveret FOER graensen"
    assert "".join(t for _, t, _ in efter) == svar
    assert len(efter) > 1, "svaret skal rulles i bidder, ikke vaelte ind"

    mellem_blokke = {ix for i, _, ix in tekst if i < boundary_at}
    svar_blokke = {ix for _, _, ix in efter}
    assert mellem_blokke and svar_blokke
    assert not (mellem_blokke & svar_blokke), (
        "svaret arvede mellemsyntesens blok — saa ligger det i folden"
    )
    assert efter[0][0] < next(i for i, (kind, _) in enumerate(events) if kind == "message_stop")


@pytest.mark.asyncio
async def test_mellemsyntesen_deles_i_bidder_ikke_et_hug():
    """Bjørn 3/10-2026: «det første du skriver før første runde streamer
    korrekt og efter første runde dumper det ind».

    Pacing er hastighed, ikke klassificering: en lang bid rulles i mindre dele
    saa den ikke lander som et dump. Syntesen SKAL vaere laengere end
    `_PACING_MIN_CHARS` (40), ellers kan den pr. konstruktion ikke deles, og
    testen maaler ingenting.
    """
    syntese = "Mellemresultat " * 4  # 56 tegn → over pacing-minimum
    assert len(syntese) > 40, "testen kræver en syntese der KAN deles"

    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("working_step", _annoncering())
        yield _legacy_sse("capability", {"type": "tool_result", "tool": "bash",
                                         "capability_id": "call-1", "status": "ok"})
        yield _legacy_sse("delta", {"run_id": "v1", "delta": syntese})
        yield _legacy_sse("working_step", {"run_id": "v1", "action": "thinking",
                                           "detail": "Tænker videre · runde 2"})
        yield _d_terminal("Det endelige svar.")
        yield _legacy_sse("done", {"run_id": "v1", "status": "completed"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id="v1", session_id="s", ping_interval_s=999.0,
    )))
    boundary_at = next(i for i, (kind, data) in enumerate(events)
                       if kind == "system_event" and data.get("kind") == "final_answer_start")
    mellem = [data["delta"]["text"] for i, (kind, data) in enumerate(events)
              if kind == "content_block_delta" and data["delta"].get("type") == "text_delta"
              and i < boundary_at]

    assert len(mellem) > 1, "mellemsyntesen kom som ÉT hug — opdelingen virker ikke"
    assert "".join(mellem) == syntese, "bidderne udgør tilsammen ikke syntesen"
    assert max(len(b) for b in mellem) < len(syntese), "et enkelt bid bar hele teksten"


@pytest.mark.asyncio
async def test_intet_fold_signal_uden_runtime_loefte():
    """Fold-graensen maa ikke opfindes af tekstlaengde — kun af et loefte.

    Bjørn 27/11-2026, fjerde klage: «foldet sker stadig ikk før slut beskeden».
    Den gamle tærskel paa 350 tegn promoverede tekst midt i turen, saa hovedet
    foldede mens der stadig var runder tilbage — Defekt A i livscyklus-opgaven.
    Tærsklen er fjernet, og denne test beviser BEGGE sider af kontrakten:
    uden loefte kommer intet signal uanset laengde, og med loefte kommer det
    praecis én gang.
    """
    del_a = "A" * 700   # langt over den gamle tærskel (350)
    del_b = "B" * 120

    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("working_step", _annoncering())
        yield _legacy_sse("capability", {"type": "tool_result", "tool": "bash",
                                         "capability_id": "call-1", "status": "ok"})
        yield _legacy_sse("delta", {"run_id": "v1", "delta": del_a})
        yield _legacy_sse("delta", {"run_id": "v1", "delta": del_b})
        yield _legacy_sse("done", {"run_id": "v1", "status": "completed"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id="v1", session_id="s", ping_interval_s=999.0,
    )))
    signaler = [i for i, (kind, data) in enumerate(events)
                if kind == "system_event" and data.get("kind") == "final_answer_start"]
    assert signaler == [], (
        "transporten opfandt en fold-graense uden runtime's loefte — "
        "tekstlaengden maa ikke afgoere det"
    )
    # Teksten maa ikke gaa tabt: den er leveret live i sin blok.
    tekst = "".join(d["delta"]["text"] for kind, d in events
                    if kind == "content_block_delta" and d["delta"].get("type") == "text_delta")
    assert tekst == del_a + del_b

    # Med loeftet paa samme tekst kommer signalet — praecis én gang.
    async def legacy_med_loefte() -> AsyncIterator[str]:
        yield _legacy_sse("working_step", _annoncering())
        yield _legacy_sse("capability", {"type": "tool_result", "tool": "bash",
                                         "capability_id": "call-1", "status": "ok"})
        yield _d_terminal(del_a)
        yield _legacy_sse("delta", {"run_id": "v1", "delta": del_b})
        yield _legacy_sse("done", {"run_id": "v1", "status": "completed"})

    events2 = _parse_v2_events(await _collect(translate_to_v2(
        legacy_med_loefte(), run_id="v1", session_id="s", ping_interval_s=999.0,
    )))
    signaler2 = [i for i, (kind, data) in enumerate(events2)
                 if kind == "system_event" and data.get("kind") == "final_answer_start"]
    assert len(signaler2) == 1, "loeftet skal give praecis ét fold-signal"
    sidste_tekst_at = max(i for i, (kind, data) in enumerate(events2)
                          if kind == "content_block_delta"
                          and data["delta"].get("type") == "text_delta")
    assert signaler2[0] < sidste_tekst_at, "signalet skal ligge FOER den sidste tekst"


@pytest.mark.asyncio
async def test_vaerktoejskald_efter_svaret_goer_ny_tekst_til_hale():
    """Et nyt vaerktoejskald beviser at teksten FOER det var en mellemsyntese.

    Skaerer modellen tilbage og kalder et værktøj efter svaret, er teksten
    EFTER kaldet hale — ikke en fortsaettelse af svaret. `svar_stroemmer`
    nulstilles derfor i `_emit_tool_use_start`, saa den nye tekst bliver
    `commentary`. Fold-signalet bliver staaende: klienten har allerede foldet,
    og det maa ikke fortrydes midt i turen.
    """
    svar = "A" * 700
    hale = "Hale efter vaerktoejet."

    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("working_step", _annoncering())
        yield _legacy_sse("capability", {"type": "tool_result", "tool": "bash",
                                         "capability_id": "call-1", "status": "ok"})
        yield _d_terminal(svar)
        yield _legacy_sse("working_step", _annoncering("call-2"))
        yield _legacy_sse("capability", {"type": "tool_result", "tool": "bash",
                                         "capability_id": "call-2", "status": "ok"})
        yield _legacy_sse("delta", {"run_id": "v1", "delta": hale})
        yield _legacy_sse("done", {"run_id": "v1", "status": "completed"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id="v1", session_id="s", ping_interval_s=999.0,
    )))
    assert sum(
        kind == "system_event" and data.get("kind") == "final_answer_start"
        for kind, data in events
    ) == 1, "signalet maa ikke sendes igen efter et nyt vaerktoejskald"

    text_phases = [
        data["content_block"].get("phase")
        for kind, data in events
        if kind == "content_block_start" and data["content_block"]["type"] == "text"
    ]
    for kind, data in events:
        if kind == "system_event" and data.get("kind") == "text_phase_update":
            text_phases.append(data["payload"]["phase"])
    assert text_phases.count("final_answer") == 1, text_phases
    assert "commentary" in text_phases, (
        "halen efter det nye vaerktoejskald blev svar — `svar_stroemmer` "
        "blev ikke nulstillet"
    )
    # Halen skal staa i en blok EFTER svarets blok.
    svar_blokke = {data["index"] for kind, data in events
                   if kind == "content_block_start"
                   and data["content_block"]["type"] == "text"
                   and data["content_block"].get("phase") == "final_answer"}
    hale_blokke = {data["index"] for kind, data in events
                   if kind == "content_block_delta" and data["delta"].get("type") == "text_delta"}
    assert hale in "".join(d["delta"]["text"] for kind, d in events
                           if kind == "content_block_delta"
                           and d["delta"].get("type") == "text_delta")
    assert svar_blokke


@pytest.mark.asyncio
async def test_interrupted_run_never_marks_buffered_text_as_final_answer():
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("working_step", _annoncering())
        yield _legacy_sse("delta", {"run_id": "v1", "delta": "Uafsluttet syntese"})
        yield _legacy_sse("done", {"run_id": "v1", "status": "interrupted"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id="v1", session_id="s", ping_interval_s=999.0,
    )))
    # En afbrudt tur er ikke en leverance: ingen graense maa opfindes.
    assert not any(kind == "system_event" and data.get("kind") == "final_answer_start"
                   for kind, data in events)
    # Teksten maa heller ikke forsvinde — den leveres i sin blok uden at
    # blive kaldt et svar.
    assert not any(kind == "system_event" and data.get("kind") == "provisional_text_delta"
                   for kind, data in events)
    bidder = [data["delta"]["text"] for kind, data in events
              if kind == "content_block_delta" and data["delta"].get("type") == "text_delta"]
    assert "".join(bidder) == "Uafsluttet syntese", "teksten gik tabt"
    # 18 tegn er under `_PACING_MIN_CHARS` (40): kort tekst er token-stroem og
    # skal gaa uaendret videre. Pacingen maa ikke dele den op.
    assert bidder == ["Uafsluttet syntese"]


@pytest.mark.asyncio
async def test_echo_line_filtered_from_text_stream():
    """En delta hvor modellen ekkoer [read_file]: ... skal ikke nå klienten
    som text_delta."""
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("delta", {"type": "delta", "run_id": "v1", "delta": "Resultat:\n[read_file]: kæmpe dump\nFærdig.\n"})
        yield _legacy_sse("done", {"type": "done", "run_id": "v1", "status": "completed"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), session_id="s", ping_interval_s=999.0,
    )))
    text = "".join(
        e[1]["delta"]["text"] for e in events
        if e[0] == "content_block_delta" and e[1]["delta"].get("type") == "text_delta"
    )
    assert "[read_file]:" not in text
    assert "Resultat:" in text
    assert "Færdig." in text


@pytest.mark.asyncio
async def test_reasoning_delta_becomes_thinking_block_before_text():
    """Live reasoning_delta → en thinking-block FØR svar-teksten (foldbart felt)."""
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("reasoning_delta", {"type": "reasoning_delta", "run_id": "r", "delta": "Lad mig tænke… "})
        yield _legacy_sse("reasoning_delta", {"type": "reasoning_delta", "run_id": "r", "delta": "tjek X."})
        yield _legacy_sse("delta", {"type": "delta", "run_id": "r", "delta": "Svaret."})
        yield _legacy_sse("done", {"type": "done", "run_id": "r", "status": "completed", "input_tokens": 1, "output_tokens": 1})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id="r", model="m", provider="p", lane="l", session_id="s", ping_interval_s=999.0,
    )))

    # Thinking-block åbnes først, med thinking_delta, og lukkes før text-blocken.
    starts = [e for e in events if e[0] == "content_block_start"]
    assert starts[0][1]["content_block"]["type"] == "thinking"
    assert starts[1][1]["content_block"]["type"] == "text"
    think_deltas = [e for e in events if e[0] == "content_block_delta" and e[1]["delta"]["type"] == "thinking_delta"]
    assert "".join(d[1]["delta"]["thinking"] for d in think_deltas) == "Lad mig tænke… tjek X."
    text_deltas = [e for e in events if e[0] == "content_block_delta" and e[1]["delta"]["type"] == "text_delta"]
    assert "".join(d[1]["delta"]["text"] for d in text_deltas) == "Svaret."


@pytest.mark.asyncio
async def test_terminal_guarantee_stream_ends_without_done():
    """Bjørn 2026-06-13 'random hangs': hvis legacy-strømmen slutter UDEN et
    'done'-event (error/exception/unormal slut), skal translatoren ALLIGEVEL
    emitte message_stop — ellers hænger klientens status på 'working' for evigt."""
    async def legacy():
        yield _legacy_sse("delta", {"type": "delta", "run_id": "v1", "delta": "Halvt svar"})
        # INGEN done — strømmen slutter bare (som ved en backend-fejl).

    from core.services import auto_continuation as ac
    ac.glem_session_udfald("sess")
    output = await _collect(translate_to_v2(
        legacy(), run_id="v1", model="m", provider="p", lane="l",
        session_id="sess", ping_interval_s=999.0,
    ))
    names = [e[0] for e in _parse_v2_events(output)]
    assert "message_start" in names
    assert "message_stop" in names, "message_stop SKAL emitteres selv uden 'done'"
    deltas = [payload for name, payload in _parse_v2_events(output) if name == "message_delta"]
    assert deltas[-1]["delta"]["stop_reason"] == "recovering"
    recoveries = [payload for name, payload in _parse_v2_events(output)
                  if name == "system_event" and payload.get("kind") == "run_recovery"]
    assert recoveries and recoveries[-1]["payload"]["reason"] == "legacy_stream_ended_without_done"
    assert ac.hent_udfald("v1", "sess") == "interrupted:legacy_stream_ended_without_done"
    # message_stop er sidste meningsfulde event (turen lukkes rent)
    assert names[-1] == "message_stop"


@pytest.mark.asyncio
async def test_hard_idle_ceiling_records_recoverable_outcome(monkeypatch):
    from core.services import auto_continuation as ac
    from core.services import run_event_log as rel
    import core.services.visible_runs_sse_v2 as sse

    monkeypatch.setattr(sse, "_IDLE_TICK_S", 0.01)
    monkeypatch.setattr(sse, "_MAX_IDLE_TICKS", 2)
    rel.create("v-idle", "s-idle")
    ac.glem_session_udfald("s-idle")

    async def legacy():
        await asyncio.sleep(1.0)
        if False:
            yield ""

    try:
        await _collect(translate_to_v2(
            legacy(), run_id="v-idle", session_id="s-idle", ping_interval_s=999.0,
        ))
        assert ac.hent_udfald(
            "v-idle", "s-idle",
        ) == "interrupted:relay_source_idle_timeout"
    finally:
        rel.mark_done("v-idle")


@pytest.mark.asyncio
async def test_terminal_guarantee_legacy_error_event():
    """Et legacy 'error'-event (wrappes som system_event, som klienten ignorerer)
    må ikke efterlade turen uden afslutning — message_stop emitteres i finally."""
    async def legacy():
        yield _legacy_sse("delta", {"type": "delta", "run_id": "v1", "delta": "Starter"})
        yield _legacy_sse("error", {"type": "error", "run_id": "v1", "message": "boom"})

    output = await _collect(translate_to_v2(
        legacy(), run_id="v1", model="m", provider="p", lane="l",
        session_id="sess", ping_interval_s=999.0,
    ))
    names = [e[0] for e in _parse_v2_events(output)]
    assert "message_stop" in names, "error-afsluttet run skal stadig få message_stop"


@pytest.mark.asyncio
async def test_no_message_stop_when_nothing_started():
    """Hvis intet message_start blev sendt (tom strøm), emitteres heller ikke et
    forældreløst message_stop (ville være malformet uden message_start)."""
    async def legacy():
        if False:
            yield ""  # tom async generator

    output = await _collect(translate_to_v2(
        legacy(), run_id="v1", model="m", provider="p", lane="l",
        session_id="sess", ping_interval_s=999.0,
    ))
    names = [e[0] for e in _parse_v2_events(output)]
    assert "message_stop" not in names


@pytest.mark.asyncio
async def test_terminal_guarantee_on_blocked_legacy_stream(monkeypatch):
    """D2-leak hang-fix (16. jun): hvis legacy-strømmen BLOKERER uden at sende
    'done' (presentation-invariant-leak afslutter runnet server-side men kilde-
    generatoren hænger), OG runnet ikke længere er aktivt → translatoren skal
    ALLIGEVEL udsende message_stop i stedet for at hænge desk i 'working'."""
    import core.services.visible_runs_sse_v2 as sse2
    monkeypatch.setattr(sse2, "_IDLE_TICK_S", 0.05, raising=False)
    monkeypatch.setattr(sse2, "_run_still_active", lambda rid: False, raising=False)

    async def legacy() -> AsyncIterator[str]:
        # tool-event → message_start sendes (message_started=True)
        yield _legacy_sse("capability", {
            "type": "tool_result", "run_id": "visible-x", "tool": "operator_bash",
            "status": "ok", "tool_use_id": "t1", "result_text": "ok",
        })
        await asyncio.Event().wait()  # blokér for evigt — INTET 'done'

    output = await asyncio.wait_for(_collect(translate_to_v2(
        legacy(), run_id="visible-x", model="m", provider="p", lane="l",
    )), timeout=5)
    kinds = [e[0] for e in _parse_v2_events(output)]
    assert "message_stop" in kinds, f"ingen message_stop — desk ville hænge: {kinds}"


@pytest.mark.asyncio
async def test_live_run_survives_idle_gap_longer_than_tick(monkeypatch):
    """IDLE-CANCEL-ROD (Bjørn 4. jul): FØR cancellerede wait_for() den awaitede
    __anext__ ved hver _IDLE_TICK_S tavshed → CancelledError ind i den LEVENDE
    run-generator midt i et langt tool-/model-kald → svaret gik tabt. Nu: en
    tavs-men-LEVENDE generator (run stadig aktivt) må IKKE afbrydes — dens
    post-gap-content + done SKAL nå igennem. Reproducerer det ægte cutoff:
    et tavst vindue > tick MENS runnet kører."""
    import core.services.visible_runs_sse_v2 as sse2
    # Kort tick, men run RAPPORTERES stadig aktivt → må aldrig afbrydes af idle.
    monkeypatch.setattr(sse2, "_IDLE_TICK_S", 0.05, raising=False)
    monkeypatch.setattr(sse2, "_run_still_active", lambda rid: True, raising=False)

    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("delta", {"type": "delta", "run_id": "visible-live", "delta": "Før "})
        # Tavst vindue LÆNGERE end flere ticks (simulerer langt tool-/model-kald)
        await asyncio.sleep(0.25)  # 5× _IDLE_TICK_S
        yield _legacy_sse("delta", {"type": "delta", "run_id": "visible-live", "delta": "efter"})
        yield _legacy_sse("done", {
            "type": "done", "run_id": "visible-live", "status": "completed",
            "input_tokens": 10, "output_tokens": 2,
        })

    output = await asyncio.wait_for(_collect(translate_to_v2(
        legacy(), run_id="visible-live", model="m", provider="p", lane="l",
        session_id="sess", ping_interval_s=999.0,
    )), timeout=5)
    events = _parse_v2_events(output)
    # Den POST-gap tekst SKAL være der (blev tabt før fixet), og et rent stop.
    text = "".join(
        str(p.get("delta", {}).get("text", ""))
        for k, p in events if k == "content_block_delta"
    )
    kinds = [e[0] for e in events]
    assert "efter" in text, f"post-gap content tabt (cancelleret levende run): {text!r}"
    assert "message_stop" in kinds, f"intet rent stop: {kinds}"


@pytest.mark.asyncio
async def test_underlying_generator_aclosed_after_done():
    """KRITISK regression (2026-06-21): translate_to_v2 BRYDER ud ved 'done' uden
    at udtømme legacy_iter. Uden eksplicit aclose kører _stream_visible_run's finally
    (der spawner _post_process: fact_gate/diagnosis/claim/memory) ALDRIG for follow-runs.
    Verificér at translator'en lukker den underliggende generator → dens finally kører."""
    finally_ran = {"v": False}

    async def _legacy():
        try:
            yield _legacy_sse("delta", {"type": "delta", "run_id": "v1", "delta": "hej"})
            yield _legacy_sse("done", {"type": "done", "run_id": "v1", "status": "completed"})
            # frames EFTER done (som _post_process-regionens scan_correction) — translate
            # breaker ved done og når aldrig hertil; generatoren efterlades suspenderet.
            yield _legacy_sse("scan_correction", {"type": "scan_correction", "run_id": "v1"})
        finally:
            finally_ran["v"] = True

    await _collect(translate_to_v2(_legacy(), run_id="v1"))
    assert finally_ran["v"] is True, "legacy-generatorens finally kørte ikke — _post_process ville dø"


@pytest.mark.asyncio
async def test_stream_error_observed_and_still_terminates(monkeypatch):
    """Stream-cluster (2026-06-23): en ÆGTE fejl i translations-loopet skal
    OBSERVERES i Centralen (synlig) OG stadig afslutte rent med message_stop
    (finally-garanti). Før forsvandt fejlen tavst."""
    import core.services.stream_sentinel as ss
    events: list[dict] = []
    monkeypatch.setattr(ss, "note_event",
                        lambda rid, kind, sid="", **d: events.append({"rid": rid, "kind": kind, **d}))

    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("delta", {"type": "delta", "run_id": "ve", "delta": "hej"})
        raise RuntimeError("provider blæste op midt i stream")

    output = await _collect(translate_to_v2(
        legacy(), run_id="ve", model="m", provider="p", lane="l",
    ))
    kinds = [e[0] for e in _parse_v2_events(output)]
    assert "message_stop" in kinds, f"fejl-stream afsluttede ikke rent: {kinds}"
    errs = [e for e in events if e["kind"] == "error"]
    assert errs and "RuntimeError" in errs[0].get("error", ""), f"fejl ikke observeret: {events}"


def test_run_still_active_uses_open_state_not_freshness_or_flaky_slot():
    """ROD-FIX (Bjørn 4. aug): _run_still_active må IKKE kun stole på den globale
    active-visible-run-slot — den vedligeholdes upålideligt for detached runs, så den
    returnerede False for LEVENDE runs → idle-timeouten (20s) brød runs midt i tool-exec
    (CancelledError/vis_len=0) i ALLE sessioner på tværs af klienter. Autoritet =
    run_event_log.is_live."""
    from core.services import run_event_log as rel
    from core.services.visible_runs_sse_v2 import _run_still_active
    from core.services.visible_runs import _set_active_visible_run

    # Slot peger bevidst på et ANDET run (simulér detached-slot-upålidelighed).
    _set_active_visible_run({"active": True, "run_id": "some-other-run"})
    # Opret et AABENT run i run_event_log (den pålidelige autoritet). claim_or_create
    # opretter entry'en; append alene gør IKKE (den returnerer hvis st is None).
    rid, _created = rel.claim_or_create("test-session-rodfix")
    try:
        rel._RUNS[rid]["last_append_at"] = time.monotonic() - 999
        rel._RUNS[rid]["created_at"] = time.monotonic() - 999
        assert rel.is_live(rid) is False
        # Friskhed maa kun styre indikatorer, ikke om translatoren cancellerer kilden.
        assert _run_still_active(rid) is True
        # Done → is_open False → falder til slot (matcher ikke) → False.
        rel.mark_done(rid)
        assert _run_still_active(rid) is False
    finally:
        _set_active_visible_run({})


@pytest.mark.asyncio
async def test_taenke_varighed_maales_naar_kalderen_sender_tom_run_id():
    """Tænkningens varighed skal måles, selv når kalderen ikke kender run_id.

    ROD-FIX 12. sep 2026. Den ægte kalder sender ``run_id=""``
    (chat_stream_v2.py:566 — «plukkes fra første legacy event»), og tænkningen
    kommer FØR svaret. Plukkede oversætteren kun run_id fra ``delta``, ramte den
    første ``reasoning_delta`` _open_thinking_block() med en tom run_id:
    mark_start("") returnerede tavst, målingen fandtes aldrig, og
    take_seconds(run.run_id) gav None ved persistering.

    Konsekvensen var usynlig i data: 787 ture havde en tænke-blok, 0 havde et
    tal — så «Tænkte i 14 s ›» blev aldrig skrevet, og tænkningen forsvandt fra
    tråden i samme sekund streamen sluttede.

    De øvrige tænke-tests kalder mark_start direkte og kan derfor ikke se
    dette: de beviser at måleren virker, ikke at nogen kalder den rigtigt.
    """
    from core.services import visible_thinking_trace as vtt

    with vtt._lock:
        vtt._marks.clear()
    try:
        async def legacy() -> AsyncIterator[str]:
            # Tænkningen kommer først — og bærer selv run_id.
            yield _legacy_sse("reasoning_delta", {
                "type": "reasoning_delta", "run_id": "visible-t", "delta": "jeg overvejer",
            })
            await asyncio.sleep(0.15)
            yield _legacy_sse("delta", {
                "type": "delta", "run_id": "visible-t", "delta": "svaret",
            })
            yield _legacy_sse("done", {
                "type": "done", "run_id": "visible-t", "status": "completed",
            })

        # run_id="" præcis som den ægte kalder gør det.
        await _collect(translate_to_v2(
            legacy(), run_id="", model="m", provider="p", lane="l",
            session_id="sess", ping_interval_s=999.0,
        ))

        sec = vtt.take_seconds("visible-t")
        assert sec is not None and sec > 0, (
            "tænkningen blev ikke målt — run_id blev ikke plukket fra reasoning_delta"
        )
    finally:
        with vtt._lock:
            vtt._marks.clear()


# ─────────────── linjen skal fødes NÅR kaldet starter (Bjørn 17/9-2026)
#
# «ved tung eller længerevarende commandoer vises tool result linje først efter
# kommandoen er færdig og den burde vises med det samme». Årsagen var at
# tool_use-blokken KUN blev født af resultat-eventet. En bash der kører i to
# minutter stod derfor som ingenting i to minutter.

def _annoncering(tool_id: str = "call-1", navn: str = "bash", **ekstra) -> dict:
    d = {
        "type": "working_step", "run_id": "v1", "action": navn,
        "detail": "Kører kommando: grep tool_calls", "step": 1, "status": "running",
        "er_vaerktoej": True, "tool_id": tool_id,
        "arguments": {"command": "cd /r && grep -rn tool_calls core"},
    }
    d.update(ekstra)
    return d




def _d_terminal(tekst: str, run_id: str = "v1") -> str:
    """Et delta der baerer runtime's eksplicitte leveringsloefte.

    Under livscyklus-kontrakten er `phase` indhold og `delivery` livscyklus.
    Slutsvaret skal baere loeftet — transporten maa ikke udlede graensen af
    tekstlaengde eller af at turen slutter.
    """
    return _legacy_sse("delta", {
        "type": "delta", "run_id": run_id, "delta": tekst, "delivery": "terminal",
    })
