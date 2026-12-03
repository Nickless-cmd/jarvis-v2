"""Afsender-bevis: signaturen binder en post til principalens nøgle.

Målt 3/12-2026: `sender_principal` var et felt, ikke et bevis. Tre poster stod
som `external:claude` mens de var skrevet af Jarvis' egne prober. Disse tests
holder fast i at feltet alene ikke tæller, og at signaturen skelner de tre
tilstande — inklusive den ærlige «unverified».
"""
from __future__ import annotations

import pytest

from core.services import nexus_sender_proof as sp


def _record(**over):
    rec = {
        "sender_principal": "external:claude",
        "message_id": "nxm_" + "a" * 20,
        "created_at": 1796320000.0,
        "content_hash": "abc123",
        "processing_status": "pending",
    }
    rec.update(over)
    return rec


def test_usigneret_post_er_unverified_ikke_verified():
    """En post uden signatur må ALDRIG læses som bevist."""
    assert sp.verify_record(_record())["state"] == "unverified"


def test_signeret_post_verificerer():
    rec = sp.sign_record(_record())
    assert rec["sender_signature"]
    assert rec["sender_key_id"]
    assert sp.verify_record(rec)["state"] == "verified"


def test_livscyklus_aendring_gor_ikke_posten_invalid():
    """Statusfelter ændrer sig gennem beskedens liv og er IKKE signeret.

    Uden dette ville en helt normal overgang til «processed» melde en ægte
    post som manipuleret.
    """
    rec = sp.sign_record(_record())
    rec["processing_status"] = "processed"
    rec["read_status"] = "read"
    rec["delivery_status"] = "delivered"
    assert sp.verify_record(rec)["state"] == "verified"


@pytest.mark.parametrize("felt", ["content_hash", "message_id", "created_at", "sender_principal"])
def test_manipulation_af_signeret_felt_giver_invalid(felt):
    rec = sp.sign_record(_record())
    rec[felt] = "TAMPERED"
    assert sp.verify_record(rec)["state"] == "invalid"


def test_to_principaler_deler_ikke_noegle():
    """En principal kan ikke signere som en anden: nøglerne er afledt pr. id."""
    assert sp.key_id("external:claude") != sp.key_id("external:chatgpt")


def test_fremmed_principal_kAN_ikke_forfalske_signaturen():
    """En post der påstår claude, men er signeret med en anden nøgle, er invalid."""
    rec = _record(sender_principal="external:claude")
    # signér som chatgpt, behold claude som afsender
    import hashlib
    import hmac

    rec["sender_signature"] = hmac.new(
        sp._signing_key("external:chatgpt"), sp._canonical(rec), hashlib.sha256
    ).hexdigest()
    rec["sender_key_id"] = sp.key_id("external:chatgpt")
    assert sp.verify_record(rec)["state"] == "invalid"


def test_manglende_principal_giver_ingen_falsk_signatur():
    rec = _record(sender_principal="")
    sp.sign_record(rec)
    assert not rec.get("sender_signature")
    assert sp.verify_record(rec)["state"] == "unverified"


def test_ikke_en_post_fejler_ikke():
    assert sp.verify_record("ikke en dict")["state"] == "unverified"
