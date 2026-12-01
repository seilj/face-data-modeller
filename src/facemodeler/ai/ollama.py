"""Minimal Ollama HTTP client (stdlib only – works fully offline against a local server)."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from typing import Callable, Iterator


class OllamaError(RuntimeError):
    def __init__(self, ko: str, en: str):
        super().__init__(en)
        self.ko, self.en = ko, en


class OllamaClient:
    def __init__(self, url: str = "http://localhost:11434", timeout: float = 180):
        self.url = url.rstrip("/")
        self.timeout = timeout

    def _req(self, path: str, body: dict | None = None, timeout: float | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.url + path, data=data, method="POST" if body is not None else "GET",
                                     headers={"Content-Type": "application/json"})
        try:
            return urllib.request.urlopen(req, timeout=timeout or self.timeout)  # noqa: S310 (local URL)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:400]
            raise OllamaError(f"Ollama 오류 {e.code}: {detail}", f"Ollama error {e.code}: {detail}") from e
        except (urllib.error.URLError, OSError) as e:
            raise OllamaError(f"Ollama 서버({self.url})에 연결할 수 없습니다. ollama가 실행 중인지 확인하세요. ({e})",
                              f"Cannot reach Ollama at {self.url}: {e}") from e

    def tags(self) -> list[dict]:
        with self._req("/api/tags", timeout=5) as r:
            return json.loads(r.read().decode("utf-8")).get("models", [])

    def chat_stream(self, model: str, messages: list[dict], fmt: dict | str | None = None,
                    options: dict | None = None, cancel: threading.Event | None = None) -> Iterator[str]:
        body = {"model": model, "messages": messages, "stream": True, "options": options or {}}
        if fmt is not None:
            body["format"] = fmt
        resp = self._req("/api/chat", body)
        try:
            for line in resp:
                if cancel is not None and cancel.is_set():
                    break
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line.decode("utf-8"))
                if obj.get("error"):
                    raise OllamaError(f"Ollama 오류: {obj['error']}", f"Ollama error: {obj['error']}")
                chunk = (obj.get("message") or {}).get("content", "")
                if chunk:
                    yield chunk
                if obj.get("done"):
                    break
        finally:
            resp.close()

    def chat(self, model: str, messages: list[dict], fmt: dict | str | None = None, options: dict | None = None,
             on_token: Callable[[str], None] | None = None, cancel: threading.Event | None = None) -> str:
        out = []
        for chunk in self.chat_stream(model, messages, fmt, options, cancel):
            out.append(chunk)
            if on_token:
                on_token(chunk)
        return "".join(out)
