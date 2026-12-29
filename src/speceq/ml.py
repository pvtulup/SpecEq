"""Experimental CPU catalog matching."""

from collections.abc import Iterable, Mapping

__all__ = ["match_catalog"]


def match_catalog(
    cards: Iterable[str | Mapping[str, object]], *, expand: bool = False, workers: int = 1
) -> list[tuple[int, int]]:
    """Suggest duplicate pairs as zero-based positions in the input catalog.

    Accept title strings or mappings with title and optional brand and description.
    Expand retrieval beyond the top five with expand=True. On platforms using
    spawn, call from a guarded main function when workers exceeds one.
    """
    if not isinstance(expand, bool):
        raise TypeError("expand must be a bool")
    if type(workers) is not int:
        raise TypeError("workers must be an integer")
    if workers < 1:
        raise ValueError("workers must be positive")
    if isinstance(cards, (str, bytes, Mapping)):
        raise TypeError("cards must be an iterable of titles or mappings")
    rows = []
    for i, card in enumerate(cards):
        if isinstance(card, str):
            card = {"title": card}
        if not isinstance(card, Mapping):
            raise TypeError(f"cards[{i}] must be a title or mapping")
        row = {}
        for key in ("title", "brand", "description"):
            v = card.get(key, "")
            if v is None and key != "title":
                v = ""
            if not isinstance(v, str):
                raise TypeError(f"cards[{i}].{key} must be a string")
            row[key] = v.strip()
        if not row["title"]:
            raise ValueError(f"cards[{i}].title must not be empty")
        rows.append(row)
    if len(rows) < 2:
        return []
    try:
        from ._ml.matcher import match
    except ModuleNotFoundError as e:
        if e.name not in {"catboost", "sklearn", "numpy", "scipy"}:
            raise
        raise ImportError(
            "Catalog matching requires CatBoost, NumPy and scikit-learn on a supported platform"
        ) from e
    return match(rows, expand, workers)
