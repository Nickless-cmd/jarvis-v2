from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import unquote, urlsplit


class WorktreeLiveDbError(RuntimeError):
    """Rejses fail-closed når en agent-worktree forsøger at pege på den delte live-DB."""


_WORKTREE_DIR_NAME = "agent-worktrees"


def _expand_path(raw: str, *, home: Path | None = None) -> Path:
    text = raw.strip()
    if home is not None and (text == "~" or text.startswith("~/")):
        suffix = text[2:] if text.startswith("~/") else ""
        return Path(home) / suffix if suffix else Path(home)
    return Path(text).expanduser()


def _env_path(
    navn: str,
    environ: Mapping[str, str] | None = None,
    *,
    home: Path | None = None,
) -> Path | None:
    """Eksplicit env-styring: en sat variabel vinder, ellers produktionsdefaulten."""
    env = os.environ if environ is None else environ
    raa = env.get(navn)
    if not raa or not raa.strip():
        return None
    return _expand_path(raa, home=home)


def account_home() -> Path:
    """Kontoens reelle hjemmemappe fra passwd-databasen — uafhængig af HOME i miljøet.

    En agent-worktree eller probe kan sætte HOME til en temp-mappe; vagten mod
    den delte live-DB skal stadig kende kontoens rigtige ~/.jarvis-v2/state/jarvis.db.
    """
    try:
        import pwd
    except ImportError:  # Windows har ingen pwd-database; miljøets HOME er det nærmeste
        return Path.home()
    try:
        return Path(pwd.getpwuid(os.getuid()).pw_dir)
    except (KeyError, OSError):  # uid uden passwd-post — fald tilbage til miljøets HOME
        return Path.home()


def live_db_path() -> Path:
    """Den delte produktionsdatabases kanoniske sti på denne konto."""
    return (account_home() / ".jarvis-v2" / "state" / "jarvis.db").resolve()


def _has_worktree_gitfile(root: Path) -> bool:
    """True når ``root/.git`` er en fil der peger på et git-worktree eller privat agent-gitdir."""
    git_marker = root / ".git"
    try:
        if not git_marker.is_file():
            return False
        lines = git_marker.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:  # ulaesbar .git-fil giver intet worktree-signal
        return False
    if not lines:
        return False
    first_line = lines[0].strip()
    if not first_line.lower().startswith("gitdir:"):
        return False
    target = first_line.split(":", 1)[1].strip()
    if not target:
        return False
    target_path = Path(target)
    if not target_path.is_absolute():
        target_path = root / target_path
    return "worktrees" in target_path.parts or target_path.name.endswith(".gitdir")


def _is_under_agent_worktrees(path: Path) -> bool:
    try:
        resolved = path.resolve()
    except OSError:  # uoploeselig sti falder tilbage til raa stidele
        resolved = path
    return _WORKTREE_DIR_NAME in resolved.parts


def is_agent_worktree(
    project_root: Path | None = None,
    *,
    cwd: Path | None = None,
) -> bool:
    """True når koden kører fra en agent-worktree eller et linked git-worktree.

    Måler mod to uafhængige tegn:
    1. ``project_root`` (default ``PROJECT_ROOT``) ligger under ``agent-worktrees/``
       eller har en ``.git``-fil der peger ind i ``.git/worktrees/`` (eller ``*.gitdir``).
    2. ``cwd`` ligger under ``agent-worktrees/`` (ved eksplicit ``cwd`` eller når
       ``project_root`` er udeladt).
    """
    root = Path(project_root) if project_root is not None else PROJECT_ROOT
    if _is_under_agent_worktrees(root) or _has_worktree_gitfile(root):
        return True
    if cwd is not None:
        return _is_under_agent_worktrees(Path(cwd))
    if project_root is not None:
        return False
    try:
        cwd_path = Path.cwd()
    except OSError:  # fjernet arbejdsmappe kan ikke oploeses
        return False
    return _is_under_agent_worktrees(cwd_path)


def _sqlite_target_to_path(candidate: Path | str) -> Path | None:
    """Normalisér sti eller SQLite ``file:``-URI til en filsystemsti, eller None for in-memory."""
    if isinstance(candidate, Path):
        text = str(candidate)
    else:
        text = str(candidate or "").strip()
    if not text or text == ":memory:":
        return None
    if text.startswith("file:"):
        parsed = urlsplit(text)
        raw_path = unquote(parsed.path or "")
        if not raw_path or raw_path == ":memory:":
            return None
        text = raw_path
    return Path(text).expanduser()


def points_to_live_db(
    candidate: Path | str,
    *,
    live_db: Path | None = None,
) -> bool:
    """True hvis ``candidate`` opløses til den delte live-DB, dens WAL/SHM-søskende
    eller en fil direkte i produktionens delte state-mappe."""
    path = _sqlite_target_to_path(candidate)
    if path is None:
        return False
    try:
        resolved = path.resolve()
        live = (Path(live_db) if live_db is not None else live_db_path()).resolve()
    except OSError:  # uoploeselig sti kan ikke verificeres mod live-DB
        return False
    live_str = str(live)
    if str(resolved) in (live_str, f"{live_str}-wal", f"{live_str}-shm", f"{live_str}-journal"):
        return True
    return resolved.parent == live.parent


def ensure_safe_db_path(
    db_path: Path | str,
    *,
    project_root: Path | None = None,
    cwd: Path | None = None,
    live_db: Path | None = None,
) -> Path:
    """Fail-closed vagt: nægt at pege på den delte live-DB fra en agent-worktree."""
    if is_agent_worktree(project_root=project_root, cwd=cwd) and points_to_live_db(
        db_path, live_db=live_db
    ):
        live = (Path(live_db) if live_db is not None else live_db_path()).resolve()
        raise WorktreeLiveDbError(
            f"worktree-isolation: nægter at pege på den delte live-DB ({live}) "
            "fra en agent-worktree. Sæt JARVIS_DB_PATH (eller JARVIS_STATE_DIR / "
            "JARVIS_HOME) til en isoleret sti uden for produktionens state-mappe."
        )
    return db_path if isinstance(db_path, Path) else Path(db_path)


class ProdConfigWriteError(RuntimeError):
    """En test-/worktree-proces forsøgte at skrive i produktionens config-mappe (runtime.json, backups, lås, tmp)."""


def test_guard_aktiv(environ: Mapping[str, str] | None = None) -> bool:
    """Test-værnet er aktivt: ``JARVIS_TEST_GUARD=1`` (sat af tests/conftest.py) ELLER pytest's egen markør (arves af børn). Samme regel som db_core."""
    env = os.environ if environ is None else environ
    return env.get("JARVIS_TEST_GUARD") == "1" or bool(env.get("PYTEST_CURRENT_TEST"))


def live_config_dir() -> Path:
    """Produktionens config-mappe på denne konto — fra passwd-databasen, IKKE fra HOME/JARVIS_HOME i miljøet (som en test kan have ændret eller glemt)."""
    return (account_home() / ".jarvis-v2" / "config").resolve()


def ensure_safe_config_path(
    path: Path | str,
    *,
    environ: Mapping[str, str] | None = None,
    project_root: Path | None = None,
    cwd: Path | None = None,
    live_config: Path | None = None,
) -> Path:
    """Fail-closed vagt for runtime.json og alt ved siden af (backups, lås, tmp) — og dermed KEK/auth-secret der bor i filen.

    I en testproces eller agent-worktree afvises enhver sti i produktionens config-mappe. I en testproces kræves desuden BEVIST isolation: stien skal ligge under en
    eksplicit ``JARVIS_HOME`` eller under systemets tmp-mappe. Mangler testmiljøet sin isolation (variabler glemt → fallback til ``~/.jarvis-v2``), AFVISES skrivningen
    i stedet for at ramme produktion. I drift (hverken test eller worktree) er værnet inert.
    """
    env = os.environ if environ is None else environ
    sti = Path(path)
    test = test_guard_aktiv(env)
    worktree = is_agent_worktree(project_root=project_root, cwd=cwd)
    if not (test or worktree):
        return sti
    try:
        loest = sti.expanduser().resolve()
        live = (Path(live_config) if live_config is not None else live_config_dir()).resolve()
    except OSError as exc:  # uopløselig sti kan ikke bevises isoleret → afvist
        raise ProdConfigWriteError(f"kan ikke verificere at {sti} er isoleret fra produktionens config ({exc}); skrivning afvist") from exc
    if loest == live or live in loest.parents:
        raise ProdConfigWriteError(
            f"{'test' if test else 'worktree'}-isolation: nægter at skrive i produktionens config-mappe ({live}). "
            "Sæt JARVIS_HOME til en isoleret mappe uden for produktionen.")
    if test:
        import tempfile
        eksplicit = env.get("JARVIS_HOME")
        roed = [Path(tempfile.gettempdir()).resolve()]
        if eksplicit:
            try:
                roed.append(Path(eksplicit).expanduser().resolve())
            except OSError:  # uopløselig JARVIS_HOME tæller ikke som bevis
                pass
        if not any(r == loest or r in loest.parents for r in roed):
            raise ProdConfigWriteError(
                f"test-isolation: {loest} ligger hverken under en eksplicit JARVIS_HOME eller under tmp — isolationen er ikke bevist (mangler testmiljøet sine variabler?); skrivning afvist.")
    return sti


def resolve_db_path(
    *,
    environ: Mapping[str, str] | None = None,
    state_dir: Path | None = None,
    project_root: Path | None = None,
    cwd: Path | None = None,
    live_db: Path | None = None,
) -> Path:
    """Fælles fail-closed DB-sti-resolver (JARVIS_DB_PATH > JARVIS_STATE_DIR > JARVIS_HOME).

    Kaster :class:`WorktreeLiveDbError` hvis koden kører fra en agent-worktree og den
    opløste sti peger på den delte live-DB eller produktionens state-mappe.
    """
    env = os.environ if environ is None else environ
    home = Path(env["HOME"]).expanduser() if environ is not None and env.get("HOME") else None

    explicit_db = _env_path("JARVIS_DB_PATH", env, home=home)
    if explicit_db is not None:
        candidate = explicit_db
    elif state_dir is not None:
        candidate = Path(state_dir) / "jarvis.db"
    else:
        explicit_state = _env_path("JARVIS_STATE_DIR", env, home=home)
        if explicit_state is not None:
            base_state = explicit_state
        else:
            explicit_home = _env_path("JARVIS_HOME", env, home=home)
            jarvis_home = explicit_home or ((home or Path.home()) / ".jarvis-v2")
            base_state = jarvis_home / "state"
        candidate = base_state / "jarvis.db"

    return ensure_safe_db_path(
        candidate,
        project_root=project_root,
        cwd=cwd,
        live_db=live_db,
    )


JARVIS_HOME = _env_path("JARVIS_HOME") or (Path.home() / ".jarvis-v2")
PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = JARVIS_HOME / "config"
SETTINGS_FILE = CONFIG_DIR / "runtime.json"
PROVIDER_ROUTER_FILE = CONFIG_DIR / "provider_router.json"
STATE_DIR = _env_path("JARVIS_STATE_DIR") or (JARVIS_HOME / "state")
DB_PATH = _env_path("JARVIS_DB_PATH") or (STATE_DIR / "jarvis.db")
LOG_DIR = JARVIS_HOME / "logs"
CACHE_DIR = JARVIS_HOME / "cache"
SESSIONS_DIR = JARVIS_HOME / "sessions"
TOOL_RESULTS_DIR = JARVIS_HOME / "tool_results"
PASTE_STORE_DIR = JARVIS_HOME / "paste_store"
AUTH_DIR = JARVIS_HOME / "auth"
AUTH_PROFILES_DIR = AUTH_DIR / "profiles"
WORKSPACES_DIR = Path(
	os.getenv("JARVIS_WORKSPACES_DIR") or (JARVIS_HOME / "workspaces")
)
WORKSPACE_TEMPLATES_DIR = PROJECT_ROOT / "workspace" / "templates"
