"""Regressionstests for omgåelse (a): bar ``jarvis-ui {…}``-blok uden fence.

Baggrund: ``jarvis_ui_guard.normalisér``, persist-værnet i
``visible_runs_outcomes._persist_session_assistant_message`` og streaming-gaten
``FladeReleaseGate`` tjekkede kun efter ```` ```jarvis-ui ````. En bar
``jarvis-ui {…}`` uden hegn slap derfor rå igennem alle tre veje.

Testene her dækker:
1. Brudt bar blok (ugyldig JSON / dødt skema) -> degraderes, aldrig rå.
2. Reparérbar bar blok (trailing komma / skæv comparison) -> repareres og hegnes.
3. Gyldig bar blok (enkeltlinje og flerlinje) -> valideres og normaliseres til
   den kanoniske fencede form som klienten renderer.
4. Alle tre veje: ``normalisér``, persist-værnet og ``FladeReleaseGate``
   (inkl. paritet mellem stream og persist).
5. Falske positiver: almindelig prosa med ordet ``jarvis-ui`` (midt i sætning,
   ved linjestart uden JSON, i backticks, eller inde i en anden kodeblok)
   røres ikke.
"""

from __future__ import annotations

import importlib
import json
import re

from core.services.flade_stream_gate import FladeReleaseGate
from core.services.jarvis_ui_guard import _DEGRADERET, normalisér

BAR_BRUDT = (
    "Her er tallene:\n\n"
    'jarvis-ui {"type":"comparison","title":"Test","columns":["A","B"],'
    '"rows":[{"label":"r1","values":["1","2"}}'
)

BAR_BRUDT_MED_EFTERTEKST = (
    "Før.\n\n"
    'jarvis-ui {"type":"comparison","columns":["A","B"],"rows":[{"label":"r1","values":["1","2"}\n'
    "Hvad synes du?"
)

BAR_GYLDIG = (
    "Her er nøgletal:\n\n"
    'jarvis-ui {"type":"stats","title":"Tal","items":['
    '{"label":"A","value":"1"},{"label":"B","value":"2"}]}'
)

BAR_REPARERBAR = (
    'jarvis-ui {"type":"comparison","title":"T","columns":["A","B"],'
    '"rows":[{"label":"x","values":["1","2",]}]}'
)

BAR_FLERLINJE_GYLDIG = (
    "Før.\n\n"
    "jarvis-ui {\n"
    '  "type": "stats",\n'
    '  "title": "Tal",\n'
    '  "items": [{"label": "A", "value": "1"}]\n'
    "}\n\n"
    "Efter."
)

BAR_FLERLINJE_BRUDT = (
    "Før.\n\n"
    "jarvis-ui {\n"
    '  "type": "comparison",\n'
    '  "columns": ["A", "B"],\n'
    '  "rows": [{"label": "r1", "values": ["1", "2"}}\n'
    "}\n\n"
    "Efter."
)


def _persist_og_laes(monkeypatch, tekst: str, *, blocks=None, return_row=False):
    visible_runs = importlib.import_module("core.services.visible_runs")

    appended: list[dict] = []
    monkeypatch.setattr(
        visible_runs, "append_chat_message",
        lambda **kwargs: appended.append(kwargs) or {"id": "m-fake", **kwargs},
    )
    from core.eventbus import bus as _bus_mod
    monkeypatch.setattr(_bus_mod.event_bus, "publish", lambda kind, payload: None)

    run = visible_runs.VisibleRun(
        run_id="visible-test-bar-blok",
        lane="primary",
        provider="deepseek",
        model="deepseek-v4-flash",
        user_message="hej",
        session_id="chat-test-session-bar-blok",
    )
    visible_runs._persist_session_assistant_message(run, tekst, blocks=blocks)
    assert len(appended) == 1
    if return_row:
        return appended[0]
    return str(appended[0]["content"])


# ── 1. Guard (normalisér) ────────────────────────────────────────────────────

def test_persist_degrades_internal_guard_failure_without_payload_in_logs(monkeypatch, caplog):
    from core.services import jarvis_ui_guard
    sentinel = 'SYNTHETIC_PRIVATE_SENTINEL'
    text = 'Før.\n\n```jarvis-ui\n{"type":"stats","title":"' + sentinel + '","items":[]}\n```\n\nEfter.'
    def fail(*args, **kwargs):
        raise RuntimeError(sentinel)
    monkeypatch.setattr(jarvis_ui_guard, '_normalisér_indre', fail)
    with caplog.at_level('DEBUG'):
        persisted = _persist_og_laes(monkeypatch, text)
    assert 'Før.' in persisted and 'Efter.' in persisted
    assert sentinel not in persisted and '```jarvis-ui' not in persisted
    assert sentinel not in caplog.text


def test_fail_closed_bare_flush_returns_text_without_identity():
    gate = FladeReleaseGate(fail_closed=True)
    output = gate.feed(BAR_GYLDIG) + gate.flush()
    assert '```jarvis-ui\n' in output


def test_persist_split_blocks_cannot_restore_raw_invalid_surface(monkeypatch):
    from core.services import jarvis_ui_guard, structured_content_flag
    monkeypatch.setattr(structured_content_flag, 'structured_content_v2_enabled', lambda: True)
    def fail(*args, **kwargs):
        raise RuntimeError('SYNTHETIC_PRIVATE_SENTINEL')
    monkeypatch.setattr(jarvis_ui_guard, '_normalisér_indre', fail)
    blocks = [{'type': 'text', 'text': 'Før.\n\n```jar'},
              {'type': 'text', 'text': 'vis-ui\n{"type":"stats","title":"SYNTHETIC_PRIVATE_SENTINEL"}\n```\n\nEfter.'}]
    row = _persist_og_laes(monkeypatch, ''.join(b['text'] for b in blocks), blocks=blocks, return_row=True)
    for output in (row['content'], row['content_json']):
        assert 'SYNTHETIC_PRIVATE_SENTINEL' not in output and '```jarvis-ui' not in output


def test_persist_does_not_move_surface_across_nontext_blocks(monkeypatch):
    from core.services import structured_content_flag
    monkeypatch.setattr(structured_content_flag, 'structured_content_v2_enabled', lambda: True)
    blocks = [{'type': 'text', 'text': 'Før.\n\n```jar'},
              {'type': 'image', 'attachment_id': 'synthetic'},
              {'type': 'text', 'text': 'vis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```\n\nEfter.'}]
    row = _persist_og_laes(monkeypatch, blocks[0]['text'] + blocks[2]['text'], blocks=blocks, return_row=True)
    assert row['content_json'] is None
    assert 'Før.' in row['content'] and 'Efter.' in row['content']


def test_persist_keeps_nontext_block_order_without_pending_surface(monkeypatch):
    import json
    from core.services import structured_content_flag
    monkeypatch.setattr(structured_content_flag, 'structured_content_v2_enabled', lambda: True)
    blocks = [{'type': 'text', 'text': 'Før.'}, {'type': 'image', 'attachment_id': 'synthetic'},
              {'type': 'text', 'text': 'Efter.'}]
    row = _persist_og_laes(monkeypatch, 'Før. Efter.', blocks=blocks, return_row=True)
    assert [block['type'] for block in json.loads(row['content_json'])] == ['text', 'image', 'text']

def test_bar_blok_med_ugyldig_json_degraderes_ikke_raa() -> None:
    """Regressionstest: en bar jarvis-ui med ugyldig JSON må aldrig slippe rå ud."""
    ud = normalisér(BAR_BRUDT)
    assert ud != BAR_BRUDT, "bar blok med ugyldig JSON slap uændret igennem"
    assert '"values"' not in ud, f"rå JSON slap ud: {ud!r}"
    assert _DEGRADERET in ud
    assert ud.startswith("Her er tallene:\n\n")


def test_bar_blok_med_ugyldig_json_bevarer_efterfoelgende_prosa() -> None:
    """Uafsluttet brudt JSON på én linje må ikke æde prosaen på næste linje."""
    ud = normalisér(BAR_BRUDT_MED_EFTERTEKST)
    assert '"values"' not in ud
    assert _DEGRADERET in ud
    assert ud.startswith("Før.\n\n")
    assert ud.endswith("\nHvad synes du?")


def test_bar_blok_med_doedt_skema_degraderes() -> None:
    """Gyldig JSON men dødt skema (stats uden value) skal også degraderes."""
    tekst = 'jarvis-ui {"type":"stats","title":"Tal","items":[{"label":"a"}]}'
    ud = normalisér(tekst)
    assert _DEGRADERET in ud
    assert '"items"' not in ud


def test_bar_blok_med_reparerbar_json_repareres_og_valideres() -> None:
    """Trailing komma i en bar blok skal repareres gennem samme pipeline som fenced."""
    ud = normalisér(BAR_REPARERBAR)
    assert _DEGRADERET not in ud
    assert ud.startswith("```jarvis-ui\n")
    m = re.search(r"```jarvis-ui\n(.*?)\n```", ud, re.S)
    assert m is not None
    data = json.loads(m.group(1))
    assert data["type"] == "comparison"
    assert data["rows"][0]["values"] == ["1", "2"]


def test_bar_blok_med_gyldig_json_normaliseres_og_er_idempotent() -> None:
    """Gyldig bar blok normaliseres til kanonisk fence — og normalisér er idempotent."""
    ud = normalisér(BAR_GYLDIG)
    assert _DEGRADERET not in ud
    assert "```jarvis-ui\n" in ud
    assert normalisér(ud) == ud


def test_bar_blok_flerlinje_gyldig_og_brudt() -> None:
    ud_ok = normalisér(BAR_FLERLINJE_GYLDIG)
    assert "```jarvis-ui\n" in ud_ok
    assert ud_ok.startswith("Før.\n\n")
    assert ud_ok.endswith("\n\nEfter.")

    ud_fejl = normalisér(BAR_FLERLINJE_BRUDT)
    assert '"values"' not in ud_fejl
    assert _DEGRADERET in ud_fejl
    assert ud_fejl.startswith("Før.\n\n")
    assert ud_fejl.endswith("\n\nEfter.")


def test_bar_blok_paa_naeste_linje_efter_jarvis_ui() -> None:
    tekst = 'Før.\n\njarvis-ui\n{"type":"comparison","columns":["A","B"],"rows":[{"values":["1","2"}}'
    ud = normalisér(tekst)
    assert '"values"' not in ud
    assert _DEGRADERET in ud
    assert ud.startswith("Før.\n\n")


# ── 2. Persist-værn ──────────────────────────────────────────────────────────

def test_persist_vaern_fanger_brudt_bar_blok(monkeypatch) -> None:
    """Persist-vejen i visible_runs_outcomes må ikke lade en brudt bar blok stå rå."""
    gemt = _persist_og_laes(monkeypatch, BAR_BRUDT)
    assert '"values"' not in gemt, f"brudt bar blok blev gemt rå: {gemt!r}"
    assert _DEGRADERET in gemt


def test_persist_vaern_bevarer_gyldig_bar_blok(monkeypatch) -> None:
    gemt = _persist_og_laes(monkeypatch, BAR_GYLDIG)
    assert _DEGRADERET not in gemt
    assert "```jarvis-ui\n" in gemt


# ── 3. Streaming-gate ────────────────────────────────────────────────────────

def test_stream_gate_degraderer_brudt_bar_blok_ogsaa_i_smaa_deltas() -> None:
    """Brudt bar blok streamet i små bidder må ikke slippe rå ud af gaten."""
    gate = FladeReleaseGate()
    bidder = [BAR_BRUDT[i : i + 7] for i in range(0, len(BAR_BRUDT), 7)]
    streamet = "".join(gate.feed(b) for b in bidder) + gate.flush()

    assert '"values"' not in streamet, f"rå bar blok slap ud af stream-gaten: {streamet!r}"
    assert _DEGRADERET in streamet
    assert gate.degraderet == 1
    assert streamet == normalisér(BAR_BRUDT)


def test_stream_gate_og_persistens_er_identiske_for_bar_blok() -> None:
    for raa in (BAR_BRUDT, BAR_BRUDT_MED_EFTERTEKST, BAR_GYLDIG, BAR_REPARERBAR, BAR_FLERLINJE_GYLDIG, BAR_FLERLINJE_BRUDT):
        gate = FladeReleaseGate()
        stream = gate.feed(raa) + gate.flush()
        assert stream == normalisér(raa), f"divergens for bar input: {raa[:50]!r}"


# ── 4. Falske positiver ──────────────────────────────────────────────────────

PROSA_EKSEMPLER = (
    "Jeg skrev en jarvis-ui-blok i svaret.",
    "jarvis-ui er navnet på formatet for chatflader.",
    "jarvis-ui: et format til strukturerede blokke.",
    'Jeg skrev jarvis-ui {"type":"callout"} i mit svar.',
    'Du kan bruge `jarvis-ui {"type":"callout"}` som eksempel.',
    'Se fx jarvis-ui {"type":"callout"}',
    "jarvis-ui\ner navnet på blokformatet.",
    '```markdown\njarvis-ui {"type":"comparison","columns":["A","B"],"rows":[{"values":["1","2"}}\n```',
    '```python\ns = \'jarvis-ui {"broken"\'\n```',
)


def test_falske_positiver_prosa_med_jarvis_ui_roeres_ikke_i_guard() -> None:
    """Almindelig prosa og andre kodeblokke der nævner jarvis-ui må aldrig ændres."""
    for tekst in (*PROSA_EKSEMPLER, "Blokken hedder ```jarvis-ui og den virker."):
        assert normalisér(tekst) == tekst, f"falsk positiv i normalisér for: {tekst!r}"


def test_falske_positiver_prosa_med_jarvis_ui_roeres_ikke_i_stream_gate() -> None:
    """Stream-gaten må heller ikke ødelægge prosa eller kodeeksempler med jarvis-ui."""
    for tekst in PROSA_EKSEMPLER:
        gate = FladeReleaseGate()
        bidder = [tekst[i : i + 5] for i in range(0, len(tekst), 5)]
        ud = "".join(gate.feed(b) for b in bidder) + gate.flush()
        assert ud == tekst, f"falsk positiv i FladeReleaseGate for: {tekst!r}"
        assert gate.degraderet == 0


def test_bar_blok_efter_kodehegn_og_enkelttegn_streaming() -> None:
    """En brudt bar blok efter en almindelig kodeblok fanges også ved 1-tegns-deltas."""
    tekst = (
        "```python\nx = 1\n```\n"
        'jarvis-ui {"type":"comparison","columns":["A","B"],"rows":[{"values":["1","2"}}'
    )
    gate = FladeReleaseGate()
    ud = "".join(gate.feed(ch) for ch in tekst) + gate.flush()
    assert ud == normalisér(tekst)
    assert '"values"' not in ud
    assert _DEGRADERET in ud
    assert ud.startswith("```python\nx = 1\n```\n")


def test_bar_blok_runaway_rammer_loft_i_stream_gate() -> None:
    gate = FladeReleaseGate(maks_hold=50)
    ud = gate.feed("jarvis-ui {" + "x" * 100) + gate.flush()
    assert ud.strip() == _DEGRADERET
    assert gate.holder is False
    assert gate.degraderet == 1


def test_bar_html_blok_er_midlertidigt_utilgaengelig() -> None:
    tekst = 'jarvis-ui {"type":"html","title":"T","html":"<div>hej</div>"}'
    ud = normalisér(tekst, run_id="test-bar-html")
    assert 'hej' not in ud and '<div>' not in ud
    assert '```jarvis-ui' not in ud

