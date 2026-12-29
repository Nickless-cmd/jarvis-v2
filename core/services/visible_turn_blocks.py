"""Den kanoniske content-blok-array for en assistent-tur (spec §4).

Udskilt fra ``visible_runs.py`` (7.078 linjer) 2026-09-02 efter Boy Scout-reglen,
før rækkefølge-fejlen nedenfor blev rettet. Enheden er naturlig: én funktion med
ét ansvar — at oversætte en turs tekst, værktøjskald og resultater til den
rækkefølge klienten skal vise dem i.

## Fejlen der udløste udskillelsen (Bjørn 2026-09-02)

«Under streaming vises synteser og resultater korrekt, men når streaming
slutter falder hans synteser sammen og tool results bliver flyttet op i toppen
af beskeden.»

Målt på en ægte tur: content_json havde 22 blokke — 7 tool_use, 7 tool_result,
**1** text og 7 tomme progress. Alle værktøjer lå på index 0-13, teksten på 14.

Årsagen var at builderen kun fik ÉN samlet tekst-streng. Interleave-loggen
kendte godt rækkefølgen, men når al tekst er smeltet til én blob, kan den kun
placeres ét sted — og valget faldt på den SIDSTE text-markør (for at undgå at
hele svaret hoppede op foran kortene). Resultatet: mellemsynteserne forsvandt
ind i den afsluttende blob, og værktøjerne stod alene i toppen.

Rettelsen er at bevare tekst-SEGMENTER: ét pr. sammenhængende stykke tekst
mellem værktøjskald. Så kan hvert segment lægges hvor det hører hjemme, og
tråden læses som den blev til: fortælling → værktøj → fortælling.
"""

from __future__ import annotations


def _tool_label(tool_name: str, arguments: dict | None = None) -> str:
    """Narrationen for ét værktøjskald — samme tekst som live-visningen brugte.

    Importeres dovent fra ``visible_runs`` for at undgå en cirkulær import:
    visible_runs re-eksporterer _build_turn_blocks herfra.
    """
    from core.services.visible_runs import _tool_label as _impl

    return _impl(tool_name, arguments)


def _effektklasse(tool_name: str, arguments: dict | None = None) -> str:
    """Effektklassen for et værktøjskald, så klienten kan beskrive ukendte værktøjer."""
    from core.services.execution_budget import effektklasse

    return effektklasse(tool_name, arguments)


def _tool_hint(tool_name: str, arguments: dict | None = None) -> str:
    """Emnet alene — «git status», «raekkeModel.ts», uden label foran.

    Klienten sætter selv værktøjets ikon foran, så labelen («Kører kommando»)
    hører ikke her. Bjørn 23/9-2026: «Kører kommando skal helt væk og
    erstattes af ikone».
    """
    from core.services.visible_runs import _tool_hint as _impl

    return _impl(tool_name, arguments)


def _result_index(calls: list[dict], results: list[dict]) -> dict[tuple[str | None, str], dict]:
    """Knyt resultat til (runde, kald). Kun et entydigt par må mangle rundestempel."""
    from collections import Counter

    call_counts = Counter(str(c.get("id") or "") for c in calls)
    result_counts = Counter(str(r.get("tool_use_id") or "") for r in results)
    rounds = {str(c.get("id") or ""): c.get("round_key") or None for c in calls}
    index = {}
    for result in results:
        tid = str(result.get("tool_use_id") or "")
        if not tid:
            continue
        key = result.get("round_key") or None
        unique = call_counts[tid] == result_counts[tid] == 1
        if unique and (key is None or rounds[tid] is None):
            key = rounds[tid]
        elif key is None:
            continue
        index[key, tid] = result
    return index


def _build_progress_blocks(
    tool_calls: list[dict], tool_results: list[dict], *,
    result_index: dict[tuple[str | None, str], dict] | None = None,
) -> list[dict]:
    """Byg det FLADE progress-spor for en tur (spec §5).

    Ét ``progress``-element pr. tool-kald i kald-rækkefølge. ``message`` er
    ``_tool_label(name, input)`` — nøjagtig den narration den live
    ``working_step`` viste før exec (deterministisk fra name+args). ``status``
    settles fra tool_result (error hvis fejlet, ellers done). ``parent_tool_use_id``
    er altid ``None`` (fladt — træet kræver spawn-plumbing der ikke findes endnu).
    Ren funktion; sikker at teste isoleret."""
    results = result_index if result_index is not None else _result_index(tool_calls or [], tool_results or [])
    out: list[dict] = []
    for tc in (tool_calls or []):
        tid = str(tc.get("id") or "")
        name = str(tc.get("name") or "tool")
        raw_input = tc.get("input") or {}
        if isinstance(raw_input, str):
            try:
                import json as _json
                raw_input = _json.loads(raw_input)
            except Exception:
                raw_input = {}
        args = raw_input if isinstance(raw_input, dict) else {}
        try:
            message = _tool_label(name, args)
            hint = _tool_hint(name, args)
        except Exception:
            message = name
            hint = ""
        r = results.get((tc.get("round_key") or None, tid))
        status = "done"
        if r is not None and (
            r.get("is_error") or str(r.get("status") or "") == "error"
        ):
            status = "error"
        out.append({
            "type": "progress",
            "tool_use_id": tid,
            "parent_tool_use_id": None,
            # `tool` + `hint` (23/9-2026): klienten tegner værktøjets ikon og
            # emnet ved siden af hinanden i stedet for at vise label-teksten
            # råt. `message` bliver som den var — Discord og liveness-linjen
            # læser stadig den flade tekst.
            "tool": name,
            "hint": str(hint or ""),
            "message": str(message or name),
            "status": status,
        })
    return out


def _tanke_blok(par: tuple) -> dict:
    """Én tanke-blok. Halen er nok: klienten viser den foldet ud, og en hel
    raesonnering kan vaere titusinder af tegn — hele teksten bliver i
    ``reasoning_content``.

    Varigheden udelades naar den ikke blev maalt. «Taenkte i 0 s» ville vaere en
    paastand vi ikke har daekning for, og klienten falder selv tilbage paa
    «Taenkte» uden tal.
    """
    tekst, sekunder = par
    blok: dict = {"type": "thinking", "text": str(tekst).strip()[-4000:]}
    if sekunder is not None and float(sekunder) > 0:
        blok["seconds"] = round(float(sekunder), 1)
    return blok


def _mark_text_phases(blocks: list[dict]) -> list[dict]:
    """Gem den autoritative chat-lane på hver tekstblok.

    Uden tools er tekst et direkte svar. Med tools er tekst før/samme side af
    sidste kald commentary, mens tekst efter sidste kald er slutsvaret. Den
    eksisterende rækkefølge-fallback for gamle beskeder kan dermed udfases
    gradvist uden en DB-migrering: fasen bor i ``content_json``.

    30/10-2026: reglen var POSITIONS-baseret — en tekstblok blev kun
    ``final_answer`` hvis den lå efter det sidste ``tool_use``. Målt 24 timer
    efter ``b967bef32`` (slutblok-fixet på SSE-vejen, live fra 16:16:29Z):
    9 af 169 completed ture (5,3 %, baseline 2,8 %) havde stadig ingen
    slutblok, fordi værktøjskaldet kom EFTER svaret. Klientens
    reload-fallback ekskluderer eksplicit ``commentary``
    (``chatFlowModel.ts:186``), så svaret rendrede i arbejdsområdet — præcis
    den fold Bjørn beskrev som «et tomrun».

    Reglen er nu den samme som SSE-fixets: **turens SIDSTE tekstblok ER
    svaret** — det er den brugeren læser. Er der slet ingen tekst, gøres
    intet: en tur der kun kørte værktøjer skal ikke opfinde et svar.

    Fasen sættes EFTER ``_med_interne_kald_foer_svaret`` har flyttet halen op
    (se ``visible_turn_accumulator.build_blocks``), så blokkene står i den
    rækkefølge klienten faktisk tegner. Uden det beskrev fasen en rækkefølge
    der ikke findes længere.
    """
    from core.services.code_answer_boundary import mark_code_answer_start

    mark_code_answer_start(blocks)
    sidste_tekst = max(
        (index for index, block in enumerate(blocks) if block.get("type") == "text"),
        default=-1,
    )
    if sidste_tekst < 0:
        return blocks
    for index, block in enumerate(blocks):
        if block.get("type") != "text":
            continue
        block["phase"] = "final_answer" if index == sidste_tekst else "commentary"
    return blocks


def _build_turn_blocks(
    *, text: str, tool_calls: list[dict], tool_results: list[dict],
    interleave: list[str] | None = None,
    text_segments: list[str] | None = None,
    thinking_segments: list[str] | None = None,
    thinking_seconds: list | None = None,
    text_segment_keys: list | None = None,
    thinking_segment_keys: list | None = None,
) -> list[dict]:
    """Byg den kanoniske content-blok-array for en assistant-tur (spec §4).

    Når *interleave* er givet (liste af 'text'/'tool'), følges den rækkefølge —
    tekst- og tool-blokke placeres i den orden de kom under streamen.
    Uden interleave: degraderet fallback (tekst først, så tool-par jf. spec §5).

    *text_segments* er ét stykke tekst pr. sammenhængende tekst-stykke mellem
    værktøjskald, i rækkefølge. Er den givet, lægges hvert segment ved SIN egen
    text-markør, og turen kan læses som den blev til: fortælling → værktøj →
    fortælling. Uden den falder vi tilbage på den gamle adfærd (én samlet blob
    ved sidste markør), som mistede alle mellemsynteser.

    *thinking_segments* er det samme for tænkningen, og findes af samme grund.
    Før lagde ``_with_thinking_block`` ÉN samlet tanke øverst i turen — «én
    foldet linje over svaret». Det holdt kun så længe en tur tænkte én gang.
    Jarvis tænker mellem hvert værktøjskald, og resultatet var at kun den
    første overlevede streamen (Bjørn 13/9-2026: «tænker/tænkte i chatview
    forsvinder stadig efter end stream i stedet for at persiste som tool
    results»). Nu står hver tanke dér hvor den blev tænkt.
    """
    blocks: list[dict] = []
    clean = str(text or "").strip()
    # Stol KUN på interleave-rækkefølgen når dens 'tool'-markører gør rede for
    # ALLE tool-kald. Native batch-tool-exec fører ikke _interleave_log (kun evt.
    # en enkelt 'text'-markør fra en streamet svar-delta) → interleave undertæller
    # tools → de resterende ville blive hængt PÅ efter teksten så kortene falder i
    # bunden (Bjørn 10. jul, 6 native kald). I det tilfælde: brug fallback der
    # lægger tools først og svaret til sidst.
    _tool_markers = sum(1 for k in (interleave or []) if k == "tool")
    results = _result_index(tool_calls or [], tool_results or [])
    _trust_interleave = bool(interleave) and _tool_markers >= len(tool_calls or [])
    if _trust_interleave:
        # Dedupliér KUN consecutive 'text' (så én tekst-blob ikke splittes i to
        # blokke). 'tool'-entries BEVARES ALLE — ellers kollapser flere tool-kald
        # i træk til ét (Bjørn 10. jul: kun sidste tool overlevede + svar forsvandt).
        deduped: list[str] = []
        for e in interleave:
            if e == "text" and deduped and deduped[-1] == "text":
                continue
            deduped.append(e)

        text_placed = False
        # Basér på tool_calls (IKKE zip m. results) — zip truncerer hvis results
        # er kortere → tabt tool. Slå op på både runde og kald.
        tool_pairs = list(tool_calls or [])
        pi = 0
        # Placér den (enkelt-akkumulerede) tekst ved SIDSTE 'text'-markør, ikke
        # den første. Reasoning-modeller streamer ofte en kort præ-tekst FØR de
        # kalder værktøjer og skriver så det egentlige svar EFTER resultaterne
        # (round 1: kort tekst + tool_calls; round 2: analysen). Vi har kun ÉN
        # samlet tekst-blob — lægges den ved første markør, hopper HELE svaret op
        # foran tool-kortene så de lander i bunden (Bjørn 10. jul). Sidste markør
        # = svaret lander efter de værktøjer det brugte. Kun-før-tool-tekst
        # (last==first) er uændret.
        last_text_idx = max(
            (i for i, k in enumerate(deduped) if k == "text"), default=-1
        )
        # Segmenter: ét pr. text-markør, i rækkefølge. Er de der, placeres hvert
        # segment hvor det hørte hjemme — det er dét der genskaber
        # fortælling → værktøj → fortælling.
        _sn = list(text_segment_keys or [])
        _sn += [None] * (len(text_segments or []) - len(_sn))
        _seg_par = [(s, k) for s, k in zip(text_segments or [], _sn) if str(s or "").strip()]
        segments = [s for s, _k in _seg_par]
        segment_keys = [k for _s, k in _seg_par]
        seg_i = 0
        # Tid og tekst holdes PARVIS. Filtrerer man kun teksterne, skrider
        # indekset, og tanke nr. 3 faar tanke nr. 2's varighed.
        _tn = list(thinking_segment_keys or [])
        _tn += [None] * (len(thinking_segments or []) - len(_tn))
        _par = list(zip(
            thinking_segments or [],
            (thinking_seconds or []) + [None] * len(thinking_segments or []),
            _tn,
        ))
        tanker = [(t, sek) for t, sek, _k in _par if str(t or "").strip()]
        tanke_keys = [k for t, _sek, k in _par if str(t or "").strip()]
        tank_i = 0
        for idx, kind in enumerate(deduped):
            if kind == "text":
                if segments:
                    if seg_i < len(segments):
                        blocks.append({"type": "text", "text": segments[seg_i].strip(),
                                       **({"round_key": segment_keys[seg_i]} if segment_keys[seg_i] else {})})
                        seg_i += 1
                        text_placed = True
                elif not text_placed and clean and idx == last_text_idx:
                    blocks.append({"type": "text", "text": clean})
                    text_placed = True
            elif kind == "think":
                if tank_i < len(tanker):
                    _tb = _tanke_blok(tanker[tank_i])
                    if tanke_keys[tank_i]:
                        _tb["round_key"] = tanke_keys[tank_i]
                    blocks.append(_tb)
                    tank_i += 1
            elif kind == "tool":
                if pi < len(tool_pairs):
                    tc = tool_pairs[pi]
                    tid = str(tc.get("id") or "")
                    blocks.append({
                        "type": "tool_use",
                        "id": tid,
                        "name": str(tc.get("name") or ""),
                        "input": tc.get("input") or {},
                        "effect_class": _effektklasse(str(tc.get("name") or ""), tc.get("input") or {}),
                        **({"round_key": tc["round_key"]} if tc.get("round_key") else {}),
                    })
                    r = results.get((tc.get("round_key") or None, tid))
                    if r is not None:
                        status = str(r.get("status") or "done")
                        blocks.append({
                            **({"round_key": r["round_key"]} if r.get("round_key") else {}),
                            "type": "tool_result",
                            "tool_use_id": tid,
                            "status": "error" if (r.get("is_error") or status == "error") else "done",
                            "content": str(r.get("content") or ""),
                            "is_error": bool(r.get("is_error")),
                        })
                    pi += 1
        # Robusthed: tools/svar må ALDRIG droppes selv om interleave undercounter.
        # Placer resterende tools + svar-teksten hvis den ikke blev placeret.
        while pi < len(tool_pairs):
            tc = tool_pairs[pi]
            tid = str(tc.get("id") or "")
            blocks.append({"type": "tool_use", "id": tid,
                           "name": str(tc.get("name") or ""), "input": tc.get("input") or {},
                           "effect_class": _effektklasse(str(tc.get("name") or ""), tc.get("input") or {}),
                           **({"round_key": tc["round_key"]} if tc.get("round_key") else {})})
            r = results.get((tc.get("round_key") or None, tid))
            if r is not None:
                status = str(r.get("status") or "done")
                blocks.append({
                    **({"round_key": r["round_key"]} if r.get("round_key") else {}),
                    "type": "tool_result", "tool_use_id": tid,
                    "status": "error" if (r.get("is_error") or status == "error") else "done",
                    "content": str(r.get("content") or ""), "is_error": bool(r.get("is_error")),
                })
            pi += 1
        # Rester: tanker der ikke fik en markør må ikke tabes.
        while tank_i < len(tanker):
            _tb = _tanke_blok(tanker[tank_i])
            if tanke_keys[tank_i]:
                _tb["round_key"] = tanke_keys[tank_i]
            blocks.append(_tb)
            tank_i += 1
        # Rester: segmenter der ikke fik en markør må ikke tabes.
        if segments:
            while seg_i < len(segments):
                blocks.append({"type": "text", "text": segments[seg_i].strip()})
                seg_i += 1
                text_placed = True
        if clean and not text_placed:
            blocks.append({"type": "text", "text": clean})
    else:
        # Degraderet fallback (ingen interleave — fx native batch-tool-exec-stien
        # der ikke fører _interleave_log): tool-par FØRST i kald-rækkefølge, så
        # svar-teksten TIL SIDST. Uden rækkefølge-info er teksten næsten altid det
        # afsluttende svar der opsummerer værktøjerne → skal ligge efter kortene,
        # ikke foran så de falder til bunden (Bjørn 10. jul: 6 native tool-kald
        # rendrede med tekst på index 0 → kort i bunden). Ren tekst-tur (ingen
        # tools) giver bare ét tekst-blok.
        for tc in (tool_calls or []):
            tid = str(tc.get("id") or "")
            blocks.append({
                "type": "tool_use",
                "id": tid,
                "name": str(tc.get("name") or ""),
                "input": tc.get("input") or {},
                "effect_class": _effektklasse(str(tc.get("name") or ""), tc.get("input") or {}),
                **({"round_key": tc["round_key"]} if tc.get("round_key") else {}),
            })
            r = results.get((tc.get("round_key") or None, tid))
            if r is not None:
                status = str(r.get("status") or "done")
                blocks.append({
                    **({"round_key": r["round_key"]} if r.get("round_key") else {}),
                    "type": "tool_result",
                    "tool_use_id": tid,
                    "status": "error" if (r.get("is_error") or status == "error") else "done",
                    "content": str(r.get("content") or ""),
                    "is_error": bool(r.get("is_error")),
                })
        if clean:
            blocks.append({"type": "text", "text": clean})
    # Fladt progress-spor (feature 4, spec 2026-07-09 §5) — gælder BEGGE stier
    # (interleave + fallback): ét settlet element pr. tool-kald + narration.
    # Fail-open: en fejl her må aldrig vælte blok-bygningen for et live run.
    try:
        _spor = _build_progress_blocks(tool_calls, tool_results, result_index=results)
    except Exception:
        # Fail-open: et brudt spor maa ikke vaelte blok-bygningen for et live run
        _spor = []
    if _spor:
        # 30/10-2026 (Bjoern: «knaekket i enden»): spoeret blev lagt BAGEST, saa
        # en gemt besked med mange kald sluttede i 41 progress-blokke (maalt:
        # chat_messages 236638, svar paa index 143, spor 144-184). Klienten
        # tegner dem som efter-arbejde, og turen ser ud som om den fortsatte
        # efter den var slut. Spoeret skal ligge FOER den sidste tekstblok, saa
        # beskeden slutter i `final_answer` — samme regel som
        # `_flyt_afslutning_til_sidst` bruger paa live-vejen.
        if blocks and blocks[-1].get("type") == "text":
            # Kun naar SVARET er kernens sidste blok. Er teksten en mellemtekst
            # (flere kald bagefter), hoerer spoeret til hele turen og skal
            # fortsat bagerst — ellers flyttede vi sporet ind midt i arbejdet.
            blocks[-1:-1] = _spor
        else:
            blocks.extend(_spor)
    return _mark_text_phases(blocks)


