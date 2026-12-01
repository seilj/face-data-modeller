"""Guidance / governance rules from the FACE RIG Vol.3 (not UDDL OCL).

These are warnings or infos; the optional FACE conformance constraints (Single Observable,
Entity Uniqueness) can be switched off in the settings.
"""
from __future__ import annotations

from .engine import Finding, rule
from .helpers import all_chars, entity_identity, local_chars, lower, upper

V3 = "FACE RIG Vol.3"

CCB_TYPES = {
    "conceptual.Observable", "conceptual.BasisEntity", "conceptual.Domain", "logical.Unit",
    "logical.CoordinateSystem", "logical.CoordinateSystemAxis", "logical.MeasurementSystem",
    "logical.MeasurementSystemAxis", "logical.StandardMeasurementSystem", "logical.Landmark",
    "logical.ReferencePoint", "logical.MeasurementSystemConversion", "logical.Conversion",
    "logical.AffineConversion", "logical.Boolean", "logical.Character", "logical.String", "logical.Integer",
    "logical.Natural", "logical.Real", "logical.NonNegativeReal",
}


@rule("G.singleObservable", "G01", "conceptual.Entity", "warning", "guidance", f"{V3} §5.6 (Single Observable)",
      "한 Entity 정의 안에서 같은 Observable은 한 번만 사용해야 합니다", "An Observable is used only once per Entity",
      setting="rule.singleObservable")
def single_observable(ctx, el):
    ws = ctx.ws
    seen: dict[str, list[str]] = {}
    for c in all_chars(ws, el):
        if not c.type.endswith(".Composition"):
            continue
        t = ws.get(c.ref("type"))
        if t is not None and t.type == "conceptual.Observable":
            seen.setdefault(t.id, []).append(c.id)
    dups = [(ws.get(k), v) for k, v in seen.items() if len(v) > 1]
    return [Finding(f"Observable '{o.name}'이(가) {len(v)}번 사용되었습니다. 의미가 다르다면 별도 Entity로 분리하세요.",
                    f"Observable '{o.name}' is used {len(v)} times.", v) for o, v in dups]


@rule("G.entityUniqueness", "G02", "conceptual.Entity", "warning", "guidance",
      f"{V3} §3.2.2.2.1.3, §5.6; UDDL §8.3 getEntityIdentity",
      "Conceptual Entity는 Characteristic·specializes·basisEntity 조합이 다른 Entity와 달라야 합니다 (Entity Uniqueness)",
      "Conceptual Entities must be unique (characteristics, specialization, BasisEntity references)",
      setting="rule.entityUniqueness")
def entity_uniqueness(ctx, el):
    ws = ctx.ws

    def build():
        idx: dict = {}
        for e in ws.of_kind("conceptual.Entity"):
            try:
                idx.setdefault(entity_identity(ws, e), []).append(e)
            except RecursionError:
                pass
        return idx
    idx = ctx.memo("entityIdentity", build)
    same = [e for e in idx.get(entity_identity(ws, el), []) if e.id != el.id]
    if not same:
        return None
    return Finding("다음 Entity와 Characteristic·specializes·basisEntity 조합이 같습니다: " + ", ".join(e.name for e in same)
                   + ". Characteristic을 보강하거나 BasisEntity를 참조해 구분하세요 (Observable을 인위적으로 추가하지 마세요).",
                   "Entity is equivalent to: " + ", ".join(e.name for e in same), [e.id for e in same])


@rule("G.identifierRequired", "G03", "conceptual.Entity", "warning", "guidance", f"{V3} Glossary 'Association'",
      "Conceptual Entity/Association의 Composition에 Identifier Observable이 포함되어야 합니다(가이드)",
      "Conceptual Entity compositions should include the Identifier Observable", setting="rule.identifierRequired")
def identifier_required(ctx, el):
    ws = ctx.ws
    ident = ctx.memo("identObs", lambda: next((o.id for o in ws.of_kind("conceptual.Observable")
                                               if o.name == "Identifier"), None))
    if ident is None:
        return None
    if any(c.ref("type") == ident for c in all_chars(ws, el) if c.type.endswith(".Composition")):
        return None
    return Finding("Identifier Observable Characteristic이 없습니다 (예: rolename 'identifier').",
                   "No characteristic typed by the Identifier Observable.",
                   fix={"label": {"ko": "identifier Characteristic 추가", "en": "Add identifier characteristic"},
                        "commands": [{"op": "create", "type": "conceptual.Composition", "parent": el.id,
                                      "feature": "composition",
                                      "attrs": {"rolename": "identifier", "lowerBound": "1", "upperBound": "1"},
                                      "refs": {"type": [ident]}}]})


@rule("G.singleRealization", "G04", "logical.Entity", "warning", "guidance",
      f"{V3} §3.1.5.3.2 (Pitfall), §3.1.5.3.3.1 Single Realization",
      "같은 Conceptual Entity를 같은 Characteristic 조합으로 realize하는 Logical Entity가 여러 개입니다 (Realization ≠ Generalization)",
      "Several logical Entities realize the same conceptual Entity with identical compositions")
def single_realization(ctx, el):
    ws = ctx.ws
    rz = el.ref("realizes")
    if not rz:
        return None

    def sig(e):
        return sorted((c.ref("type") or "", lower(c), upper(c)) for c in local_chars(e))
    mine = sig(el)
    same = [o for o in ws.realized_by(rz) if o.id != el.id and o.type == el.type and sig(o) == mine]
    if same:
        return Finding("다음 Logical Entity와 Characteristic 조합이 같습니다: " + ", ".join(o.name for o in same)
                       + ". Measurement가 다를 때만 다중 realization을 쓰세요.",
                       "Identical realization of the same conceptual Entity.", [o.id for o in same])
    return None


@rule("G.ccbBasisElement", "G05", "datamodel.Element", "info", "governance", f"{V3} §5.6, §3.2.2.2.3.2 Pitfall",
      "SDM 확장 요청 대상(CCB 제출 필요)인 basis element입니다", "Basis element that requires FACE SDM CCB approval")
def ccb_basis(ctx, el):
    if el.type in CCB_TYPES and not el.readonly:
        return Finding(f"사용자 정의 {el.meta.name} '{el.name}'은(는) SDM basis element이므로 FACE SDM CCB 승인이 필요합니다. "
                       "가능하면 기존 SDM 요소를 사용하세요.",
                       f"User-defined {el.meta.name} requires FACE SDM CCB approval.")
    return None


@rule("G.deprecatedSdm", "G06", "*", "warning", "guidance", "FACE SDM 3.1.x (Deprecated_Logical_Elements)",
      "더 이상 사용하지 않는(DEPRECATED) SDM 요소를 참조합니다", "References a deprecated SDM element")
def deprecated_ref(ctx, el):
    out = []
    for fname, f in el.meta.features.items():
        if not f.is_reference or fname in ("specializes",):
            continue
        for t in el.refs(fname):
            tgt = ctx.ws.get(t)
            if tgt is not None and ctx.ws.is_sdm(tgt) and tgt.description.lstrip().upper().startswith("[DEPRECATED]"):
                out.append(Finding(f"'{tgt.name}'은(는) DEPRECATED입니다: {tgt.description[:160]}",
                                   f"'{tgt.name}' is deprecated.", [t]))
    return out


def _scope(ctx) -> str:
    return ctx.settings.get("scope", "all")


def _down(ctx, el_id: str) -> bool:
    return bool(ctx.notes.get("downselect", {}).get(el_id))


@rule("G.realizationCompleteness", "G07", "conceptual.Entity", "info", "guidance", f"{V3} §3.1.5.3.3.2 Down-Selection",
      "LDM/PDM realization이 아직 없습니다 (의도한 down-selection이면 표시하세요)",
      "Not yet realized at the lower level (mark as down-selected if intentional)", setting="rule.completeness")
def realization_completeness_c(ctx, el):
    if _scope(ctx) == "cdm" or ctx.ws.is_sdm(el) or _down(ctx, el.id):
        return None
    lents = [e for e in ctx.ws.realized_by(el.id) if e.is_kind("logical.Entity")]
    if not lents:
        return Finding("이 Conceptual Entity를 realize하는 Logical Entity가 없습니다.", "No logical Entity realizes this Entity.")
    realized = {c.ref("realizes") for le in lents for c in local_chars(le)}
    missing = [c for c in local_chars(el) if c.id not in realized and not _down(ctx, c.id)]
    if missing:
        return Finding("LDM에서 realize되지 않은 Characteristic: " + ", ".join(c.label() for c in missing)
                       + " (의도적 생략이면 down-selection으로 표시)",
                       "Characteristics not realized at logical level: " + ", ".join(c.label() for c in missing),
                       [c.id for c in missing])
    return None


@rule("G.realizationCompletenessL", "G08", "logical.Entity", "info", "guidance", f"{V3} §3.1.5.3.3.2 Down-Selection",
      "PDM realization이 아직 없습니다", "Not yet realized at platform level", setting="rule.completeness")
def realization_completeness_l(ctx, el):
    if _scope(ctx) != "all" or ctx.ws.is_sdm(el) or _down(ctx, el.id):
        return None
    pents = [e for e in ctx.ws.realized_by(el.id) if e.is_kind("platform.Entity")]
    if not pents:
        return Finding("이 Logical Entity를 realize하는 Platform Entity가 없습니다.", "No platform Entity realizes this Entity.")
    realized = {c.ref("realizes") for pe in pents for c in local_chars(pe)}
    missing = [c for c in local_chars(el) if c.id not in realized and not _down(ctx, c.id)]
    if missing:
        return Finding("PDM에서 realize되지 않은 Characteristic: " + ", ".join(c.label() for c in missing),
                       "Characteristics not realized at platform level.", [c.id for c in missing])
    return None


@rule("G.unboundedRealization", "G09", "*", "warning", "guidance",
      "UDDL 1.1 §8.4/§8.5 multiplicityConsistentWithRealization (comment intent)",
      "무제한(upperBound=-1) multiplicity가 상한이 있는 specialize 대상 Characteristic을 realize합니다",
      "An unbounded upperBound realizes a bounded upperBound")
def unbounded_realization(ctx, el):
    if not (el.type.endswith(".Composition") or el.type.endswith(".Participant")) or el.level == "conceptual":
        return None
    rz = ctx.ws.get(el.ref("realizes"))
    if rz is None:
        return None
    if upper(el) == -1 and upper(rz) != -1:
        return Finding(f"upperBound '*'가 realize 대상의 상한 {upper(rz)}보다 느슨합니다. OCL 식은 -1 <= {upper(rz)}로 통과하지만 "
                       "주석의 의도(at least as restrictive)에 어긋납니다.",
                       f"Unbounded upper realizes bounded upper {upper(rz)}; the OCL expression passes but the stated "
                       "intent ('at least as restrictive') is violated.", [rz.id],
                       fix={"label": {"ko": f"upperBound={upper(rz)}", "en": f"upperBound={upper(rz)}"},
                            "commands": [{"op": "update", "id": el.id, "attrs": {"upperBound": str(upper(rz))}}]})
    return None
