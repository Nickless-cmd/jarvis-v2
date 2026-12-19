"""Durable checkpoints for visible agentic loops.

The in-flight tracker records that a run was interrupted. This module
records enough round state to let the next turn continue with concrete
context instead of only a vague "you were interrupted" hint.
"""
from __future__ import annotations

import os
from datetime import UTC, datetime
from typing import Any

from core.runtime.state_store import load_json, save_json

_STATE_KEY = "agentic_run_checkpoints"
_MAX_RECORDS = 80
_MAX_EXCHANGES = 20
_TEXT_LIMIT = 4000
_RESULT_LIMIT = 4000


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _load() -> dict[str, dict[str, Any]]:
    raw = load_json(_STATE_KEY, {})
    if not isinstance(raw, dict):
        return {}
    return {str(k): v for k, v in raw.items() if isinstance(v, dict)}


def _save(records: dict[str, dict[str, Any]]) -> None:
    if len(records) > _MAX_RECORDS:
        ordered = sorted(
            records.items(),
            key=lambda item: str(item[1].get("updated_at") or item[1].get("started_at") or ""),
            reverse=True,
        )
        records = dict(ordered[:_MAX_RECORDS])
    save_json(_STATE_KEY, records)


def _tool_name(tool_call: dict[str, Any]) -> str:
    function = tool_call.get("function") if isinstance(tool_call, dict) else {}
    if isinstance(function, dict):
        return str(function.get("name") or tool_call.get("name") or "tool")
    return str(tool_call.get("name") or "tool")


def _compact_tool_call(tool_call: dict[str, Any]) -> dict[str, Any]:
    function = tool_call.get("function") if isinstance(tool_call, dict) else {}
    args = function.get("arguments") if isinstance(function, dict) else tool_call.get("arguments")
    return {
        "id": str(tool_call.get("id") or "")[:120],
        "name": _tool_name(tool_call)[:120],
        "arguments": args if isinstance(args, dict) else str(args or "")[:1000],
    }


def _compact_result(result: Any) -> dict[str, str]:
    return {
        "tool_call_id": str(getattr(result, "tool_call_id", "") or "")[:120],
        "tool_name": str(getattr(result, "tool_name", "") or "tool")[:120],
        "content": str(getattr(result, "content", "") or "")[:_RESULT_LIMIT],
    }


def compact_exchange(exchange: Any) -> dict[str, Any]:
    tool_calls = list(getattr(exchange, "tool_calls", []) or [])
    results = list(getattr(exchange, "results", []) or [])
    return {
        "text": str(getattr(exchange, "text", "") or "")[:_TEXT_LIMIT],
        "tool_calls": [_compact_tool_call(tc) for tc in tool_calls if isinstance(tc, dict)],
        "results": [_compact_result(result) for result in results],
    }


def _classified_source_pilot_or_unknown() -> bool:
    """Deny checkpoint content on a live pilot or an unreadable flag."""
    import json
    try:
        from core.runtime.db_core import connect
        with connect() as conn:
            row = conn.execute("SELECT value_json FROM runtime_state_kv WHERE key='routine_classified_source_pilot'").fetchone()
        if row is None:
            return False
        value = json.loads(row[0])
        return value if isinstance(value, bool) else True
    except Exception:  # ulaesbart eller ukendt flag → fail closed: behandl som klassificeret
        return True


def _unclassified_checkpoint_restricted() -> bool:
    from core.services.tool_client_projection import _enabled
    return _enabled() or _classified_source_pilot_or_unknown()


def _classified_source_restricted() -> bool:
    """Kilden er klassificeret eller ukendt: modellen maa ikke se raa data.

    Praesentationsflaget (tool_client_projection_pilot) hoerer IKKE her. Det
    styrer hvad klienten ser, og maa ikke fjerne modellens adgang til
    autoriserede vaerktoejsresultater eller dens hukommelse.
    """
    return _classified_source_pilot_or_unknown()


def save_checkpoint(
    *,
    run_id: str,
    session_id: str | None,
    user_message: str,
    provider: str,
    model: str,
    round_index: int,
    phase: str,
    exchanges: list[Any],
    partial_text: str = "",
    exit_reason: str = "",
    evidence: dict[str, Any] | None = None,
) -> None:
    if not run_id:
        return
    records = _load()
    now = _now()
    existing = records.get(str(run_id), {})
    # Source-dependent prose and even later tool arguments may paraphrase
    # revoked data. Until checkpoints have encrypted dependency-aware replay,
    # retain only neutral progress metadata for the lifetime of this run.
    source_dependent = _unclassified_checkpoint_restricted() or bool(existing.get('source_dependent')) or any(
        getattr(result, 'source_ref', None) is not None
        for exchange in exchanges for result in (getattr(exchange, 'results', None) or [])
    )
    if source_dependent:
        exchanges, partial_text, exit_reason, evidence = [], '', '', None
    records[str(run_id)] = {
        "run_id": str(run_id),
        "session_id": str(session_id or ""),
        "user_message": str(user_message or "")[:500],
        "provider": str(provider or ""),
        "model": str(model or ""),
        "round_index": int(round_index),
        "phase": str(phase or "")[:80],
        **({'source_dependent': True} if source_dependent else {}),
        "partial_text": str(partial_text or "")[:_TEXT_LIMIT],
        "exit_reason": str(exit_reason or "")[:200],
        "exchanges": [compact_exchange(ex) for ex in list(exchanges)[-_MAX_EXCHANGES:]],
        # (6/12-2026) ``evidence`` er de MÅLTE fakta om arbejdet — ændrede
        # filer, testresultater, handlinger uden afklaret udfald. Den ligger
        # ved siden af ``partial_text`` og ikke i den, fordi agentens egen
        # fortælling ikke er bevis: et run der påstår at det kørte testene
        # grønne er ikke det samme som et run hvor testene faktisk kørte.
        "evidence": dict(evidence or {}),
        "started_at": str(existing.get("started_at") or now),
        "updated_at": now,
    }
    _save(records)


def latest_for_session(session_id: str | None) -> dict[str, Any] | None:
    # Old file checkpoints have neither audience nor source provenance. Do not
    # feed them back to a source-aware model or expose them through CLI resume.
    if _unclassified_checkpoint_restricted():
        return None
    if not session_id:
        return None
    sid = str(session_id)
    records = [r for r in _load().values() if str(r.get("session_id") or "") == sid]
    if not records:
        return None
    records.sort(key=lambda r: str(r.get("updated_at") or r.get("started_at") or ""), reverse=True)
    return records[0]


def clear_run(run_id: str) -> None:
    if not run_id:
        return
    records = _load()
    if str(run_id) in records:
        records.pop(str(run_id), None)
        _save(records)


# ── CLI-sessionens identitet, gemt MENS runnet kører (6/12-2026) ──────────────
#
# Checkpointet ovenfor beskriver en afsluttet runde. Denne binding beskriver en
# kørsel der stadig ER i gang: hvilken native session CLI'en arbejder i.
#
# Forskellen er ikke kosmetisk. En session-identitet der først gemmes når opgaven
# er slut, findes ikke i det øjeblik processen dør — og det er præcis det øjeblik
# et genoptag har brug for den. Derfor skrives den her, fra streamens callback,
# så snart identiteten er læst af den første linje der bærer den.

_BINDING_KEY = "cli_session_bindings"
_MAX_BINDINGS = 200


def bind_cli_session(
    run_id: str, *, provider: str, session_id: str, root: str = "",
    lease: str = "", lease_started_at: str = "", fencing_token: int | None = None,
    assignment_id: str = "",
) -> bool:
    """Gem CLI'ens native session-identitet for et run der kører lige nu.

    Returnerer ``True`` når bindingen blev skrevet. Et tomt ``run_id`` eller en
    tom ``session_id`` skrives ikke: «ingen identitet» er ikke en binding, og en
    tom række ville se ud som om et run kan genoptages når det ikke kan.

    Samme binding to gange er et no-op, medmindre en nyere fence for samme
    assignment og arbejdsrod overtager den (Claude sender identiteten flere gange).

    ``lease`` er kørslens eget krav på bindingen. To processer kan dele et
    ``run_id`` — en kørsel der blev genstartet, eller en gammel proces der ikke
    nåede at dø — og uden et krav kunne den ældste overskrive den nyeste, så et
    levende run pegede på en død sessions identitet.

    ``fencing_token`` er den AUTORITATIVE dom, når kørslen har et assignment:
    ``db_agent_lease`` hæver tokenet ved hver erhvervelse, så et højere token er
    per definition en nyere kørsel. Er det lavere end det der ejer bindingen,
    afvises skrivningen; er det højere, overtager den — en genstartet kørsel
    skal kunne fortsætte, og det er hele formålet med bindingen. Uden et token
    (legacy-ruter uden assignment) falder afgørelsen tilbage til
    ``lease_started_at``, som er svagere: det er et tidsstempel vi selv satte,
    ikke et system der fører regnskab med rækkefølgen.
    """
    rid = str(run_id or "")
    sid = str(session_id or "").strip()
    if not rid or not sid:
        return False
    raw = load_json(_BINDING_KEY, {})
    bindings = {str(k): v for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}
    eksisterende = bindings.get(rid) or {}
    ejet_af = str(eksisterende.get("lease") or "")
    ejet_token = eksisterende.get("fencing_token")
    if fencing_token is not None and isinstance(ejet_token, int):
        if int(fencing_token) < ejet_token:
            # En nyere kørsel ejer bindingen. Denne skrivning er en efternøler
            # og må ikke flytte runnet tilbage til en ældre session.
            return False
    elif ejet_af and lease and ejet_af != lease:
        ejet_start = str(eksisterende.get("lease_started_at") or "")
        min_start = str(lease_started_at or _now())
        if ejet_start and min_start <= ejet_start:
            return False
    if str(eksisterende.get("session_id") or "") == sid:
        # A resumed native session keeps its ID when a newer assignment lease
        # takes over. Preserve the ordinary idempotent no-op, but transfer the
        # owner when a higher fence belongs to the same assignment and scope.
        same_scope = (
            bool(assignment_id)
            and str(eksisterende.get("assignment_id") or "") == str(assignment_id)
            and str(eksisterende.get("provider") or "") == str(provider or "")
            and str(eksisterende.get("root") or "") == str(root or "")
        )
        newer = (fencing_token is not None and isinstance(ejet_token, int)
                 and int(fencing_token) > ejet_token and bool(lease))
        if not (same_scope and newer):
            return False
    now = _now()
    bindings[rid] = {
        "run_id": rid,
        "provider": str(provider or ""),
        "session_id": sid,
        "root": str(root or ""),
        "assignment_id": str(assignment_id or eksisterende.get("assignment_id") or ""),
        "lease": str(lease or ejet_af or ""),
        "lease_started_at": str(lease_started_at or eksisterende.get("lease_started_at") or now),
        "fencing_token": int(fencing_token) if fencing_token is not None else ejet_token,
        "bound_at": str(eksisterende.get("bound_at") or now),
        "updated_at": now,
    }
    if len(bindings) > _MAX_BINDINGS:
        ordered = sorted(
            bindings.items(),
            key=lambda item: str(item[1].get("updated_at") or ""),
            reverse=True,
        )
        bindings = dict(ordered[:_MAX_BINDINGS])
    save_json(_BINDING_KEY, bindings)
    return True


def cli_session_for_run(run_id: str) -> dict[str, Any] | None:
    """Bindingen for et run, eller ``None`` hvis identiteten aldrig blev læst."""
    rid = str(run_id or "")
    if not rid:
        return None
    raw = load_json(_BINDING_KEY, {})
    if not isinstance(raw, dict):
        return None
    post = raw.get(rid)
    return post if isinstance(post, dict) else None


def cli_session_for_assignment(assignment_id: str, *, provider: str = "") -> dict[str, Any] | None:
    """Den nyeste binding for et ASSIGNMENT — det et genoptag slår op i.

    Hvorfor ikke ``run_id``: et genoptag er en NY kørsel med et nyt ``run_id``,
    så en binding der kun kendes af det gamle id er usynlig præcis dér hvor
    recovery har brug for den. Assignmentet er derimod stabilt på tværs af
    genstarter, og det er den nøgle leasen og worktreen allerede bruger.

    ``provider`` filtrerer: en binding skrevet af en anden CLI må ikke sendes
    som ``--resume`` til denne. Er den nyeste binding fra en anden provider,
    returneres ``None`` — et genoptag starter da en frisk native session frem
    for at pege på en identitet CLI'en ikke kender.
    """
    aid = str(assignment_id or "").strip()
    if not aid:
        return None
    raw = load_json(_BINDING_KEY, {})
    if not isinstance(raw, dict):
        return None
    kandidater = [
        v for v in raw.values()
        if isinstance(v, dict) and str(v.get("assignment_id") or "") == aid
        and str(v.get("session_id") or "")
    ]
    if not kandidater:
        return None
    nyeste = max(kandidater, key=lambda v: str(v.get("updated_at") or ""))
    if provider and str(nyeste.get("provider") or "") != str(provider):
        return None
    return nyeste


def cli_resume_decision(
    assignment_id: str, *, provider: str, root: str = "",
    fencing_token: int | None = None,
) -> dict[str, Any]:
    """Afgør om dette run må genoptage assignmentets native session — og hvilken.

    ``cli_session_for_assignment`` svarer «hvilken binding findes der». Det er
    ikke det samme som «må jeg bruge den». Tre ting kan gøre en binding
    ubrugelig, og de var alle tre usynlige før 6/12-2026: opslaget filtrerede
    på provider alene. Et run kunne derfor genoptage en session skrevet i et
    worktree der ikke findes længere — CLI'en ville pege på filer på en sti der
    er væk — eller en session en nyere kørsel ejer.

    ``decision`` har tre værdier, og de er ikke det samme som «der er en
    binding» og «der er ingen»:

    - ``resume`` — beviset er målt og stemmer: genoptag ``session_id``
    - ``refuse`` — beviset MODSIGER en genoptagelse; en frisk session er påkrævet
    - ``insufficient`` — beviset findes ikke; genoptag er hverken tilladt eller
      forbudt, og vejen videre er checkpoint-recovery under et gyldigt mandat
    - ``fresh`` — der er ingen binding (den normale første kørsel)

    Før 6/12-2026 var der kun to udfald, og et fraværende token eller en tom
    rod blev læst som tilladelse. Det er forkert for autorisation: ved
    ejerskab må tavshed ikke læses som ja. ``unknown`` er hverken fejl eller
    succes, og et genoptag der hviler på et ubesvaret spørgsmål er netop det
    gæt reglen skulle forhindre. Derfor er ``insufficient`` et selvstændigt
    udfald — ikke en tavs tilladelse.

    Modstridende bevis slår utilstrækkeligt bevis: en målt lease-konflikt
    afgøres som ``refuse`` selv om worktreen ikke kunne måles. Ellers ville et
    ubesvaret spørgsmål skjule et svar vi faktisk har.

    ``reason`` bæres ud i resultatet i stedet for at forsvinde. En frisk native
    session er rigtig i både ``refuse`` og ``insufficient``, men et run der
    tavst starter forfra ser ud som et run der fortsatte — og de to grunde
    kræver hver sin opfølgning.
    """
    post = cli_session_for_assignment(assignment_id, provider="")
    if post is None:
        return {"decision": "fresh", "session_id": "", "reason": "no_binding", "binding": None}
    if provider and str(post.get("provider") or "") != str(provider):
        return {"decision": "refuse", "session_id": "", "reason": "provider_mismatch", "binding": post}

    bundet_token = post.get("fencing_token")
    token_maalt = isinstance(bundet_token, int) and fencing_token is not None
    if token_maalt and int(fencing_token) < int(bundet_token):
        # Samme dom som i ``bind_cli_session``, spejlet: et LAVERE token er en
        # ældre kørsel end den der ejer bindingen. Et højere er den normale
        # genoptagelse — den nye kørsel har netop erhvervet leasen.
        return {"decision": "refuse", "session_id": "", "reason": "lease_superseded", "binding": post}

    bundet_rod = str(post.get("root") or "")
    nu_rod = str(root or "")
    rod_maalt = bool(bundet_rod) and bool(nu_rod)
    if rod_maalt and os.path.realpath(bundet_rod) != os.path.realpath(nu_rod):
        return {"decision": "refuse", "session_id": "", "reason": "worktree_mismatch", "binding": post}

    if not token_maalt:
        return {"decision": "insufficient", "session_id": "", "reason": "lease_unmeasured", "binding": post}
    if not rod_maalt:
        return {"decision": "insufficient", "session_id": "", "reason": "worktree_unmeasured", "binding": post}
    return {"decision": "resume", "session_id": str(post.get("session_id") or ""), "reason": "", "binding": post}


def cli_checkpoint_recovery(assignment_id: str, *, provider: str = "") -> dict[str, Any]:
    """Det durable spor et ``insufficient`` genoptag kan fortsætte fra.

    ``cli_resume_decision`` kan svare ``insufficient``: der FINDES en binding,
    men beviset for at den må bruges findes ikke. Indtil 6/12-2026 var svaret
    på det en frisk session med et note-felt — altså et run der tavst startede
    forfra. Det er ikke recovery; det er et tab af kontekst der ser ud som en
    fortsættelse.

    Vejen videre er den durable tilstand, ikke den native session. Runden
    gemmes løbende i ``agentic_run_checkpoints``, og den kan læses uden at
    spørge CLI'en om noget. Kæden er:

    ``assignment`` → nyeste CLI-binding → dens ``session_id`` → nyeste runde
    for netop den session → den kompakte runde-tilstand.

    Bindingen er nøglen fordi assignmentet er stabilt på tværs af genstarter;
    ``session_id`` er forbindelsen til rundens tilstand, og det er den SAMME
    identitet de to lag deler.

    ``available`` er ``False`` når kæden brister, og ``reason`` siger hvor.
    Et svar uden indhold må ikke læses som «der er intet at bekymre sig om»:
    den kaldende rute standser på det i stedet for at starte forfra.
    """
    aid = str(assignment_id or "").strip()
    if not aid:
        return {"available": False, "reason": "no_assignment", "prompt_section": ""}
    post = cli_session_for_assignment(aid, provider=provider)
    if post is None:
        return {"available": False, "reason": "no_binding", "prompt_section": ""}
    sid = str(post.get("session_id") or "")
    if not sid:
        return {"available": False, "reason": "no_session_id", "prompt_section": ""}
    rec = latest_for_session(sid)
    if rec is None:
        return {
            "available": False, "reason": "no_checkpoint",
            "prompt_section": "", "session_id": sid,
        }
    sektion = checkpoint_prompt_section(sid) or ""
    if not sektion.strip():
        return {
            "available": False, "reason": "empty_checkpoint",
            "prompt_section": "", "session_id": sid,
        }
    return {
        "available": True,
        "reason": "",
        "session_id": sid,
        "checkpoint_run_id": str(rec.get("run_id") or ""),
        "round_index": int(rec.get("round_index") or 0),
        "prompt_section": sektion,
    }


def save_cli_work_checkpoint(
    *,
    run_id: str,
    session_id: str,
    assignment_id: str,
    provider: str,
    model: str,
    mandate: str,
    abort_reason: str,
    changed_files: list[str] | None = None,
    test_results: list[dict[str, Any]] | None = None,
    unresolved_actions: list[dict[str, Any]] | None = None,
    files_measured: bool = False,
    stream_parsed: bool = False,
    root: str = "",
) -> bool:
    """Skriv det durable spor for et CLI-run der blev afbrudt.

    Læsesiden (``cli_checkpoint_recovery``) har kunnet finde et checkpoint
    siden 6/12-2026, men der fandtes ingen skriveside for CLI-ruten: kun de
    synlige agentic-runs kaldte ``save_checkpoint``. Et ``insufficient``
    genoptag endte derfor i ``no_checkpoint`` og et stop — ærligt, men uden
    noget at fortsætte fra.

    Indholdet er de MÅLTE fakta, ikke agentens fortælling. Et run der påstår
    at det kørte testene grønne er ikke det samme som et run hvor testene
    faktisk kørte, og et checkpoint der kun bærer den første slags gør næste
    run arveligt overtroisk. Derfor:

    ``mandate``          den oprindelige opgave, ordret — kravet er ikke
                         verificeret opfyldt, og checkpointet må ikke antyde
                         at det er
    ``changed_files``    målt med git i worktreen; ``files_measured`` siger om
                         målingen overhovedet kunne laves
    ``test_results``     udledt af værktøjskald i strømmen, med deres udfald
    ``unresolved_actions`` kald der aldrig fik et resultat — de er hverken
                         succes eller fiasko, og næste run skal se dem

    Returnerer ``False`` når der ikke kan skrives en brugbar post (tomt
    ``run_id`` eller tom ``session_id``). En tom identitet er ikke en
    binding, og et checkpoint uden ``session_id`` kan læsesiden ikke finde.
    """
    if not str(run_id or "").strip() or not str(session_id or "").strip():
        return False
    evidence = {
        "assignment_id": str(assignment_id or ""),
        "abort_reason": str(abort_reason or "")[:200],
        "changed_files": [str(f)[:300] for f in list(changed_files or [])][:60],
        "test_results": [
            {
                "command": str(t.get("command") or "")[:300],
                "outcome": str(t.get("outcome") or "unknown")[:40],
            }
            for t in list(test_results or [])[:20] if isinstance(t, dict)
        ],
        "unresolved_actions": [
            {
                "tool": str(u.get("tool") or "tool")[:120],
                "id": str(u.get("id") or "")[:120],
            }
            for u in list(unresolved_actions or [])[:20] if isinstance(u, dict)
        ],
        "files_measured": bool(files_measured),
        "stream_parsed": bool(stream_parsed),
        "root": str(root or "")[:300],
    }
    save_checkpoint(
        run_id=run_id,
        session_id=session_id,
        user_message=mandate,
        provider=provider,
        model=model,
        round_index=0,
        phase="aborted",
        exchanges=[],
        exit_reason=abort_reason,
        evidence=evidence,
    )
    return True


def clear_cli_session(run_id: str, *, lease: str = "") -> None:
    """Fjern bindingen når runnet er afsluttet og ikke længere kan genoptages.

    ``lease`` gør oprydningen ærlig: en efternøler-kørsel må ikke slette den
    binding en nyere kørsel ejer, for så ville et levende run miste sin
    identitet på præcis det tidspunkt recovery skal bruge den.
    """
    rid = str(run_id or "")
    if not rid:
        return
    raw = load_json(_BINDING_KEY, {})
    if not isinstance(raw, dict) or rid not in raw:
        return
    post = raw.get(rid)
    if lease and isinstance(post, dict):
        ejet_af = str(post.get("lease") or "")
        if ejet_af and ejet_af != str(lease):
            return
    resten = {str(k): v for k, v in raw.items() if str(k) != rid}
    save_json(_BINDING_KEY, resten)


def clear_session(session_id: str | None) -> int:
    if not session_id:
        return 0
    sid = str(session_id)
    records = _load()
    keys = [k for k, v in records.items() if str(v.get("session_id") or "") == sid]
    for key in keys:
        records.pop(key, None)
    if keys:
        _save(records)
    return len(keys)


def checkpoint_prompt_section(session_id: str | None) -> str | None:
    rec = latest_for_session(session_id)
    if not rec:
        return None
    exchanges = list(rec.get("exchanges") or [])
    last = exchanges[-1] if exchanges and isinstance(exchanges[-1], dict) else {}
    calls = [str(tc.get("name") or "tool") for tc in list(last.get("tool_calls") or []) if isinstance(tc, dict)]
    results = list(last.get("results") or [])
    parts = [
        "Seneste agentic checkpoint:",
        f"- run_id: {rec.get('run_id')}",
        f"- round: {rec.get('round_index')} phase={rec.get('phase')}",
        f"- original opgave: {rec.get('user_message')}",
    ]
    # (6/12-2026) De MÅLTE fakta kommer før agentens egen tekst. Rækkefølgen er
    # ikke kosmetisk: læses fortællingen først, arver den næste run dens
    # påstande som om de var verificeret. Felterne er målt af ruten (git i
    # worktreen, tool-resultater i strømmen) — ikke skrevet af agenten.
    ev = rec.get("evidence")
    if isinstance(ev, dict) and ev:
        if ev.get("abort_reason"):
            parts.append(f"- afbrudt fordi: {ev.get('abort_reason')}")
        filer = [str(f) for f in list(ev.get("changed_files") or [])][:20]
        if filer:
            parts.append(f"- ændrede filer (målt): {', '.join(filer)}")
        elif ev.get("files_measured"):
            parts.append("- ændrede filer (målt): ingen")
        else:
            parts.append("- ændrede filer: ikke målt")
        tests = [t for t in list(ev.get("test_results") or []) if isinstance(t, dict)]
        for t in tests[:5]:
            parts.append(
                f"- test (målt): {str(t.get('command') or '')[:120]} → {t.get('outcome')}"
            )
        uafklaret = [u for u in list(ev.get("unresolved_actions") or []) if isinstance(u, dict)]
        if uafklaret:
            navne = ", ".join(str(u.get("tool") or "tool") for u in uafklaret[:8])
            parts.append(f"- handlinger uden afklaret udfald: {navne}")
        if ev.get("stream_parsed") is False:
            parts.append("- værktøjsspor: kunne ikke læses (ikke målt, ikke tomt)")
    if calls:
        parts.append(f"- sidste tools: {', '.join(calls[:8])}")
    if results:
        result_preview = " | ".join(
            str(r.get("content") or "")[:240] for r in results[:3] if isinstance(r, dict)
        )
        if result_preview:
            parts.append(f"- sidste tool-resultater: {result_preview}")
    partial = str(rec.get("partial_text") or "").strip()
    if partial:
        parts.append(f"- partial answer: {partial[:800]}")
    parts.append("Brug dette som konkret resume-state, hvis brugeren beder dig fortsætte.")
    return "\n".join(parts)


