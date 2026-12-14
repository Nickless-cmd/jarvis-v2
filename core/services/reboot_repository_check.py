"""Bounded, read-only repository verification after an unexpected restart."""
from __future__ import annotations

import logging
import subprocess
import tempfile
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def check_repository(repo: str | Path, *, timeout: float = 15) -> dict[str, Any]:
    checks = []
    for args in (("cat-file", "-t", "HEAD"), ("fsck", "--connectivity-only", "--no-dangling")):
        item: dict[str, Any] = {"command": list(args)}
        # fsck output may be large on a damaged repository. Avoid an unbounded
        # capture_output buffer; only the first 4 KiB is retained as evidence.
        try:
            with tempfile.TemporaryFile() as output:
                result = subprocess.run(["git", "-C", str(repo), *args],
                                        stdout=output, stderr=subprocess.STDOUT,
                                        timeout=timeout, check=False)
                output.seek(0)
                detail = output.read(4096).decode("utf-8", errors="replace")
                item.update(returncode=result.returncode, detail=detail,
                            ok=result.returncode == 0)
                if args[0] == "cat-file" and detail.strip() != "commit":
                    item["ok"] = False
        except subprocess.TimeoutExpired:
            item.update(ok=False, error="timeout")
        except OSError as exc:
            item.update(ok=False, error=type(exc).__name__)
        checks.append(item)
    return {"ok": all(x["ok"] for x in checks), "repo": str(repo),
            "checked_at": datetime.now(UTC).isoformat(), "checks": checks}


def _check_and_report(repo: str | Path, reboot_at: str) -> None:
    from core.eventbus.bus import event_bus

    result = {**check_repository(repo), "reboot_at": reboot_at}
    logger.log(logging.INFO if result["ok"] else logging.ERROR,
               "reboot repository integrity: %s", result)
    try:
        event_bus.publish("reboot.repository_integrity", result)
    except Exception:
        logger.exception("repository check could not publish its result")


def schedule_check(event: dict[str, Any]) -> bool:
    """Called by the existing once-per-process reboot detector, never by ticks."""
    if event.get("kind") != "reboot.unexpected":
        return False
    from core.runtime.config import PROJECT_ROOT

    try:
        threading.Thread(target=_check_and_report,
                         args=(PROJECT_ROOT, str(event.get("at") or "")),
                         name="reboot-repository-check", daemon=True).start()
    except RuntimeError:
        logger.exception("repository integrity check could not start")
        return False
    return True
