"""Vagter for de tre arkitektur-gab (19/12/2026).

Gab 1: visningstilstande (inline/pip/fullskærm) — ren klient-adfærd.
Gab 2: formateringsfunktioner i udtrykssproget — dækket af
       ``apps/*/src/lib/udtryk.test.ts``.
Gab 3: validering i form — ``form``-``input``-feltet med required/pattern/
       minLength/maxLength/numeric/email.

Testene her måler guardens del af gab 3: at reglerne accepteres i gyldig form
OG at de afvises når de er skrevet forkert. En guard der siger ja til alt
vogter ingenting.
"""

from __future__ import annotations

from core.services.jarvis_ui_guard import _diagnosticér


def _form(felt: dict) -> tuple[str, list[str]]:
    return _diagnosticér({"type": "form", "fields": [felt]})


class TestFormInput:
    def test_et_gyldigt_input_felt_er_ok(self) -> None:
        niveau, fejl = _form({
            "kind": "input", "bind": "navn", "label": "Navn", "value": "",
            "required": True, "numeric": False, "email": False,
            "pattern": "^[A-Za-z]+$", "minLength": 2, "maxLength": 40,
        })
        assert niveau == "ok", fejl

    def test_et_input_felt_uden_regler_er_ogsaa_ok(self) -> None:
        niveau, fejl = _form({"kind": "input", "bind": "note", "label": "Note"})
        assert niveau == "ok", fejl

    def test_input_uden_bind_er_doed(self) -> None:
        niveau, _ = _form({"kind": "input", "label": "Navn"})
        assert niveau == "død"

    def test_input_uden_label_er_doed(self) -> None:
        niveau, _ = _form({"kind": "input", "bind": "navn"})
        assert niveau == "død"

    def test_ugyldig_regex_i_pattern_afvises(self) -> None:
        niveau, fejl = _form({
            "kind": "input", "bind": "navn", "label": "Navn", "pattern": "[a-",
        })
        assert niveau == "død"
        assert any("regex" in f for f in fejl)

    def test_min_length_stoerre_end_max_length_afvises(self) -> None:
        niveau, fejl = _form({
            "kind": "input", "bind": "navn", "label": "Navn",
            "minLength": 10, "maxLength": 3,
        })
        assert niveau == "død"
        assert any("minLength" in f for f in fejl)

    def test_negativ_min_length_afvises(self) -> None:
        niveau, _ = _form({
            "kind": "input", "bind": "navn", "label": "Navn", "minLength": -1,
        })
        assert niveau == "død"

    def test_required_som_tekst_afvises(self) -> None:
        niveau, fejl = _form({
            "kind": "input", "bind": "navn", "label": "Navn", "required": "ja",
        })
        assert niveau == "død"
        assert any("required" in f for f in fejl)

    def test_value_som_tal_afvises(self) -> None:
        niveau, _ = _form({
            "kind": "input", "bind": "navn", "label": "Navn", "value": 42,
        })
        assert niveau == "død"

    def test_input_taelles_som_bundet_felt(self) -> None:
        # Et input-felt med bind er lokal state — ellers ville en formular med
        # kun et input-felt blive kasseret som «ingen bundne felter».
        niveau, fejl = _diagnosticér({
            "type": "form",
            "fields": [{"kind": "input", "bind": "navn", "label": "Navn"}],
        })
        assert niveau == "ok", fejl

    def test_input_over_feltloftet_er_delvis(self) -> None:
        felter = [
            {"kind": "input", "bind": f"f{i}", "label": f"F{i}"} for i in range(11)
        ]
        niveau, fejl = _diagnosticér({"type": "form", "fields": felter})
        assert niveau == "delvis"
        assert any("vises" in f for f in fejl)


class TestFormInputRegler:
    def test_email_og_numeric_accepteres_som_bools(self) -> None:
        niveau, fejl = _form({
            "kind": "input", "bind": "mail", "label": "Mail",
            "email": True, "numeric": False,
        })
        assert niveau == "ok", fejl

    def test_email_som_tekst_afvises(self) -> None:
        niveau, fejl = _form({
            "kind": "input", "bind": "mail", "label": "Mail", "email": "ja",
        })
        assert niveau == "død"
        assert any("email" in f for f in fejl)

    def test_pattern_over_200_tegn_afvises(self) -> None:
        niveau, _ = _form({
            "kind": "input", "bind": "navn", "label": "Navn",
            "pattern": "a" * 201,
        })
        assert niveau == "død"
