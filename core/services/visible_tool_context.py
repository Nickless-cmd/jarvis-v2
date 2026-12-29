"""Visible batch context and presence."""
from __future__ import annotations


def _bruger_til_stede(run) -> bool:
    """Er der et menneske i den anden ende af den her tur?

    ## Hvorfor ikke bare `not run.autonomous`

    Det var svaret indtil nu, og det virker — men kun ved et sammentræf.
    Enhver system-startet tur går I DAG gennem `start_autonomous_run`, som
    sætter flaget. Den dag én ikke gør, vender kategorifejlen tilbage: 105
    blokerede rækker hvor «brugerens besked» i virkeligheden var «Du er i en
    drømmetilstand…» eller «Du bad dig selv: …», fodret ind i en detektor
    bygget til at læse BRUGERENS frustration.

    `origin` navngiver egenskaben direkte i stedet for at hvile på en
    korrelation. Vokabularet er `autonomous_sessions.ORIGINS`, og værdien blev
    allerede beregnet til at route sessionen — den landede bare ikke på
    kørslen før nu.

    Flaget beholdes som faldback for kørsler uden en oprindelse, så adfærden er
    uændret for alt der ikke sætter den.
    """
    # TILSTEDEVÆRELSE FØRST (19/10-2026). Kategorien blev tidligere afgjort af
    # `origin`: enhver kendt system-oprindelse betød «intet menneske». Det er
    # forkert for en vækning, der lander i Bjørns egen samtale — dér ER der et
    # menneske, og præmissen «ingen bruger til stede» var netop falsk i det
    # tilfælde funktionen blev bygget til.
    #
    # Spørgsmålet stilles nu til SESSIONEN, via samme definition som
    # værktøjspolitikken bruger (`presence_for_run`), så de to ikke kan svare
    # forskelligt. Kørslen sætter svaret i konteksten ved start — det er den
    # billige vej, og oprindelsen er kun faldback.
    try:
        from core.services.run_autonomy_context import user_present as _ctx_present
    except Exception:  # kørslen kan mangle konteksten — faldback nedenfor
        _ctx_present = None
    if _ctx_present is not None and _ctx_present():
        return True
    try:
        from core.tools.autonomous_tool_policy import presence_for_run
    except Exception:  # politik-modulet må ikke kunne vælte en tur
        presence_for_run = None
    if presence_for_run is not None and presence_for_run(run):
        return True
    try:
        from core.services.autonomous_sessions import ORIGINS
    except Exception:  # uden vokabularet falder vi tilbage til flaget
        ORIGINS = ()
    o = str(getattr(run, "origin", "") or "").strip().lower()
    if o in ORIGINS:
        return False          # en kendt system-oprindelse: intet menneske
    return not bool(getattr(run, "autonomous", False))


def _etabler_kontekst(run, tool_scope: str, *, local: bool) -> list[tuple[object, object]]:
    """Etablér identitet, scope, execution-world og load-bearing ContextVars.

    Skal kaldes FØR `prepare_round`, `_operations_kontekst` og reservation —
    ellers kan `chat_scope_gate`, `workspace_context` og `run_autonomy_context`
    se forældet eller tom kontekst (fx no-op `chat_scope_gate` for `owner`).
    Returnerer reset-par til oprydning i `finally`.
    """
    tokens: list[tuple[object, object]] = []
    if tool_scope:
        try:
            from core.tools.tool_scoping import (
                reset_tool_scope as _reset_scope,
                set_tool_scope as _reassert_scope,
            )
        except ImportError:  # scoping-modulet er valgfrit; uden det er der intet at gendanne
            pass
        else:
            tokens.append((_reset_scope, _reassert_scope(tool_scope)))
    try:
        from core.tools.tool_scoping import (
            reset_local_exec as _reset_local,
            set_local_exec as _set_local,
        )
    except ImportError:  # samme modul som ovenfor; en importfejl maa ikke vaelte eksekveringen
        pass
    else:
        tokens.append((_reset_local, _set_local(bool(local))))
    try:
        from core.identity.workspace_context import (
            _current_state as _ws_state_var,
            set_session_id as _set_sid,
        )
    except ImportError:  # workspace-konteksten er ikke monteret i alle koerselsformer
        pass
    else:
        if getattr(run, "session_id", ""):
            tokens.append((_ws_state_var.reset, _set_sid(run.session_id)))
    try:
        from core.services.run_autonomy_context import set_run_identity as _set_rid
    except ImportError:  # autonomi-konteksten er valgfri for denne vej
        pass
    else:
        _set_rid(run.run_id, getattr(run, "origin", ""))
    try:
        from core.services import override_store as _ovs
    except ImportError:  # override-store er en sidegren; uden den er der intet at forny
        pass
    else:
        if getattr(run, "session_id", "") and _ovs.is_active(run.session_id):
            _ovs.touch(run.session_id)
    return tokens


def _nulstil_kontekst(tokens: list[tuple[object, object]]) -> None:
    """Rul ContextVar-tokens tilbage i omvendt rækkefølge (sikker i async-gen)."""
    for reset_fn, tok in reversed(tokens):
        try:
            reset_fn(tok)
        except Exception:  # et token kan vaere ryddet af en anden context; reset maa ikke kaste i finally
            pass
