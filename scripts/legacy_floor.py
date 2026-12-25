"""CLI til den vedvarende iat-graense (core/services/legacy_token_floor.py). Den ENESTE vej til ``lower_floor``.

    python scripts/legacy_floor.py status
    python scripts/legacy_floor.py raise --to <epoch|now> --reason "..." --actor bjorn
    python scripts/legacy_floor.py lower --to <epoch|none> --expect <nuvaerende> --confirm "<tekst fra 'plan'>" --reason "..." --actor bjorn
    python scripts/legacy_floor.py plan --to <epoch|none>        # viser konsekvens + bekraeftelsesteksten, aendrer intet
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.services import legacy_token_floor as lf  # noqa: E402


def _til(v: str) -> int | None:
    return None if v.lower() == "none" else int(time.time()) if v == "now" else int(v)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    for navn in ("raise", "lower", "plan"):
        p = sub.add_parser(navn)
        p.add_argument("--to", required=True)
        if navn != "plan":
            p.add_argument("--reason", required=True)
            p.add_argument("--actor", required=True)
        if navn == "lower":
            p.add_argument("--expect", required=True, help="nuvaerende graense (eller 'none' / 'invalid')")
            p.add_argument("--confirm", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "status":
            print(lf.read_floor())
        elif a.cmd == "plan":
            old = lf.read_floor()
            print(f"nuvaerende={old} ny={_til(a.to)}\nbekraeft med: {lf.bekraeftelse(old, _til(a.to))}")
        elif a.cmd == "raise":
            print(lf.raise_floor(_til(a.to), reason=a.reason, actor=a.actor))
        else:
            exp = None if a.expect == "none" else a.expect if a.expect == "invalid" else int(a.expect)
            print(lf.lower_floor(_til(a.to), expected_old=exp, bekraeft=a.confirm, reason=a.reason, actor=a.actor))
    except (ValueError, TypeError) as exc:
        print(f"AFVIST: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
