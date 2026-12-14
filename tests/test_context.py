"""Aktør-ContextVar'en: execution-grænser, oprydning og isolation.

HVORFOR DENNE FIL FINDES
------------------------
`CapabilityGate` sætter den verificerede principal som aktør i en
`ContextVar`, og `event_bus.publish()` læser den ved eventets fødsel. Men en
`with`-blok i en coroutine er ikke en garanti:

* synkrone værktøjer kører i en worker-tråd — følger værdien med?
* to samtidige principaler må ikke se hinandens aktør
* en request-scoped aktør må ikke hænge efter kaldet, heller ikke når det kaster
* et indre scope må skygge for det ydre, ikke slette det

Hvert af disse var et spørgsmål GPT rejste ved gennemgangen af `f98703e2`
(punkt 2), og hvert af dem er målt her frem for antaget.
"""

from __future__ import annotations

import asyncio
import contextvars
import threading

import pytest

from core.eventbus.context import get_actor, with_actor_context


def test_aktor_er_none_uden_for_scope() -> None:
    """Ingen aktør uden for scopet — «ikke registreret», ikke «anonym»."""
    assert get_actor() is None


def test_aktor_saettes_og_ryddes_op() -> None:
    """Scopet må ikke efterlade en request-scoped aktør i konteksten."""
    aktor = {"principal_id": "bjorn", "role": "owner"}
    with with_actor_context(aktor):
        assert get_actor() == aktor
    assert get_actor() is None, "aktøren hang efter scopet"


def test_aktor_ryddes_op_selv_naar_kaldet_kaster() -> None:
    """En exception må ikke gøre aktøren permanent.

    Uden `finally`-reset ville en fejlende request farve alle efterfølgende
    events i samme worker — og så attribuerede systemet forkert uden at nogen
    kunne se det.
    """
    with pytest.raises(RuntimeError):
        with with_actor_context({"principal_id": "bjorn"}):
            raise RuntimeError("værktøjet fejlede")
    assert get_actor() is None, "aktøren overlevede en exception"


def test_aktor_overlever_worker_traad() -> None:
    """Synkrone værktøjer kører i en worker-tråd — aktøren skal følge med.

    FastMCP kører synkrone værktøjer gennem `anyio.to_thread`, som kopierer
    konteksten ved trådstart (`copy_context()`). Uden den egenskab ville hvert
    eneste synkront MCP-værktøj publicere events uden aktør.
    """
    set_i_traad: list[dict | None] = []
    aktor = {"principal_id": "mikkel", "role": "member"}

    def _i_traad() -> None:
        set_i_traad.append(get_actor())

    with with_actor_context(aktor):
        ctx = contextvars.copy_context()
        t = threading.Thread(target=ctx.run, args=(_i_traad,))
        t.start()
        t.join()

    assert set_i_traad == [aktor], f"aktøren nåede ikke worker-tråden: {set_i_traad}"


def test_samtidige_tasks_laekker_ikke() -> None:
    """To samtidige koroutiner må ikke se hinandens aktør."""
    set_samtidigt: dict[str, dict | None] = {}

    async def _en(navn: str, aktor: dict) -> None:
        with with_actor_context(aktor):
            await asyncio.sleep(0.01)  # giv den anden koroutine plads
            set_samtidigt[navn] = get_actor()

    async def _begge() -> None:
        await asyncio.gather(
            _en("a", {"principal_id": "bjorn"}),
            _en("b", {"principal_id": "mikkel"}),
        )

    asyncio.run(_begge())

    assert set_samtidigt["a"] == {"principal_id": "bjorn"}, set_samtidigt
    assert set_samtidigt["b"] == {"principal_id": "mikkel"}, set_samtidigt


def test_ny_task_arver_aktoren() -> None:
    """En task oprettet INDE i scopet skal bære aktøren videre.

    Det er den legitime kausale relation: arbejdet fortsætter uden for den
    oprindelige request, men stammer fra den.
    """
    set_i_task: list[dict | None] = []

    async def _barn() -> None:
        set_i_task.append(get_actor())

    async def _foraelder() -> None:
        with with_actor_context({"principal_id": "bjorn"}):
            oppgave = asyncio.create_task(_barn())
        await oppgave

    asyncio.run(_foraelder())
    assert set_i_task == [{"principal_id": "bjorn"}], set_i_task


def test_nested_scope_gendanner_foraelderen() -> None:
    """Et indre scope må ikke slette det ydre — kun skygge for det."""
    ydre = {"principal_id": "bjorn", "kind": "tool"}
    indre = {"principal_id": "mikkel", "kind": "resource"}
    with with_actor_context(ydre):
        with with_actor_context(indre):
            assert get_actor() == indre
        assert get_actor() == ydre, "det ydre scope blev slettet af det indre"
    assert get_actor() is None
