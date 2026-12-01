import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

# Real FastAPI is used when installed. The development sandbox had no FastAPI (and no network), so
# the HTTP layer is exercised through a small Starlette-based shim in that case only.
if importlib.util.find_spec("fastapi") is None:
    sys.path.insert(0, str(ROOT / "tests" / "support" / "fastapi_shim"))
if importlib.util.find_spec("httpx") is None:
    for cand in Path.home().glob(".local/share/uv/tools/*/lib/python3.*/site-packages"):
        if (cand / "httpx").exists():
            sys.path.append(str(cand))
            break

import pytest  # noqa: E402

SDM_PATH = ROOT / "src" / "facemodeler" / "data" / "sdm" / "FACE_3.1_Shared_Data_Model_v3.1.10.face.xml"


@pytest.fixture(scope="session")
def sdm_model():
    from facemodeler.xmi import read_face
    m, _ = read_face(SDM_PATH, readonly=True)
    return m


@pytest.fixture()
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("FACEMODELER_HOME", str(tmp_path))
    return tmp_path


@pytest.fixture()
def project(home):
    from facemodeler.sdm import SdmLibrary
    from facemodeler.store import ProjectManager
    lib = SdmLibrary(home)
    pm = ProjectManager(home, lib)
    return pm.create("Test", "DSDM")
