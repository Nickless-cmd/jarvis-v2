"""Afklaring kraever DOEMAENEBEVIS — provenance er ikke virkning.

Modulets baerende regel staar i dets egen fejlbesked: et ``tool.completed`` er
kun provenance, ikke domaenebevis for ekstern virkning. Testene her vogter
valideringen der afgoer om en afklaringsanmodning overhovedet maa naa databasen:

* en kvittering kan ikke vaere det fejlede kald selv,
* en vilkaarlig streng er ikke evidens,
* og en opdigtet konklusion afvises frem for at blive skrevet som en tilstand.
"""

from __future__ import annotations

import pytest

from core.services.execution_reconciliation import (
    ReconciliationEvidens,
    _evidence_values,
    _validate_request,
)


def _vals(**overrides):
    base = dict(
        call_id="c1",
        receipt_id="r1",
        verified_by="verifier",
        receipt_operation_key="verify-op",
    )
    base.update(overrides)
    return ReconciliationEvidens(**base)


def _validér(evidens, operation_key="op-1", ny_tilstand=""):
    return _validate_request(operation_key, _evidence_values(evidens, ny_tilstand))


def test_gyldig_anmodning_giver_syv_vaerdier():
    op, call_id, receipt_id, verified_by, receipt_op, conclusion, _policy = _validér(_vals())
    assert op == "op-1"
    assert call_id == "c1"
    assert receipt_id == "r1"
    assert verified_by == "verifier"
    assert receipt_op == "verify-op"
    assert conclusion == "confirmed_absent", "default-konklusionen skal vaere den praecise"


def test_kraever_operation_key():
    with pytest.raises(ValueError, match="operation_key"):
        _validér(_vals(), operation_key="   ")


def test_kraever_call_id():
    with pytest.raises(ValueError, match="call_id"):
        _validér(_vals(call_id=""))


def test_kraever_receipt_id():
    with pytest.raises(ValueError, match="receipt_id"):
        _validér(_vals(receipt_id=""))


def test_kvitteringen_maa_ikke_vaere_det_fejlede_kald_selv():
    """Et kald kan ikke verificere sig selv — det ville goere beviset cirkulaert."""
    with pytest.raises(ValueError, match="maa ikke"):
        _validér(_vals(call_id="c1", receipt_id="c1"))


def test_kraever_verified_by():
    with pytest.raises(ValueError, match="verified_by"):
        _validér(_vals(verified_by="   "))


def test_kraever_receipt_operation_key():
    with pytest.raises(ValueError, match="receipt_operation_key"):
        _validér(_vals(receipt_operation_key=""))


def test_opdigtet_konklusion_afvises():
    with pytest.raises(ValueError, match="ugyldig reconciliation-tilstand"):
        _validér(_vals(konklusion="det-gik-nok"))


def test_ny_tilstand_vinder_over_evidensens_konklusion():
    _op, _c, _r, _v, _ro, conclusion, _p = _validér(
        _vals(konklusion="confirmed_absent"), ny_tilstand="compensated"
    )
    assert conclusion == "compensated"


def test_dict_uden_identitet_afvises():
    with pytest.raises(ValueError, match="call_id"):
        _validate_request("op-1", _evidence_values({"receipt_id": "r1"}, ""))


def test_vilkaarlig_streng_er_ikke_bevis():
    with pytest.raises(ValueError, match="struktureret evidens"):
        _evidence_values("det gik fint", "")


def test_dict_accepterer_alias_for_receipt_og_kilde():
    """Adapter-formen maa ikke tabe beviset: receipt/kilde er de dokumenterede aliaser."""
    op, call_id, receipt_id, verified_by, receipt_op, conclusion, _p = _validate_request(
        "op-1",
        _evidence_values(
            {
                "call_id": "c1",
                "receipt": "r1",
                "kilde": "verifier",
                "receipt_operation_key": "verify-op",
            },
            "",
        ),
    )
    assert (op, call_id, receipt_id, verified_by, receipt_op) == (
        "op-1", "c1", "r1", "verifier", "verify-op",
    )
    assert conclusion == "reconciled", "dict-formen uden konklusion default'er til reconciled"
