"""Turens content-blokke, samlet i den rækkefølge de faktisk opstod.

Udskilt fra ``visible_runs.py`` (7.290 linjer) 2026-09-09 efter Boy Scout-reglen
— og fordi DeepSeek-harness-spec'ens Fase 0 kræver netop dét først:
*«first extract the nearest coherent stream accumulation/settlement unit with
compatibility re-exports before changing its logic»*.

Enheden er naturlig. Fem stykker tilstand og fire lukninger fulgtes altid ad
gennem koden, og de tjener ét formål: at kunne genfortælle turen som den blev
til — fortælling → værktøj → fortælling — frem for den degraderede
«tekst først, så alle værktøjer»-rækkefølge.

**Hvorfor rækkefølgen er hele pointen.** Uden tekst-segmenter har blok-byggeren
kun én samlet blob og kan placere den ét sted; alle mellemsynteser forsvinder
så ind i det afsluttende svar, og værktøjerne står alene i toppen (målt af
Bjørn 2026-09-02). Uden interleave-loggen kender den ikke ordenen overhovedet.

Objektet ændrer INGEN adfærd. Det er de samme fem variabler og de samme fire
funktioner, flyttet ud af en meget lang funktion og gjort testbare uden at køre
et helt run.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.services.citation_markorer import Kilder


def _markoer_flader(chunk: str, degradations) -> list[dict | None]:
    """Én post pr. degraderingsmarkør i ``chunk``: gatens identitet ved den plads."""
    from core.services.flade_stream_gate import _DEGRADERET

    ved = {d.start: {'surface_id': d.surface_id, 'revision': d.revision} for d in degradations}
    ud: list[dict | None] = []
    pos = chunk.find(_DEGRADERET)
    while pos >= 0:
        ud.append(ved.get(pos))
        pos = chunk.find(_DEGRADERET, pos + len(_DEGRADERET))
    return ud


def _ny_kilder():
    """Én tom `Kilder` — importeret lokalt saa modulet ikke laaser sig fast."""
    from core.services.citation_markorer import Kilder

    return Kilder()


@dataclass
class TurnAccumulator:
    """Samler tekst-segmenter, værktøjskald og deres rækkefølge for én tur."""

    tool_calls: list[dict] = field(default_factory=list)
    tool_results: list[dict] = field(default_factory=list)
    #: Turens web-kilder — ref-id → URL. Samme instans gives til
    #: `FirstPassOutputFilter`, saa citationer kan valideres mens turen skriver.
    #: 2/11-2026: uden den blev `Kilder()` tom, og ALLE `cite`-markører afvist
    #: fail-closed — kontrakten virkede, men kæden var åben i den anden ende.
    kilder: "Kilder" = field(default_factory=lambda: _ny_kilder())
    #: Markører fundet i turens tekst — godkendte OG afviste, som ren metadata.
    #:
    #: 2/11-2026: `CitationKontrakt.fundet` blev fyldt ved hver feed(), men
    #: havde NUL laesere: `visible_runs` tog strengen og kastede fundene vaek.
    #: Metadata var derfor ikke «ikke afleveret» — de laa i en doed liste.
    #: Herfra kan de naa observability uden at den raa syntaks staar i teksten.
    citationer: list[dict] = field(default_factory=list)
    #: 'text' / 'tool' i den orden de kom under streamen.
    interleave: list[str] = field(default_factory=list)
    #: Ét element pr. sammenhængende stykke tekst mellem værktøjskald.
    text_segments: list[str] = field(default_factory=list)
    #: Ét element pr. sammenhængende stykke TÆNKNING mellem værktøjskald.
    #: Samme form som text_segments og af samme grund: uden segmenter kan
    #: tænkningen kun placeres ét sted, og alle mellemtanker falder sammen.
    thinking_segments: list[str] = field(default_factory=list)
    #: [start, seneste] pr. tanke-segment. Forskellen ER tænketiden for netop
    #: DEN tanke. `visible_thinking_trace` måler hele turen under ét og kunne
    #: derfor kun beskrive den samlede blok; med segmenter skal hver tanke
    #: bære sin egen tid, ellers står de alle uden.
    thinking_times: list[list[float]] = field(default_factory=list)
    #: Skills runtimen lagde i prompten for turen (skill_relevance_surface.
    #: skill_flade_event). Staar FOERST i blokkene: opslaget skete foer modellen
    #: skrev et ord.
    skill_surface: dict | None = None
    #: Rundernes etiketter som `tool_use_summary`-blokke — Claude Desktops
    #: egen form: `{type, summary, preceding_tool_use_ids}` (19/9-2026). Foer
    #: blev etiketten kun streamet, saa den var vaek efter en genindlaesning.
    round_labels: list[dict] = field(default_factory=list)
    #: Uret. Injicerbart, så en test kan måle uden at vente.
    ur: object = None
    _quiet_since: float | None = field(default=None, init=False)
    #: Kald-id'er fra runder som hollow-promise-værnet TVANG frem
    #: (``tool_choice="required"``). Et fremtvunget kald er ikke arbejde
    #: Jarvis valgte — det er konsekvensen af at han lovede en handling uden
    #: at udføre den. Uden dette står kaldet efter hans afsluttende besked,
    #: og klientens skillerum flytter sig ned under det (målt 9/10-2026:
    #: 339 af 369 fyringer tvang et kald, overvejende ``bash``/``edit_file``).
    forced_tool_ids: set[str] = field(default_factory=set)
    _segment_open: bool = False
    _thinking_open: bool = False
    #: Autoritativ rundeidentitet (`visible_round_identity`). `round_key` er den aktuelle runde;
    #: segmentnøglerne er parallelle med `text_segments`/`thinking_segments` og sættes ved fødslen.
    round_key: str | None = None
    rounds_begun: list[str] = field(default_factory=list)
    text_segment_keys: list[str | None] = field(default_factory=list)
    thinking_segment_keys: list[str | None] = field(default_factory=list)

    # Live lifecycle v2 (opt-in): kildeordens-arbejdsprojektion og en separat
    # committet leveringstekst. Slukket som standard, så den etablerede
    # persistens-form ikke ændrer sig for kaldere der endnu ikke er migreret.
    content_protocol: bool = False
    delivery_text: str = ''
    delivery_status: str = 'work'
    #: 'runtime' = terminal levering genereret af runtime; 'declared' = modellens egen deklarerede
    #: besvarelse bekræftet uden nyt modelkald (teksten ligger allerede som arbejdsblok).
    delivery_source: str = 'runtime'
    # Producer-owned identities only; never reconstructed from client input.
    render_surface_ids: set[str] = field(default_factory=set, repr=False)
    render_surface_fallbacks: dict[str, str] = field(default_factory=dict, repr=False)
    #: surface_id → {type,title} fra den frigivne fence (kun metadata til evt. fejl-evidens; aldrig indhold)
    render_surface_meta: dict[str, dict] = field(default_factory=dict, repr=False)
    _work_projection: object = field(default=None, repr=False)
    #: ``FladeFejl`` pr. udsendt markør: i arbejdsblokkene og i terminal levering.
    #: Holdes adskilt, så nummeret på en markør peger i den rigtige tekst.
    flade_fejl_arbejde: list = field(default_factory=list, repr=False)
    flade_fejl_levering: list = field(default_factory=list, repr=False)
    #: ``surface_id`` → markørens plads i ``delivery_text`` (arbejdsblokke bærer deres egne).
    flade_bindinger_levering: list = field(default_factory=list, repr=False)

    def add_delivery_text(self, chunk: str, degradations=()) -> None:
        """Føj til terminal levering og bind dens eventuelle markører."""
        from core.services.flade_stream_gate import _DEGRADERET

        foer = self.delivery_text.count(_DEGRADERET)
        for nr, flade in enumerate(_markoer_flader(chunk, degradations), foer):
            if flade:
                self.flade_bindinger_levering.append({**flade, 'nr': nr})
        self.delivery_text += chunk

    def arbejds_tekstblokke(self) -> list[dict]:
        """De levende arbejds-tekstblokke (content-protokol), til reparation på stedet."""
        if not self.content_protocol or self._work_projection is None:
            return []
        self._work_projection.flush_pending()
        return [b for b in self._work_projection.blocks if b.get('type') == 'text']

    def tekst_blok_id(self) -> str:
        """Identiteten på den tekstblok næste tekst lander i; '' uden content-protokol."""
        return self._content().tekst_blok_id() if self.content_protocol else ''

    def begin_round(self, key: str) -> bool:
        """Fødsel af en runde. Idempotent: en kendt runde returnerer False og flytter intet."""
        if key in self.rounds_begun:
            return False
        if self._quiet_since is None:
            self._quiet_since = self._nu()
        self.rounds_begun.append(key)
        self.round_key = key
        # Tekst og tænkning lukkes af rundegrænsen: intet segment krydser en runde.
        self._segment_open = False
        self._luk_tanketid()
        if self._work_projection is not None:
            self._work_projection.start_round()
            self._work_projection.round_key = key
        return True

    def _content(self):
        if self._work_projection is None:
            from core.services.visible_content_phases import WorkContentProjection
            self._work_projection = WorkContentProjection()
            self._work_projection.round_key = self.round_key
        return self._work_projection

    # ── tekst ────────────────────────────────────────────────────────────
    def quiet_seconds(self) -> float:
        """Tid siden sidste synlige tekst eller første runde uden tekst."""
        return 0.0 if self._quiet_since is None else max(0.0, self._nu() - self._quiet_since)

    def add_text(self, chunk: str, degradations=()) -> None:
        """Læg tekst i det ÅBNE segment, eller åbn et nyt.

        Et segment lukkes af et værktøjskald — det er dét der gør at to
        fortællinger omkring et kald ikke smelter sammen til én.
        """
        if not chunk:
            return
        if chunk.strip():
            self._quiet_since = self._nu()
        if self.content_protocol:
            projektion = self._content()
            projektion.flade_koe.extend(_markoer_flader(chunk, degradations))
            projektion.add_text(chunk)
        if self._segment_open and self.text_segments:
            self.text_segments[-1] += chunk
        else:
            self.text_segments.append(chunk)
            self.text_segment_keys.append(self.round_key)
            self._segment_open = True

    def stamp_closing_boundary(self) -> None:
        """Stempl det bekræftede svar som terminal grænse (se projektionens metode)."""
        if self._work_projection is not None:
            self._work_projection.stamp_closing_boundary()

    def mark_forced_round(self) -> None:
        """Et værn tvang endnu en runde — tekst indtil her var et afvist løfte."""
        if self._work_projection is not None:
            self._work_projection.mark_forced_round()

    def mark_round_partial(self) -> None:
        """Husk hvor rundens forsøg begynder, så et retry kan kassere det (C11)."""
        self._partial_mark = (
            len(self.text_segments), len(self.text_segment_keys), len(self.thinking_segments),
            len(self.thinking_segment_keys), self._segment_open,
            self._work_projection.mark() if self._work_projection is not None else None,
            len(self.flade_fejl_arbejde), self._quiet_since,
        )

    def discard_round_partial(self) -> None:
        """Kassér det det fejlede forsøg har streamet; ingen effekt uden et mærke."""
        mark = getattr(self, '_partial_mark', None)
        if mark is None:
            return
        segs, keys, thinks, think_keys, was_open, proj, fejl, self._quiet_since = mark
        del self.flade_fejl_arbejde[fejl:]  # kasserede markører tæller ikke med
        del self.text_segments[segs:], self.text_segment_keys[keys:]
        del self.thinking_segments[thinks:], self.thinking_segment_keys[think_keys:]
        self._segment_open = was_open
        self._thinking_open = False
        if self._work_projection is not None:
            self._work_projection.discard_since(proj if proj is not None else (0, None))

    def declared_closing_answer(self, reject=None) -> str:
        """Se ``WorkContentProjection.declared_closing_answer``; tom uden content-protokol."""
        if not self.content_protocol or self._work_projection is None:
            return ''
        return self._work_projection.declared_closing_answer(reject)

    def toolless_closing_answer(self, reject=None) -> str:
        """Se ``WorkContentProjection.toolless_closing_answer``; tom uden content-protokol."""
        if not self.content_protocol or self._work_projection is None:
            return ''
        return self._work_projection.toolless_closing_answer(reject)

    def close_segment(self) -> None:
        self._segment_open = False

    # ── rækkefølge ───────────────────────────────────────────────────────
    def note_text(self) -> None:
        self._luk_tanketid()
        self.interleave.append("text")

    _rejected: set[tuple[str | None, str]] = field(default_factory=set, init=False)

    def reject_announcements(self, calls: list[dict]) -> None:
        """Remember refused proposals without moving the live parser's block indices."""
        if self.content_protocol:
            self._rejected.update((self.round_key, str(c["id"])) for c in calls
                                  if isinstance(c, dict) and c.get("id"))

    def note_tool(self, call: dict | None = None) -> None:
        if self.content_protocol:
            self._content().announce_tool(call)
        self._luk_tanketid()
        self.interleave.append("tool")

    def _luk_tanketid(self) -> None:
        """En tanke varer til det NÆSTE begynder — ikke til dens sidste token.

        17/9-2026: desk målte live fra tanken startede til næste blok (7 s),
        mens den gemte blok kun talte tiden tanke-teksten strømmede (0,4-1,7 s).
        Bjørn så tallet forsvinde når serverens besked overtog efter turen. Nu
        er det samme mål begge steder: modellens tid fra tanken begyndte til
        den gik videre til tekst eller et kald.
        """
        if self._thinking_open and self.thinking_times:
            self.thinking_times[-1][1] = self._nu()
        self._thinking_open = False

    # ── værktøjskald ─────────────────────────────────────────────────────
    def add_tools(
        self, tool_calls: list | None, results: list | None, *,
        forced: bool = False,
    ) -> None:
        """Optag et batch af kald og deres resultater. Kaster ALDRIG.

        En fejl i blok-opsamlingen må ikke forplante sig ind i streamet: så
        ville en kosmetisk detalje kunne afbryde et svar der ellers virkede.

        ``forced=True`` markerer at runden blev TVUNGET frem af
        hollow-promise-værnet (``tool_choice="required"``). Kaldet er ægte
        nok — det kørte — men det er ikke arbejde Jarvis valgte, og det må
        derfor flyttes op før hans afsluttende besked (se
        ``_med_interne_kald_foer_svaret``).
        """
        try:
            new_calls: list[dict] = []
            new_results: list[dict] = []
            # Kort-niveau-dedup (acceptrække 16): samme (runde, tool_use_id) må
            # kun blive ét kort, uanset retry/genforbindelse/ydre+indre batch.
            # Første skrivning vinder — som `saet_disposition`. Tomme id'er
            # dedupliceres aldrig (de kan ikke identificeres).
            _set_kald = {(c.get("round_key"), c.get("id")) for c in self.tool_calls if c.get("id")}
            _set_res = {
                (r.get("round_key"), r.get("tool_use_id"))
                for r in self.tool_results if r.get("tool_use_id")
            }
            for tc in (tool_calls or []):
                fn = (tc.get("function") or {}) if isinstance(tc, dict) else {}
                _tid = str((tc.get("id") if isinstance(tc, dict) else "") or "")
                if _tid:
                    _nk = (self.round_key or None, _tid)
                    if _nk in _set_kald:
                        continue
                    _set_kald.add(_nk)
                from core.services.tool_client_projection import project_tool_arguments
                call_entry = {
                    **({"round_key": self.round_key} if self.round_key else {}),
                    "id": _tid,
                    "name": str(
                        fn.get("name")
                        or (tc.get("name") if isinstance(tc, dict) else None)
                        or "tool"
                    ),
                    "input": project_tool_arguments(coerce_tool_input(
                        fn.get("arguments")
                        if fn.get("arguments") is not None
                        else (tc.get("input") if isinstance(tc, dict) else None)
                    )),
                }
                self.tool_calls.append(call_entry)
                new_calls.append(call_entry)
                if forced and _tid:
                    self.forced_tool_ids.add(_tid)
            # Udfaldet foelger med — med SAMME regel som stroemmen, saa en fejl
            # der stod alene live ogsaa staar alene efter genindlaesning. Her
            # stod «done»/False hardkodet: 4.885 af 4.885 gemte resultater paa
            # CT105 var succeser (maalt 18/9-2026).
            from core.services.visible_followup_events import er_fejlstatus
            from core.services.visible_ptc_progress import ObservedResults
            _navne = {c["id"]: c["name"] for c in self.tool_calls if c.get("id")}
            for r in (results or []):
                _rid = str(getattr(r, "tool_call_id", "") or "")
                if _rid:
                    _rk2 = (self.round_key or None, _rid)
                    if _rk2 in _set_res:
                        continue
                    _set_res.add(_rk2)
                fejl = er_fejlstatus(getattr(r, "status", ""))
                from core.services.tool_client_projection import project_tool_result
                res_entry = {
                    **({"round_key": self.round_key} if self.round_key else {}),
                    "tool_use_id": str(getattr(r, "tool_call_id", "") or ""),
                    "status": "error" if fejl else "done",
                    "content": project_tool_result(
                        str(getattr(r, "content", "") or ""),
                        str(getattr(r, "status", "") or ""),
                    ),
                    "is_error": fejl,
                }
                from core.services.tool_client_projection import _enabled as projection_enabled
                if not fejl and projection_enabled():
                    try:
                        from core.services.registered_tool_cards import verify_card
                        card = getattr(r, 'client_card', None)
                        if (isinstance(card, dict) and card.get('tool') == getattr(r, 'tool_name', '')
                                and verify_card(card, session_id=card.get('session_id', ''))):
                            res_entry['registered_card'] = card
                    except Exception:
                        pass  # unprovable cards never change the model/tool result
                if (isinstance(results, ObservedResults) and _navne.get(_rid) == "run_code"
                        and getattr(r, "tool_name", "") == "run_code"):
                    children = results.for_history(self.round_key, _rid)
                    if children:
                        res_entry["ptc_children"] = children
                self.tool_results.append(res_entry)
                new_results.append(res_entry)
                # Kilden registreres hvor resultatet passerer, saa begge
                # kaldesteder af add_tools daekkes af ét sted.
                _navn = _navne.get(str(getattr(r, "tool_call_id", "") or ""), "")
                if _navn.startswith("web_"):
                    try:
                        import json as _json

                        self.registrer_web_kilder(
                            _navn, _json.loads(str(getattr(r, "content", "") or "") or "{}")
                        )
                    except Exception:
                        # Indholdet er ikke JSON (fx en rå fejltekst) — der er
                        # ingen kilder at hente, og det er ikke en fejl.
                        pass
            if self.content_protocol and (new_calls or new_results):
                self._content().settle_tools(new_calls, new_results)
        except Exception:
            # Blok-opsamlingen er kosmetisk: fejler den, er konsekvensen kun at
            # et vaerktoejskald mangler sin blok — aldrig at svaret vaelter.
            pass

    def registrer_citationer(self, fundet: object) -> None:
        """Saml filterets fund i turen. Kaster ALDRIG.

        Kaldes fra `visible_runs` EFTER filterets feed/flush. En fejl her maa
        aldrig kunne vaelte et svar der ellers virkede — konsekvensen er kun at
        en citation ikke bliver sporet.
        """
        try:
            for fund in fundet or []:
                til_metadata = getattr(fund, "til_metadata", None)
                if til_metadata is None:
                    continue
                post = til_metadata(self.kilder)
                if isinstance(post, dict):
                    self.citationer.append(post)
        except Exception:  # sporing må aldrig vælte et svar der ellers virkede
            return

    # ── kilder ───────────────────────────────────────────────────────────
    def registrer_web_kilder(self, tool_name: str, result: object) -> None:
        """Registrér web-kilder fra ét tool-resultat. Kaster ALDRIG.

        Kun web-værktøjer kan være kilder: en `bash`-kommando eller et
        `read_file` er arbejde, ikke proveniens. En fejlet søgning bærer
        ingen brugbare kilder, og en URL der ikke kan linkes til må ikke
        kunne citeres som om den kan — ellers arver en opdigtet ref en
        andens troværdighed.
        """
        try:
            if not str(tool_name or "").startswith("web_"):
                return
            if not isinstance(result, dict) or result.get("status") == "error":
                return
            from core.tools.simple_tools_web import _ref_for_url

            for r in result.get("results") or []:
                if not isinstance(r, dict):
                    continue
                url = str(r.get("url") or "").strip()
                ref = _ref_for_url(url)
                if ref and url.lower().startswith(("http://", "https://")):
                    self.kilder.tilfoej(ref, url)
        except Exception:
            # En kilde der ikke kunne registreres må aldrig kunne vælte turen.
            # Konsekvensen er kun at citationen afvises — som den gjorde før.
            return

    # ── tænkning ─────────────────────────────────────────────────────────
    def add_thinking(self, chunk: str) -> None:
        """Læg reasoning i det ÅBNE tanke-segment, eller åbn et nyt.

        Et segment lukkes af tekst eller et værktøjskald — præcis som
        tekst-segmenterne. Derfor bliver «tænk → kald → tænk → svar» til fire
        blokke i den rækkefølge det skete, i stedet for én tanke i toppen.
        """
        if not chunk:
            return
        # REN WHITESPACE ÅBNER IKKE EN TANKE (målt 28/10-2026).
        #
        # DeepSeek sender «\n\n» som reasoning-delta. Det åbnede et TOMT
        # tanke-segment, satte `_segment_open = False` — så tekst-segmentet blev
        # lukket midt i en sætning — og lagde et 'think'-mærke i interleave som
        # `_build_turn_blocks` bagefter filtrerede væk (en tom tanke har ingen
        # blok). Tilbage stod to tekstblokke uden noget imellem, og klienten
        # tegnede dem som to afsnit: «(In» + «gen nye fund …», «J» + «eg
        # tjekker …».
        #
        # Målt over 4.000 gemte beskeder: 162 ramt — 107 i auto-sessioner og 55
        # i almindelige samtaler. Det blev SET i wakeup- og autonome runs fordi
        # de vises som genindlæst `content_json`; en almindelig tur streames
        # live og samles i klientens egen akkumulator, så bruddet først dukker
        # op når tråden genindlæses.
        #
        # Whitespace INDE i en åben tanke er stadig gyldigt indhold — kun det
        # at ÅBNE en tanke på ren luft er forkert.
        if not chunk.strip() and not self._thinking_open:
            return
        if self.content_protocol:
            self._content().add_thinking(chunk)
        nu = self._nu()
        if not self._thinking_open:
            self.thinking_segments.append("")
            self.thinking_segment_keys.append(self.round_key)
            self.thinking_times.append([nu, nu])
            self.interleave.append("think")
            self._thinking_open = True
            # EN TANKE LUKKER IKKE TEKSTEN (målt 28/10-2026, anden runde).
            #
            # Her stod `self._segment_open = False`, og det modsagde
            # `add_text`s egen docstring: «Et segment lukkes af et
            # værktøjskald». Konsekvensen var at en ÆGTE tanke midt i et ord
            # rev teksten over i to segmenter, som `_build_turn_blocks` lagde
            # ved hver sin markør — og klienten tegnede dem som to afsnit.
            #
            # Målt i `auto-heartbeat` 28/10 kl. 15:53, dvs. EFTER
            # whitespace-fixet kl. 15:38: tre ord revet over i ÉN besked —
            # «K|larsignal», «Jeg har|tjekket», «Der|er ingen». Det første fix
            # dækkede kun TOM luft; her var tanken 11 tegn ægte indhold
            # («inbox tool.»), så det fyrede ikke.
            #
            # Rækkefølgen bliver text → think i stedet for text → think → text.
            # Det er en usynlig unøjagtighed (tanken er foldet sammen i UI'et),
            # og den er langt billigere end et ord der er revet midt over.
        self.thinking_segments[-1] += chunk
        self.thinking_times[-1][1] = nu

    def close_thinking(self) -> None:
        self._thinking_open = False

    def _nu(self) -> float:
        if callable(self.ur):
            return float(self.ur())
        import time
        return time.monotonic()

    def thinking_seconds(self) -> list[float | None]:
        """Sekunder pr. tanke-segment; None hvor der ikke blev maalt noget.

        `None` og `0` er ikke det samme: `0` ville staa som «Tænkte i 0 s» paa
        en tanke vi bare ikke naaede at tage tid paa.
        """
        ud: list[float | None] = []
        for par in self.thinking_times:
            d = par[1] - par[0]
            ud.append(d if d > 0 else None)
        return ud

    # ── runde-etiketter ─────────────────────────────────────────────────
    def add_round_label(self, etik: dict) -> None:
        """Gem en runde-etiket som den blok Claude Desktop selv gemmer.

        Samme etiket kan komme to gange (streamet ved naeste rundes start, og
        hoestet igen ved turens slutning) — den gemmes én gang. Uden kald-ids
        kan den ikke haefte sig paa sin runde, og saa gemmes den slet ikke.
        """
        if not isinstance(etik, dict):
            return
        ids = etik.get("tool_use_ids")
        if not isinstance(ids, list) or not ids or not all(
            isinstance(i, str) and i.strip() and "\0" not in i for i in ids
        ):
            return
        key = etik.get("round_key")
        if key is not None and not isinstance(key, str):
            return
        summary = etik.get("etiket")
        resume = etik.get("tanke_resume")
        if any(value is not None and not isinstance(value, str) for value in (summary, resume)):
            return
        summary = (summary or "").strip()
        resume = (resume or "").strip()
        if not summary and not resume:
            return

        # Som i livevisningen kan etiketten og resuméet ankomme hver for sig.
        # Et tomt felt må aldrig fjerne den anden halvdel ved genafspilning.
        for block in self.round_labels:
            if block.get("round_key") == (key or None) and block["preceding_tool_use_ids"] == ids:
                if summary:
                    block["summary"] = summary
                if resume:
                    block["thinking_summary"] = resume
                return
        self.round_labels.append({
            "type": "tool_use_summary",
            **({"round_key": key} if key else {}),
            "summary": summary,
            "preceding_tool_use_ids": list(ids),
            **({"thinking_summary": resume} if resume else {}),
        })

    # ── udtag ────────────────────────────────────────────────────────────
    def build_blocks(self, text: str) -> list[dict]:
        """Den kanoniske blok-liste for turen."""
        if self.content_protocol:
            from core.services.visible_answer_boundary import without_rejected_calls
            krop = without_rejected_calls(self._content().snapshot(), self._rejected)
            if self.round_labels:
                krop = [*krop, *[dict(b) for b in self.round_labels]]
            if self.delivery_text and self.delivery_source != 'declared':
                terminal_block = {
                    "type": "text",
                    "text": self.delivery_text,
                    "phase": "final_answer",
                    "delivery": "terminal",
                    "delivery_status": self.delivery_status,
                }
                if self.round_key:
                    terminal_block["round_key"] = self.round_key
                if self.flade_bindinger_levering:
                    terminal_block["flade_bindinger"] = list(self.flade_bindinger_levering)
                krop.append(terminal_block)
            elif not krop and text:
                from core.services.visible_content_phases import project_work_blocks
                krop = project_work_blocks([{"type": "text", "text": text}])
            if self.skill_surface:
                return [dict(self.skill_surface), *krop]
            return krop
        from core.services.visible_turn_blocks import (
            _build_turn_blocks,
            _mark_text_phases,
        )
        blokke = _build_turn_blocks(
            text=text,
            tool_calls=self.tool_calls,
            tool_results=self.tool_results,
            interleave=self.interleave,
            text_segments=self.text_segments,
            thinking_segments=self.thinking_segments,
            thinking_seconds=self.thinking_seconds(),
            text_segment_keys=self.text_segment_keys,
            thinking_segment_keys=self.thinking_segment_keys,
        )
        # Etiketterne SIDST blandt arbejdet, men FØR det sidste svar.
        #
        # De hæfter sig på deres kald via `preceding_tool_use_ids`, ikke på en
        # plads i listen, så opslaget er ligeglad med hvor de står. Men
        # klienten TEGNER i rækkefølge, og desks rækkemodel lægger alt efter
        # sidste værktøjskald i svar-sektionen. Lå etiketterne bagest, havnede
        # de præcis dér hvor det endelige svar skulle stå.
        #
        # Målt 28/9-2026: 4.027 `tool_use_summary`-blokke lå efter svaret på
        # syv dage — i 791 beskeder, altså ~5 pr. besked — og andelen af
        # beskeder der ikke slutter i tekst sprang fra 2 % til 76 % den 19/9,
        # da etiketterne begyndte at blive gemt. Bjørn så det som «et
        # værktøjskald og en syntese i stedet for den endelige besked», og
        # læste det som om Jarvis arbejdede videre efter at have svaret. Det
        # gjorde han ikke: 913 af hans 919 gemninger ligger FØR svaret.
        #
        # Midt i blokkene ville stadig dele en runde op — derfor ikke dér.
        # Lige før den sidste tekstblok er både efter alt arbejdet og før
        # svaret.
        etiketter = [dict(b) for b in self.round_labels]
        krop = _med_etiketter_foer_svaret(blokke, etiketter)
        # Og halen efter svaret flyttes op, så turens sidste tekstblok ER den
        # sidste blok. Klienten sætter skillerummet ved det sidste
        # værktøjskald; uden dette bliver et internt kald EFTER beskeden til
        # «svaret», og beskeden selv til et mellemsvar (målt 8/10-2026).
        krop = _med_interne_kald_foer_svaret(krop, forced_ids=self.forced_tool_ids)
        # Fasen sættes EFTER omorganiseringen — ikke før.
        #
        # ``_build_turn_blocks`` markerer fasen mens blokkene endnu står i den
        # rækkefølge de blev streamet. Flytter ``_med_interne_kald_foer_svaret``
        # bagefter et fremtvunget kald op foran svaret, beskriver fasen en
        # rækkefølge der ikke findes længere: svaret stod efter kaldet da den
        # blev sat, men står nu før det — og desk lægger alt med
        # ``phase === 'commentary'`` i arbejdsblokken (``chatFlowModel.ts``).
        # Resultatet var præcis den foldning Bjørn så: svaret forsvandt ind i
        # arbejdet, og kvitteringen blev det synlige svar.
        #
        # Målt 26/10-2026: formen «svar skrevet, så tvunget kald» gav
        # ``phase=commentary`` på det der var turens eneste svar.
        krop = _mark_text_phases(krop)
        extras = {(r.get("round_key"), r["tool_use_id"]): r for r in self.tool_results
                  if r.get("tool_use_id") and (r.get("ptc_children") or r.get("registered_card"))}
        for block in krop:
            if block.get("type") != "tool_result" or not extras:
                continue
            result = extras.get((block.get("round_key"), block.get("tool_use_id")))
            if result:
                for field in ("ptc_children", "registered_card"):
                    if result.get(field):
                        block[field] = result[field]
        if self.skill_surface:
            return [dict(self.skill_surface), *krop]
        return krop


def _med_etiketter_foer_svaret(
    blokke: list[dict], etiketter: list[dict],
) -> list[dict]:
    """Læg etiketterne ind lige før den sidste tekstblok.

    Uden en tekstblok er der intet svar at beskytte, og så står de bagest som
    før — det er tilfældet hvor turen kun er arbejde.
    """
    if not etiketter:
        return list(blokke)
    sidste_tekst = -1
    for i, b in enumerate(blokke):
        if isinstance(b, dict) and b.get("type") == "text" and str(b.get("text") or "").strip():
            sidste_tekst = i
    if sidste_tekst < 0:
        return [*blokke, *etiketter]
    return [*blokke[:sidste_tekst], *etiketter, *blokke[sidste_tekst:]]


def _med_interne_kald_foer_svaret(
    blokke: list[dict], *, forced_ids: set[str] | None = None,
) -> list[dict]:
    """Flyt INTERNE bogførings-kald op FØR svaret, så svaret står sidst.

    Klienten sætter skillerummet ved det sidste værktøjskald
    (``raekkeModel.ts``): tekst FØR det bliver «mellemsvar», og alt efter
    læses som arbejde. Lægger Jarvis et internt kald efter sin afsluttende
    besked, flytter skillerummet sig ned under kaldet — og så står
    kvitteringen som det egentlige svar, mens beskeden bliver et mellemsvar.

    Målt 8/10-2026: i vejr-tråden lå et ``decision_create`` efter den
    afsluttende tekst, og kvitteringen landede efter svaret. Bjørn rettede
    det: «vi skal have lært dit ikk at lave extra kald efter din endelig
    besked». Reglen stod allerede i VISIBLE_CHAT_RULES.md og blev brudt
    gentagne gange — derfor flyttes halen mekanisk i stedet for at blive
    bedt om.

    **Kun interne kald — og fremtvungne kald.** Et rigtigt værktøj efter
    teksten er arbejde der faktisk skete i den rækkefølge, og rækkefølgen må
    ikke omskrives (kontrakten fra 2026-09-02: blokkene fortæller turen som
    den blev til). To ting flyttes derfor:

    * kald der står på listen over bogførings-værktøjer, og
    * kald hvis id står i ``forced_ids`` — runder som hollow-promise-værnet
      TVANG frem med ``tool_choice="required"``.

    Det andet er ikke en omskrivning af historien: et fremtvunget kald er
    ikke arbejde Jarvis valgte, det er konsekvensen af at han lovede en
    handling uden at udføre den. Målt 9/10-2026: 339 af 369 fyringer tvang
    et kald — overvejende ``bash`` og ``edit_file``, altså rigtige værktøjer
    som listen over bogførings-kald aldrig fangede. Det var præcis dem Bjørn
    så ligge efter svaret.

    **Ankeret er det sidste kald Jarvis selv valgte — ikke den sidste
    tekstblok.** Den første udgave ankrede på teksten og ramte derfor kun
    kald der lå allersidst. Målt 9/10-2026 var den dominerende form et kald
    i MIDTEN: et 2.413-tegns svar, så ``suggest_next_task``, så en kort
    afrunding. Ankret på den sidste tekstblok (afrundingen) fandt ingen hale
    og flyttede intet — så det rigtige svar blev liggende i «arbejde» mens
    afrundingen blev «svaret». 9 af 13 fyrede runs havde netop denne form.
    Flytningen sker derfor i hele halen efter det sidste rigtige kald: alt
    ikke-tekst op foran halens tekst, så turen slutter i tekst.
    """
    # Progress-sporet er en FLAD liste uden fortælling, lagt bagest af
    # ``_build_turn_blocks`` (ét element pr. kald, i kald-rækkefølge). Det er
    # ikke turens historie og holdes udenfor — ellers skubbede en flytning
    # 54 sporblokke rundt i hver gemt besked.
    skel = len(blokke)
    while skel and str((blokke[skel - 1] or {}).get("type") or "") == "progress":
        skel -= 1
    kerne, progress = blokke[:skel], blokke[skel:]
    if not kerne:
        return list(blokke)

    _tvungne = forced_ids or set()

    def _flytbar(b: dict) -> bool:
        if str(b.get("name") or "") in _INTERNE_HALE_VAERKTOEJER:
            return True
        return str(b.get("id") or "") in _tvungne

    anker = -1
    for i, b in enumerate(kerne):
        if b.get("type") == "tool_use" and not _flytbar(b):
            anker = i
    if anker >= 0:
        hale = kerne[anker + 1:]
        if not hale:
            return list(blokke)
        if not all(_flytbar(b) for b in hale if b.get("type") == "tool_use"):
            return list(blokke)
        flyt = [b for b in hale if b.get("type") != "text"]
        tekst = [b for b in hale if b.get("type") == "text"]
        # Kun når der både er en tekst at beskytte og noget at flytte.
        if not flyt or not tekst:
            return list(blokke)
        # Indbyrdes rækkefølge bevares — kun placeringen flyttes.
        return [*kerne[:anker + 1], *flyt, *tekst, *progress]

    # Ingen rigtige kald i turen: svaret er den sidste tekstblok, og halen
    # efter den flyttes op foran den (reglen fra 8/10-2026, uændret).
    sidste_tekst = -1
    for i, b in enumerate(kerne):
        if b.get("type") == "text" and str(b.get("text") or "").strip():
            sidste_tekst = i
    if sidste_tekst < 0:
        return list(blokke)
    hale = kerne[sidste_tekst + 1:]
    if not hale:
        return list(blokke)
    if not all(_flytbar(b) for b in hale if b.get("type") == "tool_use"):
        return list(blokke)
    return [*kerne[:sidste_tekst], *hale, kerne[sidste_tekst], *progress]


#: Værktøjer der er AFSLUTNING, ikke arbejde — de bogfører, husker eller
#: tilbyder det næste skridt. Ligger de efter den sidste tekstblok, er det
#: ikke fordi arbejdet fortsatte; det er fordi beskeden blev skrevet først.
#: Sideopgaven 8/10-2026 navngav de fire første; resten er samme form.
_INTERNE_HALE_VAERKTOEJER = frozenset({
    "decision_create",
    "remember_this",
    "flag_side_task",
    "suggest_next_task",
    "activate_side_task",
    "dismiss_side_task",
    "update_side_task",
    "write_handover",
    "note_add",
    "set_flag",
    "clear_flag",
    "memory_upsert_section",
})


def coerce_tool_input(raw: object) -> dict:
    """Normalisér tool-input til et DICT.

    OpenAI-stil ``tool_calls`` bærer ``function.arguments`` som en JSON-STRENG.
    Uden parsing gemmer ``content_json`` en rå streng som klienten renderer
    garbled — og som er en dobbelt-sandhed mod resten, der er dicts.
    Kaster aldrig.
    """
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}
