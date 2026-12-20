"""Styringer bevares i historikken og vises kun i den første følge-runde."""
from core.services.visible_followup_adapters import OllamaFollowupAdapter
from core.services.visible_followup_events import ToolExchange
from core.services.visible_run_steers import append_real_user_steers


def test_styringen_lander_i_historikken_som_user():
    exchanges: list[ToolExchange] = []
    accepted, stopped = append_real_user_steers(
        exchanges, [{"content": "  tjek filen  ", "at": "nu"}]
    )
    assert accepted == [{"content": "tjek filen", "at": "nu"}]
    assert not stopped
    assert len(exchanges) == 1
    assert exchanges[0].user_message == "tjek filen"
    assert exchanges[0].tool_calls == [] and exchanges[0].results == []


def test_afbrydelses_styring_stopper_resten():
    exchanges: list[ToolExchange] = []
    accepted, stopped = append_real_user_steers(
        exchanges, [{"content": "stop nu"}, {"content": "skal ikke naa frem"}]
    )
    assert stopped
    assert [s["content"] for s in accepted] == ["stop nu"]
    assert len(exchanges) == 1


def test_tom_styring_lægges_ikke():
    exchanges: list[ToolExchange] = []
    accepted, stopped = append_real_user_steers(exchanges, [{"content": "   "}])
    assert accepted == []
    assert not stopped
    assert exchanges == []


def test_styringen_staar_EEN_gang_i_prompten():
    """Det Bjørn ramte: én besked, mange svar. Den maa kun staa én gang."""
    adapter = OllamaFollowupAdapter()
    exchanges = [ToolExchange(text="arbejde", tool_calls=[], results=[])]
    append_real_user_steers(exchanges, [{"content": "skift retning"}])
    msgs = adapter._serialize_exchanges(exchanges)
    assert [m.get("content") for m in msgs].count("skift retning") == 1


def test_ren_styring_efterlader_ikke_tomt_assistant_turn():
    adapter = OllamaFollowupAdapter()
    exchanges: list[ToolExchange] = []
    append_real_user_steers(exchanges, [{"content": "skift retning"}])
    msgs = adapter._serialize_exchanges(exchanges)
    assert msgs == [{"role": "user", "content": "skift retning"}]


def test_styringer_vises_kun_i_den_foerste_runde():
    from core.services.visible_followup_adapters import OpenAICompatFollowupAdapter
    from core.services.visible_followup_codex_adapter import CodexFollowupAdapter

    adapters = [OllamaFollowupAdapter(), OpenAICompatFollowupAdapter(provider_id="deepseek")]
    exchanges = [ToolExchange(text="a", tool_calls=[], results=[])]
    append_real_user_steers(exchanges, [{"content": "skift retning"}, {"content": "fortsæt"}])

    def texts():
        for adapter in adapters:
            yield [m["content"] for m in adapter._serialize_exchanges(exchanges)]
        yield [item["content"][0]["text"] for item in CodexFollowupAdapter()._build_input([], exchanges)]

    for messages in texts():
        assert messages.count("skift retning") == messages.count("fortsæt") == 1
    exchanges.append(ToolExchange(text="b", tool_calls=[], results=[]))
    for messages in texts():
        assert messages == ["a", "b"]
    append_real_user_steers(exchanges, [{"content": "fortsæt"}])
    for messages in texts():
        assert messages == ["a", "b", "fortsæt"]


def test_aldringen_dropper_ikke_styringen(tmp_path, monkeypatch):
    """Aldrings-transformen bygger nye ToolExchange-objekter. Baerer den ikke
    `user_message` med, forsvinder styringen fra prompten naar gamle
    tool-resultater komprimeres."""
    from core.services.tool_result_aging import age_tool_results
    from core.services.visible_followup_events import ToolResult

    # active-mode gemmer originalen under $JARVIS_HOME/tool_results foer den
    # rydder. Kan den ikke skrive (fx skrivebeskyttet hjem i sandbox/CI) springer
    # aging resultatet over og objektet ombygges ikke — testen skal derfor have
    # sit eget skrivbare hjem i stedet for at ramme det rigtige.
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path))

    def _ex(tekst: str, *, um: str = "") -> ToolExchange:
        return ToolExchange(
            text=tekst, tool_calls=[],
            results=[ToolResult(tool_call_id="t", tool_name="bash", content="x" * 400)],
            user_message=um,
        )

    exchanges = [_ex("r0", um="skift retning")] + [_ex(f"r{i}") for i in range(1, 7)]

    aldret, _metrics = age_tool_results(
        exchanges, keep_full=5, mode="active", strength="strong", round_index=10,
    )
    assert any(ex.user_message == "skift retning" for ex in aldret)
    # Og den er faktisk blevet ombygget — ellers beviser testen intet.
    assert aldret[0] is not exchanges[0]
