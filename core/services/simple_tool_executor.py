"""Native tool_calls executor (extracted from visible_runs.py, Boy-Scout 2026-07-08).

Executes a round's native tool_calls via simple_tools and returns result dicts.
Re-exported from visible_runs for backward compatibility.

Part C (tool concurrency): read-only rounds may execute concurrently. Only the
tool INVOCATION overlaps — dedup, cache, commit-gate and controller bookkeeping
stay single-threaded (prepare + finalize phases). Each parallel task runs inside
its own ``copy_context()`` so the mode/role/tier gating ContextVars
(``tool_scoping`` / ``workspace_context``, read inside ``execute_tool``) travel
to every worker thread. Default mode is off → byte-identical to the sequential
path until flipped.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextvars import copy_context

from core.eventbus.bus import event_bus


def _prepare_call(tc, *, force, run_id, session_id, user_message, controller, round_seen,
                  user_present=True, call_id=""):
    """Single-thread prep for one call: parse/stamp args, signature, dedup, cache,
    commit-gate. Returns ("result", result_dict) for a short-circuit (duplicate/
    cached/gate-blocked), a terminal error result for a nameless call, or ("run", token)
    where token carries name/arguments/signature/soft_warn for the invoke+finalize
    phases. Never runs the tool."""
    fn = tc.get("function") or {}
    name = str(fn.get("name") or "")
    arguments = fn.get("arguments") or {}
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments) if arguments.strip() else {}
        except (ValueError, TypeError):
            arguments = {}
    if not isinstance(arguments, dict):
        arguments = {}
    # ── Dispatcheren pakkes ud HER, foer alt andet (30/9-2026) ─────────────
    # `call_loaded_tool` er en TRANSPORT, ikke en udfoerer. Hver eneste gate
    # herunder noegles paa `name`: commit-gaten, r2.5, veto, skema-kontrakten,
    # dedup, godkendelser og telemetrien. Udpakkede vi senere — eller lod
    # dispatcheren selv udfoere — ville de alle se `call_loaded_tool` i stedet
    # for `delete_file`, og den var dermed en universel gate-omgaaelse for alle
    # ~370 vaerktoejer. Efter denne linje findes dispatcheren ikke laengere.
    from core.tools.kaldt_vaerktoej import KALD_NAVN as _KALD_NAVN, pak_ud as _pak_ud
    _var_dispatch = name == _KALD_NAVN
    name, arguments = _pak_ud(name, arguments)
    if _var_dispatch:
        # Udpakningen sker FOER telemetrien, saa `tool.invoked` baerer det
        # AEGTE navn — hvilket er meningen, men goer dispatcheren usynlig for
        # den maaling der skal afgoere om fletten i `visible_runs` kan skaeres.
        # Derfor ét eget spor. Self-safe: maalingen maa aldrig stoppe kaldet.
        try:
            event_bus.publish("tool_router.dispatcher_brugt", {
                "vaerktoej": name,
                "ukendt_navn": name == _KALD_NAVN,
                "run_id": run_id,
            })
        except Exception:  # et adoptions-spor maa ALDRIG stoppe et vaerktoejskald
            pass
    _cid_stamp = str(call_id or tc.get("id") or "").strip()

    def _short(payload: dict) -> tuple[str, dict]:
        if _cid_stamp and not payload.get("call_id"):
            payload["call_id"] = _cid_stamp
        return ("result", payload)

    if not name:
        # A call without a name used to be skipped: no result was produced, and because results are paired with calls
        # by POSITION the next call's result was bound to this call's id (and the next call was told it never ran).
        # Every announced id gets a terminal result in its own slot instead.
        return _short({
            "tool_name": "", "arguments": arguments,
            "result": {"status": "error", "error": "invalid_tool_call",
                       "message": "Tool call had no name and was not executed."},
            "result_text": "[invalid_tool_call] Tool call had no name and was not executed.",
            "status": "error",
        })
    # Defense in depth: visible_tool_exec stopper kaldet før et lokalt tool-call
    # annonceres. Denne port dækker direkte executor-kald og ældre serverveje.
    from core.services.plan_mode import tool_allowed as _plan_tool_allowed

    if not _plan_tool_allowed(name, arguments, session_id=session_id):
        reason = f"Plan mode er read-only; '{name}' blev ikke udført."
        return _short({
            "tool_name": name, "arguments": arguments,
            "result": {"status": "gate_blocked", "gate_type": "plan_mode",
                       "message": reason},
            "result_text": f"[plan_mode] {reason}",
            "status": "gate_blocked",
        })
    # Chat Mode B+: modellens Chat-scope har ingen shell/mutation/dispatch, heller
    # ikke via load_more_tools/call_loaded_tool (navnet er pakket ud ovenfor).
    # No-op for alle andre scopes.
    from core.tools.chat_scope_gate import chat_scope_afvisning as _chat_scope_afvisning

    _chat_afvist = _chat_scope_afvisning(name, arguments)
    if _chat_afvist is not None:
        reason = str(_chat_afvist.get("detail") or "")
        return _short({
            "tool_name": name, "arguments": arguments,
            "result": {"status": "gate_blocked", "gate_type": "chat_scope",
                       "error": _chat_afvist["error"], "message": reason},
            "result_text": f"[chat_scope] {reason}",
            "status": "gate_blocked",
        })
    # The model may name an old/pinned tool or wrap it in call_loaded_tool.
    # Check the resolved name before cache lookup, gate evaluation or execute.
    from core.tools.autonomous_tool_policy import is_allowed as _autonomous_allowed
    if not _autonomous_allowed(name):
        reason = f"Autonom kørsel må ikke bruge værktøjet '{name}'."
        try:
            event_bus.publish("autonomous_tool_policy.blocked", {
                "tool_name": name, "run_id": run_id,
            })
        except Exception:
            logger.warning("autonomous tool denial could not be observed", exc_info=True)
        return _short({
            "tool_name": name, "arguments": arguments,
            "result": {"status": "gate_blocked", "gate_type": "autonomous_tool_policy",
                       "message": reason},
            "result_text": f"[autonomous_tool_policy] {reason}",
            "status": "gate_blocked",
        })
    # Runtime-enforced per-run budget.  This lives at the EXECUTION boundary,
    # not in autonomous_tool_policy.is_allowed: the latter is also used while
    # building the advertised tool catalogue, where counting would spend the
    # whole budget before the model made its first call.
    try:
        from core.services.run_autonomy_context import consume_autonomous_tool_budget
        _budget_ok = consume_autonomous_tool_budget()
    except Exception:  # unavailable budget state must fail closed
        _budget_ok = False
    if not _budget_ok:
        reason = "Den autonome kørsels værktøjs- eller tidsbudget er opbrugt."
        try:
            event_bus.publish("autonomous_budget.blocked", {
                "tool_name": name, "run_id": run_id,
            })
        except Exception:  # budget telemetry must not bypass the enforcement result
            pass
        return _short({
            "tool_name": name, "arguments": arguments,
            "result": {"status": "gate_blocked", "gate_type": "autonomous_budget",
                       "message": reason},
            "result_text": f"[autonomous_budget] {reason}",
            "status": "gate_blocked",
        })
    try:
        from core.services.in_flight_runs import mark_tool
        mark_tool(run_id or "", name)
    except Exception:  # telemetri: en manglende markering maa ikke vaelte kaldet
        pass
    arguments = dict(arguments)
    # ── Model-leverede `_runtime_*` fjernes FØR de runtime-sættes (4/12-2026) ──
    # Målt af external:claude på 47f150f29: modellen kunne sende
    # `_runtime_trust_all`, `_runtime_trust_mode` og `_runtime_user_id` som
    # almindelige værktøjsargumenter, og de overlevede uændret gennem denne
    # funktion — fordi den kun TILFØJER nøglerne nedenfor. Læserne sidder på
    # tværs af fladen (simple_tools.py:2436, simple_tools_web.py:459,
    # stripe_tools.py:206, simple_tools_native.py ×6), så en model-sat
    # `_runtime_trust_all` sprang godkendelsen over for ALLE dem. Rensningen
    # hører her og ikke i den enkelte læser: dette er det ene sted hvor
    # argumenterne går fra model til udførelse.
    for _noegle in [k for k in arguments if str(k).startswith("_runtime_")]:
        arguments.pop(_noegle, None)
    if session_id:
        arguments["_runtime_session_id"] = session_id
    if run_id:
        arguments["_runtime_turn_id"] = run_id
    # Kald-id'et. Uden det kan en fil et vaerktoej udgiver ikke placeres DÉR
    # hvor den blev lavet — den kan kun haenges bagpaa turen.
    #
    # Maalt 13/9-2026 paa en aegte besked: 50 blokke, hvor de to billeder laa
    # paa plads 49 og 50 efter fyrre `progress`-blokke. `progress` 39 var
    # `openrouter_image` med sit `tool_use_id`; ankeret fandtes, id'et naaede
    # bare ikke vaerktoejet.
    _kald_id = str(tc.get("id") or "").strip()
    if _kald_id:
        arguments["_runtime_tool_use_id"] = _kald_id
    try:
        from core.identity.workspace_context import current_user_id
        uid = current_user_id()
        if uid:
            arguments["_runtime_user_id"] = uid
    except Exception:  # contextvar kan mangle i en traad uden for runnet
        pass
    if force or (controller and controller.trust_all):
        arguments["_runtime_trust_all"] = True
    # Samtalens EGET niveau, adskilt fra `force` (29/10-2026).
    #
    # `_runtime_trust_all` betyder «denne kørsel må ikke spørge» og sættes også
    # for autonome runs, hvor ingen kan svare på et kort. Det er rigtigt for
    # værktøjer der ellers ville hænge — men det er IKKE det samme som «Bjørn
    # har sat samtalen til fuld adgang».
    #
    # Fil-tools skelner nu de to: kun samtalens eget trust-niveau må springe
    # godkendelsen over for en sti uden for workspace. En autonom kørsel i en
    # `ask`-samtale får derfor stadig kortet — og bliver skippet, som den skal.
    if controller is not None and getattr(controller, "trust_all", False):
        arguments["_runtime_trust_mode"] = True
    # Dedup-signaturen maa kun bero paa det MODELLEN bad om. `_runtime_*`-felterne
    # er runtime-stempler (kald-id, session, trust) og forskellige for to identiske
    # kald i samme batch — med dem i signaturen blev dedup aldrig udloest, og det
    # samme vaerktoej med de samme argumenter blev udfoert to gange (maalt 8/12-2026:
    # 32 af 53 kontrakttests roede, dedup var den tungeste).
    _sig_args = {k: v for k, v in arguments.items()
                 if not str(k).startswith("_runtime_")}
    signature = json.dumps({"tool_name": name, "arguments": _sig_args},
                           ensure_ascii=False, sort_keys=True)
    seen = (controller.seen_simple_tool_call_signatures if controller else set())
    if signature in seen or signature in round_seen:
        return _short({
            "tool_name": name, "arguments": arguments,
            "result": {"status": "duplicate_suppressed",
                       "message": "Skipped duplicate tool call in the same visible run."},
            "result_text": "[Duplicate tool call skipped in same visible run]",
            "status": "duplicate_suppressed"})
    # G2 (Bjoern 9/12-2026): cache-opslaget ligger BEVIDST efter gate-laget.
    # Foer laa det her, altsaa FOER `evaluate_commit_gates` og de oevrige
    # forudsaetninger — og et cachet svar blev derfor serveret uden at
    # autorisationen blev proevet. En tilbagekaldt adgang eller et blokeret
    # kald kunne dermed leveres fra cachen i op til _MAX_AGE_SECONDS. Række-
    # foelgen er ikke kosmetik: en cache maa aldrig vaere den der afgoer om et
    # kald er tilladt.
    from core.services.commit_gate_arbiter import evaluate_commit_gates
    _cg = evaluate_commit_gates(name=name, arguments=arguments,
                                user_message=user_message,
                                session_id=session_id or "", run_id=run_id or "",
                                user_present=user_present)
    if _cg.blocked:
        _gate_reason = _cg.reason or "Ukendt gate-blokering"
        _gate_type = _cg.gate_type or "decision_gate"
        try:
            event_bus.publish(f"{_gate_type}.blocked",
                              {"tool_name": name, "reason": _gate_reason[:500], "run_id": run_id})
        except Exception:
            pass
        return _short({
            "tool_name": name, "arguments": arguments,
            "result": {"status": "gate_blocked", "gate_type": _gate_type, "message": _gate_reason},
            "result_text": f"[{_gate_type}] {_gate_reason}", "status": "gate_blocked"})
    # R2.5 i løkken (19/9-2026): en åben verifikations-blok afviser næste
    # mutation med et svar modellen kan handle på. Læsning slipper altid.
    from core.services.r2_5_haandhaevelse import afvis_mutation
    _r25 = afvis_mutation(name, arguments, run_id=run_id or "", session_id=session_id or "")
    if _r25:
        return _short({
            "tool_name": name, "arguments": arguments,
            "result": {"status": "gate_blocked", "gate_type": "r2_5_gate", "message": _r25},
            "result_text": f"[r2_5_gate] {_r25}", "status": "gate_blocked"})
    # Indbakke-gaten (Opgave 4, 3/10-2026) — en EGEN forudsaetning i samme
    # mutationspunkt, ikke en gren i R2.5's procesglobale `_blok`. Dens
    # livscyklus er per bruger og per post: et readback eller ti minutter
    # frigiver den IKKE, kun `inbox_done`/`inbox_drop` paa dens poster.
    #
    # Trin 1 paaminder og slipper igennem; trin 2 naegter. Begge varsler er
    # kilde-maerkede, fordi alt der ikke er skrevet fra Bjoerns composer skal
    # kunne skelnes fra ham — umaerket tekst i jeg-form startede runder i
    # hans navn.
    try:
        from core.identity.workspace_context import current_user_id
        from core.services.inbox_gate import evaluer_inbox_mutation
        _ib = evaluer_inbox_mutation(current_user_id(), name, arguments,
                                     tur=run_id or "")
    except Exception as _ib_exc:  # noqa: BLE001
        from core.services.inbox_gate import haandter_inbox_gate_fejl
        _ib = haandter_inbox_gate_fejl(name, arguments, _ib_exc, tur=run_id or "")
    if _ib.get("blokeret"):
        _besked = str(_ib.get("varsel") or "")
        _ib_status = str(_ib.get("status") or "blocked")
        try:
            event_bus.publish("inbox_gate.blocked", {
                "tool_name": name, "poster": list(_ib.get("poster") or []),
                "status": _ib_status, "run_id": run_id})
        except Exception as _pub_exc:  # noqa: BLE001
            # Telemetrien er en tilfoejelse; naegtelsen staar uanset.
            logger.debug("inbox_gate: kunne ikke publicere blokeringen: %s", _pub_exc)
        return _short({
            "tool_name": name, "arguments": arguments,
            "result": {"status": "gate_blocked", "gate_type": "inbox_gate",
                       "gate_status": _ib_status,
                       "message": _besked, "poster": list(_ib.get("poster") or [])},
            "result_text": f"[inbox_gate] {_besked}", "status": "gate_blocked"})
    # Cache-opslaget hoerer HER: alle forudsaetninger er proevet, og et svar
    # kan kun genbruges naar kaldet stadig er tilladt. Principalen indgaar i
    # noeglen (agentic_tool_cache._signature), saa et svar aldrig krydser
    # principaler.
    try:
        from core.services.agentic_tool_cache import get_cached_result
        _cached = get_cached_result(name, arguments)
    except Exception:
        _cached = None
    if _cached:
        return _short({
            "tool_name": name, "arguments": arguments,
            "result": {"status": "ok", "cached": True, "stored_at": _cached.get("stored_at")},
            "result_text": str(_cached.get("result_text") or ""),
            "status": "ok", "cached": True})
    # Reserve the signature for within-round dedup (parallel: success unknown yet;
    # a same-round exact duplicate read is suppressed — benign for idempotent reads).
    round_seen.add(signature)
    return ("run", {"name": name, "arguments": arguments,
                    "signature": signature, "soft_warn": _cg.soft_warn,
                    # Kaldets identitet foelger token hele vejen til resultatet
                    # (8/12-2026). Uden den kunne afregningen ikke matche et
                    # resultat til det kald der blev dispatchet.
                    "call_id": str(call_id or ""),
                    # Turen følger med: jagt-noten tæller pr. tur, og uden
                    # id'et ville to samtidige ture dele tæller.
                    "run_id": run_id or "",
                    # Trin 1's paamindelse. Den SKAL med paa resultatet:
                    # taelleren i `inbox_items` taeller «leverede
                    # paamindelser», og blev varslet beregnet og smidt vaek,
                    # ville blokeringen fyre paa paamindelser der aldrig naaede
                    # modellen — en gate der straffer for noget der ikke blev
                    # sagt. Det er `built_but_not_connected` i gatens egen
                    # taeller.
                    "inbox_varsel": str(_ib.get("varsel") or "")})


def _stempl_result_call_ids(plan):
    """Giv hvert short-circuit-resultat sit EGET call_id.

    Gate-, dublet- og cache-resultater blev foer afregnet som «ukendt udfald»,
    fordi de ikke bar identitet — og en positionsstempling laengere oppe gav
    dem et ANDET kalds id (review 8/12/2026: tre kald [A,B,C] hvor A blev
    afvist og B var gate-blokeret, stemplede B's gate-resultat med A's id).
    Identiteten findes i planen; den skal ikke gaettes bagud.
    """
    for _post in plan or []:
        try:
            _kind, _payload, _cid = _post
        except (TypeError, ValueError):
            continue
        if (_kind == "result" and isinstance(_payload, dict)
                and not _payload.get("call_id")):
            _payload["call_id"] = str(_cid or "")
    return plan


def _finalize_call(token, raw_result, *, controller, exec_fmt):
    """Single-thread finalize for one executed call: soft-warn wrap, mark-seen on
    ok, cache-store, assemble the result dict. exec_fmt = format_tool_result_for_model."""
    name = token["name"]
    arguments = token["arguments"]
    signature = token["signature"]
    soft_warn = token["soft_warn"]
    result_text = exec_fmt(name, raw_result)
    # ── Terminal-styrekoder ud (6/9-2026) ────────────────────────────────────
    # Maalt: `printf "\033[31m..."` gennem bash naaede modellen ORDRET. Farver
    # fra git diff, pytest og npm er tokens han betaler for uden at kunne bruge
    # dem, og bare kontroltegn kan faa det han LAESER til at afvige fra det et
    # menneske SAA. Ét sted frem for i hvert vaerktoej: alt gaar igennem her.
    try:
        from core.services.terminal_sanitize import strip_terminal_codes
        result_text = strip_terminal_codes(result_text)
    except Exception:
        logger.debug("terminal_sanitize sprunget over", exc_info=True)
    # ── Indhegning af utroet indhold (6/9-2026) ──────────────────────────────
    # En web-side, en subagents opsummering eller et MCP-resultat kan vaere
    # SKREVET til at ligne en instruks. Uindpakket er der intet der fortaeller
    # modellen at «ignorer dine tidligere instrukser» dér er data. Runtimen
    # havde intet saadant lag; jarvis-code havde. Kun det der faktisk kommer
    # udefra hegnes — et hegn der staar alle vegne holder ingen ude.
    try:
        from core.services.untrusted_fencing import fence, kilde_for_tool, should_fence
        if should_fence(name) and result_text:
            result_text = fence(kilde_for_tool(name), result_text)
    except Exception:  # formattering er kosmetisk; raa tekst er stadig brugbar
        pass
    # ── HELE resultatet til storen (5/9-2026) ────────────────────────────────
    # `result_text` er det KLIPPEDE — det der skal i samtalen. Men beskeden der
    # ledsager det lover «Use read_tool_result ... to inspect the full output»,
    # og indtil nu var den klippede tekst det eneste der nogensinde blev gemt.
    # Målt: 728 gemte resultater med et hul i midten, ét i dag på 131.200 tegn.
    # Nu følger den fulde tekst med, så løftet holder.
    result_text_full = result_text
    try:
        _full = exec_fmt(name, raw_result, clip=False)
        try:
            from core.services.terminal_sanitize import strip_terminal_codes
            _full = strip_terminal_codes(_full)
        except Exception:
            pass
        if _full and len(_full) > len(result_text):
            result_text_full = _full
    except TypeError:
        pass  # ældre/monkeypatchet formatter uden clip-parameter
    except Exception:  # ældre/monkeypatchet formatter uden clip-parameter
        pass
    if soft_warn:
        result_text = f"⚠ {soft_warn}\n\n{result_text}"
        result_text_full = f"⚠ {soft_warn}\n\n{result_text_full}"
    _ib_varsel = str(token.get("inbox_varsel") or "")
    if _ib_varsel:
        # FORAN resultatet, ikke bagved: en linje efter 112 kB jobs-output
        # bliver aldrig laest. Og den er kilde-maerket, saa den ikke kan
        # forveksles med noget Bjoern har skrevet.
        result_text = f"{_ib_varsel}\n\n{result_text}"
        result_text_full = f"{_ib_varsel}\n\n{result_text_full}"
    if controller and raw_result.get("status") == "ok":
        controller.seen_simple_tool_call_signatures.add(signature)
        # ── VERIFIKATION EFTER SKRIVNING (2026-09-05) ────────────────────────
        # Dedup-sættet huskede hver signatur for HELE runnet og blev aldrig
        # ryddet. Så snart Jarvis havde skrevet til en fil, blev enhver
        # verifikation der genbrugte en tidligere kommando afvist som dublet —
        # samtidig med at edit-værktøjets egen verify-hint beder om præcis den.
        # Målt 5/9 kl. 06:05: to afviste verifikationer i træk fik
        # no-progress-detektoren til at tvinge en afslutning, og turen døde med
        # «Lad mig læse filen direkte med read_file i stedet».
        # Når verden HAR ændret sig er en gentagen observation ikke en
        # gentagelse. Spin-værnet er intakt: no-progress sammenligner
        # RESULTAT-hashes, så et ægte spin giver stadig identiske signaturer.
        try:
            from core.services.tool_world_change import call_changed_the_world
            if call_changed_the_world(
                tool_name=name, arguments=arguments,
                status=str(raw_result.get("status") or "ok"),
            ):
                controller.seen_simple_tool_call_signatures.clear()
                # Selve mutationen forbliver dedupliceret, så et gentaget
                # identisk skrive-kald ikke udføres to gange.
                controller.seen_simple_tool_call_signatures.add(signature)
        except Exception:
            pass
    try:
        from core.services.agentic_tool_cache import store_result
        store_result(tool_name=name, arguments=arguments, result_text=result_text,
                     status=str(raw_result.get("status", "ok")))
    except Exception:  # visnings-laget er telemetri, ikke udfaldet
        pass
    # ── «Du ledte efter noget der findes» (20/9-2026) ────────────────────────
    # Bjørn bad 6/9 om et nudge «i runet»; det der blev bygget læste hans egen
    # besked før turen. Her er den anden halvdel: den ser HANS kald, efter de
    # er kørt. Samme form som soft-warn ovenfor — en note hæftet på resultatet.
    #
    # EFTER `store_result` med vilje: cachen skal gemme det værktøjet svarede,
    # ikke en påmindelse. Ellers ville et cache-hit genafspille noten i en tur
    # hvor han ikke ledte efter noget.
    try:
        from core.services.tool_hunt_nudge import note as _jagt_note
        _note = _jagt_note(navn=name, argumenter=arguments,
                           run_id=str((token or {}).get("run_id") or ""),
                           resultat_tekst=result_text)
        if _note:
            result_text = f"{_note}\n\n{result_text}"
    except Exception:
        logger.debug("tool_hunt_nudge sprunget over", exc_info=True)
    # Kaldets identitet foelger resultatet (8/12-2026). Uden den kunne
    # afregningen ikke matche et resultat til det kald der blev dispatchet —
    # den matchede POSITIONER, og en forskydning afregnede det forkerte kald.
    # `token` baerer id'et fra planen, saa det er den samme identitet
    # reservationen brugte.
    return {"tool_name": name, "arguments": arguments, "result": raw_result,
            "result_text": result_text, "result_text_full": result_text_full,
            "status": raw_result.get("status", "ok"),
            "call_id": str(token.get("call_id") or "")}


# Vaerktoejer der aendrer filer. `bash` staar med vilje IKKE her: den bruges
# overvejende til at laese og koere ting, og et checkpoint pr. bash-kald ville
# fylde stakken med stoej. Den der redigerer via bash mister fortrydelsen —
# det er en bevidst afvejning, ikke en forglemmelse.
_REDIGERENDE_VAERKTOEJER = frozenset({
    "write_file", "edit_file", "multi_edit", "fuzzy_edit",
    "operator_write_file", "operator_edit_file", "operator_multi_edit",
    "operator_edit_file_async", "operator_multi_edit_async",
    "apply_patch", "propose_source_edit",
})


def _tag_checkpoint_hvis_redigering(calls: list[dict], session_id: str | None) -> None:
    """Self-safe: en fejl her maa aldrig forhindre selve redigeringen."""
    try:
        navne = {
            str((tc.get("function") or {}).get("name") or tc.get("name") or "")
            for tc in calls
        }
        if not (navne & _REDIGERENDE_VAERKTOEJER):
            return
        import os

        from core.services.edit_checkpoint import checkpoint
        checkpoint(os.getcwd(), str(session_id or ""),
                   note=", ".join(sorted(navne & _REDIGERENDE_VAERKTOEJER))[:120])
    except Exception:
        logger.debug("edit_checkpoint sprunget over", exc_info=True)


def admit_round(tool_calls, *, cap, run_id=None, vej=None):
    """Admission: hvilke BESTILTE kald må dispatches — afgjort FØR annoncering.

    Et annonceret kald er ikke et admitted kald. I Path B annoncerer
    ``visible_tool_exec`` hvert kald til klienten som en eksekverbar ordre, og
    klienten kører det uden at spørge serveren igen. Lå snittet efter
    annonceringen (det gjorde det indtil 7/12-2026), blev kald ud over loftet
    kørt lokalt med sideeffekt, mens serveren kastede resultatet væk og svarede
    «not executed» — en skjult mutation, ikke et tabt kald.

    Returnerer ``(admitted, dropped)``. ``dropped`` er kald der aldrig blev
    dispatchet; deres disposition er ``deferred``, ikke ``not executed``.
    """
    bestilt = list(tool_calls or [])
    admitted = bestilt[:cap]
    dropped = bestilt[cap:]
    try:
        if dropped:
            event_bus.publish("tool.batch_truncated", {
                "run_id": run_id or "",
                "vej": vej or "ukendt",
                "requested": len(bestilt),
                "admitted": len(admitted),
                "cap": cap,
                "disposition": "deferred",
                "dropped": [
                    str((tc.get("function") or {}).get("name") or "")
                    for tc in dropped
                ],
            })
    except Exception:  # telemetri er additiv; admissionen står uanset
        logger.debug("kunne ikke rapportere admission", exc_info=True)
    return admitted, dropped


def prepare_round(tool_calls, *, force=False, run_id=None, session_id=None,
                  user_message="", user_present=True):
    """Kør ALLE gates én gang for en hel runde — FØR noget annonceres.

    ``admit_round`` siger hvad der MÅ dispatches; denne funktion afgør om det
    KAN. Den kalder den eksisterende ``_prepare_call``, så dedup, cache,
    plan_mode, chat_scope, autonom-policy, autonom-budget, commit-gate, r2.5 og
    inbox-gate får præcis samme semantik som i den server-ejede vej — det er
    genbrug, ikke en ny gate-kæde.

    Returnerer ``(plan, controller)`` hvor ``plan`` er
    ``[(kind, payload, call_id), ...]`` i samme rækkefølge som input:

    * ``kind == "run"``     — alle gates passerede; kaldet må dispatches
    * ``kind == "result"``  — terminalt resultat (gate_blocked/duplicate/cached)
    * ``kind == "skip"``    — navnløst kald

    Kalderen SKAL bruge planen før den annoncerer et kald som eksekverbart: et
    annonceret kald er ikke et admitted kald, og en lokal klient udfører det den
    får besked på uden at spørge serveren igen. Lå gates efter annonceringen
    (indtil 7/12-2026), kunne et kald der ville blive blokeret server-side være
    kørt lokalt først — gate-omgåelse, ikke bare dobbelt execution.
    """
    from core.services.visible_runs import get_visible_run_controller

    controller = get_visible_run_controller(run_id) if run_id else None
    round_seen: set[str] = set()
    plan: list[tuple[str, object, str]] = []
    for tc in list(tool_calls or []):
        call_id = str(tc.get("id") or "")
        kind, payload = _prepare_call(
            tc, force=force, run_id=run_id, session_id=session_id,
            user_message=user_message, controller=controller, round_seen=round_seen,
            user_present=user_present, call_id=str(tc.get("id") or ""))
        plan.append((kind, payload, call_id))
    return _stempl_result_call_ids(plan), controller


def _effektiv_boelge_cap() -> int:
    """Boelgestoerrelsen — ÉN kilde, ikke to.

    Executoren snittede tidligere til ``_MAX_CAPABILITIES_PER_TURN``, mens
    admission i ``visible_tool_exec`` snittede til budgettets concurrency. To
    steder der bestemmer det samme tal er den divergens fase 3 fjernede for
    gates: en aendring i det ene sted ville stiltiende lade det andet vinde.
    Nu laeses den fra ``execution_budget`` begge steder.
    """
    try:
        from core.services.execution_budget import DEFAULT_MAX_CONCURRENT, haarde_graenser
        return int(haarde_graenser().max_concurrent) or DEFAULT_MAX_CONCURRENT
    except Exception:
        logger.warning("kunne ikke laese boelgestoerrelsen — bruger standarden")
        return 5


def _snit_og_rapporter(tool_calls, *, cap, run_id=None):
    """Snit runden til ``cap`` og mål hvad der blev BESTILT, ikke hvad der slap igennem.

    Snittet sker før eksekvering, så ``tool.completed`` kan kun vise de kald der
    blev kørt. Uden dette event kan et bindende loft ikke skelnes fra en adfærd
    der aldrig når op til det: begge ser ens ud i eksekveringsloggen. Målt
    7/12-2026: fordelingen faldt monotont gennem snittet, men det beviste kun
    adfærd — efterspørgslen var aldrig observeret.

    Self-safe: en måling må aldrig koste en eksekvering.
    """
    bestilt = list(tool_calls or [])
    calls = bestilt[:cap]
    try:
        if len(bestilt) > len(calls):
            import sys

            vej = (
                "lokal"
                if sys._getframe(1).f_code.co_name == "_execute_local_tool_calls"
                else "server"
            )
            event_bus.publish(
                "tool.batch_truncated",
                {
                    "run_id": run_id or "",
                    "vej": vej,
                    "requested": len(bestilt),
                    "admitted": len(calls),
                    "cap": cap,
                    "dropped": [
                        str((tc.get("function") or {}).get("name") or "")
                        for tc in bestilt[len(calls):]
                    ],
                },
            )
    except Exception:  # telemetri er additiv; en måling må aldrig koste en eksekvering
        logger.debug("kunne ikke rapportere bestilte kald", exc_info=True)
    return calls


def _afbrudt_foer_dispatch_resultat(name: str, arguments: dict, call_id: str) -> dict[str, object]:
    """Ærligt resultat for et kald der blev stoppet FØR dispatch inde i bølgen."""
    besked = (
        "[stoppet] Kørslen blev afbrudt før kaldet blev dispatchet. "
        "Det har ingen sideeffekt."
    )
    return {
        "tool_name": str(name or ""),
        "arguments": dict(arguments or {}),
        "result": {"status": "cancelled", "defer_reason": "stopped", "error": besked},
        "result_text": besked,
        "result_text_full": besked,
        "status": "cancelled",
        "cancelled_before_dispatch": True,
        "call_id": str(call_id or ""),
    }


def _execute_simple_tool_calls(
    tool_calls: list[dict],
    *,
    force: bool = False,
    run_id: str | None = None,
    session_id: str | None = None,
    user_message: str = "",
    user_present: bool = True,
    output_buffer=None,
    er_afbrudt=None,
    on_dispatch=None,
    prepared=None,
) -> list[dict[str, object]]:
    """Execute native tool_calls directly via simple_tools. Returns results.

    When *force* is True (autonomous runs), use ``execute_tool_force`` which
    bypasses the approval gate (blocked commands are still blocked).

    Pre-execution gates (veto + decision) run BEFORE each tool call. If either
    gate blocks, the tool is replaced with a gate-blocked result. Read-only rounds
    may run concurrently (mode-gated, default off) — see module docstring.
    """
    from core.services.visible_runs import get_visible_run_controller, _MAX_CAPABILITIES_PER_TURN
    from core.tools.simple_tools import execute_tool, execute_tool_force, format_tool_result_for_model
    from core.services.tool_concurrency import parallel_groups, concurrency_mode, _MAX_CONCURRENCY
    from core.services.parallel_shell_reads import checked_groups, group_shell_reads, isolated_read

    _exec = execute_tool_force if force else execute_tool
    from core.services.tool_execution_trace import (
        bind_execution, mark_approval_wait, mark_dispatch, mark_execution_complete,
    )

    def _invoke(token, tool_use_id: str):
        with bind_execution(
            tool_use_id,
            output_buffer,
            run_id=str(run_id or ""),
            session_id=str(session_id or ""),
            tool_name=str(token["name"]),
        ):
            if on_dispatch is not None and tool_use_id:
                try:
                    _disp_ok = on_dispatch(tool_use_id)
                except Exception as _dexc:
                    logger.warning(
                        "on_dispatch fejlede for %s — kaldet udfoeres IKKE (fail-closed): %s",
                        tool_use_id, _dexc,
                    )
                    return {
                        "status": "blocked",
                        "block_reason": "dispatch_record_failed",
                        "not_dispatched": True,
                        "error": (
                            "[ikke koert — dispatch kunne ikke bogfoeres] "
                            "Kaldet blev IKKE sendt til vaerktoejet og har ingen sideeffekt."
                        ),
                    }
                if _disp_ok is False:
                    logger.warning(
                        "on_dispatch afviste bogfoering for %s — kaldet udfoeres IKKE (fail-closed)",
                        tool_use_id,
                    )
                    return {
                        "status": "blocked",
                        "block_reason": "dispatch_record_failed",
                        "not_dispatched": True,
                        "error": (
                            "[ikke koert — dispatch kunne ikke bogfoeres] "
                            "Kaldet blev IKKE sendt til vaerktoejet og har ingen sideeffekt."
                        ),
                    }
            mark_dispatch(tool_use_id)
            try:
                raw = _exec(token["name"], token["arguments"])
            except BaseException:
                mark_execution_complete(tool_use_id)
                raise
            # approval_needed is only the gate decision. The measured
            # execution remains open until the owner-approved call actually
            # runs through execute_approved_tool.
            if not (isinstance(raw, dict) and raw.get("status") == "approval_needed"):
                mark_execution_complete(tool_use_id)
            else:
                mark_approval_wait(tool_use_id)
            return raw

    results: list[dict[str, object]] = []
    controller = get_visible_run_controller(run_id) if run_id else None
    calls = _snit_og_rapporter(tool_calls, cap=_effektiv_boelge_cap(), run_id=run_id)
    round_seen: set[str] = set()

    # ── Checkpoint foer en redigeringsrunde (6/9-2026) ────────────────────
    # Ét foto af arbejdstraeet foer runden, saa en daarlig runde kan rulles
    # tilbage SAMLET — ikke rettelse for rettelse. Automatisk, fordi et
    # checkpoint man skal huske at tage er et checkpoint man ikke har.
    # `git stash create` roerer hverken HEAD, index eller stash-listen, saa
    # det kan ikke forurene hans historik. Rent traae → no-op.
    _tag_checkpoint_hvis_redigering(calls, session_id)

    _groups: list[list[int]] = []
    try:
        _mode = concurrency_mode()
        _groups = parallel_groups(calls, mode=_mode)
        if _mode == "on":
            _groups = group_shell_reads(calls, _groups, session_id or "")
    except Exception:
        _groups = []
    _has_parallel = any(len(g) >= 2 for g in _groups)

    if not _has_parallel:
        # ── Sequential path (default; behaviour-identical to pre-Part-C) ──
        if prepared is not None:
            _prep_plan, _prep_ctrl = prepared
            if _prep_ctrl is not None:
                controller = _prep_ctrl
            _seq_items = [
                (kind, payload, str(cid or ""))
                for (kind, payload, cid) in _prep_plan
            ]
        else:
            _seq_items = []
            for tc in calls:
                _cid_tc = str(tc.get("id") or "")
                kind, payload = _prepare_call(
                    tc, force=force, run_id=run_id, session_id=session_id,
                    user_message=user_message, controller=controller, round_seen=round_seen,
                    user_present=user_present, call_id=_cid_tc)
                _seq_items.append((kind, payload, _cid_tc))
        for kind, payload, _cid_seq in _seq_items:
            if kind == "skip":
                continue
            if kind == "result":
                results.append(payload)
                continue
            # Stop tjekkes FØR hver enkelt dispatch inde i bølgen (Trin 2).
            if er_afbrudt is not None and er_afbrudt():
                results.append(_afbrudt_foer_dispatch_resultat(
                    payload["name"], payload["arguments"], _cid_seq,
                ))
                continue
            # Exact per-call file snapshot for the message's Undo button.
            # Snapshot failures must never block the tool itself.
            undo_before = None
            try:
                from core.undo.message_edits import capture_before
                undo_before = capture_before(session_id, _cid_seq,
                                             payload["name"], payload["arguments"])
            except Exception:
                logger.warning("edit_message_undo: before-snapshot failed", exc_info=True)
            raw = _invoke(payload, _cid_seq)
            if undo_before is not None:
                try:
                    from core.undo.message_edits import capture_after
                    capture_after(undo_before, raw)
                except Exception:
                    logger.warning("edit_message_undo: after-snapshot failed", exc_info=True)
            results.append(_finalize_call(payload, raw, controller=controller,
                                          exec_fmt=format_tool_result_for_model))
        return results

    # ── Mixed path: pool pr. kald (DSH-modellen) ──
    # Forberedelse sker fortsat single-thread i afgivelsesrækkefølge. Derefter
    # grupperer parallel_groups runden: sammenhængende rene læsere deler én
    # pool, og et eksklusivt kald er kun en barriere for sig selv — det stopper
    # ikke læserne der kommer efter det.
    plan: list[tuple[int, str, object]] = []
    if prepared is not None:
        _prep_plan, _prep_ctrl = prepared
        if _prep_ctrl is not None:
            controller = _prep_ctrl
        for idx, (kind, payload, _cid_p) in enumerate(_prep_plan):
            plan.append((idx, kind, payload))
    else:
        for idx, tc in enumerate(calls):
            kind, payload = _prepare_call(
                tc, force=force, run_id=run_id, session_id=session_id,
                user_message=user_message, controller=controller, round_seen=round_seen,
                user_present=user_present, call_id=str(tc.get("id") or ""))
            plan.append((idx, kind, payload))
    # Samme identitets-regel som i form 1: et short-circuit-resultat skal baere
    # sit EGET id, ikke det naeste kalds.
    for _idx, _kind, _payload in plan:
        if (_kind == "result" and isinstance(_payload, dict)
                and not _payload.get("call_id")):
            _payload["call_id"] = str(calls[_idx].get("id") or "")

    kind_by_idx = {idx: kind for (idx, kind, _payload) in plan}
    payload_by_idx = {idx: payload for (idx, _kind, payload) in plan}
    raw_by_idx: dict[int, dict] = {}
    cancelled_idxs: set[int] = set()
    parallel_pools = 0
    widest_pool = 0

    # Validate the actual prepared arguments again. An alias, gate or tool
    # adapter must never change a read into a concurrent write.
    for group in checked_groups(_groups, kind_by_idx, payload_by_idx, session_id or ""):
        run_idxs = [i for i in group if kind_by_idx.get(i) == "run"]
        if not run_idxs:
            continue
        if len(run_idxs) == 1:
            # Eksklusivt kald (eller en læser der stod alene): kør inline med
            # samme stop-tjek og undo-snapshot som den rene sekventielle vej.
            i = run_idxs[0]
            payload = payload_by_idx[i]
            cid = str(calls[i].get("id") or "")
            if er_afbrudt is not None and er_afbrudt():
                cancelled_idxs.add(i)
                continue
            undo_before = None
            try:
                from core.undo.message_edits import capture_before
                undo_before = capture_before(session_id, cid,
                                             payload["name"], payload["arguments"])
            except Exception:
                logger.warning("edit_message_undo: before-snapshot failed", exc_info=True)
            raw_by_idx[i] = _invoke(payload, cid)
            if undo_before is not None:
                try:
                    from core.undo.message_edits import capture_after
                    capture_after(undo_before, raw_by_idx[i])
                except Exception:
                    logger.warning("edit_message_undo: after-snapshot failed", exc_info=True)
            continue

        parallel_pools += 1
        widest_pool = max(widest_pool, len(run_idxs))
        with ThreadPoolExecutor(max_workers=min(_MAX_CONCURRENCY, len(run_idxs))) as pool:
            fut_to_idx = {}
            for i in run_idxs:
                if er_afbrudt is not None and er_afbrudt():
                    cancelled_idxs.add(i)
                    continue
                # Per-task ContextVar snapshot: this thread already runs inside
                # _ctx_for_agentic_exec (correct role/scope/override). copy_context()
                # per task so each worker re-enters its OWN copy — a single Context
                # cannot be .run() concurrently from multiple threads.
                ctx_i = copy_context()
                tool_use_id = str(calls[i].get("id") or "")
                token = payload_by_idx[i]
                if token["name"] == "bash" and i != run_idxs[-1]:
                    # The last read retains the persistent session's final cwd.
                    ctx_i.run(isolated_read.set, token["arguments"]["command"])
                fut = pool.submit(ctx_i.run, _invoke, token, tool_use_id)
                fut_to_idx[fut] = i
            for fut in as_completed(fut_to_idx):
                i = fut_to_idx[fut]
                try:
                    raw_by_idx[i] = fut.result()
                except Exception as exc:
                    raw_by_idx[i] = {"status": "error", "message": str(exc)}

    # Finalize in emission order (single-thread) → deterministic result list.
    for (idx, kind, payload) in plan:
        if kind == "skip":
            continue
        if kind == "result":
            results.append(payload)
            continue
        if idx in cancelled_idxs:
            results.append(_afbrudt_foer_dispatch_resultat(
                payload["name"], payload["arguments"], str(calls[idx].get("id") or ""),
            ))
            continue
        raw = raw_by_idx.get(idx) or {"status": "error", "message": "no result"}
        results.append(_finalize_call(payload, raw, controller=controller,
                                      exec_fmt=format_tool_result_for_model))
    # Observability: how often / how wide concurrency fired.
    try:
        from core.services import central_timeseries as _cts_conc
        _cts_conc.record("tool", "concurrency", float(parallel_pools),
                         meta={"run_id": run_id, "n": parallel_pools,
                               "cap": _MAX_CONCURRENCY, "widest": widest_pool})
    except Exception:  # event-publicering er telemetri
        pass
    return results


def _execute_local_tool_calls(
    tool_calls: list[dict],
    *,
    force: bool = False,
    run_id: str | None = None,
    session_id: str | None = None,
    user_message: str = "",
    user_present: bool = True,
    prepared=None,
) -> list[dict[str, object]]:
    """Path B (local_tool_exec) executor — server-owned transcript, CLIENT-side run.

    Byte-identical 5-key result shape as ``_execute_simple_tool_calls`` (tool_name,
    arguments, result, result_text, status). Reuses ``_prepare_call`` / ``_finalize_call``
    verbatim; ONLY the invocation step differs — instead of calling simple_tools
    server-side, it waits on ``local_tool_broker`` for the jarvis-code client to run the
    tool locally and POST the result back to ``/chat/tool_results``.

    Contract with the caller (``run_tool_batch``): every tool_call has already been
    ``local_tool_broker.register(...)``'d and emitted to the client BEFORE this runs, so
    the ``collect_results`` wait here is race-safe (register precedes wait).

    Phase-1 prep (dedup/cache/commit-gate) is identical to the server path. Only calls
    whose prep returns kind=="run" are collected from the broker; short-circuit results
    (dedup/cache/gate) fold in with no client roundtrip.
    """
    from core.services.visible_runs import get_visible_run_controller, _MAX_CAPABILITIES_PER_TURN
    from core.tools.simple_tools import format_tool_result_for_model
    from core.services import local_tool_broker

    results: list[dict[str, object]] = []
    if prepared is not None:
        # Gates er allerede afgjort FØR annonceringen (fase 3, 7/12-2026). At
        # køre prepare igen ville koste dobbelt og — værre — kunne svare
        # anderledes end det klienten blev annonceret med, fordi dedup- og
        # cache-tilstanden har flyttet sig. Det er netop den divergens der
        # fjernes ved at afgøre gates én gang, før dispatch.
        plan, controller = prepared
    else:
        controller = get_visible_run_controller(run_id) if run_id else None
        calls = _snit_og_rapporter(tool_calls, cap=_effektiv_boelge_cap(), run_id=run_id)
        round_seen: set[str] = set()
        # Phase 1: prep every call (single-thread, in order).
        plan = []
        for tc in calls:
            call_id = str(tc.get("id") or "")
            kind, payload = _prepare_call(
                tc, force=force, run_id=run_id, session_id=session_id,
                user_message=user_message, controller=controller, round_seen=round_seen,
                user_present=user_present, call_id=str(tc.get("id") or ""))
            plan.append((kind, payload, call_id))

    # Gather run-calls' call_ids so the broker wait happens as one batch
    # (client runs them concurrently).
    run_call_ids: list[str] = [cid for kind, _p, cid in plan if kind == "run"]

    collected: dict[str, tuple[str | None, bool, str]] = {}
    if run_call_ids:
        collected = local_tool_broker.collect_results(run_call_ids)

    for kind, payload, call_id in plan:
        if kind == "skip":
            continue
        if kind == "result":
            results.append(payload)
            continue
        # kind == "run": fold in the client's local result via the broker.
        # Brokerens svar baerer nu HVORDAN kaldet sluttede (fase 3, 7/12-2026):
        # timeout, disconnect og ukendt id er ikke en klient-rapporteret fejl —
        # vi ved ikke om klienten koerte kaldet. Bagudkompat: en 2-tuple laeses
        # som foer, saa en aeldre broker ikke braekker forbruget.
        _svar = collected.get(call_id, (None, True, "unknown_id"))
        if len(_svar) == 3:
            result_text, is_error, _kind = _svar
        else:  # pragma: no cover - aeldre broker uden kind
            result_text, is_error = _svar
            _kind = "error" if is_error else "ok"
        if _kind in {"timeout", "disconnected", "unknown_id"}:
            _hvad = {
                "timeout": ("Kaldet blev dispatchet til klienten, men intet "
                            "resultat kom tilbage."),
                "disconnected": ("Klienten forsvandt (disconnect) efter "
                                 "dispatch."),
                "unknown_id": ("Kaldet blev aldrig registeret hos brokeren — "
                               "det naaede ikke klienten."),
            }[_kind]
            raw: dict = {"status": "unknown_outcome", "outcome_unknown": True,
                         "outcome_state": "unknown_outcome",
                         "outcome_kind": _kind, "retry_safe": False,
                         "dispatched": True,
                         "error": (f"[ukendt udfald] {_hvad} Det KAN vaere "
                                   "udfoert. Gentag ikke en mutation — "
                                   "undersoeg tilstanden foerst.")}
        elif _kind == "partial":
            raw = {
                "status": "partial",
                "outcome_state": "partial",
                "partial_effect": True,
                "outcome_kind": "partial",
                "retry_safe": False,
                "dispatched": True,
                "error": (
                    f"{result_text or ''}\n\n[delvist udfald] Klienten "
                    "rapporterede delvis gennemfoerelse efter dispatch. "
                    "Undersoeg tilstanden foer genudfoerelse."
                ).strip(),
            }
        elif _kind == "unknown_outcome":
            raw = {
                "status": "unknown_outcome",
                "outcome_unknown": True,
                "outcome_state": "unknown_outcome",
                "outcome_kind": "unknown_outcome",
                "retry_safe": False,
                "dispatched": True,
                "error": (
                    f"{result_text or ''}\n\n[ukendt udfald] Klienten "
                    "rapporterede ukendt udfald efter dispatch. Det KAN vaere "
                    "udfoert — undersoeg tilstanden foerst."
                ).strip(),
            }
        elif result_text is None:
            # DISPATCHET UDEN SVAR ER IKKE «IKKE KØRT» (fase 3, 7/12-2026).
            #
            # Kaldet blev sendt til klienten som en eksekverbar ordre. At der
            # ikke kom et resultat tilbage betyder at udfaldet er UKENDT — ikke
            # at det ikke skete. For en mutation er forskellen afgørende: at
            # kalde det en fejl inviterer til et retry oven på en mulig
            # mutation, og to mutationer er værre end en manglende viden.
            raw: dict = {"status": "unknown_outcome", "outcome_unknown": True,
                         "outcome_state": "unknown_outcome",
                         "retry_safe": False, "dispatched": True,
                         "error": ("[ukendt udfald] Kaldet blev dispatchet til "
                                   "klienten, men intet resultat kom tilbage. Det "
                                   "KAN være udført. Gentag ikke en mutation — "
                                   "undersøg tilstanden først.")}
        elif is_error:
            # EN KLIENT-RAPPORTERET FEJL ER IKKE BEVIS FOR INGEN VIRKNING
            # (Bjørn 7/12-2026). Klienten har set en fejl — men den kan være
            # opstået EFTER en delvis virkning. Kun et værktøj der beviseligt
            # er read_only kan kaldes «fejlet med dokumenteret udfald» og
            # dermed gentages automatisk.
            from core.services.execution_outcome import (
                PARTIAL as _UD_PARTIAL,
                klassificér as _klassificér_udfald,
            )
            _u = _klassificér_udfald(
                tool_name=str((payload or {}).get("name") or ""),
                status="error", dispatched=True, client_reported_error=True,
                arguments=(payload or {}).get("arguments")
                if isinstance((payload or {}).get("arguments"), dict) else None,
            )
            raw = {"status": "error", "error": result_text,
                   "outcome_state": _u.tilstand, "outcome_reason": _u.grund,
                   "retry_safe": _u.sikkert_at_gentage,
                   "dispatched": True}
            if _u.tilstand == _UD_PARTIAL:
                raw["partial_effect"] = True
                raw["error"] = (
                    f"{result_text}\n\n[delvist udfald] Kaldet fejlede EFTER "
                    "dispatch og kan have efterladt en delvis virkning. "
                    "Undersøg tilstanden før du prøver igen."
                )
        else:
            # Success: the client's verbatim output text. format_tool_result_for_model
            # reads the "text" key for a non-error status → renders it as-is.
            raw = {"status": "ok", "text": result_text}
        results.append(_finalize_call(payload, raw, controller=controller,
                                      exec_fmt=format_tool_result_for_model))
    return results
