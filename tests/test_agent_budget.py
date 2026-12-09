"""Budgetautoritet: kun ejer/runtime maa aabne en pulje, og et loft er et loft.

Testene her rammer den validering der sker FOER databasen aabnes — altsaa de
afvisninger der afgoer om et forsoeg overhovedet naar lageret. Det er bevidst:
en test der aabner den rigtige pulje ville maale databasen, ikke kontrakten.

Den baerende regel: en model kan ikke tildele sig selv et budget. Derfor
``PermissionError`` for en ukendt ``authorized_by``, og ``ValueError`` naar
formen er selvmodsigende (baade tildelt og ubegraenset, eller ingen af dem).
"""

from __future__ import annotations

import pytest

from core.services.agent_budget import authorize_run_budget, reserve


def test_ukendt_autorisation_afvises():
    """En vilkaarlig streng er ikke autoritet — kun owner/runtime er."""
    with pytest.raises(PermissionError, match="autorisation"):
        authorize_run_budget("run-1", allocated_tokens=1000, authorized_by="modellen-selv")


@pytest.mark.parametrize("bar_prefix", ["owner", "owner:", "runtime:", "  owner:  "])
def test_bar_prefix_navngiver_ingen_og_afvises(bar_prefix):
    """``owner:`` uden identitet er form uden indhold — den maa ikke aabne en pulje."""
    with pytest.raises(PermissionError, match="autorisation"):
        authorize_run_budget("run-1", allocated_tokens=1000, authorized_by=bar_prefix)


def test_baade_tildelt_og_ubegraenset_afvises():
    with pytest.raises(ValueError, match="både"):
        authorize_run_budget(
            "run-1", allocated_tokens=1000, unlimited=True, authorized_by="owner:bjorn"
        )


def test_hverken_tildelt_eller_ubegraenset_afvises():
    with pytest.raises(ValueError, match="allocated_tokens"):
        authorize_run_budget("run-1", authorized_by="owner:bjorn")


def test_negativ_tildeling_afvises():
    with pytest.raises(ValueError, match="negativ"):
        authorize_run_budget("run-1", allocated_tokens=-1, authorized_by="owner:bjorn")


def test_tomt_run_id_afvises():
    with pytest.raises(ValueError, match="run_id"):
        authorize_run_budget("   ", allocated_tokens=1000, authorized_by="owner:bjorn")


def test_reservation_kraever_positivt_antal():
    with pytest.raises(ValueError, match="positiv"):
        reserve(
            parent_agent_id="a", parent_run_id="r",
            reservation_id="res-1", requested_tokens=0,
        )
    with pytest.raises(ValueError, match="positiv"):
        reserve(
            parent_agent_id="a", parent_run_id="r",
            reservation_id="res-1", requested_tokens=-5,
        )


def test_reservation_kraever_id():
    """Uden et id kan reservationen ikke frigives eller bindes bagefter."""
    with pytest.raises(ValueError, match="reservation_id"):
        reserve(
            parent_agent_id="a", parent_run_id="r",
            reservation_id="  ", requested_tokens=100,
        )
