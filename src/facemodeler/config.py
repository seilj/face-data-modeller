"""Application settings (stored as JSON in the data directory)."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, Any] = {
    "host": "127.0.0.1",
    "port": 8765,
    "language": "ko",
    "ollama": {
        "url": "http://localhost:11434",
        "model": "",
        "temperature": 0.2,
        "num_ctx": 8192,
        "timeout": 180,
        "max_retries": 2,
        "log": True,
    },
    "rules": {
        "rule.singleObservable": True,
        "rule.entityUniqueness": True,
        "rule.identifierRequired": True,
        "rule.completeness": True,
    },
    "precision.real": 0.001,
    "precision.integer": 1,
    "upload_limit_mb": 64,
    "autoIdentifier": True,
}


def data_dir() -> Path:
    env = os.environ.get("FACEMODELER_HOME")
    if env:
        p = Path(env)
    else:
        p = Path.home() / "FaceModeler"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


class Settings:
    def __init__(self, home: Path | None = None):
        self.home = home or data_dir()
        self.path = self.home / "settings.json"
        self.values = dict(DEFAULTS)
        if self.path.exists():
            try:
                self.values = _merge(DEFAULTS, json.loads(self.path.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                pass

    def get(self, key: str, default: Any = None) -> Any:
        return self.values.get(key, default)

    def update(self, patch: dict) -> dict:
        self.values = _merge(self.values, patch)
        self.save()
        return self.values

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.values, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def rule_settings(self) -> dict:
        r = dict(self.values.get("rules", {}))
        r["precision.real"] = self.values.get("precision.real", 0.001)
        return r
