"""Hygiejne-vagten skal AFVISE. Den har kørt uden en test siden den blev skrevet.

En vagt uden en test er værre end ingen vagt: ingen vagt ved man er ingen
vagt, men en tavs vagt ligner tryghed. Den her blokerede to af mine commits i
dag, så den VIRKER — men det vidste vi kun fordi jeg tilfældigvis ramte den.
"""
from pathlib import Path

import scripts.enforce_commit_hygiene as h


def _filer(monkeypatch, stier):
    monkeypatch.setattr(h, "_staged_files", lambda: [Path(s) for s in stier])
    monkeypatch.setattr(h, "_merge_in_progress", lambda: False)


def test_kode_og_stillads_i_samme_commit_afvises(monkeypatch, capsys):
    """Den altid-blokerende regel: kode sammen med værktøjs-stillads."""
    _filer(monkeypatch, ["core/services/x.py", ".claude/settings.json"])
    assert h.main() == 1
    assert "COMMIT HYGIENE GATE" in capsys.readouterr().out


def test_koekkenvask_over_tyve_filer_i_flere_domaener_afvises(monkeypatch, capsys):
    _filer(monkeypatch, [f"core/services/f{i}.py" for i in range(15)]
                        + [f"apps/api/g{i}.py" for i in range(8)])
    assert h.main() == 1
    assert "Kitchen-sink" in capsys.readouterr().out


def test_praecis_paa_graensen_gaar_igennem(monkeypatch):
    """20 filer er tilladt; 21 er ikke. Grænsen skal stå præcis hvor den siger."""
    _filer(monkeypatch, [f"core/f{i}.py" for i in range(10)]
                        + [f"apps/api/g{i}.py" for i in range(10)])
    assert h.main() == 0
    _filer(monkeypatch, [f"core/f{i}.py" for i in range(11)]
                        + [f"apps/api/g{i}.py" for i in range(10)])
    assert h.main() == 1


def test_mange_filer_i_ET_domaene_er_ikke_en_koekkenvask(monkeypatch):
    """En stor, fokuseret ændring er præcis det vagten IKKE skal ramme."""
    _filer(monkeypatch, [f"core/services/f{i}.py" for i in range(40)])
    assert h.main() == 0


def test_genererede_api_sider_taeller_ikke_som_selvstaendig_scope(monkeypatch):
    """Docs-drift kræver siderne sammen med koden; vagterne må ikke deadlocke."""
    _filer(
        monkeypatch,
        [f"core/services/f{i}.py" for i in range(15)]
        + ["apps/api/route.py", "tests/test_route.py"]
        + [f"docs/reference/api/core.services.{i:02d}.md" for i in range(30)]
        + ["docs/reference/DOCSTRING_COVERAGE.md"],
    )
    assert h.main() == 0


def test_alle_docs_drift_generator_outputs_er_undtaget():
    """Paritet: alt hvad docs-drift-generatorerne skriver skal være undtaget,
    mens håndskrevne docs under docs/ stadig tæller normalt."""
    import scripts.api_docs_gen as api_docs_gen
    import scripts.api_reference_gen as api_reference_gen
    import scripts.capabilities_gen as capabilities_gen
    import scripts.docs_drift_check as docs_drift_check

    repo = docs_drift_check.REPO
    generated = [
        (api_docs_gen.API_DIR / "README.md").relative_to(repo),
        (api_docs_gen.API_DIR / "core.services.01.md").relative_to(repo),
        api_docs_gen.COV_OUT.relative_to(repo),
        api_reference_gen.OUT.relative_to(repo),
        capabilities_gen.OUT.relative_to(repo),
        docs_drift_check.REPORT_OUT.relative_to(repo),
    ]
    for path in generated:
        assert h._is_generated_reference(path), f"manglende undtagelse for {path}"

    handwritten = [
        Path("docs/README.md"),
        Path("docs/reference/CONFIG.md"),
        Path("docs/reference/VAEKNINGSKILDER.md"),
        Path("docs/notes/implementeret/arkitektur/eksempel.md"),
    ]
    for path in handwritten:
        assert not h._is_generated_reference(path), f"håndskrevet doc må ikke undtages: {path}"


def test_enkelt_domaene_over_tyve_med_genererede_docs_gaar_igennem(monkeypatch):
    """21 filer i ét kode-domæne + genererede docs (CAPABILITIES/API_REFERENCE/drift_report)
    må ikke deadlocke med docs-drift-check — men en håndskrevet doc i docs/ skal stadig blokere."""
    _filer(
        monkeypatch,
        [f"core/services/f{i}.py" for i in range(21)]
        + [
            "docs/reference/CAPABILITIES.md",
            "docs/reference/DOCSTRING_COVERAGE.md",
            "docs/reference/api/README.md",
            "docs/drift_report.json",
        ]
        + [f"docs/reference/api/core.services.{i:02d}.md" for i in range(1, 34)],
    )
    assert h.main() == 0

    _filer(
        monkeypatch,
        [f"apps/api/r{i}.py" for i in range(21)]
        + ["docs/reference/API_REFERENCE.md"],
    )
    assert h.main() == 0

    # Negativ kontrol: håndskrevet doc tæller stadig som et andet domæne og blokerer.
    _filer(
        monkeypatch,
        [f"core/services/f{i}.py" for i in range(21)]
        + ["docs/reference/CONFIG.md"],
    )
    assert h.main() == 1


def test_graense_paa_tyve_med_alle_genererede_docs_gaar_igennem(monkeypatch):
    """20 kildefiler over 2 domæner + alle genererede docs-drift-outputs går igennem;
    én ekstra håndskrevet fil overskrider stadig loftet på 20."""
    genererede = (
        [f"docs/reference/api/core.services.{i:02d}.md" for i in range(1, 34)]
        + [
            "docs/reference/api/README.md",
            "docs/reference/DOCSTRING_COVERAGE.md",
            "docs/reference/API_REFERENCE.md",
            "docs/reference/CAPABILITIES.md",
            "docs/drift_report.json",
        ]
    )
    _filer(
        monkeypatch,
        [f"core/services/f{i}.py" for i in range(10)]
        + [f"tests/test_f{i}.py" for i in range(10)]
        + genererede,
    )
    assert h.main() == 0

    _filer(
        monkeypatch,
        [f"core/services/f{i}.py" for i in range(10)]
        + [f"tests/test_f{i}.py" for i in range(10)]
        + ["docs/README.md"]
        + genererede,
    )
    assert h.main() == 1


def test_genererede_docs_giver_ikke_falsk_bloed_advarsel(monkeypatch, capsys):
    """En lille fokuseret commit med kode+tests+genererede docs må ikke advare om 3 domæner."""
    _filer(
        monkeypatch,
        [
            "core/services/ny.py",
            "core/tools/ny_tool.py",
            "tests/test_ny.py",
            "docs/reference/CAPABILITIES.md",
            "docs/reference/API_REFERENCE.md",
            "docs/drift_report.json",
            "docs/reference/DOCSTRING_COVERAGE.md",
        ],
    )
    assert h.main() == 0
    assert "WARNING" not in capsys.readouterr().out


def test_merge_springer_stoerrelsen_over(monkeypatch, capsys):
    """Begge sider er allerede gået gennem porten hver for sig."""
    monkeypatch.setattr(h, "_staged_files", lambda: [Path(f"core/f{i}.py") for i in range(50)]
                                                    + [Path("apps/api/g.py")])
    monkeypatch.setattr(h, "_merge_in_progress", lambda: True)
    assert h.main() == 0
    assert "merge commit" in capsys.readouterr().out


def test_ingen_staged_filer_er_ikke_en_fejl(monkeypatch):
    _filer(monkeypatch, [])
    assert h.main() == 0


def test_bloed_advarsel_blokerer_ikke(monkeypatch, capsys):
    """6-20 filer over tre domæner: en advarsel, ikke en spærring."""
    _filer(monkeypatch, ["core/a.py", "apps/api/b.py", "scripts/c.py",
                         "tests/d.py", "docs/e.md", "workspace/f.txt"])
    assert h.main() == 0
    assert "WARNING" in capsys.readouterr().out
