import subprocess
import sys

import pytest

from speceq import audit, mine_negatives
from speceq.integrations import compare_dataframe, compare_product_dataframe


@pytest.fixture(params=["pandas", "polars"])
def lib(request):
    return pytest.importorskip(request.param)


def test_query_frame(lib):
    df = lib.DataFrame(
        {
            "q": ["1kg", "1kg", "1kg", None, " ", "1kg"],
            "t": ["1000g", "tea", "2kg", "2kg", "tea", "1000g"],
        }
    )
    original = list(df.columns)
    out = compare_dataframe(df, query="q", title="t")
    assert type(df) is type(out)
    assert list(df.columns) == original
    assert list(out["status"]) == ["match", "unknown", "conflict", "unknown", "unknown", "match"]
    assert list(out["reason"])[1:5] == ["mass", "mass", "missing_input", "missing_input"]
    assert list(out["has_conflict"]) == [False, False, True, False, False, False]
    assert list(out["t"]) == list(df["t"])


def test_product_frame(lib):
    df = lib.DataFrame(
        {
            "a": ["SSD 1TB", "iPhone 14", "iPhone 14"],
            "b": ["HDD 1TB", "iPhone 14 128GB", "iPhone 14"],
        }
    )
    result = compare_product_dataframe(df, "a", "b", prefix="spec_")
    reverse = compare_product_dataframe(df, "b", "a")
    assert (
        list(result["spec_status"]) == list(reverse["status"]) == ["conflict", "unknown", "match"]
    )
    assert list(result["spec_reason"])[:2] == ["category", "storage"]
    assert list(result["spec_is_match"]) == [False, False, True]
    assert list(result["spec_relation"]) == ["unrelated", "unknown", "same"]
    assert list(result["spec_differences"]) == ["category", "", ""]


def test_product_schema(lib):
    frame = lib.DataFrame({"left": [None, "iPhone 15 black"], "right": ["a", "iPhone 15 white"]})
    out = compare_product_dataframe(frame)
    assert list(out["relation"]) == ["unknown", "variant"]
    assert list(out["differences"]) == ["", "color"]
    assert list(out["relation_reason"]) == ["Missing input.", "Same model, different color."]
    with pytest.raises(ValueError, match="relation"):
        compare_product_dataframe(out)
    empty = compare_product_dataframe(lib.DataFrame({"left": [], "right": []}))
    assert list(empty.columns) == list(out.columns)


def test_empty(lib):
    empty = lib.DataFrame({"query": [], "title": []})
    out = compare_dataframe(empty)
    assert len(out) == 0 and len(out.columns) == 7
    assert str(out["is_unknown"].dtype).lower() in {"bool", "boolean"}


def test_column_validation(lib):
    df = lib.DataFrame({"query": ["1 kg"], "title": ["1000 g"], "status": ["open"]})
    with pytest.raises(ValueError, match="prefix"):
        compare_dataframe(df)
    with pytest.raises(KeyError):
        compare_dataframe(df, query="missing")
    with pytest.raises(TypeError, match="prefix"):
        compare_dataframe(df, prefix=None)
    with pytest.raises(TypeError, match="query"):
        compare_dataframe(df, query=[])
    with pytest.raises(TypeError, match="left"):
        compare_product_dataframe(df, left=42)
    result = compare_dataframe(df, prefix="spec_")
    assert list(result["status"]) == ["open"]
    assert list(result["spec_status"]) == ["match"]


def test_pandas_preserves_duplicate_index_and_missing_values():
    pd = pytest.importorskip("pandas")
    df = pd.DataFrame(
        {"query": ["1kg"] * 5, "title": [pd.NA, float("nan"), 42, "1kg", "2kg"]},
        index=[9, 2, 2, 1, 1],
    )
    out = compare_dataframe(df)
    pd.testing.assert_frame_equal(df, out[df.columns])
    assert list(out.status) == ["unknown", "unknown", "unknown", "match", "conflict"]
    with pytest.raises(ValueError, match="ambiguous"):
        compare_dataframe(pd.concat([df, df], axis=1))


def test_lazy_frame_is_rejected():
    pl = pytest.importorskip("polars")
    with pytest.raises(TypeError, match="eager"):
        compare_dataframe(pl.LazyFrame())


def test_no_optional_imports():
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, speceq.integrations; assert 'pandas' not in sys.modules and 'polars' not in sys.modules",
        ],
        check=True,
    )


def test_dataset_iterators(lib):
    df = lib.DataFrame(
        {
            "query": ["SSD 256 GB", "SSD 256 GB"],
            "title": ["SSD 512 GB", "SSD 256 GB"],
            "label": [1, 0],
        }
    )
    rows = df.itertuples(index=False, name=None) if lib.__name__ == "pandas" else df.iter_rows()
    assert [issue.index for issue in audit(rows)] == [0, 1]
    assert [n.index for n in mine_negatives("SSD 256 GB", df["title"])] == [0]


def test_explicit_default_parser(lib):
    frame = lib.DataFrame({"query": ["1 kg"], "title": ["1000 g"]})
    for compare in (compare_dataframe, compare_product_dataframe):
        expected = compare(frame, "query", "title")
        actual = compare(frame, "query", "title", parser=None)
        assert actual.equals(expected)
