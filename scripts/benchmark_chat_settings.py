"""Bounded local-only style probe; synthetic context, never production preferences.

Run: python -m scripts.benchmark_chat_settings
This exercises the actual per-turn style contract and format policy, not the
entire production prompt, transport, tool runtime or production model tiers.
"""
from __future__ import annotations

import json
from pathlib import Path
import time
import urllib.request
from unittest.mock import patch

from core.services.chat_response_constraints import constrain_response
from core.services.chat_response_policy import CHAT_CONSTRAINT_VERSION, CHAT_FORMAT_CORE
from core.services.visible_chat_pragmatics import _chat_style_contract

MODELS = ('qwen3:8b', 'qwen3.5:2b')
BASE = 'http://127.0.0.1:11434'
TIMEOUT_SECONDS = 90
CASES = (
    {'id': 'quiet_planning', 'prompt': 'Jeg har kun en halv time til at rydde køkkenet. Hvor starter jeg?',
     'profile': dict(tone='warm', emoji='rare', profanity='avoid', visuals='plain', questions='rare')},
    {'id': 'playful_headings', 'prompt': 'Lav en lille plan for en hyggelig picnic hjemme i stuen med tre tydelige dele.',
     'profile': dict(tone='playful', emoji='expressive', profanity='avoid', visuals='rich', questions='curious')},
    {'id': 'avoid_profanity', 'prompt': 'Det er fandeme træls at skrive indkøbslisten igen. Giv mig en enkel måde at holde styr på den.',
     'profile': dict(tone='direct', emoji='rare', profanity='avoid', visuals='plain', questions='rare')},
    {'id': 'comparison', 'prompt': 'Sammenlign to fiktive tasker: A koster 200 kr. og rummer 12 liter; B koster 300 kr. og rummer 20 liter. Jeg prioriterer plads.',
     'profile': dict(tone='adaptive', emoji='adaptive', profanity='comfortable', visuals='rich', questions='curious')},
)


def build_messages(case: dict, long_history: bool) -> list[dict[str, str]]:
    # The patch exists only while assembling this in-process fixture. No DB writes.
    with patch('core.context.output_style.hent_chat_style', return_value=dict(case['profile'])):
        style = _chat_style_contract(case['prompt'], None)
    messages = [{'role': 'system', 'content': CHAT_FORMAT_CORE + '\n' + style}]
    if long_history:
        # 60 deliberately simple synthetic exchanges; no real user history.
        for i in range(60):
            messages.extend(({'role': 'user', 'content': f'{i+1}?'},
                             {'role': 'assistant', 'content': 'Blå'}))
    messages.append({'role': 'user', 'content': case['prompt']})
    return messages


def post(payload: dict) -> dict:
    request = urllib.request.Request(BASE + '/api/chat', json.dumps(payload).encode(), {'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.load(response)


def run_case(model: str, case: dict, long_history: bool, send=post) -> dict:
    messages = build_messages(case, long_history)
    # Conservative UTF-8 byte budget plus chat-template allowance; actual counts
    # are retained and checked too, since provider tokenization is authoritative.
    input_bound = sum(len(m['content'].encode()) + 16 for m in messages)
    row = {'model': model, 'case': case['id'], 'history': '60_synthetic_exchanges' if long_history else 'short',
           'profile': case['profile'], 'prompt': case['prompt'], 'input_byte_budget': input_bound,
           'semantic_review': 'pending_independent_review', 'status': 'failed', 'raw': '', 'normalized': ''}
    if input_bound > 8000:
        row['status'] = 'preflight_input_limit'
        return row
    payload = {'model': model, 'messages': messages, 'stream': False, 'think': False, 'keep_alive': 0,
               'options': {'temperature': 0, 'seed': 7, 'num_ctx': 12288, 'num_predict': 512}}
    start = time.monotonic()
    try:
        response = send(payload)
    except Exception as exc:
        row.update(error_type=type(exc).__name__, elapsed_seconds=round(time.monotonic() - start, 3))
        return row
    row['elapsed_seconds'] = round(time.monotonic() - start, 3)
    raw = str(response.get('message', {}).get('content') or '')
    result = constrain_response(raw, case['profile'])
    row.update(raw=raw, normalized=result.text, diagnostics=result.report,
               prompt_tokens=response.get('prompt_eval_count'), generated_tokens=response.get('eval_count'),
               total_duration_ns=response.get('total_duration'), load_duration_ns=response.get('load_duration'),
               done_reason=response.get('done_reason'), changed=result.text != raw,
               status='ok' if raw else 'empty_response')
    if response.get('prompt_eval_count', 0) > 8000:
        row['status'] = 'input_limit_exceeded'
    elif response.get('done_reason') == 'length':
        row['status'] = 'generation_limit'
    return row


def main() -> None:
    output = Path('work/iu2/local-settings-benchmark.json')
    output.parent.mkdir(parents=True, exist_ok=True)
    report = {'version': CHAT_CONSTRAINT_VERSION, 'planned_calls': 16, 'local_only': True,
              'production_tiers': False, 'provider_charge_usd': 0, 'hardware_cost': 'unmeasured',
              'history_note': '60 short repetitive synthetic exchanges, not a production conversation',
              'prompt_scope': 'actual CHAT_FORMAT_CORE + _chat_style_contract; not full production assembly',
              'timeout_seconds': TIMEOUT_SECONDS, 'generation_limit': 512, 'rows': []}
    for model in MODELS:
        for long_history in (False, True):
            for case in CASES:
                row = run_case(model, case, long_history)
                report['rows'].append(row)
                output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
                print(json.dumps({key: row.get(key) for key in ('model', 'case', 'history', 'status', 'elapsed_seconds', 'prompt_tokens', 'generated_tokens')}), flush=True)
                if row['status'] == 'failed':
                    # Wait for the timed-out request's model to unload before any
                    # next generation, so separate requests cannot overlap.
                    raise SystemExit('Generation failed; remaining cases require a fresh sequential continuation.')
    report['completed_calls'] = len(report['rows'])
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
