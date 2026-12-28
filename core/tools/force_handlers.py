"""Force-handlere — værktøjer der kører EFTER et menneske har godkendt.

Boy Scout-udtrækning (7/9-2026) fra `core/tools/simple_tools.py` (2.267 linjer).
Samlet her fordi de deler ét ansvar: at køre præcis det kald brugeren sagde ja
til, uden at spørge igen.

`execute_tool_force` slår op i `_FORCE_HANDLERS` FØRST og falder ellers tilbage
til den normale handler — med de OPRINDELIGE argumenter. Mangler en handler
her, rammer et godkendt kald derfor sin egen approval-gren igen og svarer
`approval_needed` på ny, i ring. Godkendelsen kom frem; handlingen skete
aldrig. Invarianten er låst i `tests/test_approval_har_force_handler.py`.

**Force betyder «spring GODKENDELSEN over» — ikke «spring sikkerheden over».**
Blokerede stier og blokerede kommandoer stoppes stadig, før flaget læses.

Ejer-godkendelse er en ANDEN ting end trust: se `owner_approval.py`. Denne fil
kaldes både af `resolve_pending_approval` (et menneske har klikket) og af
autonome runs (ingen har). De to må ikke kunne forveksles.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from core.tools.file_tools_exec import _exec_edit_file, _exec_write_file
# Alias-import, ikke et lokalt navn. Udskillelsen glemte den foerst, og
# `write_file`/`edit_file` faldt med «name '_guard_py_escapes' is not defined»
# — praecis den fejl der engang braekkede .py-skrivning i syv uger, og som
# simple_tools.py:596 allerede baerer en advarsel om.
from core.tools.py_source_guard import guard_py_escapes as _guard_py_escapes
from core.tools.load_more_tools import _tool_load_more_tools
from core.tools.phone_adb import PHONE_ADB_FORCE_HANDLERS as _PHONE_ADB_FORCE_HANDLERS
from core.tools.simple_tools_native import (
    _exec_calendar_create_event,
    _exec_docs_append,
    _exec_docs_create,
    _exec_gmail_send,
    _exec_sheets_create,
    _exec_sheets_write,
    _exec_slides_create,
)
from core.tools.simple_tools_operator import (
    _exec_operator_browser_evaluate,
    _exec_operator_edit_file,
    _exec_operator_kill_process,
    _exec_operator_launch_app,
    _exec_operator_open_url,
    _exec_operator_record_audio,
    _exec_operator_write_file,
)


def _exec_operator_bash(args: dict[str, Any]) -> dict[str, Any]:
    """Sen import: simple_tools_operator traekker paa broen, som traekker paa
    simple_tools. En import paa modulniveau ville lukke en cirkel.

    RETTET 23/10-2026: facaden pegede paa ``operator_bash_session``, som kun
    har ``_exec_operator_bash_session_*`` — aldrig ``_exec_operator_bash``.
    Hvert ``operator_bash``-kald gennem force-stien døde derfor med
    «cannot import name '_exec_operator_bash'». Funktionen bor i
    ``simple_tools_operator`` (linje 679), som er det modul der dispatcher
    til broen.
    """
    from core.tools.simple_tools_operator import _exec_operator_bash as _impl
    return _impl(args)


def _exec_bash(args: dict[str, Any]) -> dict[str, Any]:
    """Facade → ``simple_tools._exec_bash`` (honorér test-patch-søm).

    Slås op paa `simple_tools` frem for at importeres direkte fra
    `simple_tools_web`, saa en `monkeypatch.setattr(simple_tools, "_exec_bash",
    ...)` stadig virker. Udskillelsen flyttede ellers soemmet, og to tests
    faldt — samme konvention som `simple_tools_operator` bruger.
    """
    from core.tools import simple_tools
    return simple_tools._exec_bash(args)


def _canonicalize_workspace_target(target: Path) -> tuple[Path, str | None]:
    """Sen import: bor i simple_tools, som importerer DENNE fil. En import paa
    modulniveau ville lukke cirklen."""
    from core.tools.simple_tools import _canonicalize_workspace_target as _impl
    return _impl(target)


def _force_write_file(args: dict[str, Any]) -> dict[str, Any]:
    """Write file bypassing approval (blocked paths still blocked)."""
    path = str(args.get("path") or "").strip()
    content = str(args.get("content") or "")
    if not path:
        return {"error": "path is required", "status": "error"}
    content, _esc_note = _guard_py_escapes(content, path)
    target = Path(path).expanduser().resolve()
    target, redirected_from = _canonicalize_workspace_target(target)
    # `blocked_only=True` returnerede GROENT foer laes-foer-skriv-linjen i
    # `gate_execution._decide`. Maalt 29/10-2026: synlige og autonome koersler
    # gaar gennem DENNE handler (simple_tool_executor, force=True), saa
    # read-before-write-vagten var teater i den eneste vej der taeller — den
    # blokerede kun den vej ingen brugte. Filens egen docstring siger det
    # allerede: force springer GODKENDELSEN over, ikke sikkerheden.
    #
    # `approval` ignoreres fortsat med vilje (det er hele pointen med force);
    # kun `blocked` og `guard_blocked` stopper skrivningen.
    from core.services.gate_execution import check_file as _check_file
    _sid = str(args.get("_runtime_session_id") or args.get("_session_id") or "default")
    _ec = _check_file(str(target), session_id=_sid, kind="write", require_read_on_approval=True)
    if _ec.classification == "blocked":
        return {"error": f"Write blocked for safety: {path}", "status": "blocked"}
    if _ec.classification == "guard_blocked":
        return {"status": "guard_blocked", "error": _ec.reason}
    target.parent.mkdir(parents=True, exist_ok=True)
    from core.tools.file_tools_exec import _safe_readback, _ws_write_text
    _ws_write_text(target, content)
    result = {"status": "ok", "path": str(target), "size": len(content)}
    # Read-back fra disken (17/11-2026). Maalt: 2.088 af 2.192 fil-skrivninger
    # paa syv doegn gik gennem DENNE handler — saa `_exec_write_file`s readback
    # naaede kun de 4,7 %, og R2-gaten talte resten som uverificerede selv om
    # skrivningen var sket. Samme semantik som der: `readback` siger om disken
    # indeholder PRAECIS det vi skrev, og en fil der ikke kan laeses tilbage
    # giver False — det er det aerlige svar, ikke en tavs udeladelse.
    result["readback"] = (_safe_readback(target) == content)
    if redirected_from:
        result["redirected_from"] = redirected_from
        result["note"] = f"Path redirected to canonical workspace location: {target}"
    if _esc_note:
        result["escape_guard"] = _esc_note
    return result


def _force_edit_file(args: dict[str, Any]) -> dict[str, Any]:
    """Edit file bypassing approval (blocked paths still blocked)."""
    path = str(args.get("path") or "").strip()
    old_text = str(args.get("old_text") or "")
    new_text = str(args.get("new_text") or "")
    if not path or not old_text:
        return {"error": "path and old_text are required", "status": "error"}
    target = Path(path).expanduser().resolve()
    target, redirected_from = _canonicalize_workspace_target(target)
    # Samme hul som `_force_write_file`: `blocked_only=True` sprang
    # laes-foer-skriv over. Se begrundelsen der. `edit_file` er det hyppigste
    # fil-vaerktoej (2.229 kald mod 444 for write_file siden 15/10-2026), saa
    # det er praecis her hullet var dyrest.
    from core.services.gate_execution import check_file as _check_file
    _sid = str(args.get("_runtime_session_id") or args.get("_session_id") or "default")
    _ec = _check_file(str(target), session_id=_sid, kind="edit", require_read_on_approval=True)
    if _ec.classification == "blocked":
        return {"error": f"Edit blocked for safety: {path}", "status": "blocked"}
    if _ec.classification == "guard_blocked":
        return {"status": "guard_blocked", "error": _ec.reason}
    from core.tools.file_tools_exec import (
        _safe_readback, _ws_read_text, _ws_write_text, _ws_path_exists,
    )
    if not _ws_path_exists(target):
        return {"error": f"File not found: {path}", "status": "error"}
    content = _ws_read_text(target) or ""
    if old_text not in content:
        return {"error": "old_text not found in file", "status": "error"}
    new_content = content.replace(old_text, new_text, 1)
    new_content, _esc_note = _guard_py_escapes(new_content, str(target))
    _ws_write_text(target, new_content)
    result = {"status": "ok", "path": str(target), "replacements": 1}
    # Read-back (17/11-2026): se begrundelsen i `_force_write_file`. En edit er
    # en DELVIS aendring, saa beviset er at det nye staar der — eller, ved en
    # sletning, at det gamle er væk. Kan filen ikke laeses tilbage, er svaret
    # False: en edit vi ikke kan se resultatet af er ikke verificeret.
    _fresh = _safe_readback(target)
    if _fresh is None:
        result["readback"] = False
    elif new_text:
        result["readback"] = new_text in _fresh
    else:
        result["readback"] = old_text not in _fresh
    if _esc_note:
        result["escape_guard"] = _esc_note
    if redirected_from:
        result["redirected_from"] = redirected_from
        result["note"] = f"Path redirected to canonical workspace location: {target}"
    return result


def _force_bash(args: dict[str, Any]) -> dict[str, Any]:
    """Kør bash uden godkendelses-prompt. Blokerede kommandoer stoppes stadig.

    Delegerer til `_exec_bash` (6/9-2026). Før var det en PARALLEL
    implementation: rå subprocess i PROJECT_ROOT, uden persistent shell, uden
    operator-kanal, uden bwrap-sandkasse, uden egress-observation og uden at
    bevare det fulde output til tool-result-storen.

    Det betød at autonome runs kørte en ANDEN bash end synlige ture. Alt hvad
    der blev bygget på `_exec_bash` — og der er kommet meget til — gjaldt
    halvdelen af systemet. En kommando kunne opføre sig forskelligt alt efter
    hvem der kaldte den, hvilket er den slags dobbelt sandhed huset ellers har
    en regel imod.

    Delegeringen følger samme mønster som operator-force-handlerne nedenfor:
    ét flag der springer GODKENDELSEN over, og kun den. Gaten for blokerede og
    guard-blokerede kommandoer sidder før flaget læses.
    """
    command = str(args.get("command") or "").strip()
    if not command:
        return {"error": "command is required", "status": "error"}
    return _exec_bash({**args, "_runtime_trust_all": True})


# ── Force-handlers for operator tools ─────────────────────────────────────
# Kaldes af resolve_pending_approval efter brugeren har klikket Godkend i chat.
# Sætter _runtime_trust_all=True så exec-stubben springer approval_needed over
# og dispatcher direkte til bridge med skip_approval=True.


def _force_operator_bash(args: dict[str, Any]) -> dict[str, Any]:
    """Kør operator_bash direkte efter chat-godkendelse."""
    return _exec_operator_bash({**args, "_runtime_trust_all": True})


def _force_operator_open_url(args: dict[str, Any]) -> dict[str, Any]:
    """Åbn URL direkte efter chat-godkendelse."""
    return _exec_operator_open_url({**args, "_runtime_trust_all": True})


# Google-connectorens skrivende vaerktoejer. De havde SAMME fejl som
# phone_adb_shell: de beder om godkendelse og stod ikke i _FORCE_HANDLERS, saa
# en godkendelse faldt tilbage til den normale handler med de oprindelige
# argumenter og bad om godkendelse paa ny. Fundet 7/9-2026 af invarianten i
# tests/test_approval_har_force_handler.py, som blev skrevet til én fejl og
# afsloerede fire mere — alle fire er UDGAAENDE handlinger (en mail bliver
# sendt, en aftale oprettet), hvor «der skete ingenting» er svaert at se.


def _force_stripe_create_issuing_card(args: dict[str, Any]) -> dict[str, Any]:
    """Opret kortet EFTER at Bjørn har sagt ja. Uden denne ville godkendelsen
    løbe i ring — se filens hoved."""
    from core.tools.stripe_tools import _exec_stripe_create_issuing_card
    return _exec_stripe_create_issuing_card({**args, "_runtime_trust_all": True})


def _force_gmail_send(args: dict[str, Any]) -> dict[str, Any]:
    """Send mailen direkte efter chat-godkendelse."""
    return _exec_gmail_send({**args, "_runtime_trust_all": True})


def _force_calendar_create_event(args: dict[str, Any]) -> dict[str, Any]:
    """Opret begivenheden direkte efter chat-godkendelse."""
    return _exec_calendar_create_event({**args, "_runtime_trust_all": True})


def _force_docs_append(args: dict[str, Any]) -> dict[str, Any]:
    """Skriv i dokumentet direkte efter chat-godkendelse."""
    return _exec_docs_append({**args, "_runtime_trust_all": True})


def _force_sheets_write(args: dict[str, Any]) -> dict[str, Any]:
    """Skriv i regnearket direkte efter chat-godkendelse."""
    return _exec_sheets_write({**args, "_runtime_trust_all": True})


def _force_docs_create(args: dict[str, Any]) -> dict[str, Any]:
    """Opret dokumentet direkte efter chat-godkendelse."""
    return _exec_docs_create({**args, "_runtime_trust_all": True})


def _force_sheets_create(args: dict[str, Any]) -> dict[str, Any]:
    """Opret regnearket direkte efter chat-godkendelse."""
    return _exec_sheets_create({**args, "_runtime_trust_all": True})


def _force_slides_create(args: dict[str, Any]) -> dict[str, Any]:
    """Opret præsentationen direkte efter chat-godkendelse."""
    return _exec_slides_create({**args, "_runtime_trust_all": True})


def _force_operator_write_file(args: dict[str, Any]) -> dict[str, Any]:
    """Skriv filen paa operatoerens maskine direkte efter chat-godkendelse."""
    return _exec_operator_write_file({**args, "_runtime_trust_all": True})


def _force_operator_edit_file(args: dict[str, Any]) -> dict[str, Any]:
    """Redigér filen paa operatoerens maskine direkte efter chat-godkendelse."""
    return _exec_operator_edit_file({**args, "_runtime_trust_all": True})


def _force_operator_launch_app(args: dict[str, Any]) -> dict[str, Any]:
    """Start program direkte efter chat-godkendelse."""
    return _exec_operator_launch_app({**args, "_runtime_trust_all": True})


def _force_operator_browser_evaluate(args: dict[str, Any]) -> dict[str, Any]:
    """Kør browser-JavaScript direkte efter chat-godkendelse."""
    return _exec_operator_browser_evaluate({**args, "_runtime_trust_all": True})


def _force_operator_kill_process(args: dict[str, Any]) -> dict[str, Any]:
    """Afslut proces direkte efter chat-godkendelse."""
    return _exec_operator_kill_process({**args, "_runtime_trust_all": True})


def _force_operator_record_audio(args: dict[str, Any]) -> dict[str, Any]:
    """Optag lyd direkte efter chat-godkendelse."""
    return _exec_operator_record_audio({**args, "_runtime_trust_all": True})


_FORCE_HANDLERS: dict[str, Any] = {
    "write_file": _force_write_file,
    "edit_file": _force_edit_file,
    "bash": _force_bash,
    "load_more_tools": _tool_load_more_tools,
    # Operator-bridge tools — refaktoreret 2026-05-28 fra bridge.ts OS-dialoger
    # til inline chat-card approvals (samme mønster som bash/write_file/edit_file).
    "operator_bash": _force_operator_bash,
    "operator_open_url": _force_operator_open_url,
    "operator_launch_app": _force_operator_launch_app,
    # Tilfoejet 7/9 sammen med sti-gaten: uden dem loeb godkendelsen i ring.
    "operator_write_file": _force_operator_write_file,
    "operator_edit_file": _force_operator_edit_file,
    "operator_browser_evaluate": _force_operator_browser_evaluate,
    "operator_kill_process": _force_operator_kill_process,
    # Tilfoejet 9/9 sammen med godkendelsen: opretter et RIGTIGT betalingskort.
    "stripe_create_issuing_card": _force_stripe_create_issuing_card,
    "operator_record_audio": _force_operator_record_audio,
    # Telefonens ADB-vej. Uden dem loeb en godkendelse i ring: den normale
    # handler blev kaldt igen med de oprindelige argumenter og svarede
    # approval_needed paa ny.
    **_PHONE_ADB_FORCE_HANDLERS,
    "gmail_send": _force_gmail_send,
    "calendar_create_event": _force_calendar_create_event,
    "docs_append": _force_docs_append,
    "sheets_write": _force_sheets_write,
    "docs_create": _force_docs_create,
    "sheets_create": _force_sheets_create,
    "slides_create": _force_slides_create,
}
