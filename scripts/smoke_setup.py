#!/usr/bin/env python3
"""Idempotent setup af én smoke-arm: bruger, workspace-binding, session, flag.

Bruger de eksisterende mekanismer: ``find_user_by_email`` → ``create_user`` (kun
hvis fraværende), ``create_chat_session`` og ``set_runtime_state_value``. Retur-
formen læses fra funktionerne selv — ingen gættede feltnavne.

Kører FØR API'et startes, så flaget ligger i DB'en inden runtime læser det.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

EMAIL = "ab-eval@example.invalid"
PASSWORD = "AbEval-2026!"  # noqa: literal-credential — throwaway testbruger i isoleret DB  # pragma: allowlist secret
NAME = "AB Eval"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--arm", required=True)
    ap.add_argument("--flag", type=int, required=True)
    a = ap.parse_args(argv)

    data = Path(a.data_dir)
    os.environ["HOME"] = str(data / "home")
    os.environ["JARVIS_DB_PATH"] = str(data / "jarvis.db")

    from core.identity import user_db
    from core.runtime.db import init_db

    init_db()

    user = user_db.find_user_by_email(EMAIL)
    if user is None:
        user = user_db.create_user(email=EMAIL, name=NAME, password=PASSWORD, role="owner")
    uid = str(user["user_id"])
    ws = str(user.get("workspace") or uid)

    users_json = data / "home" / ".jarvis-v2" / "config" / "users.json"
    if users_json.exists():
        d = json.loads(users_json.read_text(encoding="utf-8"))
        if not any(x.get("discord_id") == uid for x in d.get("users", [])):
            d.setdefault("users", []).append(
                {
                    "discord_id": uid,
                    "name": NAME,
                    "role": "owner",
                    "workspace": ws,
                    "created_at": "2026-12-24T21:50:16Z",
                    "app_id": "",
                    "totp_seed": "",
                }
            )
            users_json.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")

    from core.runtime.jarvisx_auth import issue_token

    token = issue_token(user_id=uid, role="owner")["token"]
    (data / "token.txt").write_text(token, encoding="utf-8")

    from core.services.chat_sessions import create_chat_session, get_session_owner

    sid_fil = data / "session.txt"
    sid = sid_fil.read_text(encoding="utf-8").strip() if sid_fil.exists() else ""
    if not sid or get_session_owner(sid) != uid:
        s = create_chat_session(title=f"smoke-{a.arm}", ejer=uid)
        sid = str(s["id"])  # get_chat_session' returform: sessionens id ligger i «id»
        sid_fil.write_text(sid, encoding="utf-8")

    from core.runtime.db_core import set_runtime_state_value

    set_runtime_state_value("contextual_resolution_enabled", a.flag == 1)

    print(
        json.dumps(
            {
                "arm": a.arm,
                "user_id": uid,
                "workspace": ws,
                "session_id": sid,
                "flag": bool(a.flag),
                "ny_bruger": user is None,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
