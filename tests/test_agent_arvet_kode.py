"""En arvet fejlkode må kun ryddes når assignmentet FAKTISK lykkedes.

Målt 7/12-2026 (commit 19dc256b6): 32 `completed` assignments bar en fejlkode
fra et tidligere, dødt forsøg — 20 `LEASE_EXPIRED`, 12 `MODEL_FAILOVER`.

Rettelsen rydder koden, men den må ikke blive en ny tavshed: en reel fejl i det
SIDSTE forsøg må ikke skjules alene fordi der findes sluttekst fra et tidligere.
``target`` afgør det — en fejlet sidste kørsel giver ikke ``completed``.
"""
from core.runtime.db_agent_contract import _arvet_kode_skal_ryddes


def test_lykkedes_rydder_arvet_kode():
    assert _arvet_kode_skal_ryddes(
        target="completed", error_code="LEASE_EXPIRED", full="her er rapporten")


def test_fejlet_beholder_arvet_kode():
    """BJØRNS KRAV: en reel fejl i sidste forsøg må ikke skjules af sluttekst."""
    assert not _arvet_kode_skal_ryddes(
        target="failed", error_code="LEASE_EXPIRED", full="her er rapporten")


def test_timeout_beholder_arvet_kode():
    assert not _arvet_kode_skal_ryddes(
        target="timed_out", error_code="LEASE_EXPIRED", full="delvis tekst")


def test_declined_beholder_arvet_kode():
    assert not _arvet_kode_skal_ryddes(
        target="declined", error_code="AGENT_DECLINED", full="jeg kan ikke")


def test_completed_uden_sluttekst_rydder_intet():
    """En `completed` uden tekst er ikke en leverance — koden skal stå."""
    assert not _arvet_kode_skal_ryddes(
        target="completed", error_code="MODEL_FAILOVER", full="")
    assert not _arvet_kode_skal_ryddes(
        target="completed", error_code="MODEL_FAILOVER", full="   \n ")


def test_completed_uden_kode_er_noop():
    assert not _arvet_kode_skal_ryddes(
        target="completed", error_code="", full="her er rapporten")


def test_none_som_full_kan_ikke_rydde():
    assert not _arvet_kode_skal_ryddes(
        target="completed", error_code="LEASE_EXPIRED", full=None)
