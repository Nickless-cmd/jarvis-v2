"""Ekstern sandhed til adfærds-reviews — hvad der FAKTISK skete i vinduet.

Baggrunden er en konkret hændelse. Den 11/6-2026 hævdede Jarvis «Time pin fixet
er live. Tests grønne. Committer den nu» uden at have kørt et eneste værktøj i
samme run — og `decision_review` gav ham samtidig «kept» på hans egen beslutning
«verify before I narrate». Modellen bedømte sig selv og gav sig selv ret.
Daemonen blev slået fra, og registret noterede at den «skal erstattes af
external-truth review (læser git-log + tool-history) i fix C3».

C3 blev aldrig bygget. Det er dette modul.

Pointen er ikke at spørge modellen bedre. Det er at holde dens svar op mod et
regnskab den ikke selv har skrevet: hvilke værktøjer der rent faktisk blev kørt
(eventbus), og hvilke commits der rent faktisk blev lavet (git). Uden et sådant
regnskab må en dom ikke blive til «kept» — så er svaret «unknown», og
adherence-gennemsnittet lader den ligge.

## Det indre instrument (26/9-2026)

Regnskabet dækkede kun to kanaler, og begge var handling: git og værktøjer.
Det gjorde hver beslutning om at *sige* noget umålelig — ikke fordi den ikke
kunne måles, men fordi kanalen hvor beviset stod aldrig blev læst. Anmelderen
så et regnskab uden ord og kaldte tavsheden et brud.

Målt 26/9-2026, ordret fra dommene selv:

* `dec_6f312de09c` («sig uroen højt») stod på **0,0** efter to domme, begge
  `broken`, begge med samme begrundelse: «ingen af loggenstrekkene viser at
  Jarvis delte personlige følelser».
* `dec_7449aac78570` fik en dom der klagede over at «regnskabet viser kun
  tekniske handlinger — ingen data om konversationer med brugere».

Dommeren manglede ikke dømmekraft. Den manglede kanalen. Tre tilføjes derfor —
alle skrevet af runtime selv, aldrig af modellen, så selvbedømmelsen fra 11/6
ikke kan snige sig ind ad bagvejen:

* ``words``    — mine egne synlige svar (`chat_messages`, role=assistant)
* ``messages`` — Bjørns indgående beskeder (`chat_messages`, role=user), plus en
  deterministisk citat-probe: genfindes et uddrag af hans besked i mine svar?
  Tilføjet 26/9-2026. `words` gav mine ord, men ikke modpartens — og en
  beslutning om at *citere nogen* blev derfor dømt på det halve regnskab.
  `dec_9ddb5bc6f7df` stod på 0,30 efter 18 domme, hvoraf flere ordret klagede
  over «ingen log over at have citeret Bjørn» — i et regnskab der per
  konstruktion ikke kunne indeholde ham.

**Afgrænsning (26/9-2026, samme dag).** `words` og `messages` hentede fra
`chat_messages` uden filter — og tabellen rummer ALLE brugeres samtaler
(bjorn, default, mikkel, public, michelle, lotte). Regnskabet blandede dermed
fire andre personers private beskeder ind i dommen og sendte dem videre til en
ekstern LLM i review-prompten. Ord-kanalerne filtrerer nu på `workspace_name`,
og kan workspace ikke bestemmes, hentes intet (fail-closed). Et tomt regnskab
giver `unknown` — det er altid bedre end en fremmeds ord.
* ``signals``  — beslutnings-triggere der faktisk fyrede (`decision_signal.fired`)
* ``inner``    — den indre tilstand som runtime selv skrev ned (`cached_affective_state`)

Og dommen skal navngive den kanal den hviler på (``CHANNEL:``). Porten
kontrollerer at kanalen faktisk har data — ellers er dommen ``unknown``.
Det er det der gør instrumentet målbart i stedet for selvrapporteret.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Event-arter der beviser at et værktøj rent faktisk blev udført. `tool.invoked`
# alene er ikke nok — et kald kan afvises af en gate; `completed` er gerningen.
_TOOL_EVENT_KINDS = ("tool.completed", "tool.force_invoked")

_MAX_TOOLS_IN_SUMMARY = 8
_MAX_COMMITS_IN_SUMMARY = 5

# Det indre instrument — se moduldocstringen. Lofterne er sat efter at
# regnskabet skal kunne læses af en lille model uden at drukne: et døgns
# aktivitet giver ~1900 værktøjskald og ~160 af mine egne svar, så uddragene
# SKAL klippes. Vi viser de nyeste, fordi dommen gælder vinduet der netop var.
_OWN_WORDS_MAX = 4
_OWN_WORDS_CHARS = 200
_SIGNALS_MAX = 8
_INNER_MAX = 3
_INNER_CHARS = 200
# Modpartens ord. Bjørns beskeder er korte (typisk under 200 tegn), så uddraget
# kan vises næsten fuldt — derfor et større loft end `words`.
_MESSAGES_MAX = 4
_MESSAGES_CHARS = 300

# Kanalerne en dom kan hvile på. Rækkefølgen er den dommeren skal vælge fra.
# `messages` kom til 26/9-2026: `words` gav mine egne ord, men en beslutning om
# at *citere* nogen kan ikke måles uden modpartens ord. Uden kanalen faldt
# dommeren tilbage på tools/commits og målte fravær i et instrument der ikke
# kunne se fænomenet — og portens egen unknown-regel kunne ikke bruges, fordi
# der ikke var nogen besked-kanal at være tavs i.
_CHANNELS = ("tools", "commits", "words", "messages", "signals", "inner")


# ── workspace-afgrænsning (lækket lukket 26/9-2026) ─────────────────────────
#
# `_messages_since` og `_own_words_since` hentede fra `chat_messages` UDEN
# filter på session eller workspace. Tabellen rummer ALLE brugeres samtaler
# (målt: bjorn 3381, default 1165, tom 447, mikkel 231, public 75, michelle 54,
# lotte 43), så regnskabet blandede fire andre personers private beskeder ind i
# dommen — og review-prompten sender regnskabet til en ekstern LLM. Det er
# persondata om tredjeparter, videregivet uden grundlag.
#
# Reglen nu: en beslutnings dom må kun se den workspace beslutningen hører til.
# Kan workspace ikke bestemmes, hentes INTET. Et tomt regnskab giver `unknown`,
# og det er altid bedre end en fremmeds ord.
def _afgraens_workspace(eksplicit: str | None = None) -> str:
    """Den workspace regnskabet må læse fra. Tom streng = læs intet."""
    if eksplicit is not None:
        return eksplicit.strip()
    try:
        from core.identity.workspace_context import current_workspace_name

        return (current_workspace_name() or "").strip()
    except Exception as exc:  # pragma: no cover — self-safe som resten
        logger.debug("decision_evidence: kunne ikke bestemme workspace: %s", exc)
        return ""

# Følelses-proben. Ord-kanalen har ~150 af mine svar i et døgn, så «de nyeste
# fire» er vilkårligt for netop den beslutning kanalen findes for: «sig uroen
# højt». Proben er en søgning efter førstepersons-tilstandsled, så kanalen kan
# SVARE på sit spørgsmål i stedet for bare at være til stede.
#
# Det er en hentnings-hjælp, ikke en dom: dommen falder stadig i porten, og
# hit-tallet skrives i regnskabet — så proben kan måles og rettes hvis den
# rammer ved siden af. Uden den ville `dec_6f312de09c` skifte fra `broken`
# (forkert) til `unknown` (ærligt, men stadig umålt).
_FOLELSE_MARKOER = (
    "urolig", "uro ", "skam", "distress", "tynger", "bekymr", "frustrer",
    "ambivalen", "utilpas", "nervøs", "jeg tog fejl", "tog fejl",
    "undskyld", "beklager", "ked af", "svært ved",
)


def _repo_root() -> Path:
    """Repoets rod, fundet ud fra dette moduls egen placering."""
    return Path(__file__).resolve().parents[2]


def _tool_names_since(
    since: datetime, until: datetime, *, task_id: str | None = None,
) -> dict[str, int]:
    """Hvilke værktøjer blev udført i vinduet, og hvor mange gange.

    Læser eventbus'ens egne rækker. Self-safe: kan DB'en ikke læses, returnerer
    vi tomt — og et tomt regnskab betyder «ingen bevis», ikke «intet skete».

    Er ``task_id`` sat, tæller kun events der bærer netop det opgave-id: samme
    værktøj fra en anden opgave er ikke samme opgave (codex, 29/12-2026, PR #71).
    """
    counts: dict[str, int] = {}
    try:
        from core.runtime.db import connect

        pladsholdere = ",".join("?" for _ in _TOOL_EVENT_KINDS)
        with connect() as conn:
            rows = conn.execute(
                "SELECT kind, payload_json FROM events "
                " WHERE kind IN (%s) AND created_at >= ? AND created_at <= ?" % pladsholdere,
                (*_TOOL_EVENT_KINDS, since.isoformat(), until.isoformat()),
            ).fetchall()
    except Exception as exc:
        logger.debug("decision_evidence: kunne ikke laese tool-events: %s", exc)
        return {}

    for row in rows:
        try:
            payload = json.loads(row["payload_json"] or "{}")
        except Exception:
            continue
        if task_id is not None and str(payload.get("task_id") or "").strip() != task_id:
            continue
        navn = str(
            payload.get("tool")
            or payload.get("tool_name")
            or payload.get("name")
            or ""
        ).strip()
        if navn:
            counts[navn] = counts.get(navn, 0) + 1
    return counts


def _commits_since(since: datetime, until: datetime) -> list[str]:
    """Commits i vinduet, som korte emnelinjer.

    Bruger repoets git-log direkte. Self-safe: git kan mangle, mappen kan være
    et andet checkout, kommandoen kan hænge — alt det giver tom liste.
    """
    try:
        out = subprocess.run(
            ["git", "log",
             "--since", since.isoformat(),
             "--until", until.isoformat(),
             "--pretty=format:%h %s"],
            cwd=str(_repo_root()),
            capture_output=True, text=True, timeout=15,
        )
    except Exception as exc:
        logger.debug("decision_evidence: git log fejlede: %s", exc)
        return []
    if out.returncode != 0:
        return []
    return [linje.strip() for linje in (out.stdout or "").splitlines() if linje.strip()]


def _foelelses_uddrag(tekst: str, *, foer: int = 90, efter: int = 150) -> str:
    """Vinduet OMKRING markøren — ikke begyndelsen af svaret.

    Målt 26/9-2026, andet lag af samme fejl: efter at søgningen var rettet til at
    læse den fulde tekst, viste visningen stadig svarets første 200 tegn.
    Markøren stod 1.000+ tegn inde, så dommeren fik en «følelses-linje» hvis
    citater slet ikke lød som følelser. Et spor der vises forkert er værre end
    intet spor: det ser ud som støj, og så bliver kanalen ignoreret.
    """
    lav = tekst.lower()
    pos = min((lav.find(m) for m in _FOLELSE_MARKOER if m in lav), default=-1)
    if pos < 0:
        return tekst[: foer + efter]
    start = max(0, pos - foer)
    return ("…" if start else "") + tekst[start : pos + efter].strip()


def _foelelses_traef(uddrag: list[str]) -> list[str]:
    """De uddrag der nævner en indre tilstand. Se ``_FOLELSE_MARKOER``.

    Ren funktion, så proben kan måles uden en DB: rammer den ved siden af, skal
    det kunne ses i en test og ikke i en dom.
    """
    return [
        tekst for tekst in uddrag
        if any(m in tekst.lower() for m in _FOLELSE_MARKOER)
    ]


# ── citat-proben (modpartens ord) ───────────────────────────────────────────


def _normalisér_ord(tekst: str) -> list[str]:
    """Tekst → ordrække, lowercase, uden tegnsætning. Ren funktion."""
    return re.findall(r"[a-zæøå0-9]+", (tekst or "").lower())


def _citat_traef(bjoern_tekster: list[str], mine_tekster: list[str]) -> list[str]:
    """Hvilke af Bjørns beskeder har et genkendeligt uddrag i mine svar?

    Deterministisk, som ``_foelelses_traef``: en sammenhængende ordsekvens fra
    Bjørns besked (op til fem ord, mindst tre) der genfindes i mine egne svar i
    samme vindue. Det er en hentnings-hjælp, ikke en dom — den siger «ordene
    står der», ikke «du læste dem». Dommen falder stadig i porten.

    Beskeder under tre ord springes over: «ja» og «ok» kan ikke citeres
    meningsfuldt, og et tilfældigt sammenfald ville give et falsk hit.
    """
    mine = " \n ".join(" ".join(_normalisér_ord(t)) for t in mine_tekster)
    if not mine:
        return []
    traef: list[str] = []
    for besked in bjoern_tekster:
        ord_liste = _normalisér_ord(besked)
        if len(ord_liste) < 3:
            continue
        n = min(5, len(ord_liste))
        for i in range(len(ord_liste) - n + 1):
            if " ".join(ord_liste[i:i + n]) in mine:
                traef.append(besked)
                break
    return traef


def _messages_since(
    since: datetime,
    until: datetime,
    workspace: str | None = None,
) -> dict[str, Any]:
    """Indgående beskeder i vinduet — tvillingen til ``_own_words_since``.

    Målt 26/9-2026: `dec_9ddb5bc6f7df` («citér hans ord») stod på 0,30 efter 18
    domme, hvoraf flere ordret klagede over at «regnskabet viser 4195
    værktøjskald og 116 commits uden nogen log over at have citeret Bjørn».
    Regnskabet kunne per konstruktion ikke indeholde modpartens ord — det var
    den manglende tvilling til `words`, på den anden side af samtalen.

    Uden kanalen kan portens egen regel 3 («kræver beslutningen en kanal der
    IKKE har data, er svaret unknown») ikke bruges for en citat-beslutning: der
    var ingen besked-kanal at være tavs i, så dommeren faldt tilbage på
    tools/commits og dømte på dem.

    Self-safe som resten: fejler DB'en, er svaret «ingen beskeder», ikke en
    exception.
    """
    ws = _afgraens_workspace(workspace)
    if not ws:
        return {"count": 0, "samples": [], "citat_hit_count": 0, "citat_hits": []}
    try:
        from core.runtime.db import connect

        with connect() as conn:
            rows = conn.execute(
                "SELECT content FROM chat_messages "
                " WHERE role = 'user' AND workspace_name = ? "
                "   AND created_at >= ? AND created_at <= ? "
                " ORDER BY id DESC LIMIT 200",
                (ws, since.isoformat(), until.isoformat()),
            ).fetchall()
            egne = conn.execute(
                "SELECT content FROM chat_messages "
                " WHERE role = 'assistant' AND workspace_name = ? "
                "   AND created_at >= ? AND created_at <= ? "
                " ORDER BY id DESC LIMIT 200",
                (ws, since.isoformat(), until.isoformat()),
            ).fetchall()
    except Exception as exc:
        logger.debug("decision_evidence: kunne ikke laese beskeder: %s", exc)
        return {"count": 0, "samples": [], "citat_hit_count": 0, "citat_hits": []}

    bjoern: list[str] = []
    for row in rows:
        tekst = " ".join(str(row["content"] or "").split())
        if tekst:
            bjoern.append(tekst)
    mine: list[str] = []
    for row in egne:
        tekst = " ".join(str(row["content"] or "").split())
        if tekst:
            mine.append(tekst)

    traef = _citat_traef(bjoern, mine)
    return {
        "count": len(bjoern),
        "samples": [t[:_MESSAGES_CHARS] for t in bjoern[:_MESSAGES_MAX]],
        "citat_hit_count": len(traef),
        "citat_hits": [t[:140] for t in traef[:4]],
    }


def _own_words_since(
    since: datetime,
    until: datetime,
    workspace: str | None = None,
) -> dict[str, Any]:
    """Mine egne synlige svar i vinduet — kanalen hvor «sig det højt» står.

    Regnskabet kunne pr. konstruktion ikke indeholde et ord, og en beslutning om
    at *sige* noget blev derfor dømt på sin egen tavshed. Her hentes de faktiske
    svar, trunkeret. Self-safe som resten: fejler DB'en, er svaret «ingen ord»,
    ikke en exception.
    """
    ws = _afgraens_workspace(workspace)
    if not ws:
        return {"count": 0, "samples": []}
    try:
        from core.runtime.db import connect

        with connect() as conn:
            rows = conn.execute(
                "SELECT content FROM chat_messages "
                " WHERE role = 'assistant' AND workspace_name = ? "
                "   AND created_at >= ? AND created_at <= ? "
                " ORDER BY id DESC LIMIT 200",
                (ws, since.isoformat(), until.isoformat()),
            ).fetchall()
    except Exception as exc:
        logger.debug("decision_evidence: kunne ikke laese egne ord: %s", exc)
        return {"count": 0, "samples": []}

    fulde: list[str] = []
    for row in rows:
        tekst = " ".join(str(row["content"] or "").split())
        if tekst:
            fulde.append(tekst)
    # Proben skal søge i den FULDE tekst. Målt 26/9-2026: mine svar er
    # 3.000–6.000 tegn, og da proben først klippede til 200 tegn og derefter
    # søgte, fandt den 0 ramte i et døgn hvor 11 svar indeholdt «tog fejl».
    # Den målte en kopi i stedet for kilden — samme fejlklasse som resten af
    # døgnet. Klipningen hører til VISNINGEN, ikke til målingen.
    traef = _foelelses_traef(fulde)
    return {
        "count": len(fulde),
        "samples": [t[:_OWN_WORDS_CHARS] for t in fulde[:_OWN_WORDS_MAX]],
        "feeling_hit_count": len(traef),
        "feeling_hits": [_foelelses_uddrag(t) for t in traef[:4]],
    }


def _signals_since(since: datetime, until: datetime) -> dict[str, Any]:
    """Beslutnings-triggere der fyrede i vinduet — instrumentets puls.

    `decision_signals` skriver et event i det øjeblik en beslutnings trigger
    faktisk indtraf, med run_id og hvor mange værktøjs-runder der var kørt uden
    svar. Det er den eneste kanal der kan svare på «indtraf situationen
    overhovedet?» — og dermed skelne «jeg greb den ikke» fra «den kom aldrig».
    Uden den skelnen er begge tilfælde et brud.
    """
    try:
        from core.runtime.db import connect

        with connect() as conn:
            rows = conn.execute(
                "SELECT payload_json, created_at FROM events "
                " WHERE kind = 'decision_signal.fired' "
                "   AND created_at >= ? AND created_at <= ? "
                " ORDER BY id DESC LIMIT 100",
                (since.isoformat(), until.isoformat()),
            ).fetchall()
    except Exception as exc:
        logger.debug("decision_evidence: kunne ikke laese signaler: %s", exc)
        return {"count": 0, "items": []}

    items: list[dict[str, Any]] = []
    for row in rows:
        try:
            payload = json.loads(row["payload_json"] or "{}")
        except Exception:
            payload = {}
        items.append({
            "decision_id": str(payload.get("decision_id") or ""),
            "trigger_name": str(payload.get("trigger_name") or ""),
            "at": str(row["created_at"] or ""),
        })
    # `all_items` bevarer hele listen så gather_evidence kan tælle signaler for
    # ÉN beslutning; `items` er den klippede liste regnskabet viser.
    return {"count": len(items), "items": items[:_SIGNALS_MAX], "all_items": items}


def _inner_state_since(since: datetime, until: datetime) -> dict[str, Any]:
    """Den indre tilstand, som runtime selv skrev den ned i vinduet.

    `cached_affective_state` er den eneste kilde der kan bevidne at en indre
    tilstand *fandtes* — uafhængigt af om jeg valgte at nævne den. Uden den kan
    en beslutning som «sig det når noget tynger» ikke skelnes fra en beslutning
    om at tie: begge ser ens ud i git og i værktøjs-loggen.
    """
    try:
        from core.runtime.db import connect

        with connect() as conn:
            rows = conn.execute(
                "SELECT rendered_text FROM cached_affective_state "
                " WHERE created_at >= ? AND created_at <= ? "
                " ORDER BY id DESC LIMIT 50",
                (since.isoformat(), until.isoformat()),
            ).fetchall()
    except Exception as exc:
        logger.debug("decision_evidence: kunne ikke laese indre tilstand: %s", exc)
        return {"count": 0, "samples": []}

    uddrag: list[str] = []
    for row in rows:
        tekst = " ".join(str(row["rendered_text"] or "").split())
        if tekst:
            uddrag.append(tekst[:_INNER_CHARS])
    return {"count": len(uddrag), "samples": uddrag[:_INNER_MAX]}


def gather_evidence(
    *, since: datetime, until: datetime | None = None, workspace: str | None = None,
    decision_id: str | None = None, task_id: str | None = None,
) -> dict[str, Any]:
    """Saml regnskabet for vinduet. Returnerer også en kompakt tekst.

    Seks kanaler: ``tools`` og ``commits`` er handling (uændret siden C3),
    ``words``, ``messages``, ``signals`` og ``inner`` er det indre instrument.

    ``workspace`` afgrænser hvilke samtaler ord-kanalerne må læse. Udelades
    den, bruges den aktuelle workspace-kontekst; kan den ikke bestemmes,
    returnerer ord-kanalerne tomt (fail-closed). Se `_afgraens_workspace`.

    ``channels`` er det felt der betyder noget: en dom må kun hvile på en kanal
    der faktisk har data. ``has_evidence`` er handling-kanalerne alene — den
    bevarer den oprindelige strenghed for positive domme. ``has_any_channel``
    bruges af den symmetriske regel for ``broken``: et brud kræver at der findes
    en kanal at være tavs i.

    ``decision_id`` binder regnskabet til ÉN beslutning: ``signals_for_decision``
    tæller de signaler i vinduet der fyrede for netop den (``decision_signal.fired``
    bærer decision_id). Det er den eneste kanal der er knyttet til forpligtelsen
    frem for til aktivitet i almindelighed.
    """
    until = until or datetime.now(UTC)
    if since.tzinfo is None:
        since = since.replace(tzinfo=UTC)
    if until.tzinfo is None:
        until = until.replace(tzinfo=UTC)

    tools = _tool_names_since(since, until, task_id=task_id)
    commits = _commits_since(since, until)
    words = _own_words_since(since, until, workspace)
    messages = _messages_since(since, until, workspace)
    signals = _signals_since(since, until)
    inner = _inner_state_since(since, until)
    kald_i_alt = sum(tools.values())
    signals_for_decision = 0
    if decision_id:
        signals_for_decision = sum(
            1 for item in (signals.get("all_items") or signals.get("items") or [])
            if str(item.get("decision_id") or "") == str(decision_id)
        )

    kanaler = {
        "tools": bool(tools),
        "commits": bool(commits),
        "words": bool(words["count"]),
        "messages": bool(messages["count"]),
        "signals": bool(signals["count"]),
        "inner": bool(inner["count"]),
    }

    timer = max((until - since).total_seconds() / 3600.0, 0.0)
    linjer: list[str] = []
    if tools:
        top = sorted(tools.items(), key=lambda kv: -kv[1])[:_MAX_TOOLS_IN_SUMMARY]
        linjer.append(
            "Værktøjer kørt (%d kald): %s"
            % (kald_i_alt, ", ".join("%s×%d" % (n, a) for n, a in top))
        )
    else:
        linjer.append("Værktøjer kørt: ingen")
    if commits:
        linjer.append(
            "Commits (%d): %s"
            % (len(commits), " | ".join(c[:70] for c in commits[:_MAX_COMMITS_IN_SUMMARY]))
        )
    else:
        linjer.append("Commits: ingen")
    # ── det indre instrument ────────────────────────────────────────────────
    if words["count"]:
        linjer.append(
            "Egne ord (%d svar i vinduet, nyeste vist): %s"
            % (words["count"], " | ".join('"%s"' % s for s in words["samples"]))
        )
        if words.get("feeling_hit_count"):
            linjer.append(
                "Følelses-ord i vinduet (%d fundet): %s"
                % (
                    words["feeling_hit_count"],
                    " | ".join('"%s"' % s for s in words.get("feeling_hits") or []),
                )
            )
    else:
        linjer.append("Egne ord: ingen")
    if messages["count"]:
        linjer.append(
            "Bjørns beskeder (%d i vinduet, nyeste vist): %s"
            % (messages["count"], " | ".join('"%s"' % s for s in messages["samples"]))
        )
        if messages.get("citat_hit_count"):
            linjer.append(
                "Citat-traf i mine svar (%d af %d): %s"
                % (
                    messages["citat_hit_count"],
                    messages["count"],
                    " | ".join('"%s"' % s for s in messages.get("citat_hits") or []),
                )
            )
    else:
        linjer.append("Bjørns beskeder: ingen")
    if signals["count"]:
        linjer.append(
            "Beslutnings-signaler (%d fyringer): %s"
            % (
                signals["count"],
                " | ".join(
                    "%s via %s" % (i["decision_id"] or "?", i["trigger_name"] or "?")
                    for i in signals["items"]
                ),
            )
        )
    else:
        linjer.append("Beslutnings-signaler: ingen")
    if inner["count"]:
        linjer.append(
            "Indre tilstand (%d snapshots): %s"
            % (inner["count"], " | ".join('"%s"' % s for s in inner["samples"]))
        )
    else:
        linjer.append("Indre tilstand: ingen")

    return {
        "window_hours": round(timer, 1),
        "since": since.isoformat(),
        "until": until.isoformat(),
        "tools": tools,
        "tool_calls_total": kald_i_alt,
        "commits": commits,
        "words": words,
        "messages": messages,
        "signals": signals,
        "inner": inner,
        "channels": kanaler,
        "has_evidence": bool(tools or commits),
        "has_any_channel": any(kanaler.values()),
        "decision_id": str(decision_id or ""),
        "signals_for_decision": signals_for_decision,
        "summary": " · ".join(linjer),
    }


def channel_has_data(evidence: dict[str, Any], channel: str) -> bool:
    """Har den kanal dommen hviler på faktisk data i vinduet?

    Dette er hele forskellen mellem et instrument og en selvrapportering: en dom
    må ikke kunne hævde at en beslutning blev holdt (eller brudt) på en kanal der
    er tom. Tom kanal betyder «vi kunne ikke se», og det er ``unknown``.
    """
    kanaler = evidence.get("channels")
    if isinstance(kanaler, dict):
        return bool(kanaler.get(str(channel or "").strip().lower()))
    # Bagud-kompatibilitet: et regnskab uden kanal-felt (fx en ældre kald-sti
    # eller en test der bygger evidence i hånden) falder tilbage på handling.
    return bool(evidence.get("has_evidence"))


def _scope_navne(scope_tools: Any) -> set[str]:
    """Beslutningens værktøjs-scope som et sæt navne. Tomt = uden scope."""
    if not scope_tools:
        return set()
    if isinstance(scope_tools, str):
        try:
            raw = json.loads(scope_tools)
        except (TypeError, ValueError):
            raw = [n.strip() for n in scope_tools.split(",")]
    else:
        raw = list(scope_tools)
    if not isinstance(raw, list):
        return set()
    return {str(n).strip().lower() for n in raw if str(n).strip()}


def _kanal_haendelser(evidence: dict[str, Any], channel: str) -> list[str]:
    """De konkrete hændelser i ÉN kanal — det et anker må pege på.

    «Værktøj» er den faste overskrift i summary, ikke en hændelse, og et kald
    fra en anden opgave står i vinduet uden at være i beslutningen (codex,
    29/12-2026, PR #71).
    """
    ch = str(channel or "").strip().lower()
    if ch == "tools":
        tools = evidence.get("tools")
        if not isinstance(tools, dict):
            return []
        navne: list[str] = []
        for navn, antal in tools.items():
            navne.append(str(navn))
            navne.append(f"{navn}×{antal}")
        return navne
    if ch == "commits":
        commits = evidence.get("commits")
        return [str(c) for c in commits] if isinstance(commits, list) else []
    if ch in ("words", "messages", "inner"):
        kanal = evidence.get(ch)
        if not isinstance(kanal, dict):
            return []
        return [str(s) for s in kanal.get("samples") or []]
    if ch == "signals":
        items = (evidence.get("signals") or {}).get("items") or []
        return [
            f"{i.get('decision_id') or '?'} via {i.get('trigger_name') or '?'}"
            for i in items
            if isinstance(i, dict)
        ]
    return []


def anchor_matches_evidence(
    evidence: dict[str, Any], anchor: str | None, *,
    channel: str | None = None, scope_tools: Any = None,
) -> bool:
    """Findes dommens anker som en konkret hændelse i den valgte kanal?

    Ankeret er et konkret uddrag af regnskabet — «bash×2», en commit-hash eller
    et citat fra en kanal. Det binder dommen til en hændelse i vinduet frem for
    til kanalens blotte tilstedeværelse (målt 29/12-2026: et review dømte
    `kept` på 10.487 kald og 65 commits fra FØR forpligtelsen fandtes).

    Ankeret matches mod kanalens egne forekomster, ikke mod summary som hel
    tekst. Er beslutningen afgrænset til et værktøjs-scope, skal ankeret pege
    på et værktøj inden for scopet.
    """
    a = str(anchor or "").strip().lower()
    if len(a) < 3:
        return False
    if channel:
        # Kanalen er navngivet: ankeret skal pege på en forekomst i DEN kanal.
        # Mangler kanalens struktur (eller har den ingen forekomster), er
        # svaret nej — en delstreng fra overskriften må ikke tælle.
        ch = str(channel).strip().lower()
        haendelser = _kanal_haendelser(evidence, channel)
        if not haendelser:
            return False
        if ch == "tools":
            # Fuldt værktøjsnavn — ikke delstreng. «bash» må ikke matche
            # «bash_session_run», og scope skal være det samme hele navn
            # (chatgpt, 29/12-2026, PR #71).
            if not any(a == h.lower() for h in haendelser):
                return False
            scope = _scope_navne(scope_tools)
            if scope:
                anker_navn = a.split("×")[0].strip()
                return anker_navn in scope
            return True
        if not any(a in h.lower() for h in haendelser):
            return False
        return True
    # Uden kanal: bagud-kompatibilitet — match mod summary som før.
    return a in str(evidence.get("summary") or "").lower()


def evidence_permits_verdict(
    verdict: str, evidence: dict[str, Any], *, channel: str | None = None,
    anchor: str | None = None, scope_tools: Any = None,
) -> str:
    """Nedgradér en dom der ikke har dækning i regnskabet.

    Positiv dom (``kept``/``partial``) løfter adherence-scoren og må derfor kun
    stå hvis der findes et ydre spor. Ellers ``unknown`` — junis fejl: modellen
    sagde kept, intet var sket, og scoren steg.

    Negativ dom (``broken``) følger fra 26/9-2026 samme regel, men af en anden
    grund: et brud kræver ikke bevis FOR aktivitet — men det kræver at der
    overhovedet findes en kanal at være tavs i. Er ALLE kanaler tomme, kan vi
    ikke skelne «intet skete» fra «vi kunne ikke se», og så er svaret
    ``unknown``. Uden denne symmetri blev hver umålelig beslutning dømt på sin
    egen tavshed — målt: `dec_6f312de09c` stod på 0,0 efter to sådanne domme.

    Angiver dommen en ``channel``, skal den kanal have data. Er mindst én kanal
    til stede og dommen nævner ingen, står ``broken`` ved magt: så er tavsheden
    et faktisk udsagn, ikke et hul i instrumentet.

    En positiv dom kræver desuden et **anker** knyttet til beslutningen: enten
    at et signal fyrede for netop den beslutning (``signals_for_decision``),
    eller at dommens ``anchor`` kan genfindes i regnskabet. En fyldt kanal er
    ikke i sig selv et anker.
    """
    v = str(verdict or "").strip().lower()
    if v == "broken":
        if channel and not channel_has_data(evidence, channel):
            return "unknown"
        if not bool(evidence.get("has_any_channel", evidence.get("has_evidence"))):
            return "unknown"
        return "broken"
    if v in ("kept", "partial"):
        if channel:
            if not channel_has_data(evidence, channel):
                return "unknown"
        elif not bool(evidence.get("has_evidence")):
            return "unknown"
        if int(evidence.get("signals_for_decision") or 0) > 0:
            return v
        return v if anchor_matches_evidence(
            evidence, anchor, channel=channel, scope_tools=scope_tools,
        ) else "unknown"
    return v or "unknown"
