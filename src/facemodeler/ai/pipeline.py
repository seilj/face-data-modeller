"""AI proposal pipeline.

Principle: the LLM only *proposes*.  Its JSON is (1) deterministically repaired and resolved against the
SDM / existing model, (2) converted to the same Command list the UI uses, (3) validated in a sandbox
copy of the model with the full rule engine, (4) re-prompted with the violations (bounded retries),
and (5) shown to the user item by item.  Only accepted items are applied – through the normal,
undoable command path.
"""
from __future__ import annotations

import json
import re
import threading
import time
from importlib import resources
from pathlib import Path
from typing import Any, Callable

from ..model import Model, clone_element
from ..model.workspace import Workspace
from ..rules import validate
from ..rules.helpers import all_chars, is_valid_identifier
from ..sdm.library import BM25, tokens
from ..store.commands import CommandError, apply_commands
from .ollama import OllamaClient, OllamaError

Emit = Callable[[dict], None]
_IGNORED_FEEDBACK = {"G05", "G07", "G08"}


def _prompt(name: str) -> str:
    return resources.files("facemodeler.ai").joinpath("prompts", name).read_text(encoding="utf-8")


def schema_cdm() -> dict:
    return json.loads(_prompt("schema_cdm.json"))


def parse_json(text: str) -> dict:
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if m:
        t = m.group(1)
    start = t.find("{")
    end = t.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in response")
    return json.loads(t[start:end + 1])


def to_ident(s: str, upper_first: bool) -> str:
    s = re.sub(r"[^_a-zA-Z0-9]+", "_", s or "").strip("_")
    if not s:
        return ""
    if not s[0].isalpha():
        s = ("E" if upper_first else "v") + s
    if "_" in s and upper_first is not None:
        parts = [p for p in s.split("_") if p]
        s = parts[0] + "".join(p[:1].upper() + p[1:] for p in parts[1:])
    if upper_first:
        s = s[:1].upper() + s[1:]
    else:
        s = s[:1].lower() + s[1:]
    return s


def _mult(lo: Any, up: Any) -> tuple[int, int]:
    try:
        lo = int(lo)
    except (TypeError, ValueError):
        lo = 1
    try:
        up = int(up)
    except (TypeError, ValueError):
        up = 1
    lo = max(lo, 0)
    if up != -1 and up < 1:
        up = 1
    if up != -1 and lo > up:
        up = lo
    return lo, up


# -----------------------------------------------------------------------------------------------
# Context
# -----------------------------------------------------------------------------------------------

def focus_context(ws: Workspace, focus) -> str:
    """Prompt section for drafting the Characteristics of one existing conceptual Entity."""
    have = [f"{c.attrs.get('rolename', '')}:{ws.get(c.ref('type')).label() if ws.get(c.ref('type')) else '?'}"
            for c in all_chars(ws, focus)]
    return (f"\nTARGET ENTITY: the user is modeling the existing Entity '{focus.name}'.\n"
            f"Its description: {focus.description or '(none)'}\n"
            f"Characteristics it already has: {', '.join(have) or '(none)'}\n"
            f"Put '{focus.name}' (exact name) first in \"entities\" and give it the characteristics the description "
            "implies; do not repeat the ones it already has. Add another Entity only when one of its characteristics "
            "must be typed by that Entity. Prefer listed Observables; propose a new Observable only when none fits.")


def build_context(ws: Workspace, description: str, max_entities: int = 40) -> str:
    obs = sorted(ws.of_kind("conceptual.Observable"), key=lambda o: o.name.lower())
    lines = ["Available Observables (use exact names):"]
    for o in obs:
        d = re.sub(r"\s+", " ", o.description)[:110]
        lines.append(f"- {o.name}: {d}")
    be = ws.of_kind("conceptual.BasisEntity")
    if be:
        lines.append("\nAvailable BasisEntities: " + ", ".join(f"{b.name} ({b.description[:60]})" for b in be))
    ents = [e for e in ws.of_kind("conceptual.Entity", include_sdm=True) if not ws.is_sdm(e)]
    if len(ents) > max_entities:
        idx = BM25([(e.id, tokens(e.name) * 3 + tokens(e.description)) for e in ents])
        ranked = [i for i, _ in idx.search(tokens(description), max_entities)]
        ents = [ws.get(i) for i in ranked] or ents[:max_entities]
    if ents:
        lines.append("\nExisting model Entities (reuse by name when appropriate):")
        for e in ents:
            chars = ", ".join(f"{c.attrs.get('rolename', '')}:{(ws.get(c.ref('type')).label() if ws.get(c.ref('type')) else '?')}"
                              for c in all_chars(ws, e) if c.type.endswith("Composition"))
            lines.append(f"- {e.name} ({'Association' if e.type.endswith('Association') else 'Entity'}): {chars}")
    return "\n".join(lines)


# -----------------------------------------------------------------------------------------------
# Conversion proposal -> commands
# -----------------------------------------------------------------------------------------------

def convert(ws: Workspace, proposal: dict, package_id: str, settings: dict | None = None,
            focus: str | None = None) -> dict:
    """Turn an LLM proposal into commands. With ``focus`` (an existing conceptual Entity id) the proposal's
    entry for that Entity adds Characteristics to it instead of being skipped as "already exists"."""
    settings = settings or {}
    auto_ident = settings.get("autoIdentifier", True)
    lang = settings.get("ai.descriptionLanguage", "en")
    cmds: list[dict] = []
    items: list[dict] = []
    issues: list[dict] = []
    tmp2item: dict[str, tuple[str, int | None]] = {}

    obs_by = {o.name.lower(): o for o in ws.of_kind("conceptual.Observable")}
    basis_by = {b.name.lower(): b for b in ws.of_kind("conceptual.BasisEntity")}
    user_ents = {e.name.lower(): e for e in ws.of_kind("conceptual.Entity") if not ws.is_sdm(e)}
    taken = {e.name.lower() for e in ws.of_kind("conceptual.Element")}
    ident = obs_by.get("identifier")
    focus_el = ws.get(focus) if focus else None
    if focus_el is not None and not focus_el.is_kind("conceptual.Entity"):
        focus_el = None
    focus_renamed = None
    if focus_el is not None:
        ents = proposal.get("entities") or []
        if ents and not any(to_ident(e.get("name", ""), True).lower() == focus_el.name.lower() for e in ents):
            focus_renamed = ents[0].get("name", "")
            ents[0]["name"] = focus_el.name  # the model renamed the target: treat its first Entity as the target

    def desc(d: dict) -> str:
        en, ko = (d.get("description") or "").strip(), (d.get("description_ko") or "").strip()
        if lang == "ko":
            return ko or en
        if lang == "both" and ko:
            return f"{en}\n(KO) {ko}" if en else ko
        return en or ko

    # 1) new observables
    new_obs: dict[str, str] = {}
    for j, o in enumerate(proposal.get("newObservables") or []):
        item = {"key": f"o{j}", "kind": "newObservable", "originalName": o.get("name", ""),
                "description": o.get("description", ""), "reason": o.get("reason", ""),
                "accepted": o.get("accepted", True), "repairs": [], "problems": []}
        name = to_ident(o.get("name", ""), True)
        item["name"] = name
        if not name:
            item["repairs"].append({"ko": "name이 비어 있어 제외", "en": "empty name – skipped"})
            item["accepted"] = False
        elif name.lower() in obs_by:
            item["repairs"].append({"ko": f"기존 Observable '{obs_by[name.lower()].name}'를 사용",
                                    "en": "existing Observable reused"})
            item["accepted"] = False
            item["existing"] = obs_by[name.lower()].id
        elif name.lower() in taken:
            item["repairs"].append({"ko": "다른 Conceptual Element와 name이 겹쳐 제외", "en": "name clash – skipped"})
            item["accepted"] = False
        if item["accepted"]:
            t = f"$o{j}"
            cmds.append({"op": "create", "type": "conceptual.Observable", "parent": package_id, "feature": "element",
                         "id": t, "attrs": {"name": name, "description": o.get("description", "") or name}})
            new_obs[name.lower()] = t
            tmp2item[t] = (item["key"], None)
            taken.add(name.lower())
        items.append(item)

    # 2) entity / association shells
    shells: dict[str, str] = {}  # proposal name lower -> temp id or existing id
    plans = [("entity", i, e) for i, e in enumerate(proposal.get("entities") or [])] + \
            [("association", i, a) for i, a in enumerate(proposal.get("associations") or [])]
    for kind, i, d in plans:
        key = f"{'e' if kind == 'entity' else 'a'}{i}"
        item = {"key": key, "kind": kind, "originalName": d.get("name", ""), "description": d.get("description", ""),
                "description_ko": d.get("description_ko", ""), "accepted": d.get("accepted", True),
                "repairs": [], "problems": [], "characteristics": [], "participants": [], "similar": []}
        name = to_ident(d.get("name", ""), True)
        if name != d.get("name"):
            item["repairs"].append({"ko": f"name을 identifier '{name}'(으)로 정리", "en": f"name sanitized to {name!r}"})
        if not name:
            item["accepted"] = False
            item["repairs"].append({"ko": "name이 없어 제외", "en": "no name – skipped"})
        item["name"] = name
        items.append(item)
        if not item["accepted"]:
            continue
        low = name.lower()
        if focus_el is not None and low == focus_el.name.lower() and low not in shells:
            item["exists"] = focus_el.id
            item["extend"] = True
            if focus_renamed is not None and focus_renamed != focus_el.name:
                item["repairs"].append({"ko": f"제안의 첫 Entity '{focus_renamed}'를 대상 Entity '{focus_el.name}'로 간주",
                                        "en": f"first proposed Entity {focus_renamed!r} taken as the target"})
            item["repairs"].append({"ko": f"기존 Entity '{focus_el.name}'에 Characteristic 추가",
                                    "en": "Characteristics are added to the existing Entity"})
            shells[low] = focus_el.id
            continue
        if low in user_ents and low not in shells:
            item["exists"] = user_ents[low].id
            item["repairs"].append({"ko": f"기존 Entity '{user_ents[low].name}'와 같은 name → 새로 만들지 않고 재사용",
                                    "en": "same name as an existing Entity – reused"})
            shells[low] = user_ents[low].id
            continue
        if low in taken or low in shells:
            base, n = name + ("Entity" if low in taken else ""), 2
            new = base
            while new.lower() in taken or new.lower() in shells:
                new = f"{base}{n}"
                n += 1
            item["repairs"].append({"ko": f"name 충돌로 '{new}'(으)로 변경", "en": f"renamed to {new!r} (name clash)"})
            item["name"] = name = new
        t = f"${'e' if kind == 'entity' else 'a'}{i}"
        shells[d.get("name", "").lower()] = t
        shells[name.lower()] = t
        taken.add(name.lower())
        refs = {}
        bes = []
        for b in d.get("basisEntities") or []:
            be = basis_by.get(str(b).lower())
            if be is None:
                item["repairs"].append({"ko": f"BasisEntity '{b}' 없음 → 제외", "en": f"unknown BasisEntity {b!r} dropped"})
            else:
                bes.append(be.id)
        if bes:
            refs["basisEntity"] = bes
        cmds.append({"op": "create", "type": "conceptual.Entity" if kind == "entity" else "conceptual.Association",
                     "parent": package_id, "feature": "element", "id": t,
                     "attrs": {"name": name, "description": desc(d)}, "refs": refs})
        tmp2item[t] = (key, None)
        item["tmp"] = t

    # 3) characteristics / participants
    def resolve_entity(nm: str):
        if not nm:
            return None
        return shells.get(nm.lower()) or (user_ents[nm.lower()].id if nm.lower() in user_ents else None)

    for (kind, i, d), item in zip(plans, [it for it in items if it["kind"] in ("entity", "association")]):
        extend = bool(item.get("extend"))
        if not item["accepted"] or (item.get("exists") and not extend) or ("tmp" not in item and not extend):
            continue
        owner = item["exists"] if extend else item["tmp"]
        tprefix = f"$f{i}_" if extend else owner
        used_roles: set[str] = set()
        has_ident = False
        have_types: set[str] = set()
        existing_roles: set[str] = set()
        if extend:
            for c in all_chars(ws, focus_el):
                existing_roles.add(c.attrs.get("rolename", "").lower())
                have_types.add(c.ref("type") or "")
            used_roles |= existing_roles
            has_ident = ident is not None and ident.id in have_types
        for ci, ch in enumerate(d.get("characteristics") or []):
            rn = to_ident(ch.get("rolename", ""), False) or f"attr{ci + 1}"
            dup_existing = extend and rn.lower() in existing_roles
            base, n = rn, 2
            while rn.lower() in used_roles and not dup_existing:
                rn = f"{base}{n}"
                n += 1
            lo, up = _mult(ch.get("lower", 1), ch.get("upper", 1))
            cinfo = {"index": ci, "rolename": rn, "lower": lo, "upper": up, "accepted": ch.get("accepted", True),
                     "description": ch.get("description", ""), "problems": []}
            target = None
            if ch.get("observable"):
                o = obs_by.get(str(ch["observable"]).lower())
                if o is not None:
                    target = o.id
                    cinfo["target"] = {"kind": "observable", "name": o.name, "id": o.id, "sdm": ws.is_sdm(o)}
                    if ident is not None and o.id == ident.id:
                        has_ident = True
                elif str(ch["observable"]).lower() in new_obs:
                    target = new_obs[str(ch["observable"]).lower()]
                    cinfo["target"] = {"kind": "newObservable", "name": ch["observable"]}
                else:
                    cinfo["problems"].append({"ko": f"Observable '{ch['observable']}'이(가) 목록에 없습니다.",
                                              "en": f"Unknown Observable {ch['observable']!r} (not in the list)."})
            elif ch.get("entity"):
                target = resolve_entity(str(ch["entity"]))
                if target:
                    cinfo["target"] = {"kind": "entity", "name": ch["entity"]}
                else:
                    cinfo["problems"].append({"ko": f"Entity '{ch['entity']}'을(를) 찾을 수 없습니다.",
                                              "en": f"Unknown Entity {ch['entity']!r}."})
            else:
                cinfo["problems"].append({"ko": "type(Observable/Entity)이 지정되지 않았습니다.",
                                          "en": "Characteristic has neither observable nor entity."})
            if dup_existing and cinfo["accepted"]:
                cinfo["accepted"] = False
                cinfo["skip"] = {"ko": "이미 있는 rolename이라 제외", "en": "rolename already present – skipped"}
            elif extend and cinfo["accepted"] and target is not None and target in have_types:
                cinfo["accepted"] = False
                cinfo["skip"] = {"ko": "같은 type의 Characteristic이 이미 있어 제외", "en": "same type already present – skipped"}
            item["characteristics"].append(cinfo)
            if not cinfo["accepted"] or target is None:
                continue
            used_roles.add(rn.lower())
            have_types.add(target)
            t = f"{tprefix}c{ci}"
            attrs = {"rolename": rn, "lowerBound": str(lo), "upperBound": str(up)}
            if ch.get("description"):
                attrs["description"] = ch["description"]
            cmds.append({"op": "create", "type": "conceptual.Composition", "parent": owner, "feature": "composition",
                         "id": t, "attrs": attrs, "refs": {"type": [target]}})
            tmp2item[t] = (item["key"], ci)
        if auto_ident and ident is not None and not has_ident and "identifier" not in used_roles:
            t = f"{tprefix}cid"
            cmds.append({"op": "create", "type": "conceptual.Composition", "parent": owner, "feature": "composition",
                         "id": t, "attrs": {"rolename": "identifier", "lowerBound": "1", "upperBound": "1"},
                         "refs": {"type": [ident.id]}})
            item["characteristics"].insert(0, {"index": -1, "rolename": "identifier", "lower": 1, "upper": 1,
                                               "accepted": True, "auto": True, "problems": [],
                                               "target": {"kind": "observable", "name": "Identifier", "id": ident.id,
                                                          "sdm": True}})
            item["repairs"].append({"ko": "identifier Characteristic 자동 추가 (Vol3 가이드)", "en": "identifier added"})
            tmp2item[t] = (item["key"], -1)
        if kind == "association":
            for pi, p in enumerate(d.get("participants") or []):
                rn = to_ident(p.get("rolename", ""), False) or to_ident(p.get("entity", ""), False) or f"p{pi + 1}"
                base, n = rn, 2
                while rn.lower() in used_roles:
                    rn = f"{base}{n}"
                    n += 1
                lo, up = _mult(p.get("lower", 1), p.get("upper", 1))
                slo, sup = _mult(p.get("sourceLower", 0), p.get("sourceUpper", -1))
                tgt = resolve_entity(str(p.get("entity", "")))
                pinfo = {"index": pi, "rolename": rn, "entity": p.get("entity"), "lower": lo, "upper": up,
                         "sourceLower": slo, "sourceUpper": sup, "accepted": p.get("accepted", True), "problems": []}
                if tgt is None:
                    pinfo["problems"].append({"ko": f"Participant type Entity '{p.get('entity')}'을(를) 찾을 수 없습니다.",
                                              "en": f"Unknown participant entity {p.get('entity')!r}."})
                item["participants"].append(pinfo)
                if tgt is None or not pinfo["accepted"]:
                    continue
                used_roles.add(rn.lower())
                t = f"{tprefix}p{pi}"
                cmds.append({"op": "create", "type": "conceptual.Participant", "parent": owner,
                             "feature": "participant", "id": t,
                             "attrs": {"rolename": rn, "lowerBound": str(lo), "upperBound": str(up),
                                       "sourceLowerBound": str(slo), "sourceUpperBound": str(sup)},
                             "refs": {"type": [tgt]}})
                tmp2item[t] = (item["key"], 1000 + pi)
        sp = d.get("specializes")
        if sp and not extend:
            st = resolve_entity(str(sp))
            if st and st != owner:
                cmds.append({"op": "update", "id": owner, "refs": {"specializes": [st]}})
            else:
                item["repairs"].append({"ko": f"specializes '{sp}' 대상 없음 → 제외", "en": "unknown specializes dropped"})

    # similar existing entities (duplicate warning)
    for item in items:
        if item["kind"] not in ("entity", "association") or item.get("exists"):
            continue
        nt = set(tokens(item.get("name", "")))
        for e in user_ents.values():
            et = set(tokens(e.name))
            if nt and et and len(nt & et) / len(nt | et) >= 0.5:
                item["similar"].append({"id": e.id, "name": e.name})
    existing2item = {it["exists"]: it["key"] for it in items if it.get("extend")}
    return {"commands": cmds, "items": items, "issues": issues, "tmp2item": tmp2item, "existing2item": existing2item}


def sandbox_validate(ws: Workspace, conv: dict, settings: dict, notes: dict) -> dict:
    """Apply the commands to a copy of the user model and validate the created elements."""
    root = clone_element(ws.user.root)
    sws = Workspace(Model(root, ws.user.nsmap), ws.sdm)
    try:
        res = apply_commands(sws, conv["commands"])
    except CommandError as e:
        return {"ok": False, "commandError": e.to_dict(), "problems": []}
    real2tmp = {v: k for k, v in res.mapping.items()}
    val = validate(sws, settings, notes)
    out = []
    for p in val["problems"]:
        el = sws.get(p["element"])
        tmp = None
        cur = el
        while cur is not None and tmp is None:
            tmp = real2tmp.get(cur.id)
            cur = cur.parent
        if tmp is None:
            key = conv.get("existing2item", {}).get(p["element"])
            if key is None:
                continue
            out.append({**p, "itemKey": key, "charIndex": None})
            continue
        key, ci = conv["tmp2item"].get(tmp, (None, None))
        out.append({**p, "itemKey": key, "charIndex": ci})
    return {"ok": True, "problems": out}


def attach_problems(conv: dict, problems: list[dict]) -> None:
    by_key = {it["key"]: it for it in conv["items"]}
    for p in problems:
        it = by_key.get(p.get("itemKey"))
        if it is None:
            continue
        ci = p.get("charIndex")
        target = None
        if ci is not None and ci >= 1000:
            target = next((x for x in it.get("participants", []) if x["index"] == ci - 1000), None)
        elif ci is not None:
            target = next((x for x in it.get("characteristics", []) if x["index"] == ci), None)
        entry = {"code": p["code"], "severity": p["severity"], "ko": p["message"]["ko"], "en": p["message"]["en"],
                 "source": p["source"]}
        (target or it)["problems"].append(entry)


def feedback_lines(conv: dict, problems: list[dict]) -> list[str]:
    lines = []
    for it in conv["items"]:
        orig = it.get("originalName") or ""
        if orig and not is_valid_identifier(orig):
            lines.append(f"- name {orig!r} is not a valid identifier: use an ASCII UpperCamelCase name "
                         "([a-zA-Z][_a-zA-Z0-9]*) and put the Korean text in description_ko.")
        if it.get("accepted") is False and not it.get("existing"):
            lines.append(f"- {it['kind']} {orig!r} was dropped: " + "; ".join(r["en"] for r in it.get("repairs", [])))
        for c in it.get("characteristics", []) + it.get("participants", []):
            for pr in c["problems"]:
                lines.append(f"- {it.get('name')}.{c.get('rolename')}: {pr['en']}")
    for p in problems:
        if p["severity"] in ("error", "warning") and p["code"] not in _IGNORED_FEEDBACK:
            lines.append(f"- {p['elementPath']}: [{p['code']}] {p['message']['en']}")
    return lines


# -----------------------------------------------------------------------------------------------
# Service
# -----------------------------------------------------------------------------------------------

class AIService:
    def __init__(self, settings, home: Path, client_factory: Callable[[], Any] | None = None):
        self.settings = settings
        self.home = home
        self._factory = client_factory

    @property
    def cfg(self) -> dict:
        return self.settings.get("ollama", {})

    def client(self):
        if self._factory is not None:
            return self._factory()
        return OllamaClient(self.cfg.get("url", "http://localhost:11434"), float(self.cfg.get("timeout", 180)))

    def options(self) -> dict:
        return {"temperature": float(self.cfg.get("temperature", 0.2)), "num_ctx": int(self.cfg.get("num_ctx", 8192))}

    def model_name(self, override: str | None = None) -> str:
        m = override or self.cfg.get("model") or ""
        if m:
            return m
        try:
            tags = self.client().tags()
        except OllamaError:
            return ""
        return tags[0]["name"] if tags else ""

    def status(self) -> dict:
        try:
            tags = self.client().tags()
            return {"reachable": True, "url": self.cfg.get("url"), "models": [t.get("name") for t in tags],
                    "model": self.cfg.get("model") or (tags[0]["name"] if tags else "")}
        except OllamaError as e:
            return {"reachable": False, "url": self.cfg.get("url"), "models": [], "model": self.cfg.get("model"),
                    "error": {"ko": e.ko, "en": e.en}}

    def log(self, kind: str, payload: dict) -> None:
        if not self.cfg.get("log", True):
            return
        d = self.home / "ai_logs"
        d.mkdir(exist_ok=True)
        with (d / time.strftime("%Y%m%d.jsonl")).open("a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.strftime("%H:%M:%S"), "kind": kind, **payload}, ensure_ascii=False) + "\n")

    def _chat_json(self, model: str, messages: list[dict], schema: dict | None, emit: Emit | None,
                   cancel: threading.Event | None) -> str:
        cl = self.client()
        try:
            return cl.chat(model, messages, schema or "json", self.options(),
                           on_token=(lambda t: emit({"type": "token", "text": t})) if emit else None, cancel=cancel)
        except OllamaError as e:
            if schema is not None and ("format" in e.en.lower() or "schema" in e.en.lower()):
                return cl.chat(model, messages, "json", self.options(),
                               on_token=(lambda t: emit({"type": "token", "text": t})) if emit else None, cancel=cancel)
            raise

    def propose(self, ws: Workspace, package_id: str, description: str, rule_settings: dict, notes: dict,
                model: str | None = None, emit: Emit | None = None, cancel: threading.Event | None = None,
                focus: str | None = None) -> dict:
        emit = emit or (lambda e: None)
        model = self.model_name(model)
        if not model:
            raise OllamaError("사용할 Ollama 모델이 없습니다. 설정에서 모델을 선택하거나 `ollama pull`로 모델을 받으세요.",
                              "No Ollama model available.")
        emit({"type": "stage", "stage": "context", "ko": "SDM·기존 모델에서 근거 수집", "en": "Collecting context"})
        context = build_context(ws, description)
        focus_el = ws.get(focus) if focus else None
        if focus_el is not None:
            context += "\n" + focus_context(ws, focus_el)
        messages = [{"role": "system", "content": _prompt("system_cdm.md")},
                    {"role": "user", "content": f"{context}\n\nDomain description:\n{description}\n\n"
                                                "Return the conceptual model draft as JSON."}]
        schema = schema_cdm()
        attempts = []
        conv = None
        problems: list[dict] = []
        max_retries = int(self.cfg.get("max_retries", 2))
        settings = {**rule_settings, "autoIdentifier": self.settings.get("autoIdentifier", True),
                    "ai.descriptionLanguage": self.settings.get("ai.descriptionLanguage", "en")}
        for attempt in range(max_retries + 1):
            emit({"type": "stage", "stage": "generate", "attempt": attempt + 1,
                  "ko": f"초안 생성 ({attempt + 1}회차)", "en": f"Generating (attempt {attempt + 1})"})
            text = self._chat_json(model, messages, schema, emit, cancel)
            if cancel is not None and cancel.is_set():
                raise OllamaError("사용자가 취소했습니다.", "Cancelled.")
            try:
                proposal = parse_json(text)
            except (ValueError, json.JSONDecodeError) as e:
                attempts.append({"attempt": attempt + 1, "error": f"invalid JSON: {e}"})
                messages += [{"role": "assistant", "content": text},
                             {"role": "user", "content": "That was not valid JSON for the schema. Return only the JSON."}]
                continue
            emit({"type": "stage", "stage": "validate", "ko": "규칙 엔진으로 검증", "en": "Validating"})
            conv = convert(ws, proposal, package_id, settings, focus)
            sb = sandbox_validate(ws, conv, settings, notes)
            problems = sb["problems"]
            fb = feedback_lines(conv, problems)
            if not sb["ok"]:
                fb.append(f"- command error: {sb['commandError']['en']}")
            attempts.append({"attempt": attempt + 1, "feedback": fb})
            self.log("propose", {"model": model, "attempt": attempt + 1, "response": text[:20000], "feedback": fb})
            if not fb:
                break
            if attempt < max_retries:
                emit({"type": "stage", "stage": "retry", "ko": f"위반 {len(fb)}건 → 수정 요청", "en": f"{len(fb)} issues → retry"})
                messages += [{"role": "assistant", "content": text},
                             {"role": "user", "content": "The draft violates these rules:\n" + "\n".join(fb[:40]) +
                                                         "\nReturn the full corrected JSON."}]
        if conv is None:
            raise OllamaError("모델 응답을 JSON으로 해석하지 못했습니다.", "Could not obtain valid JSON from the model.")
        attach_problems(conv, problems)
        errors = sum(1 for p in problems if p["severity"] == "error")
        return {"model": model, "proposal": proposal, "items": conv["items"], "attempts": attempts, "focus": focus,
                "errors": errors, "warnings": sum(1 for p in problems if p["severity"] == "warning"),
                "commandCount": len(conv["commands"])}

    def describe(self, ws: Workspace, el, model: str | None = None) -> dict:
        model = self.model_name(model)
        if not model:
            raise OllamaError("사용할 Ollama 모델이 없습니다.", "No model.")
        ctx = [f"Element type: {el.meta.name} ({el.type})", f"Name: {el.name}",
               f"Current description: {el.description or '(none)'}"]
        if el.type.endswith(("Entity", "Association")):
            ctx.append("Characteristics: " + ", ".join(
                f"{c.attrs.get('rolename', '')}:{ws.get(c.ref('type')).label() if ws.get(c.ref('type')) else '?'}"
                for c in all_chars(ws, el)))
        if el.ref("realizes"):
            r = ws.get(el.ref("realizes"))
            if r is not None:
                ctx.append(f"Realizes: {r.label()} – {r.description[:200]}")
        text = self._chat_json(model, [{"role": "system", "content": _prompt("describe.md")},
                                       {"role": "user", "content": "\n".join(ctx)}], None, None, None)
        self.log("describe", {"element": el.id, "response": text[:4000]})
        try:
            return parse_json(text)
        except (ValueError, json.JSONDecodeError):
            return {"description": text.strip()[:600], "description_ko": ""}
