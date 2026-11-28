"""Regressioner for grænsen mellem vedvarende bash og engangs-reserven."""
from __future__ import annotations

from core.tools import bash_tool_session as session_route


def test_flerlinjet_timeout_genkoeres_ikke_i_et_nyt_shellmiljoe(monkeypatch):
    """Et afsendt kald må ikke skifte cwd-/tmp-namespace via fallback.

    Før rettelsen returnerede session-ruten ``None`` ved timeout. Facaden
    fortolkede det som "sessionen kunne ikke åbnes" og genkørte HELE den
    flerlinjede kommando via bwrap + ``sh -c``. Den reservevej har et nyt,
    privat ``/tmp``; næste ``cd /tmp/integ`` kunne derfor fejle, selv om
    mappen fandtes i den vedvarende shells namespace.
    """
    monkeypatch.setattr(
        "core.tools.bash_session._exec_bash_session_run",
        lambda _args: {
            "status": "timeout",
            "output": "1\n2\n",
            "timeout_seconds": 120.0,
            "note": "sessionen er resynkroniseret",
        },
    )

    result = session_route.execute_in_persistent_session(
        {"command": "for i in 1 2; do\n  echo $i\ndone"},
        kanal_note="",
        session_scope=lambda _args: "session:u:s1",
        get_session=lambda _scope: "bsh-1",
        reset_session=lambda _scope: None,
        clip_output=lambda text, **_kw: text,
        max_output_chars=16_000,
    )

    assert result is not None, "None får facaden til at genkøre kommandoen i reserve-shellen"
    assert result["status"] == "timeout"
    assert result["timed_out"] is True
    assert result["text"] == "1\n2"

