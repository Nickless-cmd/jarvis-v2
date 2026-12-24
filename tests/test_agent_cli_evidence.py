"""agent_cli_evidence — klassifikation af shell-kommandoer i CLI-evidenssporet."""
from __future__ import annotations

import pytest as _pytest

# ── R13 (review 7/12-2026): klassifikationens falsk-negative skrivninger ──────


@_pytest.mark.parametrize("kommando, forventet", [
    # skrivninger der før blev 'other'
    ("git checkout -- a.py", "write"),
    ("git -C /repo commit -am x", "write"),
    ("git apply p.diff", "write"),
    ("git reset --hard HEAD~1", "write"),
    ("git diff --output=ud.txt", "write"),
    ("patch -p1 < p.diff", "write"),
    ("dd if=a of=b", "write"),
    ("curl -o f http://x", "write"),
    ("curl --output f http://x", "write"),
    ("wget http://x", "write"),
    ("ln -s a b", "write"),
    ("rsync -a a/ b/", "write"),
    ("python -c \"open('f','w').write('x')\"", "write"),
    ("python3 -c 'import shutil; shutil.rmtree(\"d\")'", "write"),
    ("perl -pi -e 's/a/b/' f", "write"),
    ("perl -i.bak -pe 's/a/b/' f", "write"),
    ("awk '{print > \"f\"}' g", "write"),
    ("FOO=1 git commit -m x", "write"),
    ("sudo rm -rf x", "write"),
    ("cat a.py; git apply p.diff", "write"),
    # reads der før blev 'other'
    ("git diff HEAD~1", "read"),
    ("git log --oneline -5", "read"),
    ("git show HEAD:core/x.py", "read"),
    ("git -C /repo blame core/x.py", "read"),
    # uændret: må IKKE blive skrivning eller læsning
    ("git status", "other"),
    ("git branch", "other"),
    ("curl https://example.com", "other"),
    ("python -c \"print(1)\"", "other"),
    ("python -c \"print(open('f').read())\"", "other"),
    ("perl -ne 'print if /x/' f", "other"),
    ("awk '$1 > 5 {print $2}' f", "other"),
    ("grep dd core/x.py", "read"),          # `dd` som ARGUMENT er ikke kommandoen dd
    ("grep -r 'git commit' docs", "read"),   # ordene i en søgestreng er ikke en commit
    ("echo git commit", "other"),
    ("cat core/x.py", "read"),
    ("pytest -q", "test"),
    ("sed -n 1,5p f", "read"),
    ("sed -i s/a/b/ f", "write"),
])
def test_r13_klassifikationen_af_skrivende_og_laesende_kommandoer(kommando, forventet):
    from core.services.agent_cli_evidence import classify_command
    assert classify_command(kommando) == forventet


@_pytest.mark.parametrize("kommando", [
    "git diff --output=ud.txt", "cat a.py; patch -p1 < p.diff", "git log -p | tee l.txt",
])
def test_r13_command_reads_files_krediterer_aldrig_en_linje_med_skrivning(kommando):
    """``command_reads_files`` kan kaldes uden om ``classify_command``/``_has_write``."""
    from core.services.agent_cli_evidence import command_reads_files
    assert command_reads_files(kommando) is False


def test_pytest_noconftest_under_prefix_wrappers_counts_as_test_run():
    from core.services.agent_cli_evidence import command_runs_tests

    for cmd in (
        "pytest tests/test_radar_catalog_verify.py --noconftest -q",
        "cd /w && python3 -m pytest tests/test_radar_catalog_verify.py --noconftest -q 2>&1 | tail -5",
        "cd /w && timeout 120 python3 -m pytest tests/t.py --noconftest -q",
        "timeout -k 5 60s pytest tests/t.py --noconftest -q",
        "nohup pytest tests/t.py --noconftest -q",
        "PYTHONPATH=. timeout 60 .venv/bin/pytest tests/t.py --noconftest -q",
    ):
        assert command_runs_tests(cmd), cmd
    assert not command_runs_tests("timeout 5 echo pytest --noconftest")
    # ``command -v pytest`` er et opslag, ikke en testkørsel.
    assert not command_runs_tests("command -v pytest")


def test_noconftest_green_run_gives_overall_green_not_no_tests():
    from core.services.agent_cli_backend import _test_udfald
    from core.services.delivery_verdict import assess_test_state

    uses = [{"id": "t1", "name": "Bash", "input": {
        "command": "cd /w && timeout 120 python3 -m pytest tests/test_radar_catalog_verify.py --noconftest -q"}}]
    results = [{"tool_use_id": "t1", "is_error": False, "content": "9 passed in 0.31s"}]
    calls = _test_udfald(uses, results)
    assert len(calls) == 1 and calls[0]["outcome"] == "ok"
    assert assess_test_state(calls)["overall"] == "green"
