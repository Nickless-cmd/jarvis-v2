"""Ordinary typing over the owner stream never follows focus to a different target."""
from types import SimpleNamespace

import pytest

from core.browser.panel_field import PanelField


def test_binds_one_edit_to_one_live_controlled_field():
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as driver:
        try:
            browser = driver.chromium.launch()
        except Exception as exc:
            if "Executable doesn't exist" in str(exc):
                pytest.skip("install playwright chromium")
            raise
        page = browser.new_page()
        page.set_content("""<input id=a><input id=b><input id=p type=password>
                         <input id=r readonly><textarea id=t></textarea>""")
        ctx = SimpleNamespace(page=page)
        field = PanelField()

        def apply(action, rid=1, version="v1", text="æøå🍓"):
            return field.apply(ctx, dict(action=action, request=rid, text=text), version)

        for target in ("p", "r"):
            page.focus("#" + target)
            assert apply("select") == "invalid"
        page.focus("#a")
        assert apply("select") == "ready"
        assert apply("insert", version="v2") == "invalid"
        assert apply("insert", rid=2) == "invalid"
        page.focus("#b")
        assert apply("insert") == "invalid"
        assert page.input_value("#a") == page.input_value("#b") == ""
        assert apply("select") == "ready"
        page.evaluate("b.type = 'password'")
        assert apply("insert") == "invalid"
        page.focus("#a")
        assert apply("select") == "ready"
        page.evaluate("a.replaceWith(a.cloneNode()); document.querySelector('#a').focus()")
        assert apply("insert") == "invalid"
        assert apply("select") == "ready"
        page.evaluate("location.hash='next'")
        assert apply("insert") == "invalid"
        assert apply("select") == "ready"
        ctx.page = browser.new_page()
        assert apply("insert") == "invalid"
        ctx.page = page
        page.bring_to_front()
        page.focus("#a")
        page.evaluate("a.maxLength=3")
        assert apply("select") == "ready"
        assert apply("insert") == "invalid"
        assert page.input_value("#a") == ""
        page.focus("#t")
        for text in ("", "a" * 2001, "x\ny"):
            assert apply("select") == "ready"
            assert apply("insert", text=text) == "invalid"
        assert apply("select") == "ready"
        assert apply("cancel") == "invalid"
        assert apply("insert") == "invalid"
        assert apply("select") == "ready"
        assert apply("insert") == "inserted"
        assert apply("insert") == "invalid"
        assert page.input_value("#t") == "æøå🍓"
        browser.close()
