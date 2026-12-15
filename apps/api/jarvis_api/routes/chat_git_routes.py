"""Tree and Git endpoints; chat.py retains the router and monkeypatch facade."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from . import chat as _chat

router = APIRouter()

@router.get("/tree")
async def chat_tree(kind: str = "container", root: str = "", path: str = "") -> dict:
    """Mappe-listing til Code-mode fil-træ. Blokerende fs/bro-kald offloades til tråd
    (--workers 1 frys-fælde: ellers fryser hele API'et og tree timer ud for BEGGE
    modes — observeret 2026-06-15). Server-roots er rolle-scopede."""
    _chat._kraev_kode()  # enheds-reglen: kode-panelet er code mode (19/9-2026)
    import asyncio
    from core.identity.workspace_context import current_user_id
    uid = current_user_id() or ""
    role = _chat._resolve_role(uid)
    return await asyncio.to_thread(_chat._tree_sync, kind, root, path, role, uid)


def _tree_sync(kind: str, root: str, path: str, role: str = "owner", uid: str = "") -> dict:
    """Container: navngivne rolle-scopede roots, path-jailed. Workstation: via broen."""
    if kind == "container":
        roots = _chat._allowed_roots(role, uid)
        base = roots.get(root)
        if base is None:
            raise HTTPException(status_code=403, detail=f"root '{root}' ikke tilladt for rollen")
        target = (base / path).resolve() if path else base
        if not str(target).startswith(str(base)):
            raise HTTPException(status_code=403, detail="path uden for jail")
        if not target.is_dir():
            raise HTTPException(status_code=404, detail="ikke en mappe")
        entries = []
        for p in sorted(target.iterdir(), key=lambda x: (x.is_file(), x.name.lower())):
            if p.name.startswith(".") or p.name in ("__pycache__", "node_modules"):
                continue
            entries.append({"name": p.name, "kind": "dir" if p.is_dir() else "file"})
        return {"entries": entries}

    if kind == "workstation":
        full = (root.rstrip("/") + "/" + path).rstrip("/") if path else root
        res = _chat._operator_exec("operator_list_dir", {"path": full, "_user_id": uid})
        if res.get("status") != "ok":
            raise HTTPException(status_code=502, detail=str(res.get("error") or res.get("reason") or "operator-list fejlede"))
        # _run_operator_async pakker bro-svaret i {"status","result"}.
        # operator_list_dir_async returnerer en liste af {name, type, size} —
        # type er "file"|"dir"|"symlink" (IKKE is_dir). Symlink behandles som fil.
        entries = [
            {"name": e.get("name") or "", "kind": "dir" if e.get("type") == "dir" else "file"}
            for e in (res.get("result") or [])
            if e.get("name") and not str(e.get("name")).startswith(".")
        ]
        return {"entries": entries}

    raise HTTPException(status_code=400, detail="ukendt kind")


def _parse_git_status(branch_out: str, porcelain_out: str, numstat_out: str) -> dict:
    """Parse git-output → {branch, dirty, added, removed}."""
    branch = (branch_out or "").strip().splitlines()[0].strip() if branch_out.strip() else ""
    dirty = len([ln for ln in (porcelain_out or "").splitlines() if ln.strip()])
    added = removed = 0
    for ln in (numstat_out or "").splitlines():
        parts = ln.split("\t")
        if len(parts) >= 2:
            try:
                added += int(parts[0]); removed += int(parts[1])
            except ValueError:
                pass  # binære filer giver "-" — ignorér
    return {"branch": branch, "dirty": dirty, "added": added, "removed": removed}


_GIT_NONE = {"branch": "", "dirty": 0, "added": 0, "removed": 0, "is_git": False}


def _bro_findes(uid: str) -> bool:
    """Er der overhovedet en bro registreret for brugeren? Self-safe."""
    try:
        from core.services import bridge_presence
        return bridge_presence.process_for_user(str(uid or "")) is not None
    except Exception:
        return False


def _repo_og_vaert(root: str = "") -> dict:
    """Hvilket repo, og hvilken maskine — til code-headerens kontekstlinje.

    Telefonen kan ikke selv vide det. Den taler med en API der kører et andet
    sted, og «jarvis-v2 · CheifOne» er præcis den oplysning der gør forskel på
    at vide HVOR arbejdet sker og at gætte.

    Begge felter er self-safe: en header der mangler et navn er en skønhedsfejl,
    en header der vælter er en app der ikke starter.
    """
    import os
    import socket
    navn = ""
    try:
        navn = os.path.basename(str(root).rstrip("/")) if str(root).strip() else ""
        if not navn:
            navn = os.path.basename(str(_chat._repo_root()).rstrip("/"))
    except Exception:
        navn = ""
    vaert = ""
    try:
        vaert = socket.gethostname()
    except Exception:
        vaert = ""
    return {"repo": navn, "host": vaert}


def _git_status_sync(kind: str, root: str, uid: str = "") -> dict:
    """BLOKERENDE git-opsamling — KØRES I TRÅD (asyncio.to_thread) så uvicorn-
    worker'en (--workers 1) ikke fryser på subprocess/bro-kald."""
    if kind == "workstation":
        if not root.strip():
            return dict(_chat._GIT_NONE)
        # `hostname` hænger på DEN kommando der allerede køres derovre. Det
        # er den eneste måde at få maskinens rigtige navn: bro-registret kender
        # kun klientens id (målt 12/9-2026: «jarvisx-electron»), ikke værten.
        # En ekstra tur over broen for ét ord ville koste det dobbelte i
        # latens for ingenting.
        cmd = (
            f'git -C "{root}" rev-parse --abbrev-ref HEAD 2>/dev/null; echo "@@@"; '
            f'git -C "{root}" status --porcelain 2>/dev/null; echo "@@@"; '
            f'git -C "{root}" diff --numstat HEAD 2>/dev/null; echo "@@@"; '
            f'hostname 2>/dev/null'
        )
        res = _chat._operator_exec("operator_bash", {"command": cmd, "_user_id": uid})
        # operator_bash-svaret pakkes af broen som {"status","result":{"stdout",...}}
        # — stdout ligger UNDER result, ikke på toppen (jf. git_actions._run). Det
        # gamle res.get("stdout") var altid None → is_git=False → hele git-sektionen
        # skjult i workstation-mode selvom commit/PR faktisk virkede.
        r = res.get("result") or {}
        svarede = res.get("status") == "ok"
        out = str(r.get("stdout") or "") if svarede else ""
        segs = out.split("@@@")
        # TRE FORBINDELSES-TILSTANDE, ikke to. «Broen findes» og «broen svarer»
        # er ikke det samme: en desk der er ved at genstarte staar registreret
        # et øjeblik endnu. At kalde det «nede» ville få prikken til at blinke
        # rødt hver gang nogen genstartede sin app.
        if not svarede or len(segs) < 3 or not segs[0].strip():
            d = dict(_chat._GIT_NONE)
            d["link"] = "genforbinder" if _chat._bro_findes(uid) else "nede"
            return d
        d = _chat._parse_git_status(segs[0], segs[1], segs[2])
        d["is_git"] = True
        d["link"] = "ok"
        if len(segs) >= 4:
            d["host"] = segs[3].strip().splitlines()[0].strip() if segs[3].strip() else ""
        return d

    import subprocess
    repo = str(_chat._repo_root())
    def _git(*args: str) -> str:
        try:
            return subprocess.run(
                ["git", "-C", repo, *args], capture_output=True, text=True, timeout=8,
            ).stdout
        except Exception:
            return ""
    branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    if not branch.strip():
        return dict(_chat._GIT_NONE)
    d = _chat._parse_git_status(branch, _git("status", "--porcelain"), _git("diff", "--numstat", "HEAD"))
    d["is_git"] = True
    return d


@router.get("/git-status")
async def chat_git_status(kind: str = "container", root: str = "") -> dict:
    """Git-state for det aktive workspace (header-chip i code-mode). Det blokerende
    arbejde (subprocess/bro) offloades til en tråd så event-loop'en ikke fryser."""
    import asyncio
    from core.identity.workspace_context import current_user_id
    uid = current_user_id() or ""
    svar = await asyncio.to_thread(_chat._git_status_sync, kind, root, uid)
    # ADDITIVT. Desk læser de samme felter som før; de nye ignoreres dér.
    #
    # `host` fra workstation-grenen VINDER: den er maskinens eget navn, mens
    # _chat._repo_og_vaert kun kender API-værten. Uden den rækkefølge ville
    # code-headeren sige «Jarvis» om en session der kører på Bjørns computer.
    basis = _chat._repo_og_vaert(root)
    if svar.get("host"):
        basis.pop("host", None)
    svar.setdefault("link", "ok")
    svar.update(basis)
    return svar


@router.get("/git/branches")
async def chat_git_branches(kind: str = "container", root: str = "") -> dict:
    """Alle branches i workspacet. Blokerende git offloades til en traad."""
    import asyncio
    from core.identity.workspace_context import current_user_id
    from core.services.git_workspace_actions import list_branches
    uid = current_user_id() or ""
    return await asyncio.to_thread(list_branches, kind=kind, root=root, uid=uid)


class GitCheckoutRequest(BaseModel):
    kind: str = "container"
    root: str = ""
    name: str = ""
    create: bool = False


@router.post("/git/checkout")
async def chat_git_checkout(request: GitCheckoutRequest) -> dict:
    """Skift branch, eller opret og skift til en ny."""
    import asyncio
    from core.identity.workspace_context import current_user_id
    from core.services.git_workspace_actions import checkout_branch
    if not request.name.strip():
        raise HTTPException(status_code=400, detail="name må ikke være tom")
    uid = current_user_id() or ""
    return await asyncio.to_thread(
        checkout_branch, kind=request.kind, root=request.root,
        navn=request.name, opret=request.create, uid=uid,
    )


class GitWorktreeRequest(BaseModel):
    kind: str = "container"
    root: str = ""
    name: str = ""
    path: str = ""


@router.post("/git/worktree")
async def chat_git_worktree(request: GitWorktreeRequest) -> dict:
    """Opret en ny lokal worktree med sin egen branch."""
    import asyncio
    from core.identity.workspace_context import current_user_id
    from core.services.git_workspace_actions import create_worktree
    if not request.name.strip():
        raise HTTPException(status_code=400, detail="name må ikke være tom")
    uid = current_user_id() or ""
    return await asyncio.to_thread(
        create_worktree, kind=request.kind, root=request.root,
        navn=request.name, sti=request.path, uid=uid,
    )


