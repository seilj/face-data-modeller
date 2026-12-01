"""Serving the offline UI.

Why this exists: on many Windows PCs the registry maps ``.js`` to ``text/plain``
(HKEY_CLASSES_ROOT\\.js "Content Type"). Python's ``mimetypes`` reads the registry, so a plain
``StaticFiles`` sends JavaScript as text/plain and browsers refuse to run ES modules
("Strict MIME type checking is enforced for module scripts") -> blank page.
We therefore never ask ``mimetypes`` for UI files; the content type comes from the fixed table below.

The UI is served under ``/ui/<build>/`` where ``<build>`` is a hash of the static files, so a browser
never reuses a stale cached copy (including one cached with the wrong content type) after an update.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".map": "application/json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".md": "text/markdown; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
}


def content_type(path: str | os.PathLike) -> str | None:
    return CONTENT_TYPES.get(os.path.splitext(str(path))[1].lower())


def build_id(static_dir: Path) -> str:
    """Short hash of every file under the UI directory (path + bytes)."""
    h = hashlib.sha1()
    for p in sorted(static_dir.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(static_dir).as_posix().encode("utf-8"))
            h.update(p.read_bytes())
    return h.hexdigest()[:10]


class UIStaticFiles(StaticFiles):
    """StaticFiles with a fixed content-type table and no conditional/heuristic caching.

    The files are small and served from localhost, so we always answer 200 and tell the browser
    not to store them; correctness beats the few milliseconds a 304 would save.
    """

    def file_response(self, full_path, stat_result, scope, status_code: int = 200):
        return FileResponse(full_path, status_code=status_code, stat_result=stat_result,
                            media_type=content_type(full_path),
                            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


def render_index(static_dir: Path, build: str) -> str:
    """index.html with asset URLs pointed at the versioned UI path."""
    html = (static_dir / "index.html").read_text(encoding="utf-8")
    return html.replace('"/static/', f'"/ui/{build}/')
