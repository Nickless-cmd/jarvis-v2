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
    assert [start[1]['content_block']['phase'] for start in text_starts] == ['commentary', 'commentary']
    assert not any(kind == 'system_event' and data.get('kind') == 'text_phase_update'
                   for kind, data in events)


@pytest.mark.asyncio
async def test_untagged_text_is_live_commentary_and_done_is_not_delivery():
    async def legacy():
        yield _legacy_sse('delta', {'run_id': 'v1', 'delta': 'Direkte tekst'})
        yield _legacy_sse('done', {'run_id': 'v1', 'status': 'completed'})
    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id='v1', session_id='s', ping_interval_s=999)))
    text_starts = [d for k, d in events if k == 'content_block_start' and d['content_block']['type'] == 'text']
    assert text_starts[0]['content_block']['phase'] == 'commentary'
    assert not any(k == 'system_event' and d['kind'] in ('final_answer_start', 'text_phase_update') for k, d in events)
    assert _tekst_blokke(events) == ['Direkte tekst']


@pytest.mark.asyncio
async def test_committed_delivery_boundary_precedes_live_terminal_text_without_replay():
    async def legacy():
        yield _legacy_sse('working_step', _annoncering())
        yield _legacy_sse('capability', {'type': 'tool_result', 'tool': 'bash', 'capability_id': 'call-1', 'status': 'ok'})
        yield _legacy_sse('delta', {'run_id': 'v1', 'delta': 'Mellemresultat.'})
        yield _legacy_sse('working_step', {'run_id': 'v1', 'action': 'thinking'})
        for chunk in ('Det endelige ', 'svar.'):
            yield _legacy_sse('delta', {'run_id': 'v1', 'delivery': 'terminal', 'delta': chunk})
        yield _legacy_sse('done', {'run_id': 'v1', 'status': 'completed'})
    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id='v1', session_id='s', ping_interval_s=999)))
    boundary = next(i for i, (k, d) in enumerate(events) if k == 'system_event' and d['kind'] == 'final_answer_start')
    text = [(i, d['delta']['text']) for i, (k, d) in enumerate(events)
            if k == 'content_block_delta' and d['delta']['type'] == 'text_delta']
    assert text[0][0] < boundary < text[1][0]
    assert [value for _, value in text] == ['Mellemresultat.', 'Det endelige ', 'svar.']
    assert not any(k == 'system_event' and d['kind'].startswith('provisional_text') for k, d in events)
    assert [d['content_block']['phase'] for k, d in events if k == 'content_block_start'
            and d['content_block']['type'] == 'text'] == ['commentary', 'final_answer']


@pytest.mark.asyncio
async def test_inter_round_synthesis_keeps_provider_chunks_without_waiting_for_next_round():
    release = asyncio.Event()
    chunks = ['Mellemresultat ', 'kommer ', 'løbende.']
    seen = []
    async def legacy():
        yield _legacy_sse('working_step', _annoncering())
        yield _legacy_sse('capability', {'type':'tool_result', 'tool':'bash', 'capability_id':'call-1', 'status':'ok'})
        yield _legacy_sse('delta', {'run_id':'v1', 'delta':chunks[0]})
        await release.wait()
        for chunk in chunks[1:]:
            yield _legacy_sse('delta', {'run_id':'v1', 'delta':chunk})
        yield _legacy_sse('done', {'run_id':'v1', 'status':'completed'})
    async def consume():
        async for frame in translate_to_v2(legacy(), run_id='v1', session_id='s', ping_interval_s=999):
            for kind, data in _parse_v2_events([frame]):
                if kind == 'content_block_delta' and data['delta']['type'] == 'text_delta':
                    seen.append(data['delta']['text'])
                    release.set()
    await asyncio.wait_for(consume(), timeout=1)
    assert seen == chunks


@pytest.mark.asyncio
async def test_interrupted_run_keeps_live_text_without_inventing_delivery_or_replay():
    async def legacy():
        yield _legacy_sse('working_step', _annoncering())
        yield _legacy_sse('delta', {'run_id':'v1', 'delta':'Uafsluttet syntese'})
        yield _legacy_sse('done', {'run_id':'v1', 'status':'interrupted'})
    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id='v1', session_id='s', ping_interval_s=999)))
    assert _tekst_blokke(events) == ['Uafsluttet syntese']
    assert not any(k == 'system_event' and d['kind'] in (
        'final_answer_start', 'provisional_text_delta', 'provisional_text_commit') for k, d in events)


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


@pytest.mark.asyncio
async def test_vaerktoejslinjen_foedes_FOER_kaldet_er_faerdigt():
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("working_step", _annoncering())
        yield _legacy_sse("done", {"type": "done", "run_id": "v1", "status": "completed"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id="v1", model="m", provider="p", lane="l",
        session_id="s", ping_interval_s=999.0)))
    starts = [e for e in events
              if e[0] == "content_block_start"
              and e[1].get("content_block", {}).get("type") == "tool_use"]
    assert len(starts) == 1, "linjen blev ikke født af annonceringen"
    assert starts[0][1]["content_block"]["id"] == "call-1"
    assert starts[0][1]["content_block"]["name"] == "bash"
    # Argumenterne skal med, ellers står linjen som «Kører bash…» imens.
    deltas = [e for e in events if e[0] == "content_block_delta"
              and e[1].get("delta", {}).get("type") == "input_json_delta"]
    assert deltas and "grep" in deltas[0][1]["delta"]["partial_json"]
    # Liveness-linjen lever stadig af det samme event.
    assert any(e[0] == "system_event" and e[1].get("kind") == "working_step"
               for e in events)


@pytest.mark.asyncio
async def test_resultatet_giver_IKKE_en_linje_mere_om_samme_kald():
    """Den tidlige linje og resultatet er ét kald. To linjer ville være værre
    end den fejl vi retter."""
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("working_step", _annoncering())
        yield _legacy_sse("capability", {
            "type": "tool_result", "tool": "bash", "status": "ok",
            "capability_id": "call-1", "arguments": {"command": "grep x"},
            "result_text": "fandt 3",
        })
        yield _legacy_sse("done", {"type": "done", "run_id": "v1", "status": "completed"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id="v1", model="m", provider="p", lane="l",
        session_id="s", ping_interval_s=999.0)))
    starts = [e for e in events
              if e[0] == "content_block_start"
              and e[1].get("content_block", {}).get("type") == "tool_use"]
    assert len(starts) == 1, "samme kald blev vist to gange"
    # Udfaldet skal stadig nå frem — og pege på DEN linje.
    tr = [e for e in events if e[0] == "system_event"
          and e[1].get("kind") == "tool_result"]
    assert tr and tr[0][1]["payload"]["tool_use_id"] == "call-1"


@pytest.mark.asyncio
async def test_et_kald_UDEN_annoncering_foedes_stadig_af_resultatet():
    """Ældre stier (og godkendelses-vejen) annoncerer ikke. De må ikke tabe
    linjen, bare fordi den nye vej findes."""
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("capability", {
            "type": "tool_result", "tool": "read_file", "status": "ok",
            "capability_id": "call-9", "arguments": {"path": "a.py"},
            "result_text": "indhold",
        })
        yield _legacy_sse("done", {"type": "done", "run_id": "v1", "status": "completed"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id="v1", model="m", provider="p", lane="l",
        session_id="s", ping_interval_s=999.0)))
    starts = [e for e in events
              if e[0] == "content_block_start"
              and e[1].get("content_block", {}).get("type") == "tool_use"]
    assert len(starts) == 1 and starts[0][1]["content_block"]["id"] == "call-9"


@pytest.mark.asyncio
async def test_en_annoncering_UDEN_id_foeder_ingen_linje():
    """Uden id kan resultatet ikke finde linjen igen — så ville den blive
    stående som «kører» for evigt. Livstegnet sendes stadig videre."""
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("working_step", _annoncering(tool_id=""))
        yield _legacy_sse("done", {"type": "done", "run_id": "v1", "status": "completed"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id="v1", model="m", provider="p", lane="l",
        session_id="s", ping_interval_s=999.0)))
    assert not [e for e in events if e[0] == "content_block_start"
                and e[1].get("content_block", {}).get("type") == "tool_use"]
    assert any(e[0] == "system_event" and e[1].get("kind") == "working_step"
               for e in events)


@pytest.mark.asyncio
async def test_et_AFVIST_kald_efterlader_ikke_linjen_koerende():
    """Et afvist kald har ingen resultat-event. Før linjen blev født ved
    annonceringen, betød det bare at den aldrig kom; nu ville den stå og
    «køre» resten af turen."""
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("working_step", _annoncering(tool_id="call-7"))
        yield _legacy_sse("capability", {
            "type": "tool_denied", "tool": "bash", "capability_id": "call-7",
        })
        yield _legacy_sse("done", {"type": "done", "run_id": "v1", "status": "completed"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id="v1", model="m", provider="p", lane="l",
        session_id="s", ping_interval_s=999.0)))
    lukket = [e for e in events if e[0] == "system_event"
              and e[1].get("kind") == "tool_result"
              and e[1]["payload"].get("tool_use_id") == "call-7"]
    assert lukket, "linjen blev aldrig lukket"
    assert lukket[0][1]["payload"]["status"] == "denied"


@pytest.mark.asyncio
async def test_billedblok_sendes_i_den_levende_stream(monkeypatch):
    """Hele vejen gennem den RIGTIGE oversætter (27/9-2026).

    Bjørn meldte at billedet stadig først kom til sidst efter udrulningen. En
    enhedstest på `_live_billedblokke` alene kunne ikke se det: den beviser at
    blokken kan BYGGES, ikke at den bliver SENDT. Denne kører legacy-eventet
    gennem `translate_to_v2` og leder efter blokken i det den faktisk udsender.
    """
    from core.services import published_files as pf
    import core.services.attachment_service as a

    pf._nulstil_for_tests()
    monkeypatch.setattr(a, "image_data_url", lambda aid: "data:image/png;base64,AAA")
    # DRIFTENS form: noten ligger under et ANDET run end det streamen står
    # med (målt 27/9-2026), og eventet bærer et capability_id som tool_id.
    pf.note("et-HELT-andet-run", filename="k.png", mime_type="image/png",
            attachment_id="att-1", tool_use_id="call_00_bUh")

    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("delta", {"type": "delta", "run_id": "v1", "delta": "x"})
        # PRÆCIS den form den godkendte vej sender (visible_runs ~4706):
        # `tool` og `status`, og INTET `capability_id`. Den første udgave af
        # denne test gav den et id, og derfor bestod den mens driften fejlede.
        yield _legacy_sse("capability", {
            "type": "tool_result", "tool": "openrouter_image", "status": "ok",
            "capability_id": "call_00_bUh",
        })
        yield _legacy_sse("done", {"type": "done", "run_id": "v1", "status": "completed"})

    output = await _collect(translate_to_v2(
        legacy(), session_id="s", ping_interval_s=999.0,
    ))
    events = _parse_v2_events(output)
    billeder = [
        p for navn, p in events
        if navn == "content_block_start"
        and str((p.get("content_block") or {}).get("type") or "") == "image"
    ]
    assert billeder, "ingen billedblok i det oversætteren udsendte"
    blok = billeder[0]["content_block"]
    assert blok["src"] == "data:image/png;base64,AAA"
    assert blok["attachment_id"] == "att-1"
    pf._nulstil_for_tests()


@pytest.mark.asyncio
async def test_samme_billede_sendes_ikke_to_gange(monkeypatch):
    """To billedkald i én tur må ikke gensende det første billede.

    Uden `_sendte_billeder` ville hvert efterfølgende resultat tage HELE
    turens noter med igen, og billedet stod to gange i tråden.
    """
    from core.services import published_files as pf
    import core.services.attachment_service as a

    pf._nulstil_for_tests()
    monkeypatch.setattr(a, "image_data_url", lambda aid: "data:%s" % aid)

    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("delta", {"type": "delta", "run_id": "v2", "delta": "x"})
        pf.note("run-en", filename="en.png", mime_type="image/png",
                attachment_id="att-en", tool_use_id="kald-1")
        yield _legacy_sse("capability", {
            "type": "tool_result", "tool": "openrouter_image", "status": "ok",
            "capability_id": "kald-1"})
        pf.note("run-to", filename="to.png", mime_type="image/png",
                attachment_id="att-to", tool_use_id="kald-2")
        yield _legacy_sse("capability", {
            "type": "tool_result", "tool": "openrouter_image_edit", "status": "ok",
            "capability_id": "kald-2"})
        yield _legacy_sse("done", {"type": "done", "run_id": "v2", "status": "completed"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), session_id="s", ping_interval_s=999.0)))
    ider = [
        str((p.get("content_block") or {}).get("attachment_id") or "")
        for navn, p in events
        if navn == "content_block_start"
        and str((p.get("content_block") or {}).get("type") or "") == "image"
    ]
    assert ider == ["att-en", "att-to"], ider
    pf._nulstil_for_tests()


@pytest.mark.asyncio
async def test_terminal_provider_chunks_are_not_replayed_or_paced_by_the_relay():
    # The client pacer owns readability. A second backend pacer buffered text
    # and inserted a fixed replay delay, which hid the actual delivery boundary.
    chunks = ['Svar ' * 100 for _ in range(6)]
    async def legacy():
        yield _legacy_sse('working_step', _annoncering())
        for chunk in chunks:
            yield _legacy_sse('delta', {'run_id':'v1', 'delta':chunk, 'delivery':'terminal'})
        yield _legacy_sse('done', {'run_id':'v1', 'status':'completed'})
    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id='v1', session_id='s', ping_interval_s=999)))
    received = [d['delta']['text'] for k, d in events if k == 'content_block_delta' and d['delta']['type'] == 'text_delta']
    assert received == chunks
    assert sum(k == 'system_event' and d['kind'] == 'final_answer_start' for k, d in events) == 1


@pytest.mark.asyncio
async def test_provider_round_after_partial_answer_cannot_create_a_terminal_fold_signal():
    async def legacy():
        yield _legacy_sse('working_step', _annoncering())
        yield _legacy_sse('delta', {'run_id':'v1', 'phase':'final_answer', 'delta':'Partial answer.'})
        yield _legacy_sse('working_step', {'run_id':'v1', 'action':'thinking'})
        yield _legacy_sse('done', {'run_id':'v1', 'status':'completed'})
    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id='v1', session_id='s', ping_interval_s=999)))
    assert _tekst_blokke(events) == ['Partial answer.']
    assert not any(k == 'system_event' and d['kind'] == 'final_answer_start' for k, d in events)


@pytest.mark.asyncio
async def test_run_without_done_stops_without_inventing_answer_delivery():
    """Recovery closes transport; it never pretends an answer is starting."""
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("working_step", _annoncering())
        yield _legacy_sse("capability", {
            "type": "tool_result", "tool": "bash",
            "capability_id": "call-1", "status": "ok"})
        yield _legacy_sse("delta", {"run_id": "v1", "delta": "Et svar der blev afbrudt."})
        # Ingen 'done' — streamen slutter bare.

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id="v1", session_id="s", ping_interval_s=999.0)))

    signaler = [i for i, (kind, data) in enumerate(events)
                if kind == "system_event" and data.get("kind") == "final_answer_start"]
    stop_at = next((i for i, (kind, _d) in enumerate(events) if kind == "message_stop"), None)

    assert stop_at is not None, "message_stop skal altid komme (terminal-garanti)"
    assert not signaler, "recovery must not invent terminal answer delivery"


@pytest.mark.asyncio
async def test_explicit_partial_answer_before_a_later_tool_retains_its_content_role():
    async def legacy():
        yield _legacy_sse('working_step', _annoncering())
        yield _legacy_sse('delta', {'run_id':'v1', 'phase':'final_answer', 'delta':'Both findings are ready.'})
        yield _legacy_sse('working_step', _annoncering(tool_id='call-2', navn='verify_file_contains'))
        yield _legacy_sse('capability', {'type':'tool_result', 'tool':'verify_file_contains', 'capability_id':'call-2', 'status':'ok'})
        yield _legacy_sse('done', {'run_id':'v1', 'status':'completed'})
    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id='v1', session_id='s', ping_interval_s=999)))
    starts = [d for k, d in events if k == 'content_block_start' and d['content_block']['type'] == 'text']
    assert starts[0]['content_block']['phase'] == 'final_answer'
    assert 'delivery' not in starts[0]['content_block']
    assert _tekst_blokke(events) == ['Both findings are ready.']
    assert not any(k == 'system_event' and d['kind'] == 'final_answer_start' for k, d in events)


@pytest.mark.asyncio
async def test_afbrudt_tur_promoveres_ikke_til_slutsvar():
    """Promoveringen kræver `_completed`.

    En afbrudt tur har intet svar. Bliver dens sidste tekst stemplet
    `final_answer`, ville klienten pace et uafsluttet svar som om det var
    færdigt — og `deriveChatFlow` ville flytte den ud af folden. Det er den
    modsatte fejl af den vi retter: hellere vise arbejdet end at påstå et
    svar der ikke findes.
    """
    async def legacy() -> AsyncIterator[str]:
        yield _legacy_sse("working_step", _annoncering())
        yield _legacy_sse("capability", {"type": "tool_result", "tool": "bash",
                                         "capability_id": "call-1", "status": "ok"})
        yield _legacy_sse("delta", {"run_id": "v1", "delta": "Uafsluttet svar."})
        yield _legacy_sse("working_step", {"run_id": "v1", "action": "thinking",
                                           "detail": "Tænker videre · runde 2"})
        yield _legacy_sse("done", {"run_id": "v1", "status": "interrupted"})

    events = _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id="v1", session_id="s", ping_interval_s=999.0,
    )))
    faser: dict[int, str] = {}
    for kind, data in events:
        if kind == "content_block_start" and data["content_block"]["type"] == "text":
            faser[data["index"]] = data["content_block"].get("phase") or ""
        elif kind == "system_event" and data.get("kind") == "text_phase_update":
            faser[data["payload"]["index"]] = data["payload"]["phase"]

    assert "final_answer" not in faser.values(), (
        f"en afbrudt tur fik et slutsvar den ikke har: {faser}"
    )


# ── Blandet ræsonnement må ikke skære svarteksten i stykker (12/11-2026) ───────
#
# Målt i desk på en vækning (ollama/glm-5.3-flash): «V» → Think(«native reads.»)
# → «idnet skal måle fem punkter…», og «Nu» → Think(«complete.») → «måler jeg…».
# Efter et værktøjskald ligger rundens tekst i `_pending_text`, og `reasoning_delta`
# kaldte `_flush_pending_text()`: hver tænke-bid der kom midt i svaret skrev den
# ventende tekst ud som sin EGEN afsluttede blok. DeepSeek sender ræsonnementet
# FØR teksten, så dér er der intet ventende — derfor skete det kun i vækninger.
def _tekst_blokke(events: list[tuple[str, dict]]) -> list[str]:
    """Teksten i hver text-blok, i blok-rækkefølge."""
    typer: dict[int, str] = {}
    tekst: dict[int, str] = {}
    for navn, p in events:
        if navn == "content_block_start":
            typer[p["index"]] = p["content_block"]["type"]
        elif navn == "content_block_delta" and p["delta"]["type"] == "text_delta":
            tekst[p["index"]] = tekst.get(p["index"], "") + p["delta"]["text"]
    return [tekst.get(i, "") for i, t in sorted(typer.items()) if t == "text"]


def _blok_typer(events: list[tuple[str, dict]]) -> list[str]:
    return [p["content_block"]["type"] for navn, p in events if navn == "content_block_start"]


def _vaerktoej() -> str:
    return _legacy_sse("tool_call", {
        "type": "tool_call", "run_id": "autonomous-1", "call_id": "c1", "name": "bash",
        "arguments": {"command": "ls"},
    })


def _d(tekst: str) -> str:
    return _legacy_sse("delta", {"type": "delta", "run_id": "autonomous-1", "delta": tekst})


def _r(tekst: str) -> str:
    return _legacy_sse("reasoning_delta", {"type": "reasoning_delta", "run_id": "autonomous-1", "delta": tekst})


def _done() -> str:
    return _legacy_sse("done", {"type": "done", "run_id": "autonomous-1", "status": "completed",
                                "input_tokens": 1, "output_tokens": 1})


async def _koer(*frames: str) -> list[tuple[str, dict]]:
    async def legacy() -> AsyncIterator[str]:
        for f in frames:
            yield f

    return _parse_v2_events(await _collect(translate_to_v2(
        legacy(), run_id="autonomous-1", model="glm", provider="ollama", lane="l",
        session_id="s", ping_interval_s=999.0)))


@pytest.mark.asyncio
async def test_ræsonnement_midt_i_rundens_tekst_skærer_ikke_teksten():
    events = await _koer(
        _vaerktoej(),
        _d("V"), _r("native reads."), _d("idnet skal måle fem punkter"),
        _done(),
    )
    assert _tekst_blokke(events) == ["Vidnet skal måle fem punkter"]
    assert _blok_typer(events).count("thinking") == 1


@pytest.mark.asyncio
async def test_ræsonnement_blandet_flere_gange_i_samme_runde_giver_stadig_en_blok():
    events = await _koer(
        _vaerktoej(),
        _d("Nu"), _r("complete."), _d(" måler"), _r(" mere."), _d(" jeg tilstanden"),
        _done(),
    )
    assert _tekst_blokke(events) == ["Nu måler jeg tilstanden"]


@pytest.mark.asyncio
async def test_en_ny_runde_er_stadig_sin_egen_tekstblok():
    """Rundegrænsen er værktøjskaldet — den må jeg ikke have fjernet."""
    events = await _koer(
        _vaerktoej(),
        _d("Første runde."),
        _legacy_sse("tool_call", {"type": "tool_call", "run_id": "autonomous-1",
                                  "call_id": "c2", "name": "bash", "arguments": {"command": "pwd"}}),
        _r("ny tanke"),
        _d("Anden runde."),
        _done(),
    )
    assert _tekst_blokke(events) == ["Første runde.", "Anden runde."]


@pytest.mark.asyncio
async def test_ræsonnement_før_teksten_er_uændret_som_hos_deepseek():
    events = await _koer(_vaerktoej(), _r("tænker"), _d("Svar"), _done())
    assert _tekst_blokke(events) == ["Svar"]
    assert _blok_typer(events).count("thinking") == 1
