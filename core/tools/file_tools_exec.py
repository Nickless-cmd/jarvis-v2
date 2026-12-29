"""Fil-tool executors (read_file / write_file / edit_file / read_tool_result /
read_self_docs) — udskilt fra simple_tools.py (Boy Scout-reglen, 2026-06-14).

Den naturlige sammenhængende enhed: de generiske fil-læse/skrive/redigér-tools.
Samtidig gjort encryption-aware (§16 Task 3.2) via workspace_crypto, så en members
egen workspace-fil læses/skrives korrekt når den er krypteret (.enc).

Deps der bor i simple_tools (MAX_READ_CHARS, _canonicalize_workspace_target,
classify_file_write) importeres LAZY inde i funktionerne (kald-tid), så der ikke
opstår import-cyklus ved modul-load. Re-eksporteres fra simple_tools for bagudkompat
(dispatch-dict + tests bruger simple_tools._exec_*).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from core.services.tool_result_store import get_tool_result
from core.services.self_critique_runtime import read_self_docs


def _ws_read_text(path: Path) -> str | None:
    """Læs encryption-aware (member .enc transparent). None hvis intet findes."""
    from core.services.workspace_crypto import read_text_for_path
    return read_text_for_path(path)


def _ws_write_text(path: Path, content: str) -> None:
    """Skriv encryption-aware (member → .enc når ENCRYPT_ON_WRITE on)."""
    from core.services.workspace_crypto import write_text_for_path
    write_text_for_path(path, content)


def _ws_path_exists(path: Path) -> bool:
    """Eksistens encryption-aware: plaintext eller member .enc."""
    if path.exists():
        return True
    from core.services.workspace_crypto import member_user_id_for_path
    return bool(member_user_id_for_path(path)) and Path(str(path) + ".enc").exists()


def _record_active_file(path: str, op: str, args: dict[str, Any]) -> None:
    """Live-highlight: notér at Jarvis (i brugerens kontekst) rører `path`, så
    desk-fil-træet kan markere filen live. Fail-open — må aldrig vælte tool-kaldet."""
    try:
        from core.services.active_file_store import set_active_file
        uid = str(args.get("_runtime_user_id") or args.get("_user_id") or "owner")
        set_active_file(uid, str(path), op)
    except Exception:
        pass


# ── Read-back: gør mutationen selv-bevisende (10. sep 2026) ────────────────
#
# Målt samme dag: R2 heed-rate 17–26%, median 27 minutter fra advarsel til
# første kig. Hintet fandtes ALLEREDE ("kør verify_file_contains") og flyttede
# intet — fordi et hint er en OPFORDRING. `edit_file` returnerede
# `{"status": "ok", "replacements": 1}`: en PÅSTAND fra værktøjet, ikke fra
# disken. Verifikation blev dermed en ekstra handling man skulle VÆLGE midt i
# en arbejdsgang — og den blev valgt fra, fordi næste skridt lå lige for.
#
# Fixet fjerner valget: resultatet bærer nu filstumpen omkring ændringen, læst
# tilbage fra disken EFTER skrivningen. Er diff'en ikke som ventet, ser man det
# i samme sekund man ellers ville have bygget videre på den. Samme flytning som
# `record_surface`-fixet: fjern løgnen ved kilden frem for at advare bagefter.
#
# BEMÆRK (bevidst): `text` er i bro_broker._LOCAL_ONLY_KEYS, så i code-mode
# bliver read-back'en holdt på brugerens maskine — rå filindhold krydser ikke
# (§17.3). Det er meningen; chat-lanen er der hvor heed-raten måles.
_READBACK_MAX_CHARS = 1200


def _safe_readback(path: Path) -> str | None:
    """Læs filen tilbage — selv-sikker. None = den kunne ikke læses.

    None er et SIGNAL, ikke en tavshed: en fil der ikke kan læses tilbage efter
    en skrivning er det stærkeste tegn på at noget er galt. Derfor får den sit
    eget svar i resultatet frem for bare at udelade read-back'en.
    """
    try:
        return _ws_read_text(path)
    except Exception:
        return None


def _disk_readback(
    path: Path, *, start_line: int, span: int = 0, mark: bool = True,
) -> str:
    """Nummereret udsnit af filen som den står på disken EFTER skrivningen.

    `start_line` (0-baseret) er hvor ændringen begynder, `span` hvor mange
    linjer den fylder; der vises ±2 linjer omkring, og de ændrede linjer
    markeres med » så diff'en kan læses direkte. Selv-sikker → "" hvis filen
    ikke kan læses: en read-back må aldrig kunne vælte det kald den beviser.
    """
    fresh = _safe_readback(path)
    if fresh is None:
        return ""
    lines = fresh.split("\n")
    lo = max(0, start_line - 2)
    hi = min(len(lines), start_line + span + 3)
    out: list[str] = []
    for i in range(lo, hi):
        changed = mark and start_line <= i <= start_line + span
        out.append(f"{'»' if changed else ' '}{i + 1:>5}| {lines[i]}")
    block = "\n".join(out)
    if len(block) > _READBACK_MAX_CHARS:
        block = block[:_READBACK_MAX_CHARS] + "\n… (afkortet)"
    return block


#: Over denne størrelse læses en fil ALDRIG ind som én streng. Målt på CT105 12/11-2026:
#: `read_file(jarvis.db, start_line=1, end_line=2)` — 6,65 GB — læste hele filen ind
#: (plus UTF-8-dekodning og en `split("\n")`-kopi) FØR linjeintervallet blev skåret ud.
#: jarvis-runtime nåede 7 GB RAM og 8,6 GB swap og holdt op med at svare.
MAX_FULD_LAESNING_BYTES = 32 * 1024 * 1024
#: Højst så mange bytes ad gangen når en stor fil streames. En linje der er længere end
#: dette (6 GB uden linjeskift) deles i stykker i stedet for at blive én linje i RAM.
MAX_LINJE_BYTES = 1024 * 1024
_BINAER_PROEVE_BYTES = 8192


def _er_stor_almindelig_fil(target: Path) -> bool:
    """En almindelig fil over `MAX_FULD_LAESNING_BYTES`? Krypterede `.enc`-filer og alt
    der ikke kan stat'es regnes for små: de læses som før."""
    try:
        return target.is_file() and target.stat().st_size > MAX_FULD_LAESNING_BYTES
    except OSError:  # kan filen ikke stat'es, regnes den for lille og læses som før — og fejler så på sædvanlig vis
        return False


def _noter_laesning_guard(path: str, args: dict[str, Any]) -> None:
    """Registrér `path` som LÆST i denne session — nøglen read-before-write-vagten slår op i.

    Kaldes fra BÅDE læse- og skrive-stien. En fil man netop har SKREVET kan man
    ikke «mangle at have læst»: målt 14/11-2026 kom 50 af 447 `guard_blocked` på
    `edit_file` efter en `write_file` med status `ok` på samme absolutte sti i
    samme run — fx `tests/test_karakter_levers.py` skrevet 19:38:58 og afvist
    19:39:13. Skrive-stien kaldte kun `_record_active_file` og satte derfor
    aldrig vagtens nøgle `(session_id, abs_path)`.

    Kaldes KUN efter en skrivning der faktisk lykkedes — en blokeret eller
    fejlet skrivning må ikke registreres som en læsning, for så ville vagten
    give grønt lys til den næste skrivning på et grundlag der ikke findes.

    Fail-open: en manglende cache må ikke gøre en gennemført læsning eller
    skrivning til en fejl.
    """
    # Tools modtager _runtime_session_id (ikke _session_id) — falder igennem begge
    # nøgler, så guarden følger kaldet uanset kalder-konvention. Udledningen bor
    # her og ikke i de to stier, så læse og skrive ikke kan divergere.
    try:
        from core.services.read_before_write_guard import record_read
        _session_id = (
            args.get("_runtime_session_id")
            or args.get("_session_id")
            or "default"
        )
        record_read(str(path), session_id=str(_session_id))
    except Exception:  # guarden er rådgivende: kan noteringen ikke skrives, må kaldet ikke fejle
        pass


def _noter_laesning(target: Path, args: dict[str, Any]) -> None:
    """Fælles for begge læsestier: read-before-write-guarden og live-fremhævningen."""
    _noter_laesning_guard(str(target), args)
    _record_active_file(str(target), "read", args)


def _laes_stor_fil(target: Path, args: dict[str, Any], *, opened: Any = None) -> dict[str, Any]:
    """Læs en STOR fil uden at indlæse den: afvis binære, stream et linjeinterval, ellers
    returnér begyndelsen. Hukommelsen er afgrænset af `MAX_READ_CHARS` og `MAX_LINJE_BYTES`,
    uanset filens størrelse. `total_lines` kendes ikke (det kræver en fuld gennemlæsning)."""
    from core.tools.simple_tools import MAX_READ_CHARS

    size = os.fstat(opened.fileno()).st_size if opened is not None else target.stat().st_size
    try:
        if opened is not None:
            opened.seek(0)
            proeve = opened.read(_BINAER_PROEVE_BYTES)
            opened.seek(0)
        else:
            with target.open("rb") as f:
                proeve = f.read(_BINAER_PROEVE_BYTES)
    except PermissionError:  # svares som en fejl til modellen, ikke som et nedbrud
        return {"error": f"Permission denied: {target}", "status": "error"}
    if b"\x00" in proeve:
        return {
            "error": (f"Binary file ({size / 1e6:.0f} MB, contains NUL bytes) — read_file reads "
                      "text only. Use a dedicated tool for this kind of file (fx sqlite for a "
                      "database)."),
            "status": "error",
        }

    _start = args.get("start_line")
    _end = args.get("end_line")
    ranged = _start is not None or _end is not None
    lo = 1
    if ranged:
        try:
            lo = max(1, int(_start)) if _start is not None else 1
        except (TypeError, ValueError):  # ikke et tal = kaldets fejl; sig det eksplicit
            return {"error": "start_line must be an integer", "status": "error"}
        try:
            hi: int | None = int(_end) if _end is not None else None
        except (TypeError, ValueError):  # samme: et ugyldigt interval må ikke blive «tomt»
            return {"error": "end_line must be an integer", "status": "error"}
        if hi is not None and lo > hi:
            return {"error": f"start_line {lo} is after end_line {hi}", "status": "error"}
    else:
        hi = None

    linjer: list[str] = []
    tegn = 0
    truncated = False
    nr = 0
    import contextlib
    with (contextlib.nullcontext(opened) if opened is not None else target.open("rb")) as f:
        while True:
            raa = f.readline(MAX_LINJE_BYTES)
            if not raa:
                break
            nr += 1
            if nr < lo:
                continue
            if hi is not None and nr > hi:
                break
            linje = raa.decode("utf-8", errors="replace").rstrip("\n")
            if tegn + len(linje) + (1 if linjer else 0) > MAX_READ_CHARS:
                rest = MAX_READ_CHARS - tegn - (1 if linjer else 0)
                if rest > 0:
                    linjer.append(linje[:rest])
                truncated = True
                break
            linjer.append(linje)
            tegn += len(linje) + (1 if len(linjer) > 1 else 0)
    text = "\n".join(linjer)

    _noter_laesning(target, args)
    result: dict[str, Any] = {
        "text": text, "path": str(target), "size": len(text), "status": "ok",
        "total_lines": None, "large_file": True, "file_bytes": size,
    }
    if ranged:
        result["start_line"] = lo
        result["end_line"] = lo + max(len(linjer) - 1, 0)
    if truncated:
        result["truncated"] = True
        fra = (result["end_line"] + 1) if ranged else len(linjer) + 1
        result["note"] = (
            f"filen er {size / 1e6:.0f} MB og blev klippet ved {MAX_READ_CHARS} tegn — "
            f"læs videre med start_line={fra}")
    elif not ranged:
        result["note"] = (f"filen er {size / 1e6:.0f} MB; kun begyndelsen er læst. Brug "
                          "start_line/end_line for et bestemt stykke.")
    return result


def _missing_read_target(path: str) -> dict[str, Any]:
    # Only the read handler knows it stopped without any external effect.
    from core.services.routine_visible_fence import note_definitely_no_effect

    note_definitely_no_effect(tool="read_file")
    return {"error": f"File not found: {path}", "status": "error"}


def _exec_read_file(args: dict[str, Any]) -> dict[str, Any]:
    from core.tools.simple_tools import MAX_READ_CHARS

    path = str(args.get("path") or "").strip()
    if not path:
        return {"error": "path is required", "status": "error"}

    confine_root = str(args.get("_runtime_confine_root") or "")
    opened = None
    if confine_root:
        # Bundet agent: den FAKTISK aabnede descriptor er sandheden — ingen
        # resolve()-then-open(), ingen .enc-alternativ, kun almindelige filer.
        from core.tools.confined_open import ConfinementError, open_regular_file_under
        if path.endswith(".enc"):
            return {"error": "krypterede filer kan ikke laeses i bundet scope",
                    "status": "error", "code": "ENCRYPTED_DENIED"}
        try:
            fd = open_regular_file_under(confine_root, path)
        except ConfinementError as exc:  # afvisningen ER svaret: koden returneres som evidens, intet aabnes
            return {"error": f"filen kan ikke aabnes sikkert ({exc.code})",
                    "status": "error", "code": exc.code}
        opened = os.fdopen(fd, "rb")
        target = Path(os.path.normpath(path))
        try:
            if os.fstat(opened.fileno()).st_size > MAX_FULD_LAESNING_BYTES:
                try:
                    return _laes_stor_fil(target, args, opened=opened)
                finally:
                    opened.close()
            try:
                text = opened.read().decode("utf-8", errors="replace")
            finally:
                opened.close()
        except OSError as exc:
            return {"error": f"laesning fejlede ({type(exc).__name__})", "status": "error"}
    else:
        target = Path(path).expanduser().resolve()
        if not _ws_path_exists(target):
            return _missing_read_target(path)
        if target.exists() and not target.is_file():
            return {"error": f"Not a file: {path}", "status": "error"}

        # STORE FILER læses aldrig ind som én streng — se `MAX_FULD_LAESNING_BYTES`.
        if _er_stor_almindelig_fil(target):
            return _laes_stor_fil(target, args)

        try:
            text = _ws_read_text(target)
        except PermissionError:
            return {"error": f"Permission denied: {path}", "status": "error"}
        if text is None:
            return _missing_read_target(path)

    # ── Linjeinterval (10/11-2026) ────────────────────────────────────────
    #
    # MAALT i drift: en researcher bad om linje 418-650, fik hele filen fra
    # toppen (klippet ved MAX_READ_CHARS) og svarede «jeg kan ikke citere
    # betingelser uden at gætte». Værktøjet IGNOREREDE argumentet, fordi
    # skemaet kun havde `path` — ukendte argumenter blev ikke afvist, bare
    # kastet væk. Det er samme fejlform som resten af dagen: en kapacitet
    # modellen forventer, som værktøjet tier om.
    #
    # Det forklarer den dominerende stop-form: «Nu linjerne omkring 187-320»,
    # «Output blev afkortet; læser relevante linjer», «Truncated; read the
    # rest». Agenten narrer ikke — den leder efter et værktøj der kan læse et
    # interval. 7 % af repoets Python-filer er over grænsen, og de vigtige
    # (visible_runs.py 436 KB) er 13× over den.
    all_lines = text.split("\n")
    total_lines = len(all_lines)
    _start = args.get("start_line")
    _end = args.get("end_line")
    ranged = _start is not None or _end is not None
    truncated = False

    if ranged:
        try:
            lo = max(1, int(_start)) if _start is not None else 1
        except (TypeError, ValueError):  # ikke et tal = kaldets fejl, sig det eksplicit
            return {"error": "start_line must be an integer", "status": "error"}
        try:
            hi = int(_end) if _end is not None else total_lines
        except (TypeError, ValueError):  # samme: et ugyldigt interval maa ikke blive "tomt"
            return {"error": "end_line must be an integer", "status": "error"}
        hi = min(hi, total_lines)
        if lo > hi:
            return {"error": f"start_line {lo} is after end_line {hi} "
                             f"(file has {total_lines} lines)", "status": "error"}
        text = "\n".join(all_lines[lo - 1:hi])
        if len(text) > MAX_READ_CHARS:
            text = text[:MAX_READ_CHARS - 1] + "…"
            truncated = True
    elif len(text) > MAX_READ_CHARS:
        text = text[:MAX_READ_CHARS - 1] + "…"
        truncated = True

    _noter_laesning(target, args)
    result: dict[str, Any] = {
        "text": text, "path": str(target), "size": len(text), "status": "ok",
        "total_lines": total_lines,
    }
    if ranged:
        # Agenten skal kunne CITERE det den læste. `start_line` er nummeret på
        # den første linje i `text`, så linje N i svaret er `start_line + N - 1`.
        result["start_line"] = lo
        result["end_line"] = lo + text.rstrip("…").count("\n")
        if truncated:
            result["truncated"] = True
            result["note"] = (
                f"intervallet blev klippet ved {MAX_READ_CHARS} tegn — læs videre "
                f"fra start_line={result['end_line'] + 1}")
    elif truncated:
        result["truncated"] = True
        result["note"] = (
            f"filen har {total_lines} linjer og blev klippet ved {MAX_READ_CHARS} tegn — "
            "brug start_line/end_line for at læse resten")
    return result


def _exec_read_tool_result(args: dict[str, Any]) -> dict[str, Any]:
    result_id = str(args.get("result_id") or "").strip()
    if not result_id:
        return {"error": "result_id is required", "status": "error"}

    # K11: den der spoerger gives med, saa en handle fra en ANDEN brugers
    # session ikke kan hentes ved at kende dens id.
    record = get_tool_result(result_id, user_id=str(
        args.get("_runtime_user_id") or args.get("_user_id") or "") or None)
    if not record:
        return {"error": f"Tool result not found: {result_id}", "status": "error"}

    # G2 (Bjoern 8/12-2026): den gamle vej maa IKKE foere raadata tilbage i
    # modelkonteksten naar den nye vej allerede har leveret en afgraenset
    # projektion. Uden dette kunne modellen hente hele blobben gennem det
    # gamle id og dermed omgaa praecis det kontekst-loft referencen satte.
    # Projektionen er modellens syn; den fulde revision er stadig adresserbar
    # gennem referencen (PTC), saa intet er tabt — kun afgraenset.
    ref_id = str(record.get("reference_id") or "").strip()
    if ref_id:
        try:
            from pathlib import Path

            from core.runtime import config as _runtime_config
            from core.services.reference_contract import (
                create_reference_contract,
                principal_from_runtime,
            )

            contract = create_reference_contract(Path(_runtime_config.JARVIS_HOME))
            caller = principal_from_runtime("model")
            out = contract.resolve(ref_id, caller=caller)
            if out.status == "ok" and out.payload is not None:
                payload = out.payload
                text = (
                    payload if isinstance(payload, str)
                    else json.dumps(payload, ensure_ascii=False, default=str)
                )
                return {
                    "status": "ok",
                    "text": text,
                    "result_id": result_id,
                    "reference_id": ref_id,
                    "projection": True,
                    "complete": out.complete,
                    "tool_name": str(record.get("tool_name") or ""),
                    "arguments": dict(record.get("arguments") or {}),
                    "summary": str(record.get("summary") or ""),
                    "created_at": str(record.get("created_at") or ""),
                }
        except Exception as exc:  # noqa: BLE001 — en post der PE GER paa en reference maa ikke falde tilbage til raa data: saa ville udloeb og revocation kun vaere kosmetik
            return {
                "status": "error",
                "error": f"referencen kunne ikke laeses: {type(exc).__name__}: {exc}",
                "result_id": result_id,
                "reference_id": ref_id,
                "tool_name": str(record.get("tool_name") or ""),
            }
        # Referencen FIN DES, men er ikke laesbar for denne kalder (udloebet,
        # tilbagekaldt eller naegtet). Raadata maa ikke vaere fallback: den
        # raa blob laa ellers stadig i modelkonteksten gennem det gamle id
        # (uafhaengigt review 9/12-2026). Fail closed.
        return {
            "status": "error",
            "error": f"referencen er ikke laesbar ({out.status})",
            "result_id": result_id,
            "reference_id": ref_id,
            "tool_name": str(record.get("tool_name") or ""),
        }

    # G2 (Bjoern 9/12-2026): blev referenceproduktionen FORSOEGT og fejlede, er
    # den raa blob ikke en legitim direkte levering — den er en post der skulle
    # have vaeret afgraenset. At falde tilbage til den ville goere den nye vejs
    # afgraensning til kosmetik. Kun poster der ALDRIG var kandidater (lille
    # resultat, ingen runtime-kontekst) leveres direkte.
    if record.get("reference_failed"):
        return {
            "status": "error",
            "error": "referencen kunne ikke oprettes; raa data leveres ikke",
            "result_id": result_id,
            "tool_name": str(record.get("tool_name") or ""),
        }

    return {
        "status": "ok",
        "text": str(record.get("result") or "") or "[empty tool result]",
        "result_id": result_id,
        "tool_name": str(record.get("tool_name") or ""),
        "arguments": dict(record.get("arguments") or {}),
        "summary": str(record.get("summary") or ""),
        "created_at": str(record.get("created_at") or ""),
    }


def _exec_read_self_docs(args: dict[str, Any]) -> dict[str, Any]:
    doc_id = str(args.get("doc_id") or "").strip()
    include_history = bool(args.get("include_history") or False)
    max_chars_per_doc_raw = args.get("max_chars_per_doc")
    kwargs: dict[str, Any] = {
        "doc_id": doc_id,
        "include_history": include_history,
    }
    if max_chars_per_doc_raw is not None:
        kwargs["max_chars_per_doc"] = max(500, int(max_chars_per_doc_raw))
    try:
        return read_self_docs(**kwargs)
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def _trust_giver_adgang(args: dict[str, Any]) -> bool:
    """Har dette kald adgang til at springe «uden for workspace»-kortet over?

    ## Hvorfor denne findes (29/10-2026)

    `showPermissions` blev åbnet i chat-composeren, så Bjørn kan sætte samtalens
    niveau til `trust`. MÅLT gennem `execute_tool` samme dag: det gjorde ingen
    forskel. `_exec_write_file` returnerede `approval_needed` for en sti uden
    for auto-listen — uanset at `_runtime_trust_all` var sat. Vælgeren ville
    have været teater: et ikon der lover fuld adgang og et kort der kommer
    alligevel.

    ## To veje ind — og hvorfor de ikke er den samme

    `_runtime_trust_mode` sættes KUN af `simple_tool_executor` når
    `controller.trust_all` er sand, altså når SAMTALEN står på `trust`.

    `er_ejer_godkendt()` er ContextVar'en fra `owner_approval.py`: et menneske
    har set PRÆCIS dette kald og klikket godkend. Uden den gren kunne et
    godkendt kort aldrig fuldføre — kaldet ville ramme den samme gate igen, i
    ring. Det er præcis fejlen `owner_approval.py` beskriver for `rm -rf`.

    `_runtime_trust_all` ALENE åbner bevidst IKKE: autonome kørsler sætter det
    (`force=True`) fordi de ikke kan svare på et kort. En vækning i en
    `ask`-samtale må ikke kunne skrive uden for workspace ved at arve et flag
    der betyder «ingen kan spørge dig».

    ## Grænsen — hvad dette IKKE åbner

    Kun `approval`. `blocked` (security-prædikater, fx `.ssh/authorized_keys`)
    og `guard_blocked` (read-before-write) returneres uændret FØR dette tjek.
    """
    if bool(args.get("_runtime_trust_mode")):
        return True
    try:
        from core.tools.owner_approval import er_ejer_godkendt
        return er_ejer_godkendt()
    except Exception:  # fail-closed: ukendt godkendelse = spørg
        return False


def _confined_gate(args: dict[str, Any], path: str, kind: str) -> tuple[Path, dict[str, Any] | None]:
    """Klassifikation for bundet skrivning. Ingen resolve()/canonicalize: stien er ``normpath``."""
    target = Path(os.path.normpath(path))
    _session_id = args.get("_runtime_session_id") or args.get("_session_id") or "default"
    from core.services.gate_execution import check_file
    _ec = check_file(str(target), session_id=str(_session_id), kind=kind)
    if _ec.classification == "blocked":
        return target, {"error": f"{kind.title()} blocked for safety: {path}", "status": "blocked"}
    if _ec.classification == "guard_blocked":
        return target, {"status": "guard_blocked", "error": _ec.reason}
    if _ec.classification == "approval" and not _trust_giver_adgang(args):
        return target, {"status": "approval_needed", "path": str(target),
                        "message": f"{kind.title()} of {path} requires your approval. Please confirm in chat."}
    return target, None


def _exec_write_file_confined(args: dict[str, Any], path: str, content: str) -> dict[str, Any]:
    """Skrivning i bundet scope: descriptor-relativ aabning, ingen .enc, ingen omdirigering."""
    from core.tools.confined_open import ConfinementError, open_writable_under, write_all_fd
    root = str(args.get("_runtime_confine_root") or "")
    if path.endswith(".enc"):
        return {"error": "krypterede filer kan ikke skrives i bundet scope",
                "status": "error", "code": "ENCRYPTED_DENIED"}
    target, refused = _confined_gate(args, path, "write")
    if refused:
        return refused
    data = content.encode("utf-8")
    try:
        fd = open_writable_under(root, path, create=True, create_parents=True)
        try:
            write_all_fd(fd, data)
        finally:
            os.close(fd)
    except ConfinementError as exc:  # fejlen returneres til kalderen som en eksplicit fejlstatus
        return {"error": f"filen kan ikke skrives sikkert ({exc.code})", "status": "error", "code": exc.code}
    except OSError as exc:  # I/O-fejlen returneres som eksplicit fejlstatus til kalderen
        return {"error": f"skrivning fejlede ({type(exc).__name__})", "status": "error"}
    return {"status": "ok", "path": str(target), "bytes_written": len(data),
            "linjer_tilfoejet": linjetal("", content, 1)[0], "linjer_fjernet": 0, "confined": True}


def _exec_edit_file_confined(args: dict[str, Any], path: str, old_text: str, new_text: str) -> dict[str, Any]:
    """Redigering i bundet scope: ÉN read-write descriptor til laes og skriv (ingen TOCTOU)."""
    from core.tools.confined_open import ConfinementError, open_writable_under, write_all_fd
    root = str(args.get("_runtime_confine_root") or "")
    if path.endswith(".enc"):
        return {"error": "krypterede filer kan ikke redigeres i bundet scope",
                "status": "error", "code": "ENCRYPTED_DENIED"}
    target, refused = _confined_gate(args, path, "edit")
    if refused:
        return refused
    replace_all = bool(args.get("replace_all", False))
    expected = args.get("expected_replacements")
    try:
        fd = open_writable_under(root, path)
    except ConfinementError as exc:  # fejlen returneres til kalderen som en eksplicit fejlstatus
        return {"error": f"filen kan ikke aabnes sikkert ({exc.code})", "status": "error", "code": exc.code}
    try:
        try:
            with os.fdopen(os.dup(fd), "rb") as rf:
                content = rf.read().decode("utf-8", errors="replace")
            if old_text not in content:
                return {"error": "old_text not found in file", "status": "error"}
            count = content.count(old_text)
            if count > 1 and not replace_all:
                return {"error": f"old_text matches {count} locations — be more specific, "
                                 f"or pass replace_all=true to rename every occurrence",
                        "status": "error", "match_count": count}
            if expected is not None:
                try:
                    exp = int(expected)
                except Exception:  # ugyldig int returneres som eksplicit fejl til kalderen
                    return {"error": "expected_replacements must be an integer", "status": "error"}
                if count != exp:
                    return {"error": f"expected {exp} matches but found {count}",
                            "status": "error", "match_count": count}
            replacements = count if replace_all else 1
            new_content = content.replace(old_text, new_text, -1 if replace_all else 1)
            write_all_fd(fd, new_content.encode("utf-8"))
        finally:
            os.close(fd)
    except ConfinementError as exc:  # fejlen returneres til kalderen som en eksplicit fejlstatus
        return {"error": f"filen kan ikke skrives sikkert ({exc.code})", "status": "error", "code": exc.code}
    except OSError as exc:  # I/O-fejlen returneres som eksplicit fejlstatus til kalderen
        return {"error": f"redigering fejlede ({type(exc).__name__})", "status": "error"}
    _plus, _minus = linjetal(old_text, new_text, replacements)
    return {"status": "ok", "path": str(target), "replacements": replacements,
            "linjer_tilfoejet": _plus, "linjer_fjernet": _minus, "confined": True}


def _exec_write_file(args: dict[str, Any]) -> dict[str, Any]:
    from core.tools.simple_tools import _canonicalize_workspace_target

    path = str(args.get("path") or "").strip()
    content = str(args.get("content") or "")
    if not path:
        return {"error": "path is required", "status": "error"}
    if args.get("_runtime_confine_root"):
        return _exec_write_file_confined(args, path, content)

    target = Path(path).expanduser().resolve()
    target, redirected_from = _canonicalize_workspace_target(target)

    # Execution-cluster 🔒 GENNEM Den Intelligente Central (SECURITY): fil-klassifikation
    # + read-before-write konsolideret til ÉT traced gate-kald (classify FØR rbw, paritet).
    _session_id = (
        args.get("_runtime_session_id")
        or args.get("_session_id")
        or "default"
    )
    from core.services.gate_execution import check_file
    _ec = check_file(str(target), session_id=str(_session_id), kind="write")

    if _ec.classification == "blocked":
        return {"error": f"Write blocked for safety: {path}", "status": "blocked"}

    if _ec.classification == "approval" and not _trust_giver_adgang(args):
        return {
            "status": "approval_needed",
            "message": f"Writing to {path} requires your approval. Please confirm in chat.",
            "path": str(target),
            "content_preview": content[:200] + ("…" if len(content) > 200 else ""),
        }

    if _ec.classification == "guard_blocked":
        return {"status": "guard_blocked", "error": _ec.reason}

    # Auto-approved (workspace files)
    #
    # DURABEL TILSTAND (Fase 3, K3): ingen bliver spurgt om denne skrivning,
    # men den ÆNDRER noget. Uden posten kan et nedbrud midt i ikke skelnes fra
    # en skrivning der aldrig skete. `recorded` kaster aldrig — kaldet koerer
    # uanset — men den tier heller ikke.
    from core.services.invocation_record import recorded
    # Det gamle indhold skal laeses FOER skrivningen, ellers kan vi ikke sige
    # hvor meget der forsvandt. En overskrivning er ikke en tilfoejelse: talte
    # vi kun det nye, ville linjen sige «+2» om en handling der ogsaa slettede
    # fem linjer.
    _foer = _ws_read_text(target) or ""
    with recorded("write_file", {"path": str(target)},
                  session_id=str(_session_id or "")):
        target.parent.mkdir(parents=True, exist_ok=True)
        _ws_write_text(target, content)
    _plus, _minus = linjetal(_foer, content, 1)
    result = {"status": "ok", "path": str(target), "bytes_written": len(content.encode("utf-8")),
              "linjer_tilfoejet": _plus, "linjer_fjernet": _minus}
    # ── Read-back fra disken (se read-back-blokken i toppen af filen) ──────
    # Før var `bytes_written` en PÅSTAND fra værktøjet. Nu bærer resultatet
    # også filens faktiske begyndelse, læst tilbage EFTER skrivningen — og
    # `readback` siger om disken indeholder PRÆCIS det vi skrev.
    _fresh = _safe_readback(target)
    result["readback"] = (_fresh == content)
    if _fresh is None:
        result["text"] = (
            f"Wrote {target} ({result['bytes_written']} bytes)  "
            "⚠ filen kunne IKKE læses tilbage fra disken — tjek den"
        )
    else:
        result["line_count"] = _fresh.count("\n") + 1
        _head = _disk_readback(target, start_line=0, span=0, mark=False)
        _txt = (
            f"Wrote {target} ({result['bytes_written']} bytes, "
            f"{result['line_count']} lines)"
        )
        if not result["readback"]:
            _txt += "  ⚠ readback afviger fra det skrevne — tjek filen"
        result["text"] = f"{_txt}\n\nreadback fra disk (første linjer):\n{_head}"
    if redirected_from:
        result["redirected_from"] = redirected_from
        result["note"] = f"Path redirected to canonical workspace location: {target}"
    try:
        from core.services.self_mutation_lineage import record_self_mutation
        record_self_mutation(target_path=str(target), change_type="write")
    except Exception:
        pass
    _record_active_file(str(target), "write", args)
    # Skrivningen lykkedes (vi er nået hertil efter readback) — filen er derfor
    # læst i denne session. Uden dette afvises en efterfølgende edit_file på
    # samme sti af READ-BEFORE-WRITE-vagten.
    _noter_laesning_guard(str(target), args)
    return result


def linjetal(gammel: str, ny: str, erstatninger: int) -> tuple[int, int]:
    """(tilføjet, fjernet) for én erstatning ganget op — git-diff-semantik.

    Bjørn vil have Claude Codes rundelinje: «edited 3 files +12 −4». Den linje
    er MEKANISK i CC — den bygges af værktøjernes egne resultater, og det er
    derfor den står der med det samme. Huset havde allerede rundelinjen i
    begge apps; det der manglede var tallene.

    En ændring INDEN i én linje er +1 −1, ikke 0. Det er ikke en tilnærmelse:
    det er sådan en diff tæller, og nul ville skjule ændringen helt.

    Tom tekst er nul linjer, ikke én. Ellers ville en sletning se ud som «én
    tom linje tilføjet», og hvert eneste tal ville være for højt — en linje
    der altid lyver lidt er værre end ingen linje.

    Ellers tælles som Claude Desktop (19/9-2026, Bjørn: 1:1): antal
    linjeskift + 1 (`c980da984-…js`). «a\n» er altså TO linjer hos dem, og nu
    også her — før trak vi den afsluttende newline fra, og samme redigering
    viste ét tal hos os og et andet hos dem.
    """
    n = max(0, int(erstatninger or 0))
    if not n:
        return (0, 0)

    def _linjer(s: str) -> int:
        if not s:
            return 0
        return s.count("\n") + 1

    return (_linjer(ny) * n, _linjer(gammel) * n)


def _exec_edit_file(args: dict[str, Any]) -> dict[str, Any]:
    from core.tools.simple_tools import _canonicalize_workspace_target

    path = str(args.get("path") or "").strip()
    old_text = str(args.get("old_text") or "")
    new_text = str(args.get("new_text") or "")
    replace_all = bool(args.get("replace_all", False))
    expected_replacements = args.get("expected_replacements")
    if not path or not old_text:
        return {"error": "path and old_text are required", "status": "error"}
    if args.get("_runtime_confine_root"):
        return _exec_edit_file_confined(args, path, old_text, new_text)

    target = Path(path).expanduser().resolve()
    target, redirected_from = _canonicalize_workspace_target(target)

    # Execution-cluster 🔒 GENNEM Centralen (SECURITY): klassifikation via gate.
    #
    # `edit` sprang read-before-write over indtil 29/10-2026 (kommentaren sagde
    # det selv: «edit har historisk ingen rbw»). Da vagten blev udvidet til
    # kodefiler, viste det sig at noget vaerre laa gemt: grenen for
    # `guard_blocked` fandtes slet ikke her. `check_file` svarede korrekt
    # `guard_blocked` — men koden tjekkede kun `blocked` og `approval`, saa
    # svaret faldt igennem og skrivningen skete. Guarden havde ret hele tiden;
    # ingen laeste svaret. Maalt ende-til-ende samme dag: en ulaest `.py` gik
    # igennem `execute_tool` uden en advarsel.
    #
    # `session_id` manglede ogsaa: laesningen registreres under sessions-id'et,
    # men her blev der spoergt under "default" — to noegler, ét svar.
    _session_id = (
        args.get("_runtime_session_id")
        or args.get("_session_id")
        or "default"
    )
    from core.services.gate_execution import check_file
    _ec = check_file(str(target), session_id=str(_session_id), kind="edit")

    if _ec.classification == "blocked":
        return {"error": f"Edit blocked for safety: {path}", "status": "blocked"}

    if _ec.classification == "guard_blocked":
        return {"status": "guard_blocked", "error": _ec.reason}

    if _ec.classification == "approval" and not _trust_giver_adgang(args):
        return {
            "status": "approval_needed",
            "message": f"Editing {path} requires your approval. Please confirm in chat.",
            "path": str(target),
            "old_text_preview": old_text[:100],
            "new_text_preview": new_text[:100],
        }

    if not _ws_path_exists(target):
        return {"error": f"File not found: {path}", "status": "error"}

    content = _ws_read_text(target) or ""
    if old_text not in content:
        return {"error": "old_text not found in file", "status": "error"}

    count = content.count(old_text)
    if count > 1 and not replace_all:
        return {
            "error": f"old_text matches {count} locations — be more specific, "
                     f"or pass replace_all=true to rename every occurrence",
            "status": "error",
            "match_count": count,
        }

    if expected_replacements is not None:
        try:
            expected = int(expected_replacements)
        except Exception:
            return {"error": "expected_replacements must be an integer", "status": "error"}
        if count != expected:
            return {
                "error": f"expected {expected} matches but found {count}",
                "status": "error",
                "match_count": count,
            }

    replacements = count if replace_all else 1
    # Hvor i filen lander ændringen? Alt FØR matchet er uændret, så
    # linjenummeret er det samme før og efter skrivningen — derfor kan
    # read-back'en nedenfor ramme vinduet uden at søge i den nye tekst
    # (og dermed også vise en SLETNING, hvor new_text er tom).
    _start_line = content[: content.find(old_text)].count("\n")
    new_content = content.replace(old_text, new_text, -1 if replace_all else 1)
    # DURABEL TILSTAND (Fase 3, K3) — samme grund som i skrivningen ovenfor.
    # En edit er endda vaerre at miste: den er en DELVIS aendring, saa «skete
    # den?» kan ikke besvares ved at kigge paa om filen findes.
    from core.services.invocation_record import recorded
    with recorded("edit_file", {"path": str(target), "replacements": replacements},
                  session_id=str(args.get("_runtime_session_id")
                                 or args.get("_session_id") or "")):
        _ws_write_text(target, new_content)
    try:
        from core.services.self_mutation_lineage import record_self_mutation
        record_self_mutation(target_path=str(target), change_type="edit")
    except Exception:
        pass
    _plus, _minus = linjetal(old_text, new_text, replacements)
    result = {"status": "ok", "path": str(target), "replacements": replacements,
              "linjer_tilfoejet": _plus, "linjer_fjernet": _minus}
    # ── Read-back fra disken (se read-back-blokken i toppen af filen) ──────
    # En edit er en DELVIS ændring — «skete den?» kan ikke besvares ved at se
    # om filen findes. Derfor: læs filen tilbage og vis udsnittet omkring
    # ændringen, nummereret, så diff'en kan læses direkte i resultatet.
    _fresh = _safe_readback(target)
    if _fresh is None:
        # Filen kunne ikke læses tilbage EFTER en edit — den fandtes før.
        # Det er ikke tavshed, det er det stærkeste faresignal vi kan give.
        result["readback"] = False
        result["text"] = (
            f"Edited {target} ({replacements} "
            f"replacement{'s' if replacements != 1 else ''})  "
            "⚠ filen kunne IKKE læses tilbage fra disken — tjek den"
        )
    else:
        _ok = (new_text in _fresh) if new_text else (old_text not in _fresh)
        result["readback"] = _ok
        _block = _disk_readback(
            target, start_line=_start_line, span=new_text.count("\n"),
        )
        if _block:
            _txt = (
                f"Edited {target} ({replacements} "
                f"replacement{'s' if replacements != 1 else ''})"
            )
            if not _ok:
                _txt += "  ⚠ ændringen står IKKE i readback'en — tjek filen"
            result["text"] = f"{_txt}\n\nreadback fra disk:\n{_block}"
    if redirected_from:
        result["redirected_from"] = redirected_from
        result["note"] = f"Path redirected to canonical workspace location: {target}"
    _record_active_file(str(target), "write", args)
    # Samme grund som i write_file: en gennemført edit efterlader filen læst, så
    # to redigeringer i træk på samme fil ikke kræver en kunstig read_file imellem.
    _noter_laesning_guard(str(target), args)
    return result
