"""Development runner. Uses the test-only FastAPI shim when real FastAPI is not installed."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
if importlib.util.find_spec("fastapi") is None:
    sys.path.insert(0, str(ROOT / "tests" / "support" / "fastapi_shim"))

import uvicorn  # noqa: E402

from facemodeler.api import create_app  # noqa: E402

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="warning")
