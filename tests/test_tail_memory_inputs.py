"""Coverage of the dynamic inputs in the assembled memory group."""


def test_tail_before_context_is_timed_in_original_order(isolated_runtime, monkeypatch, capsys):
    import json
    from core.services import lessons, user_hensyn, user_model_daemon, proactive_candidates
    from core.services.prompt_sections import learned_about_user

    producers = [
        (lessons, "build_lessons_section"),
        (learned_about_user, "build_learned_section"),
        (learned_about_user, "build_profile_section"),
        (user_model_daemon, "build_user_model_prompt_line"),
        (user_hensyn, "byg_hensyn_sektion"),
        (proactive_candidates, "build_since_last_line"),
    ]
    blocks = [f"TAIL_PRIVATE_TOKEN_{i}" for i in range(len(producers))]
    for (mod, name), block in zip(producers, blocks):
        monkeypatch.setattr(mod, name, lambda *args, value=block, **kwargs: value)
    text = isolated_runtime.prompt_contract.build_visible_chat_prompt_assembly(
        provider="openai", model="gpt-5", user_message="TAIL_PRIVATE_QUESTION", session_id=None,
    ).text
    assert all(text.count(block) == 1 for block in blocks)
    assert [text.index(block) for block in blocks] == sorted(text.index(block) for block in blocks)
    rows = [json.loads(line.split(" ", 1)[1]) for line in capsys.readouterr().err.splitlines()
            if line.startswith("prompt-section-timing ")]
    assert "TAIL_PRIVATE" not in repr(rows)
    assert [row["source"] for row in rows if row["source"].startswith("tail_")] == [
        "tail_guard", "tail_env", "tail_workflow", "tail_surface", "tail_predictive",
        "tail_evaluation", "tail_lessons", "tail_learned", "tail_profile", "tail_user_model",
        "tail_hensyn", "tail_candidates", "tail_morning", "tail_decision", "tail_wonder",
    ]
