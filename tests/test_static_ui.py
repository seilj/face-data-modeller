"""UI serving must not depend on the OS MIME registry.

Regression: on Windows PCs whose registry maps .js to text/plain, Python's mimetypes returned
text/plain, browsers refused the ES modules and the page stayed blank.
"""
import mimetypes
import re

import pytest


@pytest.fixture
def poisoned_mimetypes():
    mimetypes.init()
    saved = {ext: mimetypes.types_map.get(ext) for ext in (".js", ".css", ".mjs")}
    for ext in saved:
        mimetypes.add_type("text/plain", ext)
    yield
    for ext, ct in saved.items():
        mimetypes.add_type(ct or "application/octet-stream", ext)


@pytest.fixture
def client(home):
    from starlette.testclient import TestClient
    from facemodeler.api import create_app
    return TestClient(create_app(home))


def test_index_points_at_versioned_ui(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    build = client.get("/api/health").json()["ui"]
    assert re.fullmatch(r"[0-9a-f]{10}", build)
    assert f'src="/ui/{build}/js/main.js"' in r.text
    assert f'href="/ui/{build}/css/app.css"' in r.text
    assert '"/static/' not in r.text


def test_js_and_css_types_ignore_os_registry(client, poisoned_mimetypes):
    assert mimetypes.guess_type("x.js")[0] == "text/plain"  # the Windows situation
    build = client.get("/api/health").json()["ui"]
    for base in (f"/ui/{build}", "/static"):
        js = client.get(f"{base}/js/main.js")
        assert js.status_code == 200
        assert js.headers["content-type"].startswith("text/javascript")
        assert js.headers["cache-control"] == "no-store"
        assert js.headers["x-content-type-options"] == "nosniff"
        css = client.get(f"{base}/css/app.css")
        assert css.headers["content-type"].startswith("text/css")


def test_every_module_import_resolves(client):
    """All relative imports in the UI point at files the server actually serves as JavaScript."""
    build = client.get("/api/health").json()["ui"]
    seen, todo = set(), ["main.js"]
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        r = client.get(f"/ui/{build}/js/{name}")
        assert r.status_code == 200, name
        assert r.headers["content-type"].startswith("text/javascript"), name
        todo += re.findall(r"""(?:from|import\()\s*['"]\./([\w-]+\.js)['"]""", r.text)
    assert {"main.js", "api.js", "store.js", "prefs.js"} <= seen


def test_ui_has_no_direct_localstorage_access():
    """localStorage may throw under strict browser policies; only prefs.js may touch it."""
    from importlib import resources
    js_dir = resources.files("facemodeler").joinpath("static", "js")
    offenders = [p.name for p in js_dir.iterdir()
                 if p.name.endswith(".js") and p.name != "prefs.js"
                 and "localStorage" in p.read_text(encoding="utf-8")]
    assert offenders == []
