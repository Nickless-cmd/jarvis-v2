"""Helpers for assembling persisted visible-turn blocks."""
from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)

def sanitize_text_blocks(blocks: list[dict], *, run_id: str) -> list[dict]:
    """Validate text across block boundaries before persisting structured content."""
    from core.services.flade_stream_gate import FladeReleaseGate
    gate = FladeReleaseGate(run_id=run_id, fail_closed=True)
    output = []
    last_text = None
    for block in blocks:
        if isinstance(block, dict) and block.get('type') == 'text' and isinstance(block.get('text'), str):
            last_text = len(output)
            output.append({**block, 'text': gate.feed(block['text'])})
        else:
            if gate.pending:
                # Moving pending prose or a surface across an image/tool would
                # invent placement; the caller must use safe plain content.
                raise ValueError('pending text crosses a non-text block')
            output.append(block)
    tail = gate.flush()
    if last_text is not None:
        output[last_text] = {**output[last_text], 'text': output[last_text]['text'] + tail}
    return output

# Bloktyper der er noget man SER PÅ midt i en forklaring. Resten — `file`
# (pdf, docx, xlsx, pptx, zip) — er en leverance man HENTER, og den hører til
# svaret som helhed, ikke til det sted i tankestrømmen hvor den blev dannet.
_SET_FOR_OEJET = frozenset({"image", "video"})


def _indsaet_ved_deres_vaerktoej(
    blocks: list[dict], filer: list[dict],
) -> list[dict]:
    """Sæt hver udgiven fil på sin plads — to slags filer, to pladser.

    ## Hvad der var galt (13/9-2026)

    Målt på en ægte besked: 50 blokke, hvor begge billeder lå på plads 49 og
    50 — efter fyrre `progress`-blokke. Bjørn: «hans billeder kommer først
    efter streamen er slut i stedet for inde i streamen hvor de faktisk bliver
    lavet». Begge dele kom af ét udtryk: `list(blocks) + as_blocks(poster)`.

    ## Og hvad der stadig var galt (27/10-2026)

    Bjørn, to gange: «den ligger stadig i toppen af din besked istedet for
    bunden af din besked». En PDF dannet tidligt i turen stod på **blok 13 af
    124** — øverst, før al den prosa der handlede om den. Ankringen gjorde
    præcis hvad den skulle for et billede, og det forkerte for et dokument.

    ## Delingen

    Et billede eller en video **illustrerer** det der tales om netop dér, så
    den bliver ved sit værktøj. En dokumentfil er svarets **leverance** — man
    henter den når man har læst — så den lægges under prosaen, efter den
    sidste blok der ikke er værktøjsstøj.

    En mediefil uden anker — eller hvis værktøj ikke står i blokkene — lægges
    bagerst som før. Et gæt på en placering ville være værre: et billede ved
    den forkerte tekst læses som hørende til den.
    """
    if not filer:
        return blocks
    # Markøren går FØRST: en flade forfatteren selv har placeret skal ikke
    # flyttes af en anker-regel bagefter.
    blocks, filer = _monter_paa_plads(blocks, filer)
    return _indsat_ved_anker(blocks, filer)


def _indsat_ved_anker(blocks: list[dict], filer: list[dict]) -> list[dict]:
    """Indsæt hver mediefil lige efter sit eget værktøj (`tool_use_id`)."""
    if not filer:
        return blocks
    efter_id: dict[str, list[dict]] = {}
    bagerst: list[dict] = []
    for f in filer:
        tid = str(f.get("tool_use_id") or "")
        if tid:
            efter_id.setdefault(tid, []).append(f)
        else:
            bagerst.append(f)

    ud: list[dict] = []
    for b in blocks:
        ud.append(b)
        tid = str(b.get("tool_use_id") or "")
        if tid and tid in efter_id:
            ud.extend(efter_id.pop(tid))
    # Filer hvis vaerktoej ikke stod i blokkene skal stadig med — ellers ville
    # en manglende `progress`-blok faa billedet til at forsvinde helt.
    for rest in efter_id.values():
        bagerst.extend(rest)
    return ud + bagerst


_PLADS_RE = re.compile(r"⟦flade:([A-Za-z0-9_.:\-]{1,128})⟧")


def _monter_paa_plads(
    blocks: list[dict], filer: list[dict],
) -> tuple[list[dict], list[dict]]:
    """Montér hver flade dér hvor forfatteren satte dens markør.

    ## Hvorfor placeringen flyttede ud af koden (9/12-2026, Bjørn)

    Indtil nu havde placeringen ÉN ejer: en regel. En widget blev lagt i
    bunden, fordi `vis_widget` typisk kaldes i en runde FØR teksten skrives,
    så dens naturlige indeks var øverst. Reglen løste et ægte problem — men
    den gjorde samtidig kompositionen umulig: tre flader genereret under
    arbejdet endte altid i samme bunke, uanset hvad svaret handlede om.

    Bjørn ophævede reglen: «Der er forskel på, hvornår en præsentation bliver
    genereret, og hvor du vælger at placere den i slutsvaret.» Placeringen er
    forfatterens valg, ikke værktøjskaldets indeks.

    ## Hvorfor en markør i TEKSTEN

    `vis_widget` returnerer `⟦flade:<attachment_id>⟧`. Skrives den i
    slutsvaret, splittes tekstblokken og fladen monteres præcis der. Fordi
    markøren ligger i tekstblokken og ikke i en sideordnet tabel, følger
    placeringen med gennem persistens, replay og alle tre klienter uden at én
    af dem behøver egen logik.

    Ukendt id → markøren bliver stående i teksten. Et forsvundet id skal kunne
    ses; en flade der stille forsvinder er værre end en synlig fejl.
    """
    if not filer:
        return blocks, filer
    efter_id: dict[str, dict] = {}
    for f in filer:
        aid = str(f.get("attachment_id") or "")
        if aid:
            efter_id.setdefault(aid, f)
    if not efter_id:
        return blocks, filer

    ud: list[dict] = []
    brugte: set[str] = set()
    boundary = next((i for i, b in enumerate(blocks) if b.get("type") == "text"
                     and (b.get("code_answer_start") or b.get("delivery") == "terminal")), -1)
    if boundary < 0 and not any(b.get("type") == "text" and (b.get("code_answer_protocol") == 1 or b.get("roundKey")) for b in blocks):
        boundary = next((i for i, b in enumerate(blocks) if b.get("type") == "text"
                         and b.get("phase") == "final_answer"), -1)
    for index, b in enumerate(blocks):
        if not (isinstance(b, dict) and b.get("type") == "text"
                and isinstance(b.get("text"), str)):
            ud.append(b)
            continue
        tekst = b["text"]
        if "⟦flade:" not in tekst:
            ud.append(b)
            continue

        dele: list[dict] = []
        sidste = 0
        brugt_her = False
        for m in _PLADS_RE.finditer(tekst):
            aid = m.group(1)
            fil = efter_id.get(aid)
            if fil is None:
                logger.warning(
                    "visible_runs_outcomes: ukendt flade-markoer «%s» — "
                    "markoeren bliver staaende", aid,
                )
                continue
            media = fil.get("type") in ("image", "video")
            if media and (boundary < 0 or index < boundary):
                continue
            foer = tekst[sidste:m.start()]
            if foer.strip():
                dele.append({**b, "text": foer})
            if aid not in brugte:
                dele.append({**fil, "delivery": "terminal"} if media else fil)
                brugte.add(aid)
            brugt_her = True
            sidste = m.end()

        if not brugt_her:
            ud.append(b)
            continue
        rest = tekst[sidste:]
        if rest.strip():
            dele.append({**b, "text": rest})
        ud.extend(dele or [b])

    return ud, [f for f in filer if str(f.get("attachment_id") or "") not in brugte]


def _with_thinking_block(
    blocks: list[dict], run: "_vr.VisibleRun", reasoning: str,
) -> list[dict]:
    """Sæt turens tænkning FORREST i blok-arrayet, hvis der blev tænkt.

    Ræsonneringens tekst har altid været persisteret i sin egen kolonne
    (`chat_messages.reasoning_content`), men lå UDEN FOR blok-arrayet — og
    klienten renderer efter blokke. Derfor forsvandt tænkningen fra tråden i
    samme øjeblik streamen sluttede: den var gemt, men ikke et sted nogen så på.

    Varigheden kommer fra visible_thinking_trace, som måler i SSE-laget hvor
    tænkningen faktisk åbner og lukker. Er der ingen måling (fx en model der
    ikke tænker), lægges ingen blok — en «Tænkte i 0 s»-linje ville være støj.

    Blokken lægges FØRST, fordi tænkningen kom først. ChatGPT viser den samme
    sted: sammenfoldet over svaret, ikke under det.
    """
    seconds = None
    try:
        from core.services import visible_thinking_trace
        seconds = visible_thinking_trace.take_seconds(str(run.run_id or ""))
    except Exception:
        seconds = None

    # Byggeren laegger nu turens tanker paa deres EGNE pladser (se
    # visible_turn_blocks: «think»-markoerer i interleave). Er de der, maa vi
    # ikke ogsaa haenge en samlet kopi i toppen — saa stod den foerste tanke to
    # gange. Varigheden hoerer stadig til, og den gives til den foerste tanke.
    for b in (blocks or []):
        if isinstance(b, dict) and b.get("type") == "thinking":
            if seconds is not None and "seconds" not in b:
                b["seconds"] = seconds
            return blocks

    text = str(reasoning or "").strip()
    if seconds is None and not text:
        return blocks

    block: dict = {"type": "thinking"}
    if seconds is not None:
        block["seconds"] = seconds
    if text:
        # Halen er nok: klienten viser den foldet ud, og en hel ræsonnering kan
        # være titusinder af tegn. Den fulde tekst bliver i reasoning_content.
        block["text"] = text[-4000:]
    return [block, *blocks]



def _med_tabt_optakt(tekst: str, blokke: object) -> str:
    """Giv `content` den optakt som blokkene har, men teksten mangler.

    ## Maalt 7/10-2026

    250 assistent-svar fra to doegn, flerblok-ture sammenlignet blok for blok:

        content == alle tekstblokke          6
        content == tekstblokke UDEN den 1.   179
        hverken eller                        47

    Altsaa: **77 % af svarene mangler deres aabning i `content`.** Og det er
    ikke kosmetik — `recent_chat_session_messages` og
    `chat_session_messages_since_last_compact` laeser begge `content`, saa den
    historik Jarvis ser af sine EGNE svar mangler deres foerste afsnit. Det
    tabte er substans, ikke stoej: «Tak — jeg er her. Og jeg kommer tilbage til
    noget der ikke er afsluttet: genstarten fra …».

    ## Hvorfor det sker

    `content` er `visible_output_text`, som den agentiske loekke samler. Det
    FOERSTE tekst-segment streames foer loekken begynder at samle, saa det
    lander kun i akkumulatorens `text_segments` — og dermed kun i blokkene.

    ## Hvorfor rettelsen sidder HER og kun PREPENDER

    Den kunne bygges af blokkene i stedet, men saa ville den gaa uden om alt
    det `normalized` allerede har vaeret igennem: leak-saneringen og
    `normalize_markdown_structure`. Derfor roeres selve svaret ikke — der
    saettes kun det foran som blokkene har og teksten mangler, og kun naar
    blokkenes tekst ENDER paa svaret. Gaelder det ikke, er forskellen noget
    andet end en tabt optakt, og saa lader vi den vaere.

    Self-safe: en fejl her maa aldrig koste et gemt svar.
    """
    try:
        if not isinstance(blokke, list) or not tekst.strip():
            return tekst
        dele = [str(b.get("text") or "") for b in blokke
                if isinstance(b, dict) and b.get("type") == "text"]
        dele = [d for d in dele if d.strip()]
        if len(dele) < 2:
            return tekst
        hel = "\n\n".join(dele)
        n_hel, n_tekst = _ws(hel), _ws(tekst)
        if n_hel == n_tekst or not n_hel.endswith(n_tekst):
            return tekst
        # Find optakten i den UNORMALISEREDE streng, saa den bevares som skrevet.
        for i in range(1, len(dele)):
            if _ws("\n\n".join(dele[i:])) == n_tekst:
                return "\n\n".join(dele[:i]) + "\n\n" + tekst
        return tekst
    except Exception as exc:
        logger.warning("kunne ikke genskabe tabt optakt: %s", exc)
        return tekst


def _ws(s: str) -> str:
    """Samme normalisering som klienternes `assistantNorm`."""
    import re as _re
    return _re.sub(r"\s+", " ", s or "").strip()


def _er_kun_reaktion(run: "_vr.VisibleRun", tekst: str) -> bool:
    """Er turens tekst blot det emoji turen selv satte som reaktion?

    Bjørn 10/12-2026: «den reaktion som du sætter lander osse som dit svar».
    Målt i `chat_messages`: tre assistent-rækker havde `content` = præcis det
    satte emoji, og hver af dem bar en `text`-blok med samme tegn. Emojiet var
    altså ikke en runtime-syntese — det var turens tekst, skrevet oveni den
    reaktion der allerede stod på brugerens besked. Brugeren fik det samme
    tegn to steder: som reaktion og som svar-boble.

    Reaktionen ER svaret når turen ikke har andet at sige. Derfor skal den
    ikke også persisteres som en besked. Værnet kræver at emojiet faktisk blev
    sat i DENNE kørsel — et svar der tilfældigvis er et emoji uden en reaktion
    bag sig rammes ikke.

    Self-safe: en fejl her må aldrig koste et gemt svar.
    """
    ren = str(tekst or "").strip()
    if not ren:
        return False
    try:
        from core.services.message_feedback import SUPPORTED_REACTIONS
    except Exception:
        return False
    if ren not in SUPPORTED_REACTIONS:
        return False
    sid = str(getattr(run, "session_id", "") or "")
    start = str(getattr(run, "started_at", "") or "")
    if not sid:
        return False
    try:
        from core.runtime.db import connect
        with connect() as conn:
            row = conn.execute(
                """SELECT 1 FROM message_reaction_events
                   WHERE session_id = ? AND actor_kind = 'assistant'
                     AND actor_id = 'jarvis' AND reaction = ?
                     AND (? = '' OR julianday(created_at) >= julianday(?))
                   LIMIT 1""",
                (sid, ren, start, start),
            ).fetchone()
        return row is not None
    except Exception:
        return False


