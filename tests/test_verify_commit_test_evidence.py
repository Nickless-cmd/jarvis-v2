from scripts.verify_commit_test_evidence import has_traceable_test_count, main


def test_counts_need_test_files():
    assert not has_traceable_test_count("131 passed i de fire berørte suiter")
    assert not has_traceable_test_count("26 tests grønne")
    assert has_traceable_test_count("167 passed: tests/test_verification_gate.py")
    assert has_traceable_test_count("26 tests: src/chat/Composer.test.tsx")
    assert has_traceable_test_count("Fix the test output parser")


def test_message_file_is_rejected_without_named_tests(tmp_path):
    message = tmp_path / "message"
    message.write_text("131 passed", encoding="utf-8")
    assert main(["guard", str(message)]) == 1
    message.write_text("131 passed: tests/test_gate.py", encoding="utf-8")
    assert main(["guard", str(message)]) == 0
