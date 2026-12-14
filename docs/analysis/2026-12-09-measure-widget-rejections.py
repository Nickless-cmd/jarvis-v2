"""Controlled gateway-version comparison; replaces all event/usage sinks in process."""
import json, subprocess, types
import pytest
from core.eventbus.bus import event_bus
from core.services import tool_lifecycle_hooks as hooks
from core.tools import tool_execution_gateway as current

before = types.ModuleType('widget_gateway_before')
source = subprocess.check_output(['git', 'show', '3532e6aad:core/tools/tool_execution_gateway.py'], text=True)
exec(compile(source, '3532e6aad:core/tools/tool_execution_gateway.py', 'exec'), before.__dict__)
results = []
for label, module in [('before_3532e6aad', before), ('after_67e3e3911', current)]:
    for case in ['normal_hook', 'force_hook', 'chat', 'restart']:
        seen, observed = [], []
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(event_bus, 'publish', lambda kind, payload: seen.append((kind, payload)))
            mp.setattr('core.tools.tool_call_observation.observe_tool_call', lambda *args: observed.append(args))
            mp.setattr('core.services.tool_contract_shadow.observe', lambda *args: [])
            mp.setattr('core.tools.chat_scope_gate.chat_scope_afvisning', lambda *args: None)
            mp.setattr(module, '_genstart_afvisning', lambda *args: None)
            mp.setattr('core.services.tool_shell_hooks.ensure_loaded', lambda: None)
            hooks.clear_hooks(); hooks.set_enabled(True)
            if 'hook' in case:
                class Block:
                    def before_tool(self, *args): return hooks.HookDecision.block('isolated measurement')
                hooks.register_hook(Block())
            elif case == 'chat':
                mp.setattr('core.tools.chat_scope_gate.chat_scope_afvisning', lambda *args: {'status': 'error', 'error': 'isolated chat gate'})
            else:
                mp.setattr(module, '_genstart_afvisning', lambda *args: {'status': 'error', 'error': 'isolated restart gate'})
            def forbidden(): raise AssertionError('No tool handler may execute in this measurement')
            fn = module.execute_force_tool_call if case == 'force_hook' else module.execute_tool_call
            result = fn('vis_widget', {}, execute=forbidden, internal=False)
            events = sum(kind == 'tool.completed' for kind, _ in seen)
            results.append({'version': label, 'path': case, 'counted_attempts': len(observed), 'terminal_events': events, 'status': result['status']})
            hooks.clear_hooks(); hooks.set_enabled(False)
print(json.dumps({'method': 'Same isolated sinks and dependencies; only gateway source changes. No production writes, model calls or actual widget execution.', 'paths': results}, indent=2))
