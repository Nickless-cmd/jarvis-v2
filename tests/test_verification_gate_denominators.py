from core.services.verification_gate_denominators import classify_denominators


def test_file_and_shell_classes_do_not_overlap():
    def event(tool, **fields):
        return {"kind": "tool.completed", "created_at": "t",
                "payload": {"tool": tool, "status": "ok", **fields}}

    files, shells = classify_denominators(
        [event("write_file", readback=True), event("bash", mutating=True),
         event("bash", mutating=False), event("stage_write_file")],
        file_tools=frozenset({"write_file"}), shell_tools=frozenset({"bash"}),
    )
    assert len(files) == len(shells) == 1
    assert files[0]["heeded"] is True
