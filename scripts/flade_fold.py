"""E2E-scenariet ``fold`` — Unified Round, Synthesis and Fold gennem den ægte kæde.

Måler det ejeren godkendte visuelle forløb (46-sekunders prototypen, seks
runder): arbejdsrunder før svaret, synteser mellem runderne, hovedfoldningen
når svaret leveres, flere sene runder EFTER hovedfoldningen, manuel udfoldning
og genindlæsning — i Chat Mode og Code Mode.

Udbyderen er en HTTP-server, ikke en monkeypatch: adapterne parser rigtig
NDJSON, og hvert modelkald kan tælles udefra. Skriptet måler kun; dommen
fældes i :func:`vurder`.
"""

from __future__ import annotations

import json
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

MODEL = "probe-model:latest"
MARKOER = "FOLDPROBE"

#: Synteserne — de mellemregninger der skal være synlige i arbejdsgruppen.
SYNTESE_1 = "FOLDPROBE-syntese-et: jeg læser filen først."
SYNTESE_2 = "FOLDPROBE-syntese-to: nu har jeg tallene."
#: Det leverede svar — hovedfoldningen sker når dette er på skærmen.
SVAR = "FOLDPROBE-svar: her er resultatet af arbejdet."
#: Den sene runde EFTER hovedfoldningen.
SEN_RUNDE = "FOLDPROBE-sen-runde: jeg tjekker lige én ting mere."
SEN_SYNTESE = "FOLDPROBE-sen-syntese: det holdt."
SEN_SVAR = "FOLDPROBE-sen-svar: og det var alt."
SVAR_B = "FOLDPROBE-svar-b: den næste del er klar."
SVAR_C = "FOLDPROBE-svar-c: kontrollen er gennemført."
SVAR_D = "FOLDPROBE-svar-d: endnu en del er klar."
SEN_SYNTESE_5 = "FOLDPROBE-syntese-fem: kontrollen er klar."
SEN_SYNTESE_6 = "FOLDPROBE-syntese-seks: arbejdet er afsluttet."


def _stykker(tekst: str) -> list[str]:
    return [tekst[i:i + 7] for i in range(0, len(tekst), 7)]


class FalskFoldUdbyder:
    """Ollama-kompatibel udbyder: seks runder med værktøjskald og synteser.

    Runde 1: syntese + værktøjskald (read_file)
    Runde 2: syntese + værktøjskald (read_file)
    Runde 3–6: svar A–D og fire sene værktøjskald med synteser.
    Efter den sjette runde følger syntese og afsluttende svar E.
    """

    def __init__(self, vaerktoejssti: str, billedsti: str | None = None, videosti: str | None = None) -> None:
        self.vaerktoejssti = vaerktoejssti
        self.billedsti = billedsti
        self.videosti = videosti
        self.kald: list[dict[str, Any]] = []
        self._laas = threading.Lock()
        udbyder = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a: object) -> None:
                pass

            def _send(self, ctype: str, linjer: list[dict]) -> None:
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.end_headers()
                for obj in linjer:
                    self.wfile.write((json.dumps(obj, ensure_ascii=False) + "\n").encode())
                    self.wfile.flush()
                    time.sleep(0.06)

            def do_GET(self) -> None:
                self._send("application/json", [{"models": [{"name": MODEL, "model": MODEL}]}])

            def do_POST(self) -> None:
                raa = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if self.path in ("/api/embeddings", "/api/embed"):
                    # Adapteren varmer værktøjs-embeddings op; uden svar 404'er den.
                    raa_j = json.dumps({"embedding": [0.0] * 8, "embeddings": [[0.0] * 8]}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raa_j)))
                    self.end_headers()
                    self.wfile.write(raa_j)
                    return
                if self.path != "/api/chat":
                    self.send_response(404)
                    self.end_headers()
                    return
                try:
                    # Keep each real tool round visible while the next model
                    # response begins; the local read itself finishes in ms.
                    time.sleep(0.35)
                    self._send("application/x-ndjson", udbyder.manuskript(json.loads(raa)))
                except (BrokenPipeError, ConnectionResetError):  # klienten lukkede selv
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def luk(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def manuskript(self, krop: dict[str, Any]) -> list[dict]:
        beskeder = krop.get("messages") or []
        alt = "\n".join(str(m.get("content") or "") for m in beskeder)
        brugere = [str(m.get("content") or "") for m in beskeder if m.get("role") == "user"]
        sidste = brugere[-1] if brugere else ""
        har_svar = any(m.get("role") == "tool" for m in beskeder)
        antal_svar = sum(1 for m in beskeder if m.get("role") == "tool")
        # Første arbejdsrunde udgiver to flader i ét værktøjsbatch.
        runde = max(0, antal_svar - 1) if self.videosti and antal_svar else antal_svar

        rolle, stykker, vaerktoej = "baggrund", ["ok"], None
        if MARKOER in alt:
            if runde == 0:
                rolle = "runde-1"
                stykker = _stykker(SYNTESE_1)
                vaerktoej = [{"function": {"name": "read_file",
                                           "arguments": {"path": self.vaerktoejssti}}}]
                if self.billedsti:
                    vaerktoej = [{"function": {"name": "publish_file", "arguments": {
                        "filename": "fold-probe-1.png", "source_path": self.billedsti}}}]
                    if self.videosti:
                        vaerktoej.append({"function": {"name": "publish_file", "arguments": {
                            "filename": "fold-probe-video.mp4", "source_path": self.videosti}}})
            elif runde == 1:
                rolle = "runde-2"
                stykker = _stykker(SYNTESE_2)
                vaerktoej = [{"function": {"name": "read_file",
                                           "arguments": {"path": self.vaerktoejssti}}}]
                if self.billedsti:
                    vaerktoej = [{"function": {"name": "publish_file", "arguments": {
                        "filename": "fold-probe-2.png", "source_path": self.billedsti}}}]
            elif runde == 2:
                rolle = "svar"
                stykker = _stykker("[[jarvis:answer]]" + SVAR)
                # Svaret leveres MED et værktøjskald: ellers slutter turen her og de
                # sene runder (4-6) kan aldrig nås i samme tur.
                vaerktoej = [{"function": {"name": "read_file",
                                           "arguments": {"path": self.vaerktoejssti}}}]
            elif runde == 3:
                rolle = "sen-runde-1"
                stykker = _stykker(SEN_RUNDE + "\n[[jarvis:answer]]" + SVAR_B)
                vaerktoej = [{"function": {"name": "read_file",
                                           "arguments": {"path": self.vaerktoejssti}}}]
            elif runde == 4:
                rolle = "sen-runde-2"
                stykker = _stykker(SEN_SYNTESE + "\n[[jarvis:answer]]" + SVAR_C)
                vaerktoej = [{"function": {"name": "read_file",
                                           "arguments": {"path": self.vaerktoejssti}}}]
            elif runde == 5:
                rolle = "sen-runde-3"
                stykker = _stykker(SEN_SYNTESE_5 + "\n[[jarvis:answer]]" + SVAR_D)
                vaerktoej = [{"function": {"name": "read_file",
                                           "arguments": {"path": self.vaerktoejssti}}}]
            else:
                rolle = "sen-svar"
                stykker = _stykker(SEN_SYNTESE_6 + "\n[[jarvis:answer]]" + SEN_SVAR)

        with self._laas:
            self.kald.append({"rolle": rolle, "uddrag": sidste[-200:],
                              "vaerktoejer": len(krop.get("tools") or []),
                              "ts": time.time()})

        linjer: list[dict] = [{"model": MODEL, "done": False,
                               "message": {"role": "assistant", "content": s}} for s in stykker]
        if vaerktoej:
            linjer.append({"model": MODEL, "done": False, "message": {
                "role": "assistant", "content": "", "tool_calls": vaerktoej}})
        linjer.append({"model": MODEL, "done": True, "done_reason": "stop",
                       "message": {"role": "assistant", "content": ""},
                       "prompt_eval_count": 10, "eval_count": 10})
        return linjer

    def antal(self, rolle: str | None = None) -> int:
        """Antal modelkald — samlet, eller kun for én rolle."""
        return sum(1 for k in self.kald if rolle is None or k["rolle"] == rolle)


def koer_browser(desk: Path, env: dict[str, str], log: Path) -> dict[str, Any]:
    res = subprocess.run(["node", str(desk / "proeve-fold-browser.mjs")],
                         cwd=str(desk), env=env, capture_output=True, text=True, timeout=600)
    log.write_text((res.stdout or "") + "\n--- stderr ---\n" + (res.stderr or ""), encoding="utf-8")
    for linje in reversed((res.stdout or "").splitlines()):
        if linje.startswith("MAALING "):
            return json.loads(linje[len("MAALING "):])
    raise RuntimeError(f"browseren gav ingen måling (exit={res.returncode}): {res.stderr[-900:]}")


def vurder(maaling: dict[str, Any], kald: int) -> list[tuple[bool, str, str]]:
    """Ren dom over begge modes: (ok, navn, detalje)."""
    ud: list[tuple[bool, str, str]] = []
    for navn in ("chat", "kode"):
        fase = maaling.get(navn) or {}
        transport = fase.get('transport') or {}
        if transport.get('enabled'):
            requests = transport.get('requests') or []
            ud.append((len(transport.get('breaks') or []) == 2,
                       f'fold[{navn}]: transport afbrudt før og efter svargrænsen', str(transport.get('breaks'))))
            ud.append((sum(r.get('method') == 'POST' for r in requests) == 1,
                       f'fold[{navn}]: genforbindelse opretter ikke en ny tur', str(requests)))
            resume = [r.get('url', '') for r in requests if r.get('method') == 'GET']
            ud.append((len(resume) >= 2 and len({u.split('/subscribe')[0] for u in resume}) == 1,
                       f'fold[{navn}]: begge genforbindelser følger samme run', str(resume)))
        if fase.get("byggetPwa"):
            sw = fase.get("serviceWorker") or {}
            ud.append((bool(sw.get("aktiv") and sw.get("kontrollerer")),
                       f"fold[{navn}]: bygget PWA styres af sin service worker", str(sw)))
        live = fase.get("live") or {}
        tekst = str(live.get("tekst") or "")
        tidslinje = fase.get("timeline") or []
        folds = sum(frame.get("foldet") is True and (i == 0 or not tidslinje[i - 1].get("foldet"))
                    for i, frame in enumerate(tidslinje))
        ud.append((folds == 1, f"fold[{navn}]: præcis én automatisk foldning", str(folds)))
        media_in_work = [frame.get("mediaInWork", 0) for frame in tidslinje]
        media_in_work.extend((fase.get(stage) or {}).get("mediaInWork", 0) for stage in ("live", "udfold", "reload"))
        ud.append((bool(tidslinje) and not any(media_in_work),
                   f"fold[{navn}]: ingen billeder eller videoer i arbejdsrunder", str(max(media_in_work, default=0))))
        mounts = fase.get("mounts") or []
        wire = fase.get("wire") or []
        svar_start = next((i for i, event in enumerate(wire)
                           if event.get("type") == "content_block_start"
                           and (event.get("content_block") or {}).get("code_answer_start")), None)
        forudgaaende_runder = {
            (event.get("content_block") or {}).get("round_key")
            for event in wire[:svar_start] if event.get("type") == "content_block_start"
            and (event.get("content_block") or {}).get("type") == "tool_use"
            and (event.get("content_block") or {}).get("round_key")
        } if svar_start is not None else set()
        ud.append((len(forudgaaende_runder) >= 2,
                   f"fold[{navn}]: to arbejdsrunder før autoritativt svar",
                   f"{len(forudgaaende_runder)} runder før svarmarkør"))
        foerste_svar = next((i for i, frame in enumerate(tidslinje)
                             if "FOLDPROBE-svar:" in str(frame.get("tekst") or "")), None)
        ud.append((SVAR in tekst, f"fold[{navn}]: det leverede svar står på skærmen", tekst[-160:]))
        ud.append((SEN_SVAR in tekst, f"fold[{navn}]: den sene runde er også på skærmen", tekst[-160:]))
        ud.append((any(SYNTESE_1 in str(frame.get("tekst") or "") or SYNTESE_2 in str(frame.get("tekst") or "")
                       for frame in tidslinje),
                   f"fold[{navn}]: syntesen er synlig under arbejdet", str(len(tidslinje))))
        ud.append((int(live.get("foldGrupper") or 0) >= 1,
                   f"fold[{navn}]: der findes en foldet arbejdsgruppe", str(live.get("foldGrupper"))))
        ud.append((live.get("foldet") is True,
                   f"fold[{navn}]: hovedfoldningen er sket (data-aaben=false)", str(live.get("foldet"))))
        ud.append((foerste_svar is not None and any(frame.get("aktive", 0) == 1
                   for frame in tidslinje[foerste_svar:]),
                   f"fold[{navn}]: en sen arbejdsrunde er aktiv efter svaret", str(foerste_svar)))
        ud.append((bool(tidslinje) and all(frame.get("aktive", 0) <= 1 for frame in tidslinje),
                   f"fold[{navn}]: højst én aktiv arbejdsrunde", str(max((f.get("aktive", 0) for f in tidslinje), default=-1))))
        ud.append((foerste_svar is not None and all(frame.get("foldet") for frame in tidslinje[foerste_svar:]),
                   f"fold[{navn}]: hovedet folder ved svaret og forbliver foldet", str(foerste_svar)))
        ud.append((foerste_svar is not None and all(not frame.get("hovedSynligt")
                   for frame in tidslinje[:foerste_svar] if not frame.get("foldet"))
                   and all(frame.get("hovedSynligt") for frame in tidslinje[foerste_svar:]),
                   f"fold[{navn}]: hovedet vises efter foldning", str(foerste_svar)))
        ud.append((bool(tidslinje) and all(not any(str(slot.get('type') or '').startswith('fold-probe-')
                   for slot in (frame.get('dom') or {}).get('slots') or [])
                   for frame in tidslinje if not frame.get('foldet')),
                   f"fold[{navn}]: publicerede flader vises først efter foldning", ""))
        for mark in (SVAR_B, SVAR_C, SVAR_D):
            ud.append((mark in tekst, f"fold[{navn}]: {mark.split(':')[0]} er synligt", tekst[-200:]))
        foer_slots = ((fase.get('efterSvar') or {}).get('dom') or {}).get('slots') or []
        live_slots = (live.get('dom') or {}).get('slots') or []
        foer_rail = ((fase.get('foerTerminal') or {}).get('dom') or {}).get('railNodeId')
        live_rail = (live.get('dom') or {}).get('railNodeId')
        ud_rail = ((fase.get('udfold') or {}).get('dom') or {}).get('railNodeId')
        ud.append((foer_rail is not None and foer_rail == live_rail == ud_rail,
                   f"fold[{navn}]: samme turnode før lagring, efter lagring og ved udfoldning",
                   f"{foer_rail} → {live_rail} → {ud_rail}"))
        foerste_svar_node = next((s for s in foer_slots if s.get('type') == 'answer'
                                   and SVAR in str(s.get('text') or '')), None)
        gemt_svar_node = next((s for s in live_slots if s.get('type') == 'answer'
                               and SVAR in str(s.get('text') or '')), None)
        ud.append((bool(foerste_svar_node and gemt_svar_node
                        and foerste_svar_node.get('id') == gemt_svar_node.get('id')),
                   f"fold[{navn}]: første svar beholder DOM-identitet ved lagring",
                   f"{foerste_svar_node} → {gemt_svar_node}"))
        for mark in (SVAR_B, SVAR_C, SVAR_D, SEN_SVAR):
            synlig_node = next((slot for frame in tidslinje
                                for slot in ((frame.get('dom') or {}).get('slots') or [])
                                if slot.get('type') == 'answer' and mark in str(slot.get('text') or '')), None)
            gemt_node = next((slot for slot in live_slots
                                if slot.get('type') == 'answer' and mark in str(slot.get('text') or '')), None)
            ud.append((bool(synlig_node and gemt_node and synlig_node.get('id') == gemt_node.get('id')),
                       f"fold[{navn}]: {mark.split(':')[0]} beholder DOM-identitet ved lagring",
                       f"{synlig_node} → {gemt_node}"))
        for billednavn in ("fold-probe-1.png", "fold-probe-2.png", "fold-probe-video.mp4"):
            billeder = [m for m in mounts if m.get("alt") == billednavn]
            mounts_af_billede = [m for m in billeder if m.get("kind") == "mount"]
            ud.append((len(mounts_af_billede) == 1 and not any(m.get("kind") == "unmount" for m in billeder),
                       f"fold[{navn}]: {billednavn} bevarer DOM-identitet", str(billeder)))
            slots = (live.get("dom") or {}).get("slots") or []
            placering = next((i for i, slot in enumerate(slots) if slot.get("type") == billednavn), -1)
            svarplacering = next((i for i, slot in enumerate(slots)
                                 if slot.get("type") == "answer" and SEN_SVAR in str(slot.get("text") or "")), -1)
            ud.append((svarplacering >= 0 and placering > svarplacering,
                       f"fold[{navn}]: {billednavn} står efter det samlede svar", str(slots)))
        ud.append((not fase.get("fejl") and not fase.get("fejlLog"),
                   f"fold[{navn}]: ingen side-/konsolfejl",
                   str(fase.get("fejl") or fase.get("fejlLog"))[:200]))
        udfold = fase.get("udfold") or {}
        ud.append((udfold.get("aabenEfter") is True,
                   f"fold[{navn}]: manuel udfoldning åbner gruppen", str(udfold.get("aabenEfter"))))
        ud.append((int(udfold.get("runder") or 0) >= 6,
                   f"fold[{navn}]: alle seks arbejdsrunder kan ses", str(udfold.get("runder"))))
        udfold_slots = (udfold.get('dom') or {}).get('slots') or []
        for marker in ('fold-probe-1.png', 'fold-probe-2.png', 'fold-probe-video.mp4', SVAR):
            def match_slot(slot):
                return (slot.get('type') == marker if marker != SVAR else
                        slot.get('type') == 'answer' and marker in str(slot.get('text') or ''))
            foer = next((slot for slot in live_slots if match_slot(slot)), None)
            efter = next((slot for slot in udfold_slots if match_slot(slot)), None)
            ud.append((bool(foer and efter and foer.get('id') == efter.get('id')),
                       f"fold[{navn}]: {marker.split(':')[0]} beholder DOM-identitet ved udfoldning",
                       f"{foer} → {efter}"))
        for mark in (SYNTESE_1, SYNTESE_2, SEN_RUNDE, SEN_SYNTESE, SEN_SYNTESE_5, SEN_SYNTESE_6):
            ud.append((mark in str(udfold.get("tekst") or ""),
                       f"fold[{navn}]: udfoldning viser {mark.split(':')[0]}", ""))
        reload_ = fase.get("reload") or {}
        reload_slots = (reload_.get("dom") or {}).get("slots") or []
        reload_svar = next((i for i, slot in enumerate(reload_slots)
                            if slot.get("type") == "answer" and SEN_SVAR in str(slot.get("text") or "")), -1)
        for billednavn in ("fold-probe-1.png", "fold-probe-2.png", "fold-probe-video.mp4"):
            plads = next((i for i, slot in enumerate(reload_slots) if slot.get("type") == billednavn), -1)
            ud.append((reload_svar >= 0 and plads > reload_svar,
                       f"fold[{navn}]: {billednavn} bevarer sin plads efter reload", str(reload_slots)))
        ud.append((SVAR in str(reload_.get("tekst") or ""),
                   f"fold[{navn}]: svaret står der efter genindlæsning",
                   str(reload_.get("tekst") or "")[-160:]))
        ud.append((SEN_SVAR in str(reload_.get("tekst") or ""),
                   f"fold[{navn}]: den sene runde står der efter genindlæsning",
                   str(reload_.get("tekst") or "")[-160:]))
        ud.append((int(reload_.get("aabneGrupper") or 0) >= 1,
                   f"fold[{navn}]: manuel udfoldning bevares efter reload", str(reload_.get("aabneGrupper"))))
    ud.append((kald >= 12, "fold: udbyderen fik seks runder pr. mode", f"{kald} kald"))
    return ud
