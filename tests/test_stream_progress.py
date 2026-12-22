"""Fremdriftsramme i stream v2: klienten skal se at noget sker FOER foerste token.

MAALT 21/12-2026 kl. 20:26 paa CT105: foerste "forsaet" udloeste en prompt-opbygning paa
31,3 s (frame_ms=18917) og foerste token kom efter 33,5 s. Intet kom til klienten i
mellemtiden, saa brugeren sendte igen to gange. Serveren har ping (5 s) som keepalive,
men ping viser intet. Projektionens tilladelsesliste (``_project``) udelader ALLE
``working_step`` som ``projection_omitted`` — men den koerer KUN naar pilot-flaget
``_unclassified_checkpoint_restricted()`` er tændt. I produktion er den slukket (rigtige
``working_step``-rammer naar klienten, maalt paa loopback), saa undtagelsen her sikrer at
fremdriften overlever hvis flaget tændes.
"""
from __future__ import annotations

import asyncio
import json

import pytest

from core.services import stream_progress as sp

RID = "visible-abc"
SID = "chat-x"


def _frame(event, data):
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


START = _frame("message_start", {"type": "message_start", "message": {"id": RID}})
RUN = _frame("system_event", {"type": "system_event", "kind": "run", "payload": {"type": "run", "run_id": RID}})
ROUND = _frame("system_event", {"type": "system_event", "kind": "round_start",
                                "payload": {"run_id": RID, "round_key": RID + ":round:0", "round_index": 0}})
THINK = _frame("system_event", {"type": "system_event", "kind": "working_step",
                                "payload": {"type": "working_step", "run_id": RID, "action": "thinking",
                                            "detail": "Thinking via deepseek/deepseek-v4-flash", "step": 0}})
PING = _frame("ping", {"type": "ping"})
BLOCK = _frame("content_block_start", {"type": "content_block_start", "index": 0,
                                       "content_block": {"type": "text", "text": ""}})
DELTA = _frame("content_block_delta", {"type": "content_block_delta", "index": 0,
                                       "delta": {"type": "text_delta", "text": "hej"}})
STOP = _frame("message_stop", {"type": "message_stop"})


def _progress_frames(frames):
    out = []
    for f in frames:
        if '"working_step"' in f:
            out.append(json.loads(f.split("data: ", 1)[1].split("\n")[0]))
    return out


async def _kilde(plan):
    """plan: liste af (pause_sek, frame)."""
    for pause, frame in plan:
        if pause:
            await asyncio.sleep(pause)
        yield frame


async def _saml(gen):
    return [f async for f in gen]


def _koer(plan, **kw):
    kw.setdefault("after_s", 0.05)
    kw.setdefault("every_s", 0.1)
    return asyncio.run(_saml(sp.with_progress(_kilde(plan), RID, **kw)))


def test_langsom_start_giver_fremdriftsramme_foer_foerste_indhold():
    frames = _koer([(0, START), (0.35, BLOCK), (0, DELTA), (0, STOP)])
    foer = frames[: frames.index(BLOCK)]
    prog = _progress_frames(foer)
    assert len(prog) >= 2, "en ramme efter after_s og derefter en pr. every_s mens der ventes"
    p = prog[0]
    assert p["type"] == "system_event" and p["kind"] == "working_step"
    assert "run_id" not in p["payload"], "uden run-id: klienten afviser working_step med et andet run-id end det indre"
    assert p["payload"]["detail"] in sp.PROGRESS_DETAILS
    assert p["payload"]["status"] == "running"
    assert frames[0] == START, "message_start skal stadig komme foerst"


def test_hurtig_start_giver_ingen_fremdriftsramme():
    frames = _koer([(0, START), (0.005, BLOCK), (0, DELTA), (0, STOP)], after_s=0.2)
    assert _progress_frames(frames) == []
    assert frames == [START, BLOCK, DELTA, STOP]


def test_ingen_fremdrift_efter_indholdet_er_begyndt_selv_med_lang_pause():
    frames = _koer([(0, START), (0, BLOCK), (0.4, DELTA), (0, STOP)], after_s=0.05, every_s=0.05)
    assert _progress_frames(frames) == [], "efter foerste indhold er ping nok (5 s keepalive)"


def test_originale_rammer_er_uaendrede_og_i_samme_raekkefoelge():
    plan = [(0, START), (0, PING), (0.3, BLOCK), (0, DELTA), (0.1, DELTA), (0, STOP)]
    frames = _koer(plan)
    ægte = [f for f in frames if '"working_step"' not in f]
    assert ægte == [f for _, f in plan], "ingen rammer mistet, duplikeret eller omordnet"


def test_ping_og_message_start_tæller_ikke_som_indhold():
    frames = _koer([(0, START), (0, PING), (0.3, BLOCK), (0, STOP)], after_s=0.05)
    assert _progress_frames(frames[: frames.index(BLOCK)]), "en ping maa ikke stoppe fremdriften"


def test_systemrammer_foer_foerste_token_tæller_ikke_som_indhold():
    """MAALT 21/12-2026 paa CT105: serveren sender run, round_start og working_step
    (Thinking via ...) inden for 0,7 s, men foerste modelblok foerst efter ca. 11 s.
    Tællede de som indhold, stoppede fremdriften straks og klienten saa kun «Tænker»."""
    frames = _koer([(0, START), (0, RUN), (0, ROUND), (0, THINK), (0.35, BLOCK), (0, DELTA), (0, STOP)])
    foer_blok = frames[: frames.index(BLOCK)]
    ægte_progress = [p for p in _progress_frames(foer_blok) if p["payload"].get("action") == "forbereder"]
    assert len(ægte_progress) >= 2, "fremdrift mens kun systemrammer er set"
    assert [f for f in frames if '"working_step"' not in f or "Thinking via" in f] == [
        START, RUN, ROUND, THINK, BLOCK, DELTA, STOP], "originale rammer uaendrede og i orden"


def test_kilden_lukkes_naar_klienten_afbryder():
    lukket = []

    async def kilde():
        try:
            yield START
            await asyncio.sleep(30)
            yield BLOCK
        finally:
            lukket.append(True)

    async def main():
        gen = sp.with_progress(kilde(), RID, after_s=0.01, every_s=0.01)
        assert await gen.__anext__() == START
        assert '"working_step"' in await gen.__anext__()
        await gen.aclose()

    asyncio.run(asyncio.wait_for(main(), 5))
    assert lukket == [True], "kilde-generatoren skal lukkes, ellers laekker runnets abonnent"


def test_kilden_lukkes_ogsaa_naar_den_staar_stille_mellem_to_frames():
    """Lukkes wrapperen lige efter en ramme, er der ingen afventende __anext__ der kan lukke
    kilden — den skal lukkes eksplicit."""
    lukket = []

    async def kilde():
        try:
            yield START
            yield BLOCK
        finally:
            lukket.append(True)

    async def main():
        gen = sp.with_progress(kilde(), RID, after_s=5)
        assert await gen.__anext__() == START
        await gen.aclose()
        # LIGE efter aclose — asyncio.run lukker ellers selv bortskaffede generatorer
        # ved afslutning og ville skjule at wrapperen ikke gjorde det.
        assert lukket == [True]

    asyncio.run(asyncio.wait_for(main(), 5))


def test_fejl_i_kilden_forplanter_sig():
    async def kilde():
        yield START
        raise RuntimeError("relay nede")

    async def main():
        return [f async for f in sp.with_progress(kilde(), RID, after_s=0.01)]

    with pytest.raises(RuntimeError, match="relay nede"):
        asyncio.run(main())


# --- projektionen: den smalle undtagelse --------------------------------------------------

def _proj(frame, run=RID):
    from core.services.projected_sse_output import _project
    return _project(frame, trusted_run_id=run, trusted_session_id=SID)


def _ud(frame, run=RID):
    return json.loads(_proj(frame, run).split("data: ", 1)[1].split("\n")[0])


def test_projektionen_slipper_en_ægte_fremdriftsramme_igennem():
    f = sp.progress_frame(7)
    d = _ud(f)
    assert d == {"type": "system_event", "kind": "working_step",
                 "payload": {"action": "forbereder", "status": "running",
                             "detail": sp.PROGRESS_DETAILS[0], "er_vaerktoej": False,
                             "elapsed_s": 7}}


def test_projektionen_slipper_ikke_noget_igennem_uden_betroet_run():
    assert _ud(sp.progress_frame(7), run="")["kind"] == "projection_omitted"


_GYLDIG = {"action": "forbereder", "status": "running",
           "detail": "Samler kontekst…", "er_vaerktoej": False, "elapsed_s": 3}


@pytest.mark.parametrize("aendring", [
    {"run_id": "andet-run"},                          # et run-id er ikke vores form
    {"detail": "Thinking via deepseek/intern"},       # fri/intern tekst
    {"action": "bash", "tool_id": "t1", "detail": "Kører bash"},   # en ægte værktøjs-step
    {"tool_id": "t1"},                                # tool_id alene
    {"status": "done"},                               # ikke 'running'
    {"action": "bash"},                               # andet end 'forbereder'
    {"elapsed_s": "x"},                               # ikke et tal
    {"elapsed_s": True},                              # bool er ikke et tal
    {"elapsed_s": -1},                                # negativt
    {"elapsed_s": None},                              # mangler
    {"er_vaerktoej": True},                           # mobil ville vise den som et vaerktoejskald
    {"er_vaerktoej": None},                           # flaget skal vaere eksplicit false
])
def test_alle_andre_working_step_rammer_udelades_stadig(aendring):
    """Hver variant aendrer PRAECIS ét felt i en ellers gyldig ramme, saa kun den ene
    betingelse kan afvise den."""
    assert _ud(_frame("system_event", {"type": "system_event", "kind": "working_step",
                                       "payload": _GYLDIG}))["kind"] == "working_step", "udgangspunktet skal vaere gyldigt"
    f = _frame("system_event", {"type": "system_event", "kind": "working_step",
                                "payload": {**_GYLDIG, **aendring}})
    assert _ud(f)["kind"] == "projection_omitted"


def test_ekstra_felter_i_fremdriftsrammen_fjernes():
    f = _frame("system_event", {"type": "system_event", "kind": "working_step", "payload": {
        "action": "forbereder", "status": "running", "detail": "Samler kontekst…",
        "er_vaerktoej": False,
        "elapsed_s": 3, "hemmelighed": "sk-ant-xxxxxxxxxxxxxxxxxxxxxxxx", "tool_id": None}})
    ud = _ud(f)
    assert set(ud["payload"]) == {"action", "status", "detail", "er_vaerktoej", "elapsed_s"}


def test_fremdriftsrammen_er_ikke_et_vaerktoejskald_for_mobil_reduceren():
    """Mobil tæller enhver working_step med action != "thinking" som et vaerktoejskald,
    medmindre serveren selv siger er_vaerktoej=false."""
    assert _ud(sp.progress_frame(2))["payload"]["er_vaerktoej"] is False


# --- ledning: relay-stien bruger wrapperen FOER projektionen -------------------------------

def test_relay_stien_wrapper_subscribe_foer_projektionen():
    import ast
    import inspect

    from apps.api.jarvis_api.routes import chat_stream_v2 as mod

    traee = ast.parse(inspect.getsource(mod))
    fundet = False
    for node in ast.walk(traee):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "project_sse_stream" and node.args:
            arg = node.args[0]
            if isinstance(arg, ast.Call) and getattr(arg.func, "id", "") == "with_progress":
                inner = arg.args[0] if arg.args else None
                fundet = fundet or (isinstance(inner, ast.Call) and getattr(inner.func, "id", "") == "_subscribe")
    assert fundet, "project_sse_stream(with_progress(_subscribe(), run_id), …) mangler i relay-stien"
