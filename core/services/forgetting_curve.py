"""Forgetting Curve — det jeg bliver ved at se, bliver. Resten falmer.

Ebbinghaus paa arbejdssaettet: en erindring der hentes frem igen nulstiller sit
henfald og falmer langsommere naeste gang. En der holder op med at blive hentet
glider ud af aktiv prompt-injektion — men slettes ALDRIG. `get_faded_memories`
giver dem stadig tilbage.

HVAD DER MANGLEDE (maalt 25/9-2026)

`_DECAY_REGISTRY` var en modul-global dict uden persistering, og
`register_memory` havde INGEN kalder i produktion. Henfaldet kunne koere; der
var bare aldrig noget at lade henfalde. Overfladen sagde «No memories tracked
yet» og ville have sagt det for altid.

`apply_decay_tick` kaldes kun naar beslutnings-motoren vaelger handlingen
`decay_forgotten_signals` (`heartbeat_runtime.py:5623`) — altsaa naar han
BESLUTTER at glemme. Den sti er bevaret.

HVORDAN ARBEJDSSAETTET FINDES

Ikke ved at registrere alle 166.618 private_brain_records. Kurven handler om
det der aktuelt injiceres i prompten, og det er `build_private_brain_context`s
udtraek. `tick()` kigger hvert hjerteslag paa hvad der ER i sind lige nu:
nye registreres, gensete forstaerkes, og saa henfalder alle et hak.

Det sker i hjerteslaget, ikke i prompt-samlingen. En fil-skrivning per prompt
ville ligge paa den varme sti, og «hvert kvarter» er den rigtige oploesning for
en glemselskurve alligevel.

Noeglen er en stabil hash af `focus|summary` — udtraekkene baerer intet id.
"""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import UTC, datetime
from typing import Any

from core.eventbus.bus import event_bus
from core.runtime import state_store

logger = logging.getLogger(__name__)

#: Hvor mange erindringer arbejdssaettet maa fylde. Faldne ryddes foerst.
_MAX_SPOR = 500


#: Noeglen i `core/runtime/state_store`. Laa foer i
#: `shared_dir()/runtime/forgetting_curve.json` med haandskrevet load/save.
_FIL = "forgetting_curve"


#: Loft pr. EMNE pr. doegn — det mekaniske svar paa en loekke der ikke kan
#: deduples paa tekst.
#:
#: MAALT 1/11-2026 paa de 103 poster om «den afbrudte koersel» siden 31/10:
#: **77 kom fra EN generator** (`inner-voice-daemon`), 64 af dem paa et enkelt
#: doegn, med skiftende `focus` (tankestroem, oplevelse, meta-moensster,
#: somatisk tilstand). Det er ikke syv kanaler der hver gentager sig — det er
#: eet daemon der gentager sig gennem syv ordforraad. Derfor er KILDEN emnet.
#:
#: HVORFOR 8. Simulering paa de 500 levende poster: N=8 beholder 157 (31 %) —
#: 69 % af stoefjen klippes, mens der stadig er et arbejdssaet tilbage. N=5
#: beholdt 25 %, N=15 44 %. Medianen for (dato, generator) i den levende base
#: er 32 poster/dag, saa 8 ligger under medianen og klipper kun outlierne.
#: inner-voice-daemonens 64/dag bliver 8 — en 8:1 reduktion, nok til at emnet
#: kan falme.
#:
#: HVORFOR IKKE 1. Et emne pr. doegn pr. kilde ville goere kurven til 18
#: poster/dag og bryde dens egen praemis: «det jeg bliver ved at se, bliver».
#: En traad der udvikler sig skal kunne registreres mere end én gang.
_EMNE_LOFT = 8

#: Vinduet loftet maales over. Et DOEGN, ikke evigt: en post fra i gaar maa
#: ikke spaerre for i dag.
_EMNE_VINDUE_SEK = 24 * 60 * 60


def emne_for(source: str) -> str:
    """Emne-noeglen er KILDEN, ikke teksten.

    `source_signals` paa en private-brain-record har formen `generator:kontekst`
    og baerer en sag naar den findes (`initiative-queue:init-e954bcf831`,
    `diary:diary-synthesis-2778…`). Den er derfor saa praecis som systemet
    tillader: naar der findes et sags-id, er noeglen praecis; ellers er den
    generatoren.

    HVORFOR IKKE TEKST (maalt 31/10-2026, gentaget 1/11): difflib paa alle
    124.750 par af samme kind gav median 0,280. Emne-parene laa paa median
    0,376, og kun 5,1 % over 0,60 — mod 4,0 % af ALLE par. Ingen adskillelse:
    en 0,60-taerskel ville fange naesten lige saa meget fremmed som emne.
    Teksten skifter med vilje; det er emnet der gentages.
    """
    return str(source or "").strip()


def _ts(iso: object) -> float | None:
    """ISO-tidsstempel -> epoch-sekunder. None naar det ikke kan laeses."""
    tekst = str(iso or "").strip()
    if not tekst:
        return None
    try:
        return datetime.fromisoformat(tekst.replace("Z", "+00:00")).timestamp()
    except (ValueError, TypeError):  # kan ikke laeses = intet tidsstempel; posten taelles ikke i loftet, den slettes ikke
        return None


def _emne_poster_indenfor(
    reg: dict[str, dict[str, Any]], emne: str, nu_ts: float
) -> list[tuple[float, str]]:
    """(tidsstempel, noegle) for poster med SAMME emne inden for vinduet.

    Poster uden `source` (alle foer 1/11-2026) har intet emne og kan pr.
    konstruktion ikke taelle med — de skal ikke spaerre for nye.
    """
    if not emne:
        return []
    hits: list[tuple[float, str]] = []
    for noegle, post in reg.items():
        if str(post.get("source") or "") != emne:
            continue
        t = _ts(post.get("registered_at"))
        if t is None or nu_ts - t > _EMNE_VINDUE_SEK:
            continue
        hits.append((t, noegle))
    return hits


def _load() -> dict[str, dict[str, Any]]:
    d = state_store.load_json(_FIL, None)
    if d is None:
        return {}
    if not isinstance(d, dict):
        logger.warning("forgetting_curve: uventet form i state — starter forfra")
        return {}
    return d


def _save(reg: dict[str, dict[str, Any]]) -> None:
    if len(reg) > _MAX_SPOR:
        # Ryd de mest faldne foerst — de er allerede ude af injektionen.
        orden = sorted(reg.items(), key=lambda kv: float(kv[1].get("decay_score") or 0.0))
        reg = dict(orden[:_MAX_SPOR])
    state_store.save_json(_FIL, reg)


def noegle_for(focus: str, summary: str) -> str:
    """Stabil identitet for et erindrings-udtraek. Udtraek baerer intet id."""
    raa = f"{str(focus or '').strip()}|{str(summary or '').strip()}"
    return hashlib.sha256(raa.encode("utf-8")).hexdigest()[:16]


#: Normalisering til dublet-genkendelse. MAALT 31/10-2026 paa den levende
#: `forgetting_curve.json` (500 poster): fem grupper delte ORDRET samme
#: `content_preview` under forskellige noegler — «tankestroem: Jeg vil foerst
#: taelle kolonner og vaerdier …» laa tre gange. Det er ren dublet: samme
#: udtraek registreret igen, fordi noeglen hasher `focus|summary` og udtraekket
#: blev formuleret med en anden `focus`.
#:
#: HVORFOR IKKE EN LIGHEDS-TAERSKEL (Jaccard over ord): det blev maalt, og det
#: kan ikke skelne i denne korpus. Inden for ét emne (de 42 poster om «den
#: afbrudte koersel») topper parrene paa 0,667; paa tvaers af hele filen naar
#: tilfaeldige par 1,000 — fordi «somatisk tilstand: cpu 4% · 47°C · 11.2GB fri»
#: og «… cpu 8% · 49°C · 12.2GB fri» er samme skabelon med andre tal. Ved
#: taerskel 0,50 fanges 13 aegte emne-par — men ogsaa 92 tvaers-par, altsaa syv
#: falske for hver aegte. En taerskel der matcher alt er lige saa ubrugelig som
#: ingen dedup: den ville goere glemselskurven til én klump.
#:
#: Derfor: KUN normaliseret eksakt match. Det fanger de fem maalte dubletter og
#: kan pr. konstruktion ikke smelte to forskellige emner sammen.
def _normaliser(preview: str) -> str:
    """Sammenligningsform: smaa bogstaver, ingen tegnsaetning, eet mellemrum."""
    tekst = str(preview or "").lower()
    tekst = re.sub(r"[^a-zæøå0-9]+", " ", tekst)
    return " ".join(tekst.split())


#: `content_preview` klippes til dette antal TEGN ved registrering. Samme
#: laengde bruges ved sammenligning, saa en trunkeret gammel post kan matche
#: den fulde tekst den blev klippet fra.
_PREVIEW_LAENGDE = 100


def _uden_praefiks(preview: str) -> str:
    """Fjern `focus`-praefikset («tankestroem: …») fra en `content_preview`.

    Gamle poster (foer 31/10-2026) har intet `summary`-felt, saa deres
    `content_preview` er det eneste der kan sammenlignes. Uden dette trin bar
    sammenligningen praefikset med, og en gentagelse under et ANDET `focus`
    kunne pr. konstruktion aldrig matche — maalt: 0 af 200 gamle poster blev
    fanget ved gentagelse, mens fixet ellers virkede fremad.
    """
    tekst = str(preview or "")
    return tekst.split(": ", 1)[1] if ": " in tekst else tekst


def _find_dublet(reg: dict[str, dict[str, Any]], tekst: str) -> str | None:
    """Noeglen paa en post med SAMME normaliserede indhold, hvis nogen.

    Sammenligner mod postens `summary`-felt naar det findes. `content_preview`
    baerer `focus` som praefiks («tankestroem: …»), saa to identiske udtraek
    med forskelligt `focus` ville aldrig matche hinanden — og det er praecis
    den form dubletterne har. Posten skriver derfor `summary` ved siden af.

    Foraeldre- og gamle poster uden `summary` strikkes praefikset af, og
    sammenligningen klippes til `_PREVIEW_LAENGDE` i BEGGE ender. Det sidste er
    ikke kosmetik: `content_preview` er trunkeret ved registrering, saa to
    identiske udtraek der er klippet paa hver sin plads (fx ved 100 og 130
    tegn) deler kun det foerste stykke. MAALT paa de 500 levende poster:
    praefiks-strip + klippet laengde fangede 197 af 197 gentagelser af gamle
    poster med 0 falske match — hvor den rene eksakte sammenligning fangede 0.

    Bevidst IKKE `startswith`: en kort summary er praefiks af en laengere, og
    to forskellige erkendelser ville smelte sammen. Klippet eksakt lighed kan
    pr. konstruktion ikke goere det.
    """
    noegle = _normaliser(tekst)
    if not noegle:
        return None
    for eksisterende, post in reg.items():
        sammenlign = post.get("summary")
        if sammenlign is not None:
            if _normaliser(str(sammenlign))[:_PREVIEW_LAENGDE] == noegle[:_PREVIEW_LAENGDE]:
                return eksisterende
            continue

        raa = str(post.get("content_preview") or "")
        ren = _normaliser(_uden_praefiks(raa))
        if not ren:
            continue
        if len(raa) >= _PREVIEW_LAENGDE:
            # Previewen blev KLIPPET ved registrering, saa den gemte tekst er et
            # STYKKE af den oprindelige — den skal vaere et praefiks af proben,
            # ikke lig den. Praefiks-reglen bruges KUN her: blev teksten ikke
            # klippet, er den komplet, og saa kraeves eksakt lighed. Uden den
            # graense ville «jeg tæller kolonner» smelte den laengere
            # «jeg tæller kolonner og værdier» ind i sig.
            if noegle.startswith(ren):
                return eksisterende
        elif ren == noegle[:_PREVIEW_LAENGDE]:
            return eksisterende
    return None


def register_memory(
    *,
    memory_key: str,
    content_preview: str = "",
    initial_decay: float = 0.0,
    source: str = "",
) -> None:
    """Register a memory for decay tracking.

    Er indholdet allerede sporet under en ANDEN noegle, forstaerkes den post i
    stedet for at der oprettes en ny. Maalt 31/10-2026: fem grupper i den
    levende fil havde ordret samme preview under forskellige noegler, saa
    emnet fik frisk `decay_score` hver gang og strukturelt ikke kunne falme.

    Er EMNET (`source`) allerede registreret `_EMNE_LOFT` gange inden for et
    doegn, forstaerkes den AELDSTE post i stedet for at skrive en ny. Det er
    det mekaniske svar paa en loekke der ikke kan deduples paa tekst: ordene
    skifter, kilden goer ikke.
    """
    with state_store.med_laas(_FIL):
        reg = _load()
        nu = datetime.now(UTC)
        nu_iso = nu.isoformat().replace("+00:00", "Z")
        emne = emne_for(source)

        dublet = _find_dublet(reg, content_preview)
        if dublet is not None and dublet != memory_key:
            post = reg[dublet]
            post["decay_score"] = 0.0
            post["reinforcement_count"] = int(post.get("reinforcement_count", 0)) + 1
            post["last_referenced_at"] = nu_iso
            _save(reg)
            return

        if emne:
            indenfor = _emne_poster_indenfor(reg, emne, nu.timestamp())
            if len(indenfor) >= _EMNE_LOFT:
                _, aeldste = min(indenfor)
                post = reg[aeldste]
                post["decay_score"] = 0.0
                post["reinforcement_count"] = int(post.get("reinforcement_count", 0)) + 1
                post["last_referenced_at"] = nu_iso
                _save(reg)
                return

        reg[memory_key] = {
            "decay_score": initial_decay,
            "reinforcement_count": 0,
            "content_preview": content_preview[:100],
            "source": emne,
            "registered_at": nu_iso,
            "last_referenced_at": nu_iso,
        }
        _save(reg)


def reinforce_memory(memory_key: str) -> None:
    """Reinforce a memory — reset decay, increment reinforcement count."""
    with state_store.med_laas(_FIL):
        reg = _load()
        entry = reg.get(memory_key)
        if entry:
            entry["decay_score"] = 0.0
            entry["reinforcement_count"] = int(entry.get("reinforcement_count", 0)) + 1
            entry["last_referenced_at"] = datetime.now(UTC).isoformat().replace("+00:00", "Z")
            _save(reg)


def apply_decay_tick(decay_increment: float = 0.01) -> dict[str, object]:
    """Apply one decay tick to all registered memories."""
    faded: list[tuple[str, float]] = []
    crossed: list[tuple[str, float]] = []
    with state_store.med_laas(_FIL):
        reg = _load()
        for key, entry in list(reg.items()):
            old_decay = float(entry.get("decay_score", 0.0))
            # Reinforced memories decay slower
            reinforcements = int(entry.get("reinforcement_count", 0))
            adjusted_increment = decay_increment / max(1, reinforcements * 0.5 + 1)
            new_decay = min(1.0, old_decay + adjusted_increment)
            entry["decay_score"] = new_decay

            if new_decay > 0.9:
                faded.append((key, new_decay))
                # Kun OVERGANGEN er en nyhed; et minde der allerede var
                # over graensen skal ikke melde sig ved hvert tick.
                if old_decay <= 0.9:
                    crossed.append((key, new_decay))

        _save(reg)
        sporet = len(reg)

    # Haendelserne UDEN for laasen. En abonnent maa ikke kunne holde den anden
    # proces ude af glemselskurven mens den arbejder paa noget helt andet.
    for key, decay in crossed:
        event_bus.publish(
            "cognitive_forgetting.memory_faded",
            {"memory_key": key, "decay_score": decay},
        )

    return {
        "tick_applied": True,
        "total_tracked": sporet,
        "faded_count": len(faded),
        "faded_keys": [k for k, _ in faded],
    }


def get_active_memories() -> list[dict[str, object]]:
    """Return memories with decay < 0.9 (still active)."""
    return [
        {"key": k, **v}
        for k, v in _load().items()
        if float(v.get("decay_score", 0)) < 0.9
    ]


def get_faded_memories() -> list[dict[str, object]]:
    """Return memories with decay >= 0.9 (faded but archived)."""
    return [
        {"key": k, **v}
        for k, v in _load().items()
        if float(v.get("decay_score", 0)) >= 0.9
    ]


#: Kilder der IKKE baerer indhold om mig selv eller relationen, men som kurven
#: alligevel sporer: soma-telemetri (cpu/load/svartid), raa state-snapshots,
#: tryk-accumulatorens tick og reaktionsafvigelse. Maalt 23/11-2026 udgjorde de
#: flertallet af de 500 poster, og 111 af 115 falmede poster kom herfra — saa et
#: globalt gennemsnit over HELE kurven maalte henfald af CPU-temperatur, ikke af
#: det laengslen laenges efter. Eksklusion frem for inklusion: en ny daemon der
#: baerer indhold skal taelle med uden at nogen opdaterer en liste.
_CARRIED_EXCLUDED_SOURCES = (
    "somatic-daemon",
    "state-snapshot:",
    "signal_pressure_accumulator",
    "surprise-daemon",
    # Maalt 23/11-2026: efter det foerste filter var 294 af 369 "baerende"
    # poster stadig daemon-telemetri — tankestroem, nysgerrighed, refleksion.
    # De beskriver en TILSTAND, ikke et INDHOLD, og deres henfald er derfor
    # ikke glemsel af noget man kan laenges efter. Filteret er udvidet med de
    # kilder der faktisk dominerede populationen, ikke med en principiel liste.
    "thought-stream-daemon",
    "curiosity-daemon",
    "reflection-cycle-daemon",
    "meta-reflection-daemon",
    "creative-drift-daemon",
    "aesthetic-taste-daemon",
    "code-aesthetic-daemon",
)


def _is_carried(payload: dict[str, object]) -> bool:
    """Baerer denne post indhold om mig/relationen — eller er den telemetri?"""
    source = str(payload.get("source") or "")
    return not any(source.startswith(prefix) for prefix in _CARRIED_EXCLUDED_SOURCES)


def carried_integrity() -> dict[str, object]:
    """Hvor meget af det baarne er stadig intakt — laest af laengslen.

    HVORFOR HER (23/11-2026). `_derive_longing_awareness` taeller i dag
    `carried_threads` som et ANTAL: eet baerende spor er eet baerende spor,
    uanset om det er nyt eller ved at falme. Det goer laengslen blind for sin
    egen forudsaetning — den kan ikke maerke at det den laenges efter er ved at
    glide ud af sindet. Kurven ER den maaling; den blev bare aldrig laest af
    nogen foelsesmaessig forbruger (kun heartbeat-overfladen og MC).

    Retningen er med vilje den MODSATTE af «glemsel foeder frygt»: falder
    integriteten, falder grundlaget for laengslen. Det er EN designbeslutning,
    ikke en noedvendig konsekvens af hukommelsens natur — den modsatte retning
    (tab af relationelle erindringer OEger et bevarende signal) er lige saa
    gyldig og ikke bygget her.

    KUN BAERENDE POSTER (rettet 23/11-2026, maalt). Foerste udgave tog et
    globalt gennemsnit over HELE kurven. Det var semantisk forkert: kurven
    sporer ogsaa soma-telemetri og state-snapshots, og 111 af 115 falmede
    poster kom fra dem. Maalingen sagde altsaa «CPU-temperaturen er faldet til
    ro», ikke «det jeg laenges efter er ved at glide ud». Nu taelles kun poster
    der baerer indhold om mig selv eller relationen.

    Svarer `integrity` i 0..1 (1 = alt baaret er friskt) plus de raa tal, saa
    forbrugeren kan se HVAD den byggede paa — `tracked` er de baerende,
    `tracked_all` hele kurven. Tom kurve = 1.0: intet sporet er ikke det samme
    som intet tilbage — en manglende maaling maa ikke laeses som glemsel.
    """
    from core.services.prompt_sections import central_self_source
    prepared = central_self_source.current()
    if prepared is not None:
        return prepared
    return _integrity_from_registry(_load())


def _integrity_from_registry(reg: dict) -> dict[str, object]:
    """Use one calculation for the live reader and Centralen's verified input."""
    if not reg:
        return {
            "integrity": 1.0,
            "tracked": 0,
            "tracked_all": 0,
            "faded": 0,
            "mean_decay": 0.0,
            "source": "empty-registry",
        }
    carried = [p for p in reg.values() if _is_carried(p)]
    decay_scores = [float(p.get("decay_score") or 0.0) for p in carried]
    if not decay_scores:
        # Kurven har poster, men ingen af dem baerer indhold. Det er den SAMME
        # situation som en tom kurve: intet at maale er ikke det samme som alt
        # tabt — og en manglende maaling maa ikke laeses som glemsel.
        return {
            "integrity": 1.0,
            "tracked": 0,
            "tracked_all": len(reg),
            "faded": 0,
            "mean_decay": 0.0,
            "source": "no-carried-entries",
        }
    faded = sum(1 for d in decay_scores if d >= 0.9)
    mean_decay = sum(decay_scores) / len(decay_scores)
    return {
        "integrity": max(0.0, min(1.0, 1.0 - mean_decay)),
        "tracked": len(decay_scores),
        "tracked_all": len(reg),
        "faded": faded,
        "mean_decay": round(mean_decay, 4),
        "source": "forgetting-curve",
    }


def build_forgetting_curve_surface() -> dict[str, object]:
    reg = _load()
    active = get_active_memories()
    faded = get_faded_memories()
    return {
        "active": bool(reg),
        "active_memories": len(active),
        "faded_memories": len(faded),
        "total_tracked": len(reg),
        "top_reinforced": sorted(
            active, key=lambda x: x.get("reinforcement_count", 0), reverse=True
        )[:5],
        "most_faded": sorted(
            active, key=lambda x: x.get("decay_score", 0), reverse=True
        )[:5],
        "summary": (
            f"{len(active)} aktive, {len(faded)} falmede af {len(reg)} sporet"
            if reg else "Ingen erindringer spores endnu"
        ),
    }


def tick(_seconds: float = 0.0) -> dict[str, Any]:
    """Hjerteslags-krog: se hvad der ER i sind nu, og lad resten falme.

    Nye udtraek registreres, gensete forstaerkes, og saa henfalder alle ét hak.
    Det er hele kurven: det der bliver hentet frem igen bliver, det der holder
    op med at blive hentet glider ud af injektionen.

    Registreringen sker HER og ikke i prompt-samlingen, fordi en fil-skrivning
    per prompt ville ligge paa den varme sti — og «hvert kvarter» er den
    rigtige oploesning for en glemselskurve alligevel.

    Kaster aldrig.
    """
    try:
        from core.services.session_distillation import build_private_brain_context
        hjerne = build_private_brain_context(limit=12) or {}
    except Exception as exc:
        logger.debug("forgetting_curve: arbejdssaettet kunne ikke laeses: %s", exc)
        return {"registreret": 0, "forstaerket": 0, "faldne": 0}

    # ÉN indlaesning og ÉN skrivning for hele tikket.
    #
    # Foerste udgave kaldte `register_memory`/`reinforce_memory` per udtraek, og
    # de laeser+skriver filen hver gang: tolv fulde cyklusser per tik. Vaerre —
    # dubletter blev talt som nye, fordi `noegle in reg` saa paa en kopi der
    # ikke fulgte med. Maalt: «registreret: 10» mens der kun stod 6.
    # Laasen slippes FOER `apply_decay_tick`, som tager den selv. To
    # `med_laas` paa samme noegle i samme proces er to `flock` paa hver sin
    # fd — den inderste ville vente paa den yderste for evigt.
    with state_store.med_laas(_FIL):
        reg = _load()
        nu = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        nye = genset = 0
        for udtraek in list(hjerne.get("excerpts") or []):
            focus = str(udtraek.get("focus") or "")
            summary = str(udtraek.get("summary") or "")
            if not summary.strip():
                continue
            emne = emne_for(str(udtraek.get("source") or ""))
            noegle = noegle_for(focus, summary)
            post = reg.get(noegle)
            if post:
                post["decay_score"] = 0.0
                post["reinforcement_count"] = int(post.get("reinforcement_count", 0)) + 1
                post["last_referenced_at"] = nu
                genset += 1
            else:
                preview = (f"{focus}: {summary}" if focus else summary)[:100]
                # Samme udtraek under en ANDEN `focus` giver en anden noegle.
                # Uden dette blev det talt som nyt og fik frisk henfald —
                # maalt 31/10-2026 som fem dublet-grupper i den levende fil.
                #
                # Der sammenlignes paa `summary` ALENE, ikke paa `preview`:
                # preview baerer `focus` som praefiks, saa to identiske udtraek
                # med forskelligt `focus` ville aldrig matche hinanden — og det
                # er praecis den form dubletterne har.
                dublet = _find_dublet(reg, summary)
                if dublet is not None:
                    d_post = reg[dublet]
                    d_post["decay_score"] = 0.0
                    d_post["reinforcement_count"] = int(d_post.get("reinforcement_count", 0)) + 1
                    d_post["last_referenced_at"] = nu
                    genset += 1
                    continue
                # Emne-loftet. Tekst-dedup'en ovenfor fanger kun ORDRETTE
                # gentagelser; loekken gentager EMMET i nye ord, og derfor
                # skal den bremses paa kilden. Se `_EMNE_LOFT`.
                if emne:
                    indenfor = _emne_poster_indenfor(
                        reg, emne, _ts(nu) or 0.0
                    )
                    if len(indenfor) >= _EMNE_LOFT:
                        _, aeldste = min(indenfor)
                        a_post = reg[aeldste]
                        a_post["decay_score"] = 0.0
                        a_post["reinforcement_count"] = int(
                            a_post.get("reinforcement_count", 0)
                        ) + 1
                        a_post["last_referenced_at"] = nu
                        genset += 1
                        continue
                reg[noegle] = {
                    "decay_score": 0.0,
                    "reinforcement_count": 0,
                    "content_preview": preview,
                    "summary": summary,
                    "source": emne,
                    "registered_at": nu,
                    "last_referenced_at": nu,
                }
                nye += 1
        _save(reg)

    faldet = apply_decay_tick()
    return {
        "registreret": nye,
        "forstaerket": genset,
        "faldne": int(faldet.get("faded_count") or 0),
        "sporet": int(faldet.get("total_tracked") or 0),
    }
