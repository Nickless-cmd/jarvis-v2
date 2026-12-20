"""Worktrees til skrivende kodeagenter (agent-contract-v1 C5a, spec 8.1 og 12.3).

Hvert accepteret SKRIVENDE kode-assignment faar sit eget git-worktree paa targetet, oprettet fra en
gemt base-commit og bundet til ejer, agent og assignment. Flere assignments deler aldrig et skrivbart
worktree. Plads reserveres atomisk FOER accept (antal, bevarede, diskforbrug, ledig plads) og
frigives foerst efter VERIFICERET oprydning, saa et bevaret worktree stadig taeller. Agenten
afleverer diff, aendrede filer og commits som artefakter; integration i hovedgrenen er en saerskilt,
approval-styret handling og sker aldrig herfra. Oprydning kraever verificeret ejer/target/sti og
fjerner aldrig en andens worktree.

Livscyklus: reserved -> creating -> active -> retained -> decided -> removed | archived;
``failed`` (oprettelse mislykkedes, intet bevaret) og ``unknown`` (udfald kan ikke afgoeres:
blokerer al oprydning).
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import logging
import os
import shutil
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from core.runtime.db_agent_contract import ContractError, _conn, _now_iso, _require, _row
from core.services import agent_baseline as bl
from core.services import agent_worktree_git as g
from core.services import agent_worktree_gitdir as agd

logger = logging.getLogger(__name__)

# --- startprofilen (§12.3) --------------------------------------------------------------------
MAX_CONCURRENT_WRITING = 12
MAX_RETAINED = 24
PER_ASSIGNMENT_BYTES = 20 * 1024 ** 3
TARGET_TOTAL_BYTES = 100 * 1024 ** 3
WORKING_ALLOWANCE_BYTES = 512 * 1024 ** 2
MIN_FREE_BYTES = 5 * 1024 ** 3
MIN_FREE_FRACTION = 0.05
# --- retention (§12.1) ----------------------------------------------------------------------------
REMOVE_AFTER_DECISION = timedelta(days=7)
#: ``kept`` = "gem til senere". Den skal ikke ryddes af det samme ur som et afgjort arbejde -
#: ellers er valget identisk med ``discarded``. 90 dage er den ydre graense, saa intet hober
#: op for evigt; en ny beslutning kan altid rykke den.
REMOVE_AFTER_KEPT = timedelta(days=90)
ATTENTION_AFTER = timedelta(days=14)
ARCHIVE_AFTER = timedelta(days=30)
STALE_CREATING = timedelta(hours=1)

WRITING = ("reserved", "creating", "active")
#: Alt der stadig optager DISK (bytes-kvote, drift-vagt). ``decided`` ligger her fordi mappen foerst
#: rives ned af sweep() efter fristen.
HOLDING = ("reserved", "creating", "active", "retained", "decided", "unknown")
#: Hvad der taeller mod ANTAL-loftet MAX_RETAINED: arbejde i live eller som venter paa en beslutning.
#: ``decided`` er en afslutning (integreret/kasseret) og optager ingen plads i loftet, mens den
#: venter paa sweep() — ellers laaste afgjorte raekker loftet i 7 dage (90 for ``kept``).
COUNTED = ("reserved", "creating", "active", "retained", "unknown")


def ensure_worktree_tables(conn) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_worktrees (
            worktree_id TEXT PRIMARY KEY,
            assignment_id TEXT NOT NULL UNIQUE,
            agent_id TEXT NOT NULL,
            owner_user_id TEXT NOT NULL,
            target TEXT NOT NULL DEFAULT 'runtime-container',
            repo_path TEXT NOT NULL,
            base_commit TEXT NOT NULL,
            branch TEXT NOT NULL,
            path TEXT NOT NULL,
            gitdir TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'reserved',
            reserved_bytes INTEGER NOT NULL DEFAULT 0,
            size_bytes INTEGER NOT NULL DEFAULT 0,
            over_quota INTEGER NOT NULL DEFAULT 0,
            decision TEXT NOT NULL DEFAULT '',
            last_error TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            retained_at TEXT NOT NULL DEFAULT '',
            decided_at TEXT NOT NULL DEFAULT '',
            closed_at TEXT NOT NULL DEFAULT ''
        )
        """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_worktrees_status ON agent_worktrees(target, status)")


def worktree_root() -> Path:
    return Path("~/.jarvis-v2/state/agent-worktrees").expanduser()


def allowed_workspace_roots() -> list[str]:
    raw = os.environ.get("JARVIS_AGENT_WORKSPACE_ROOTS", "")
    return [r for r in raw.split(os.pathsep) if r] or ["/media/projects"]


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _estimate_bytes(repo: str, commit: str) -> int:
    out = g.run_git(["ls-tree", "-r", "-l", commit], cwd=repo).stdout.decode("utf-8", "replace")
    total = 0
    for line in out.splitlines():
        parts = line.split(None, 4)
        if len(parts) >= 4 and parts[3].isdigit():
            total += int(parts[3])
    return total


def _free_floor(path: str) -> tuple[int, int]:
    usage = shutil.disk_usage(path)
    return usage.free, max(MIN_FREE_BYTES, int(usage.total * MIN_FREE_FRACTION))


def _holding_bytes(conn, target: str) -> int:
    """Diskforbruget i kvoten. ``reserved_bytes`` er reservationens estimat og skrives kun ved
    INSERT — den opdateres aldrig. For en afsluttet worktree (``decided``) er den faktiske
    ``size_bytes`` den eneste sande: maalt 18/12-2026 holdt 148 ``decided``-raekker 99,8 GB
    bogfoert mod 29,4 GB reelt (max(size, reserved) overvurderede 4x), og det blokerede al
    uddelegering med «targetets samlede worktree-kvote er brugt»."""
    rows = conn.execute(f"SELECT status, size_bytes, reserved_bytes FROM agent_worktrees WHERE target=? AND status "
                        f"IN ({','.join('?' * len(HOLDING))})", (target, *HOLDING)).fetchall()
    total = 0
    for r in rows:
        size = int(r["size_bytes"])
        total += size if r["status"] == "decided" and size > 0 else max(size, int(r["reserved_bytes"]))
    return total


def _quota(conn, target: str) -> dict[str, Any]:
    """Taellingerne paa en GIVEN forbindelse. VIGTIGT: ``connect()`` ruller en aaben transaktion tilbage
    hvis den kaldes igen paa traaden, saa alt inde i en BEGIN IMMEDIATE skal bruge samme ``conn``."""
    writing = conn.execute(f"SELECT COUNT(*) FROM agent_worktrees WHERE target=? AND status IN "
                           f"({','.join('?' * len(WRITING))})", (target, *WRITING)).fetchone()[0]
    holding = conn.execute(f"SELECT COUNT(*) FROM agent_worktrees WHERE target=? AND status IN "
                           f"({','.join('?' * len(COUNTED))})", (target, *COUNTED)).fetchone()[0]
    return {"target": target, "writing": int(writing), "max_writing": MAX_CONCURRENT_WRITING,
            "retained": int(holding), "max_retained": MAX_RETAINED,
            "bytes": _holding_bytes(conn, target), "max_bytes": TARGET_TOTAL_BYTES}


def quota_status(*, target: str = "runtime-container") -> dict[str, Any]:
    return _quota(_conn(), target)


def _heal_before_capacity_refusal(target: str) -> None:
    """Kør den idempotente ``sweep`` FØR en afvisning, hvis antal-loftet ser fuldt ud.

    Målt 14/12-2026: «24 bevarede worktrees» var spøgelsesrækker (mapper væk) — en falsk
    kapacitetsfejl. Den planlagte time-runde lukker ikke vinduet mellem manuel oprydning og
    næste runde. Kører UDEN FOR reservationens transaktion (``_set`` åbner egen forbindelse, og
    ``connect()`` ruller en åben transaktion tilbage) og kun når loftet er nået, så normal
    reservation ikke betaler for den. Fejl her må aldrig blokere reservationen.
    """
    try:
        if _quota(_conn(), target)["retained"] >= MAX_RETAINED:
            sweep()
    except Exception:
        logger.warning("worktree-sweep foer kapacitetsafvisning fejlede", exc_info=True)


# --- reservation + oprettelse ---------------------------------------------------------------------------

def reserve(*, owner_user_id: str, assignment_id: str, repo_path: str, base_ref: str = "HEAD",
            target: str = "runtime-container") -> dict[str, Any]:
    """Reserver plads og en plads i kvoten ATOMISK. Intet er oprettet paa disk endnu."""
    owner = _require(owner_user_id, "owner_user_id")
    agreed_row = _conn().execute("SELECT base_commit FROM agent_assignments WHERE assignment_id=?",
                                 (assignment_id,)).fetchone()
    agreed = str(agreed_row["base_commit"] or "") if agreed_row else ""
    try:
        repo = g.validate_repo(repo_path, allowed_workspace_roots())
        base = g.resolve_commit(repo, agreed if agreed and base_ref in ("", "HEAD") else base_ref)
        if agreed and base != agreed:
            raise ContractError("INVALID_SCOPE", f"baseline {base[:12]} != aftalt {agreed[:12]}")
        reserved = _estimate_bytes(repo, base) + WORKING_ALLOWANCE_BYTES
    except g.GitError as exc:
        raise ContractError("INVALID_SCOPE", f"workspace afvist: {exc.detail}") from exc
    root = worktree_root()
    root.mkdir(parents=True, exist_ok=True)
    _heal_before_capacity_refusal(target)
    conn = _conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        a = conn.execute("SELECT agent_id, owner_user_id, status FROM agent_assignments WHERE assignment_id=?",
                         (assignment_id,)).fetchone()
        if a is None or a["owner_user_id"] != owner or a["status"] not in ("queued", "active", "waiting"):
            raise ContractError("INVALID_SCOPE", "ukendt eller afsluttet assignment for denne ejer")
        if conn.execute("SELECT 1 FROM agent_worktrees WHERE assignment_id=?", (assignment_id,)).fetchone():
            raise ContractError("INVALID_SCOPE", "assignmentet har allerede et worktree")
        q = _quota(conn, target)
        if q["writing"] >= MAX_CONCURRENT_WRITING:
            raise ContractError("CAPACITY", f"{MAX_CONCURRENT_WRITING} samtidige skrivende worktrees")
        if q["retained"] >= MAX_RETAINED:
            raise ContractError("CAPACITY", f"{MAX_RETAINED} bevarede worktrees paa targetet")
        if reserved > PER_ASSIGNMENT_BYTES:
            raise ContractError("CAPACITY", "repoet overskrider kvoten pr. assignment")
        if q["bytes"] + reserved > TARGET_TOTAL_BYTES:
            raise ContractError("CAPACITY", "targetets samlede worktree-kvote er brugt")
        free, floor = _free_floor(str(root))
        if free - reserved < floor:
            raise ContractError("CAPACITY", "for lidt ledig plads paa volumen")
        wid = f"wt-{uuid.uuid4().hex[:16]}"
        agent_id = a["agent_id"]
        path = str(root / g.safe_name(agent_id, "agent_id") / g.safe_name(assignment_id, "assignment_id"))
        now = _now_iso()
        conn.execute(
            "INSERT INTO agent_worktrees (worktree_id, assignment_id, agent_id, owner_user_id, target, "
            "repo_path, base_commit, branch, path, status, reserved_bytes, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?, 'reserved', ?, ?, ?)",
            (wid, assignment_id, agent_id, owner, target, repo, base, f"agent/{assignment_id}", path,
             reserved, now, now))
        conn.execute("UPDATE agent_assignments SET base_commit=?, base_repo=?, base_branch=? "
                     "WHERE assignment_id=?", (base, repo, f"agent/{assignment_id}", assignment_id))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return get(worktree_id=wid) or {}


def get(*, worktree_id: str) -> dict[str, Any] | None:
    return _row(_conn().execute("SELECT * FROM agent_worktrees WHERE worktree_id=?", (worktree_id,)).fetchone())


def get_for_assignment(*, owner_user_id: str, assignment_id: str) -> dict[str, Any] | None:
    return _row(_conn().execute("SELECT * FROM agent_worktrees WHERE assignment_id=? AND owner_user_id=?",
                                (assignment_id, owner_user_id)).fetchone())


def repo_path_for_agent(*, owner_user_id: str, agent_id: str) -> str:
    """Repo-stien agenten allerede arbejder i — kilden naar et NYT assignment skal have sit eget worktree.

    ``repo_path`` findes kun paa worktree-raekken, ikke paa assignmentet. Derfor kunne
    ``followup_agent`` ikke provisionere: den havde intet at give ``provision``. En agent
    kan have flere assignments gennem sit liv, men de arbejder paa samme repo, saa den
    nyeste raekke er den rigtige arv. Tom streng = agenten har aldrig haft et worktree.
    """
    try:
        row = _conn().execute(
            "SELECT repo_path FROM agent_worktrees WHERE agent_id=? AND owner_user_id=? "
            "ORDER BY created_at DESC LIMIT 1",
            (str(agent_id or ""), str(owner_user_id or ""))).fetchone()
        return str(row["repo_path"] or "") if row is not None else ""
    except Exception:  # noqa: BLE001 — et manglende opslag maa ikke vaelte followup
        return ""


def base_for_agent(*, owner_user_id: str, agent_id: str) -> str:
    """Den aftalte base paa agentens seneste worktree — det et nyt forsoeg skal genbruge."""
    row = _conn().execute(
        "SELECT base_commit FROM agent_worktrees WHERE agent_id=? AND owner_user_id=? "
        "ORDER BY created_at DESC, rowid DESC LIMIT 1", (agent_id, owner_user_id)).fetchone()
    return str(row["base_commit"] or "") if row is not None else ""


def get_for_run(*, run_id: str) -> dict[str, Any] | None:
    """Worktree'et for det run der kører lige nu — ``None`` hvis agenten ikke har ét.

    Opslaget gaar gennem ``agent_runs``, fordi det er den eneste tabel der ALTID kender
    baade ``run_id`` og ``assignment_id``. Agent-dict'en goer ikke: den baerer kun
    ``agent_id``, og en agent kan have flere assignments gennem sit liv.

    Findes for at loekken kan maale hvad agenten faktisk gjorde, frem for hvilket
    vaerktoejsnavn den brugte. Se ``_InProcessLoopIO.wrote_something``.
    """
    try:
        row = _conn().execute(
            "SELECT assignment_id, owner_user_id FROM agent_runs WHERE run_id=?",
            (str(run_id or ""),)).fetchone()
        if row is None or not row["assignment_id"]:
            return None
        return get_for_assignment(owner_user_id=str(row["owner_user_id"] or ""),
                                  assignment_id=str(row["assignment_id"]))
    except Exception:  # noqa: BLE001 — et manglende opslag maa ikke vaelte loekken
        return None


def _set(worktree_id: str, **fields: Any) -> None:
    conn = _conn()
    cols = ", ".join(f"{k}=?" for k in fields)
    conn.execute(f"UPDATE agent_worktrees SET {cols}, updated_at=? WHERE worktree_id=?",
                 (*fields.values(), _now_iso(), worktree_id))
    conn.commit()


def materialize(*, worktree_id: str) -> dict[str, Any]:
    """Opret selve git-worktree'et. Alt-eller-intet: ved fejl ryddes det halve, og reservationen frigives."""
    wt = get(worktree_id=worktree_id)
    if wt is None or wt["status"] != "reserved":
        raise ContractError("INVALID_TRANSITION", "worktree'et kan ikke oprettes fra denne tilstand")
    root = worktree_root()
    if not g.path_is_inside(wt["path"], str(root)):
        raise ContractError("INVALID_SCOPE", "worktree-stien ligger uden for roden")
    _set(worktree_id, status="creating")                  # FOER git: et crash her efterlader et spor
    try:
        os.makedirs(os.path.dirname(wt["path"]), exist_ok=True)
        g.add_worktree(wt["repo_path"], wt["path"], wt["branch"], wt["base_commit"])
        gitdir = g.read_gitdir(wt["repo_path"], wt["path"])
        agd.create(wt["repo_path"], wt["path"], wt["branch"], wt["base_commit"])
    except (g.GitError, OSError) as exc:
        logger.warning("worktree %s kunne ikke oprettes", worktree_id, exc_info=True)
        _discard_partial(wt)
        _set(worktree_id, status="failed", last_error=str(exc)[:300], closed_at=_now_iso())
        raise ContractError("INVALID_SCOPE", f"worktree kunne ikke oprettes: {exc}") from exc
    # Grundlaget skal vaere DET AFTALTE, ikke bare noget der kunne oprettes.
    # `add_worktree` faar en SHA, saa HEAD boer stemme — men et worktree der
    # alligevel staar et andet sted (fx fordi grenen fandtes i forvejen) giver
    # en agent et trae hvor modulerne ikke er dem opgaven blev accepteret paa.
    # Maalt 8/12-2026: fire agenter fik et trae fra `main` i stedet for
    # `retention/g2` og afviste korrekt — men foerst efter modellen var startet.
    # Kontrollen her flytter den afvisning til FOER agenten aktiveres.
    try:
        faktisk = g.current_head(wt["path"])
    except g.GitError as exc:
        logger.warning("worktree %s: HEAD kunne ikke laeses", worktree_id, exc_info=True)
        _discard_partial(wt)
        _set(worktree_id, status="failed", last_error=f"HEAD kunne ikke laeses: {exc}"[:300],
             closed_at=_now_iso())
        raise ContractError("INVALID_SCOPE", "worktree'ets HEAD kunne ikke verificeres") from exc
    if faktisk != wt["base_commit"]:
        logger.warning("worktree %s staar paa %s, aftalt var %s", worktree_id, faktisk[:12],
                       str(wt["base_commit"])[:12])
        _discard_partial(wt)
        _set(worktree_id, status="failed",
             last_error=f"HEAD {faktisk[:12]} != aftalt grundlag {str(wt['base_commit'])[:12]}",
             closed_at=_now_iso())
        raise ContractError(
            "INVALID_SCOPE",
            f"worktree'ets grundlag er {faktisk[:12]}, ikke det aftalte "
            f"{str(wt['base_commit'])[:12]} — opgaven afvises foer agenten aktiveres")
    problem = bl.state_problem(bl.measure_state({**wt, "gitdir": gitdir}, pristine=True))
    if problem:
        _discard_partial(wt)
        _set(worktree_id, status="failed", last_error=problem[:300], closed_at=_now_iso())
        raise ContractError("INVALID_SCOPE", f"worktree'ets grundlag kunne ikke verificeres: {problem}"[:300])
    _set(worktree_id, status="active", gitdir=gitdir)
    return get(worktree_id=worktree_id) or {}


def _prune_empty_parent(path: str) -> None:
    """Fjern den nu tomme foraelder (``agent-<hash>/``) efter et worktree er revet ned.

    12/10-2026: ``materialize()`` opretter foraelderen via ``os.makedirs(dirname)``, men
    oprydningen fjernede kun barnet og ``.gitdir``-soesteren. Maalt: to tomme
    ``agent-<hash>/``-skaller stod tilbage fra 8/10 — samme fejlklasse som ``workspaces/t``:
    en oprettelsesvej uden en tilsvarende oprydning. Fjerner KUN naar mappen er tom OG
    ligger under worktree-roden; ``os.rmdir`` fejler paa en ikke-tom mappe, saa intet
    indhold kan gaa tabt, og roden selv roeres aldrig.
    """
    parent = os.path.dirname(os.path.realpath(path))
    root = os.path.realpath(str(worktree_root()))
    if parent == root or not parent.startswith(root + os.sep):
        return
    try:
        os.rmdir(parent)
    except OSError:
        pass  # ikke tom, eller allerede væk — begge er fine


def _discard_partial(wt: dict[str, Any]) -> None:
    try:
        g.remove_worktree(wt["repo_path"], wt["path"], wt["branch"])
    except g.GitError:
        shutil.rmtree(wt["path"], ignore_errors=True)
        logger.warning("delvist worktree %s ryddet med rmtree", wt["worktree_id"], exc_info=True)
    agd.remove(wt["repo_path"], wt["path"])
    _prune_empty_parent(wt["path"])


def provision(*, owner_user_id: str, assignment_id: str, repo_path: str, base_ref: str = "HEAD",
              target: str = "runtime-container") -> dict[str, Any]:
    """reserve + materialize som ét skridt; ved fejl er intet efterladt og reservationen frigivet."""
    wt = reserve(owner_user_id=owner_user_id, assignment_id=assignment_id, repo_path=repo_path,
                 base_ref=base_ref, target=target)
    return materialize(worktree_id=wt["worktree_id"])


# --- kvote under arbejdet ----------------------------------------------------------------------------------

def writes_allowed(*, worktree_id: str) -> bool:
    wt = get(worktree_id=worktree_id)
    return bool(wt and wt["status"] == "active" and not wt["over_quota"])


def check_growth(*, worktree_id: str) -> dict[str, Any]:
    """Maal diskforbruget. Over kvoten (eller for lidt ledig plads) stopper NYE skrivninger og bevarer
    tilstanden - der ryddes aldrig automatisk."""
    wt = get(worktree_id=worktree_id)
    if wt is None or wt["status"] != "active":
        return {"over_quota": False, "size_bytes": (wt or {}).get("size_bytes", 0)}
    size = g.tree_size(wt["path"]) + g.tree_size(agd.gitdir_path(wt["path"]))
    free, floor = _free_floor(wt["path"])
    over = size > PER_ASSIGNMENT_BYTES or free < floor
    _set(worktree_id, size_bytes=size, over_quota=1 if over else 0,
         last_error="over kvote - nye skrivninger stoppet" if over else wt["last_error"])
    return {"over_quota": over, "size_bytes": size}


# --- aflevering ---------------------------------------------------------------------------------------------

def snapshot_for_assignment(*, assignment_id: str) -> dict[str, Any] | None:
    """Ved terminalt udfald: gem diff, aendrede filer og commits som artefakter, og bevar worktree'et
    (``retained``). Aendrer aldrig noget i hovedgrenen. ``None`` hvis assignmentet ikke har et."""
    conn = _conn()
    row = conn.execute("SELECT * FROM agent_worktrees WHERE assignment_id=?", (assignment_id,)).fetchone()
    if row is None:
        return None
    # Et senere run i SAMME worktree (genoptagelse/rettelse efter foerste terminale udfald) staar
    # i ``retained``. Foer sprang vi det over, og det nye runs diff.patch blev tom/forældet.
    # Et retained worktree genfotograferes derfor, saa laenge mappen stadig findes.
    if row["status"] not in ("active", "retained"):
        return None
    if row["status"] == "retained" and not os.path.isdir(row["path"] or ""):
        return None
    wt = dict(row)
    summary = _write_handoff(wt)
    fields: dict[str, Any] = {"status": "retained", "last_error": "; ".join(summary["errors"])[:300],
                              "retained_at": (wt.get("retained_at") if wt["status"] == "retained"
                                              and wt.get("retained_at") else _now_iso())}
    if os.path.isdir(wt["path"]):
        fields["size_bytes"] = g.tree_size(wt["path"]) + g.tree_size(agd.gitdir_path(wt["path"]))
    _set(wt["worktree_id"], **fields)
    return summary


# --- holdbar overdragelse -----------------------------------------------------------------------------------

NO_MANIFEST = "intet manifest"
HANDOFF_FILES = ("diff.patch", "changes.json", "worktree.bundle", "index.patch")


def handoff_ref(assignment_id: str) -> str:
    """Holdbar ref til den linkede worktrees HEAD. Slettes ikke af oprydningen."""
    return "refs/agent-handoff/" + g.safe_name(assignment_id, "assignment_id")


def _write_handoff(wt: dict[str, Any]) -> dict[str, Any]:
    """Maal, og persister diff, commits (bundle), staged indhold og et manifest med checksums.
    Manifestet skrives KUN naar alt andet lykkedes; det indeholder ingen tidsstempler, saa en
    gentaget overdragelse af samme tilstand er identisk."""
    from core.runtime import db_agent_artifacts as art

    conn, aid = _conn(), wt["assignment_id"]
    last = conn.execute("SELECT run_id, provider, model FROM agent_runs WHERE assignment_id=? "
                        "ORDER BY attempt_no DESC LIMIT 1", (aid,)).fetchone()
    run_id = last["run_id"] if last else ""
    summary: dict[str, Any] = {"worktree_id": wt["worktree_id"], "branch": wt["branch"],
                               "base_commit": wt["base_commit"], "artifacts": {}, "errors": []}
    common = dict(agent_id=wt["agent_id"], run_id=run_id, assignment_id=aid,
                  owner_user_id=wt["owner_user_id"])

    def store(name: str, data: bytes | str) -> None:
        try:
            art.write_artifact(name=name, data=data, **common)
            summary["artifacts"][name] = art.artifact_ref(run_id, name)
        except Exception as exc:                          # f.eks. ArtifactTooLarge: worktree'et bevares
            logger.warning("%s kunne ikke gemmes for %s", name, aid, exc_info=True)
            summary["errors"].append(f"{name}: {type(exc).__name__}")

    # Maales FOER diff_against, som stager alt og dermed ville overskrive agentens index.
    state = bl.measure_state(wt)
    summary["baseline"] = state
    summary["baseline_violations"] = state["violations"]
    summary["errors"] += state["errors"]
    try:
        summary["reflog"] = bl.classify_reflog(wt, state)
        staged = b""
        for name, gitdir, index in bl._gitdirs(wt):
            if (state["gitdirs"].get(name) or {}).get("staged_not_on_disk"):
                staged += g.run_git(["diff", "--cached", "--binary", "--no-ext-diff", wt["base_commit"]],
                                    cwd=wt["path"], env={"GIT_DIR": gitdir, "GIT_WORK_TREE": wt["path"],
                                                         "GIT_INDEX_FILE": index}).stdout
        diff = g.diff_against(wt["gitdir"], wt["path"], wt["base_commit"])
        files = g.changed_files(wt["gitdir"], wt["path"], wt["base_commit"])
        agd.import_agent_work(wt["repo_path"], wt["path"], wt["branch"], aid)
        tips = {name: m["head"] for name, m in state["gitdirs"].items()}
        if tips.get("linked") not in (None, "", wt["base_commit"]):
            g.run_git(["update-ref", handoff_ref(aid), tips["linked"]], cwd=wt["repo_path"])
        bundle = Path(wt["path"]).parent / f"{aid}.bundle.tmp"
        commits = g.bundle_refs(wt["repo_path"], [agd.work_ref(aid), handoff_ref(aid),
                                                  f"refs/heads/{wt['branch']}"],
                                wt["base_commit"], str(bundle))
    except (g.GitError, OSError) as exc:
        logger.warning("kunne ikke laese aendringerne i %s", wt["worktree_id"], exc_info=True)
        summary["errors"].append(f"git: {getattr(exc, 'detail', None) or exc}"[:200])
        return summary
    summary.update(files=len(files), commits=len(commits), diff_bytes=len(diff))
    store("diff.patch", diff)
    store("changes.json", json.dumps({"base_commit": wt["base_commit"], "branch": wt["branch"],
                                      "files": files, "commits": commits}, ensure_ascii=False, indent=2))
    if commits:
        store("worktree.bundle", bundle.read_bytes())
        bundle.unlink(missing_ok=True)
    if staged:
        store("index.patch", staged)
    if summary["errors"]:
        return summary
    checksums = {n: rec["sha256"] for n in HANDOFF_FILES
                 if (rec := art.get_artifact_record(run_id=run_id, name=n))}
    a = conn.execute("SELECT base_ref FROM agent_assignments WHERE assignment_id=?", (aid,)).fetchone()
    store("handoff.json", json.dumps({
        "assignment_id": aid, "worktree_id": wt["worktree_id"], "run_id": run_id,
        "repository": wt["repo_path"], "branch": wt["branch"], "base_commit": wt["base_commit"],
        "base_ref": str(a["base_ref"] or "") if a else "", "tips": tips, "commits": commits,
        "files": files, "checksums": checksums,
        "baseline_violations": state["violations"],
        "attribution": {"agent_id": wt["agent_id"], "owner_user_id": wt["owner_user_id"],
                        "provider": str(last["provider"] or "") if last else "",
                        "model": str(last["model"] or "") if last else ""},
    }, ensure_ascii=False, sort_keys=True, indent=2))
    return summary


def _read_handoff(wt: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    """Seneste manifest + alle dets artefakter, checksum-verificeret mod disken."""
    rows = _conn().execute("SELECT run_id, path, sha256 FROM agent_artifacts WHERE assignment_id=? AND "
                           "name='handoff.json' ORDER BY updated_at DESC, rowid DESC LIMIT 1",
                           (wt["assignment_id"],)).fetchall()
    if not rows:
        return None, NO_MANIFEST
    try:
        return _checked_manifest(wt, rows[0])
    except (OSError, ValueError, KeyError) as exc:
        logger.warning("overdragelsen for %s kunne ikke laeses", wt["assignment_id"], exc_info=True)
        return None, f"artefakt kunne ikke laeses: {type(exc).__name__}"


def _checked_manifest(wt: dict[str, Any], row: Any) -> tuple[dict[str, Any] | None, str]:
    from core.runtime import db_agent_artifacts as art

    raw = Path(row["path"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != row["sha256"]:
        return None, "manifestet er korrupt"
    manifest = json.loads(raw)
    for name, digest in manifest["checksums"].items():
        rec = art.get_artifact_record(run_id=row["run_id"], name=name)
        if not rec or hashlib.sha256(Path(rec["path"]).read_bytes()).hexdigest() != digest:
            return None, f"{name} mangler eller har forkert checksum"
    if "diff.patch" not in manifest["checksums"] or manifest["base_commit"] != wt["base_commit"]:
        return None, "manifestet passer ikke til worktree'et"
    return manifest, ""


def handoff_has_work(wt: dict[str, Any]) -> bool:
    manifest, _ = _read_handoff(wt)
    return bool(manifest and (manifest["files"] or manifest["commits"]))


def verify_handoff(wt: dict[str, Any], *, current: bool = True) -> str:
    """Tom streng naar overdragelsen er intakt og (``current``) svarer til det der staar i worktree'et nu."""
    manifest, problem = _read_handoff(wt)
    if manifest is None:
        return problem
    if not current or not os.path.isdir(wt["path"]):
        return ""
    state = bl.measure_state(wt)
    if state["errors"]:
        return "worktree'et kan ikke maales"
    if {n: m["head"] for n, m in state["gitdirs"].items()} != manifest["tips"]:
        return "HEAD er flyttet siden overdragelsen"
    try:
        diff = g.review_diff_against(wt["gitdir"], wt["path"], wt["base_commit"])
    except (g.GitError, OSError) as exc:
        logger.warning("overdragelsen for %s kunne ikke sammenlignes: %s", wt["worktree_id"], exc)
        return f"worktree'et kan ikke maales: {type(exc).__name__}"
    if hashlib.sha256(diff).hexdigest() != manifest["checksums"]["diff.patch"]:
        return "worktree'et er aendret siden overdragelsen"
    return ""


@contextlib.contextmanager
def worktree_lock(worktree_id: str, *, blocking: bool = True):
    """Udelukker oprydning og integration fra hinanden paa tvaers af processer. Yielder ``False`` naar
    laasen er optaget og ``blocking`` er fravalgt."""
    directory = worktree_root().parent / "agent-worktree-locks"
    directory.mkdir(parents=True, exist_ok=True)
    with open(directory / g.safe_name(worktree_id, "worktree_id"), "w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        except BlockingIOError:  # ventet udfald: en anden holder laasen, kalderen faar False
            yield False
            return
        yield True


# --- beslutning + retention ---------------------------------------------------------------------------------

def decide(*, owner_user_id: str, worktree_id: str, decision: str) -> dict[str, Any]:
    """Registrer ejerens/approverens beslutning om det bevarede arbejde. Selve integrationen i hovedgrenen
    sker ikke her - kun at den er afgjort, saa oprydningsuret kan starte.

    Tre valg, fordi der er tre aerlige udfald og kun to af dem rydder:

    * ``integrated`` - arbejdet er i hovedgrenen; worktree'et er en kopi og ryddes efter 7 dage.
    * ``discarded``  - arbejdet skal ikke bruges; ryddes efter 7 dage.
    * ``kept``       - gem til senere. Har sin EGEN frist (90 dage), fordi et "gem" der ryddes
      som et "afvis" ikke er et valg men en forsinket afvisning.
    """
    if decision not in ("integrated", "discarded", "kept"):
        raise ContractError("INVALID_TRANSITION", decision)
    owner = _require(owner_user_id, "owner_user_id")
    wt = get(worktree_id=worktree_id)
    if wt is None or wt["owner_user_id"] != owner:
        raise ContractError("INVALID_SCOPE", "ukendt worktree for denne ejer")
    if wt["status"] != "retained":
        raise ContractError("INVALID_TRANSITION", f"kan ikke afgoeres fra {wt['status']}")
    _set(worktree_id, status="decided", decision=decision, decided_at=_now_iso())
    return get(worktree_id=worktree_id) or {}


def _verified_remove(wt: dict[str, Any]) -> bool:
    """Fjern et worktree - KUN hvis posten, ejeren og stien hænger sammen. Returnerer om det lykkedes."""
    root = worktree_root()
    expected = str(root / wt["agent_id"] / wt["assignment_id"])
    if os.path.realpath(wt["path"]) != os.path.realpath(expected) or not g.path_is_inside(wt["path"], str(root)):
        logger.error("oprydning afvist: %s peger paa %s, forventede %s", wt["worktree_id"], wt["path"], expected)
        return False
    owner_ok = _conn().execute("SELECT 1 FROM agent_assignments WHERE assignment_id=? AND owner_user_id=? "
                               "AND agent_id=?", (wt["assignment_id"], wt["owner_user_id"],
                                                  wt["agent_id"])).fetchone()
    if not owner_ok:
        logger.error("oprydning afvist: ejer/agent passer ikke til assignment for %s", wt["worktree_id"])
        return False
    # Et ikke-integreret og ikke-kasseret resultat maa ikke rives ned uden en verificeret kopi.
    if wt.get("decision") not in ("integrated", "discarded") and verify_handoff(wt) and not _archive(wt):
        logger.error("oprydning afvist: %s har ingen verificeret overdragelse", wt["worktree_id"])
        return False
    try:
        g.remove_worktree(wt["repo_path"], wt["path"], wt["branch"])
    except g.GitError:
        logger.warning("oprydning af %s fejlede", wt["worktree_id"], exc_info=True)
        return False
    agd.remove(wt["repo_path"], wt["path"])
    _prune_empty_parent(wt["path"])
    return True


def _archive(wt: dict[str, Any]) -> bool:
    """Skriv og verificer overdragelsen (diff, bundle, manifest) foer fysisk oprydning."""
    try:
        summary = _write_handoff(wt)
        problem = "; ".join(summary["errors"]) or verify_handoff(wt)
    except Exception:
        logger.warning("arkivering af %s fejlede - worktree'et bevares", wt["worktree_id"], exc_info=True)
        return False
    if problem:
        logger.warning("arkivering af %s ufuldstaendig - bevares: %s", wt["worktree_id"], problem)
    return not problem


def _ghost_work_safe(wt: dict[str, Any]) -> bool:
    """Er der INTET unikt arbejde tilbage uden for den manglende mappe? Sandt kun naar agentens
    importerede tip (``refs/agent-work/<asg>``, evt. hentet fra den private gitdir) er fuldt merget
    i ``main``/``HEAD`` - eller slet ikke findes. Kan vi ikke afgoere det, er svaret nej."""
    repo, path, aid = wt["repo_path"], wt["path"], wt["assignment_id"]
    if not repo or not os.path.isdir(repo):
        return False
    try:
        tip = agd.import_agent_work(repo, path, wt["branch"], aid) if os.path.isdir(agd.gitdir_path(path)) \
            else None
        if tip is None and g.ref_exists(repo, agd.work_ref(aid)):
            tip = g.run_git(["rev-parse", "--verify", f"{agd.work_ref(aid)}^{{commit}}"],
                            cwd=repo).stdout.decode().strip()
        tips = [tip] if tip else []
        for extra in (f"refs/heads/{wt['branch']}", handoff_ref(aid)):     # commits fra det linkede worktree
            if g.ref_exists(repo, extra):
                tips.append(g.resolve_commit(repo, extra))
        return all(t == wt["base_commit"] or any(g.is_ancestor(repo, t, ref) for ref in ("main", "HEAD"))
                   for t in tips)
    except Exception:  # noqa: BLE001 — usikkerhed betyder bevar
        logger.warning("ghost-tjek af %s fejlede - bevares", wt["worktree_id"], exc_info=True)
        return False


def _release_ghost(wt: dict[str, Any], t: datetime) -> bool:
    """Luk en post hvis mappe er væk, efter verificeret sti/ejer og at intet unikt arbejde gaar tabt."""
    root = worktree_root()
    expected = str(root / wt["agent_id"] / wt["assignment_id"])
    if os.path.realpath(wt["path"]) != os.path.realpath(expected) or not g.path_is_inside(wt["path"], str(root)):
        return False
    if not _ghost_work_safe(wt):
        return False
    agd.remove(wt["repo_path"], wt["path"])    # kun den private gitdir-soester + det merged ref
    _prune_empty_parent(wt["path"])
    _set(wt["worktree_id"], status="removed", closed_at=_iso(t),
         last_error="worktree var væk fra disken; arbejdet er merget i main eller intet")
    return True


def drift_report() -> dict[str, Any]:
    """Skrivebeskyttet vagt: poster der holder kvote (HOLDING) men hvis sti ikke findes paa disken."""
    ghosts = []
    for r in _conn().execute("SELECT worktree_id, assignment_id, status, path FROM agent_worktrees "
                             f"WHERE status IN ({','.join('?' * len(HOLDING))})", HOLDING).fetchall():
        if r["status"] not in ("reserved", "creating") and not os.path.isdir(r["path"]):
            ghosts.append({"worktree_id": r["worktree_id"], "assignment_id": r["assignment_id"],
                           "status": r["status"]})
    return {"ghost_count": len(ghosts), "ghosts": ghosts}


def sweep(*, now: datetime | None = None) -> dict[str, list[str]]:
    """Retentionrunde. Afgjort + 7 dage -> fjernes. Ubehandlet: opmaerksomhed efter 14 dage, arkiveres
    (diff + commits) og fjernes efter 30. ``unknown``/stale ``creating`` blokerer ALT og roeres ikke.

    ``active`` gennemloebes udelukkende for at lukke en post hvis mappe er vaek — et levende
    assignment roeres aldrig. Maalt 15/12-2026: ``wt-b29113d99ecd4d41`` stod ``active`` i fem doegn
    med en mappe der ikke fandtes, talte i COUNTED mod MAX_RETAINED, og blev aldrig ryddet: baade
    sweep (denne funktion) og ``reconcile`` sprang den over — og ``reconcile`` kaldes desuden intet
    sted i drift. Tre Task-kald blev afvist med CAPACITY «24 bevarede worktrees» mens loftet reelt
    var 22 retained + 2 active.
    """
    t = now or datetime.now(UTC)
    out: dict[str, list[str]] = {"removed": [], "archived": [], "attention": [], "blocked": [], "stale": []}
    conn = _conn()
    for row in conn.execute("SELECT worktree_id FROM agent_worktrees WHERE status IN ('retained','decided',"
                            "'unknown','creating','active')").fetchall():
        with worktree_lock(row["worktree_id"], blocking=False) as free:
            if not free:                          # en integration holder det
                out["blocked"].append(row["worktree_id"])
                continue
            wt = get(worktree_id=row["worktree_id"])          # tilstanden kan vaere skiftet
            if wt is not None:
                _sweep_one(wt, t, out)
    return out


def _sweep_one(wt: dict[str, Any], t: datetime, out: dict[str, list[str]]) -> None:
    wid = wt["worktree_id"]
    if wt["status"] == "unknown":
        out["blocked"].append(wid)
    elif wt["status"] == "active":
        # Et aktivt assignment hvis mappe er vaek kan ikke laengere skrive, men posten holder
        # stadig en plads i COUNTED. Samme forsigtighed som en spoegelsespost: kun luk naar
        # intet unikt arbejde gaar tabt (_release_ghost -> _ghost_work_safe). Er tip'en ugrenet,
        # blokeres posten og gitdir'en bevares som bevis. En post med mappen intakt roeres ikke.
        if not os.path.isdir(wt["path"]):
            (out["removed"] if _release_ghost(wt, t) else out["blocked"]).append(wid)
    elif wt["status"] == "creating":
        if t - _parse(wt["updated_at"]) > STALE_CREATING:
            out["stale"].append(wid)
            _set(wid, status="unknown", last_error="oprettelse uafklaret efter genstart")
    elif wt["status"] == "decided":
        frist = REMOVE_AFTER_KEPT if wt["decision"] == "kept" else REMOVE_AFTER_DECISION
        # En AFGJORT raekke hvis worktree allerede er væk fra disken bevarer intet: arbejdet
        # ligger i artefakterne, og der er ingen fortrydelsesret at værne om — selve fristen
        # findes for at nogen kan fortryde FOER worktree'et rives ned. Stod den alligevel og
        # ventede, holdt den kvoten som en spogelsespost. Maalt 14/11-2026: 20 ``decided`` +
        # 4 ``retained`` = 24/24 med 0 mapper paa disk, og al skrivende uddelegering var
        # blokeret af en bogholderifejl frem for af kapacitet.
        if not os.path.isdir(wt["path"]):
            _set(wid, status="removed", closed_at=_iso(t),
                 last_error="worktree var allerede væk fra disken ved retention")
            out["removed"].append(wid)
        elif t - _parse(wt["decided_at"]) >= frist and _verified_remove(wt):
            _set(wid, status="removed", closed_at=_iso(t))
            out["removed"].append(wid)
    elif not os.path.isdir(wt["path"]):
        # Spogelsespost: mappen er revet ned uden om databasen (manuel oprydning). Frigoer kun
        # naar intet unikt arbejde gaar tabt; ellers staar den som blokeret, ikke som fjernet.
        (out["removed"] if _release_ghost(wt, t) else out["blocked"]).append(wid)
    else:   # retained, ubehandlet
        age = t - _parse(wt["retained_at"] or wt["updated_at"])
        if age >= ARCHIVE_AFTER:
            if _archive(wt) and _verified_remove(wt):
                _set(wid, status="archived", closed_at=_iso(t))
                out["archived"].append(wid)
            else:
                out["blocked"].append(wid)
        elif age >= ATTENTION_AFTER:
            out["attention"].append(wid)


def _mergede_grene(repo: str, cache: dict[str, set[str]]) -> set[str]:
    """Grennavne der er fuldt merget i ``main`` — ét git-kald pr. repo, ikke pr. raekke.

    Self-safe: kan vi ikke laese git, svarer vi det tomme saet, og saa bliver
    ingen post filtreret vaek paa en paastand vi ikke kan underbygge.
    """
    if not repo:
        return set()
    if repo in cache:
        return cache[repo]
    navne: set[str] = set()
    for ref in ("main", "HEAD"):
        try:
            proc = g.run_git(["branch", "--merged", ref, "--format=%(refname:short)"],
                             cwd=repo, check=False)
        except Exception:  # noqa: BLE001 — et git-svar vi ikke kan laese maa ikke skjule arbejde
            logger.debug("pending_decisions: kunne ikke liste merged-grene i %s", repo, exc_info=True)
            break
        if proc.returncode == 0:
            navne = {n.strip() for n in proc.stdout.decode("utf-8", "replace").split() if n.strip()}
            break
    cache[repo] = navne
    return navne


def pending_decisions(*, min_age: timedelta = timedelta(0)) -> list[dict[str, Any]]:
    """Bevarede worktrees der venter paa en beslutning - altsaa arbejde nogen skal tage stilling til.

    Maalt 10/11-2026: 21 af 26 poster stod i ``retained`` uden beslutning, og de aeldste var
    fra 5/11. Uden denne liste ryddes de foerst af ``ARCHIVE_AFTER`` (30 dage), saa "ingen
    beslutning" i praksis betoed "behold i en maaned og arkivér". Det er ikke et valg, det er
    fravaeret af et. Listen er indgangen til at kraeve det.

    ## To led der ikke er en beslutning (16/11-2026)

    Listen svarede foer paa "hvilke raekker staar i retained" — ikke paa "hvilket arbejde
    skal nogen tage stilling til". Maalt 16/11 kl. 19:20: 18 af 20 poster pegede paa en
    sti der ikke fandtes paa disken, og de to resterende grene var allerede merget i
    ``main``. Indbakken bad altsaa om en beslutning om arbejde der forlaengst var paa
    plads — og Bjørn skulle svare paa den hver gang han kiggede.

    Derfor to maalte led:
    1. Worktreet skal FINDES paa disken. Er det væk, er der ingen filer at gemme.
    2. Grenen maa IKKE vaere fuldt merget i ``main``. Er den det, ER beslutningen taget:
       arbejdet ligger i hovedgrenen. Det daekker ogsaa integration der sker uden om
       ``decide()`` — fx et manuelt merge — saa posten lukker sig selv i stedet for at
       kraeve et svar paa noget der allerede er gjort.
    """
    t = datetime.now(UTC)
    out: list[dict[str, Any]] = []
    cache: dict[str, set[str]] = {}
    for r in _conn().execute("SELECT * FROM agent_worktrees WHERE status='retained' "
                             "ORDER BY retained_at, created_at").fetchall():
        wt = dict(r)
        age = t - _parse(wt["retained_at"] or wt["updated_at"])
        if age < min_age:
            continue
        if not os.path.isdir(str(wt.get("path") or "")):
            continue
        if str(wt.get("branch") or "") in _mergede_grene(str(wt.get("repo_path") or ""), cache):
            continue
        wt["age_days"] = round(age.total_seconds() / 86400, 1)
        out.append(wt)
    return out


def reconcile() -> list[str]:
    """Markér aktive/bevarede poster hvis worktree er forsvundet fra disken som ``unknown`` (ikke 'removed')."""
    bad = []
    conn = _conn()
    for r in conn.execute("SELECT worktree_id, path FROM agent_worktrees WHERE status IN "
                          "('active','retained','decided')").fetchall():
        if not os.path.isdir(r["path"]):
            _set(r["worktree_id"], status="unknown", last_error="worktree findes ikke paa disken")
            bad.append(r["worktree_id"])
    return bad
