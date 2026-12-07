"""agent_delivery_continuation — udskilt fra agent_runtime_spawn (Boy Scout).

Adfærden er pinnet i ``test_delivery_outcome.py``; her pinnes selve udskilningen:
de gamle navne skal stadig findes og være SAMME objekter, ellers brækker de
kaldere der importerer fra ``agent_runtime_spawn``.
"""
from __future__ import annotations

import pytest

from core.services import agent_delivery_continuation as dc
from core.services import agent_runtime_spawn as spawn


@pytest.mark.parametrize("navn", [
    "_MAX_DELIVERY_CONTINUATIONS",
    "_delivery_continue",
    "_delivery_verdict_outcome",
    "_fortsaettelser_brugt",
])
def test_de_gamle_navne_er_re_eksporteret_som_samme_objekt(navn):
    assert getattr(spawn, navn) is getattr(dc, navn)


def test_spawn_er_under_graensen_efter_udskilningen():
    import inspect
    assert len(inspect.getsource(spawn).splitlines()) < 2000
