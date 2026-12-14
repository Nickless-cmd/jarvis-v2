"""Nexus MCP Events: Standard Webhooks signing and verification."""
from __future__ import annotations

import base64

import pytest

from core.services.nexus_events import signing

SECRET = "whsec_" + base64.b64encode(bytes(range(32))).decode()  # pragma: allowlist secret
BODY = '{"eventId":"evt_1","name":"nexus.message.created","data":{"a":"æøå"}}'.encode()
#: Produced once by the official ``standardwebhooks`` 1.4.1 library for exactly the inputs below. A pinned
#: vector, not a self-consistency check: our signer must agree with the reference implementation.
REFERENCE = "v1,bHl5jKWYbTxrfxbjr2vrVZ7WFR7RfFEokDMTp4Ii+1U="


def test_signature_matches_the_official_standard_webhooks_library():
    assert signing.sign(SECRET, "evt_1", 1700000000, BODY) == REFERENCE


def test_headers_carry_a_fresh_timestamp_and_the_same_id_on_every_retry():
    first = signing.headers_for(SECRET, "evt_1", BODY, subscription_id="sub_1", now=1700000000)
    retry = signing.headers_for(SECRET, "evt_1", BODY, subscription_id="sub_1", now=1700000060)
    assert first == {"Content-Type": "application/json", "webhook-id": "evt_1", "webhook-timestamp": "1700000000",
                     "webhook-signature": REFERENCE, "X-MCP-Subscription-Id": "sub_1"}
    assert retry["webhook-id"] == "evt_1"
    assert retry["webhook-timestamp"] == "1700000060" and retry["webhook-signature"] != REFERENCE


@pytest.mark.parametrize("mutate, ok", [
    (lambda h, b: (h, b), True),
    (lambda h, b: (h, b + b" "), False),                                          # body tampered
    (lambda h, b: ({**h, "webhook-id": "evt_2"}, b), False),                      # id swapped
    (lambda h, b: ({**h, "webhook-timestamp": "1700000001"}, b), False),          # timestamp swapped
    (lambda h, b: ({**h, "webhook-timestamp": "1699999000"}, b), False),          # stale, even if re-signed below
    (lambda h, b: ({**h, "webhook-signature": ""}, b), False),
    (lambda h, b: ({**h, "webhook-signature": "v1,AAAA"}, b), False),
    (lambda h, b: ({k: v for k, v in h.items() if k != "webhook-id"}, b), False),
    (lambda h, b: ({**h, "webhook-timestamp": "not-a-number"}, b), False),
    (lambda h, b: ({**h, "webhook-signature": "v1,AAAA " + h["webhook-signature"]}, b), True),  # rotation window
])
def test_verify_accepts_only_an_intact_fresh_delivery(mutate, ok):
    headers = signing.headers_for(SECRET, "evt_1", BODY, now=1700000000)
    h, b = mutate(headers, BODY)
    assert signing.verify(SECRET, h, b, now=1700000100) is ok


@pytest.mark.parametrize("secret", ["", "plain", "whsec_", "whsec_not base64!", "whsec_" + base64.b64encode(b"x" * 23).decode(),
                                    "whsec_" + base64.b64encode(b"x" * 65).decode()])
def test_a_secret_outside_the_specification_is_rejected_without_echoing_it(secret):
    with pytest.raises(signing.SigningError) as exc:
        signing.sign(secret, "evt", 1, b"")
    assert secret not in str(exc.value) or secret == ""
    assert signing.verify(secret, {"webhook-id": "e", "webhook-timestamp": "1", "webhook-signature": "v1,x"}, b"", now=1) is False


def test_a_signature_is_matched_as_a_whole_token_not_as_a_substring():
    good = signing.headers_for(SECRET, "evt_1", BODY, now=1700000000)
    glued = {**good, "webhook-signature": "junk" + good["webhook-signature"]}
    assert signing.verify(SECRET, glued, BODY, now=1700000000) is False
    assert signing.verify(SECRET, {**good, "webhook-signature": good["webhook-signature"] + "junk"}, BODY, now=1700000000) is False

@pytest.mark.parametrize("stamp, now, ok", [
    (1700000000, 1700000000, True),
    (1700000000, 1700000299, True),          # inside the five-minute tolerance
    (1700000000, 1700000301, False),         # properly signed, but stale
    (1700000000, 1699999701, True),          # clock skew the other way, still inside (299 s)
    (1700000000, 1699999000, False),         # properly signed, dated in the future
])
def test_a_correctly_signed_delivery_is_still_refused_when_its_timestamp_is_outside_the_tolerance(stamp, now, ok):
    headers = signing.headers_for(SECRET, "evt_1", BODY, now=stamp)
    assert signing.verify(SECRET, headers, BODY, now=now) is ok
