import os
from pathlib import Path

def _env_path(navn: str):
    """Eksplicit env-styring: en sat variabel vinder, ellers produktionsdefaulten."""
    raa = os.getenv(navn)
    return Path(raa).expanduser() if raa else None


JARVIS_HOME = _env_path("JARVIS_HOME") or (Path.home() / ".jarvis-v2")
PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = JARVIS_HOME / "config"
SETTINGS_FILE = CONFIG_DIR / "runtime.json"
PROVIDER_ROUTER_FILE = CONFIG_DIR / "provider_router.json"
STATE_DIR = _env_path("JARVIS_STATE_DIR") or (JARVIS_HOME / "state")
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
