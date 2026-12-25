"""Brugerens egne data — tælle, eksportere, slette. Lagvis.

Bjørn 3. sept.: appen manglede kontoinfo og muligheden for at slette sine
sessioner og sin hukommelse, «lige som GDPR-loven foreskriver».

HVORFOR LAGVIS OG IKKE ÉN KNAP. Jarvis' hukommelse er ikke ét sted. Den er fire:

    samtaler   chat_sessions/chat_messages — det I har sagt til hinanden
    sanser     sensory_memories — hvad han har SET i hjemmet
    viden      private_brain_records — hvad han har udledt om dig
    identitet  MEMORY.md / USER.md — hvem du ER for ham

KRYPTERING OG ENDELIGHED. Alle workspaces UNDTAGEN ownerens er krypterede
(§16.2): filerne hedder `MEMORY.md.enc` og læses gennem workspace_crypto. Det
har to følger her. For det første skal både plaintext og .enc-formen tælles og
tømmes, ellers rammer sletningen intet for alle andre end Bjørn. For det andet
er sletning ENDELIG — der ligger ingen læsbar kopi at fortryde fra. Det skal
brugeren have at vide FØR han trykker, ikke bagefter.

En enkelt «slet alt»-knap ville dække over fire meget forskellige tab. At slette
sine samtaler er noget andet end at få ham til at glemme hvem man er, og
brugeren skal kunne vælge det ene uden det andet. Derfor tæller og sletter hvert
lag for sig, og «slet alt» er en sammensætning af de fire — ikke en femte,
skjult vej.

ALT ER USER-SCOPET. Både `sensory_memories` og `private_brain_records` bærer en
`user_id` stemplet af `scope_uid()` ved indsættelse (#154), og sessioner filtreres
på ejerskab. En bruger må aldrig kunne slette en andens data — heller ikke ved et
uheld, heller ikke owneren.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

# Identitetsfiler brugeren kan nulstille. SOUL.md står IKKE på listen: den er
# Jarvis' egen kerne, ikke brugerens data, og hører ikke under den enkeltes
# ret til sletning.
_IDENTITY_FILES = ("MEMORY.md", "USER.md")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


# ── Tælling ──────────────────────────────────────────────────────────────────

def _count_sessions(user_id: str) -> int:
    try:
        from core.services.chat_sessions import list_chat_sessions
        return len(list_chat_sessions(user_id=user_id or None) or [])
    except Exception:
        return 0


def _count_senses(user_id: str = "") -> int:
    """Antal sanse-indtryk. Tælles direkte med brugerens scope frem for via
    db_sensory's _scope(), som læser en context-variabel der ikke nødvendigvis
    er sat i den tråd overblikket bygges i."""
    from core.runtime.db import connect
    uid = (user_id or "").strip()
    try:
        with connect() as conn:
            if uid:
                row = conn.execute(
                    "SELECT count(*) FROM sensory_memories WHERE user_id = ?",
                    (uid,)).fetchone()
            else:
                row = conn.execute(
                    "SELECT count(*) FROM sensory_memories "
                    "WHERE user_id IS NULL OR user_id = ''").fetchone()
        return int(row[0] if row else 0)
    except Exception:
        return 0


def _count_brain(user_id: str = "") -> int:
    """Antal brain-poster for brugeren — via COUNT, ikke ved at hente dem.

    Første udgave gjorde `len(list_private_brain_records(limit=100_000))`. Målt
    på Bjørns runtime er der 128.550 poster: loftet ville have LØJET (100.000),
    og hvert eneste besøg i indstillingerne ville have hentet hundredtusind
    rækker for at vise ét tal. Et tal man kan tælle i databasen, skal tælles i
    databasen.
    """
    from core.runtime.db import connect
    uid = (user_id or "").strip()
    try:
        with connect() as conn:
            if uid:
                row = conn.execute(
                    "SELECT count(*) FROM private_brain_records WHERE user_id = ?",
                    (uid,)).fetchone()
            else:
                row = conn.execute(
                    "SELECT count(*) FROM private_brain_records "
                    "WHERE user_id IS NULL OR user_id = ''").fetchone()
        return int(row[0] if row else 0)
    except Exception:
        return 0


def _identity_bytes(user_id: str) -> int:
    """Størrelsen af hans billede af brugeren.

    KRYPTEREDE WORKSPACES. Alle andre end owner har filerne som `MEMORY.md.enc`
    (JARVISX_ENCRYPT_WORKSPACES=1, verificeret i drift: 30 .enc-filer). Ser man
    kun efter plaintext, står tallet på nul for ALLE andre end Bjørn — og en
    sletteknap ved siden af et falsk nul er værre end ingen knap.
    """
    from core.services.workspace_crypto import read_text_for_path

    total = 0
    for path in _identity_paths(user_id):
        try:
            # DEKRYPTERET længde, ikke filstørrelse. En tømt .enc-fil fylder
            # stadig 28 bytes på disken (krypteringens eget overhead), og
            # tallet stod derfor på «56 tegn» EFTER en sletning — som om noget
            # var tilbage. «Tegn» skal betyde tegn i indholdet, ikke bytes på
            # disken. Målt på en testbruger 3. sept.
            text = read_text_for_path(path)
            if text:
                total += len(text)
        except Exception:
            continue
    return total


def _identity_paths(user_id: str) -> list:
    from pathlib import Path
    try:
        from core.runtime.workspace_paths import workspace_dir
        base = Path(workspace_dir(user_id) if user_id else workspace_dir())
    except Exception:
        return []
    return [base / name for name in _IDENTITY_FILES]


def data_overview(user_id: str) -> dict[str, Any]:
    """Hvad har vi om dig, lag for lag. Rene tal — ingen indhold.

    Tallene er dét brugeren skal kunne se FØR han trykker slet. En knap uden et
    tal ved siden af beder folk om at gætte hvad de mister.
    """
    return {
        "layers": [
            {"key": "sessions", "label": "Samtaler",
             "count": _count_sessions(user_id), "unit": "samtaler",
             "detail": "Alt du og Jarvis har sagt til hinanden."},
            {"key": "senses", "label": "Sansernes Arkiv",
             "count": _count_senses(user_id), "unit": "indtryk",
             "detail": "Hvad Jarvis har set og noteret i hjemmet."},
            {"key": "brain", "label": "Hans viden om dig",
             "count": _count_brain(user_id), "unit": "poster",
             "detail": "Det han selv har udledt og gemt undervejs."},
            {"key": "identity", "label": "Hvem du er",
             "count": _identity_bytes(user_id), "unit": "tegn",
             "detail": "MEMORY.md og USER.md — hans billede af dig."},
        ],
        "generated_at": _now(),
    }


# ── Sletning ─────────────────────────────────────────────────────────────────

def _ryd_kontinuitet(session_id: str) -> None:
    """Ryd kontinuitetstabellen for en slettet session.

    Rydningen er en sideeffekt af sessionssletningen: fejler den, er samtalen
    stadig slettet. Fejlen slås op i returværdien fra purge, men må ikke
    ændre tællingen af slettede samtaler.
    """
    try:
        from core.services import contextual_resolution_continuity as kk

        kk.purge_session(session_id)
    except Exception:  # sletningen selv er lykkedes — rydning maa ikke vaelte den
        pass


def delete_sessions(user_id: str) -> dict[str, Any]:
    """Slet ALLE brugerens samtaler. Én ad gangen, så en enkelt der fejler ikke
    efterlader resten i en halv tilstand uden at nogen ved hvilke."""
    from core.services.chat_sessions import delete_chat_session, list_chat_sessions
    sessions = list_chat_sessions(user_id=user_id or None) or []
    deleted, failed = 0, 0
    # Scoped DM rows have an explicit canonical owner; include even archived
    # or empty ones, without widening the legacy/shared-session selection.
    uid = str(user_id or '').strip()
    scoped_dm_ids: set[str] = set()
    if uid:
        try:
            from core.runtime.db_core import connect
            with connect() as conn:
                columns = {row[1] for row in conn.execute('PRAGMA table_info(chat_sessions)')}
                rows = (conn.execute("SELECT session_id FROM chat_sessions WHERE owner_user_id=? AND discord_dm_binding IS NOT NULL AND discord_dm_binding<>''", (uid,)).fetchall()
                        if 'discord_dm_binding' in columns else [])
                journal = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='discord_dm_attachment_journal'").fetchone()
                if journal:
                    rows = list(rows) + list(conn.execute("SELECT DISTINCT session_id FROM discord_dm_attachment_journal WHERE owner_user_id=? AND state='deleting'", (uid,)).fetchall())
            scoped_dm_ids = {str(row[0]) for row in rows}
            sessions = [s for s in sessions if str(s.get('id') or s.get('session_id') or '') not in scoped_dm_ids]
        except Exception:
            return {'layer': 'sessions', 'deleted': 0, 'failed': 1}
    if scoped_dm_ids:
        from core.services.discord_dm_authority import delete_owned_dm_session
        for sid in scoped_dm_ids:
            try:
                if delete_owned_dm_session(sid, uid):
                    deleted += 1
                    _ryd_kontinuitet(sid)
                else:
                    failed += 1
            except Exception:
                failed += 1
    for s in sessions:
        sid = str(s.get("id") or s.get("session_id") or "").strip()
        if not sid:
            continue
        try:
            if delete_chat_session(sid):
                deleted += 1
                _ryd_kontinuitet(sid)
            else:
                failed += 1
        except Exception:
            failed += 1
    return {"layer": "sessions", "deleted": deleted, "failed": failed}


def delete_senses(user_id: str) -> dict[str, Any]:
    """Tøm Sansernes Arkiv for denne bruger."""
    from core.runtime.db import connect
    uid = (user_id or "").strip()
    with connect() as conn:
        if uid:
            cur = conn.execute("DELETE FROM sensory_memories WHERE user_id = ?", (uid,))
        else:
            # Owner uden eksplicit uid: hans egne poster bærer NULL/tom scope.
            cur = conn.execute(
                "DELETE FROM sensory_memories WHERE user_id IS NULL OR user_id = ''")
        conn.commit()
    return {"layer": "senses", "deleted": int(cur.rowcount or 0), "failed": 0}


def delete_brain(user_id: str) -> dict[str, Any]:
    """Slet det han selv har udledt om brugeren."""
    from core.runtime.db import connect
    uid = (user_id or "").strip()
    with connect() as conn:
        if uid:
            cur = conn.execute("DELETE FROM private_brain_records WHERE user_id = ?", (uid,))
        else:
            cur = conn.execute(
                "DELETE FROM private_brain_records WHERE user_id IS NULL OR user_id = ''")
        conn.commit()
    return {"layer": "brain", "deleted": int(cur.rowcount or 0), "failed": 0}


def reset_identity(user_id: str) -> dict[str, Any]:
    """Nulstil MEMORY.md og USER.md — hans billede af brugeren.

    Filerne TØMMES, de slettes ikke: resten af runtimen forventer at de findes,
    og en manglende fil ville give fejl et helt andet sted end her. En tom fil
    er den ærlige tilstand «han ved intet om dig endnu».

    USER.md står på _PROTECTED_FILES for at forhindre at Jarvis komprimerer den
    autonomt. Det værn gælder HAM, ikke brugeren: at bede om at blive glemt er
    ikke det samme som at systemet glemmer af sig selv.
    """
    from core.services.workspace_crypto import write_text_for_path

    cleared, failed = [], []
    for path in _identity_paths(user_id):
        enc = path.with_name(path.name + ".enc")
        if not path.exists() and not enc.exists():
            continue
        try:
            # Gennem krypto-laget, ikke direkte til disk: for en member skal den
            # tomme fil skrives som .enc med hendes egen nøgle. Skrev vi
            # plaintext, ville vi efterlade DEN KRYPTEREDE fil urørt ved siden af
            # en tom — altså se ud som om vi havde slettet uden at have gjort det.
            write_text_for_path(path, "")
            cleared.append(path.name)
        except Exception:
            failed.append(path.name)
    return {"layer": "identity", "cleared": cleared, "failed": failed,
            "deleted": len(cleared)}


_DELETERS = {
    "sessions": delete_sessions,
    "senses": delete_senses,
    "brain": delete_brain,
    "identity": reset_identity,
}


def delete_layer(user_id: str, layer: str) -> dict[str, Any]:
    """Slet ét lag. Ukendt lag → fejl frem for tavshed."""
    fn = _DELETERS.get(str(layer or "").strip())
    if fn is None:
        raise ValueError(f"ukendt lag: {layer!r}")
    return fn(user_id)


def delete_all(user_id: str) -> dict[str, Any]:
    """Alle fire lag. En sammensætning af de enkelte — ikke en femte vej.

    Fejler ét lag, fortsætter de andre, og resultatet siger hvilke der lykkedes.
    Alternativet ville være at stoppe halvvejs og lade brugeren tro at intet
    skete.
    """
    results = []
    for key in ("sessions", "senses", "brain", "identity"):
        try:
            results.append(_DELETERS[key](user_id))
        except Exception as exc:
            results.append({"layer": key, "deleted": 0, "failed": 1,
                            "error": f"{type(exc).__name__}: {exc}"})
    return {"results": results, "completed_at": _now()}


# ── Eksport (GDPR: ret til dataportabilitet) ─────────────────────────────────

def _export_raa(user_id: str) -> dict[str, Any]:
    """Alt vi har om brugeren, URØRT. PRIVAT med vilje.

    Det offentlige navn er `export_all`, og det GÅR gennem redaktøren. Sådan
    er redaktionen obligatorisk i praksis og ikke kun i beskrivelsen: en
    kalder der vil uden om, skal række efter et understreget navn og forklare
    hvorfor. Da jeg byggede laget, brugte den eneste eksisterende kalder
    netop `export_all` direkte — havde det navn peget på den rå form, var
    laget født forbikoblet.

    Eksporten er bevidst RÅ og fuldstændig frem for pæn: formålet er at kunne
    tage sine data med, ikke at læse dem i appen. Fejler ét lag, får det sin
    egen fejl-note i stedet for at vælte hele eksporten — en delvis eksport er
    mere værd end ingen.
    """
    out: dict[str, Any] = {
        "exported_at": _now(),
        "user_id": user_id or "(owner)",
    }

    try:
        from core.services.chat_sessions import (
            list_chat_sessions, recent_chat_session_messages,
        )
        sessions = list_chat_sessions(user_id=user_id or None) or []
        out["sessions"] = [
            {**s, "messages": recent_chat_session_messages(
                str(s.get("id") or ""), limit=10_000) or []}
            for s in sessions
        ]
    except Exception as exc:
        out["sessions"] = {"error": f"{type(exc).__name__}: {exc}"}

    try:
        from core.runtime.db_sensory import list_sensory_memories
        out["senses"] = list_sensory_memories(limit=1_000_000) or []
    except Exception as exc:
        out["senses"] = {"error": f"{type(exc).__name__}: {exc}"}

    # Loftet er sat HØJT og kontrolleres bagefter. Første udgave brugte 100.000
    # og tav om resten: målt på Bjørns runtime var der 128.550 poster, så
    # eksporten tabte 28.550 UDEN at sige det. En eksport der stiltiende er
    # ufuldstændig, er værre end en der siger fra — man opdager det aldrig.
    try:
        from core.runtime.db_private_brain import list_private_brain_records
        cap = 1_000_000
        rows = list_private_brain_records(limit=cap) or []
        out["brain"] = rows
        if len(rows) >= cap:
            out["brain_truncated"] = {
                "limit": cap,
                "note": "Eksporten ramte loftet. Kontakt ejeren for resten.",
            }
    except Exception as exc:
        out["brain"] = {"error": f"{type(exc).__name__}: {exc}"}

    identity: dict[str, Any] = {}
    for path in _identity_paths(user_id):
        try:
            identity[path.name] = path.read_text(encoding="utf-8") if path.exists() else ""
        except Exception as exc:
            identity[path.name] = f"(kunne ikke læses: {type(exc).__name__})"
    out["identity"] = identity
    return out


def _redigér_træet(vaerdi: Any, taeller: list[int]) -> Any:
    """Kør redaktøren over HVER streng i eksporten, uanset hvor dybt den ligger.

    Rekursivt, fordi eksporten er nøstet: sessioner rummer beskeder, hjernen
    rummer poster, identiteten rummer filtekst. En redaktion der kun ramte
    topniveauet ville se ud til at virke og lade alt det vigtige passere.
    """
    from core.services.secret_redaction import redact

    if isinstance(vaerdi, str):
        ny = redact(vaerdi)
        if ny != vaerdi:
            taeller[0] += 1
        return ny
    if isinstance(vaerdi, dict):
        return {k: _redigér_træet(v, taeller) for k, v in vaerdi.items()}
    if isinstance(vaerdi, (list, tuple)):
        return [_redigér_træet(v, taeller) for v in vaerdi]
    return vaerdi


def export_all(user_id: str) -> dict[str, Any]:
    """Eksporten som den forlader huset — med hemmeligheder fjernet.

    OBLIGATORISK, ikke valgfri (fase 10). En eksport forlader systemets
    beskyttelse: den lander i en fil, bliver sendt videre, lagt op. MÅLT
    10/9-2026 på Bjørns runtime: 50 af 40.000 chat-beskeder indeholder noget
    redaktøren fjerner. Uden dette lag ville de gå ud i klartekst.

    Tallet står i eksporten. En redaktion man ikke kan se, kan man heller ikke
    kontrollere — og modtageren skal vide at hans egne nøgler stadig findes i
    systemet, de er bare ikke i denne kopi.
    """
    taeller = [0]
    from core.services.mcp_app_legacy_redaction import redact
    from core.services.legacy_html_egress import redact_tree
    ud = redact_tree(redact(_redigér_træet(_export_raa(user_id), taeller)))
    from core.services.agentic_checkpoints import _unclassified_checkpoint_restricted
    projected = _unclassified_checkpoint_restricted()
    if projected and isinstance(ud.get("sessions"), list):
        for session in ud["sessions"]:
            if isinstance(session, dict) and isinstance(session.get("messages"), list):
                from core.services.routine_classified_response import PREFIX, read as read_classified_response
                messages = []
                for message in session["messages"]:
                    if not isinstance(message, dict) or message.get("role") == "tool":
                        continue
                    item = {key: message[key] for key in ("message_id", "role", "content", "created_at", "user_id") if key in message}
                    content = item.get('content')
                    if item.get('role') == 'assistant' and isinstance(content, str) and content.startswith(PREFIX):
                        try:
                            text = read_classified_response(content, session_id=str(session.get('id') or ''))
                            item['content'] = _redigér_træet(text, taeller)
                        except Exception:
                            item['content'] = 'Svaret er ikke længere tilgængeligt.'
                    messages.append(item)
                session["messages"] = messages
    ud["redaction"] = {
        "applied": True,
        "values_redacted": taeller[0],
        "note": ("Hemmeligheder (nøgler, tokens, passwords) er fjernet fra "
                 "DENNE KOPI. De findes stadig i systemet — eksporten er en "
                 "kopi, ikke en flytning."),
    }
    if projected:
        ud["redaction"]["tool_results_omitted"] = True
        ud["redaction"]["unclassified_message_fields_omitted"] = True
    return ud


def export_json(user_id: str) -> str:
    """JSON-eksporten. Går altid gennem redaktøren — det er den kopi der
    forlader huset."""
    return json.dumps(export_all(user_id), ensure_ascii=False, indent=2)
