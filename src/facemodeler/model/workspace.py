"""Workspace = user model (editable) + SDM library (read-only), resolved as one id space."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from ..metamodel import metamodel
from .element import Element, Model


class Workspace:
    def __init__(self, user: Model, sdm: Model | None = None):
        self.user = user
        self.sdm = sdm
        self._sdm_cache: dict | None = None
        self._user_cache: dict | None = None
        self._user_cache_version = -1

    # --- lookup ---------------------------------------------------------------
    def get(self, id: str | None) -> Element | None:
        if not id:
            return None
        el = self.user.index.get(id)
        if el is None and self.sdm is not None:
            el = self.sdm.index.get(id)
        return el

    def is_sdm(self, el: Element | None) -> bool:
        return bool(el is not None and self.sdm is not None and el.readonly and el.id in self.sdm.index)

    def elements(self, include_sdm: bool = True) -> Iterator[Element]:
        if include_sdm and self.sdm is not None:
            yield from self.sdm.elements()
        yield from self.user.elements()

    # --- caches ---------------------------------------------------------------
    @staticmethod
    def _build(model: Model) -> dict:
        mm = metamodel()
        backrefs: dict[str, list[tuple[Element, str]]] = defaultdict(list)
        by_kind: dict[str, list[Element]] = defaultdict(list)
        for el in model.elements():
            mc = mm.classes.get(el.type)
            if mc is None:
                continue
            for anc in mc.ancestors:
                by_kind[anc].append(el)
            for fname, f in mc.features.items():
                if f.is_reference:
                    for t in el.refs(fname):
                        backrefs[t].append((el, fname))
        return {"backrefs": backrefs, "by_kind": by_kind}

    def _caches(self) -> list[dict]:
        if self.sdm is not None and self._sdm_cache is None:
            self._sdm_cache = self._build(self.sdm)
        if self._user_cache is None or self._user_cache_version != self.user.version:
            self._user_cache = self._build(self.user)
            self._user_cache_version = self.user.version
        out = [self._user_cache]
        if self._sdm_cache is not None:
            out.append(self._sdm_cache)
        return out

    def invalidate(self) -> None:
        self._user_cache = None

    def of_kind(self, kind: str, include_sdm: bool = True) -> list[Element]:
        out: list[Element] = []
        caches = self._caches()
        for i, c in enumerate(caches):
            if i > 0 and not include_sdm:
                break
            out.extend(c["by_kind"].get(kind, ()))
        return out

    def referrers(self, id: str, feature: str | None = None) -> list[Element]:
        out = []
        for c in self._caches():
            for el, f in c["backrefs"].get(id, ()):
                if feature is None or f == feature:
                    out.append(el)
        return out

    def realized_by(self, id: str) -> list[Element]:
        return self.referrers(id, "realizes")
