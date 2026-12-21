"""One canonical operational attention read at the existing dynamic boundary."""
import ast
from pathlib import Path


def test_assembly_reads_one_canonical_projection(monkeypatch):
    from core.services import inbox_prompt_section as formatter
    from core.services.inbox_prompt_assembly import add_inbox_attention
    reads=[]
    monkeypatch.setattr(formatter,'inbox_prompt_section',lambda:reads.append(1) or 'scoped data')
    additions=[]
    add_inbox_attention(lambda *a:additions.append(a),lambda *a:(_ for _ in ()).throw(AssertionError(a)))
    assert reads==[1] and additions==[(0,'indbakke','scoped data')]


def test_visible_assembly_has_no_raw_competing_inbox_source_readers():
    tree=ast.parse(Path('core/services/prompt_contract.py').read_text())
    build=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_build_visible_chat_prompt_assembly_impl')
    competing={'self_wakeup_section','get_scheduled_tasks_state','side_tasks_prompt_section','subagent_digest_section'}
    calls={n.func.id for n in ast.walk(build) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)}
    assert not calls & competing
    assert sum(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='add_inbox_attention' for n in ast.walk(build))==1
    for name in ('build_heartbeat_prompt_assembly','build_future_agent_task_prompt_assembly'):
        system=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
        assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in {'add_inbox_attention','inbox_prompt_section'} for n in ast.walk(system))
