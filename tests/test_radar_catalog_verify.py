import base64
from datetime import datetime, timezone

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from core.services.radar_catalog_verify import _canonical, verify_catalog

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
_priv = Ed25519PrivateKey.generate()
PUB = base64.b64encode(_priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()
KEYS = {"k1": PUB}


def _env(**over):
    e = {"schema": 2, "generated_at": "2026-12-24T10:00:00Z", "providers": [{"id": "x"}]}
    e.update(over)
    e["signature"] = {"key_id": "k1", "value": base64.b64encode(_priv.sign(_canonical(e))).decode()}
    return e


def _v(e, **kw):
    return verify_catalog(e, trusted_keys=KEYS, now=NOW, **kw)


def test_gyldig_er_kun_signature_only():
    r = _v(_env())
    assert r.ok and r.status == "verified_signature_only"


def test_tampering_afvises():
    e = _env()
    e["providers"].append({"id": "evil"})
    assert _v(e).reason == "signature_invalid"


def test_ukendt_og_tilbagekaldt_noegle():
    assert verify_catalog(_env(), trusted_keys={}, now=NOW).reason == "key_unknown"
    assert _v(_env(), revoked_key_ids=frozenset({"k1"})).reason == "key_revoked"


def test_schema_stale_future():
    assert _v(_env(schema=3)).reason == "schema_mismatch"
    assert _v(_env(generated_at="2026-12-01T00:00:00Z")).reason == "stale"
    assert _v(_env(generated_at="2027-01-01T00:00:00Z")).reason == "timestamp_in_future"


def test_rollback_og_replay():
    assert _v(_env(), last_good_generated_at="2026-12-24T11:00:00Z").reason == "rollback"
    assert _v(_env(), last_good_generated_at="2026-12-24T10:00:00Z").reason == "replay"
    assert _v(_env(), last_good_generated_at="2026-12-23T10:00:00Z").ok


def test_manglende_signatur_og_ikke_objekt():
    e = _env(); del e["signature"]
    assert _v(e).reason == "signature_missing"
    assert _v([]).reason == "not_object"


def test_key_malformed_og_timestamp_invalid():
    assert verify_catalog(_env(), trusted_keys={"k1": "!!ikke-base64!!"}, now=NOW).reason == "key_malformed"
    assert _v(_env(generated_at="ikke-en-dato")).reason == "timestamp_invalid"
    assert _v(_env(generated_at=12345)).reason == "timestamp_invalid"


def test_ikke_streng_signatur_og_strikt_schema():
    e = _env(); e["signature"]["value"] = 123
    assert _v(e).reason == "signature_missing"
    e = _env(); e["signature"]["key_id"] = ["k1"]
    assert _v(e).reason == "signature_missing"
    assert _v(_env(schema=2.0)).reason == "schema_mismatch"
    assert _v(_env(schema=True)).reason == "schema_mismatch"


def test_korrupt_last_good_afvises():
    assert _v(_env(), last_good_generated_at="garbage").reason == "previous_timestamp_invalid"


def test_tom_last_good_er_ikke_ingen_historik():
    assert _v(_env(), last_good_generated_at="").reason == "previous_timestamp_invalid"
    assert _v(_env(), last_good_generated_at=None).ok


def test_ikke_streng_pinned_key_fail_closed():
    assert verify_catalog(_env(), trusted_keys={"k1": 123}, now=NOW).reason == "key_malformed"


def test_naiv_now_kaster_ikke():
    r = verify_catalog(_env(), trusted_keys=KEYS, now=NOW.replace(tzinfo=None))
    assert r.ok
