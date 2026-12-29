"""PTC-only adapter. No shell text, session flags or working directory from JS."""
from __future__ import annotations

from contextvars import ContextVar
from pathlib import Path
import re

from core.runtime.config import PROJECT_ROOT

# Set solely in the dispatch worker. Neither live output nor operator routing
# may forward the contents of a server-side PTC read to a different destination.
active = ContextVar("ptc_bash_read", default=False)
DEFINITION = {"type": "function", "function": {
    "name": "bash_read",
    "description": "Læs én fil i betroet serverprojekt. head/tail tager 1–500 linjer, lines/bytes tæller.",
    "parameters": {
        "type": "object", "required": ["op", "path"], "additionalProperties": False,
        "properties": {
            "op": {"type": "string", "enum": ["head", "tail", "lines", "bytes"]},
            "path": {"type": "string", "description": "Absolut filsti uden mellemrum eller symlinks"},
            "lines": {"type": "integer", "minimum": 1, "maximum": 500, "default": 20},
        },
    },
}}


def project(role: str, scope: str, session_id: str, *, for_prompt: bool = False) -> Path | None:
    """Fail closed on incomplete session, workspace or operator state."""
    from core.identity import workspace_context
    from core.services import operator_channel, run_autonomy_context, workspace_trust
    from core.tools import tool_scoping
    from core.services.ptc_owner_presence import note_gate

    try:
        if (role != "owner" or scope != "code" or not session_id
                or workspace_context.current_role() != "owner"
                or tool_scoping.current_tool_scope() != "code" or tool_scoping.current_local_exec()
                or run_autonomy_context.is_autonomous()):
            if scope == "code" and role == "owner":
                note_gate("execution_scope")
            return None
        trust = workspace_trust.current_trust_context()
        # CodeView sends logical container roots. Only the API's "repo"
        # maps to this checkout. Never interpret a workstation path locally.
        # A detached post-tool rebuild has an explicit prompt session but
        # neither ambient id. Never infer either id at execution time.
        prompt_only = (for_prompt and trust == {} and not workspace_context.current_session_id()
                       and not run_autonomy_context.current_run_id())
        if not prompt_only and workspace_context.current_session_id() != session_id:
            note_gate("session_context")
            return None
        if trust == {}:
            from core.services.ptc_owner_presence import verified_code_owner

            if not verified_code_owner(session_id, require_v2=True, prompt_only=prompt_only):
                return None
        elif (trust.get("kind"), trust.get("root")) != ("container", "repo") or not trust.get("trusted"):
            note_gate("workspace_trust")
            return None
        elif not run_autonomy_context.user_present():
            from core.services.ptc_owner_presence import verified_code_owner

            if not verified_code_owner(session_id):
                return None
        root = PROJECT_ROOT
        if (root.is_absolute() and root != Path("/") and root.resolve(strict=True) == root
                and operator_channel.server_read_allowed(session_id)):
            note_gate("prompt_allowed" if for_prompt else "dispatch_allowed")
            return root
        note_gate("root_or_operator")
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning("PTC project binding unavailable (%s)", type(exc).__name__)
        return None
    return None


def command(args: dict, root: Path | None) -> str | None:
    from core.services.parallel_shell_reads import read_directory

    path = args.get("path")
    if (root is None or not isinstance(path, str) or len(path) > 4000
            or not re.fullmatch(r"/[A-Za-z0-9_./+@-]+", path)):
        return None
    op = args.get("op")
    if op in ("head", "tail") and args.keys() <= {"op", "path", "lines"}:
        count = args.get("lines", 20)
        if type(count) is not int or not 1 <= count <= 500:
            return None
        cmd = f"{op} -n {count} {path}"
    elif op in ("lines", "bytes") and args.keys() == {"op", "path"}:
        cmd = f"wc {'-l' if op == 'lines' else '-c'} {path}"
    else:
        return None
    file = Path(path)
    try:
        if (".." in file.parts or not file.is_relative_to(root)
                or file.resolve(strict=True) != file or not file.is_file()):
            return None
    except (OSError, RuntimeError):  # A missing file or circular link is not a readable project file.
        return None
    return cmd if read_directory(cmd) == "" else None
