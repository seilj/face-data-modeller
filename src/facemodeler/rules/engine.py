"""Rule registry and validator.

Every rule has a stable id, a short display code, the metaclass it applies to (kind-of),
a severity, the normative source, and Korean/English titles.  OCL rules map 1:1 to the
``inv`` names of UDDL 1.1 Chapter 8 (see ``docs/rule-catalog.md``).
"""
from __future__ import annotations

import time
import traceback
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from ..metamodel import metamodel
from ..model import Element
from ..model.workspace import Workspace

SEVERITIES = ("error", "warning", "info")


@dataclass
class Finding:
    ko: str = ""
    en: str = ""
    related: list[str] = field(default_factory=list)
    fix: dict | None = None  # {"label": {...}, "commands": [...]}


@dataclass
class Rule:
    id: str
    code: str
    context: str
    severity: str
    category: str  # structure | ocl | guidance | governance | query
    source: str
    ko: str
    en: str
    fn: Callable[..., Any]
    setting: str | None = None  # optional toggle key in settings
    inv: str | None = None

    def to_dict(self) -> dict:
        return {"id": self.id, "code": self.code, "context": self.context, "severity": self.severity,
                "category": self.category, "source": self.source, "title": {"ko": self.ko, "en": self.en},
                "setting": self.setting, "inv": self.inv}


RULES: list[Rule] = []
_BY_ID: dict[str, Rule] = {}


def rule(id: str, code: str, context: str, severity: str, category: str, source: str, ko: str, en: str,
         setting: str | None = None, inv: str | None = None):
    def deco(fn):
        r = Rule(id, code, context, severity, category, source, ko, en, fn, setting, inv)
        assert id not in _BY_ID, id
        RULES.append(r)
        _BY_ID[id] = r
        return fn
    return deco


def get_rule(id: str) -> Rule | None:
    return _BY_ID.get(id)


DEFAULT_SETTINGS: dict[str, Any] = {
    "rule.singleObservable": True,  # Vol3 §5.6 optional constraint
    "rule.entityUniqueness": True,  # Vol3 §5.6 optional constraint
    "rule.identifierRequired": True,  # Vol3 Glossary "Association" (guidance)
    "rule.completeness": True,
    "scope": "all",  # cdm | cdm+ldm | all  (modeling scope for completeness hints)
}


@dataclass
class ValidationContext:
    ws: Workspace
    settings: dict
    notes: dict  # project notes (down-selection reasons etc.)
    cache: dict = field(default_factory=dict)

    def memo(self, key: str, fn: Callable[[], Any]) -> Any:
        if key not in self.cache:
            self.cache[key] = fn()
        return self.cache[key]


def _rules_for_type(type_key: str) -> list[Rule]:
    mm = metamodel()
    mc = mm.classes.get(type_key)
    if mc is None:
        return []
    return [r for r in RULES if r.context == "*" or mc.is_kind_of(r.context)]


_RULE_CACHE: dict[str, list[Rule]] = {}


def rules_for(type_key: str) -> list[Rule]:
    if type_key not in _RULE_CACHE:
        _RULE_CACHE[type_key] = _rules_for_type(type_key)
    return _RULE_CACHE[type_key]


def _problem(r: Rule, el: Element, f: Finding, n: int) -> dict:
    lvl = el.meta.level
    return {
        "id": f"{r.code}:{el.id}:{n}",
        "rule": r.id, "code": r.code, "severity": r.severity, "category": r.category, "source": r.source,
        "title": {"ko": r.ko, "en": r.en},
        "message": {"ko": f.ko or r.ko, "en": f.en or r.en},
        "element": el.id, "elementName": el.label(), "elementType": el.type, "level": lvl,
        "elementPath": el.path_label(), "related": f.related, "fix": f.fix,
    }


def check_element(ctx: ValidationContext, el: Element) -> list[dict]:
    out: list[dict] = []
    for r in rules_for(el.type):
        if r.setting and not ctx.settings.get(r.setting, DEFAULT_SETTINGS.get(r.setting, True)):
            continue
        try:
            res = r.fn(ctx, el)
        except Exception as exc:  # a broken rule must never crash validation
            out.append({
                "id": f"INTERNAL:{r.code}:{el.id}", "rule": r.id, "code": r.code, "severity": "warning",
                "category": "internal", "source": r.source, "title": {"ko": r.ko, "en": r.en},
                "message": {"ko": f"규칙 평가 중 내부 오류: {exc}", "en": f"Internal error evaluating rule: {exc}"},
                "element": el.id, "elementName": el.label(), "elementType": el.type, "level": el.meta.level,
                "elementPath": el.path_label(), "related": [], "fix": None,
                "trace": traceback.format_exc(limit=3)})
            continue
        if res is None or res is True:
            continue
        if res is False:
            out.append(_problem(r, el, Finding(), 0))
            continue
        if isinstance(res, Finding):
            res = [res]
        for i, f in enumerate(res):
            out.append(_problem(r, el, f, i))
    return out


def validate(ws: Workspace, settings: dict | None = None, notes: dict | None = None,
             include_sdm: bool = False, ids: Iterable[str] | None = None) -> dict:
    """Validate user elements (optionally SDM too). Returns problems and stats."""
    t0 = time.perf_counter()
    s = dict(DEFAULT_SETTINGS)
    s.update(settings or {})
    ctx = ValidationContext(ws, s, notes or {})
    problems: list[dict] = []
    if ids is not None:
        targets = [e for i in ids if (e := ws.get(i)) is not None]
    else:
        targets = list(ws.elements(include_sdm=include_sdm)) if include_sdm else list(ws.user.elements())
    for el in targets:
        problems.extend(check_element(ctx, el))
    counts = {s_: 0 for s_ in SEVERITIES}
    for p in problems:
        counts[p["severity"]] = counts.get(p["severity"], 0) + 1
    return {"problems": problems, "counts": counts, "checked": len(targets),
            "ms": round((time.perf_counter() - t0) * 1000, 1)}
