"""UDDL 1.1 Chapter 8 OCL invariants – one Python rule per ``inv`` (103 in total).

Rule ids are ``OCL.<package>.<context>.<invName>``; codes are DMxx / Cxx / Lxx / Pxx.
"""
from __future__ import annotations

import re

from ..metamodel import metamodel
from .engine import Finding, rule
from .helpers import (all_chars, axis_vtus, bag, char_is_specialization_of, containing_entity,
                      get_realizes, get_rolename, get_type, is_assoc, is_part_of_specialization_cycle,
                      is_resolvable_from_entity, is_specialization_of, is_standard_measurement,
                      is_valid_identifier, local_chars, lower, node_type, path_sequence, projected,
                      spec_closure, specialized_by_anyone, src_lower, src_upper, upper, upper_lte)

S82 = "UDDL 1.1 §8.2"
S83 = "UDDL 1.1 §8.3"
S84 = "UDDL 1.1 §8.4"
S85 = "UDDL 1.1 §8.5"


def sanitize_identifier(name: str) -> str:
    s = re.sub(r"[^_a-zA-Z0-9]", "_", name or "")
    s = re.sub(r"_+", "_", s).strip("_")
    if not s or not re.match(r"[a-zA-Z]", s):
        s = ("X" + s) if s else ""
    return s


def _fix_update(el_id: str, attrs: dict, ko: str, en: str) -> dict:
    return {"label": {"ko": ko, "en": en}, "commands": [{"op": "update", "id": el_id, "attrs": attrs}]}


# =====================================================================================
# 8.2 datamodel
# =====================================================================================

@rule("OCL.datamodel.Element.nameIsValidIdentifier", "DM01", "datamodel.Element", "error", "ocl", S82,
      "name은 영문자로 시작하는 영문/숫자/_ identifier여야 합니다 ([a-zA-Z][_a-zA-Z0-9]*)",
      "Name must be a valid identifier ([a-zA-Z][_a-zA-Z0-9]*)", inv="nameIsValidIdentifier")
def dm_name_valid(ctx, el):
    if el.type.startswith("face."):
        return None
    if is_valid_identifier(el.name):
        return None
    fixed = sanitize_identifier(el.name)
    fix = _fix_update(el.id, {"name": fixed}, f"'{fixed}'(으)로 변경", f"Rename to '{fixed}'") if fixed else None
    hint = " 한글 설명은 description에 적으세요." if re.search(r"[가-힣]", el.name) else ""
    return Finding(f"name '{el.name}'은(는) valid identifier가 아닙니다.{hint}",
                   f"Name '{el.name}' is not a valid identifier.", fix=fix)


_NONEMPTY_DESC = {"conceptual.Observable", "logical.Unit", "logical.Landmark", "logical.ReferencePoint",
                  "logical.MeasurementSystem", "logical.MeasurementSystemAxis", "logical.CoordinateSystem",
                  "logical.CoordinateSystemAxis", "logical.MeasurementSystemConversion", "logical.Boolean",
                  "logical.Character", "logical.Numeric", "logical.Integer", "logical.Natural",
                  "logical.NonNegativeReal", "logical.Real", "logical.String"}


@rule("OCL.datamodel.Element.nonEmptyDescription", "DM02", "datamodel.Element", "error", "ocl", S82,
      "이 metaclass의 요소는 description이 비어 있으면 안 됩니다", "This element type requires a non-empty description",
      inv="nonEmptyDescription")
def dm_nonempty_desc(ctx, el):
    if el.type in _NONEMPTY_DESC and not el.description:
        return Finding(f"{el.meta.name}에는 description이 필요합니다.",
                       f"{el.meta.name} requires a non-empty description.")
    return None


@rule("OCL.datamodel.DataModel.hasUniqueName", "DM03", "datamodel.DataModel", "error", "ocl", S82,
      "DataModel 직속 CDM/LDM/PDM name은 서로 달라야 합니다(대소문자 무시)",
      "Every Element in a DataModel has a unique name", inv="hasUniqueName")
def dm_unique(ctx, el):
    names = [c.name.lower() for c in el.contents if hasattr(c, "attrs") and c.feature in ("cdm", "ldm", "pdm")]
    dups = sorted({n for n in names if names.count(n) > 1})
    if dups:
        return Finding(f"중복된 최상위 모델 이름: {', '.join(dups)}", f"Duplicate top-level model names: {', '.join(dups)}")
    return None


# =====================================================================================
# hasUniqueName for conceptual / logical / platform Elements
# =====================================================================================

def _name_index(ctx, kind: str) -> dict:
    def build():
        idx: dict[str, list] = {}
        for e in ctx.ws.of_kind(kind):
            idx.setdefault(e.name.lower(), []).append(e)
        return idx
    return ctx.memo("names:" + kind, build)


def _unique_name(ctx, el, kind: str):
    others = [o for o in _name_index(ctx, kind).get(el.name.lower(), []) if o.id != el.id]
    if not others:
        return None
    o = others[0]
    where = "SDM" if ctx.ws.is_sdm(o) else "모델"
    return Finding(f"name '{el.name}'이(가) {where}의 {o.meta.name} '{o.name}'과(와) 중복됩니다 (대소문자 무시).",
                   f"Name '{el.name}' duplicates {o.meta.name} '{o.name}' ({'SDM' if where == 'SDM' else 'model'}).",
                   [o.id for o in others])


@rule("OCL.conceptual.Element.hasUniqueName", "C01", "conceptual.Element", "error", "ocl", S83,
      "Conceptual Element name은 전체에서 유일해야 합니다(대소문자 무시)",
      "Every Conceptual Element has a unique name", inv="hasUniqueName")
def c_unique(ctx, el):
    return _unique_name(ctx, el, "conceptual.Element")


@rule("OCL.logical.Element.hasUniqueName", "L01", "logical.Element", "error", "ocl", S84,
      "Logical Element name은 전체에서 유일해야 합니다(Constraint 제외)",
      "Every Logical Element has a unique name (except Constraints)", inv="hasUniqueName")
def l_unique(ctx, el):
    return _unique_name(ctx, el, "logical.Element")


@rule("OCL.platform.Element.hasUniqueName", "P01", "platform.Element", "error", "ocl", S85,
      "Platform Element name은 전체에서 유일해야 합니다", "All Platform Elements have a unique name",
      inv="hasUniqueName")
def p_unique(ctx, el):
    return _unique_name(ctx, el, "platform.Element")


# =====================================================================================
# Entity rules (shared implementations, registered per level)
# =====================================================================================

def _unique_rolenames(ctx, el):
    chars = all_chars(ctx.ws, el)
    names = [c.attrs.get("rolename", "") or "" for c in chars]
    dups = sorted({n for n in names if names.count(n) > 1})
    if dups:
        shown = ", ".join(repr(d) for d in dups)
        return Finding(f"Characteristic rolename이 중복됩니다(specializes로 상속된 것 포함): {shown}",
                       f"Duplicate characteristic rolenames (incl. inherited): {shown}",
                       [c.id for c in chars if (c.attrs.get("rolename", "") or "") in dups])
    return None


for _lvl, _code, _src in (("conceptual", "C02", S83), ("logical", "L02", S84), ("platform", "P02", S85)):
    rule(f"OCL.{_lvl}.Entity.characteristicsHaveUniqueRolenames", _code, f"{_lvl}.Entity", "error", "ocl", _src,
         "Entity 안에서 Characteristic rolename은 유일해야 합니다", "A Characteristic's rolename is unique within an Entity",
         inv="characteristicsHaveUniqueRolenames")(_unique_rolenames)


@rule("OCL.conceptual.Entity.specializingCharacteristicsConsistent", "C03", "conceptual.Entity", "error", "ocl",
      S83, "Characteristic은 specialize 대상 Entity의 Characteristic만 specialize할 수 있습니다",
      "Specializing characteristics must specialize characteristics of a generalization",
      inv="specializingCharacteristicsConsistent")
def c_spec_chars_consistent(ctx, el):
    ws = ctx.ws
    spec_local = [c for c in local_chars(el) if c.ref("specializes")]
    if not el.ref("specializes"):
        if spec_local:
            return Finding("이 Entity는 다른 Entity를 specialize하지 않으므로 Characteristic도 specialize할 수 없습니다.",
                           "Entity does not specialize, so none of its characteristics may specialize.",
                           [c.id for c in spec_local])
        return None
    sup = ws.get(el.ref("specializes"))
    allowed = set()
    if sup is not None:
        for e in spec_closure(ws, sup):
            allowed.update(c.id for c in local_chars(e))
    bad = [c for c in spec_local if c.ref("specializes") not in allowed]
    if bad:
        return Finding("specializes 계층에 없는 Characteristic을 specialize합니다: " + ", ".join(c.label() for c in bad),
                       "Characteristics specialize something outside the generalization hierarchy.",
                       [c.id for c in bad])
    return None


@rule("OCL.conceptual.Entity.noCyclesInSpecialization", "C04", "conceptual.Entity", "error", "ocl", S83,
      "Entity specialization에 순환이 있으면 안 됩니다", "An Entity is not a specialization of itself",
      inv="noCyclesInSpecialization")
def c_no_cycle(ctx, el):
    return not is_part_of_specialization_cycle(ctx.ws, el)


@rule("OCL.conceptual.Entity.hasAtLeastOneLocalCharacteristic", "C05", "conceptual.Entity", "error", "ocl", S83,
      "Entity는 직접 정의한 Characteristic이 1개 이상 있어야 합니다",
      "An Entity has at least one Characteristic defined locally", inv="hasAtLeastOneLocalCharacteristic")
def c_local_char(ctx, el):
    return len(local_chars(el)) >= 1


def _local_char_mid(ctx, el):
    ws = ctx.ws
    in_middle = bool(el.ref("specializes")) and specialized_by_anyone(ws, el)
    if in_middle:
        return None
    return len(local_chars(el)) >= 1


def _local_char_platform(ctx, el):
    ws = ctx.ws
    if el.ref("specializes") or specialized_by_anyone(ws, el):
        return None
    return len(local_chars(el)) >= 1


rule("OCL.logical.Entity.hasAtLeastOneLocalCharacteristic", "L06", "logical.Entity", "error", "ocl", S84,
     "Entity는 직접 정의한 Characteristic이 1개 이상 있어야 합니다(generalization hierarchy 중간은 예외)",
     "An Entity has at least one local Characteristic unless in the middle of a hierarchy",
     inv="hasAtLeastOneLocalCharacteristic")(_local_char_mid)
rule("OCL.platform.Entity.hasAtLeastOneLocalCharacteristic", "P06", "platform.Entity", "error", "ocl", S85,
     "Entity는 직접 정의한 Characteristic이 1개 이상 있어야 합니다(generalization hierarchy에 속하면 예외)",
     "An Entity has at least one local Characteristic unless part of a generalization hierarchy",
     inv="hasAtLeastOneLocalCharacteristic")(_local_char_platform)


@rule("OCL.conceptual.Association.hasAtLeastTwoParticipants", "C06", "conceptual.Association", "error", "ocl",
      S83, "Association에는 Participant가 2개 이상 있어야 합니다",
      "An Association has at least two Participants", inv="hasAtLeastTwoParticipants")
def c_two_participants(ctx, el):
    n = sum(1 for c in all_chars(ctx.ws, el) if c.type.endswith(".Participant"))
    if n >= 2:
        return None
    return Finding(f"Participant가 {n}개입니다. 2개 이상 필요합니다.", f"Association has {n} participant(s); needs ≥ 2.")


def _comps_consistent_with_realization(ctx, el):
    ws = ctx.ws
    realized = ws.get(el.ref("realizes"))
    if realized is None:
        return None  # MM03 reports the missing realization
    allowed = {c.id for c in realized.children("composition")}
    bad = [c for c in el.children("composition") if c.ref("realizes") and c.ref("realizes") not in allowed]
    if bad:
        return Finding(f"다음 Composition이 '{realized.name}'의 Composition을 realize하지 않습니다: "
                       + ", ".join(c.label() for c in bad),
                       f"Compositions do not realize compositions of '{realized.name}'.", [c.id for c in bad])
    return None


rule("OCL.logical.Entity.compositionsConsistentWithRealization", "L03", "logical.Entity", "error", "ocl", S84,
     "Logical Composition은 realize 대상 Conceptual Entity의 Composition을 realize해야 합니다",
     "Compositions realize Compositions of the realized conceptual Entity",
     inv="compositionsConsistentWithRealization")(_comps_consistent_with_realization)
rule("OCL.platform.Entity.compositionsConsistentWithRealization", "P03", "platform.Entity", "error", "ocl", S85,
     "Platform Composition은 realize 대상 Logical Entity의 Composition을 realize해야 합니다",
     "Compositions realize Compositions of the realized logical Entity",
     inv="compositionsConsistentWithRealization")(_comps_consistent_with_realization)


def _make_realized_diff_types(type_kind: str):
    def check(ctx, el):
        ws = ctx.ws
        comps = el.children("composition")
        out = []
        for i, c1 in enumerate(comps):
            for c2 in comps[i + 1:]:
                if not c1.ref("realizes") or c1.ref("realizes") != c2.ref("realizes"):
                    continue
                t1, t2 = ws.get(c1.ref("type")), ws.get(c2.ref("type"))
                if t1 is None or t2 is None or not t1.is_kind(type_kind) or not t2.is_kind(type_kind):
                    continue
                if t1.id == t2.id or lower(c1) != lower(c2) or upper(c1) != upper(c2):
                    out.append(Finding(
                        f"'{c1.label()}'와 '{c2.label()}'가 같은 Composition을 realize합니다: type이 서로 달라야 하고 "
                        "multiplicity는 같아야 합니다.",
                        f"'{c1.label()}' and '{c2.label()}' realize the same composition: types must differ and "
                        "multiplicities must be equal.", [c1.id, c2.id]))
        return out
    return check


rule("OCL.logical.Entity.realizedCompositionsHaveDifferentTypes", "L04", "logical.Entity", "error", "ocl", S84,
     "같은 Conceptual Composition을 realize하는 Composition들은 서로 다른 Measurement이고 multiplicity가 같아야 합니다",
     "Compositions realizing the same conceptual Composition have different Measurement types and equal multiplicity",
     inv="realizedCompositionsHaveDifferentTypes")(_make_realized_diff_types("logical.Measurement"))
rule("OCL.platform.Entity.realizedCompositionsHaveDifferentTypes", "P04", "platform.Entity", "error", "ocl", S85,
     "같은 Logical Composition을 realize하는 Composition들은 서로 다른 PlatformDataType이고 multiplicity가 같아야 합니다",
     "Compositions realizing the same logical Composition have different PlatformDataTypes and equal multiplicity",
     inv="realizedCompositionsHaveDifferentTypes")(_make_realized_diff_types("platform.PlatformDataType"))


def _entity_spec_consistent(ctx, el):
    ws = ctx.ws
    sp = ws.get(el.ref("specializes"))
    if sp is None:
        return None
    rz = ws.get(el.ref("realizes"))
    if rz is None:
        return None
    if sp.ref("realizes") != rz.ref("specializes"):
        return Finding(f"'{el.name}'이 specialize하는 '{sp.name}'은(는) '{rz.name}'의 specialize 대상 Entity를 realize해야 합니다.",
                       "Specialization is not consistent with the realization's specialization.", [sp.id, rz.id])
    return None


rule("OCL.logical.Entity.specializationConsistentWithRealization", "L05", "logical.Entity", "error", "ocl", S84,
     "Entity specialization은 realize 대상의 specialization과 일치해야 합니다",
     "Specialization is consistent with the realization's specialization",
     inv="specializationConsistentWithRealization")(_entity_spec_consistent)
rule("OCL.platform.Entity.specializationConsistentWithRealization", "P05", "platform.Entity", "error", "ocl", S85,
     "Entity specialization은 realize 대상의 specialization과 일치해야 합니다",
     "Specialization is consistent with the realization's specialization",
     inv="specializationConsistentWithRealization")(_entity_spec_consistent)


def _participants_consistent(ctx, el):
    ws = ctx.ws
    rz = ws.get(el.ref("realizes"))
    if rz is None:
        return None
    if not is_assoc(rz):
        return Finding(f"Association '{el.name}'은(는) Association을 realize해야 합니다 ('{rz.name}'은 Entity).",
                       "An Association must realize an Association.", [rz.id])
    allowed = {p.id for p in rz.children("participant")}
    bad = [p for p in el.children("participant") if p.ref("realizes") not in allowed]
    if bad:
        return Finding("다음 Participant가 realize 대상 Association의 Participant를 realize하지 않습니다: "
                       + ", ".join(p.label() for p in bad),
                       "Participants do not realize participants of the realized Association.", [p.id for p in bad])
    return None


def _participants_unique(ctx, el):
    rs = [p.ref("realizes") for p in el.children("participant") if p.ref("realizes")]
    dups = {r for r in rs if rs.count(r) > 1}
    if dups:
        return Finding("여러 Participant가 같은 Participant를 realize합니다.",
                       "Several participants realize the same participant.", sorted(dups))
    return None


rule("OCL.logical.Association.participantsConsistentWithRealization", "L07", "logical.Association", "error", "ocl",
     S84, "Logical Participant는 realize 대상 Conceptual Association의 Participant를 realize해야 합니다",
     "Participants realize Participants of the realized conceptual Association",
     inv="participantsConsistentWithRealization")(_participants_consistent)
rule("OCL.logical.Association.participantsRealizeUniquely", "L08", "logical.Association", "error", "ocl", S84,
     "Participant들은 서로 다른 Participant를 realize해야 합니다", "Participants realize unique Participants",
     inv="participantsRealizeUniquely")(_participants_unique)
rule("OCL.platform.Association.participantsConsistentWithRealization", "P07", "platform.Association", "error",
     "ocl", S85, "Platform Participant는 realize 대상 Logical Association의 Participant를 realize해야 합니다",
     "Participants realize Participants of the realized logical Association",
     inv="participantsConsistentWithRealization")(_participants_consistent)
rule("OCL.platform.Association.participantsRealizeUniquely", "P08", "platform.Association", "error", "ocl", S85,
     "Participant들은 서로 다른 Participant를 realize해야 합니다", "Participants realize unique Participants",
     inv="participantsRealizeUniquely")(_participants_unique)


# =====================================================================================
# Characteristic rules
# =====================================================================================

def _rolename_valid(ctx, el):
    rn = get_rolename(ctx.ws, el)
    if rn is None:
        return None
    if is_valid_identifier(rn):
        return None
    fixed = sanitize_identifier(rn)
    fix = _fix_update(el.id, {"rolename": fixed}, f"'{fixed}'(으)로 변경", f"Rename to '{fixed}'") if fixed else None
    return Finding(f"rolename '{rn}'은(는) valid identifier가 아닙니다.", f"Rolename '{rn}' is not a valid identifier.",
                   fix=fix)


def _lower_lte_upper(ctx, el):
    u = upper(el)
    if u != -1 and lower(el) > u:
        return Finding(f"lowerBound({lower(el)})가 upperBound({u})보다 큽니다.",
                       f"lowerBound ({lower(el)}) > upperBound ({u}).")
    return None


def _upper_valid(ctx, el):
    u = upper(el)
    if u == -1 or u >= 1:
        return None
    return Finding(f"upperBound는 -1(무제한) 또는 1 이상이어야 합니다 (현재 {u}).",
                   f"upperBound must be -1 or ≥ 1 (is {u}).")


def _lower_valid(ctx, el):
    if lower(el) >= 0:
        return None
    return Finding(f"lowerBound는 0 이상이어야 합니다 (현재 {lower(el)}).", f"lowerBound must be ≥ 0 (is {lower(el)}).")


for _lvl, _codes, _src in (("conceptual", ("C07", "C08", "C09"), S83), ("logical", ("L09", "L10", "L11"), S84),
                           ("platform", ("P09", "P10", "P11"), S85)):
    rule(f"OCL.{_lvl}.Characteristic.rolenameIsValidIdentifier", _codes[0], f"{_lvl}.Characteristic", "error",
         "ocl", _src, "rolename은 valid identifier여야 합니다", "The rolename of a Characteristic is a valid identifier",
         inv="rolenameIsValidIdentifier")(_rolename_valid)
    rule(f"OCL.{_lvl}.Characteristic.lowerBound_LTE_UpperBound", _codes[1], f"{_lvl}.Characteristic", "error",
         "ocl", _src, "lowerBound ≤ upperBound 이어야 합니다(upperBound=-1 제외)",
         "lowerBound is less than or equal to upperBound unless upperBound is -1",
         inv="lowerBound_LTE_UpperBound")(_lower_lte_upper)
    rule(f"OCL.{_lvl}.Characteristic.upperBoundValid", _codes[2], f"{_lvl}.Characteristic", "error", "ocl", _src,
         "upperBound는 -1 또는 1 이상이어야 합니다", "upperBound is -1 or ≥ 1",
         inv="upperBoundValid")(_upper_valid)

rule("OCL.conceptual.Characteristic.lowerBoundValid", "C10", "conceptual.Characteristic", "error", "ocl", S83,
     "lowerBound는 0 이상이어야 합니다", "lowerBound is ≥ 0", inv="lowerBoundValid")(_lower_valid)


@rule("OCL.conceptual.Characteristic.specializeCharacteristicOnce", "C11", "conceptual.Characteristic", "error",
      "ocl", S83, "하나의 Characteristic은 generalization hierarchy 안에서 한 번만 specialize될 수 있습니다",
      "A Characteristic is specialized once in a generalization hierarchy", inv="specializeCharacteristicOnce")
def c_spec_once(ctx, el):
    sp = el.ref("specializes")
    if not sp:
        return None
    ent = containing_entity(el)
    if ent is None or not ent.ref("specializes"):
        return None
    others = [c for c in all_chars(ctx.ws, ent) if c.id != el.id and c.ref("specializes") == sp]
    if others:
        return Finding("같은 specialize 대상 Characteristic을 specialize하는 다른 Characteristic이 있습니다: " + ", ".join(c.label() for c in others),
                       "Another characteristic already specializes the same characteristic.", [c.id for c in others])
    return None


def _char_spec_consistent_with_realization(ctx, el):
    ws = ctx.ws
    sp = ws.get(el.ref("specializes"))
    if sp is None:
        return None
    rz = get_realizes(ws, el)
    sp_rz = sp.ref("realizes")
    rz_sp = rz.ref("specializes") if rz is not None else None
    if sp_rz != rz_sp:
        return Finding("Characteristic specialization이 realize 대상의 specialization과 일치하지 않습니다.",
                       "Characteristic specialization is not consistent with its realization's specialization.")
    return None


rule("OCL.logical.Characteristic.specializationConsistentWithRealization", "L12", "logical.Characteristic", "error",
     "ocl", S84, "Characteristic specialization은 realize 대상의 specialization과 일치해야 합니다",
     "Characteristic specialization is consistent with its realization's specialization",
     inv="specializationConsistentWithRealization")(_char_spec_consistent_with_realization)
rule("OCL.platform.Characteristic.specializationConsistentWithRealization", "P12", "platform.Characteristic",
     "error", "ocl", S85, "Characteristic specialization은 realize 대상의 specialization과 일치해야 합니다",
     "Characteristic specialization is consistent with its realization's specialization",
     inv="specializationConsistentWithRealization")(_char_spec_consistent_with_realization)


def _mult_consistent_with_spec(ctx, el):
    sp = ctx.ws.get(el.ref("specializes"))
    if sp is None:
        return None
    if lower(el) >= lower(sp) and upper_lte(upper(el), upper(sp)):
        return None
    return Finding(f"multiplicity [{lower(el)}..{upper(el)}]가 specialize 대상 [{lower(sp)}..{upper(sp)}]보다 느슨합니다.",
                   "Multiplicity is less restrictive than the specialized composition.", [sp.id])


@rule("OCL.conceptual.Composition.multiplicityConsistentWithSpecialization", "C12", "conceptual.Composition",
      "error", "ocl", S83, "specialize한 Composition의 multiplicity는 specialize 대상보다 같거나 더 제한적이어야 합니다",
      "Multiplicity is at least as restrictive as the specialized Composition",
      inv="multiplicityConsistentWithSpecialization")
def c_comp_mult_spec(ctx, el):
    return _mult_consistent_with_spec(ctx, el)


@rule("OCL.conceptual.Composition.typeConsistentWithSpecialization", "C13", "conceptual.Composition", "error",
      "ocl", S83, "Composition은 Composition만 specialize할 수 있고, type은 같거나 그 specialization이어야 합니다",
      "Composition specializes a Composition with the same type or a specialization of it",
      inv="typeConsistentWithSpecialization")
def c_comp_type_spec(ctx, el):
    ws = ctx.ws
    sp = ws.get(el.ref("specializes"))
    if sp is None:
        return None
    if not sp.type.endswith(".Composition"):
        return Finding("Composition은 Composition만 specialize할 수 있습니다.", "A Composition may only specialize a Composition.")
    t, st = ws.get(el.ref("type")), ws.get(sp.ref("type"))
    if (t is not None and st is not None and t.id == st.id) or is_specialization_of(ws, t, st):
        return None
    return Finding("type이 specialize 대상 Composition의 type과 같거나 그 specialization이어야 합니다.",
                   "Type must equal, or specialize, the specialized composition's type.", [sp.id])


@rule("OCL.conceptual.Composition.specializationDistinct", "C14", "conceptual.Composition", "error", "ocl", S83,
      "specialize한 Composition은 type 또는 multiplicity가 specialize 대상과 달라야 합니다",
      "A specializing Composition differs in type or multiplicity", inv="specializationDistinct")
def c_comp_spec_distinct(ctx, el):
    ws = ctx.ws
    sp = ws.get(el.ref("specializes"))
    if sp is None or not sp.type.endswith(".Composition"):
        return None
    spt = get_type(ws, sp)
    if el.ref("type") != (spt.id if spt else None) or lower(el) != lower(sp) or upper(el) != upper(sp):
        return None
    return Finding("specialize했지만 type과 multiplicity가 specialize 대상과 동일합니다.", "Specialization is identical to the specialized composition.")


def _comp_type_consistent_with_realization(entity_kind: str, dt_kind: str):
    def check(ctx, el):
        ws = ctx.ws
        rz = ws.get(el.ref("realizes"))
        t = ws.get(el.ref("type"))
        if rz is None or t is None:
            return None
        rzt = rz.ref("type")
        if t.is_kind(entity_kind) or t.is_kind(dt_kind):
            if t.ref("realizes") == rzt:
                return None
            tgt = ws.get(rzt)
            return Finding(f"type '{t.label()}'은(는) '{tgt.label() if tgt else rzt}'를 realize해야 합니다 "
                           f"(realize 대상 Composition '{rz.label()}'의 type).",
                           f"Type '{t.label()}' must realize '{tgt.label() if tgt else rzt}', the type of realized "
                           f"composition '{rz.label()}'.", [rz.id])
        return Finding(f"Composition type은 {entity_kind.split('.')[0]} Entity 또는 "
                       f"{dt_kind.split('.')[-1]}이어야 합니다.", "Composition type has an invalid kind.")
    return check


rule("OCL.logical.Composition.typeConsistentWithRealization", "L13", "logical.Composition", "error", "ocl", S84,
     "Composition type은 realize 대상 Composition type(Observable/Entity)을 realize해야 합니다",
     "A Composition's type is consistent with its realization's type",
     inv="typeConsistentWithRealization")(_comp_type_consistent_with_realization("logical.Entity", "logical.Measurement"))
rule("OCL.platform.Composition.typeConsistentWithRealization", "P13", "platform.Composition", "error", "ocl", S85,
     "Composition type은 realize 대상 Composition type(Measurement/Entity)을 realize해야 합니다",
     "A Composition's type is consistent with its realization's type",
     inv="typeConsistentWithRealization")(_comp_type_consistent_with_realization("platform.Entity",
                                                                                 "platform.PlatformDataType"))


def _mult_consistent_with_realization(ctx, el):
    rz = ctx.ws.get(el.ref("realizes"))
    if rz is None:
        return None
    ok = lower(el) >= lower(rz) and upper_lte(upper(el), upper(rz))
    if el.type.endswith(".Participant"):
        ok = ok and src_lower(el) >= src_lower(rz) and upper_lte(src_upper(el), src_upper(rz))
    if ok:
        return None
    attrs = {"lowerBound": str(lower(rz)), "upperBound": str(upper(rz))}
    if el.type.endswith(".Participant"):
        attrs.update({"sourceLowerBound": str(src_lower(rz)), "sourceUpperBound": str(src_upper(rz))})
    return Finding(f"multiplicity [{lower(el)}..{upper(el)}]가 realize 대상 [{lower(rz)}..{upper(rz)}]보다 느슨합니다.",
                   f"Multiplicity [{lower(el)}..{upper(el)}] is less restrictive than realized "
                   f"[{lower(rz)}..{upper(rz)}].", [rz.id],
                   fix=_fix_update(el.id, attrs, "realize 대상과 같은 multiplicity로 맞추기", "Copy realized multiplicity"))


for _lvl, _code, _src in (("logical", "L14", S84), ("platform", "P14", S85)):
    rule(f"OCL.{_lvl}.Composition.multiplicityConsistentWithRealization", _code, f"{_lvl}.Composition", "error",
         "ocl", _src, "multiplicity는 realize 대상보다 같거나 더 제한적이어야 합니다",
         "Multiplicity is at least as restrictive as the realized Composition",
         inv="multiplicityConsistentWithRealization")(_mult_consistent_with_realization)

for _lvl, _code, _src in (("logical", "L15", S84), ("platform", "P15", S85)):
    rule(f"OCL.{_lvl}.Composition.multiplicityConsistentWithSpecialization", _code, f"{_lvl}.Composition", "error",
         "ocl", _src, "multiplicity는 specialize 대상보다 같거나 더 제한적이어야 합니다",
         "Multiplicity is at least as restrictive as the specialized Composition",
         inv="multiplicityConsistentWithSpecialization")(_mult_consistent_with_spec)


@rule("OCL.platform.Composition.composedNumberHasPrecisionSet", "P16", "platform.Composition", "error", "ocl", S85,
      "Number type Composition은 precision > 0 이어야 합니다",
      "A Composition whose type is a Number has precision > 0", inv="composedNumberHasPrecisionSet")
def p_comp_precision(ctx, el):
    t = ctx.ws.get(el.ref("type"))
    if t is None or not t.is_kind("platform.Number"):
        return None
    p = el.get_float("precision")
    if p is not None and p > 0:
        return None
    default = "1" if t.is_kind("platform.Integer") else str(ctx.settings.get("precision.real", 0.001))
    return Finding(f"'{t.label()}'은(는) Number이므로 precision(>0)을 지정해야 합니다.",
                   "Numeric type requires precision > 0.",
                   fix=_fix_update(el.id, {"precision": default}, f"precision={default}", f"precision={default}"))


# =====================================================================================
# Participant rules
# =====================================================================================

def _rolename_defined(ctx, el):
    if get_rolename(ctx.ws, el) is not None:
        return None
    return Finding("Participant에 rolename이 없고 path로도 투영되지 않습니다.",
                   "Participant has no rolename (neither defined nor projected).")


for _lvl, _code, _src in (("conceptual", "C15", S83), ("logical", "L16", S84), ("platform", "P17", S85)):
    rule(f"OCL.{_lvl}.Participant.rolenameDefined", _code, f"{_lvl}.Participant", "error", "ocl", _src,
         "Participant는 rolename이 있어야 합니다(직접 지정 또는 path 투영)",
         "A Participant has a rolename, either projected or defined", inv="rolenameDefined")(_rolename_defined)


@rule("OCL.conceptual.Participant.pathNodeResolvable", "C16", "conceptual.Participant", "error", "ocl", S83,
      "path의 첫 PathNode는 Participant type에서 도달 가능해야 합니다",
      "The first PathNode is resolvable from the Participant's type", inv="pathNodeResolvable")
def c_part_path_resolvable(ctx, el):
    pn = el.child("path")
    if pn is None:
        return None
    if is_resolvable_from_entity(ctx.ws, pn, ctx.ws.get(el.ref("type"))):
        return None
    return Finding("path의 첫 PathNode를 Participant type에서 찾을 수 없습니다.", "First path node is not resolvable from the type.")


def _part_mult_spec(ctx, el):
    sp = ctx.ws.get(el.ref("specializes"))
    if sp is None or not sp.type.endswith(".Participant"):
        return None
    ok = (lower(el) >= lower(sp) and src_lower(el) >= src_lower(sp) and upper_lte(upper(el), upper(sp))
          and upper_lte(src_upper(el), src_upper(sp)))
    if ok:
        return None
    return Finding("Participant multiplicity가 specialize 대상보다 느슨합니다.",
                   "Participant multiplicity is less restrictive than the specialized participant.", [sp.id])


for _lvl, _code, _src in (("conceptual", "C17", S83), ("logical", "L19", S84), ("platform", "P20", S85)):
    rule(f"OCL.{_lvl}.Participant.multiplicityConsistentWithSpecialization", _code, f"{_lvl}.Participant", "error",
         "ocl", _src, "Participant multiplicity는 specialize 대상보다 같거나 더 제한적이어야 합니다",
         "Participant multiplicity is at least as restrictive as the specialized Participant",
         inv="multiplicityConsistentWithSpecialization")(_part_mult_spec)


def _path_equal(ws, a, b) -> bool:
    pa, pb = path_sequence(ws, a), path_sequence(ws, b)
    return len(pa) == len(pb) and all(
        (projected(ws, x) or x).id == (projected(ws, y) or y).id for x, y in zip(pa, pb))


def _path_specializes(ws, a, b) -> bool:
    pa, pb = path_sequence(ws, a), path_sequence(ws, b)
    if not pa or len(pa) != len(pb):
        return False
    return all((px := projected(ws, x)) is not None and char_is_specialization_of(ws, px, projected(ws, y))
               for x, y in zip(pa, pb))


@rule("OCL.conceptual.Participant.typeConsistentWithSpecialization", "C18", "conceptual.Participant", "error", "ocl",
      S83, "Participant specialization: type과 path가 specialize 대상과 같거나 그 specialization이어야 합니다",
      "Participant specializes a Participant with consistent type and path", inv="typeConsistentWithSpecialization")
def c_part_type_spec(ctx, el):
    ws = ctx.ws
    sp = ws.get(el.ref("specializes"))
    if sp is None or not sp.type.endswith(".Participant"):
        return None
    t, st = ws.get(el.ref("type")), ws.get(sp.ref("type"))
    type_ok = (t is not None and st is not None and t.id == st.id) or is_specialization_of(ws, t, st)
    path_ok = _path_equal(ws, el, sp) or _path_specializes(ws, el, sp)
    if type_ok and path_ok:
        return None
    return Finding("specialize한 Participant의 type 또는 path가 specialize 대상과 일관되지 않습니다.",
                   "Type or path is inconsistent with the specialized participant.", [sp.id])


@rule("OCL.conceptual.Participant.specializationDistinct", "C19", "conceptual.Participant", "error", "ocl", S83,
      "specialize한 Participant는 type/path/multiplicity 중 하나가 specialize 대상과 달라야 합니다",
      "A specializing Participant differs in type, path or multiplicity", inv="specializationDistinct")
def c_part_spec_distinct(ctx, el):
    ws = ctx.ws
    sp = ws.get(el.ref("specializes"))
    if sp is None or not sp.type.endswith(".Participant"):
        return None
    spt = get_type(ws, sp)
    if (el.ref("type") != (spt.id if spt else None) or _path_specializes(ws, el, sp) or lower(el) != lower(sp)
            or upper(el) != upper(sp) or src_lower(el) != src_lower(sp) or src_upper(el) != src_upper(sp)):
        return None
    return Finding("specialize했지만 specialize 대상 Participant와 동일합니다.", "Specialization is identical to the specialized participant.")


def _part_type_consistent_with_realization(ctx, el):
    ws = ctx.ws
    rz = ws.get(el.ref("realizes"))
    if rz is None:
        return None
    t = ws.get(el.ref("type"))
    type_ok = t is not None and t.ref("realizes") == rz.ref("type")
    mine = [((projected(ws, pn) or pn).ref("realizes")) for pn in path_sequence(ws, el)]
    theirs = [((projected(ws, pn) or pn).id) for pn in path_sequence(ws, rz)]
    if type_ok and mine == theirs:
        return None
    return Finding("Participant의 type 또는 path가 realize 대상 Participant와 일치하지 않습니다.",
                   "Participant type/path does not realize the realized participant's type/path.", [rz.id])


for _lvl, _code, _src in (("logical", "L17", S84), ("platform", "P18", S85)):
    rule(f"OCL.{_lvl}.Participant.typeConsistentWithRealization", _code, f"{_lvl}.Participant", "error", "ocl",
         _src, "Participant type과 path는 realize 대상의 type과 path를 realize해야 합니다",
         "Participant type and path realize the realized Participant's type and path",
         inv="typeConsistentWithRealization")(_part_type_consistent_with_realization)
    rule(f"OCL.{_lvl}.Participant.multiplicityConsistentWithRealization", "L18" if _lvl == "logical" else "P19",
         f"{_lvl}.Participant", "error", "ocl", _src,
         "Participant multiplicity(source 포함)는 realize 대상보다 같거나 더 제한적이어야 합니다",
         "Participant multiplicity is at least as restrictive as the realized Participant",
         inv="multiplicityConsistentWithRealization")(_mult_consistent_with_realization)


@rule("OCL.conceptual.PathNode.pathNodeResolvable", "C24", "conceptual.PathNode", "error", "ocl", S83,
      "path의 다음 PathNode는 이전 PathNode type에서 도달 가능해야 합니다",
      "The next PathNode is resolvable from the node type of the previous one", inv="pathNodeResolvable")
def c_pathnode_resolvable(ctx, el):
    nxt = el.child("node")
    if nxt is None:
        return None
    nt = node_type(ctx.ws, el)
    if nt is None or not nt.is_kind("conceptual.Entity"):
        return Finding("이 PathNode의 type이 Entity가 아니어서 path를 이어갈 수 없습니다.", "Node type is not an Entity.")
    if is_resolvable_from_entity(ctx.ws, nxt, nt):
        return None
    return Finding(f"다음 PathNode를 '{nt.label()}'에서 찾을 수 없습니다.", f"Next node not resolvable from '{nt.label()}'.")


# =====================================================================================
# Views
# =====================================================================================

def _cq_unique_rolenames(ctx, el):
    rns = [c.attrs.get("rolename", "") for c in el.children("composition")]
    dups = {r for r in rns if rns.count(r) > 1}
    return Finding(f"중복 rolename: {', '.join(sorted(dups))}", "Duplicate rolenames.") if dups else None


def _cq_no_cycles(ctx, el):
    ws = ctx.ws
    seen: set[str] = set()
    stack = [ws.get(c.ref("type")) for c in el.children("composition")]
    while stack:
        v = stack.pop()
        if v is None or not v.type.endswith("CompositeQuery") or v.id in seen:
            continue
        if v.id == el.id:
            return False
        seen.add(v.id)
        stack.extend(ws.get(c.ref("type")) for c in v.children("composition"))
    return None


def _cq_view_once(ctx, el):
    ts = [c.ref("type") for c in el.children("composition")]
    return False if len(ts) != len(set(ts)) else None


def _cq_consistent_realization(ctx, el):
    ws = ctx.ws
    rz = ws.get(el.ref("realizes"))
    comps = el.children("composition")
    if rz is None:
        return False if any(c.ref("realizes") for c in comps) else None
    allowed = {c.id for c in rz.children("composition")}
    return False if any(c.ref("realizes") not in allowed for c in comps) else None


def _cq_union_consistent(ctx, el):
    rz = ctx.ws.get(el.ref("realizes"))
    if rz is None:
        return None
    return el.get_bool("isUnion", False) == rz.get_bool("isUnion", False)


def _cq_realized_diff(ctx, el):
    if not el.ref("realizes"):
        return None
    rs = [c.ref("realizes") for c in el.children("composition")]
    return False if len(rs) != len(set(rs)) else None


def _qc_rolename_valid(ctx, el):
    return is_valid_identifier(el.attrs.get("rolename", ""))


def _qc_type_realization(ctx, el):
    ws = ctx.ws
    rz = ws.get(el.ref("realizes"))
    if rz is None:
        return None
    t = ws.get(el.ref("type"))
    return t is not None and t.ref("realizes") == rz.ref("type")


_CQ = [("compositionsHaveUniqueRolenames", _cq_unique_rolenames, "QueryComposition rolename은 CompositeQuery 안에서 유일해야 합니다",
        "QueryComposition rolenames are unique within a CompositeQuery"),
       ("noCyclesInConstruction", _cq_no_cycles, "CompositeQuery는 자기 자신을 (간접적으로도) 합성할 수 없습니다",
        "A CompositeQuery does not compose itself"),
       ("viewComposedOnce", _cq_view_once, "같은 View를 두 번 합성할 수 없습니다",
        "A CompositeQuery does not compose the same View more than once")]
_CQ_R = [("compositionsConsistentWithRealization", _cq_consistent_realization,
          "QueryComposition은 realize 대상 CompositeQuery의 QueryComposition을 realize해야 합니다",
          "QueryCompositions realize QueryCompositions of the realized CompositeQuery"),
         ("realizationUnionConsistent", _cq_union_consistent, "isUnion 값이 realize 대상과 같아야 합니다",
          "isUnion equals that of the realized CompositeQuery"),
         ("realizedCompositionsHaveDifferentTypes", _cq_realized_diff,
          "두 QueryComposition이 같은 QueryComposition을 realize할 수 없습니다",
          "No two QueryCompositions realize the same QueryComposition")]

_codes = {"conceptual": ["C20", "C21", "C22"], "logical": ["L20", "L21", "L22", "L23", "L24", "L25"],
          "platform": ["P21", "P22", "P23", "P24", "P25", "P26"]}
for _lvl, _src in (("conceptual", S83), ("logical", S84), ("platform", S85)):
    items = _CQ + (_CQ_R if _lvl != "conceptual" else [])
    for (_inv, _fn, _ko, _en), _code in zip(items, _codes[_lvl]):
        rule(f"OCL.{_lvl}.CompositeQuery.{_inv}", _code, f"{_lvl}.CompositeQuery", "error", "ocl", _src, _ko, _en,
             inv=_inv)(_fn)

rule("OCL.conceptual.QueryComposition.rolenameIsValidIdentifier", "C23", "conceptual.QueryComposition", "error",
     "ocl", S83, "QueryComposition rolename은 valid identifier여야 합니다", "QueryComposition rolename is a valid identifier",
     inv="rolenameIsValidIdentifier")(_qc_rolename_valid)
for _lvl, _codes2, _src in (("logical", ("L26", "L27"), S84), ("platform", ("P27", "P28"), S85)):
    rule(f"OCL.{_lvl}.QueryComposition.rolenameIsValidIdentifier", _codes2[0], f"{_lvl}.QueryComposition", "error",
         "ocl", _src, "QueryComposition rolename은 valid identifier여야 합니다",
         "QueryComposition rolename is a valid identifier", inv="rolenameIsValidIdentifier")(_qc_rolename_valid)
    rule(f"OCL.{_lvl}.QueryComposition.typeConsistentWithRealization", _codes2[1], f"{_lvl}.QueryComposition",
         "error", "ocl", _src, "QueryComposition type은 realize 대상의 type을 realize해야 합니다",
         "QueryComposition type realizes the realized QueryComposition's type",
         inv="typeConsistentWithRealization")(_qc_type_realization)


# =====================================================================================
# Logical observation perspective
# =====================================================================================

ADS_MS = "AbstractDiscreteSetMeasurementSystem"


@rule("OCL.logical.ValueTypeUnit.appropriateLabelsForEnumeratedConstraint", "L28", "logical.ValueTypeUnit", "error",
      "ocl", S84, "EnumerationConstraint가 있으면 valueType은 Enumerated이고 allowedValue은 그 label이어야 합니다",
      "EnumerationConstraint requires an Enumerated valueType and labels from it",
      inv="appropriateLabelsForEnumeratedConstraint")
def l_vtu_enum_labels(ctx, el):
    c = el.child("constraint")
    if c is None or c.type != "logical.EnumerationConstraint":
        return None
    vt = ctx.ws.get(el.ref("valueType"))
    if vt is None or vt.type != "logical.Enumerated":
        return Finding("EnumerationConstraint를 쓰려면 valueType이 Enumerated여야 합니다.",
                       "valueType must be Enumerated for an EnumerationConstraint.")
    labels = {l.id for l in vt.children("label")}
    bad = [a for a in c.refs("allowedValue") if a not in labels]
    if bad:
        return Finding("allowedValue가 valueType Enumerated의 label이 아닙니다.", "allowedValue is not a label of the Enumerated.", bad)
    return None


@rule("OCL.logical.ValueType.nameOfValueTypeMatchesNameOfMetaclass", "L29", "logical.ValueType", "error", "ocl", S84,
      "ValueType name은 메타클래스 name과 같아야 합니다(Enumerated 제외)",
      "A ValueType is named the same as its metatype", inv="nameOfValueTypeMatchesNameOfMetaclass")
def l_vt_name(ctx, el):
    if el.type == "logical.Enumerated" or el.name == el.meta.name:
        return None
    return Finding(f"{el.meta.name} 요소의 name은 '{el.meta.name}'이어야 합니다 (현재 '{el.name}').",
                   f"Must be named '{el.meta.name}'.",
                   fix=_fix_update(el.id, {"name": el.meta.name}, f"'{el.meta.name}'(으)로 변경", "Rename"))


@rule("OCL.logical.FixedLengthStringConstraint.nonNegativeLength", "L30", "logical.FixedLengthStringConstraint",
      "error", "ocl", S84, "FixedLengthStringConstraint의 length는 0보다 커야 합니다",
      "length is greater than zero", inv="nonNegativeLength")
def l_fls_len(ctx, el):
    return (el.get_int("length", 0) or 0) > 0


@rule("OCL.logical.Enumerated.enumerationLabelNameUnique", "L31", "logical.Enumerated", "error", "ocl", S84,
      "EnumerationLabel name은 Enumerated 안에서 유일해야 합니다", "EnumerationLabel names are unique within an Enumerated",
      inv="enumerationLabelNameUnique")
def l_enum_unique(ctx, el):
    names = [l.name for l in el.children("label")]
    dups = {n for n in names if names.count(n) > 1}
    return Finding(f"중복 label: {', '.join(sorted(dups))}", "Duplicate labels.") if dups else None


def _ms_has_enum(ws, ms) -> bool:
    for a in ms.refs("measurementSystemAxis"):
        msa = ws.get(a)
        if msa is None:
            continue
        for v in msa.refs("defaultValueTypeUnit"):
            vtu = ws.get(v)
            vt = ws.get(vtu.ref("valueType")) if vtu else None
            if vt is not None and vt.type == "logical.Enumerated":
                return True
    return False


@rule("OCL.logical.MeasurementSystem.onlyOneEnumeratedMeasurementSystem", "L32", "logical.MeasurementSystem", "error",
      "ocl", S84, f"Enumerated ValueType axis를 쓰는 MeasurementSystem은 '{ADS_MS}' 하나뿐이어야 합니다",
      "Only AbstractDiscreteSetMeasurementSystem uses an Enumerated ValueType",
      inv="onlyOneEnumeratedMeasurementSystem")
def l_ms_one_enum(ctx, el):
    ws = ctx.ws
    has = _ms_has_enum(ws, el)
    if el.name == ADS_MS:
        n = sum(len(ws.get(a).refs("defaultValueTypeUnit")) for a in el.refs("measurementSystemAxis") if ws.get(a))
        return has and n == 1
    if has:
        return Finding(f"Enumerated 값을 Measurement하는 MeasurementSystem은 SDM의 '{ADS_MS}'만 허용됩니다. "
                       "Enumerated Measurement는 그 MeasurementSystem을 사용하고 MeasurementAxis에서 VTU를 override하세요.",
                       f"Only '{ADS_MS}' may use an Enumerated ValueType.")
    return None


@rule("OCL.logical.MeasurementSystem.measurementSystemConsistentWithCoordinateSystem", "L33",
      "logical.MeasurementSystem", "error", "ocl", S84,
      "MeasurementSystem axis들은 CoordinateSystem axis와 1:1로 대응해야 합니다",
      "MeasurementSystem axes correspond one-to-one with the CoordinateSystem axes",
      inv="measurementSystemConsistentWithCoordinateSystem")
def l_ms_cs(ctx, el):
    ws = ctx.ws
    cs = ws.get(el.ref("coordinateSystem"))
    if cs is None:
        return None
    mine = bag(ws.get(a).ref("axis") if ws.get(a) else None for a in el.refs("measurementSystemAxis"))
    return mine == bag(cs.refs("axis"))


@rule("OCL.logical.MeasurementSystem.referencePointPartsConsistentWithAxes", "L34", "logical.MeasurementSystem",
      "error", "ocl", S84, "ReferencePointPart의 axis는 이 MeasurementSystem의 axis가어야 합니다",
      "ReferencePointParts use axes of the MeasurementSystem", inv="referencePointPartsConsistentWithAxes")
def l_ms_rpp_axes(ctx, el):
    axes = set(el.refs("measurementSystemAxis"))
    for rp in el.children("referencePoint"):
        for rpp in rp.children("referencePointPart"):
            a = rpp.ref("axis")
            if a and a not in axes:
                return Finding(f"ReferencePoint '{rp.label()}'의 part가 이 MeasurementSystem에 없는 axis를 씁니다.",
                               "ReferencePointPart uses an axis outside the MeasurementSystem.", [rp.id])
    return None


@rule("OCL.logical.MeasurementSystem.referencePointPartsCoverAllAxes", "L35", "logical.MeasurementSystem", "error",
      "ocl", S84, "각 ReferencePoint의 part VTU 집합은 axis의 기본 VTU 집합과 같아야 합니다",
      "Each ReferencePoint's parts use the same set of VTUs as the axes", inv="referencePointPartsCoverAllAxes")
def l_ms_rpp_cover(ctx, el):
    ws = ctx.ws
    expected = bag(v for a in el.refs("measurementSystemAxis") if ws.get(a)
                   for v in ws.get(a).refs("defaultValueTypeUnit"))
    out = []
    for rp in el.children("referencePoint"):
        got = bag(rpp.ref("valueTypeUnit") for rpp in rp.children("referencePointPart"))
        if got != expected:
            out.append(Finding(f"ReferencePoint '{rp.label()}'의 VTU 구성이 axis의 기본 VTU와 다릅니다.",
                               f"ReferencePoint '{rp.label()}' VTUs differ from the axes' default VTUs.", [rp.id]))
    return out


@rule("OCL.logical.MeasurementSystem.hasSufficientReferencePoints", "L36", "logical.MeasurementSystem", "error", "ocl",
      S84, "ReferencePoint가 있다면 axis 개수 이상이어야 합니다",
      "If ReferencePoints exist, there are at least as many as axes", inv="hasSufficientReferencePoints")
def l_ms_rp_count(ctx, el):
    rps = el.children("referencePoint")
    return not rps or len(rps) >= len(el.refs("measurementSystemAxis"))


@rule("OCL.logical.ReferencePoint.noAmbiguousVTUReference", "L37", "logical.ReferencePoint", "error", "ocl", S84,
      "같은 VTU를 쓰는 ReferencePointPart들은 서로 다른(비어 있지 않은) axis를 가져야 합니다",
      "ReferencePointParts sharing a VTU refer to distinct non-null axes", inv="noAmbiguousVTUReference")
def l_rp_ambiguous(ctx, el):
    parts = el.children("referencePointPart")
    vtus = [p.ref("valueTypeUnit") for p in parts]
    multi = {v for v in vtus if vtus.count(v) > 1}
    sel = [p for p in parts if p.ref("valueTypeUnit") in multi]
    axes = [p.ref("axis") for p in sel]
    if all(a is not None for a in axes) and len(set(axes)) == len(axes):
        return None
    return False


def _meas_has_enum(ws, m) -> bool:
    for a in m.refs("measurementAxis"):
        ax = ws.get(a)
        if ax is None:
            continue
        for v in ax.refs("valueTypeUnit"):
            vtu = ws.get(v)
            vt = ws.get(vtu.ref("valueType")) if vtu else None
            if vt is not None and vt.type == "logical.Enumerated":
                return True
    return False


@rule("OCL.logical.Measurement.enumeratedMeasurementUsesEnumeratedMeasurementSystem", "L38", "logical.Measurement",
      "error", "ocl", S84, f"Enumerated Measurement는 '{ADS_MS}'를 써야 하고, 그 외는 쓰면 안 됩니다",
      "An enumerated Measurement is based on AbstractDiscreteSetMeasurementSystem (and only it)",
      inv="enumeratedMeasurementUsesEnumeratedMeasurementSystem")
def l_meas_enum_ms(ctx, el):
    ws = ctx.ws
    ms = ws.get(el.ref("measurementSystem"))
    if ms is None:
        return None
    if _meas_has_enum(ws, el):
        if ms.name != ADS_MS:
            return Finding(f"Enumerated VTU를 쓰므로 MeasurementSystem은 '{ADS_MS}'여야 합니다.",
                           f"Enumerated measurement must use '{ADS_MS}'.")
    elif ms.name == ADS_MS:
        return Finding(f"'{ADS_MS}'를 쓰는 Measurement는 MeasurementAxis에서 Enumerated VTU를 지정해야 합니다.",
                       f"Measurements on '{ADS_MS}' must override the axis VTU with an Enumerated VTU.")
    return None


@rule("OCL.logical.Measurement.measurementConsistentWithMeasurementSystem", "L39", "logical.Measurement", "error",
      "ocl", S84, "Measurement axis는 MeasurementSystem axis와 1:1 대응해야 합니다(Standard MS면 axis 없음)",
      "Measurement axes correspond one-to-one with the MeasurementSystem axes (none for standard MS)",
      inv="measurementConsistentWithMeasurementSystem")
def l_meas_ms(ctx, el):
    ws = ctx.ws
    ms = ws.get(el.ref("measurementSystem"))
    if ms is None:
        return None
    if ms.type == "logical.StandardMeasurementSystem":
        if el.refs("measurementAxis"):
            return Finding("StandardMeasurementSystem 기반 Measurement는 axis를 가질 수 없습니다.",
                           "A measurement on a StandardMeasurementSystem has no axes.")
        return None
    mine = bag(ws.get(a).ref("measurementSystemAxis") if ws.get(a) else None for a in el.refs("measurementAxis"))
    theirs = bag(ms.refs("measurementSystemAxis"))
    if mine == theirs:
        return None
    return Finding(f"MeasurementAxis {len(el.refs('measurementAxis'))}개가 '{ms.name}'의 axis "
                   f"{len(ms.refs('measurementSystemAxis'))}개와 1:1로 대응하지 않습니다.",
                   "Measurement axes do not match the MeasurementSystem axes one-to-one.", [ms.id])


@rule("OCL.logical.Measurement.noCyclesInMeasurements", "L40", "logical.Measurement", "error", "ocl", S84,
      "Measurement는 자기 자신을 MeasurementAttribute로 (간접적으로도) 사용할 수 없습니다",
      "A Measurement does not use itself as a MeasurementAttribute", inv="noCyclesInMeasurements")
def l_meas_cycle(ctx, el):
    ws = ctx.ws
    seen: set[str] = set()
    stack = [a.ref("type") for a in el.children("attribute")]
    while stack:
        mid = stack.pop()
        if not mid or mid in seen:
            continue
        if mid == el.id:
            return False
        seen.add(mid)
        m = ws.get(mid)
        if m is not None:
            stack.extend(a.ref("type") for a in m.children("attribute"))
    return None


@rule("OCL.logical.Measurement.measurementAttributesHaveUniqueRolenames", "L41", "logical.Measurement", "error",
      "ocl", S84, "MeasurementAttribute rolename은 유일해야 합니다", "A Measurement's attributes have unique rolenames",
      inv="measurementAttributesHaveUniqueRolenames")
def l_meas_attr_unique(ctx, el):
    rns = [a.attrs.get("rolename", "") for a in el.children("attribute")]
    return len(rns) == len(set(rns))


# =====================================================================================
# Platform data types
# =====================================================================================

@rule("OCL.platform.PlatformDataType.vtuRealizedByPrimitive", "P29", "platform.PlatformDataType", "error", "ocl",
      S85, "ValueTypeUnit은 Primitive로만 realize할 수 있습니다", "A ValueTypeUnit is realized by a Primitive",
      inv="vtuRealizedByPrimitive")
def p_vtu_primitive(ctx, el):
    rz = ctx.ws.get(el.ref("realizes"))
    if rz is not None and rz.type == "logical.ValueTypeUnit" and not el.is_kind("platform.Primitive"):
        return False
    return None


@rule("OCL.platform.PlatformDataType.collectionRealizesStandardMeasurement", "P30", "platform.PlatformDataType",
      "error", "ocl", S85, "Array/Sequence는 StandardMeasurementSystem 기반 Measurement만 realize할 수 있습니다",
      "An Array or Sequence realizes a Measurement based on a StandardMeasurementSystem",
      inv="collectionRealizesStandardMeasurement")
def p_collection_std(ctx, el):
    if el.type not in ("platform.Sequence", "platform.Array"):
        return None
    rz = ctx.ws.get(el.ref("realizes"))
    if rz is not None and rz.type == "logical.Measurement" and is_standard_measurement(ctx.ws, rz):
        return None
    return False


def _members_realize(ws, struct):
    return [(ws.get(m.ref("type")).ref("realizes") if ws.get(m.ref("type")) else None) for m in struct.children("member")
            if not m.ref("realizes")]


@rule("OCL.platform.PlatformDataType.platformDataTypeConsistentlyRealizesMeasurementAxis", "P31",
      "platform.PlatformDataType", "error", "ocl", S85,
      "MeasurementAxis: VTU 1개면 Primitive, 여러 개면 VTU당 member 1개인 Struct로 realize해야 합니다",
      "A MeasurementAxis is realized by a Primitive (one VTU) or a Struct with one member per VTU",
      inv="platformDataTypeConsistentlyRealizesMeasurementAxis")
def p_axis_realization(ctx, el):
    ws = ctx.ws
    rz = ws.get(el.ref("realizes"))
    if rz is None or rz.type != "logical.MeasurementAxis":
        return None
    vtus = axis_vtus(ws, rz)
    if len(vtus) == 1:
        if el.is_kind("platform.Primitive"):
            return None
        return Finding("VTU가 1개인 MeasurementAxis는 Primitive로 realize해야 합니다.",
                       "A single-VTU MeasurementAxis is realized by a Primitive.")
    if el.type != "platform.Struct":
        return Finding(f"VTU가 {len(vtus)}개인 MeasurementAxis는 Struct로 realize해야 합니다.",
                       "A multi-VTU MeasurementAxis is realized by a Struct.")
    got = [ws.get(m.ref("type")).ref("realizes") if ws.get(m.ref("type")) else None for m in el.children("member")]
    if bag(got) == bag(vtus):
        return None
    return Finding("Struct member들이 axis의 VTU를 1:1로 realize하지 않습니다.", "Struct members do not realize the axis VTUs 1:1.")


@rule("OCL.platform.PlatformDataType.platformDataTypeConsistentlyRealizesMeasurement", "P32",
      "platform.PlatformDataType", "error", "ocl", S85,
      "Measurement 구조(axis·VTU·attribute)에 맞는 Primitive/Struct로 realize해야 합니다 (Vol3 Table 4)",
      "A Measurement is realized consistently with its axes/VTUs/attributes",
      inv="platformDataTypeConsistentlyRealizesMeasurement")
def p_meas_realization(ctx, el):
    ws = ctx.ws
    m = ws.get(el.ref("realizes"))
    if m is None or m.type != "logical.Measurement" or is_standard_measurement(ws, m):
        return None
    axes = [ws.get(a) for a in m.refs("measurementAxis")]
    axes = [a for a in axes if a is not None]
    n_vtu = sum(len(axis_vtus(ws, a)) for a in axes)
    n_attr = len(m.children("attribute"))
    if n_vtu == 1 and n_attr == 0:
        if el.is_kind("platform.Primitive"):
            return None
        return Finding("MeasurementAxis 1개·VTU 1개·attribute 없는 Measurement는 Primitive로 realize해야 합니다 (Table 4 #6).",
                       "Single axis / single VTU / no attributes ⇒ Primitive.")
    if el.type != "platform.Struct":
        return Finding("이 Measurement는 Struct로 realize해야 합니다 (Table 4 #7/#8/#11).",
                       "This Measurement must be realized by a Struct.")
    got = bag(_members_realize(ws, el))
    if len(axes) == 1 and n_attr == 0:
        exp = bag(axis_vtus(ws, axes[0]))
        if got == exp:
            return None
        return Finding("단일 MeasurementAxis·다중 VTU Measurement: VTU당 StructMember 1개가 그 VTU를 realize해야 합니다 (Table 4 #7).",
                       "Single axis / multiple VTUs ⇒ one member per VTU.")
    exp = bag(a.id for a in axes)
    if got == exp:
        return None
    return Finding("MeasurementAxis마다 StructMember 1개가 그 MeasurementAxis를 realize해야 합니다 (Table 4 #8).",
                   "One StructMember per MeasurementAxis is required.")


@rule("OCL.platform.Struct.structMembersConsistentlyRealizeMeasurementAttributes", "P33", "platform.Struct", "error",
      "ocl", S85, "MeasurementAttribute마다 StructMember 1개가 realize해야 합니다",
      "Each MeasurementAttribute is realized by exactly one StructMember",
      inv="structMembersConsistentlyRealizeMeasurementAttributes")
def p_struct_attrs(ctx, el):
    ws = ctx.ws
    m = ws.get(el.ref("realizes"))
    if m is None or m.type != "logical.Measurement":
        return None
    got = bag(mb.ref("realizes") for mb in el.children("member") if mb.ref("realizes"))
    return got == bag(a.id for a in m.children("attribute"))


@rule("OCL.platform.StructMember.typeConsistentWithRealization", "P34", "platform.StructMember", "error", "ocl", S85,
      "MeasurementAttribute를 realize하는 member의 type은 그 attribute type을 realize해야 합니다",
      "A StructMember's type is consistent with its realization's type", inv="typeConsistentWithRealization")
def p_member_type(ctx, el):
    ws = ctx.ws
    rz = ws.get(el.ref("realizes"))
    if rz is None:
        return None
    t = ws.get(el.ref("type"))
    return t is not None and t.ref("realizes") == rz.ref("type")


@rule("OCL.platform.StructMember.composedNumberHasPrecisionSet", "P35", "platform.StructMember", "error", "ocl", S85,
      "Number type StructMember는 precision > 0 이어야 합니다", "A StructMember whose type is a Number has precision > 0",
      inv="composedNumberHasPrecisionSet")
def p_member_precision(ctx, el):
    t = ctx.ws.get(el.ref("type"))
    if t is None or not t.is_kind("platform.Number"):
        return None
    p = el.get_float("precision")
    if p is not None and p > 0:
        return None
    default = "1" if t.is_kind("platform.Integer") else str(ctx.settings.get("precision.real", 0.001))
    return Finding("Number type member에는 precision(>0)이 필요합니다.", "Numeric member requires precision > 0.",
                   fix=_fix_update(el.id, {"precision": default}, f"precision={default}", f"precision={default}"))


_ = metamodel  # keep import (used by tooling)
