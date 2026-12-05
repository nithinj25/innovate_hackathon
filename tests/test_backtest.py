"""Part H, model-free parts: changelog slicing, PR refs, symbol mapping, recall hits."""
from factory import backtest as bt


def test_changelog_slices_without_leakage():
    old, new = bt.changelog_upto("8.1.7", "8.5.1")
    assert "## Version 8.1.7" in old and "## Version 8.1.8" not in old
    assert "## Version 8.1.8" in new and "## Version 8.5.1" in new and "## Version 8.1.7" not in new


def test_pr_refs_follow_cleaned_text():
    text = "- Add `x` to {class}`Option`. {issue}`1` {pr}`42`\n  more text {pr}`43`\n\nother"
    assert bt.pr_refs(text) == {"Add `x` to `Option`. more text": [42, 43]}


def test_innermost_symbol():
    src = "class A:\n    def f(self):\n        return 1\n\n    x = 2\n\ndef g():\n    pass\n"
    defs = bt._qualnames(src, "click.m")
    assert bt._innermost(defs, 3, "click.m") == "click.m.A.f"
    assert bt._innermost(defs, 5, "click.m") == "click.m.A"
    assert bt._innermost(defs, 8, "click.m") == "click.m.g"
    assert bt._innermost(defs, 6, "click.m") == "click.m"


def test_hit_rule():
    assert bt._hit(["click.core.Option"], {"click.core.Option.__init__"})
    assert bt._hit(["click.core.Option.__init__"], {"click.core.Option"})
    assert not bt._hit(["click.core.Option"], {"click.core"})        # a module is not a hit
    assert not bt._hit(["click.types.Path"], {"click.core.Option"})


def test_old_prompt_names_only_the_old_release():
    text = bt.old_system("8.1.7", "options_arguments", growth=True)
    assert "8.1.7" in text and "8.5.1" not in text and "check_upstream" not in text
