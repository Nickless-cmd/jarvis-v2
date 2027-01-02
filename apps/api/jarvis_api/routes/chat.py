from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from core.services.chat_sessions import (
    append_chat_message,
    create_chat_session,
    delete_chat_session,
    get_chat_session,
    get_message_reasoning,
    get_message_tool_result,
    list_chat_sessions,
    rename_chat_session,
    session_version,
)
from core.services.attributed_git_commit import commit_with_attribution
from core.services.commit_attribution import CommitAttribution, new_manual_run_id
from core.services.run_stream_locator import active_locations, live_run_for_session
from core.services.visible_runs import (
    cancel_visible_run,
    resolve_pending_approval,
    start_visible_run,
)

router = APIRouter(prefix="/chat", tags=["chat"])

# ── Preview-panel: path-jailed fil-læsning (jarvis-desk) ──
_LANG_BY_EXT = {
    ".py": "python", ".ts": "typescript", ".tsx": "tsx", ".js": "javascript",
    ".json": "json", ".md": "markdown", ".css": "css", ".sh": "bash", ".txt": "text",
}


def _repo_root() -> Path:
    # chat.py: apps/api/jarvis_api/routes/ → fire niveauer op til repo-rod.
    return Path(__file__).resolve().parents[4]


def _allowed_roots(role: str, user_id: str) -> dict[str, Path]:
    """Navngivne server-side roots pr. rolle (spec file-tree-control 2026-06-15).

    owner: kodebasen (repo) + ~/.jarvis-v2/ + eget workspace.
    member/guest: KUN eget workspace (må ALDRIG browse repoet eller andres data).
    """
    from core.runtime.config import JARVIS_HOME
    from core.runtime.workspace_paths import workspace_dir
    # Eget workspace kræver bruger-kontekst. Owner-egen-session (ingen uid) har
    # ikke nødvendigvis en sat kontekst → spring workspace over hvis uresolverbart.
    ws: Path | None = None
    try:
        ws = workspace_dir(user_id or None).resolve()
    except Exception:
        ws = None
    if (role or "").lower() == "owner":
        roots = {
            "repo": _repo_root().resolve(),
            "jarvis-v2": Path(JARVIS_HOME).resolve(),
        }
        if ws is not None:
            roots["workspace"] = ws
        return roots
    return {"workspace": ws} if ws is not None else {}


def _resolve_role(uid: str) -> str:
    """Rolle for request-brugeren. Ingen uid = owner-egen-session (default)."""
    if not uid:
        return "owner"
    try:
        from core.identity.users import find_user_by_discord_id
        u = find_user_by_discord_id(uid)
        return (getattr(u, "role", "") or "guest") if u else "guest"
    except Exception:
        return "guest"



def _kode_tilladt() -> bool:
    from core.identity.kode_adgang import kode_tilladt
    return kode_tilladt()


def _kraev_kode() -> None:
    """403 hvis enheds-reglen er tændt og enheden ikke er tilføjet i desk.

    Bevidst UDEN session-undtagelse (22/12-2026): fil-træ, workspace-skift og tilladelsestilstand er
    kontrolplan over maskinen og kræver en registreret enhed. Kun selve code-samtalen i en delt session
    åbnes (`kode_adgang.kode_tilladt(session_id)`, kaldt fra stream-ruten).
    """
    from core.identity.kode_adgang import KODE_NAEGTET
    if not _kode_tilladt():
        raise HTTPException(status_code=403, detail=KODE_NAEGTET)


#: Klienter der ser HELE session-listen. Desk er den centrale flade hvor
#: enheder godkendes, og `cli` kører i containeren. Alt andet — PWA (`web`),
#: mobil, og kald uden header — ser kun det brugeren selv har gjort synligt.
#: Standarden er «intet», så en glemt header lukker ned frem for op.
_KLIENTER_MED_FULD_OVERSIGT = ("desk", "cli")


def _klient_ser_alt(request: Request | None) -> bool:
    """Er dette en klient der må se alle sessioner?"""
    klient = ""
    if request is not None:
        klient = str(request.headers.get("x-jarvis-klient") or "").strip().lower()
    return klient in _KLIENTER_MED_FULD_OVERSIGT


def _kraev_remote_synlig(session_id: str, request: Request | None) -> None:
    """404 når KODE-sessionen ikke er delt og klienten står uden for Desk.

    404 og ikke 403: en klient uden for huset skal ikke kunne bruge fejlkoden
    til at afgøre om samtalen findes overhovedet.

    Gælder KUN kode-sessioner (Bjørn 5/12-2026). Chat-sessioner er altid
    synlige i alle klienter, så en gate her ville give 404 på netop de
    samtaler listen stadig viser.
    """
    if _klient_ser_alt(request):
        return
    from core.services.chat_sessions import session_kind, session_remote_visible
    if session_kind(session_id) != "code":
        return
    if session_remote_visible(session_id):
        return
    raise HTTPException(status_code=404, detail="Chat session not found")


def _kraev_adgang(session_id: str) -> None:
    """403 hvis brugeren ikke må røre samtalen — se `core.identity.session_access`."""
    from apps.api.jarvis_api.routes.chat_session_view import kraev_adgang
    kraev_adgang(session_id)


def _resolve_tool_scope(session_id: str, requested: str) -> str:
    """Ét scope pr. session — se `core.services.session_tool_scope`.

    Denne rute sender ``""`` (ubegrænset) for ejeren, mens v2-ruten udleder
    chat/code. Uden en fast værdi pr. session skifter værktøjssættet midt i en
    samtale, og så er hele præfikset koldt hver gang. Self-safe: en fejl her
    må ikke koste turen dens værktøjer, så det kaldte scope returneres uændret.
    """
    try:
        from core.services.session_tool_scope import resolve_scope
        return resolve_scope(session_id, requested)
    except Exception:
        return requested

@router.get("/file")
async def chat_read_file(
    path: str = Query(...), root: str = "", kind: str = "container",
) -> dict:
    """Læs en fil til preview-panelet. `root` er det navngivne server-root (owner:
    repo/jarvis-v2/workspace, member: workspace); `path` er rel inde i det root.
    Workstation: `root` = trusted folder (absolut), `path` = rel. Blokerende fs/bro-
    kald offloades til tråd (--workers 1 frys-fælde)."""
    import asyncio
    from core.identity.workspace_context import current_user_id
    uid = current_user_id() or ""
    role = _resolve_role(uid)
    return await asyncio.to_thread(_read_file_sync, path, root, kind, role, uid)


def _read_file_sync(
    path: str, root: str, kind: str, role: str = "owner", uid: str = "",
) -> dict:
    """Container: navngivne rolle-scopede roots, path-jailed. Workstation: via broen."""
    _kraev_kode()  # enheds-reglen: kode-panelet er code mode (19/9-2026)
    if kind == "workstation":
        full = (root.rstrip("/") + "/" + path) if root else path
        res = _operator_exec("operator_read_file", {"path": full, "_user_id": uid})
        if res.get("status") != "ok":
            raise HTTPException(status_code=502, detail=str(res.get("error") or res.get("reason") or "operator-read fejlede"))
        # _run_operator_async pakker bro-svaret i {"status","result"}.
        # operator_read_file_async returnerer filindholdet som ren streng.
        content = str(res.get("result") if res.get("result") is not None else "")
        ext = ("." + full.rsplit(".", 1)[-1]) if "." in full.rsplit("/", 1)[-1] else ""
        return {"path": full, "content": content, "language": _LANG_BY_EXT.get(ext, "text")}

    roots = _allowed_roots(role, uid)
    base = roots.get(root)
    if base is None:
        raise HTTPException(status_code=403, detail=f"root '{root}' ikke tilladt for rollen")
    candidate = (base / path).resolve()
    if not str(candidate).startswith(str(base)):
        raise HTTPException(status_code=403, detail="path uden for jail")
    if not candidate.is_file():
        raise HTTPException(status_code=404, detail="ikke fundet")
    content = candidate.read_text(encoding="utf-8", errors="replace")
    return {"path": path, "content": content, "language": _LANG_BY_EXT.get(candidate.suffix, "text")}


class _FileWriteBody(BaseModel):
    root: str = ""
    path: str
    content: str
    kind: str = "container"


@router.post("/file")
async def chat_write_file(body: _FileWriteBody) -> dict:
    """Gem en redigeret fil fra in-app editoren (code mode). Rolle-scopet + jailet
    som GET; container skriver direkte (owner: repo/jarvis-v2/workspace, member:
    workspace), workstation via operator-broen. Blokerende I/O → to_thread."""
    _kraev_kode()  # enheds-reglen: kode-panelet er code mode (19/9-2026)
    import asyncio
    from core.identity.workspace_context import current_user_id
    uid = current_user_id() or ""
    role = _resolve_role(uid)
    return await asyncio.to_thread(
        _write_file_sync, body.path, body.root, body.content, body.kind, role, uid,
    )


def _write_file_sync(
    path: str, root: str, content: str, kind: str, role: str = "owner", uid: str = "",
) -> dict:
    if kind == "workstation":
        full = (root.rstrip("/") + "/" + path) if root else path
        res = _operator_exec("operator_write_file", {"path": full, "content": content, "force": True, "_user_id": uid})
        if res.get("status") != "ok":
            raise HTTPException(status_code=502, detail=str(res.get("error") or "operator-write fejlede"))
        return {"status": "ok", "path": full}

    roots = _allowed_roots(role, uid)
    base = roots.get(root)
    if base is None:
        raise HTTPException(status_code=403, detail=f"root '{root}' ikke tilladt for rollen")
    candidate = (base / path).resolve()
    if not str(candidate).startswith(str(base)):
        raise HTTPException(status_code=403, detail="path uden for jail")
    candidate.parent.mkdir(parents=True, exist_ok=True)
    candidate.write_text(content, encoding="utf-8")
    return {"status": "ok", "path": path}


@router.get("/active-file")
async def chat_active_file() -> dict:
    """Live: den sti Jarvis senest læste/skrev (file-tree live-highlight). Desk
    poller dette når fil-træet er åbent og markerer filen. Pr. bruger."""
    import asyncio
    from core.identity.workspace_context import current_user_id
    uid = current_user_id() or "owner"
    rec = await asyncio.to_thread(_active_file_sync, uid)
    return rec or {"path": "", "op": "", "ts": None}


def _active_file_sync(uid: str) -> dict | None:
    from core.services.active_file_store import get_active_file
    return get_active_file(uid)


class _OpenExternalBody(BaseModel):
    root: str = ""
    path: str
    kind: str = "container"


@router.post("/open-external")
async def chat_open_external(body: _OpenExternalBody) -> dict:
    """"Åbn i editor" for workstation-filer: åbn i brugerens lokale OS-editor via
    xdg-open over operator-broen. Container håndteres af in-app editoren i stedet."""
    import asyncio
    from core.identity.workspace_context import current_user_id
    uid = current_user_id() or ""
    role = _resolve_role(uid)
    return await asyncio.to_thread(_open_external_sync, body.path, body.root, body.kind, role, uid)


def _open_external_sync(
    path: str, root: str, kind: str, role: str = "owner", uid: str = "",
) -> dict:
    import shlex
    if kind != "workstation":
        raise HTTPException(status_code=400, detail="open-external er kun for workstation (container bruger in-app editor)")
    full = (root.rstrip("/") + "/" + path) if root else path
    res = _operator_exec("operator_bash", {"command": f"xdg-open {shlex.quote(full)}", "_user_id": uid})
    if res.get("status") != "ok":
        raise HTTPException(status_code=502, detail=str(res.get("error") or "xdg-open fejlede"))
    return {"status": "ok", "path": full}


class _CommitMsgBody(BaseModel):
    root: str = ""
    path: str
    content: str
    kind: str = "container"


def _file_diff_sync(root: str, path: str, new_content: str, role: str, uid: str) -> tuple[str, int, int, bool]:
    """Unified diff (gammelt indhold vs. nyt) for en jailet container-fil.
    Returnerer (diff_tekst, added, removed, er_ny_fil)."""
    import difflib
    roots = _allowed_roots(role, uid)
    base = roots.get(root)
    if base is None:
        raise HTTPException(status_code=403, detail=f"root '{root}' ikke tilladt for rollen")
    candidate = (base / path).resolve()
    if not str(candidate).startswith(str(base)):
        raise HTTPException(status_code=403, detail="path uden for jail")
    is_new = not candidate.is_file()
    old = "" if is_new else candidate.read_text(encoding="utf-8", errors="replace")
    diff_lines = list(difflib.unified_diff(old.splitlines(), new_content.splitlines(), lineterm="", n=2))
    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    return "\n".join(diff_lines[:240]), added, removed, is_new


@router.post("/file/commit-message")
async def chat_commit_message(body: _CommitMsgBody) -> dict:
    """Auto-genereret (redigerbar) commit-besked til "Gem & commit". Bruger lokal
    ollama (privat-sikker — repo-kode må ALDRIG til fri/cloud-model) med en
    diff-template som fallback. Blokerende → to_thread."""
    _kraev_kode()  # enheds-reglen: kode-panelet er code mode (19/9-2026)
    import asyncio
    from core.identity.workspace_context import current_user_id
    uid = current_user_id() or ""
    role = _resolve_role(uid)
    return await asyncio.to_thread(_commit_message_sync, body.path, body.root, body.content, role, uid)


def _commit_message_sync(path: str, root: str, content: str, role: str, uid: str) -> dict:
    diff, added, removed, is_new = _file_diff_sync(root, path, content, role, uid)
    base_name = path.rsplit("/", 1)[-1]
    template = f"{'add' if is_new else 'update'} {base_name} (+{added} −{removed})"
    if not diff.strip():
        return {"message": template, "auto": True}
    try:
        from core.memory.inner_llm_enrichment import (
            _resolve_ollama_fallback_target, _call_ollama_chat,
        )
        tgt = _resolve_ollama_fallback_target()
        if tgt and tgt.get("model"):
            sys = (
                "Du skriver KORTE git commit-beskeder på dansk i imperativ, ÉN linje, "
                "under 72 tegn, ingen anførselstegn eller punktum. Svar KUN med beskeden."
            )
            usr = f"Fil: {path}\nÆndringer (unified diff):\n{diff[:3000]}"
            txt = _call_ollama_chat(
                model=str(tgt.get("model") or ""), base_url=str(tgt.get("base_url") or ""),
                system_prompt=sys, user_message=usr, timeout=8,
            )
            if txt:
                msg = txt.strip().splitlines()[0].strip().strip('"').strip()[:120]
                if msg:
                    return {"message": msg, "auto": True}
    except Exception:
        pass
    return {"message": template, "auto": True}


class _CommitBody(BaseModel):
    root: str = ""
    path: str
    content: str
    message: str
    kind: str = "container"


@router.post("/file/commit")
async def chat_commit_file(body: _CommitBody) -> dict:
    """"Gem & commit": skriv filen + git add/commit på den AKTUELLE branch (ingen
    push). KUN repo-root (git findes kun der) og OWNER. Blokerende → to_thread."""
    _kraev_kode()  # enheds-reglen: kode-panelet er code mode (19/9-2026)
    import asyncio
    from core.identity.workspace_context import current_user_id
    uid = current_user_id() or ""
    if uid:
        from core.identity.users import find_user_by_discord_id
        u = find_user_by_discord_id(str(uid))
        if not u or getattr(u, "role", "") != "owner":
            raise HTTPException(status_code=403, detail="owner only")
    role = _resolve_role(uid)
    return await asyncio.to_thread(_commit_file_sync, body.path, body.root, body.content, body.message, role, uid)


def _commit_file_sync(path: str, root: str, content: str, message: str, role: str, uid: str) -> dict:
    import subprocess
    if root != "repo":
        raise HTTPException(status_code=400, detail="commit kun for repo-root (git findes kun der)")
    roots = _allowed_roots(role, uid)
    base = roots.get("repo")
    if base is None:
        raise HTTPException(status_code=403, detail="repo ikke tilladt for rollen")
    candidate = (base / path).resolve()
    if not str(candidate).startswith(str(base)):
        raise HTTPException(status_code=403, detail="path uden for jail")
    candidate.parent.mkdir(parents=True, exist_ok=True)
    candidate.write_text(content, encoding="utf-8")
    repo = str(base)
    msg = (message or "").strip() or f"update {path}"

    def _git(*a: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True, timeout=20)

    add = _git("add", "--", path)
    if add.returncode != 0:
        raise HTTPException(status_code=500, detail=f"git add fejlede: {add.stderr[:200]}")
    cm = commit_with_attribution(
        repo=base,
        message=msg,
        attribution=CommitAttribution(
            actor="bjorn",
            actor_type="human",
            run_id=new_manual_run_id(),
            session_id="none",
            origin="interactive",
            approved_by="bjorn",
        ),
        paths=(path,),
        timeout=20,
    )
    if cm.returncode != 0:
        out = (cm.stdout or "") + (cm.stderr or "")
        if "nothing to commit" in out or "no changes added" in out:
            return {"status": "nochange", "message": msg}
        raise HTTPException(status_code=500, detail=f"git commit fejlede: {out[:200]}")
    sha = (cm.sha or "")[:12]
    return {"status": "ok", "sha": sha, "message": msg}


class _CommitAllBody(BaseModel):
    target: dict = {"kind": "container", "root": "repo"}
    message: str = ""


class _CreatePrBody(BaseModel):
    target: dict = {"kind": "container", "root": "repo"}
    title: str = ""
    body: str = ""


def _owner_repo_base(root: str) -> Path:
    """Validér owner + repo-root og returnér repo-stien. Deler vagt-logik med
    commit-file: KUN owner, KUN repo-root (git findes der)."""
    from core.identity.workspace_context import current_user_id
    uid = current_user_id() or ""
    if uid:
        from core.identity.users import find_user_by_discord_id
        u = find_user_by_discord_id(str(uid))
        if not u or getattr(u, "role", "") != "owner":
            raise HTTPException(status_code=403, detail="owner only")
    if root != "repo":
        raise HTTPException(status_code=400, detail="kun repo-root (git findes der)")
    base = _allowed_roots(_resolve_role(uid), uid).get("repo")
    if base is None:
        raise HTTPException(status_code=403, detail="repo ikke tilladt for rollen")
    return base


def _git_target_uid(target: dict) -> tuple[str, str]:
    """Validér target + returnér (container_repo_sti, uid). Rolle-gate:
    container → owner-only (server-repo); workstation → ejeren af broen (uid)."""
    from core.identity.workspace_context import current_user_id
    uid = current_user_id() or ""
    if (target or {}).get("kind") == "container":
        base = _owner_repo_base("repo")  # owner-gate + repo-sti
        return (str(base), uid)
    return ("", uid)  # workstation: git_actions bruger target.root via broen


@router.post("/git/commit-all")
async def chat_commit_all(body: _CommitAllBody) -> dict:
    """Commit ALLE ændringer (git add -A + commit). Rolle-aware: container=owner+
    server-repo (subprocess), workstation=brugerens bro. Blokerende → to_thread."""
    import asyncio
    from core.services import git_actions
    repo, uid = _git_target_uid(body.target)
    return await asyncio.to_thread(git_actions.commit_all, body.target, repo, uid, body.message)


@router.post("/git/create-pr")
async def chat_create_pr(body: _CreatePrBody) -> dict:
    """Opret pull request: commit → branch (hvis på default) → push → PR via
    GitHub-OAuth-API (primært) ellers gh CLI. Rolle-aware. Blokerende → to_thread.

    BEMÆRK: udadvendt handling — kaldes KUN når brugeren selv trykker på knappen
    i appen (per-handling-godkendelse)."""
    import asyncio
    from core.services import git_actions
    repo, uid = _git_target_uid(body.target)
    return await asyncio.to_thread(git_actions.create_pr, body.target, repo, uid, body.title, body.body)


def _operator_exec(name: str, args: dict) -> dict:
    """Kør et operator-tool via simple_tools (router'er til brugerens bridge).
    Seam til test-mock (workstation fil-træ)."""
    from core.tools.simple_tools import execute_tool
    return execute_tool(name, args) or {}


class SessionWorkspaceRequest(BaseModel):
    # "container" = navngiven server-root, "workstation" = en mappe paa
    # brugerens egen computer (gennem broen).
    kind: str = "container"
    root: str = ""


class SessionPermissionRequest(BaseModel):
    # "ask" = spørg før et værktøj muterer (godkendelses-kort),
    # "trust" = fuld adgang. Serveren er kilden; klienterne spejler.
    approval_mode: str = "ask"


# Compatibility exports: callers still import these names from chat.
from apps.api.jarvis_api.routes.chat_feedback import (
    MessageFeedbackRequest, MessageReactionRequest, chat_message_feedback,
    chat_session_feedback, chat_message_reaction, chat_session_reactions,
    router as feedback_router,
)
router.include_router(feedback_router)


@router.get("/approvals/pending")
def chat_pending_approval_any() -> dict:
    """Venter der et godkendelses-kort for MIG — uanset hvilken samtale?

    Session-udgaven nedenfor lukkede kun det halve hul. Bjørn 20/9-2026: «der
    ligger en jeg ikke kan få lov at se som skal godkendes, den holder hans
    run». Målt i det øjeblik: fire kort ventede, alle i en samtale desk ikke
    selv streamede — og desk spurgte kun om sin egen arbejdende session.

    Et kort hører til en EJER, ikke til det vindue der tilfældigvis er åbent.
    `session_id` følger med, så klienten kan sige hvor det kom fra.

    Tomt svar er et gyldigt svar. Kaster aldrig.
    """
    from core.services.tool_client_projection import _enabled as projection_enabled
    if projection_enabled():
        from core.services.projected_approval_boundary import pending_status
        return pending_status()
    from core.identity.workspace_context import current_user_id
    try:
        from core.services.approval_runtime import pending_for_owner, udloeb_tid
        kort = pending_for_owner(current_user_id() or "")
    except Exception:
        # chat.py har ingen modul-logger; en opsamling der fejler skal svare
        # tomt frem for at vælte den samtale brugeren står i.
        kort = None
    if not kort:
        return {"approval": None}
    return {"approval": {
        "approval_id": str(kort.get("approval_id") or ""),
        "tool": str(kort.get("tool_name") or ""),
        "arguments": kort.get("arguments") or {},
        "run_id": str(kort.get("run_id") or ""),
        "session_id": str(kort.get("session_id") or ""),
        "created_at": str(kort.get("created_at") or ""),
        # Fristen følger med (25/10-2026): klienten skal kunne vise en
        # nedtælling OG rydde kortet når det udløber. Uden den stoppede
        # desk med at spørge så snart den HAVDE et kort, og et server-side
        # udløb blev aldrig opdaget — kortet hang til evig tid.
        "expires_at": udloeb_tid(kort),
    }}


@router.get("/sessions/{session_id}/pending-approval")
def chat_pending_approval(session_id: str) -> dict:
    """Venter der et godkendelses-kort i DENNE samtale?

    Desk får kortet som et live-event i streamen. Er streamen ikke forbundet
    netop da — en genforbindelse, et nyåbnet vindue, et svar der kørte videre
    efter en afbrydelse — ser den det aldrig, og Jarvis ser ud til at hænge
    mens kortet ligger på telefonen. Den her lader klienten spørge selv.

    Tomt svar er et gyldigt svar. Kaster aldrig.
    """
    from core.services.tool_client_projection import _enabled as projection_enabled
    if projection_enabled():
        from core.services.projected_approval_boundary import pending_status
        return pending_status(session_id)
    _kraev_adgang(session_id)
    try:
        from core.services.approval_runtime import pending_for_session
        kort = pending_for_session(session_id)
    except Exception:
        # chat.py har ingen modul-logger; en opsamling der fejler skal under
        # alle omstændigheder svare tomt frem for at vælte samtalen.
        kort = None
    if not kort:
        return {"approval": None}
    return {"approval": {
        "approval_id": str(kort.get("approval_id") or ""),
        "tool": str(kort.get("tool_name") or ""),
        "arguments": kort.get("arguments") or {},
        "run_id": str(kort.get("run_id") or ""),
        "created_at": str(kort.get("created_at") or ""),
    }}


@router.get("/messages/{message_id}/tool-result/{tool_use_id}")
def chat_message_tool_result(message_id: str, tool_use_id: str) -> dict:
    """Ét FULDT værktøjs-resultat — dovent, kun når nogen folder linjen ud.

    Blokken i samtalen bærer kun de første 2.000 tegn af et langt resultat
    (`_afkort_tool_resultater`), fordi hele samtalen sendes ved hver hentning:
    2.309 resultater vejede 5,7 MB, hvoraf 2,5 MB lå efter de første 2.000
    tegn. JSON-resultater afkortes aldrig, så «+N −M» og sammendraget står
    urørt.

    Adgangen går via beskedens EGEN samtale — ellers kunne man læse en andens
    værktøjs-output alene med et besked-id.
    """
    from core.runtime.db import connect
    with connect() as _c:
        _r = _c.execute(
            "SELECT session_id FROM chat_messages WHERE message_id = ?", (message_id,)
        ).fetchone()
    if _r:
        _kraev_adgang(str(_r[0]))
    indhold = get_message_tool_result(message_id, tool_use_id)
    if indhold is None:
        raise HTTPException(status_code=404, detail="kaldet findes ikke")
    from core.services.tool_client_projection import project_tool_result
    indhold = project_tool_result(indhold, "")
    return {"id": message_id, "tool_use_id": tool_use_id, "content": indhold, "chars": len(indhold)}


@router.get("/messages/{message_id}/reasoning")
def chat_message_reasoning(message_id: str) -> dict:
    """Den FULDE tankestrøm bag ét svar — dovent, kun når nogen beder om den.

    Tænke-blokken klienten får bærer bevidst kun HALEN (`text[-4000:]`), fordi
    `get_chat_session` sender hele sessionen ved hvert poll — og fuld
    ræsonnering er titusindvis af tegn pr. tur. Denne rute henter resten for
    ÉN besked, i det øjeblik en avanceret bruger folder linjen ud. Standard-
    klienten kalder den aldrig.

    Bjørns valg (12/9-2026): standarden er ChatGPT-agtig — kun halen — og
    hele strømmen er et tilvalg i indstillingerne.
    """
    # Tjekket går via beskedens EGEN samtale — ellers kunne man læse en
    # andens fulde tankestrøm alene med et besked-id (19/9-2026).
    from core.runtime.db import connect
    with connect() as _c:
        _r = _c.execute("SELECT session_id FROM chat_messages WHERE message_id = ?", (message_id,)).fetchone()
    if _r:
        _kraev_adgang(str(_r[0]))
    text = get_message_reasoning(message_id)
    if text is None:
        raise HTTPException(status_code=404, detail="beskeden findes ikke")
    return {"id": message_id, "reasoning": text, "chars": len(text)}


@router.get("/roots")
def chat_roots() -> dict:
    """Hvilke navngivne server-roots må denne bruger vælge imellem?

    Desk har listen hårdkodet i to konstanter (OWNER_ROOTS/MEMBER_ROOTS). Det
    virker dér, fordi den kender rollen — men en hårdkodet liste i hver klient
    er en liste der forfalder hver for sig. Rollen og rødderne bestemmes ét
    sted i forvejen (`_allowed_roots`); denne rute siger bare hvad den fandt.
    """
    from core.identity.workspace_context import current_user_id
    uid = current_user_id() or ""
    roots = _allowed_roots(_resolve_role(uid), uid)
    # Stien kommer MED: uden den kan klienten ikke vise hvad «repo» faktisk er,
    # og et valg man ikke kan se konsekvensen af er et gæt.
    return {"roots": [{"name": n, "path": str(p)} for n, p in roots.items()]}


@router.post("/sessions/{session_id}/workspace")
def chat_set_session_workspace(session_id: str, req: SessionWorkspaceRequest) -> dict:
    """Bind samtalen til et workspace — server-root eller mappe på egen computer.

    Desk gemmer sit valg i localStorage og sender det med hver stream; sessionen
    får det derfor først når man har skrevet noget. Telefonen skal kunne sætte
    det DIREKTE, så headeren kan vise hvor arbejdet foregår før første besked.
    """
    _kraev_kode()  # enheds-reglen: kode-panelet er code mode (19/9-2026)
    _kraev_adgang(session_id)  # 19/9-2026: «luk hullet i de gamle»
    art = (req.kind or "").strip().lower()
    if art not in ("container", "workstation"):
        raise HTTPException(status_code=400, detail="kind skal være container eller workstation")
    rod = (req.root or "").strip()
    if not rod:
        raise HTTPException(status_code=400, detail="root mangler")
    if art == "container":
        from core.identity.workspace_context import current_user_id
        uid = current_user_id() or ""
        if rod not in _allowed_roots(_resolve_role(uid), uid):
            # SAMME kontrol som fil-træet. Uden den kunne en klient binde
            # samtalen til et navn rollen ikke må browse, og først få 403 når
            # den prøvede at læse — altså et valg der ser ud til at lykkes.
            raise HTTPException(status_code=403, detail=f"root '{rod}' ikke tilladt for rollen")
    from core.services.chat_sessions import set_session_workspace
    set_session_workspace(session_id, kind=art, root=rod)
    return {"ok": True, "kind": art, "root": rod}


@router.delete("/sessions/{session_id}/workspace")
def chat_release_session_workspace(session_id: str) -> dict:
    """Løsn samtalen fra sit workspace — «Fjern projekt».

    Servicen kunne hele tiden skrive NULL: `set_session_workspace` tager
    `None` på BEGGE felter. Det var kun POST-ruten ovenfor der afviste tom
    root med 400 — så der fandtes en vej IND i et projekt og ingen vej UD
    igen. Valgte man en forkert mappe, sad man fast i den (Bjørn 29/9-2026).

    Projektet ER `workspace_root`; der er ingen tabel at slette en række i.
    At løsne samtalen er derfor præcis det samme som at fjerne den fra
    projektet, og panelets «Fjern projekt» kalder denne rute for hver samtale
    i gruppen.
    """
    _kraev_kode()  # enheds-reglen: kode-panelet er code mode (19/9-2026)
    _kraev_adgang(session_id)  # 19/9-2026: «luk hullet i de gamle»
    from core.services.chat_sessions import set_session_workspace
    set_session_workspace(session_id, kind=None, root=None)
    return {"ok": True, "kind": None, "root": None}


@router.get("/sessions/{session_id}/permission")
def chat_get_session_permission(session_id: str) -> dict:
    """Samtalens tilladelses-niveau — den ene sandhed begge klienter læser.

    Desk havde sit i localStorage og telefonen sit eget i SecureStore, så en
    tur startet fra den ene klient kørte med DENS valg mens den anden klient
    viste sit eget. Ingen af dem kunne se hvad der faktisk gjaldt — og et
    godkendelses-kort kunne ligge og vente uden at nogen ventede på det.

    Telefonen læser dette når samtalen åbnes, så dens composer-ikon arver
    desk'ens valg i stedet for at holde på sit eget.
    """
    _kraev_adgang(session_id)  # 19/9-2026: «luk hullet i de gamle»
    from core.services.session_permission import hent_permission
    return {"approval_mode": hent_permission(session_id)}


@router.post("/sessions/{session_id}/permission")
def chat_set_session_permission(session_id: str, req: SessionPermissionRequest) -> dict:
    """Sæt samtalens tilladelses-niveau. Skriver til serveren, ikke lokalt.

    Et kørende run beholder sin mode — `trust_all` låses ved run-start
    (`visible_runs.py`). Et skift gælder derfor fra NÆSTE tur, hvilket er det
    sikre: en tur må ikke kunne eskalere privilegier midtvejs.
    """
    _kraev_kode()  # enheds-reglen: fuld adgang er code mode (19/9-2026)
    _kraev_adgang(session_id)  # 19/9-2026: «luk hullet i de gamle»
    from core.services.session_permission import saet_permission
    ud = saet_permission(session_id, req.approval_mode)
    if ud.get("status") == "error":
        raise HTTPException(status_code=400, detail=ud.get("error") or "ugyldigt niveau")
    return ud


from .chat_git_routes import (
    router as _git_router, chat_tree, _tree_sync, _parse_git_status, _GIT_NONE,
    _bro_findes, _repo_og_vaert, _git_status_sync, chat_git_status, chat_git_branches,
    GitCheckoutRequest, chat_git_checkout, GitWorktreeRequest, chat_git_worktree,
)
router.include_router(_git_router)


class ChatStreamRequest(BaseModel):
    message: str = ""
    session_id: str = ""
    #: Klientens spor-id for TTFT-målingen (``tt_`` + base64url). Måledata-nøgle og intet andet: styrer ingen rettigheder, indgår ikke i
    #: deduplikeringen og sendes aldrig til udbyderen. Se core/services/turn_timeline.py.
    trace_id: str = ""
    voice_mode: bool = False  # Per turn only. Never grants Code or changes approval policy.
    attachment_ids: list[str] = []
    approval_mode: str = "ask"  # "ask" | "trust"
    # Thinking mode for reasoning-capable models (deepseek-v4-flash et al.).
    # "fast" = no thinking (intuitive answer)
    # "think" = default thinking (balanced)
    # "deep" = max reasoning effort (slowest, hardest problems)
    # Ignored for models that don't support thinking parameters.
    thinking_mode: str = "think"
    # Additive explicit research lane. The original message remains untouched.
    research_mode: bool = False
    #: Hvilken flade beskeden kom fra: "desk", "mobil", "discord". Tom =
    #: ukendt, og så opfører alt sig som før. Bruges til at sende et
    #: godkendelses-kort tilbage til DEN skærm han sidder ved.
    surface: str = ""
    # UI-mode: "chat" begrænser værktøjer til en samtale-allowlist; "code"
    # låser kode-tools op (tool_scope="code"). "" = ubegrænset (rolle-filter
    # gælder stadig). Sættes af jarvis-desk pr. mode.
    mode: str = ""
    # Server-authoritative collaboration mode. Honoured only when effective
    # tool scope is code; chat mode can never inherit the planning contract.
    plan_mode: bool = False
    # Code-mode workspace (hvor Jarvis' fil-tools arbejder).
    workspace_kind: str = ""   # "container" | "workstation" | ""
    workspace_root: str = ""
    # Rolle-bevidst model/provider-valg (2026-06-13). provider_choice er KUN
    # for owner ("deepseek"|"ollama"); members tvinges server-side til ollama.
    # model = konkret model-id (owner kan vælge enhver ollama-model); members
    # clampes til deepseek-v4-flash/pro:cloud ud fra om "pro" indgår.
    provider_choice: str = ""
    model: str = ""
    # Path B (server-owned code-lane transcript, LOCAL tool execution). When true AND
    # the run is in code scope, tool_calls are emitted to the jarvis-code client and
    # executed there (via the local_tool_broker) instead of server-side. Default OFF →
    # byte-identical to existing clients.
    local_tool_exec: bool = False
    # Brugerens aktivt valgte flade (kompakt reference; serververificeres, aldrig DOM).
    selected_surface: dict | None = None


from .chat_provider_routes import (
    early_router as _provider_early_router, late_router as _provider_late_router,
    SYNLIGE_BANER, _resolve_visible_target, _visible_capable_providers,
    _list_visible_providers_sync, _list_ollama_models_sync,
    chat_ollama_models, chat_visible_providers,
)
from .chat_terminal_routes import (
    router as _terminal_router, _TerminalRunBody, _terminal_run_sync, chat_terminal_run,
)

router.include_router(_provider_early_router)
router.include_router(_terminal_router)
router.include_router(_provider_late_router)


from .chat_session_routes import (
    early_router as _session_early_router, late_router as _session_late_router,
    ChatSessionCreateRequest, ChatSessionRenameRequest, ChatSessionFlagsRequest,
    RemoteVisibleRequest, chat_sessions, chat_search_sessions, chat_session_recovery,
    chat_cancel_active, chat_create_session, chat_get_remote_visible,
    chat_set_remote_visible, chat_session, chat_rename_session, chat_set_session_flags,
    chat_delete_session,
)
router.include_router(_session_early_router)

# Bevar de gamle importnavne; kontekst-ruterne har deres egen afgraensede enhed.
from .chat_context_usage import (
    router as _context_router, chat_context_info, chat_context_usage,
    _system_overhead_tokens, chat_compact_now, _CompactNowBody,
)
router.include_router(_context_router)


@router.get("/session-milestones")
async def chat_session_milestones(session_id: str = "") -> dict:
    """Milepæle (kapitler) til navigations-rail'en — som Claude Code's mark_chapter. Segmenterer
    samtalen i titlede kapitler ankret på user-beskeder, i stedet for ét anker pr. besked. Cached
    + cheap-lane; self-safe → tom liste ved fejl.

    Adgang: fail-closed (`maa_laese_session`) — milepælene er samtale-afledte data, så en
    fremmed eller ustemplet samtale giver tom liste, ikke 403 (rail'en skal ikke afsløre
    om et id findes)."""
    import asyncio

    if not session_id:
        return {"milestones": []}
    try:
        from core.identity.session_access import maa_laese_session
        if not maa_laese_session(session_id):
            return {"milestones": []}
        from core.services.session_milestones import get_session_milestones
        ms = await asyncio.to_thread(get_session_milestones, session_id)
        return {"milestones": ms or []}
    except Exception:
        return {"milestones": []}


@router.get("/model-context")
def chat_model_context(provider: str = "", model: str = "") -> dict:
    """Ægte context-ring pr. provider/model: modellens vindue + autocompact-punkt
    + det effektive loft (det første der rammer = min). Klienten bruger 'effective'
    som ring-nævner, så ringen er nøjagtig for HVER model (deepseek 1M vs et 64k-
    model fylder forskelligt)."""
    from core.runtime.settings import load_settings
    from core.services.model_context import model_context_window, effective_context_limit
    settings = load_settings()
    # Én sandhed for ringen og motoren: auto-compaction styres af attention-
    # budgettet. Den gamle context_compact_threshold_tokens er et legacy-
    # sikkerhedsloft og fik 80k-compaction til at se ud som 40 % af 200k.
    compact = int(getattr(settings, "context_attention_budget_tokens", 35_000) or 35_000)
    window = model_context_window(provider, model)
    effective = effective_context_limit(provider, model, compact)
    return {"window": window, "compact_at": compact, "effective": int(effective)}


router.include_router(_session_late_router)


@router.post("/stream")
async def chat_stream(request: ChatStreamRequest, http_request: Request = None) -> StreamingResponse:
    """Legacy/mobil chat-stream-endpoint (v1 SSE). Injicerer commit-enforcement-
    hint ved dirty state, validerer + persisterer bruger-beskeden (stamplet med
    workspace-user_id), håndterer attachment-kontekst, `!override`-kommandoer og
    identity-guard som legacy-SSE-kortslutninger, og starter ellers et
    visible-run streamet som text/event-stream."""
    # ── commit-enforcement-context-inject (Phase C-lite) ────────────────
    # Hvis session har dirty state med 3+ edits siden sidste commit, prepend
    # en hård system-besked til chat-konteksten. Jarvis ser den hver tur
    # indtil han committer. Ikke blokkerende — bare meget højlydt awareness.
    try:
        from core.services import shared_cache as _sc_ce
        from apps.api.jarvis_api.routes.chat import _git_status_sync as _gss_ce
        _sid_ce = str(request.session_id or "default")
        _cnt = _sc_ce.get("commit_enforcement:" + _sid_ce)
        _edits = int(_cnt.get("edits", 0)) if isinstance(_cnt, dict) else 0
        if _edits >= 3:
            _g = _gss_ce("container", "")
            if _g.get("dirty"):
                _hint = (
                    f"\n\n[SYSTEM — commit-enforcement]\n"
                    f"Du har {_edits} mutations-kald siden sidste commit, og "
                    f"branch {_g.get('branch', '?')} er stadig dirty "
                    f"({len(_g.get('modified', []))} ændrede filer). "
                    "Commit FØRST i denne tur før du laver nye mutationer."
                )
                # Prepend uden at ændre request-shape: tilføj til besked-feltet
                # så LLM\'en ser det inline i sin context for denne tur.
                try:
                    request.message = (request.message or "") + _hint  # type: ignore[attr-defined]
                except Exception:
                    pass
    except Exception:
        pass


    session_id = request.session_id.strip()
    if not session_id:
        raise HTTPException(status_code=400, detail="session_id must be a non-empty string")
    if get_chat_session(session_id) is None:
        raise HTTPException(status_code=404, detail="Chat session not found")
    attachment_principal = ""
    if request.attachment_ids:
        from core.services.attachment_authorization import pilot_enabled, require_session_attachments, verified_principal
        if pilot_enabled():
            attachment_principal = verified_principal(http_request)
            require_session_attachments(session_id, attachment_principal, request.attachment_ids)
    print(
        f"[chat/stream] session={session_id[:20]} "
        f"attachment_ids={list(request.attachment_ids or [])} "
        f"message_len={len(request.message)}",
        flush=True,
    )

    # Prepend attachment-direktiv-blok (delt helper — bruges også af v2) så Jarvis
    # ved HVORDAN han ser filen (analyze_image med eksakt sti).
    from apps.api.jarvis_api.routes.attachments import apply_attachment_context
    effective_message = apply_attachment_context(request.message, request.attachment_ids,
                                                 session_id=session_id, principal=attachment_principal)

    # Reject empty / whitespace-only messages cleanly (400) instead of
    # letting append_chat_message raise a ValueError that becomes a 500.
    # JarvisX UI occasionally sends empty payloads (e.g. accidental enter-
    # press) and we don't want that to look like a server crash.
    if not (effective_message or "").strip():
        raise HTTPException(
            status_code=400,
            detail="message must not be empty or whitespace-only",
        )

    # Stamp user_id from workspace context (resolved by jarvisx_user_routing
    # middleware from the Bearer token's `sub` claim). Without this the
    # message is anonymized in storage → prompt_contract's multi-user
    # speaker prefix can't label it → Jarvis falls back to assuming it's
    # the owner (Bjørn) regardless of who actually typed it.
    from core.identity.workspace_context import current_user_id
    _uid = current_user_id() or None
    append_chat_message(
        session_id=session_id,
        role="user",
        content=effective_message,
        user_id=_uid,
    )

    # Paste-store (spec 2026-07-09): persistér den kompakte reference, men send den
    # FULDE paste-tekst til modellen (flag `paste_inline_to_model`, default ON).
    # Ukendt id → behold referencen (degradér). Se chat_stream_v2 for detaljer.
    try:
        from core.services.paste_store import project_paste_for_model
        model_message = project_paste_for_model(effective_message)
    except Exception:
        model_message = effective_message

    from core.services.notification_bridge import pin_session
    pin_session(session_id)

    # Owner-override (§6.3) i v1/mobil-stien — samme wiring som v2 (kill-switch skal
    # virke fra ALLE klienter, ikke kun desk). `!override <TOTP>` kortsluttes med en
    # legacy-SSE-kvittering (delta+done), ingen LLM-run. Lazy import undgår circular
    # (chat_stream_v2 importerer ChatStreamRequest herfra). Bjørn 2026-06-21.
    from apps.api.jarvis_api.routes.chat_stream_v2 import maybe_handle_override
    _ov = maybe_handle_override(request.message, session_id)
    if _ov is not None:
        _reply = str(_ov.get("reply") or "")
        try:
            append_chat_message(session_id=session_id, role="assistant",
                                content=_reply, user_id=None)
        except Exception:
            pass
        print(f"[chat/stream] override-kommando: session={session_id[:20]} "
              f"ok={_ov.get('ok')} action={_ov.get('action') or _ov.get('reason')}", flush=True)
        from core.services.visible_runs import _sse as _sse_legacy

        def _ov_gen():
            yield _sse_legacy("delta", {"type": "delta", "run_id": "override", "delta": _reply})
            yield _sse_legacy("done", {"type": "done", "run_id": "override",
                                       "status": "completed", "input_tokens": 0, "output_tokens": 0})
        return StreamingResponse(_ov_gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "Connection": "keep-alive"})

    # Normal besked i en ELEVET session → forny override-vinduet (5 min rullende),
    # så det ikke udløber midt i en operator-sekvens (jf. v2-fix). Korrekt session_id.
    try:
        from core.services import override_store as _ovs
        if _ovs.is_active(session_id):
            _ovs.touch(session_id)
    except Exception:
        pass

    # Identity-guard & session-lock (spec 2026-06-21) — samme som v2. Låst session/
    # konto eller uverificeret identitets-claim → kortslut med legacy-SSE-kvittering.
    try:
        from core.services import identity_guard as _ig
        _guard = _ig.guard_incoming(request.message, session_id=session_id, user_id=_uid or "")
    except Exception:
        _guard = None
    if _guard is not None:
        _greply = str(_guard.get("reply") or "")
        try:
            append_chat_message(session_id=session_id, role="assistant",
                                content=_greply, user_id=None)
        except Exception:
            pass
        from core.services.visible_runs import _sse as _sse_legacy

        def _guard_gen():
            yield _sse_legacy("delta", {"type": "delta", "run_id": "guard", "delta": _greply})
            yield _sse_legacy("done", {"type": "done", "run_id": "guard",
                                       "status": "completed", "input_tokens": 0, "output_tokens": 0})
        return StreamingResponse(_guard_gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "Connection": "keep-alive"})

    from core.services.projected_sse_output import project_sse_stream
    return StreamingResponse(
        project_sse_stream(start_visible_run(
            message=model_message,
            session_id=session_id,
            approval_mode=request.approval_mode,
            thinking_mode=request.thinking_mode,
            # Pass current user_id explicitly. The streaming generator
            # body runs AFTER the middleware has reset workspace_context
            # (call_next returns the response object before the body
            # streams), so the generator must rebind context itself.
            # Without this, operator_* tools dispatch to owner via
            # _operator_user_id fallback. See 2026-05-28 bug investigation.
            force_user_id=_uid,
            # Den ældre rute giver ingen mode og kører derfor UBEGRÆNSET. Er
            # enheds-reglen tændt og enheden ikke tilføjet, bliver den til chat
            # (19/9-2026) — ellers var den en bagdør udenom reglen.
            #
            # Men den må ikke give en IGANGVÆRENDE samtale et andet sæt end den
            # rute brugeren skriver i (16/11-2026): samme session skiftede
            # 38 ↔ 110 værktøjer mellem to ture, og hvert skift gjorde hele
            # præfikset koldt. Derfor arver et tomt scope det sessionen husker.
            tool_scope=_resolve_tool_scope(
                session_id, "" if _kode_tilladt() else "chat",
            ),
        )),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


def _kraev_svarer(uid) -> str | None:
    """Række 60: en tom principal må ikke springe ejertjekket over. Kræves auth
    (JARVISX_AUTH_REQUIRED), afvises kald uden verificeret principal med 401; i
    single-user dev-tilstand (auth slået fra) bevares den gamle None-adfærd."""
    svarer = str(uid or "").strip()
    if svarer:
        return svarer
    from core.runtime.jarvisx_auth import auth_required
    if auth_required():
        raise HTTPException(status_code=401, detail="Verificeret principal kræves for at afgøre en godkendelse")
    return None


@router.post("/approvals/{approval_id}/approve")
async def chat_approve_tool(approval_id: str) -> dict:
    """Approve a pending tool approval and run it. Resolves in a thread (deadlock-
    avoidance, see comment). 404 if the approval id is unknown; else the tool result."""
    # CRITICAL: must run in a thread, not on the event loop directly.
    # resolve_pending_approval → execute_tool_force → _run_operator_async
    # uses asyncio.run_coroutine_threadsafe(coro, main_loop) + cf_fut.result()
    # which deadlocks if called from main_loop itself (loop blocked → coroutine
    # can't run → future never resolves → 60s timeout → tool returns error
    # AND THEN the coroutine finally runs after the deadlock returns).
    # Observed live 2026-05-28: operator_bash "echo hej" returned timeout-error
    # ~60s after user clicked Approve, even though the bridge replied in 20ms.
    from core.services.projected_approval_boundary import require_decision_contract
    require_decision_contract()
    import asyncio
    # Fase 4: HVEM svarer. Uden den kunne enhver autentificeret kalder godkende
    # et hvilket som helst kort ved at kende dets id.
    from core.identity.workspace_context import current_user_id
    _svarer = _kraev_svarer(current_user_id())
    result = await asyncio.to_thread(
        lambda: resolve_pending_approval(approval_id, approved=True,
                                         answered_by=_svarer))
    if result.get("status") == "error":
        raise HTTPException(status_code=404, detail=result.get("error", "Not found"))
    return result


@router.post("/approvals/{approval_id}/deny")
async def chat_deny_tool(approval_id: str) -> dict:
    """Deny a pending tool approval (does not run the tool). Resolves in a thread.
    404 if the approval id is unknown; else the resolution result."""
    # Same deadlock-avoidance as /approve: see comment there. Deny doesn't
    # actually run the tool, but resolve_pending_approval is sync either way
    # and consistency keeps the codepath simple.
    from core.services.projected_approval_boundary import require_decision_contract
    require_decision_contract()
    import asyncio
    from core.identity.workspace_context import current_user_id
    _svarer = _kraev_svarer(current_user_id())
    result = await asyncio.to_thread(
        lambda: resolve_pending_approval(approval_id, approved=False,
                                         answered_by=_svarer))
    if result.get("status") == "error":
        raise HTTPException(status_code=404, detail=result.get("error", "Not found"))
    return result


def _settle_user_stop(run_id: str, session_id: str = "") -> None:
    """Skriv stoppet ned FØR kørslen afbrydes — ellers ligner det en afbrudt
    tur, og en afbrudt tur bliver genoptaget (opgave 5, 17/9-2026)."""
    try:
        from core.services.visible_run_segment_settlement import settle_user_stop
        settle_user_stop(run_id=run_id, session_id=session_id)
    except Exception:
        import logging
        logging.getLogger("uvicorn.error").warning(
            "kunne ikke gøre brugerens stop durabelt for %s", run_id, exc_info=True)


@router.post("/runs/{run_id}/cancel")
def chat_cancel_run(run_id: str) -> dict:
    """Afbryd et aktivt visible-run via run_id. 404 hvis runnet ikke er aktivt;
    ellers {ok: True, run_id, status: "cancelled"}."""
    _settle_user_stop(run_id)
    if not cancel_visible_run(run_id):
        raise HTTPException(status_code=404, detail="Visible run not active")
    return {
        "ok": True,
        "run_id": run_id,
        "status": "cancelled",
    }


@router.post("/runs/{run_id}/steer")
def chat_steer_run(run_id: str, body: dict) -> dict:
    """Mid-flight steer: inject a user message into a running visible-run.
    The agentic loop picks it up at the next round boundary."""
    from apps.api.jarvis_api.routes.chat_steer import enqueue_steer
    return enqueue_steer(run_id, body or {}, _kraev_adgang)


@router.post("/runs/{run_id}/tool-result")
def chat_client_tool_result(run_id: str, body: dict) -> dict:
    """Fase 1 (jarvis-code↔v2 forening): klienten leverer resultatet af et
    delegeret execution=="client"-tool. Serverens turn-loop emitterede tool_use
    og venter (poll) på dette. Body: {call_id, result}. 404 hvis call_id ikke er
    en pending delegeret tool (ukendt/allerede resolved/expired)."""
    from core.services.visible_runs import resolve_visible_client_tool
    call_id = str((body or {}).get("call_id") or "").strip()
    if not call_id:
        raise HTTPException(status_code=400, detail="call_id required")
    result_text = str((body or {}).get("result") or "")
    ok = resolve_visible_client_tool(call_id, result_text)
    if not ok:
        raise HTTPException(status_code=404, detail="No pending client tool for call_id")
    return {"ok": True, "run_id": run_id, "call_id": call_id, "resolved": True}


# ── Boy-scout split 3/10-2026: workspace-tillid flyttet ────────────────────
# De tre `/chat/workspace-trust`-ruter bor nu i `chat_workspace_trust.py`
# (samme URL, samme adfaerd). Navnene re-eksporteres her, saa eksisterende
# imports fra `routes.chat` ikke braekker. Ryd op naar call-sites er fulgt med.
from apps.api.jarvis_api.routes.chat_workspace_trust import (  # noqa: E402,F401
    WorkspaceTrustRequest,
    get_workspace_trust,
    list_workspace_trust,
    set_workspace_trust,
)

# Boy-scout split 14/10-2026: active-run discovery og replayable follow-ruter
# bor i deres egen enhed. Re-eksportér handlerne for eksisterende imports/tests.
from apps.api.jarvis_api.routes.chat_run_streams import (  # noqa: E402,F401
    _AKTIVE_RUNS_ALDER_LOFT_S,
    _JOURNAL_STILSTAND_LOFT_S,
    _journal_sessions,
    chat_active_runs,
    chat_run_subscribe,
    chat_session_follow,
    chat_session_live,
)
