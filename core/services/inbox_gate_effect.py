"""Use existing effect classification equally across inbox mutation transports."""
from typing import Any

_RECOVERY = frozenset({'inbox', 'inbox_ack', 'inbox_done', 'inbox_drop'})
_SHELL = frozenset({'bash', 'bash_session_run', 'operator_bash_session_run'})

def applicable_mutation(name: str, arguments: dict[str, Any]) -> bool:
    if name in _RECOVERY:
        return False
    if name in _SHELL:
        from core.services.verification_gate import shell_command_is_mutating
        return shell_command_is_mutating(str(arguments.get('command') or ''))
    from core.services.r2_5_haandhaevelse import er_mutation
    if er_mutation(name, arguments):
        return True
    # The canonical classifier already combines curated read contracts,
    # custom-tool effects and permission-engine mutations. Unknown effects
    # cannot bypass a proven applicable inbox dependency.
    from core.tools.tool_definition_v2 import _udled_effekt, READ_ONLY
    return _udled_effekt(name) != READ_ONLY
