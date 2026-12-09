"""Stemplet ejes af runtime — modellen maa aldrig kunne saette det selv.

Modulet dokumenterer at produktionsstierne udleder vaerdierne fra den
autoriserede ledger-operation og foerst derefter stempler de konkrete
vaerktoejsargumenter. Testene her vogter tre ting: at stemplet baerer praecis
den autoriserede binding, at det ikke muterer det input det fik, og at et
model-forsoeg paa selv at saette ``_runtime_*`` bliver overskrevet frem for
at vinde.
"""

from __future__ import annotations

from core.services.execution_receipt_context import stamp_receipt_context

_RUNTIME_NOEGLER = {
    "_runtime_tool_use_id",
    "_runtime_operation_key",
    "_runtime_owner",
    "_runtime_workspace",
    "_runtime_execution_target",
    "_runtime_mandate",
    "_runtime_turn_id",
    "_runtime_round_key",
}


def _stempel(arguments=None, **overrides):
    kald = dict(
        call_id="c1",
        operation_key="op-1",
        owner="bjorn",
        workspace="w",
        execution_target="t",
        mandate="m",
        run_id="r1",
        round_key="rk1",
    )
    kald.update(overrides)
    return stamp_receipt_context(arguments, **kald)


def test_stempler_hele_den_autoriserede_binding():
    s = _stempel({"kommando": "ls"})
    assert s["_runtime_tool_use_id"] == "c1"
    assert s["_runtime_operation_key"] == "op-1"
    assert s["_runtime_owner"] == "bjorn"
    assert s["_runtime_workspace"] == "w"
    assert s["_runtime_execution_target"] == "t"
    assert s["_runtime_mandate"] == "m"
    assert s["_runtime_turn_id"] == "r1"
    assert s["_runtime_round_key"] == "rk1"
    assert s["kommando"] == "ls", "de konkrete argumenter skal overleve stemplingen"


def test_muterer_ikke_input():
    original = {"kommando": "ls"}
    _stempel(original)
    assert original == {"kommando": "ls"}, "stemplingen laekkede tilbage i kalderens objekt"


def test_overskriver_modellens_eget_forsoeg_paa_runtime_noegler():
    """En model der selv sender _runtime_owner skal overskrives, ikke vinde."""
    s = _stempel({"_runtime_owner": "nogen-anden", "_runtime_mandate": "opdigtet"})
    assert s["_runtime_owner"] == "bjorn"
    assert s["_runtime_mandate"] == "m"


def test_none_giver_et_komplet_tomt_stempel():
    s = _stempel(None, call_id="", operation_key="", owner="", workspace="",
                 execution_target="", mandate="", run_id="", round_key="")
    assert set(k for k in s if k.startswith("_runtime_")) == _RUNTIME_NOEGLER
    assert all(s[k] == "" for k in _RUNTIME_NOEGLER)


def test_none_vaerdier_bliver_tomme_strenge():
    """Feltet skal vaere en streng, ikke 'None' — ellers gaar det i et opslag."""
    s = _stempel(None, owner=None, workspace=None)
    assert s["_runtime_owner"] == ""
    assert s["_runtime_workspace"] == ""
