"""Metamodel-conformance rules (UDDL 1.1 Ch.4 requirement #1: conform to the EMOF of Ch.7)."""
from __future__ import annotations

from ..metamodel import metamodel
from ..model import Raw
from .engine import Finding, rule

SRC = "UDDL 1.1 Ch.4 #1, Ch.7 (EMOF)"


def _feature_label(f) -> str:
    return f"{f.owner.split('.')[-1]}.{f.name}"


@rule("MM.unresolvedReference", "MM01", "*", "error", "structure", SRC,
      "참조 대상이 존재하지 않습니다", "Referenced element does not exist")
def unresolved_reference(ctx, el):
    out = []
    for fname, f in el.meta.features.items():
        if not f.is_reference:
            continue
        for t in el.refs(fname):
            if ctx.ws.get(t) is None:
                out.append(Finding(f"'{fname}' 참조 '{t}'를 찾을 수 없습니다 (삭제되었거나 SDM에 없음).",
                                   f"'{fname}' refers to missing id '{t}'."))
    return out


@rule("MM.referenceType", "MM02", "*", "error", "structure", SRC,
      "참조 대상의 type이 메타모델과 맞지 않습니다", "Reference target type does not conform to the metamodel")
def reference_type(ctx, el):
    mm = metamodel()
    out = []
    for fname, f in el.meta.features.items():
        if not f.is_reference:
            continue
        for t in el.refs(fname):
            tgt = ctx.ws.get(t)
            if tgt is not None and not mm.is_kind_of(tgt.type, f.type):
                out.append(Finding(
                    f"'{fname}'는 {f.type} type이어야 하는데 {tgt.type} '{tgt.label()}'를 참조합니다.",
                    f"'{fname}' must be a {f.type} but refers to {tgt.type} '{tgt.label()}'.", [t]))
    return out


@rule("MM.requiredFeature", "MM03", "*", "error", "structure", SRC,
      "필수 attribute/reference/containment가 비어 있습니다 (multiplicity 하한 위반)", "Required feature is missing")
def required_feature(ctx, el):
    out = []
    for fname, f in el.meta.features.items():
        if f.lower < 1:
            continue
        if f.is_primitive:
            v = el.attrs.get(fname)
            # Integer/Float/Boolean have implicit XMI defaults (0 / 0.0 / false) when omitted.
            if (v is None or v == []) and f.default is None and (f.type == "String" or f.many):
                out.append(Finding(f"필수 속성 '{fname}' 값이 없습니다.", f"Required attribute '{fname}' is missing."))
        elif f.is_reference:
            n = len(el.refs(fname))
            if n < f.lower:
                out.append(Finding(f"필수 참조 '{fname}'가 {f.lower}개 이상 필요합니다 (현재 {n}).",
                                   f"Reference '{fname}' needs at least {f.lower} value(s) (has {n})."))
        else:
            n = len(el.children(fname))
            if n < f.lower:
                out.append(Finding(f"'{fname}' 하위 요소가 {f.lower}개 이상 필요합니다 (현재 {n}).",
                                   f"'{fname}' needs at least {f.lower} contained element(s) (has {n})."))
    return out


@rule("MM.upperMultiplicity", "MM04", "*", "error", "structure", SRC,
      "multiplicity 상한을 초과했습니다", "Upper multiplicity exceeded")
def upper_multiplicity(ctx, el):
    out = []
    for fname, f in el.meta.features.items():
        if f.upper == -1 or f.is_primitive:
            continue
        n = len(el.refs(fname)) if f.is_reference else len(el.children(fname))
        if n > f.upper:
            out.append(Finding(f"'{fname}'는 최대 {f.upper}개까지 가능합니다 (현재 {n}).",
                               f"'{fname}' allows at most {f.upper} value(s) (has {n})."))
    return out


@rule("MM.primitiveValue", "MM05", "*", "error", "structure", SRC,
      "attribute 값의 형식이 잘못되었습니다", "Invalid primitive value")
def primitive_value(ctx, el):
    out = []
    for fname, f in el.meta.features.items():
        if not f.is_primitive or fname not in el.attrs:
            continue
        vals = el.attrs[fname]
        vals = vals if isinstance(vals, list) else [vals]
        for v in vals:
            sv = str(v).strip()
            ok = True
            if f.type == "Integer":
                try:
                    int(sv)
                except ValueError:
                    ok = False
            elif f.type == "Float":
                try:
                    float(sv)
                except ValueError:
                    ok = False
            elif f.type == "Boolean":
                ok = sv in ("true", "false")
            if not ok:
                out.append(Finding(f"'{fname}' 값 '{v}'는 {f.type} 형식이 아닙니다.",
                                   f"'{fname}' value '{v}' is not a valid {f.type}."))
    return out


@rule("MM.unsupportedContent", "MM06", "*", "warning", "structure", SRC,
      "해석하지 못한 하위 XML이 그대로 보존되어 있습니다", "Uninterpreted XML content is preserved as-is")
def unsupported_content(ctx, el):
    if el.type == "face.ArchitectureModel":
        return None  # UoP/Integration/Traceability models are FACE-level, out of scope
    out = []
    for r in el.raws():
        xt = r.et.get("{http://www.omg.org/XMI}type")
        hint = ""
        if xt and ":IDL" in xt:
            hint = " FACE 3.0의 IDL* type은 3.1에서 제거되었습니다 (Vol3 §5.4)."
        out.append(Finding(f"'{r.et.tag}' ({xt or '-'})는 UDDL 1.1 메타모델로 해석되지 않습니다.{hint}",
                           f"'{r.et.tag}' ({xt or '-'}) is not a UDDL 1.1 metamodel element."))
    return out


@rule("MM.duplicateId", "MM07", "*", "error", "structure", "UDDL 1.1 Ch.4 #2",
      "xmi:id가 중복됩니다", "Duplicate xmi:id")
def duplicate_id(ctx, el):
    ws = ctx.ws
    dups = ctx.memo("dupids", lambda: set(ws.user.duplicate_ids) | (
        {i for i in ws.user.index if ws.sdm is not None and i in ws.sdm.index}))
    if el.id in dups and not el.readonly:
        return Finding(f"xmi:id '{el.id}'가 다른 요소(또는 SDM)와 중복됩니다.", f"xmi:id '{el.id}' is not unique.")
    return None


@rule("MM.containerLevel", "MM08", "*", "error", "structure", SRC,
      "요소가 잘못된 package에 들어 있습니다", "Element is contained in a package of the wrong level")
def container_level(ctx, el):
    p = el.parent
    if p is None:
        return None
    f = p.meta.features.get(el.feature or "")
    if f is None:
        return None
    if not metamodel().is_kind_of(el.type, f.type):
        return Finding(f"{p.type}.{el.feature}에는 {f.type} type만 들어갈 수 있습니다 ({el.type}).",
                       f"{p.type}.{el.feature} only accepts {f.type} ({el.type}).")
    return None


_ = Raw  # re-export guard
