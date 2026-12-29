"""Contradictory letter designators are not evidence of a shared task."""

import pytest

from scripts import eval_contextual_resolution as ev


@pytest.mark.parametrize(("history", "query", "expected"), [
    (["kør E-målingen nu"], "kør Q nu", []),
    (["kør E-målingen nu"], "Kør Q-målingen nu", []),
    (["kør E-målingen nu"], "Q-målingen: status?", []),
    (["E-målingen: status?"], "Q-målingen: status?", []),
    (["Kør Å nu"], "kør Æ nu", []),
    (["Kør Q nu"], "kør E nu", []),
    (["kør E-målingen nu"], "kør E nu", ["m0"]),
    (["kør E-målingen nu"], "E-målingen: status?", ["m0"]),
    (["kør E-målingen nu", "kør Q-målingen nu"], "kør E nu", ["m0"]),
    (["kør E-målingen nu", "kør Q-målingen nu"], "Q-målingen: status?", ["m1"]),
    (["kør E nu og tjek vinterdækkene"], "kør Q nu og tjek vinterdækkene", ["m0"]),
    (["E-målingen og vejret"], "Q-målingen og vejret?", ["m0"]),
    (["kør E nu", "vejret i morgen"], "kør Q nu og vejret i morgen?", ["m1"]),
    (["kør E nu og kør Q nu"], "kør Q nu", ["m0"]),
    (["kør E nu"], "kør E nu og kør Q nu", ["m0"]),
    (["E-målingen: status på wifi"], "Q-målingen: status på wifi?", ["m0"]),
    (["kør E nu og mål regn", "anden historik"], "kør Q nu og regn?", ["m0"]),
    (["kør E-målingen nu"], "Q-målingen og status på vejr?", []),
    (["kør E nu og tjek wifi"], "kør Q nu og vejret?", []),
    (["kør E nu"], "kør nu", ["m0"]),
    (["husk ingen deploy i vinduet", "bump Desk og push tag"],
     "Kræver build:renderer + build:web + versionsbump + tag. Venter til vinduet er lukket.", ["m1", "m0"]),
    (["bump Desk og push tag"], "Hvor langt er et versionsbump?", []),
    (["så skal vi have Contextual på bordet"], "skal vi deploye nu?", []),
])
def test_task_letters_in_real_history(isolated_runtime, history, query, expected):
    from core.identity import users, workspace_context as wc

    users.add_user(discord_id=ev.EVAL_OWNER, name="p5-eval", role="owner", workspace="bjorn")
    token = wc.set_context(
        workspace_name="bjorn", user_id=ev.EVAL_OWNER, role="owner", session_id=ev.EVAL_SESSION,
    )
    try:
        results = ev.evaluate({"messages": [
            {"id": f"m{i}", "sender": "bjorn", "ts": f"2026-03-01T10:{i:02d}:00+01:00", "content": text}
            for i, text in enumerate([*history, query])
        ]})
    finally:
        wc.reset_context(token)
    row = results["per_message"][-1]
    assert row["refs"] == expected
    assert row["abstain"] == (not expected)
