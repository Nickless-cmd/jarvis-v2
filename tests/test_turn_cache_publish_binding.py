"""Turn-cachen maa heller ikke PUBLICERE en samling bygget under en anden autoritet.

Fundet 28/12-2026 under mutationsproeven af PR 62: nøglen til turn-cachen beregnes FOER
buildet og samlingen gemmes under den EFTER buildet — uden at autoriteten bindes igen
(samme moenster som stale-cachen). En samling tager sekunder; aendres override/identitet
imens (ogsaa inaktiv → aktiv → inaktiv, hvor start == slut), blev en samling bygget under
en anden autoritet publiceret under en noegle der siger noget andet.
"""
from __future__ import annotations

from core.identity.workspace_context import reset_context, set_context
from core.services import override_store
from core.services import prompt_assembly_turn_cache as turn_cache
from core.services.prompt_assembly_runtime import build_with_turn_cache
from core.services.prompt_contract import PromptAssembly

M = "1313522677369143429"
SID = "sess-turn-binding"


def _samling(tekst: str) -> PromptAssembly:
    return PromptAssembly(
        mode="visible", text=tekst, included_files=[], conditional_files=[],
        derived_inputs=[], excluded_files=[],
    )


def _kald(builder):
    return build_with_turn_cache(
        builder=builder, latest_message_id=7, provider="deepseek", model="deepseek-v4-flash",
        user_message="hej", session_id=SID, name="default",
        runtime_self_report_context=None, caller_phase="initial",
    )


def _ctx():
    return set_context(workspace_name="w", user_id=M, role="member", session_id=SID)


def test_samling_bygget_under_skiftende_override_publiceres_ikke(isolated_runtime) -> None:
    turn_cache.clear()
    tok = _ctx()
    try:
        def bygger_med_mellemtilstand(**_kw) -> PromptAssembly:
            override_store.grant(SID)               # inaktiv → aktiv ...
            override_store.revoke(SID)              # ... → inaktiv: start == slut
            return _samling("MELLEMTILSTAND")

        assert _kald(bygger_med_mellemtilstand).text == "MELLEMTILSTAND"
        # Intet maa vaere gemt under den oprindelige noegle: naeste kald bygger paa ny.
        antal = turn_cache._CACHE.copy()
        assert _kald(lambda **_kw: _samling("FRISK")).text == "FRISK"
        assert antal == {} or all("MELLEMTILSTAND" != getattr(v[1], "text", "") for v in antal.values())
    finally:
        reset_context(tok)
        override_store.revoke(SID)
        turn_cache.clear()


def test_uaendret_autoritet_publiceres_og_genbruges(isolated_runtime) -> None:
    """Positiv kontrol: uden aendring gemmes samlingen og genbruges (cache-hit)."""
    turn_cache.clear()
    tok = _ctx()
    try:
        assert _kald(lambda **_kw: _samling("FOERSTE")).text == "FOERSTE"
        assert _kald(lambda **_kw: _samling("ANDET")).text == "FOERSTE"
    finally:
        reset_context(tok)
        turn_cache.clear()
