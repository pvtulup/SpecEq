"""Input checks shared by the Python and native entry points."""

from collections.abc import Iterable, Iterator


def check_text(value: object, name: str, index: int | None = None) -> None:
    if not isinstance(value, str):
        where = name if index is None else f"{name} at index {index}"
        raise TypeError(f"{where} must be a string, got {type(value).__name__}")


def check_collection(values: object, name: str) -> None:
    # Preserve single-pass iterators and the older sequence protocol.
    if isinstance(values, (str, bytes, bytearray, memoryview)) or (
        not isinstance(values, Iterable) and not hasattr(type(values), "__getitem__")
    ):
        raise TypeError(f"{name} must be a non-string iterable")


def checked_titles(titles: Iterable[str], start: int = 0) -> Iterator[str]:
    """Validate before hashing. Native blocks of plain strings skip this path."""
    for i, title in enumerate(titles, start):
        if type(title) is not str:
            check_text(title, "title", i)
        yield title


def check_flag(value: bool, name: str) -> None:
    if not isinstance(value, bool):
        raise TypeError(f"{name} must be a bool")
