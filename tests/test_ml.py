"""The rule path and validation work without the ML extra."""

import subprocess
import sys
from pathlib import Path

import pytest

from speceq.ml import match_catalog


def test_lazy_import():
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; import speceq.ml; assert not {'catboost','sklearn','numpy'}.intersection(sys.modules)",
        ],
        check=True,
    )


def test_model_assets():
    from speceq import ml

    data = Path(ml.__file__).parent / "_ml" / "data"
    assert (data / "columns.json").is_file()
    assert len(list(data.glob("*.cbm"))) == 8


@pytest.mark.parametrize(
    ("cards", "error"),
    [
        ("one", TypeError),
        ([2], TypeError),
        ([{}], ValueError),
        (["  "], ValueError),
        ([{"title": "lens", "brand": 3}], TypeError),
    ],
)
def test_bad_input(cards, error):
    with pytest.raises(error):
        match_catalog(cards)


def test_options_and_singletons():
    with pytest.raises(TypeError):
        match_catalog([], workers=True)
    with pytest.raises(ValueError):
        match_catalog([], workers=0)
    with pytest.raises(TypeError):
        match_catalog([], expand=1)
    assert match_catalog([]) == []
    assert match_catalog(iter(["one"])) == []


def test_inference():
    pytest.importorskip("catboost")
    pytest.importorskip("sklearn")
    cards = ["Canon EOS R6 Mark II", {"title": "Canon EOS R6 Mark II"}, "Sony A7 IV"]
    assert match_catalog(cards) == [(0, 1)]
    assert match_catalog(iter(cards), expand=True, workers=2) == [(0, 1)]
    assert match_catalog(["!!!", "..."]) == []
