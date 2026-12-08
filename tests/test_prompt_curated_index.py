from __future__ import annotations

from core.services.prompt_curated_index import _compact_curated_index, fold_archive_series


def archive_index():
    return '\n'.join(
        f'- [Sansernes Arkiv — dybdesession 2026-11-{i:02}](curated/sanser-session-{i:02}.md) — evidence'
        for i in range(1, 21)
    ) + '\n- [Unique topic](curated/unique.md) — detail'


def test_series_fold_preserves_unique_topics_and_discovery():
    old = _compact_curated_index(archive_index())
    folded = fold_archive_series(old)
    assert len(folded) < len(old)
    assert len(folded.splitlines()) == 2
    assert '- Unique topic · unique' in folded
    assert '20 emner, 2026-11-01–2026-11-20' in folded
    assert 'search_memory("Sansernes Arkiv dybdesession")' in folded
    assert 'read_memory_topic("sanser-session-01")' in folded


def test_singletons_annotations_and_other_series_are_unchanged():
    text = '\n'.join([
        '- Sansernes Arkiv — dybdesession 2026-11-01 · one',
        '- Sansernes Arkiv — dybdesession 2026-11-02: unique finding · two',
        '- Another archive 2026-11-03 · three',
    ])
    assert fold_archive_series(text) == text


def test_real_section_restores_legacy_bytes_and_never_mutates_memory(isolated_runtime):
    from core.identity.workspace_bootstrap import workspace_memory_paths
    from core.memory.memory_topic_store import topic_index_path_for
    from core.services import central_switches as switches, prompt_contract as pc
    from core.tools.tool_scoping import tool_scope

    paths = workspace_memory_paths(name='default')
    index_path = topic_index_path_for(name='default')
    index_path.parent.mkdir(parents=True, exist_ok=True)
    raw = archive_index()
    index_path.write_text(raw)
    paths['curated_dir'].mkdir(parents=True, exist_ok=True)
    topic = paths['curated_dir'] / 'one.md'
    topic.write_text('original body')
    legacy = ('## Curated memory index\n'
              "(One line per topic as 'title · slug'. Read a topic on demand with "
              'read_memory_topic(slug).)\n\n' + _compact_curated_index(raw))
    with tool_scope('chat'):
        slim = pc._curated_memory_index_section()
        assert len(slim) < len(legacy)
        switches.set_enabled('prompt_chat', 'slim', False)
        assert pc._curated_memory_index_section() == legacy
        switches.set_enabled('prompt_chat', 'slim', True)
        switches.set_enabled('prompt_chat', 'curated_index', True)
        assert pc._curated_memory_index_section() == legacy
        switches.set_enabled('prompt_chat', 'curated_index', False)
        assert pc._curated_memory_index_section() == slim
    for mode in ('code', 'heartbeat', 'agent'):
        with tool_scope(mode):
            assert pc._curated_memory_index_section() == legacy
    assert index_path.read_text() == raw
    assert topic.read_text() == 'original body'


def test_measured_danish_titles_and_slug_only_entries():
    lines = [
        '- Sansernes Arkiv — dybdesession 8. juli 2026 · sansernes-arkiv-dybdesession-8-juli-2026',
        '- sansernes-arkiv-dybdesession-21-juli-2026',
        '- Sansernes Arkiv — natlig dyk 27. juli 2026 · sansernes-arkiv-dybdesession-27-juli-2026',
        '- Sansernes Arkiv — dybde-session 3. august 2026 (aften) · sansernes-arkiv-dybdesession-3-august-2026-aften',
        '- Sansernes Arkiv — observation 31. juli 2026 · sansernes-arkiv-observation-31-juli-2026',
    ]
    folded = fold_archive_series('\n'.join(lines))
    assert '4 emner, 2026-07-08–2026-08-03' in folded
    assert lines[-1] in folded
    assert len(folded.splitlines()) == 2
