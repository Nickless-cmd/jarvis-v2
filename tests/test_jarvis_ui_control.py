"""DIL-kontrol: sti-parsing, skalartyper og kontroludfoldning."""
from core.services import jarvis_ui_control as jc


def test_sti_dele_parses_names_and_indices():
    assert jc._sti_dele("a.b") == ["a", "b"]
    assert jc._sti_dele("a[0].b") == ["a", 0, "b"]
    assert jc._sti_dele("liste[2]") == ["liste", 2]


def test_sti_dele_rejects_state_and_bad_paths():
    assert jc._sti_dele("state") is None
    assert jc._sti_dele("") is None
    assert jc._sti_dele("a.") is None
    assert jc._sti_dele("a[²]") is None
    assert jc._sti_dele("a[abc]") is None


def test_er_skalar_accepts_finite_scalars_only():
    assert jc._er_skalar(True) is True
    assert jc._er_skalar("tekst") is True
    assert jc._er_skalar(3) is True
    assert jc._er_skalar(float("nan")) is False
    assert jc._er_skalar({"a": 1}) is False
    assert jc._er_skalar(None) is False


def test_udfold_kontrol_if_else_picks_the_branch():
    assert jc.udfold_kontrol("{#if x}ja{:else}nej{/if}", {"x": True}) == "ja"
    assert jc.udfold_kontrol("{#if x}ja{:else}nej{/if}", {"x": False}) == "nej"


def test_udfold_kontrol_each_over_a_scalar_list():
    out = jc.udfold_kontrol("{#each liste som navn}[{navn}]{/each}", {"liste": ["a", "b"]})
    assert out == "[a][b]"
