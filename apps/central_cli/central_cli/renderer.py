from __future__ import annotations

import json
from typing import Any

from rich.panel import Panel
from rich.table import Table
from rich.console import Group

_STATUS_COLOR = {"green": "green", "yellow": "yellow", "red": "red"}


def render_status(data: dict) -> Panel:
    status = str(data.get("status") or "?")
    breakers = data.get("open_breakers") or []
    incidents = data.get("incidents") or []
    tbl = Table(show_header=True, header_style="bold cyan")
    tbl.add_column("sev"); tbl.add_column("cluster/nerve"); tbl.add_column("besked")
    for i in incidents[:50]:
        tbl.add_row(str(i.get("severity") or ""),
                    f"{i.get('cluster')}/{i.get('nerve')}",
                    str(i.get("message") or "")[:80])
    head = f"[bold]STATUS:[/bold] {status}  |  breakers: {len(breakers)}  |  incidents: {len(incidents)}"
    return Panel(Group(head, tbl), title="◈ CENTRAL", border_style=_STATUS_COLOR.get(status, "cyan"))


def render_generic(data: Any) -> Panel:
    return Panel(json.dumps(data, indent=2, ensure_ascii=False, default=str), title="output", border_style="cyan")


def _fmt_age(seconds: Any) -> str:
    if not isinstance(seconds, (int, float)):
        return "umålt"
    if seconds < 90:
        return f"{int(seconds)} s"
    if seconds < 5400:
        return f"{int(seconds // 60)} min"
    return f"{seconds / 3600:.1f} t"


def render_continuity(data: dict) -> Panel:
    """Continuity-v1: kilder med alder, huller, løfter, udeladt, levering og tid. Umålt vises som «umålt»."""
    status = str(data.get("status") or "?")
    if status != "ok":
        reason = str(data.get("reason") or "")
        return Panel(f"status: {status}" + (f" ({reason})" if reason else ""), title="◈ KONTINUITET",
                     border_style="yellow")
    cov = data.get("coverage") or {}
    delivery = data.get("pending_delivery") or {}
    local = data.get("local_response") or {}
    handoff = (data.get("sections") or {}).get("handoff") or {}
    tbl = Table(show_header=True, header_style="bold cyan")
    tbl.add_column("kilde"); tbl.add_column("seneste gode"); tbl.add_column("alder"); tbl.add_column("tændt")
    for s in data.get("sources") or []:
        tbl.add_row(str(s.get("source")), str(s.get("last_good") or "ingen god opdatering"),
                    _fmt_age(s.get("age_s")) if s.get("last_good") else "—",
                    "ja" if s.get("enabled") else "NEJ")
    deliv = ("umålt (jobbet har intet hjerteslag)" if delivery.get("measured") is False else
             f"ventende {delivery.get('pending')}, tabt {delivery.get('lost')}, "
             f"{'NEDSAT' if delivery.get('degraded') else 'ok'}"
             f"{' — FORÆLDET (jobbet står stille)' if delivery.get('stale') else ''}")
    job = data.get("runtime") or {}
    if job.get("measured") is False or not job:
        job_line = "job: umålt (aldrig kørt, eller intet hjerteslag)"
    else:
        job_line = (f"job: {job.get('status')}, sidste tick for {_fmt_age(job.get('age_s'))} siden, "
                    f"{job.get('ticks')} tick siden start"
                    f"{', FEJL ' + str(job.get('error')) if job.get('error') else ''}"
                    f"{' — STÅR STILLE' if job.get('stale') else ''}")
    time_info = data.get("time") or {}
    time_line = "umålt" if time_info.get("measured") is False else f"{time_info.get('n')} forsøg, størst: {time_info.get('largest')}"
    eps = data.get("episodes") or {}
    recent = eps.get("recent") or []
    ep_line = (f"episoder: {eps.get('open', 0)} åbne, {eps.get('closed', 0)} lukkede"
               + ("".join(f"\n  · {e.get('subject')}: {'ÅBEN siden ' + str(e.get('opened_at')) if not e.get('closed_at') else str(e.get('opened_at')) + ' → ' + str(e.get('closed_at'))}"
                          for e in recent)))
    lines = [
        f"revision {data.get('revision')} · alder {_fmt_age(data.get('age_s'))}",
        f"huller: {cov.get('gaps')} (åbne {cov.get('open')}) · løfter: {len(data.get('obligations') or [])} · "
        f"udeladte grupper: {(data.get('omitted') or {}).get('optional_groups')}",
        ep_line,
        job_line,
        f"levering: {deliv}",
        f"handoff-blok: {'til' if handoff.get('on') else 'fra'}{'' if handoff.get('on') else ' (' + str(handoff.get('reason')) + ')'}"
        f" · lokalt svar: {'ja' if local.get('available') else 'nej (' + str(local.get('reason')) + ')'}",
        f"tid: {time_line}",
    ]
    return Panel(Group("\n".join(lines), tbl), title="◈ KONTINUITET", border_style="cyan")


def render_for(verb: str, data: Any) -> Panel:
    """Vælg renderer pr. kommando; alt ukendt falder tilbage til den generiske."""
    if verb in ("status", "realtime") and isinstance(data, dict):
        return render_status(data)
    if verb == "continuity-v1" and isinstance(data, dict):
        return render_continuity(data)
    return render_generic(data)
