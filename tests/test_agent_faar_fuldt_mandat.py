"""En agent skal have HELE mandatet — ikke kalderens projektion af det.

Målt 2/12-2026: `derive` sendte `goal` videre som den tekst kalderen gav den.
`side_task_id` bar intet indhold; den blev brugt til idempotens og til
`kobl_agent` efter dispatch. Sendte kalderen en `projektion()` af mandatet, fik
agenten en klippet tekst uden nogen vej til at opdage det.

Disse tests pinner fire ting:

1. En projektion af mandatet bliver genforenet til den fulde tekst.
2. En ANDEN tekst (fx et team-medlems egen opgave) bliver ikke overskrevet —
   den får en pegning i stedet.
3. Idempotens-nøglen flytter sig ikke. Det er den vigtigste negative kontrol:
   berigelsen må ikke gøre en replay til en ny agent.
4. En post uden original giver en pegning der siger det højt.
"""

from __future__ import annotations

import pytest

from core.services import agent_task_facade, side_tasks

MANDAT = (
    "# Sideopgave: Integritet\n\n"
    "## 1. Baggrund\n" + ("Kontekst der fylder. " * 700) + "\n"
    "## 9. Acceptkriterier\nHalen maa ikke forsvinde.\n"
)


@pytest.fixture()
def lager(monkeypatch):
    """Et isoleret side-task-lager — samme mønster som de øvrige tests."""
    state: list[dict] = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _k, _d: list(state))
    monkeypatch.setattr(
        side_tasks, "save_json", lambda _k, items: state.__setitem__(slice(None), items)
    )
    return state


def _post(lager, **extra):
    lager.append(
        {
            "side_task_id": "side-mandat01",
            "status": "pending",
            "title": "Integritet",
            "prompt": MANDAT,
            "tldr": "kort",
            **extra,
        }
    )
    return "side-mandat01"


# ── 1. genforening ────────────────────────────────────────────────────


def test_en_projektion_bliver_genforenet_til_hele_mandatet(lager):
    sid = _post(lager)
    sendt = MANDAT[:12000]
    ud = side_tasks.fuldt_mandat(sid, sendt=sendt)
    assert ud["grund"] == "projektion_af_mandatet"
    assert ud["prompt"].startswith(MANDAT)
    assert "Halen maa ikke forsvinde" in ud["prompt"]
    assert ud["fuld_laengde"] == len(MANDAT)


def test_hele_mandatet_gaar_uaendret_igennem(lager):
    sid = _post(lager)
    ud = side_tasks.fuldt_mandat(sid, sendt=MANDAT)
    assert ud["grund"] == "uaendret"
    assert ud["prompt"] == MANDAT


def test_tom_tekst_faar_mandatet(lager):
    sid = _post(lager)
    ud = side_tasks.fuldt_mandat(sid, sendt="")
    assert ud["grund"] == "projektion_af_mandatet"
    assert MANDAT in ud["prompt"]


# ── 2. kalderens egen instruks vinder ─────────────────────────────────


def test_en_anden_tekst_bliver_ikke_overskrevet(lager):
    """Et team-medlem faar sin EGEN opgave — den maa mandatet ikke spise."""
    sid = _post(lager)
    sendt = "Undersøg kun validator-laget. Svar paa dansk."
    ud = side_tasks.fuldt_mandat(sid, sendt=sendt)
    assert ud["grund"] == "anden_tekst_peger"
    assert ud["prompt"] == sendt  # ikke erstattet
    assert str(len(MANDAT)) in ud["note"]  # men laengden er oplyst
    assert "side-mandat01" in ud["note"]


# ── 3. ukendt post og ufuldstaendigt mandat ───────────────────────────


def test_ukendt_post_roerer_ikke_teksten(lager):
    ud = side_tasks.fuldt_mandat("side-findes-ikke", sendt="Behold mig")
    assert ud["grund"] == "intet_mandat"
    assert ud["prompt"] == "Behold mig"
    assert ud["note"] == ""


def test_ufuldstaendigt_mandat_siger_det_hoejt(lager):
    sid = _post(lager, mandate_complete=False)
    ud = side_tasks.fuldt_mandat(sid, sendt=MANDAT[:12000])
    assert "UFLDSTAENDIGT" in ud["prompt"]


def test_kortere_mandat_vinder_ikke_over_laengere_tekst(lager):
    lager.append(
        {"side_task_id": "side-kort", "status": "pending", "prompt": "kort mandat"}
    )
    ud = side_tasks.fuldt_mandat("side-kort", sendt="En meget laengere instruks her")
    assert ud["grund"] == "uaendret"
    assert ud["prompt"] == "En meget laengere instruks her"


# ── 4. idempotensen maa ikke flytte sig ───────────────────────────────


def _derive(prompt: str, sid: str) -> dict:
    return agent_task_facade.derive(
        owner_user_id="owner-1",
        origin_session_id="chat-1",
        parent_run_id="run-1",
        parent_agent_id="",
        description="Test",
        prompt=prompt,
        subagent_type="researcher",
        model="deepseek",
        run_in_background=False,
        side_task_id=sid,
    )


def test_idempotens_noeglen_flytter_sig_ikke_naar_mandatet_beriges(lager):
    """Berigelsen sker EFTER hashen — en replay maa ikke blive en ny agent."""
    sid = _post(lager)
    plan = _derive(MANDAT[:12000], sid)
    # Mandatet i lageret aendrer sig; hashen skal staa stille.
    lager[0]["prompt"] = MANDAT + "\n\ntilføjet senere\n"
    plan2 = _derive(MANDAT[:12000], sid)
    assert plan["idempotency_key"] == plan2["idempotency_key"]
    assert plan["mandate"]["mandate_id"] == plan2["mandate"]["mandate_id"]


def test_agentens_goal_baerer_hele_mandatet(lager):
    """Selve formaalet: det der SENDES er ikke kalderens projektion."""
    sid = _post(lager)
    plan = _derive(MANDAT[:12000], sid)
    assert "Halen maa ikke forsvinde" in plan["goal"]
    assert "FULDE mandat" in plan["goal"]


def test_uden_side_task_er_goal_uaendret(lager, monkeypatch):
    monkeypatch.setattr(agent_task_facade, "_session_scope", lambda _o, _s: ("", ""))
    plan = _derive("Bare en almindelig opgave", "")
    assert plan["goal"] == "Bare en almindelig opgave"


# ── 5. en anden tekst: agenten faar TEKSTEN, ikke en doed henvisning ──
# Maalt 14/12-2026 (side-fcf518be36): executoren fik «brug list_side_tasks»,
# havde intet saadant vaerktoej, og arbejdede paa titlen alene.


def test_anden_tekst_goal_baerer_sideopgavens_titel_prompt_og_evidens(lager):
    sid = _post(lager, evidence="Maalt: AGENT_NO_WRITE i run-42")
    plan = _derive("Brug list_side_tasks og find id'erne.", sid)
    goal = plan["goal"]
    assert goal.startswith("Brug list_side_tasks og find id'erne.")  # kalderen vinder
    assert "Sideopgave-titel: Integritet" in goal
    assert "Halen maa ikke forsvinde" in goal  # promptens hale, ikke kun laengden
    assert "AGENT_NO_WRITE i run-42" in goal


def test_anden_tekst_note_indeholder_mandatteksten(lager):
    sid = _post(lager)
    ud = side_tasks.fuldt_mandat(sid, sendt="Undersøg kun validator-laget.")
    assert MANDAT in ud["note"]
