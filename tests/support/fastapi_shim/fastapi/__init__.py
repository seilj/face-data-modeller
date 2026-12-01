"""Test-only FastAPI subset on top of Starlette (see README.md)."""
from __future__ import annotations

import inspect
import json
import types
import typing
from typing import Any, Callable

from pydantic import BaseModel, ValidationError
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

__version__ = "0.0-shim"


class HTTPException(Exception):
    def __init__(self, status_code: int, detail: Any = None):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class _Marker:
    def __init__(self, default: Any = inspect.Parameter.empty, **kw):
        self.default = default


class _File(_Marker):
    pass


class _Form(_Marker):
    pass


class _Query(_Marker):
    pass


def File(default: Any = inspect.Parameter.empty, **kw):  # noqa: N802
    return _File(default)


def Form(default: Any = inspect.Parameter.empty, **kw):  # noqa: N802
    return _Form(default)


def Query(default: Any = inspect.Parameter.empty, **kw):  # noqa: N802
    return _Query(default)


def Body(default: Any = inspect.Parameter.empty, **kw):  # noqa: N802
    return _Marker(default)


def _unwrap(ann):
    origin = typing.get_origin(ann)
    if origin in (typing.Union, types.UnionType):
        args = [a for a in typing.get_args(ann) if a is not type(None)]
        return args[0] if args else str
    return ann


def _conv(raw: str, ann):
    ann = _unwrap(ann)
    if ann is bool:
        return raw.lower() in ("1", "true", "yes", "on")
    if ann is int:
        return int(raw)
    if ann is float:
        return float(raw)
    return raw


def _jsonable(obj):
    if isinstance(obj, BaseModel):
        return obj.model_dump()
    return obj


def _make_endpoint(app: "FastAPI", func: Callable):
    sig = inspect.signature(func)
    hints = typing.get_type_hints(func)

    async def endpoint(request: Request):
        kwargs: dict[str, Any] = {}
        form = None
        try:
            for name, param in sig.parameters.items():
                ann = hints.get(name, param.annotation)
                default = param.default
                base = _unwrap(ann)
                if base is Request:
                    kwargs[name] = request
                elif name in request.path_params:
                    kwargs[name] = _conv(request.path_params[name], ann)
                elif isinstance(default, _File) or base is UploadFile:
                    form = form or await request.form()
                    kwargs[name] = form.get(name)
                elif isinstance(default, _Form):
                    form = form or await request.form()
                    v = form.get(name)
                    kwargs[name] = v if v is not None else default.default
                elif inspect.isclass(base) and issubclass(base, BaseModel):
                    kwargs[name] = base.model_validate(json.loads(await request.body() or b"{}"))
                elif typing.get_origin(base) is dict or base is dict:
                    kwargs[name] = json.loads(await request.body() or b"{}")
                else:
                    raw = request.query_params.get(name)
                    d = default.default if isinstance(default, _Marker) else default
                    if raw is None:
                        if d is inspect.Parameter.empty:
                            return JSONResponse({"detail": f"missing query parameter {name}"}, status_code=422)
                        kwargs[name] = d
                    else:
                        kwargs[name] = _conv(raw, ann)
            if inspect.iscoroutinefunction(func):
                result = await func(**kwargs)
            else:
                result = await run_in_threadpool(func, **kwargs)
        except HTTPException as e:
            return JSONResponse({"detail": e.detail}, status_code=e.status_code)
        except ValidationError as e:
            return JSONResponse({"detail": json.loads(e.json())}, status_code=422)
        except Exception as e:
            for cls, h in app._handlers:
                if isinstance(e, cls):
                    return await h(request, e)
            raise
        if isinstance(result, Response):
            return result
        return JSONResponse(_jsonable(result))
    return endpoint


class APIRouter:
    def __init__(self, prefix: str = ""):
        self.prefix = prefix
        self.routes: list[tuple[str, str, Callable]] = []

    def _add(self, method: str, path: str):
        def deco(fn):
            self.routes.append((method, self.prefix + path, fn))
            return fn
        return deco

    def get(self, path, **kw):
        return self._add("GET", path)

    def post(self, path, **kw):
        return self._add("POST", path)

    def put(self, path, **kw):
        return self._add("PUT", path)

    def patch(self, path, **kw):
        return self._add("PATCH", path)

    def delete(self, path, **kw):
        return self._add("DELETE", path)


class FastAPI(Starlette):
    def __init__(self, title: str = "", version: str = "", **kw):
        super().__init__()
        self.title = title
        self.version = version
        self._handlers: list[tuple[type, Callable]] = []
        self._direct = APIRouter()

    def include_router(self, router: APIRouter):
        for method, path, fn in router.routes:
            self.router.routes.append(Route(path, _make_endpoint(self, fn), methods=[method]))

    def get(self, path, **kw):
        def deco(fn):
            self.router.routes.append(Route(path, _make_endpoint(self, fn), methods=["GET"]))
            return fn
        return deco

    def middleware(self, kind: str):
        def deco(fn):
            self.add_middleware(BaseHTTPMiddleware, dispatch=fn)
            return fn
        return deco

    def exception_handler(self, cls):
        def deco(fn):
            self._handlers.append((cls, fn))
            return fn
        return deco
