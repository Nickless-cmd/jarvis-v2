"""Summarise previously captured read-only manifests; never build a prompt.

Usage: python THIS.py behavior-followup.json captured-manifests.json > report.json
Capture selects run_id,session_id,sections_json,total_chars,created_at from
visible_prompt_turns by exact baseline run_id using SQLite mode=ro. Never select
section text. The database row is the last persisted assembly for that run.
"""
import hashlib
import json
import statistics
import sys
from datetime import datetime, timezone


def category(label):
    prefixes = {
        'Quick_Facts_': 'quick_facts',
        'Curated_memory_index': 'curated_memory_index',
        '🧭_Self-signals_': 'self_signals',
        'Self-signals:': 'self_signals',
        'Mine_seneste_chronicle-entries_': 'chronicle',
        '[AGENT_SMITH]': 'agent_smith',
        'Rummets_faste_entiteter_': 'room_entities',
    }
    return next((name for prefix, name in prefixes.items() if label.startswith(prefix)), None)


def measure(baseline, captured):
    by_id = {r['run_id']: r for r in captured}
    cutoff = datetime.fromisoformat(baseline['cutoff_utc'].replace('Z', '+00:00'))
    names = ['quick_facts', 'curated_memory_index', 'self_signals',
             'chronicle', 'agent_smith', 'room_entities']
    rows, missing = [], []
    for run in baseline['rows']:
        if not run['human_chat']:
            continue
        stored = by_id.get(run['run_id'])
        if stored is None:
            missing.append(run['run_id'])
            continue
        assert stored['session_id'] == run['session_id'], 'Session identity mismatch'
        sections = json.loads(stored['sections_json'])
        counts = {name: 0 for name in names}
        public_sections = []
        for section in sections:
            label, chars = section['label'], section['chars']
            assert isinstance(chars, int) and chars >= 0
            name = category(label)
            if name:
                counts[name] += chars
            public_sections.append({'category': name, 'chars': chars,
                                   'label_sha256': hashlib.sha256(label.encode()).hexdigest()})
        rows.append({'run_id': run['run_id'],
                     'cohort': 'before' if datetime.fromisoformat(run['started_at']) < cutoff else 'after',
                     'manifest_recorded_at': stored['created_at'],
                     'assembly_total_chars': stored['total_chars'],
                     'redacted_section_sum_chars': sum(s['chars'] for s in sections),
                     'section_count': len(sections), 'named_block_chars': counts,
                     'sections': public_sections})
    summary = {}
    for cohort in ['before', 'after']:
        selected = [r for r in rows if r['cohort'] == cohort]
        summary[cohort] = {'count': len(selected)}
        for field in ['assembly_total_chars', 'redacted_section_sum_chars', 'section_count']:
            summary[cohort][field + '_median'] = statistics.median(r[field] for r in selected) if selected else None
        summary[cohort]['blocks'] = {name: {
            'median_chars_including_absent': statistics.median(r['named_block_chars'][name] for r in selected) if selected else None,
            'present_count': sum(r['named_block_chars'][name] > 0 for r in selected),
        } for name in names}
    return {'captured_at': datetime.now(timezone.utc).isoformat(),
            'cutoff_utc': baseline['cutoff_utc'],
            'method': 'Exact run_id join to the existing 11/5 human Chat cohort. One last-persisted assembly per run; no journal timestamp matching or prewarm rows.',
            'limitations': ['Observational, different sessions/tasks, not causal or randomized.',
                            'Manifest section chars are secret-redacted; assembly_total_chars is recorded before redaction and includes separators.',
                            'Absent named label means zero recorded chars for that label, not proof the producer ran successfully.',
                            'Senses, meta-learning and central hypotheses lack stable unambiguous producer labels here; no isolated per-producer saving is inferred.',
                            'All section counts/order retained; content-derived labels hashed to avoid exporting private first-line content.'],
            'missing_run_ids': missing, 'summary': summary, 'rows': rows}


if __name__ == '__main__':
    with open(sys.argv[1]) as f:
        baseline = json.load(f)
    with open(sys.argv[2]) as f:
        captured = json.load(f)
    print(json.dumps(measure(baseline, captured), ensure_ascii=False, separators=(',', ':')))
