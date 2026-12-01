"""SDM library: discovery, loading (read-only), browse tree and keyword (BM25) search."""
from __future__ import annotations

import math
import re
import time
from collections import Counter, defaultdict
from importlib import resources
from pathlib import Path

from ..model import Element, Model
from ..xmi import read_face

_SPLIT = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+|[가-힣]+")
STOP = {"the", "a", "an", "of", "and", "or", "to", "in", "for", "is", "as", "by", "on", "with", "that", "be", "this",
        "it", "are", "from", "at", "which", "used", "its", "can", "e", "g"}


def tokens(text: str) -> list[str]:
    out = []
    for m in _SPLIT.findall(text or ""):
        t = m.lower()
        if t not in STOP and len(t) > 1:
            out.append(t)
    return out


class BM25:
    def __init__(self, docs: list[tuple[str, list[str]]], k1: float = 1.4, b: float = 0.7):
        self.ids = [d[0] for d in docs]
        self.tfs = [Counter(d[1]) for d in docs]
        self.lens = [len(d[1]) or 1 for d in docs]
        self.avg = sum(self.lens) / max(len(self.lens), 1)
        df: Counter = Counter()
        for tf in self.tfs:
            df.update(tf.keys())
        n = len(docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self.k1, self.b = k1, b
        self.inv: dict[str, list[int]] = defaultdict(list)
        for i, tf in enumerate(self.tfs):
            for t in tf:
                self.inv[t].append(i)

    def search(self, query_tokens: list[str], limit: int = 20) -> list[tuple[str, float]]:
        scores: dict[int, float] = defaultdict(float)
        for t in set(query_tokens):
            idf = self.idf.get(t)
            if idf is None:
                # prefix match helps partial words ("posit" -> "position")
                cands = [k for k in self.idf if k.startswith(t)] if len(t) >= 3 else []
                for k in cands[:5]:
                    for i in self.inv[k]:
                        tf = self.tfs[i][k]
                        scores[i] += 0.5 * self.idf[k] * tf * (self.k1 + 1) / (
                            tf + self.k1 * (1 - self.b + self.b * self.lens[i] / self.avg))
                continue
            for i in self.inv[t]:
                tf = self.tfs[i][t]
                scores[i] += idf * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * self.lens[i] / self.avg))
        ranked = sorted(scores.items(), key=lambda x: -x[1])[:limit]
        return [(self.ids[i], s) for i, s in ranked]


class SdmEntry:
    def __init__(self, name: str, path: Path, bundled: bool):
        self.name = name
        self.path = path
        self.bundled = bundled
        self.model: Model | None = None
        self.search_index: BM25 | None = None
        self.load_ms = 0.0
        self.meas_by_obs: dict[str, list[Element]] = {}

    def load(self) -> Model:
        if self.model is None:
            t0 = time.perf_counter()
            self.model, _ = read_face(self.path, readonly=True)
            docs = []
            for el in self.model.elements():
                if el.meta.is_element and el.type not in ("face.ArchitectureModel",):
                    words = tokens(el.name) * 3 + tokens(el.description) + tokens(el.meta.name)
                    docs.append((el.id, words))
            self.search_index = BM25(docs)
            mb: dict[str, list[Element]] = defaultdict(list)
            for el in self.model.elements():
                if el.type == "logical.Measurement" and el.ref("realizes"):
                    mb[el.ref("realizes")].append(el)
            self.meas_by_obs = dict(mb)
            self.load_ms = round((time.perf_counter() - t0) * 1000, 1)
        return self.model

    def info(self) -> dict:
        d = {"name": self.name, "file": self.path.name, "bundled": self.bundled, "loaded": self.model is not None}
        if self.model is not None:
            dm = self.model.data_models()
            d.update({"elements": len(self.model.index), "loadMs": self.load_ms,
                      "title": dm[0].name if dm else self.model.root.name,
                      "description": (dm[0].description if dm else "")[:400]})
        return d


class SdmLibrary:
    def __init__(self, home: Path):
        self.home = home
        self.dir = home / "sdm"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.entries: dict[str, SdmEntry] = {}
        self.discover()

    def discover(self) -> None:
        found: dict[str, SdmEntry] = {}
        bundled = resources.files("facemodeler").joinpath("data", "sdm")
        for p in sorted(Path(str(bundled)).glob("*")):
            if p.suffix.lower() in (".xml", ".face"):
                found[p.name] = SdmEntry(p.name, p, True)
        for p in sorted(self.dir.glob("*")):
            if p.suffix.lower() in (".xml", ".face"):
                found[p.name] = SdmEntry(p.name, p, False)
        for k, e in found.items():
            if k in self.entries and self.entries[k].path == e.path:
                found[k] = self.entries[k]
        self.entries = found

    def default_name(self) -> str | None:
        names = sorted(self.entries)
        return names[-1] if names else None

    def get(self, name: str | None) -> SdmEntry | None:
        if not name:
            name = self.default_name()
        return self.entries.get(name or "")

    def list(self) -> list[dict]:
        return [e.info() for e in self.entries.values()]
