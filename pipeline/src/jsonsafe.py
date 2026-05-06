"""Strict JSON helpers that never emit NaN/Infinity (which break browsers)."""

from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd


def clean(value: Any) -> Any:
    """Recursively replace NaN/inf/pd.NA with None and pd.Timestamp with iso strings."""
    if value is None:
        return None
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    if value is pd.NA:
        return None
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    return value


def write(path: Path, obj: Any, *, indent: int | None = 2) -> None:
    path.write_text(
        json.dumps(clean(obj), indent=indent, allow_nan=False, default=str),
        encoding="utf-8",
    )
