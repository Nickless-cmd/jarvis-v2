"""Runde-resultater → `ToolResult` til modellens naeste runde og til den gemte tur.

Udskilt fra `visible_runs.py` (7.770 linjer) 18/9-2026 efter Boy Scout-reglen,
foer logikken blev aendret. Funktionen var en indlejret closure, men den brugte
intet fra sit omsluttende scope — kun sine argumenter.

## Aendringen

Kaldets udfald foelger nu med (`ToolResult.status`). Foer blev det kastet vaek
her, og den gemte tur (`visible_turn_accumulator`) kunne kun gaette. Den
gaettede «done» for alt: 4.885 af 4.885 gemte resultater paa CT105 var
succeser, ogsaa dem der fejlede. Live stod en fejl alene i traaden, fordi
stroemmen bar den rigtige status; efter genindlaesning var den foldet ind i
gruppen som en succes.
"""
from __future__ import annotations

from core.services import visible_followup_events as _vf
from core.tools.tool_result_format import NO_OUTPUT

# #2 Per-runde-nudge (ReAct «Observation → Thought»): en KORT statisk instruks
# paa det SIDSTE tool-resultat, saa modellen moeder den lige foer den beslutter
# naeste runde. Statisk + append-only → cache-sikker; delt af first-pass og
# alle agentiske runder, saa den rammer alle providers ens.
#
# Den ligger i `med_react_nudge` — PROMPT-laget — og ikke i `to_followup_results`,
# fordi den ellers blev persisteret ind i den gemte turs `tool_result.content`
# (maalt 16/10-2026: besked 198525). Data-laget skal vaere rent.
def _nudge() -> str:
    """The runtime nudge, worded from the SAME numbers as the workflow contract.

    10/12-2026: it used to demand «one short sentence» after EVERY round, which
    contradicted the contract («skip the synthesis when nothing new emerged») and
    turned each round into a mandatory receipt. It now asks for a note only when
    the results change something, and keeps the work visible when they do — it
    does not ask for silence.
    """
    from core.services.prompt_workflow_contract import SYNTHESIS_TARGET_CHARS

    lo, hi = SYNTHESIS_TARGET_CHARS
    return (
        "\n\n(⟳ Before you continue: if these results change something, add one "
        f"short note ({lo}–{hi} characters, in Danish) on what changed and what "
        "you do next. If nothing new emerged, go straight to the next step — no "
        "recap. If more work remains, batch independent checks now. One simple lookup: "
        "call directly. Multiple related reads: one `run_code` script using listed PTC names only. "
        "Reuse prior results instead of repeating the same lookup.)"
    )


def _billede(result: object) -> str:
    # Et resultat er ikke altid et dict; foer ville en streng her kaste.
    return str(result.get("image_data_url") or "") if isinstance(result, dict) else ""


def to_followup_results(
    tool_calls: list[dict],
    round_results: list[dict[str, object]],
    resolved_texts: dict[int, str],
    *, source_run_id: str = '', source_session_id: str = '',
) -> list[_vf.ToolResult]:
    out: list[_vf.ToolResult] = []
    # Entydig kald→resultat-mapping (acceptrække 15): `run_tool_batch` leverer ét
    # resultat pr. UNIKT call_id, mens `tool_calls` kan indeholde dubletter. Er
    # begge sider id-bærende, mappes der på id — ellers på position (uændret).
    _res_pr_cid: dict[str, int] = {}
    for _ri, _r in enumerate(round_results):
        _c = str((_r or {}).get("call_id") or "")
        if _c and _c not in _res_pr_cid:
            _res_pr_cid[_c] = _ri
    for idx, tc in enumerate(tool_calls):
        _ridx = _res_pr_cid.get(str(tc.get("id") or ""), idx)
        sr = round_results[_ridx] if _ridx < len(round_results) else {}
        sr = sr or {}
        content = str(resolved_texts.get(_ridx, sr.get("result_text", "")) or "").strip()
        tc_name = str(
            sr.get("tool_name")
            or ((tc.get("function") or {}).get("name") or tc.get("name") or "tool")
        )
        status = str(sr.get("status") or "")
        # DIL lag 1 læser den STRUKTUREREDE værdi, ikke den formatterede
        # modeltekst. Registrér ved den fælles konvertering, efter approval og
        # lokal execution er afgjort, så alle resultatveje får samme semantik.
        if sr.get("result") is not None and status not in {
            "duplicate_suppressed", "gate_blocked", "approval_needed",
        }:
            try:
                from core.services.tool_result_binding_store import registrer
            except ImportError:  # binding er additiv; mangler storen, svarer turen som før
                registrer = None
            if registrer is not None:
                argumenter = sr.get("arguments") or {}
                registrer(
                    str(argumenter.get("_runtime_turn_id") or ""),
                    str(tc.get("id") or ""),
                    sr.get("result"),
                )
        if not content:
            if _ridx >= len(round_results):
                content = (
                    f"[{tc_name}]: Tool call was not executed in this round "
                    "(bounded tool-execution limit reached)."
                )
                # Et kald der ALDRIG blev koert er ikke lykkedes. Uden status
                # her ville det blive gemt som en succes.
                status = status or "error"
            else:
                content = f"[{tc_name}]: {NO_OUTPUT}"
        source_ref = None
        if source_run_id and source_session_id and tc_name == 'list_my_routines':
            try:
                from core.services.routine_classified_producer import take_source
                source_ref = take_source(session_id=source_session_id, run_id=source_run_id,
                                         call_id=str(tc.get('id') or ''), result=sr.get('result'))
            except Exception:
                pass  # Source evidence is optional; the prompt remains neutral.
        out.append(
            _vf.ToolResult(
                tool_call_id=str(tc.get("id") or ""),
                tool_name=tc_name,
                content=content,
                image_data_url=_billede(sr.get("result")),
                status=status,
                client_card=sr.get("_registered_card"),
                source_ref=source_ref,
            )
        )
    from core.services.visible_ptc_progress import ObservedResults
    if isinstance(round_results, ObservedResults):
        return round_results.for_followup(out, source_run_id, source_session_id)
    return out


def _model_projection(result: _vf.ToolResult) -> str:
    """Modelkanalen ved klassificeret eller ukendt kilde: ALTID afvisning.

    Fail-closed, fordi der endnu ikke findes en verificeret adapter fra den
    klassificerede producent til den synlige model:

    - ``source_ref`` er ikke proveniens i kraft af sin form. Et råt dict — også
      værktøjets eget native resultat — kan enhver bygge eller kopiere, så det
      må aldrig nå en projektor herfra.
    - Den ægte producent (``routine_classified_producer.take_source``) leverer
      et opakt engangsobjekt. Det forbruges IKKE her.
    - Afledt prosa kan ikke genautoriseres bagefter: når grant eller kilde
      ændres, kan det modellen allerede har skrevet ikke trækkes tilbage.
      Derfor afvises der, før teksten når modellen.

    En adapter til den synlige model er en særskilt beslutning. Indtil den
    findes, må denne funktion ikke læse ``content`` eller ``source_ref``.
    """
    del result
    return 'Resultatet kan ikke bruges i et synligt svar.'


def _empty_output(result: _vf.ToolResult) -> bool:
    """Match the runtime marker, including cached and fenced web results."""
    if result.image_data_url or result.status not in {"", "ok", "done", "completed", "success"}:
        return False
    text = result.content.strip()
    if text.startswith("[UTROET kilde="):
        text = text.partition("\n")[2].partition("[/UTROET]")[0].strip()
    first = text.partition("\n")[0]
    return (first in {NO_OUTPUT, f"[{result.tool_name}]: {NO_OUTPUT}"}
            or result.tool_name == "get_news" and text == "[no articles found]")


def med_react_nudge(results: list[_vf.ToolResult]) -> list[_vf.ToolResult]:
    """PROMPT-kopien: samme resultater, men det sidste baerer ReAct-nudgen.

    Nudgen er en INSTRUKS til modellen — ikke en del af vaerktoejets svar. Den
    maa derfor kun ligge i den kopi der gaar til naeste runde, aldrig i den
    gemte tur (16/10-2026).

    Foer laa den i `to_followup_results`, og SAMME liste gik baade til
    `_turn.add_tools` (persistens) og til `ToolExchange` (prompt). Nudgen blev
    derfor skrevet ind i `tool_result.content` i den gemte historik — maalt:
    besked 198525, position 2630. En JSON-streng med nudgen haeftet paa er
    UGYLDIG JSON, saa enhver laeser der parser blokken fejlede: mobilens
    spoergsmaals-kort døde, og tre klienter kompenserede hver for sig med
    samme regex. Nu er kilden ren, og kun prompten baerer instruksen.
    """
    if not results:
        return results
    ud = list(results)
    # This is the model-only copy shared by native first-pass and agentic
    # followups. A hidden tool field can otherwise be paraphrased by the model
    # and escape every client-side result filter. Keep the original result for
    # the runtime. Even classified card values are withheld from the visible
    # model: derived prose cannot yet be reauthorized when the card's grant
    # changes. Other execution paths need their own boundary.
    from core.services.agentic_checkpoints import _classified_source_restricted
    if _classified_source_restricted():
        for index, result in enumerate(ud):
            content = _model_projection(result)
            ud[index] = _vf.ToolResult(tool_call_id=result.tool_call_id,
                tool_name=result.tool_name, content=content, status=result.status, source_ref=result.source_ref)
    last = ud[-1]
    empty_hint = ""
    if any(_empty_output(r) for r in ud):
        empty_hint = (
            "\nEt tomt resultat er ikke et svar. Gå videre med et andet relevant værktøj, "
            "eller forklar, hvorfor der ikke kom noget. Gentag ikke udførte handlinger."
        )
    batch_hint = ""
    # This list covers one round. Waiting for two bash calls in it misses
    # every turn that makes one call per round, however long the sequence.
    if any(r.tool_name == "bash" and r.status in {"ok", "done", "success"} for r in ud):
        from core.tools.tool_scoping import current_tool_scope

        if current_tool_scope() == "code":
            batch_hint = (
                "\nMultiple checks left, even inside one shell command? Use one run_code script. "
                "For independent file reads use Promise.allSettled with search, read_file or "
                "bash_read when listed. For shell or SSH checks, if listed, await tools.bash "
                "one at a time and inspect each outcome. Otherwise use available native tools. "
                "Keep writes and approvals separate. Never retry a denied or uncertain command."
            )
    ud[-1] = _vf.ToolResult(
        tool_call_id=last.tool_call_id,
        tool_name=last.tool_name,
        image_data_url=last.image_data_url,
        status=last.status,
        source_ref=last.source_ref,
        content=last.content.rstrip() + _nudge() + batch_hint + empty_hint,
    )
    return ud
