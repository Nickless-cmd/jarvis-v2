"""Autoritativ baseline: maaling af et agent-worktree og pruefning af agentens paastande (P0).

Rene git-laesninger uden DB og uden at roere agentens index. En maaling der fejler er IKKE et nul:
den staar i ``errors`` og blokerer baade mutation og accept.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from core.services import agent_worktree_git as g
from core.services import agent_worktree_gitdir as agd

logger = logging.getLogger(__name__)

HEAD_CHANGE = "head_change"
INDEX_RESET = "index_reset"
WORKTREE_RESET = "worktree_reset"
NORMAL_INIT = "normal_init"


def _on_own_branch(ref: str, branch: str) -> bool:
    """Egen gren, eller dens ``-<suffix>``-gren (``-vnext``) som main's integration allerede accepterer."""
    own = f"refs/heads/{branch}"
    return ref == own or ref.startswith(own + "-")


def _gitdirs(wt: dict[str, Any]) -> list[tuple[str, str, str]]:
    """``(navn, gitdir, index)`` for de to steder en agent kan flytte HEAD/index: det linkede
    worktree (CLI-agenter) og den private sandbox-gitdir (native)."""
    out = [("linked", str(wt.get("gitdir") or ""), os.path.join(str(wt.get("gitdir") or ""), "index"))]
    private = agd.gitdir_path(wt["path"])
    if os.path.isdir(private):
        out.append(("private", private, os.path.join(private, "idx", "index")))
    return out


def _names(out: bytes) -> list[str]:
    return [p for p in out.decode("utf-8", "replace").split("\0") if p]


def _measure_one(wt: dict[str, Any], gitdir: str, index: str) -> dict[str, Any]:
    path, base = wt["path"], wt["base_commit"]
    env = {"GIT_DIR": gitdir, "GIT_WORK_TREE": path, "GIT_INDEX_FILE": index}
    probe = g.run_git(["rev-parse", "--verify", "--quiet", "HEAD^{commit}"], cwd=path, env=env, check=False)
    head = probe.stdout.decode().strip()         # tom: agentens gren-ref er slettet, intet committet
    ref = g.run_git(["symbolic-ref", "-q", "HEAD"], cwd=path, env=env, check=False).stdout.decode().strip()
    descends = not head or g.run_git(["merge-base", "--is-ancestor", base, head], cwd=path, env=env,
                                     check=False).returncode == 0
    diff = ["diff", "--cached", "--name-only", "--no-renames", "-z", base]
    staged = _names(g.run_git(diff, cwd=path, env=env).stdout)
    with tempfile.TemporaryDirectory(prefix="jarvis-state-index-") as tmp:
        scratch = os.path.join(tmp, "index")
        scratch_env = {**env, "GIT_INDEX_FILE": scratch}
        if os.path.isfile(index):
            shutil.copyfile(index, scratch)
        else:
            g.run_git(["read-tree", "HEAD"], cwd=path, env=scratch_env)
        g.run_git(["add", "-A", "--", "."], cwd=path, env=scratch_env)
        worktree = _names(g.run_git(diff, cwd=path, env=scratch_env).stdout)
        # Staged indhold der IKKE svarer til filen paa disken gaar tabt ved naeste ``add -A``.
        unstaged = set(_names(g.run_git(
            ["diff", "--name-only", "--no-renames", "-z"], cwd=path, env=env).stdout))
    return {"head": head, "ref": ref, "descends_from_base": descends, "index_diff": staged,
            "worktree_diff": worktree, "staged_not_on_disk": sorted(unstaged & set(staged))}


def measure_state(wt: dict[str, Any], *, pristine: bool = False) -> dict[str, Any]:
    """HEAD, index-diff og worktree-diff mod den aftalte base.

    ``pristine``: foer agenten har faaet lov at mutere skal HEAD, index og traeet VAERE basen.
    Ellers maa agenten have committet, men kun ovenpaa basen og paa sin egen gren.
    """
    state: dict[str, Any] = {"base_commit": wt["base_commit"], "branch": wt["branch"],
                             "gitdirs": {}, "violations": [], "errors": []}
    for name, gitdir, index in _gitdirs(wt):
        try:
            m = _measure_one(wt, gitdir, index)
        except (g.GitError, OSError) as exc:
            logger.warning("baseline-maaling (%s) fejlede for %s", name, wt.get("worktree_id"), exc_info=True)
            state["errors"].append(f"{name}: {getattr(exc, 'detail', None) or exc}"[:200])
            continue
        state["gitdirs"][name] = m
        if not _on_own_branch(m["ref"], wt["branch"]):
            state["violations"].append(f"{name}: HEAD skiftet til {m['ref'] or 'detached'}")
        if not m["descends_from_base"]:
            state["violations"].append(f"{name}: HEAD {m['head'][:12]} er ikke efterkommer af basen")
        if pristine and (m["head"] != wt["base_commit"] or m["index_diff"] or m["worktree_diff"]):
            state["violations"].append(f"{name}: HEAD/index/worktree afviger fra basen foer arbejdet")
    return state


def state_problem(state: dict[str, Any]) -> str:
    return "; ".join([*state["violations"], *(f"maaling fejlede: {e}" for e in state["errors"])])


def head_problem(wt: dict[str, Any]) -> str:
    """Billig vagt foer hver mutation: er HEAD stadig paa egen gren ovenpaa basen?"""
    for name, gitdir, _index in _gitdirs(wt):
        env = {"GIT_DIR": gitdir, "GIT_WORK_TREE": wt["path"]}
        ref = g.run_git(["symbolic-ref", "-q", "HEAD"], cwd=wt["path"], env=env, check=False)
        if not _on_own_branch(ref.stdout.decode().strip(), wt["branch"]):
            return f"{name}: HEAD er ikke laengere paa {wt['branch']}"
        if g.run_git(["merge-base", "--is-ancestor", wt["base_commit"], "HEAD"], cwd=wt["path"], env=env,
                     check=False).returncode != 0:
            return f"{name}: HEAD er ikke efterkommer af den aftalte base"
    return ""


def classify_reflog(wt: dict[str, Any], state: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """Klassificer HEAD-reflogget i fire slags. Reflogget gemmer besked, identitet og tidspunkt -
    ikke den fulde kommando. ``git worktree add`` skriver selv ``reset: moving to HEAD`` (normal
    initialisering); et senere reset uden HEAD-flytning kan kun skelnes paa hvad der staar tilbage."""
    events: list[dict[str, str]] = []
    for name, gitdir, _index in _gitdirs(wt):
        log = Path(gitdir, "logs", "HEAD")
        if not log.is_file():                       # den private gitdir har reflog slaaet fra
            continue
        survivors = ((state or {}).get("gitdirs", {}).get(name) or {}).get("worktree_diff")
        initial = True
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            meta, _, message = line.partition("\t")
            parts = meta.split(" ")
            if len(parts) < 5:
                continue
            old, new = parts[0], parts[1]
            actor, stamp = " ".join(parts[2:-2]), parts[-2]
            born = set(old) == {"0"}
            if initial and (born or (old == new == wt["base_commit"])) and new == wt["base_commit"]:
                kind, consequence = NORMAL_INIT, "worktree oprettet paa basen"
                initial = born or not message.startswith("reset:")
            elif old != new:
                initial, kind = False, HEAD_CHANGE
                consequence = f"HEAD {old[:12]} -> {new[:12]}"
            elif message.startswith("reset:"):
                initial = False
                kind = INDEX_RESET if survivors else WORKTREE_RESET
                consequence = ("aendringer findes stadig i traeet" if survivors else
                               "intet tilbage mod basen; arbejde kan vaere kasseret (udledt af tilstanden)")
            else:
                continue
            events.append({"gitdir": name, "kind": kind, "message": message, "actor": actor,
                           "timestamp": stamp, "old": old, "new": new, "consequence": consequence})
    return events


_HASH = re.compile(r"(?<![\w-])[0-9a-f]{7,40}(?![\w-])")


def claimed_commits(text: str) -> list[str]:
    """Hashes agenten naevner i en linje der handler om commits."""
    found: list[str] = []
    for line in str(text or "").splitlines():
        if "commit" in line.lower():
            found += [h for h in _HASH.findall(line) if any(c.isdigit() for c in h)]
    return list(dict.fromkeys(found))


def verify_commit(repo: str, claim: str, *, base_commit: str, work_tips: list[str]) -> dict[str, str]:
    """Slaa en paastaaet commit op i objektlageret og doem den mod basen og agentens eget arbejde.

    ``verified`` | ``baseline`` | ``predates_base`` | ``missing`` | ``wrong_ancestry``
    """
    probe = g.run_git(["rev-parse", "--verify", "--quiet", f"{claim}^{{commit}}"], cwd=repo, check=False)
    oid = probe.stdout.decode().strip()
    if probe.returncode != 0 or not oid:
        return {"claim": claim, "status": "missing", "oid": ""}
    if oid == base_commit:
        status = "baseline"
    elif g.is_ancestor(repo, oid, base_commit):
        status = "predates_base"
    elif g.is_ancestor(repo, base_commit, oid) and any(g.is_ancestor(repo, oid, t) for t in work_tips):
        status = "verified"
    else:
        status = "wrong_ancestry"
    return {"claim": claim, "status": status, "oid": oid}


def false_claims(checks: list[dict[str, str]]) -> list[str]:
    return [c["claim"] for c in checks if c["status"] in ("missing", "wrong_ancestry")]
