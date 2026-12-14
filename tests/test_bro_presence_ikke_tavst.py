"""Den tavse except må være tavst MÅLT, ikke tavst tavst.

Målt 2/12-2026 (Bjørn, læringsmål fra self_experiments): `_owner_has_live_bridge`
fangede alle undtagelser og returnerede `False` — "ingen bro" og "brudt presence"
var umulige at skelne, og spørgsmålet «side-opgave eller vente på broen» blev
stående som svarets afslutning. Rettelsen ændrer IKKE adfærden (self-safe → False
ved tvivl) — den gør fejlen læsbar.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def test_bro_presence_fejl_logges_og_returnerer_stadig_false(monkeypatch, caplog):
    """process_for_user der raiser → False + en WARNING med fejlen.

    Importen sker inde i funktionen (`from core.services import bridge_presence`),
    så monkeypatch på modul-attributten rammes ved kaldstidspunktet.
    """
    import core.tools.tool_scoping as ts
    import core.identity.workspace_context as wc
    import core.services.bridge_presence as bp

    monkeypatch.setattr(wc, "current_user_id", lambda: "test-owner")
    monkeypatch.setattr(bp, "process_for_user", lambda uid: (_ for _ in ()).throw(RuntimeError("db er lukket")))

    with caplog.at_level(logging.WARNING, logger="core.tools.tool_scoping"):
        ok = ts._owner_has_live_bridge()

    assert ok is False, "self-safe-adfærden er ændret — den skal stadig være False ved tvivl"
    assert "db er lukket" in caplog.text, "fejlen er stadig tavst — 'ingen bro' og 'brudt presence' kan ikke skelnes"


def test_tavse_excepts_i_bro_stien_er_vaek():
    """Statisk kontrakt — AFGRENSTET til de to målte steder (2/12-2026).

    Bemærk: tool_scoping.py har ANDRE bare `except Exception: return False` uden for
    bro-stien (statisk fund, samme tur). De er ikke denne rettelses omfang — testen
    må kun kræve at _owner_has_live_bridge og mode-løftet ikke er tavse.
    """
    ts = (REPO / "core/tools/tool_scoping.py").read_text(encoding="utf-8")
    # Slice: kun _owner_has_live_bridge — fra dens def til næste topniveau-def.
    start = ts.index("def _owner_has_live_bridge")
    ende = ts.index("\ndef ", start + 10)
    slice_fn = ts[start:ende]
    assert not re.search(
        r"^\s*except Exception:\s*$", slice_fn, re.M
    ), "den tavse except i _owner_has_live_bridge er tilbage"
    assert "logger.warning" in slice_fn, "fejlen skal skrives"

    jb = (REPO / "core/services/jarvisx_bridge.py").read_text(encoding="utf-8")
    # Slice: mode-løftet — fra 'mode = "code"' til den efterfølgende send_raw.
    loeft = jb.index('mode = "code"')
    send = jb.index("await self.send_raw({", loeft)
    slice_loeft = jb[loeft:send]
    assert not re.search(
        r"^\s*except Exception:\s*$", slice_loeft, re.M
    ), "det tavse except i mode-løftet er tilbage"
    assert "logger.warning" in slice_loeft, "løft-fejlen skal skrives"
