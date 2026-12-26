"""Optagende fremsendelsesproxy foran en ollama-udbyder (kun til isolerede acceptkoersler).

Hver `/api/chat`-request gemmes (tidspunkt, beskeder, svarets sluttidspunkt og tekst-uddrag) og sendes uaendret videre til den rigtige
udbyder. Formaal: at kunne laese det modellen FAKTISK modtog i den naeste tur (feedback-indhold) i stedet for at gaette ud fra serverkode.
"""
from __future__ import annotations

import http.client
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse


class Optager:
    def __init__(self, maal: str = "http://127.0.0.1:11434") -> None:
        self.kald: list[dict] = []
        self._laas = threading.Lock()
        mp = urlparse(maal)
        optager = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a: object) -> None:
                pass

            def _videre(self) -> None:
                laengde = int(self.headers.get("Content-Length") or 0)
                raa = self.rfile.read(laengde) if laengde else b""
                post = None
                foerste = []
                if self.path.startswith("/api/chat") and raa:
                    try:
                        krop = json.loads(raa)
                        post = {"start": time.time(), "model": krop.get("model"), "beskeder": krop.get("messages"),
                                "vaerktoejer": [t.get("function", {}).get("name") for t in (krop.get("tools") or [])], "svar_tekst": "", "slut_tekst": "",
                                "foerste_byte": None}
                        with optager._laas:
                            optager.kald.append(post)
                    except ValueError:  # ikke-JSON er ikke et modelkald; sendes blot videre
                        post = None
                c = http.client.HTTPConnection(mp.hostname, mp.port, timeout=300)
                c.request(self.command, self.path, body=raa or None, headers={k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length")}
                          | ({"Content-Length": str(len(raa))} if raa else {}))
                r = c.getresponse()
                self.send_response(r.status)
                for k, v in r.getheaders():
                    if k.lower() not in ("transfer-encoding", "connection", "content-length"):
                        self.send_header(k, v)
                self.end_headers()
                try:
                    while True:
                        stykke = r.read1(65536) if hasattr(r, "read1") else r.read(65536)
                        if not stykke:
                            break
                        if post is not None:
                            if post["foerste_byte"] is None:
                                post["foerste_byte"] = time.time()          # TTFT = foerste_byte - start (proxyens egen ur, samme maaleinstrument i begge arme)
                            tekst = stykke.decode("utf-8", "replace")
                            if len(post["svar_tekst"]) < 4000:
                                post["svar_tekst"] += tekst[:4000]
                            post["slut_tekst"] = (post["slut_tekst"] + tekst)[-3000:]      # den sidste ollama-linje bærer prompt_eval_count/eval_count
                        self.wfile.write(stykke)
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):  # klienten lukkede selv
                    pass
                finally:
                    if post is not None:
                        post["slut"] = time.time()
                    c.close()

            do_GET = do_POST = do_DELETE = _videre

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def luk(self) -> None:
        self.server.shutdown()
        self.server.server_close()
