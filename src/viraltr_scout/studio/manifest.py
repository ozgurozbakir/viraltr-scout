from __future__ import annotations

import json
import os
from dataclasses import asdict
from enum import Enum
from pathlib import Path
from typing import Any

from .models import StudioManifest


def write_manifest(path: Path, manifest: StudioManifest) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        asdict(manifest),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        default=_json_default,
    )
    temp_path = path.with_suffix(path.suffix + ".tmp")
    temp_path.write_text(payload + "\n", encoding="utf-8")
    os.replace(temp_path, path)


def _json_default(value: Any):
    if isinstance(value, Enum):
        return value.value
    raise TypeError(f"Cannot JSON-encode {type(value)!r}")
