"""Load configuration JSON without ambiguous duplicate fields."""

from json import loads
from pathlib import Path
from typing import Any


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate configuration field.")
    return fields


def load_json_document(path: Path) -> Any:
    return loads(path.read_bytes(), object_pairs_hook=_unique_fields)
