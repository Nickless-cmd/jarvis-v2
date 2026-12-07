"""Fase 3: identiteten gennem retry OG procesgrænse, og udfaldet af et tomt svar.

HVORFOR (7/12-2026, fase 3-gaten): gaten kraever at hvert fysiske forsoeg er
sporet, og at det overlever en retry og en AEgte procesgraense — ikke kun et
traadskift. Maalt i drift foer denne fil: `costs.attempt_id` var sat i 0,9 % af
95.303 raekker, og `inference_identity` havde fem kaldesteder, alle i cheap- og
daemon-lanen. Mekanismen fandtes; den blev bare ikke baaret over graensen.

To ting bemaeles her, og de er forskellige:

* RETRY: hvert fysisk forsoeg skal have SIN EGEN `attempt_id`, mens jobbet
  (run'et) er det samme. En retry der genbruger noeglen ville bogfoere to
  forsoeg som ét — praecis den dublet-analyse der ikke kunne afgoeres.
* PROCESGRAENSE: en ContextVar findes ikke i en ny proces. `export_env()` /
  `from_env()` er broen, og testen her starter en AEgte subprocess for at maale
  den — ikke en mock af den.

Og for det tomme svar: `classify()` maa aldrig kalde et tomt forsoeg for et
svar, og et forsoeg maa kun afregnes én gang. Begge er maalt paa den rene
funktion og paa `AttemptLedger`, som er den vej der faktisk koerer.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from core.runtime import db_core
from core.services import inference_identity as II
from core.services import stream_settlement as S

ROD = Path(__file__).resolve().parents[1]


@pytest.fixture
def tom_db(tmp_path, monkeypatch):
    """Isoleret base med kun `costs` — nok til at maale bogfoeringen.

    Stien spejler `config.JARVIS_HOME = Path.home()/".jarvis-v2"`: barnet i
    procesgraense-testen faar HOME=tmp_path og skriver derfor til
    ``tmp_path/.jarvis-v2/state/jarvis.db``. Fixturen SKAL pege samme sted,
    ellers maaler testen to forskellige filer (fanget 7/12-2026).
    """
    p = tmp_path / ".jarvis-v2" / "state" / "jarvis.db"
    p.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(db_core, "DB_PATH", p)
    with db_core.connect() as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS costs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lane TEXT NOT NULL,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                input_tokens INTEGER NOT NULL DEFAULT 0,
                output_tokens INTEGER NOT NULL DEFAULT 0,
                cost_usd REAL NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT '',
                cache_hit_tokens INTEGER NOT NULL DEFAULT 0,
                cache_miss_tokens INTEGER NOT NULL DEFAULT 0,
                user_id TEXT NOT NULL DEFAULT '',
                run_id TEXT NOT NULL DEFAULT '',
                reasoning_tokens INTEGER NOT NULL DEFAULT 0,
                request_id TEXT NOT NULL DEFAULT '',
                attempt_id TEXT NOT NULL DEFAULT '',
                producer TEXT NOT NULL DEFAULT '',
                purpose TEXT NOT NULL DEFAULT '',
                provider_request_id TEXT NOT NULL DEFAULT ''
            )
            """
        )
        c.commit()
    return p


# ── RETRY: hvert fysisk forsoeg faar sin egen noegle ────────────────────

def test_retry_giver_nyt_attempt_id_men_samme_run():
    """To forsoeg i traek: to noegler, én koersel.

    Det er hele forskellen mellem «jeg proevede to gange» og «jeg proevede én
    gang». Genbrugte noeglen, ville de to forsoeg vaere en dublet i hovedbogen.
    """
    with II.attempt("visible_run", "user_turn") as foerste:
        pass
    with II.attempt("visible_run", "user_turn") as andet:
        pass
    assert foerste.startswith("att-")
    assert andet.startswith("att-")
    assert foerste != andet, "to fysiske forsoeg maa ikke dele forsoegs-noegle"


def test_attempt_noeglen_nulstilles_efter_brug():
    """En genbrugt worker-traad maa ikke baere en fremmed identitet videre."""
    with II.attempt("heartbeat", "tick") as inde:
        assert II.current_identity()["attempt_id"] == inde
    assert II.current_identity()["attempt_id"] == "", (
        "noeglen laekkede ud af sin kontekst — naeste kald ville arve den")


def test_kalderens_egen_noegle_vinder():
    """Har kalderen allerede en noegle (fx en rutines run-id), bruges den."""
    with II.attempt("routine_runner", "routine_execution",
                    attempt_id="att-mine") as noegle:
        assert noegle == "att-mine"


# ── PROCESGRAENSE: identiteten baeres over en AEgte subprocess ──────────

def test_export_env_skriver_de_rigtige_navne(monkeypatch):
    monkeypatch.delenv("JARVIS_ATTEMPT_ID", raising=False)
    monkeypatch.delenv("JARVIS_PRODUCER", raising=False)
    monkeypatch.delenv("JARVIS_PURPOSE", raising=False)
    with II.attempt("cheap_balancer", "titling", attempt_id="att-abc"):
        sat = II.export_env()
    assert sat == {"attempt_id": "att-abc", "producer": "cheap_balancer",
                   "purpose": "titling"}
    assert os.environ["JARVIS_ATTEMPT_ID"] == "att-abc"
    assert os.environ["JARVIS_PRODUCER"] == "cheap_balancer"


def test_broen_giver_barnet_miljonavnene_ikke_de_interne(tom_db):
    """Den samlede Popen-env skal baere JARVIS_*-navnene — maalt 7/12-2026.

    `export_env()` returnerer de INTERNE feltnavne (`attempt_id`), men skriver
    miljoe-navnene (`JARVIS_ATTEMPT_ID`). Den foerste version af koblingen gav
    barnet `attempt_id=att-x1` — en variabel det aldrig leder efter, altsaa en
    bro der saa koblet ud men baerer intet. Denne test maaler den SAMLEDE env
    som spawn-stedet bygger den, ikke broen isoleret.
    """
    from core.services import agent_cli_backend as B

    for navn in ("JARVIS_ATTEMPT_ID", "JARVIS_PRODUCER", "JARVIS_PURPOSE"):
        os.environ.pop(navn, None)

    assert B._identitet_til_barn() == {}, "uden identitet skal broen vaere tom"

    with II.attempt("agent_cli", "delegated_task", attempt_id="att-bro"):
        samlet = {**B._claude_spawn_env("claude-cli"), **B._identitet_til_barn()}

    assert samlet["JARVIS_ATTEMPT_ID"] == "att-bro"
    assert samlet["JARVIS_PRODUCER"] == "agent_cli"
    assert samlet["JARVIS_PURPOSE"] == "delegated_task"
    assert "attempt_id" not in samlet, (
        "barnet fik det interne feltnavn i stedet for miljoe-navnet")


def test_identiteten_naar_regnskabet_gennem_en_aegte_proces(tom_db, tmp_path):
    """Barnet er en RIGTIG proces. Dens raekke i costs skal baere identiteten.

    Det er den maaling der ikke kan goeres med en mock: en ContextVar findes
    ikke i en ny proces, saa kun en subprocess kan afgoere om broen virker.
    """
    kode = (
        "import json, os\n"
        "from core.services.inference_identity import from_env\n"
        "from core.costing.ledger import record_cost\n"
        "with from_env() as ident:\n"
        "    record_cost(lane='test', provider='p', model='m', cost_usd=0.01)\n"
        "print(json.dumps(ident))\n"
    )
    env = dict(os.environ)
    env.update({
        # `config.JARVIS_HOME` er `Path.home() / ".jarvis-v2"` — den laeser
        # IKKE en JARVIS_HOME-variabel. Barnet peges derfor paa temp via HOME.
        # Maalt 7/12-2026: uden dette skrev testen én raekke i den LEVENDE base.
        "HOME": str(tmp_path),
        "JARVIS_ATTEMPT_ID": "att-proces-1",
        "JARVIS_PRODUCER": "agent_cli",
        "JARVIS_PURPOSE": "delegated_task",
        "PYTHONPATH": str(ROD),
    })
    proc = subprocess.run(
        [sys.executable, "-c", kode], cwd=str(ROD), env=env,
        capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, f"barnet fejlede: {proc.stderr[-1500:]}"

    laest = json.loads(proc.stdout.strip().splitlines()[-1])
    assert laest == {"attempt_id": "att-proces-1", "producer": "agent_cli",
                     "purpose": "delegated_task"}

    # Barnets egen base — ikke den levende.
    import sqlite3
    c = sqlite3.connect(tom_db)
    try:
        raekke = c.execute(
            "SELECT attempt_id, producer, purpose, cost_usd FROM costs"
        ).fetchall()
    finally:
        c.close()
    assert len(raekke) == 1, "barnet skrev ikke praecis én omkostningspost"
    assert raekke[0][0] == "att-proces-1", "forsoegs-noeglen gik tabt over graensen"
    assert raekke[0][1] == "agent_cli"
    assert raekke[0][2] == "delegated_task"


def test_barn_uden_foraelder_identitet_faar_aerligt_tom(monkeypatch):
    """Et barn startet uden en foraelder skal ikke opfinde en identitet."""
    for navn in ("JARVIS_ATTEMPT_ID", "JARVIS_PRODUCER", "JARVIS_PURPOSE"):
        monkeypatch.delenv(navn, raising=False)
    with II.from_env() as laest:
        assert laest == {}
        assert II.current_identity()["attempt_id"] == ""


# ── TOMT SVAR: eksplicit udfald, aldrig tavst success ──────────────────

def test_tomt_svar_er_ikke_et_svar():
    """Hverken tekst, kald eller forfremmet svar → EMPTY_RESPONSE."""
    udfald = S.classify(S.Attempt())
    assert udfald.reason == S.EMPTY_RESPONSE
    assert udfald.event != S.ASSISTANT_MESSAGE, "et tomt forsoeg blev kaldt et svar"
    assert udfald.next_action == S.RETRY_WITHIN_POLICY


def test_kun_privat_raesonnement_er_heller_ikke_et_svar():
    udfald = S.classify(S.Attempt(reasoning_blocks=("jeg taenker",)))
    assert udfald.reason == S.EMPTY_RESPONSE


def test_sendt_praefiks_kan_ikke_vaere_tomt():
    """Er der sendt bytes, ER der et svar — klassificeringen maa ikke lyve."""
    with pytest.raises(AssertionError):
        S.classify(S.Attempt(emitted_prefix="Hej med dig"))


def test_et_forsoeg_afregnes_kun_en_gang():
    """To afregninger af samme forsoeg er to historikker om ét kald."""
    ledger = S.AttemptLedger()
    foerste = S.classify(S.Attempt())
    ledger.settle("att-1", foerste)
    with pytest.raises(S.AlreadySettled):
        ledger.settle("att-1", S.classify(S.Attempt(text_blocks=("sent svar",))))
