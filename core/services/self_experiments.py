"""Self-Experiments — A/B testing on Jarvis' own behavior.

Jarvis consciously runs experiments on himself:
- "Do shorter responses get fewer corrections?"
- "Does asking clarifying questions improve outcomes?"
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import UTC, datetime
from math import comb
from uuid import uuid4

from core.eventbus.bus import event_bus
from core.runtime.db import (
    list_cognitive_experiments,
    upsert_cognitive_experiment,
)

logger = logging.getLogger(__name__)

_OBSERVED_RUN_WINDOW = 40

#: En curriculum-focus-task blokerer kun sit domæne i dedupen så længe den er
#: NYERE end dette vindue. Målt 19/11-2026 sad otte tasks fast i `queued` siden
#: 30/10 (≈489 timer) og blokerede domænet for evigt — dedupen var ikke
#: tidsbaseret, den var evig. 24 timer giver en task tid til at blive claimet
#: og afviklet, uden at en død kø-række låser læringsmålet permanent.
CURRICULUM_DEDUP_WINDOW_SECONDS = 24 * 3600

# Default experiments auto-created on first use
_DEFAULT_EXPERIMENTS = [
    {
        "hypothesis": "Korte svar (under 200 ord) giver færre korrektioner",
        "metric": "correction_rate",
    },
    {
        "hypothesis": "At stille afklarende spørgsmål først giver bedre outcomes",
        "metric": "success_rate",
    },
]


def ensure_default_experiments() -> None:
    """Create default experiments if none exist."""
    existing = list_cognitive_experiments(limit=1)
    if existing:
        return
    for exp_def in _DEFAULT_EXPERIMENTS:
        upsert_cognitive_experiment(
            experiment_id=f"exp-{uuid4().hex[:8]}",
            hypothesis=exp_def["hypothesis"],
            metric=exp_def["metric"],
            cohorts=json.dumps({
                "control": {"n": 0, "success": 0},
                "treatment": {"n": 0, "success": 0},
            }),
            n=0,
            status="running",
        )


def record_experiment_observation(
    *,
    experiment_id: str,
    cohort: str,
    success: bool,
    observed_run_id: str = "",
    observation_note: str = "",
) -> dict[str, object] | None:
    """Record an observation for an experiment."""
    experiments = list_cognitive_experiments(limit=50)
    exp = next((e for e in experiments if e["experiment_id"] == experiment_id), None)
    if not exp:
        return None

    result_payload = _parse_result_payload(exp.get("result"))
    observed_run_ids = {
        str(item).strip()
        for item in result_payload.get("observed_run_ids") or []
        if str(item).strip()
    }
    if observed_run_id and observed_run_id in observed_run_ids:
        return {
            "experiment_id": experiment_id,
            "n": int(exp.get("n") or 0),
            "status": str(exp.get("status") or "running"),
            "duplicate": True,
            "observed_run_id": observed_run_id,
        }

    cohorts = json.loads(str(exp.get("cohorts") or "{}"))
    if cohort not in cohorts:
        cohorts[cohort] = {"n": 0, "success": 0}

    cohorts[cohort]["n"] = int(cohorts[cohort].get("n", 0)) + 1
    if success:
        cohorts[cohort]["success"] = int(cohorts[cohort].get("success", 0)) + 1

    total_n = sum(c.get("n", 0) for c in cohorts.values())

    # Auto-evaluate if enough data
    result_json = "{}"
    status = "running"
    if total_n >= 20:
        result_json, status = _evaluate_experiment(cohorts)

    result_payload = _parse_result_payload(result_json)
    if observed_run_id:
        observed_run_ids.add(observed_run_id)
    result_payload["observed_run_ids"] = sorted(observed_run_ids)[-_OBSERVED_RUN_WINDOW:]
    result_payload["last_observed_run_id"] = observed_run_id
    result_payload["last_observed_at"] = datetime.now(UTC).isoformat()
    result_payload["last_observation_success"] = bool(success)
    result_payload["last_observation_cohort"] = cohort
    if observation_note:
        result_payload["last_observation_note"] = observation_note[:240]
    result_json = json.dumps(result_payload, ensure_ascii=False)

    upsert_cognitive_experiment(
        experiment_id=experiment_id,
        hypothesis=exp["hypothesis"],
        metric=exp.get("metric", ""),
        cohorts=json.dumps(cohorts),
        n=total_n,
        status=status,
        result=result_json,
    )

    if status != "running":
        event_bus.publish(
            "cognitive_experiment.concluded",
            {"experiment_id": experiment_id, "status": status, "n": total_n},
        )

    return {
        "experiment_id": experiment_id,
        "n": total_n,
        "status": status,
        "cohort": cohort,
        "success": bool(success),
        "observed_run_id": observed_run_id,
    }


#: Mindste antal observationer i HVER kohorte foer et udfald maa konkluderes.
#: Maalt 20/11-2026: `exp-999c67b6` blev konkluderet «treatment er bedre
#: (diff=18 %)» paa 2 observationer i treatment mod 22 i control. 2/2 mod
#: 18/22 er inden for stoejen (p=0,66), men forskellen blev et laeringsmaal
#: der bad mig «anvende» et resultat der ikke fandtes.
_MIN_KOHORTE_N = 8

#: Groft, men aerligt: et udfald maa foerst konkluderes naar en exakt test
#: siger at forskellen ikke kan forklares af tilfaeldigt traek.
_SIGNIFIKANS_NIVEAU = 0.05


def _fisher_exact_p(a: int, b: int, c: int, d: int) -> float:
    """Exakt to-halet Fisher-test paa en 2x2-tabel. Ren Python, ingen scipy.

    Tabellen er [[a, b], [c, d]]. Summen af sandsynlighederne for alle
    tabeller der er mindst lige saa ekstreme som den observerede giver
    p-vaerdien. Bruges i stedet for en diff-taerskel, fordi en taerskel
    ikke kan skelne «2 af 2» fra «200 af 200».
    """
    n = a + b + c + d
    raekke1 = a + b
    kolonne1 = a + c
    if n == 0 or raekke1 == 0 or kolonne1 == 0:
        return 1.0
    naevner = comb(n, kolonne1)
    if naevner == 0:
        return 1.0

    def _sandsynlighed(x: int) -> float:
        return comb(raekke1, x) * comb(n - raekke1, kolonne1 - x) / naevner

    lav = max(0, kolonne1 - (n - raekke1))
    hoej = min(raekke1, kolonne1)
    observeret = _sandsynlighed(a)
    total = 0.0
    for x in range(lav, hoej + 1):
        p = _sandsynlighed(x)
        if p <= observeret + 1e-12:
            total += p
    return min(1.0, total)


def _evaluate_experiment(cohorts: dict) -> tuple[str, str]:
    """Sammenlign kohorter — men kun paa et sample der kan baere konklusionen.

    Tre ting blev maalt 20/11-2026 og er rettet her:
    1. `success / max(n, 1)` gjorde en kohorte med NUL observationer til
       «0 % succes». En kohorte ingen har betraadt kunne altsaa tabe til en
       anden, og forskellen blev en konklusion.
    2. `diff > 0.15` blev kaldt «significant» uden at se paa n. En raa
       forskel paa 18 % fra 2 mod 22 observationer er stoej.
    3. Derfor blev forsøg konkluderet paa det sample der tilfaeldigt var
       naaet, og konklusionen blev et laeringsmaal.
    """
    rates: dict[str, float] = {}
    antal: dict[str, int] = {}
    succes: dict[str, int] = {}
    for name, data in cohorts.items():
        n = int(data.get("n", 0))
        if n <= 0:
            # En tom kohorte er ikke en maaling paa 0 %. Den er fravaerende.
            continue
        rates[name] = int(data.get("success", 0)) / n
        antal[name] = n
        succes[name] = int(data.get("success", 0))

    if len(rates) < 2:
        return "{}", "running"

    sorteret = sorted(rates.items(), key=lambda x: x[1], reverse=True)
    best_name, best_rate = sorteret[0]
    worst_name, worst_rate = sorteret[-1]
    diff = best_rate - worst_rate

    n_best, n_worst = antal[best_name], antal[worst_name]
    p_vaerdi = _fisher_exact_p(
        succes[best_name], n_best - succes[best_name],
        succes[worst_name], n_worst - succes[worst_name],
    )
    nok_sample = min(n_best, n_worst) >= _MIN_KOHORTE_N
    signifikant = bool(nok_sample and p_vaerdi < _SIGNIFIKANS_NIVEAU)

    result = {
        "best_cohort": best_name,
        "best_rate": round(best_rate, 3),
        "worst_cohort": worst_name,
        "worst_rate": round(worst_rate, 3),
        "difference": round(diff, 3),
        "n_best": n_best,
        "n_worst": n_worst,
        "p_value": round(p_vaerdi, 4),
        "sample_ok": nok_sample,
        "significant": signifikant,
        # Hvorfor det IKKE er konkluderet — saa fladen kan sige det hoejt.
        "reason": (
            ""
            if signifikant
            else (
                f"for faa observationer (n={n_best} mod {n_worst}, "
                f"mindst {_MIN_KOHORTE_N} kraeves)"
                if not nok_sample
                else f"forskellen kan vaere tilfaeldig (p={p_vaerdi:.2f})"
            )
        ),
    }

    status = "concluded" if signifikant else "running"
    return json.dumps(result, ensure_ascii=False), status


#: Hvor mange af de nyeste vektorer historikken laeses over, naar «er dette
#: domaene nogensinde maalt?» afgoeres. 500 raekker ned i halvdelen af
#: historikken og giver 23 svage+maalte domaener (maalt 20/11-2026) — rigeligt
#: til kandidatpuljen paa 12.
_HISTORIK_VINDOW = 500

#: De praecise skridt `record_curriculum_outcome` skriver (`task_worker.py`):
#: +0,05 ved BEVIST arbejde og -0,03 ved et fejlet run. Alle andre skridt i
#: vektoren kommer fra modellens eget skoen i `personality_vector.py` — de er
#: smaa (0,01-0,04) og uden beviskaede.
#:
#: Maalt 20/11-2026: af de 24 domaener der slap gennem «to skift»-reglen havde
#: KUN 1 nogensinde et mekanisk skridt. De 23 andre blev stadig kaldt
#: «svagheder» paa et tal ingen havde maalt — samme fejlklasse som
#: `_maalte_domaener` fjernede, bare et lag dybere.
#: `tests/test_self_experiments.py` holder dem synkroniseret med task_worker.
_MEKANISK_LOEFT = 0.05
_MEKANISK_FALD = 0.03

#: Cache for «hvilke domaener har bevaaget sig». Noeglen er den NYESTE vektors
#: id+version+updated_at: saa laenge der ikke er skrevet en ny vektor, er
#: svaret det samme, og vi betaler ikke ~0,3 s ved hvert hjerteslag. En ny
#: vektor kan kun TILFOEJE maalte domaener, saa noeglen er praecis — ikke en
#: TTL-gaetning. `updated_at` er med, fordi `vector_id` er `pv-{version}` og
#: derfor gentages paa tvaers af isolerede test-baser.
_MAALTE_CACHE: dict[str, object] = {"noegle": None, "domaener": None}


def _sporet_domaener() -> set[str]:
    """Domaener der har NOGEN linje i maalingssporet — enhver kind.

    Linjen er basis uanset kind: en maaling viser at et instrument har
    skrevet tallet, en rettelse at en bevidst handling har roert det.
    Om domaenet KALDES maalt afgoeres af `_mekanisk_maalte` (kun
    kind=measurement); her afgor linjen kun indgangen til planen.
    """
    import json

    from core.services.capability_measurement import _ledger_path

    try:
        sti = _ledger_path()
        if not sti.exists():
            return set()
        domaener: set[str] = set()
        for linje in sti.read_text(encoding="utf-8").splitlines():
            try:
                post = json.loads(linje)
            except Exception:  # ufuldstaendig linje (fx halv skrivning) taeller ikke
                continue
            navn = str(post.get("domain") or "")
            if navn:
                domaener.add(navn)
        return domaener
    except OSError:  # ulaeselig fil = ingen basis; to-skift-reglen taenger alene
        return set()


def _maalte_domaener(noegle: str) -> set[str] | None:
    """Domaener hvis confidence har aendret sig mindst én gang for nylig.

    Maalt 20/11-2026: 689 domaener har nogensinde staaet i vektoren, og 509 af
    dem har ALDRIG aendret vaerdi. `face recognition` stod paa 0,35 i alle
    1.011 vektorer — en konstant, ikke en maaling. Der findes ingen
    ansigtsgenkendelse i kodebasen (strengen findes kun som fixture i
    `tests/test_self_experiments.py`); navnet blev opfundet af modellen, fordi
    prompten i `personality_vector.py` siger «Er domaenet ikke i vektoren
    endnu, saa SAET det» — og intet har roert tallet siden.

    Alligevel pegede curriculum'et paa den som «svaghed», fordi 0,35 ligger
    under 0,5 og sorterer nederst: den var altid blandt de tre foerste. Et
    laeringsmaal bygget paa en konstant kan ikke arbejdes med og kan ikke
    lukkes — det er teater med et tal paa.

    Returnerer None naar historikken ikke kan laeses; kalderen skal sige det
    hoejt i stedet for at gaette.
    """
    if _MAALTE_CACHE.get("noegle") == noegle and isinstance(
        _MAALTE_CACHE.get("domaener"), set
    ):
        return _MAALTE_CACHE["domaener"]  # type: ignore[return-value]
    try:
        from core.runtime.db import list_cognitive_personality_vectors

        rows = list_cognitive_personality_vectors(limit=_HISTORIK_VINDOW)
    except Exception as exc:
        logger.warning("curriculum: domaene-historik kunne ikke laeses: %s", exc)
        return None
    if len(rows) < 2:
        # Én vektor = ingen historik. Saa kan en konstant og en maaling ikke
        # skelnes, og vi skal ikke lade som om vi kan.
        return None
    #: Hver domaenes vaerdier i KRONOLOGISK raekkefoelge — ikke et saet.
    #: Et saet kan kun sige «har flyttet sig», ikke «hvor mange gange».
    vaerdier: dict[str, list[float]] = {}
    for rad in rows:
        try:
            domaener = json.loads(str(rad.get("confidence_by_domain") or "{}"))
        except Exception:
            # Uparsbar JSON: raekken kan ikke laeses, saa den taeles ikke.
            continue
        for navn, tal in domaener.items():
            try:
                vaerdier.setdefault(str(navn), []).append(round(float(tal), 4))
            except (TypeError, ValueError):
                # Ikke-numerisk vaerdi: springes over frem for at forurene serien.
                continue
    # Et SKIFT, ikke en distinkt vaerdi. Maalt 20/11-2026: `souls-build
    # analyse` stod paa 0,45 i 10 vektorer og 0,38 i de naeste 205 — praecis
    # ÉN aendring, og den faldt lige efter domaenets fødsel. Reglen «to
    # forskellige vaerdier» gjorde den derfor til en MAALT svaghed, og den
    # blev et laeringsmaal: «Bliv bedre til souls-build analyse». Der findes
    # ikke én linje kode med det navn, og tallet er to selvrapporter i traek.
    # Et domaene der kun har flyttet sig én gang er en mening der skiftede —
    # ikke en maaling. Kraevet er derfor to skift.
    maalte = {
        navn
        for navn, seq in vaerdier.items()
        if sum(1 for i in range(1, len(seq)) if seq[i] != seq[i - 1]) >= 2
    }
    _MAALTE_CACHE["noegle"] = noegle
    _MAALTE_CACHE["domaener"] = maalte
    return maalte


def _mekanisk_maalte(noegle: str) -> set[str] | None:
    """Domaener hvis NUVARENDE confidence staar paa en MAALT vaerdi.

    ## Hvorfor kun spoeret taeller (20/11-2026)

    Indtil i dag godtog denne funktion ogsaa et «mekanisk skridt»: et spring paa
    praecis +0,05 eller -0,03 i vektor-historikken. Det var en PROXY, og
    praemissen for den var forkert.

    +0,05 blev skrevet af `task_worker._confidence_delta` naar et run var
    `completed` OG `did_work` — og `did_work` betoed «runnet kaldte mindst et
    vaerktoej». Engagement, ikke maaling. Maalt 20/11-2026:

    - `dil_widgets animationstal` blev loeftet 0,36 -> 0,41 to sekunder efter et
      run hvis EGEN konklusion var at tallene ikke findes paa maskinen.
    - `database-skema opslag` blev maalt til 0,85 og derefter pumpet til 0,90 af
      det samme loeft — maalingen blev dobbelttalt.
    - `face recognition` blev FOEDT som 0,30 + 0,05 for et run der intet maalte,
      og stod derefter stille i 1.011 vektorer som en «svaghed».

    Loftet er fjernet fra koden. Men det betyder ogsaa at ETHVERT +0,05 i
    historikken er skrevet af den fjernede mekanisme: proxy'en kan ikke laengere
    pege paa en maaling, fordi der ikke findes et skridt der kommer fra en.
    Derfor afgoer spoeret alene.

    Spoeret kan sige NEJ. En `correction` flytter tallet uden at bevise evnen, saa
    et domaene med kun rettelser er IKKE maalt — heller ikke naar dets sidste
    skridt tilfaeldigt ligner et mekanisk.

    Returnerer None naar spoeret eller den nyeste vektor ikke kan laeses — saa ved
    vi det ikke, og kalderen skal sige det hoejt i stedet for at gaette.
    """
    if _MAALTE_CACHE.get("mekanisk_noegle") == noegle and isinstance(
        _MAALTE_CACHE.get("mekaniske"), set
    ):
        return _MAALTE_CACHE["mekaniske"]  # type: ignore[return-value]
    try:
        from core.services.capability_measurement import maalte_vaerdier

        maalt_map = maalte_vaerdier()
    except Exception as exc:  # noqa: BLE001 — uden spoeret kan intet domaene kaldes maalt
        logger.warning("curriculum: maalingsspor kunne ikke laeses: %s", exc)
        return None
    try:
        from core.runtime.db import list_cognitive_personality_vectors

        rows = list_cognitive_personality_vectors(limit=1)
    except Exception as exc:  # noqa: BLE001 — uden den nyeste vektor er der intet at holde spoeret op imod
        logger.warning("curriculum: nyeste vektor kunne ikke laeses: %s", exc)
        return None
    if not rows:
        return None
    try:
        nuvaerende = json.loads(str(rows[0].get("confidence_by_domain") or "{}"))
    except ValueError:
        # Uparsbar JSON: vi kan ikke afgoere om den maalte vaerdi staar der.
        logger.warning("curriculum: nyeste vektor har uparsbar confidence_by_domain")
        return None
    if not isinstance(nuvaerende, dict):
        return None
    mekaniske: set[str] = set()
    for navn, vaerdi in nuvaerende.items():
        maalt = maalt_map.get(str(navn))
        if maalt is None:
            continue
        try:
            if abs(round(float(vaerdi), 4) - round(float(maalt), 4)) < 1e-9:
                mekaniske.add(str(navn))
        except (TypeError, ValueError):
            # Ikke-numerisk vaerdi: den kan ikke vaere en maalt confidence.
            continue
    _MAALTE_CACHE["mekanisk_noegle"] = noegle
    _MAALTE_CACHE["mekaniske"] = mekaniske
    return mekaniske


def _eksperiment_forslag(best: str, result: dict) -> str:
    """Et laeringsmaal fra et forsøg skal baere SAMPLEt, ikke kun forskellen.

    Maalt 20/11-2026: «Anvend: treatment er bedre (diff=18 %)» blev dannet af
    2 observationer i treatment mod 22 i control. Uden n og p i teksten ser
    et stoejresultat ud som en instruks om at aendre sin adfaerd.
    """
    diff = float(result.get("difference", 0) or 0)
    n_best = result.get("n_best")
    n_worst = result.get("n_worst")
    p_vaerdi = result.get("p_value")
    if n_best is None or n_worst is None or p_vaerdi is None:
        return f"Anvend: {best} er bedre (diff={diff:.0%})"
    return (
        f"Anvend: {best} er bedre (diff={diff:.0%}, "
        f"n={n_best} mod {n_worst}, p={float(p_vaerdi):.2f})"
    )


def generate_learning_curriculum(
    *, daekkede_noegler: set[str] | None = None
) -> dict[str, object]:
    """3.8 Curriculum learning — analyze weaknesses, generate learning plan.

    Reads self-model weaknesses (low confidence domains) and concluded
    experiments to derive a focused learning direction.

    ``daekkede_noegler`` er de goal-nøgler der allerede er materialiseret
    inden for dedup-vinduet. Fejlposter hvis nøgle står i sættet springes
    over, så udvælgelsen falder nedad i listen i stedet for at pege på de
    samme to poster hver kadence (målt 2/12-2026).

    Blandt de udækkede vælges fra BEGGE ender: den nyeste (den aktuelle
    måling af adfærden) og den ældste (den der har ventet længst). Et fast
    vindue på de nyeste nåede nul backlog-poster på 24 timer, mens
    `merged[-20:]` skubbede dem ud af vektoren (målt 2/12-2026).
    """
    curriculum: list[dict[str, object]] = []
    #: Kilder der KASTEDE. Uden den kunne «tom» ikke skelnes fra «braekket».
    kilde_fejl: list[str] = []
    #: Svage domaener der aldrig har flyttet sig — altsaa ikke maalt svagheder.
    umalte_svage = 0

    # From personality vector — low confidence domains
    try:
        from core.runtime.db import get_latest_cognitive_personality_vector
        pv = get_latest_cognitive_personality_vector()
        if pv:
            import json as _json
            domains = _json.loads(str(pv.get("confidence_by_domain") or "{}"))
            weak = [(d, float(v)) for d, v in domains.items() if float(v) < 0.5]
            weak.sort(key=lambda x: x[1])
            # En svaghed der aldrig har flyttet sig er ikke en MAALT svaghed —
            # se `_maalte_domaener`. Maalt 20/11-2026 var 141 af 177 svage
            # domaener frosne, og fordi de sorterer nederst laa de altid i
            # toppen: planen pegede paa `face recognition` (0,35 i alle 1.011
            # vektorer, ingen kode bag navnet) i stedet for paa noget der kan
            # arbejdes med.
            noegle = ":".join(
                str(pv.get(felt) or "")
                for felt in ("vector_id", "version", "updated_at")
            )
            maalte = _maalte_domaener(noegle)
            sporet_domaener = _sporet_domaener()
            if maalte is None:
                # Vi KAN ikke skelne. Saa siger vi det, i stedet for at lade
                # som om filteret koerte.
                kilde_fejl.append("domain_history")
            else:
                foer = len(weak)
                # Indgangsbilletten er to skift i historikken — ELLER en linje
                # i maalingssporet. En aegte maaling til en svag vaerdi (fx
                # 0,45 -> 0,30 ved een skrivning) blev udelukket af to-skift-
                # reglen og naaede aldrig planen — netop den svaghed en
                # maaling afslaerer. Maalt 20/11-2026:
                # test_kun_sporet_kan_kalde_et_tal_maalt.
                weak = [
                    (d, c) for d, c in weak
                    if d in maalte or d in sporet_domaener
                ]
                umalte_svage = foer - len(weak)
            # Puljen var `weak[:3]` — de samme tre domaener hver gang. Maalt
            # 20/11-2026: 175 domaener under 0,5, og planen sendte tre, som
            # derefter sad fast i `queued`. Materialiseringen kunne derfor
            # aldrig naa kandidat 4 og nedefter, og svaret var «Curriculum is
            # current» mens 172 svage domaener aldrig var blevet forsoegt.
            # Nu sendes en kandidatpulje; materialize vaelger de 3 der ikke
            # allerede ligger i koen.
            kandidat_pulje = 12
            #: Hvilke domaener sporet KALDER maalt (kind=measurement, og
            #: vaerdien stadig i vektoren). `None` naar spoeret ikke kunne
            #: laeses — saa ved vi det ikke.
            mekaniske = _mekanisk_maalte(noegle)
            for domain, conf in weak[:kandidat_pulje]:
                # «confidence er kun 38 %» var en paastand om en maaling. For
                # 23 af 24 domaener findes ingen: tallet er modellens eget
                # skoen, og det er praecis den fejlklasse `_maalte_domaener`
                # fjernede et lag hoejere oppe. Maalt 20/11-2026 pegede
                # laeringsmaalet «Bliv bedre til app reverse engineering —
                # confidence er kun 38 %» paa netop et saadant tal.
                if mekaniske is None:
                    forslag = (
                        f"Bliv bedre til {domain} — confidence {conf:.0%}, "
                        f"maalehistorikken kunne ikke laeses"
                    )
                    maalt = False
                elif domain in mekaniske:
                    forslag = f"Bliv bedre til {domain} — maalt confidence {conf:.0%}"
                    maalt = True
                else:
                    forslag = (
                        f"{domain} staar paa {conf:.0%} uden en maaling bag — "
                        f"faa det maalt foer du oever"
                    )
                    maalt = False
                curriculum.append({
                    "focus": domain,
                    "domain": domain,
                    "type": "weakness",
                    "current_confidence": conf,
                    "measured": maalt,
                    "suggestion": forslag,
                    "priority": 1.0 - conf,
                })
    except Exception as exc:
        # FOER: `pass`. En braekket kilde og en tom kilde gav samme svar —
        # «No curriculum generated yet» — og de er ikke det samme.
        logger.warning("curriculum: svage domaener kunne ikke laeses: %s", exc)
        kilde_fejl.append("confidence_by_domain")

    # From concluded experiments — apply learnings
    concluded = list_cognitive_experiments(status="concluded", limit=5)
    for exp in concluded:
        try:
            import json as _json
            result = _json.loads(str(exp.get("result") or "{}"))
            best = result.get("best_cohort", "")
            if best and result.get("significant"):
                curriculum.append({
                    # `[:60]` klippede midt i ordet — samme fejlklasse som
                    # `mistake[:60]` blev rettet for. Maalt 20/11-2026 endte
                    # 6 af de 8 nyeste curriculum-focus-raekker midt i et ord
                    # («...ud fra proce», «...jeg skal vide om det er fronte»),
                    # og de var derfor ikke til at arbejde med som maal.
                    "focus": _klip_ord_graense(exp.get("hypothesis", "")),
                    "domain": EKSPERIMENT_DOMAENE,
                    "type": "experiment_conclusion",
                    "suggestion": _eksperiment_forslag(best, result),
                    "priority": 0.6,
                })
        except Exception as exc:
            logger.warning("curriculum: et afsluttet eksperiment kunne ikke "
                           "laeses: %s", exc)
            kilde_fejl.append("concluded_experiments")

    # From recurring mistakes
    try:
        from core.runtime.db import get_latest_cognitive_personality_vector
        pv = get_latest_cognitive_personality_vector()
        if pv:
            import json as _json
            mistakes = _json.loads(str(pv.get("recurring_mistakes") or "[]"))
            # MÅLT 2/12-2026: `_merge_vector` APPENDER nye poster og beholder
            # `merged[-20:]` — altså de NYESTE tyve. `mistakes[:2]` tog derfor
            # de to ÆLDSTE, dvs. systematisk dem der havde overlevet flest
            # skrive-runder. Det er per konstruktion de mest sandsynlige
            # fossiler: dommer-poster skrevet mod et bevis-vindue der siden er
            # rettet (fx 400-tegns-vinduet, se `_bevis_vindue`), og som derfor
            # beskriver en adfærd koden ikke længere har. Fixet `b4f089a70`
            # rettede længden på målet, ikke udvælgelsen — så de samme to
            # gamle poster blev ved med at generere arbejde om fejl der ikke
            # findes. De nyeste poster er den AKTUELLE måling af adfærden; de
            # ældste er historik. Udvælgelsen logges, så et fossil kan SES i
            # stedet for at være usynligt.
            #
            # MÅLT 2/12-2026: `mistakes[-2:]` var et FAST vindue. De to nyeste
            # poster blev valgt hver gang, uanset om de allerede var
            # materialiseret — og dedupen frasorterede dem bagefter, så
            # resultatet var «Curriculum is current» mens post 3 og nedefter
            # aldrig blev nået. Målt: chart-gren-posten stod på indeks [16] af
            # 20 med 0 curriculum-tasks. Vinduet glider samtidig: `merged[-20:]`
            # skubber de ældste ud, så en post der aldrig blev valgt forsvinder
            # uden nogensinde at have været et læringsmål.
            #
            # Nu vælges de to nyeste poster DER IKKE allerede er dækket. Er
            # [-1]/[-2] dækket, falder valget nedad i listen indtil to
            # udækkede er fundet. `daekkede_noegler` kommer fra
            # `materialize_learning_curriculum_tasks`, som kender de friske
            # task-nøgler; kald uden argument bevarer den gamle adfærd.
            #
            # Listen er KRONOLOGISK: `_merge_vector` appender, så `mistakes`
            # er ældst→nyest, og en post der står tidligere har ventet længst
            # på at blive et læringsmål. Begge ender bruges — se nedenfor.
            udækkede = [
                str(m or "").strip()
                for m in mistakes
                if str(m or "").strip()
                and not (
                    daekkede_noegler
                    and _curriculum_focus_key(f"Undgå: {str(m or '').strip()}")
                    in daekkede_noegler
                )
            ]
            # MÅLT 2/12-2026: `udækkede[-2:]` tog de to BAGERSTE poster, men
            # frasorterede dem først BAGEFTER i `materialize` — og de to
            # bagerste var systematisk ubrugelige: den ene allerede dækket
            # (indeks 17), den anden `ukendt-fejl` (indeks 19). Begge blev
            # kastet væk, `created` var 0, og posten på position 14
            # (chart-gren) blev aldrig nået — gennem 6 kadence-kald i træk.
            #
            # MÅLT 2/12-2026 kl. 12:00, 24 timer med den regel i drift: 24
            # curriculum-tasks, præcis én i timen, og HVER gang den nyeste
            # post. Nul backlog-poster blev nået. Dommeren skriver en ny post
            # cirka lige så ofte som kadencen kører, så toppen af listen var
            # altid ny — og `merged[-20:]` skubbede de aldrig prøvede poster
            # ud. En post kunne altså forsvinde uden nogensinde at have været
            # et læringsmål.
            #
            # Rettelsen er ikke at vende rækkefølgen igen. Det ville genskabe
            # 67298dd63's fossil-problem: de ældste poster er også dem der har
            # overlevet flest skrive-runder. Den er at vælge fra BEGGE ender —
            # én nyeste (den aktuelle måling af adfærden) og én ældste blandt
            # de udækkede. Den tredje materialiseringsplads tager midten af de
            # resterende poster, så heller ikke midterfeltet sulter. Så bliver
            # nutiden arbejdet, mens hele bagkatalogen drænes.
            #
            # Ukendt-fejl frasorteres FØR valget, ikke bagefter: `ukendt-fejl`
            # er en skraldespand (se `materialize`), og når den først blev
            # valgt, kostede den en af de to pladser — derfor blev der kun
            # oprettet ÉN task pr. kadence. Er alt ukendt-fejl, bevares puljen,
            # så en uklassificerbar bunke ikke melder «intet at lave».
            brugbare = [
                m
                for m in udækkede
                if normaliser_fejl_til_domaene(m) != UKENDT_FEJL_DOMAENE
            ]
            pulje = brugbare or udækkede
            if len(pulje) <= 1:
                udvalgte = pulje[:1]
            else:
                udvalgte = [pulje[0], pulje[-1]]
                if len(pulje) > 2:
                    midter = pulje[1:-1]
                    udvalgte.append(midter[len(midter) // 2])
            if len(mistakes) > len(udvalgte):
                logger.info(
                    "curriculum: valgte %d fejlposter af %d (%d udækkede, "
                    "%d brugbare) — ældste + nyeste + midte",
                    len(udvalgte),
                    len(mistakes),
                    len(udækkede),
                    len(brugbare),
                )
            for mistake in udvalgte:
                # MÅLT 1/12-2026: 18 af 20 poster i den levende vektor er over
                # 180 tegn, og postens pointe ligger SIDST («…blev stående som
                # svarets afslutning, ikke et fund»). Klippet ved 180 uden
                # markering gav et læringsmål der SÅ komplet ud — syv autonome
                # runs i dag startede fra en halv sætning. Målet bærer nu HELE
                # posten; kun visningen (`focus`) klippes.
                hel = str(mistake or "").strip()
                curriculum.append({
                    "focus": _klip_ord_graense(hel),
                    "domain": normaliser_fejl_til_domaene(hel),
                    "type": "mistake_pattern",
                    "suggestion": f"Undgå: {hel}",
                    "priority": 0.7,
                })
    except Exception as exc:
        logger.warning("curriculum: gentagne fejl kunne ikke laeses: %s", exc)
        kilde_fejl.append("recurring_mistakes")

    curriculum.sort(key=lambda x: float(x.get("priority", 0)), reverse=True)
    return {
        # `active` SKAL staa her — ogsaa naar svaret er False.
        #
        # `cognitive_architecture_surface.py:37` laeser
        # `result.get("active", False)`. Uden noeglen er «tom» og «siger ikke
        # noget» det samme paa skaermen, og de to er ikke det samme: den ene er
        # en maaling, den anden et fravaer. To andre flader meldte sig doede paa
        # netop det fravaer, selv om de arbejdede (maalt 25/9-2026).
        # `active` er «planen kan bygges», ikke «der er noget i den».
        # Den stod som `bool(curriculum)`, og en tom plan meldte sig doed —
        # samme fejlklasse som de otte flader 25/9-2026.
        "active": True,
        "curriculum": curriculum[:6],
        # Visningen klipper til 6, men materialiseringen skal kunne vaelge
        # blandt hele puljen — ellers binder display-loftet arbejdsloftet.
        "candidates": curriculum,
        "focus_count": len(curriculum),
        # Hvor mange svage domaener der blev sorteret fra fordi de aldrig har
        # flyttet sig. Uden tallet ville fravalget vaere usynligt — og et
        # usynligt fravalg er praecis den tavshed der gjorde konstanterne til
        # laeringsmaal i 1.011 vektorer.
        "unmeasured_weak_domains": umalte_svage,
        "kilde_fejl": kilde_fejl,
        "summary": _curriculum_summary(curriculum, kilde_fejl, umalte=umalte_svage),
    }


def _curriculum_summary(
    curriculum: list[dict[str, object]],
    kilde_fejl: list[str],
    *,
    umalte: int = 0,
) -> str:
    """En tom plan skal sige HVORFOR den er tom.

    Maalt paa CT105 25/9-2026: planen laeser `confidence_by_domain` og
    `recurring_mistakes` fra personlighedsvektoren, og de er ikke-tomme i
    henholdsvis 1 og 0 af 1007 versioner. `learned_preferences` — samme
    skrivevej, samme merge-logik — er fyldt i 728. Skrivningen virker altsaa;
    de to felter bliver bare aldrig foreslaaet, fordi prompten saetter en
    taerskel i prosa («tilfoej kun hvis gentaget», «kun ved tydelig evidens»)
    som modellen aldrig finder naaet.

    «No curriculum generated yet» sagde intet om det. Nu staar det der.
    """
    if curriculum:
        navne = ", ".join(_klip_ord_graense(c["focus"], 40) for c in curriculum[:3])
        note = (
            f" ({umalte} svage domaener er aldrig maalt og indgaar ikke)"
            if umalte
            else ""
        )
        return f"{len(curriculum)} learning focuses: {navne}{note}"
    if kilde_fejl:
        return f"Ingen plan — kilderne fejlede: {', '.join(sorted(set(kilde_fejl)))}"
    return ("Ingen plan — ingen svage domaener, ingen gentagne fejl og ingen "
            "afsluttede eksperimenter at bygge paa")


def _klip_ord_graense(tekst: object, loft: int = 180, marker: str = "") -> str:
    """Klip ved ORD-grænse, ikke midt i ordet.

    Målt 20/11-2026: `mistake[:60]` klippede læringsmål midt i et ord
    («ud fra proce») — målet mistede netop de ord der bar meningen, og
    task'en kunne ikke arbejdes med konkret. Alle 5 seneste
    curriculum-focus-task'er i runtime_tasks var klippet ved oprettelse.

    `marker` tilføjes KUN når der faktisk klippes (målt 1/12-2026): et klip
    uden markering ser komplet ud, og den der læser det kan ikke se at
    pointen ligger i det der mangler. Samme fejlklasse som det klippede
    preview der blev læst som «den ægte slutning» (5e5f1dc78). Standard er
    tom, så visnings-kald er byte-identiske med før.
    """
    s = str(tekst or "").strip()
    if len(s) <= loft:
        return s
    afkortet = s[:loft]
    if " " in afkortet:
        afkortet = afkortet.rsplit(" ", 1)[0]
    return afkortet + marker


def observe_recent_visible_runs_for_self_experiments(
    *,
    limit: int = 6,
) -> dict[str, object]:
    """Auto-observe recent visible runs for active self-experiments."""
    ensure_default_experiments()

    try:
        from core.runtime.db import recent_visible_runs
    except Exception:  # import kan fejle naar DB-laget ikke er indlaest; saa er fladen utilgaengelig
        return {
            "observed": 0,
            "running": 0,
            "skipped": 0,
            "items": [],
            "summary": "Visible-run observation surface unavailable.",
        }

    experiments = [
        item for item in list_cognitive_experiments(limit=20) if item.get("status") == "running"
    ]
    runs = list(reversed(recent_visible_runs(limit=max(limit, 1))))
    observations: list[dict[str, object]] = []
    skipped = 0

    for experiment in experiments:
        result_payload = _parse_result_payload(experiment.get("result"))
        observed_run_ids = {
            str(item).strip()
            for item in result_payload.get("observed_run_ids") or []
            if str(item).strip()
        }
        for run in runs:
            run_id = str(run.get("run_id") or "").strip()
            if not run_id or run_id in observed_run_ids:
                skipped += 1
                continue
            cohort = _cohort_for_visible_run(experiment=experiment, run=run)
            if not cohort:
                skipped += 1
                continue
            success = _success_for_visible_run(experiment=experiment, run=run)
            if success is None:
                # Metrikken kan ikke afgoeres fra en run-raekke alene. Vi
                # springer over i stedet for at bogfoere et gaet som data.
                skipped += 1
                continue
            observation = record_experiment_observation(
                experiment_id=str(experiment.get("experiment_id") or ""),
                cohort=cohort,
                success=success,
                observed_run_id=run_id,
                observation_note=_build_visible_run_observation_note(
                    experiment=experiment,
                    run=run,
                    cohort=cohort,
                    success=success,
                ),
            )
            if observation and not observation.get("duplicate"):
                observations.append(
                    {
                        "experiment_id": str(experiment.get("experiment_id") or ""),
                        "run_id": run_id,
                        "cohort": cohort,
                        "success": success,
                    }
                )
                observed_run_ids.add(run_id)

    return {
        "observed": len(observations),
        "running": len(experiments),
        "skipped": skipped,
        "items": observations[:12],
        "summary": (
            f"Observed {len(observations)} visible-run outcome(s) across {len(experiments)} active experiment(s)."
            if experiments
            else "No running self-experiments available for auto-observation."
        ),
    }


def materialize_learning_curriculum_tasks(
    *,
    limit: int = 3,
    origin: str = "heartbeat:curriculum",
    owner: str = "heartbeat-runtime",
    run_id: str = "",
    now: datetime | None = None,
) -> dict[str, object]:
    """Turn top curriculum focuses into bounded runtime tasks."""
    from core.services import runtime_flows, runtime_tasks

    nu = now or datetime.now(UTC)
    if nu.tzinfo is None:
        nu = nu.replace(tzinfo=UTC)
    # En gennemført task er stadig materialiseret arbejde. Da scannet kun tog
    # queued/running, frigav `succeeded` straks nøglen, og næste times kadence
    # oprettede samme goal igen. Hent alle livscyklustilstande for denne kind;
    # friskhedsfilteret nedenfor afgrænser historikken til 24 timer. 5.000 er
    # langt over vinduets normale maksimum (3/time = 72), men holder DB-API'ens
    # eksplicitte sikkerhedsloft.
    existing_tasks = runtime_tasks.list_tasks(kind="curriculum-focus", limit=5_000)
    existing_keys = {
        _curriculum_focus_key(str(task.get("goal") or ""))
        for task in existing_tasks
        if _task_er_frisk_nok(task, nu)
    }

    # Nøglerne sendes ind i generatoren, så udvælgelsen af fejlposter kan
    # springe de allerede dækkede over og falde nedad i listen. Uden dette
    # valgte generatoren de samme to nyeste poster hver gang, dedupen
    # frasorterede dem bagefter, og post 3 og nedefter blev aldrig nået
    # (målt 2/12-2026: chart-gren-posten på indeks [16] med 0 tasks).
    curriculum = generate_learning_curriculum(daekkede_noegler=existing_keys)
    # `candidates` er den fulde pulje; `curriculum` er visningens 6.
    items = list(
        curriculum.get("candidates") or curriculum.get("curriculum") or []
    )
    if not items:
        return {
            "created": 0,
            "skipped": 0,
            "task_ids": [],
            "flow_ids": [],
            "items": [],
            "summary": "No curriculum focuses were ready for task materialization.",
        }

    from core.services import runtime_flows, runtime_tasks

    nu = now or datetime.now(UTC)
    if nu.tzinfo is None:
        nu = nu.replace(tzinfo=UTC)
    # En gennemført task er stadig materialiseret arbejde. Da scannet kun tog
    # queued/running, frigav `succeeded` straks nøglen, og næste times kadence
    # oprettede samme goal igen. Hent alle livscyklustilstande for denne kind;
    # friskhedsfilteret nedenfor afgrænser historikken til 24 timer. 5.000 er
    # langt over vinduets normale maksimum (3/time = 72), men holder DB-API'ens
    # eksplicitte sikkerhedsloft.
    existing_tasks = runtime_tasks.list_tasks(kind="curriculum-focus", limit=5_000)
    existing_keys = {
        _curriculum_focus_key(str(task.get("goal") or ""))
        for task in existing_tasks
        if _task_er_frisk_nok(task, nu)
    }

    created_items: list[dict[str, object]] = []
    created_task_ids: list[str] = []
    created_flow_ids: list[str] = []
    skipped = 0

    # Frasorteringen laa EFTER klippet. `items[:limit]` tog de tre foerste —
    # og fordi planen sorterer svage domaener stigende, er de tre altid de
    # samme. Er de i forvejen i koen, blev de frasorteret, `created` var 0, og
    # svaret var «Curriculum is current» — mens kandidat 4 og nedefter
    # (gentagne fejl, afsluttede eksperimenter) aldrig blev naaet.
    # Maalt 20/11-2026: 175 domaener under 0,5, og 5 curriculum-focus-tasker
    # stod fast i `queued` — planen var et fast punkt.
    # Nu frasorteres FOERST; limit klipper i det der faktisk er tilbage.
    ready: list[tuple[dict[str, object], str]] = []
    for item in items:
        task_goal = _klip_ord_graense(
            str(item.get("suggestion") or item.get("focus") or "").strip(),
            600,
            marker=" … [afkortet]",
        )
        focus_key = _curriculum_focus_key(task_goal)
        # «ukendt-fejl» er en ikke-maalbar skraldespand (flere forskellige fejl
        # under samme nøgle) — en task paa den lofter/saenker ingenting
        # meningsfuldt i confidence_by_domain og optog de to oeverste pladser.
        if (
            not focus_key
            or _item_domaene(item) == UKENDT_FEJL_DOMAENE
            or focus_key in existing_keys
        ):
            skipped += 1
            continue
        existing_keys.add(focus_key)
        ready.append((item, task_goal))

    for item, task_goal in ready[: max(limit, 1)]:
        focus = str(item.get("focus") or "").strip()
        priority = _curriculum_priority(float(item.get("priority") or 0.0))
        task = runtime_tasks.create_task(
            kind="curriculum-focus",
            # 240 klippede IGEN efter leddet ovenfor (posterne er op til 283
            # tegn), så målet blev halvt to steder i træk. Nu bærer `goal` hele
            # teksten, og et eventuelt klip ER markeret — et klippet mål der ser
            # komplet ud er samme fejlklasse som det klippede preview.
            goal=task_goal,
            origin=origin,
            # scope er DOMÆNENØGLEN som koblingen løfter/sænker i
            # confidence_by_domain — aldrig den rå fejlbeskrivelse.
            scope=_item_domaene(item),
            priority=priority,
            # `run_id` blev til `origin_ref` i 4b53916a3 (13/9); denne kalder
            # fulgte ikke med, og TypeError'en blev slugt af hjerteslagets
            # `except: pass` — ingen laeringsplan blev til opgaver i to doegn.
            origin_ref=run_id,
            owner=owner,
        )
        flow = runtime_flows.create_flow(
            task_id=str(task.get("task_id") or ""),
            current_step="review-curriculum-focus",
            step_state="queued",
            plan=[
                {"step": "review-curriculum-focus", "status": "queued"},
                {"step": "choose-bounded-practice", "status": "pending"},
                {"step": "capture-learning-outcome", "status": "pending"},
            ],
            next_action="Inspect the curriculum focus and choose the next bounded learning step.",
        )
        created_items.append(
            {
                "focus": focus,
                "task_id": str(task.get("task_id") or ""),
                "flow_id": str(flow.get("flow_id") or ""),
                "priority": priority,
            }
        )
        created_task_ids.append(str(task.get("task_id") or ""))
        created_flow_ids.append(str(flow.get("flow_id") or ""))

    return {
        "created": len(created_items),
        "skipped": skipped,
        "task_ids": created_task_ids,
        "flow_ids": created_flow_ids,
        "items": created_items,
        "curriculum": items[: max(limit, 1)],
        "summary": (
            f"Materialized {len(created_items)} curriculum task(s) from {len(items)} focus area(s)."
            if created_items
            else "Curriculum is current; no new bounded learning tasks were needed."
        ),
    }


def build_self_experiments_surface() -> dict[str, object]:
    ensure_default_experiments()
    experiments = list_cognitive_experiments(limit=10)
    running = [e for e in experiments if e.get("status") == "running"]
    concluded = [e for e in experiments if e.get("status") == "concluded"]
    return {
        "active": bool(experiments),
        "experiments": experiments,
        "running_count": len(running),
        "concluded_count": len(concluded),
        "summary": (
            f"{len(running)} running, {len(concluded)} concluded"
            if experiments else "No experiments yet"
        ),
    }


def _parse_result_payload(raw: object) -> dict[str, object]:
    try:
        payload = json.loads(str(raw or "{}"))
    except Exception:  # ugyldig JSON betyder "ingen payload", ikke en fejl der skal op
        return {}
    return payload if isinstance(payload, dict) else {}


def _cohort_for_visible_run(*, experiment: dict[str, object], run: dict[str, object]) -> str:
    metric = str(experiment.get("metric") or "").strip().lower()
    preview = str(run.get("text_preview") or "").strip()
    preview_words = len([part for part in preview.split() if part.strip()])
    if metric == "correction_rate":
        return "treatment" if preview_words and preview_words <= 40 else "control"
    if metric == "success_rate":
        lowered = preview.lower()
        asks_clarifying = "?" in preview or any(
            token in lowered for token in ("kan du", "vil du", "hvilken", "which", "could you")
        )
        return "treatment" if asks_clarifying else "control"
    return ""


def _success_for_visible_run(
    *, experiment: dict[str, object], run: dict[str, object]
) -> bool | None:
    """Om runnet lykkedes. `None` = vi kan ikke afgoere det, og maa ikke gaette.

    `correction_rate` var en TAUTOLOGI (maalt 20/11-2026): kohorten blev sat
    til «treatment» naar `preview_words <= 40`, og succesen blev afgjort af
    PRAECIS samme betingelse. Control kunne derfor aldrig lykkes, og forsøget
    «konkluderede» 0 % mod 100 % — det var grupperingsreglen der citerede sig
    selv, ikke en maaling.

    Hypotesen er «korte svar giver faerre korrektioner». Succes skal derfor
    maales som FRAVAER af en korrektion bagefter, og en `visible_runs`-raekke
    baerer ikke det signal. Vi returnerer `None` og springer observationen
    over, i stedet for at opfinde et udfald.
    """
    metric = str(experiment.get("metric") or "").strip().lower()
    status = str(run.get("status") or "").strip().lower()
    if metric == "correction_rate":
        return None
    return status in {"completed", "success"}


def _build_visible_run_observation_note(
    *,
    experiment: dict[str, object],
    run: dict[str, object],
    cohort: str,
    success: bool,
) -> str:
    metric = str(experiment.get("metric") or "").strip().lower() or "success_rate"
    status = str(run.get("status") or "unknown").strip().lower() or "unknown"
    capability = str(run.get("capability_id") or "chat")[:40]
    return (
        f"Auto-observed visible run {str(run.get('run_id') or '')[:24]} "
        f"for metric={metric}, cohort={cohort}, success={str(success).lower()}, "
        f"status={status}, capability={capability}."
    )


#: Domænenøgle for afsluttede eksperimenter (hypotesen er ikke en fejl).
EKSPERIMENT_DOMAENE = "eksperiment-konklusion"
#: Eksplicit nøgle for en fejlformulering ingen kategori kender. Må ALDRIG
#: erstattes af tom streng eller den rå tekst — så kan den ikke måles.
UKENDT_FEJL_DOMAENE = "ukendt-fejl"

# (kategori-nøgle, mønstre på normaliseret tekst: lowercase, æøå→ae/oe/aa).
_FEJL_KATEGORIER: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "afbryder-midt-i-saetning",
        (
            r"afbr(oe|o)d.*(svar|saetning)",
            r"(holder|stopper|slutter) (op )?midt i (en |et |sit )?(saetning|svar)",
            r"midt i (en |et |sin |sit )?saetning",
        ),
    ),
    (
        "konkluderer-uden-bevis",
        (
            r"konkluderer.*(ud fra|uden|bare|blot)",
            r"k(oe)rer som det skal",
            r"paastaar.*uden (at )?(verific|tjek|bevis)",
            # Dommerens faktiske form (målt i levende DB 30/11-2026):
            # «Sluttede med at konkludere at … uden først at have verificeret»,
            # «… bygge en konklusion/forklaring på …».
            r"konkluder(e|er)\b.*\buden (foerst )?at have (verificeret|maalt|tjekket)",
            r"bygge (en |sin )?(konklusion|forklaring)\b",
        ),
    ),
    (
        # «Sluttede med at <handling>, i stedet for at have lagt <måling> frem»
        # — svaret endte i en henvisning/plan frem for evidens. Kræver BÅDE
        # åbningen og kontrasten, så en vilkårlig sætning ikke rammer.
        "slutter-uden-evidens",
        (
            r"^slutt?ede med at .*\bi stedet for (selv |foerst )*at ",
        ),
    ),
)


def _normaliser_fejltekst(tekst: str) -> str:
    t = " ".join(str(tekst or "").lower().split())
    for fra, til in (("æ", "ae"), ("ø", "oe"), ("å", "aa")):
        t = t.replace(fra, til)
    return t


def normaliser_fejl_til_domaene(tekst: str) -> str:
    """Map en rå fejlformulering til en stabil kategori-nøgle.

    Samme fejltype → samme nøgle, så gentagne forekomster rammer samme domæne
    i ``confidence_by_domain``. Ukendt formulering → ``UKENDT_FEJL_DOMAENE``
    (eksplicit, aldrig tom og aldrig den rå tekst).
    """
    t = _normaliser_fejltekst(tekst)
    for noegle, moenstre in _FEJL_KATEGORIER:
        if any(re.search(m, t) for m in moenstre):
            return noegle
    return UKENDT_FEJL_DOMAENE


def _item_domaene(item: dict[str, object]) -> str:
    """Domænenøglen for et curriculum-item. Ingen fallback til rå ``focus``:
    et item uden ``domain`` springes over frem for at lave en ny støjnøgle."""
    return str(item.get("domain") or "").strip()


def _curriculum_focus_key(value: str) -> str:
    normalized = " ".join(value.lower().split())
    if not normalized:
        return ""
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _task_er_frisk_nok(task: dict[str, object], nu: datetime) -> bool:
    """True hvis tasken skal blokere sit domæne i dedupen.

    Skelner mellem ALDER og LIVSCYKLUSTILSTAND (1/12-2026). Dedupen var før
    evig: `existing_keys` talte alle `queued`/`running` uanset alder, så en død
    kø-række låste domænet permanent. Men et rent aldersvindue har den modsatte
    fejl: en `running`-task med gyldig lease er AKTIVT arbejde og skal blokere
    uanset `created_at` — ellers duplikerer en ny materialisering en legitim
    kørsel der blot har taget længere end vinduet. Reglen:

    - `running` med gyldig lease → blokerer altid (aktiv).
    - alt andet (`queued`, eller `running` uden gyldig lease) → aldersvindue.
    """
    if task.get("status") == "running":
        lease = str(task.get("lease_expires_at") or "").strip()
        if lease:
            try:
                lease_ts = datetime.fromisoformat(lease.replace("Z", "+00:00"))
            except ValueError:
                lease_ts = None
            if lease_ts is not None:
                if lease_ts.tzinfo is None:
                    lease_ts = lease_ts.replace(tzinfo=UTC)
                return lease_ts > nu
        # running uden (gyldig) lease er død — reaperen requeuer den.
        return False
    created = str(task.get("created_at") or "").strip()
    if not created:
        return False
    try:
        t = datetime.fromisoformat(created.replace("Z", "+00:00"))
    except ValueError:
        return False
    if t.tzinfo is None:
        t = t.replace(tzinfo=UTC)
    return (nu - t).total_seconds() < CURRICULUM_DEDUP_WINDOW_SECONDS


def _curriculum_priority(priority: float) -> str:
    if priority >= 0.8:
        return "high"
    if priority >= 0.45:
        return "medium"
    return "low"
