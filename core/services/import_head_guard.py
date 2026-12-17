"""Import-divergens-vagt — opdager hybrid-import efter checkout/branch-skift.

Incident 19393 (16-17/12-2026): jarvis-runtime bootede på main (4853f3004,
pid 2447841, 20:33:22 CET); 20:43:41 blev /media/projects/jarvis-v2 checket
ud til integrat/intelligent-ui-kandidat (f3c79b071, der tilføjer
run_event_log.wait_for_terminal_commit). Processen havde boot-importeret
run_event_log (gammel main-version UDEN funktionen); autonomous_frame_relay
blev lazy-importet bagefter (ny version MED kaldet). Python genbruger
sys.modules-objektet, så det nye kald ramte det gamle modul → 3×
AttributeError (21:37:42, 00:00:14 og 01:16:33 CET), og run.finish() kastede
FØR mark_done — in-memory-terminalen blev aldrig lukket.

Fejlformen rammer kun lazy-importerede moduler, der kalder attributter
tilføjet i den nye gren — umulig at fange ved import-tid. Vagten her gør
det, der kan gøres: måle. Ved første heartbeat-poll efter boot gemmes
træets HEAD (nøglen 'import_head_at_boot' i runtime_state_kv); herefter
sammenlignes live HEAD hvert 10. minut. Divergens → flag
'import_head_restart_required' + alarm (ntfy, central-observation og
durable background_attention). AUTO-GENSTART er bevidst IKKE målet —
restart-policyen kræver 0 aktive synlige runs; opdagelse + alarm er nok.
Reglen står i PLAYBOOKS.md: efter checkout/gren-skift genstartes BÅDE
jarvis-runtime og jarvis-api.

Restrisiko, dokumenteret: snapshot sker ved første poll (≤30 s efter boot) —
en checkout i det lille hul opdages ved næste tjek, ikke ved snapshot.
En DB-læsefejl fejler mod "nyt snapshot" (re-baseline), ikke mod alarm —
flaget fra en tidligere alarm overlever dog og forhindrer tavshed.
"""
from __future__ import annotations

import json
import logging
import subprocess
import threading
import time
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

REPO_PATH = "/media/projects/jarvis-v2"
DB_PATH = "/home/bs/.jarvis-v2/state/jarvis.db"
BOOT_KEY = "import_head_at_boot"
FLAG_KEY = "import_head_restart_required"
_CHECK_INTERVAL_S = 600.0  # ~10 min — scheduleren kalder oftere; vi trottler her

_lock = threading.Lock()
_last_check_monotonic = 0.0


def _run_git(repo: str, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", repo, *args],
        capture_output=True, text=True, timeout=15, check=True,
    )
    return proc.stdout


def _load_state(
    key: str, *, db_path: str = DB_PATH, state_path: str | None = None,
) -> str | None:
    """Læs en state-nøgle. state_path (JSON-fil) bruges i tests; ellers
    runtime_state_kv-tabellen i den levende DB. Fejler mod None — det er
    fail-open: en manglende baseline fører til re-snapshot, ikke tavshed."""
    try:
        if state_path:
            try:
                with open(state_path, encoding="utf-8") as fh:
                    data = json.load(fh) or {}
            except (FileNotFoundError, json.JSONDecodeError, OSError):  # fail-open: manglende fil = manglende baseline → re-snapshot, ikke tavshed
                return None
            val = data.get(key)
            if val is None:
                return None
            return val if isinstance(val, str) else json.dumps(val)
        import sqlite3

        conn = sqlite3.connect(db_path, timeout=5)
        try:
            row = conn.execute(
                "SELECT value_json FROM runtime_state_kv WHERE key = ?", (key,)
            ).fetchone()
            return row[0] if row else None
        finally:
            conn.close()
    except Exception as exc:
        logger.debug("import_head_guard: læsning af %s fejlede: %s", key, exc)
        return None


def _save_state(
    key: str, value_json: str, *, db_path: str = DB_PATH, state_path: str | None = None,
) -> bool:
    """Skriv en state-nøgle (runtime_state_kv, eller JSON-fil i tests)."""
    try:
        if state_path:
            try:
                with open(state_path, encoding="utf-8") as fh:
                    data = json.load(fh) or {}
            except (FileNotFoundError, json.JSONDecodeError, OSError):
                data = {}
            if value_json:
                try:
                    data[key] = json.loads(value_json)
                except json.JSONDecodeError:
                    data[key] = value_json
            else:
                data[key] = ""
            with open(state_path, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            return True
        import sqlite3

        conn = sqlite3.connect(db_path, timeout=5)
        try:
            conn.execute("PRAGMA busy_timeout = 5000")
            conn.execute(
                "INSERT INTO runtime_state_kv (key, value_json, updated_at) "
                "VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, "
                "updated_at = excluded.updated_at",
                (key, value_json, datetime.now(UTC).isoformat()),
            )
            conn.commit()
            return True
        finally:
            conn.close()
    except Exception as exc:
        logger.warning("import_head_guard: skrivning af %s fejlede: %s", key, exc)
        return False


def snapshot_boot_head(
    *, repo_path: str = REPO_PATH, db_path: str = DB_PATH, state_path: str | None = None,
) -> dict[str, Any] | None:
    """Gem træets HEAD + dirty-note som boot-markør ('import_head_at_boot').

    Kaldes ved runtime-boot (første heartbeat-poll). Overskriver en ældre
    boot-markør og rydder et forældet restart-flag — en ny boot er en ny
    baseline. Returnerer {"head", "dirty"} eller None ved git-fejl.
    """
    try:
        head = _run_git(repo_path, "rev-parse", "HEAD").strip()
        dirty = len(_run_git(repo_path, "status", "--porcelain").splitlines())
    except Exception as exc:
        logger.warning("import_head_guard: git-læsning fejlede: %s", exc)
        return None
    payload = json.dumps({
        "head": head, "dirty": dirty, "ts": datetime.now(UTC).isoformat(),
    })
    _save_state(BOOT_KEY, payload, db_path=db_path, state_path=state_path)
    if _load_state(FLAG_KEY, db_path=db_path, state_path=state_path):
        _save_state(FLAG_KEY, "", db_path=db_path, state_path=state_path)
    return {"head": head, "dirty": dirty}


def _alert(boot_head: str, live_head: str, dirty: int) -> bool:
    """Alarm ved divergens: ntfy + central-nerve + durable attention + log."""
    besked = (
        f"Import-divergens i {REPO_PATH}: runtime bootede på {boot_head[:12]}, "
        f"træet står nu på {live_head[:12]} (dirty-filer: {dirty}). "
        "Genstart jarvis-runtime OG jarvis-api (PLAYBOOKS: import-divergens)."
    )
    try:
        from core.services.central_core import central

        central().observe({
            "cluster": "runtime", "nerve": "import_head_divergence",
            "detail": besked, "boot_head": boot_head, "live_head": live_head,
        })
    except Exception as exc:
        logger.warning("import_head_guard: central-observation fejlede: %s", exc)
    try:
        from core.services.infra_sense import _notify_owner_security

        _notify_owner_security("Import-divergens — genstart påkrævet", besked)
    except Exception as exc:
        logger.warning("import_head_guard: ntfy-advarsel fejlede: %s", exc)
    try:
        from core.services.background_attention import report_background_outcome

        report_background_outcome(
            source_kind="import-head-guard",
            source_id="divergence",
            status="failed",
            severity="high",
            summary=besked,
            suggested_next_step="Genstart jarvis-runtime og jarvis-api.",
            requires_attention=True,
            safe_to_continue=True,
        )
    except Exception as exc:
        logger.warning("import_head_guard: background_attention fejlede: %s", exc)
    logger.error(
        "IMPORT-DIVERGENS: boot=%s live=%s dirty=%s — genstart jarvis-runtime + jarvis-api",
        boot_head[:12], live_head[:12], dirty,
    )
    return True


def check_import_head_divergence(
    *, repo_path: str = REPO_PATH, db_path: str = DB_PATH, state_path: str | None = None,
    force: bool = False, alert: bool = True,
) -> dict[str, Any]:
    """Sammenlign live HEAD med boot-HEAD. Divergens → alarm ÉN gang + flag.

    Status: throttled | snapshot_created | ok | divergent | error.
    Idempotent over flaget: gentagne tjek under samme divergens alarmerer
    kun første gang; et nyt snapshot (ny boot) rydder flaget.
    """
    global _last_check_monotonic
    now_mono = time.monotonic()
    if not force and (now_mono - _last_check_monotonic) < _CHECK_INTERVAL_S:
        return {"status": "throttled"}
    with _lock:
        if not force and (now_mono - _last_check_monotonic) < _CHECK_INTERVAL_S:
            return {"status": "throttled"}
        _last_check_monotonic = now_mono
        try:
            live_head = _run_git(repo_path, "rev-parse", "HEAD").strip()
        except Exception as exc:  # heartbeat-job: fejl bæres ud i status-dict i stedet for at kaste op i scheduleren
            return {"status": "error", "detail": f"git-læsning fejlede: {exc}"}
        boot_raw = _load_state(BOOT_KEY, db_path=db_path, state_path=state_path)
        if not boot_raw:
            snap = snapshot_boot_head(repo_path=repo_path, db_path=db_path, state_path=state_path)
            if snap is None:
                return {"status": "error", "detail": "kunne ikke snapshotte boot-HEAD"}
            return {"status": "snapshot_created", "snapshot": snap}
        try:
            boot = json.loads(boot_raw)
        except json.JSONDecodeError:
            boot = {"head": str(boot_raw)}
        divergens: dict[str, Any] = {
            "boot_head": str(boot.get("head") or ""),
            "live_head": live_head,
            "boot_ts": str(boot.get("ts") or ""),
        }
        if live_head == divergens["boot_head"]:
            return {"status": "ok", "head": live_head}
        flag_raw = _load_state(FLAG_KEY, db_path=db_path, state_path=state_path)
        if flag_raw:
            return {"status": "divergent", "alerted": False, **divergens}
        try:
            dirty = len(_run_git(repo_path, "status", "--porcelain").splitlines())
        except Exception:  # dirty-note er informativ; alarmen må ikke dø af en git-fejl — -1 = ukendt
            dirty = -1
        _save_state(
            FLAG_KEY,
            json.dumps({**divergens, "dirty": dirty, "ts": datetime.now(UTC).isoformat()}),
            db_path=db_path, state_path=state_path,
        )
        alerted = bool(_alert(**divergens, dirty=dirty)) if alert else False
        return {"status": "divergent", "alerted": alerted, **divergens}
