Test-only FastAPI compatibility shim (subset) built on Starlette.

Used **only** by the test-suite when the real `fastapi` package is not installed (the sandbox
where this tool was developed had no FastAPI and no network). Production always uses real
FastAPI – see `pyproject.toml`. Supports exactly the features used by `facemodeler.api.app`.
