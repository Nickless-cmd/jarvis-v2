"""`vis_widget` — en interaktiv flade i traaden, i en sandkasse.

Trin 3 af «visuelle svar» (Bjoern 6/10-2026: «tag 1 og 2 og 3»).

**HTML'en rejser som en VEDHAEFTNING, ikke i vaerktoejs-resultatet.** Et
resultat afkortes (`block.resultAfkortet` i desk, og hele
[[project_tool_result_history_bloat]]), saa en widget leveret i et resultat
ville blive skaaret midt over og rendere en halv side. Lige saa vigtigt: HTML
i resultatet ville lande i transkriptet og dermed i hver efterfoelgende prompt
— en widget paa 100 KB ville koste den plads i alle senere ture. Som
vedhaeftning roerer den aldrig historikken.

Leveringen er `graf_tools`/pollinations-moenstret ordret, inklusive
`tool_use_id`-ankeret der bestemmer hvor i traaden fladen lander.

Sikkerheden ligger i TO lag, og ingen af dem er en saniteringsliste:
`widget_dokument.pak` giver dokumentet en CSP der naegter alt netvaerk, og
klienten renderer det i en sandkasse med ugennemsigtig origin. Se modulets
docstring dér for hvorfor husets «aldrig model-HTML»-regel kan vige her.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

logger = logging.getLogger(__name__)

_WIDGET_REL = "generated/widgets"


def _widget_dir() -> Path:
    from core.runtime.workspace_paths import shared_dir
    return shared_dir() / _WIDGET_REL


def _plads_markoer(attachment_id: str) -> str:
    """Markøren der bestemmer hvor fladen står i slutsvaret.

    Formen er valgt så den er nem at skrive i prosa og umulig at forveksle med
    markdown: `⟦flade:<attachment_id>⟧`. Læses af `_monter_paa_plads` i
    `visible_runs_outcomes`, som splitter tekstblokken og sætter fladen dér.
    """
    return f"⟦flade:{attachment_id}⟧"


def _exec_vis_widget(args: dict[str, Any]) -> dict[str, Any]:
    """Pak, gem og laeg widget'en i traaden. Kaster aldrig."""
    from core.services.agentic_checkpoints import _unclassified_checkpoint_restricted
    if _unclassified_checkpoint_restricted():
        return {'status': 'error', 'retryable': False,
                'error': 'Widgetten kan ikke vises sikkert i denne tilstand.'}
    from core.services.widget_dokument import WidgetFejl, pak

    # Destinationen afgoeres FOER der pakkes eller skrives (8/12-2026, Bjoern).
    # Maalt: rutiner kaldte vaerktoejet 3 gange i doegnet i tolv dage, og hver
    # gang blev HTML-filen skrevet FOER det blev opdaget at der ikke var nogen
    # traad at vise den i — filen laa tilbage som en foraeldroes fil. Uden en
    # autoriseret destination findes der ingen visning, saa svaret skal vaere
    # struktureret og IKKE-retrybart: et forsoeg mere giver praecis samme svar.
    from core.services.session_context_resolve import aktiv_session_id

    if not aktiv_session_id("").strip():
        return {
            "status": "error",
            "retryable": False,
            "error": ("der er ingen aktiv samtale at vise fladen i (fx et baggrundsrun "
                      "eller en rutine) — skriv indholdet som tekst i svaret i stedet"),
        }

    titel = str(args.get("titel") or "").strip()

    # Autoritativ datahydrering (8/12-2026, Bjoern): data bindes gennem den
    # SAMME port som native flader bruger — FOER pakning, ikke i klienten.
    # Det er mekanisme 1: et snapshot. `{ref:<tool_use_id>.<sti>}` og
    # `{#each}`/`{#if}` udfoldes her, og resultatet rejser som JSON i et
    # ikke-eksekverbart script-tag. En HTML-streng i et tool-resultat bliver
    # dermed en HTML-streng i et objekt — aldrig markup i dokumentet.
    #
    # Fejler bindingen, afvises fladen. En widget der tegner med en reference
    # der ikke blev løst, ville vise et tal fra en anden kilde end den påstaaede.
    # Run-id'et høres UDEN FOR begge grene (9/12-2026, GPT-review): det blev
    # kun sat når `data` var givet, men live-grenen nedenfor bruger det til at
    # udlede instansen. En flade med `live` og uden `data` gav derfor
    # UnboundLocalError — og det er den hyppigste kombination for en tabel der
    # følger en kilde.
    run_id = str(args.get("_runtime_turn_id") or args.get("_runtime_run_id") or "")

    data = args.get("data")
    if data is not None:
        from core.services.jarvis_ui_guard import _bind_indhold

        try:
            raa_data = json.dumps(data, ensure_ascii=False)
        except (TypeError, ValueError) as exc:  # data er modellens argument: en fejl her er en dårlig bestilling, ikke en brækket server — svar den tilbage
            return {"status": "error", "retryable": False,
                    "error": f"data kunne ikke goeres til JSON: {str(exc)[:120]}"}
        bundet, bind_fejl = _bind_indhold(raa_data, tool_results=None, run_id=run_id)
        if bind_fejl:
            return {"status": "error", "retryable": False,
                    "error": ("data kunne ikke bindes til sin autoritative kilde: "
                              + "; ".join(bind_fejl[:3]))}
        try:
            data = json.loads(bundet)
        except ValueError as exc:  # porten garanterer gyldig JSON; sker det alligevel skal fladen afvises, ikke tegne med halv data
            return {"status": "error", "retryable": False,
                    "error": f"den bundne data er ikke gyldig JSON: {str(exc)[:120]}"}

    # Den levende bro (8/12-2026, Bjoern). Kilden er et SYMBOL fra en whitelist,
    # ikke en adresse: klienten ejer forbindelsen, og en widget maa ikke kunne
    # pege den mod noget serveren ikke har autoriseret.
    #
    # Adskillelsen holdes bevidst: `data` er det autoritative SNAPSHOT (bundet
    # her, frosset ved pakning), `live` er en KANAL der senere kan bringe nye
    # data — og widget'ens egen JS er den lokale brugerstate. Tre mekanismer,
    # tre kilder, og ingen af dem overskriver de to andre.
    live_ud: dict[str, Any] | None = None
    live = args.get("live")
    if live is not None:
        from core.services.widget_dokument import LIVE_KILDER, LIVE_STALE_EFTER_S

        if not isinstance(live, dict):
            return {"status": "error", "retryable": False,
                    "error": "live skal vaere et objekt med feltet 'kilde'"}
        kilde = str(live.get("kilde") or "").strip()
        if kilde not in LIVE_KILDER:
            return {"status": "error", "retryable": False,
                    "error": (f"ukendt live-kilde «{kilde}» — kendte: "
                              + ", ".join(sorted(LIVE_KILDER)))}
        from core.services.widget_live_authority import enabled as live_scope_enabled
        if live_scope_enabled() and kilde != "system":
            return {"status": "error", "retryable": False,
                    "error": "Live-kilden er ikke tilgængelig med sikker scope."}
        try:
            stale = int(live.get("stale_efter_s") or LIVE_STALE_EFTER_S)
        except (TypeError, ValueError):
            stale = LIVE_STALE_EFTER_S
        # One instance per delivered document, even for identical HTML in one
        # run. This is correlation isolation, not an authorization credential.
        _instans = uuid4().hex
        live_ud = {
            "kilde": kilde,
            "stale_efter_s": max(5, min(300, stale)),
            "instans": _instans,
        }

    try:
        dokument = pak(str(args.get("html") or ""), titel=titel, data=data, live=live_ud)
    except WidgetFejl as exc:
        # Beskeden siger HVAD der er galt (tom, for stor, helt dokument), saa
        # han kan rette uden at braende en runde paa at gaette.
        return {"status": "error", "error": str(exc)}
    except Exception as exc:  # uventet → sig det, vaelt ikke turen
        logger.warning("vis_widget: kunne ikke pakke dokumentet", exc_info=True)
        return {"status": "error", "error": f"kunne ikke pakke widget'en: {str(exc)[:120]}"}

    raa = dokument.encode("utf-8")
    try:
        mappe = _widget_dir()
        mappe.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
        sti = mappe / f"widget-{stamp}.html"
        sti.write_bytes(raa)
    except Exception as exc:
        logger.warning("vis_widget: kunne ikke skrive filen", exc_info=True)
        return {"status": "error", "error": f"kunne ikke gemme widget'en: {str(exc)[:120]}"}

    attachment_id = ""
    try:
        from core.services.attachment_service import register_generated_media
        attachment_id = register_generated_media(
            local_path=str(sti), mime_type="text/html",
        )
    except Exception:  # filen findes; en manglende registrering taber den ikke
        logger.warning("vis_widget: kunne ikke registrere vedhaeftningen", exc_info=True)
        attachment_id = ""

    if not attachment_id:
        # UDEN et attachment_id kan ingen klient hente dokumentet, og en post
        # paa turen ville love en flade der ikke kan vises.
        #
        # Beskeden skal sige HVAD der er galt, ikke bede om et forsoeg mere.
        # Målt 19/11-2026: et baggrundsrun (morgenbriefen) kaldte dette
        # vaerktoej 16 gange i traek, fordi beskeden sagde «proev igen» om en
        # aarsag der er strukturel — uden en samtale findes der ingen traad at
        # saette fladen i. Et forsoeg mere giver praecis samme svar.
        return {"status": "error",
                "retryable": False,
                "error": "widget'en blev gemt, men kunne ikke registreres som vedhaeftning "
                         "— den kan derfor ikke vises her",
                "path": str(sti)}

    if live_ud:
        from core.services.widget_live_authority import enabled, register
        if enabled():
            try:
                from core.identity.workspace_context import current_workspace_name
                register(live_ud["instans"], live_ud["kilde"], attachment_id,
                         aktiv_session_id(), current_workspace_name())
            except Exception:
                logger.warning("vis_widget: live-binding kunne ikke gemmes", exc_info=True)
                return {"status": "error", "retryable": False,
                        "error": "Live-fladen kunne ikke bindes sikkert."}

    try:
        from core.services.published_files import note as _note
        _note(
            str(args.get("_runtime_turn_id") or args.get("_runtime_run_id") or ""),
            filename=sti.name,
            mime_type="text/html",
            size_bytes=len(raa),
            attachment_id=attachment_id,
            # Ankeret. Uden det lander fladen bagest, efter prosaen.
            tool_use_id=str(args.get("_runtime_tool_use_id") or ""),
        )
    except Exception:
        logger.warning("vis_widget: kunne ikke laegge posten paa turen", exc_info=True)

    try:
        from core.services.flade_adoption import noter_widget as _noter_widget
        _noter_widget(titel=str(args.get("titel") or ""))
    except Exception:  # noqa: BLE001 — en måling må ikke røre widgetten
        logger.debug("vis_widget: kunne ikke tælle widget", exc_info=True)

    return {
        "status": "ok",
        # Teksten er til HAM: fladen ER vist, saa han skal ikke gengive dens
        # indhold i prosa bagefter.
        "text": (f"Widget'en{' «' + titel + '»' if titel else ''} er vist i traaden "
                 f"({len(raa)} bytes). Skriv kun det den ikke selv siger. "
                 f"Vil du bestemme HVOR den staar i slutsvaret, skriv "
                 f"«{_plads_markoer(attachment_id)}» paa sin egen linje dér."),
        "path": str(sti),
        "bytes": len(raa),
        "attachment_id": attachment_id,
        # Placeringsmarkoeren (9/12-2026, Bjoern). Fladen monteres dér hvor
        # den skrives i slutsvaret — se `_monter_paa_plads` i
        # `visible_runs_outcomes`. Uden markoeren falder den tilbage til sit
        # vaerktoejsanker, saa en flade aldrig kan forsvinde.
        "plads": _plads_markoer(attachment_id),
    }


WIDGET_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "vis_widget",
            "description": (
                "Show an interactive surface inline in the thread — a table you can sort, a "
                "small calculator, a legend, a layout sketch. Pass an HTML FRAGMENT (no "
                "<html>/<head>): the server wraps it in a document with a strict policy and "
                "the client renders it sandboxed, with no network access. Inline <style> and "
                "<script> work; images and fonts must be data: URIs. Max 256 KB. "
                "The widget can speak back ONCE in a while: call jarvis.sendPrompt('text') from "
                "inside it and that text is sent as a message — PREFIXED with a visible marker "
                "saying it came from the widget, never as Bjørn's own words. At most 5 per widget "
                "and one every 2 seconds, so build it around a click, not a loop. "
                "For a plain chart use vis_graf instead — it is lighter and works everywhere."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "html": {
                        "type": "string",
                        "description": (
                            "HTML fragment. Inline style/script allowed. No network: no "
                            "external src/href, no fetch. Use data: URIs for images."
                        ),
                    },
                    "titel": {
                        "type": "string",
                        "description": "Short title shown as the document title.",
                    },
                    "data": {
                        "type": "object",
                        "description": (
                            "Authoritative data for the surface, handed over as DATA — never "
                            "interpolated into your HTML. It arrives in the document as "
                            "JSON in a non-executable script tag; read it with "
                            "JSON.parse(document.getElementById('jarvis-data').textContent). "
                            "A string value may reference a tool result from THIS turn with "
                            "{ref:<tool_use_id>.<path>} (path into the result: dotted for "
                            "keys, [N] for array indexes — e.g. {ref:tu_42.rows[0].count}). "
                            "References and {#each}/{/each} "
                            "and {#if}/{/if} blocks are resolved server-side before the "
                            "document is sealed; a reference that cannot be resolved is a "
                            "hard error, so the surface can never draw a number from a "
                            "source other than the one it claims. Resolved once: this is a "
                            "snapshot, not a live feed."
                        ),
                    },
                    "live": {
                        "type": "object",
                        "description": (
                            "Opt-in live channel for the surface. The CLIENT owns the "
                            "connection to the authorized source; the sandbox has no network. "
                            "The widget subscribes with jarvis.live.abonner(cb) and receives "
                            "{stale, revision, data, kilde} — data is an OBJECT, never code. "
                            "Revision rises only when the data actually changed, so a delayed "
                            "frame can never overwrite a newer one. When no update has arrived "
                            "for stale_efter_s the callback fires with stale:true and the "
                            "document gets data-jarvis-stale='1' so you can SHOW that it is old "
                            "instead of looking live. This is NOT the snapshot: `data` is the "
                            "authoritative snapshot frozen at pack time; `live` is a channel "
                            "that may bring new data later; your own JS is local user state. "
                            "No model call happens on an update. "
                            "Example: {\"kilde\": \"system\", \"stale_efter_s\": 20}"
                        ),
                        "properties": {
                            "kilde": {
                                "type": "string",
                                "description": (
                                    "Authorized source name (whitelist). Currently: system "
                                    "(load, memory, tool usage counters)."
                                ),
                            },
                            "stale_efter_s": {
                                "type": "integer",
                                "description": "Seconds without an update before the surface is marked stale. Default 20, clamped 5..300.",
                            },
                        },
                        "required": ["kilde"],
                    },
                },
                "required": ["html"],
            },
        },
    },
]
