"""Generate docs/spec-digest.md (metamodel tables) and docs/rule-catalog.md from code.

    python tools/gen_docs.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from facemodeler.metamodel import metamodel  # noqa: E402
from facemodeler.rules import RULES  # noqa: E402


def mult(f):
    return f"{f.lower}..{'*' if f.upper == -1 else f.upper}"


def spec_digest() -> str:
    mm = metamodel()
    out = ["# UDDL 1.1 메타모델 요약 (자동 생성)", "",
           "출처: UDDL 1.1 Ch.7 EMOF를 그대로 추출한 `src/facemodeler/metamodel/uddl11_emof.xmi`. "
           "도구의 메타모델은 이 파일을 런타임에 읽으므로 이 표와 코드가 항상 일치합니다.", "",
           f"- 메타클래스: UDDL {sum(1 for c in mm.classes.values() if c.package != 'face')}개 + FACE 루트 `face.ArchitectureModel` 1개",
           "- 표기: kind = attribute(원시값) / reference(xmi:id 참조, 다중값은 공백 구분) / containment(중첩 요소)", ""]
    for pkg in ("datamodel", "conceptual", "logical", "platform"):
        out += [f"## {pkg}", ""]
        for c in sorted((c for c in mm.classes.values() if c.package == pkg), key=lambda c: c.name):
            sup = ", ".join(s.split(".")[-1] for s in c.supers) or "—"
            out.append(f"### {c.name}{' *(abstract)*' if c.abstract else ''}")
            out.append(f"`{c.xmi_type}` · super: {sup}")
            own = c.own_features
            if own:
                out += ["", "| feature | kind | type | mult | default |", "|---|---|---|---|---|"]
                for f in own:
                    kind = "attribute" if f.is_primitive else ("containment" if f.composite else "reference")
                    out.append(f"| {f.name} | {kind} | {f.type} | {mult(f)} | {f.default if f.default is not None else ''} |")
            out.append("")
    return "\n".join(out) + "\n"


def rule_catalog() -> str:
    out = ["# 규칙 카탈로그 (자동 생성)", "",
           f"총 {len(RULES)}개 규칙. OCL 규칙은 UDDL 1.1 Ch.8의 `inv` 103개와 1:1로 대응합니다 "
           "(구현: `src/facemodeler/rules/ocl.py`). 구조(MM) 규칙은 Ch.7 EMOF 적합성, G 규칙은 FACE RIG Vol.3 가이드, "
           "Q 규칙은 Ch.6 Query 문법·제약입니다.", "",
           "SDM 3.1.10 전체(2,530개 요소)에 모든 규칙을 적용한 자기 검증 결과: 위반 0건 (`tests/test_rules.py`).", ""]
    groups = [("structure", "구조 (메타모델 적합성)"), ("ocl", "OCL 불변식 (UDDL 1.1 Ch.8)"), ("query", "Query (Ch.6)"),
              ("guidance", "가이드 (FACE RIG Vol.3)"), ("governance", "거버넌스")]
    for cat, title in groups:
        rs = [r for r in RULES if r.category == cat]
        if not rs:
            continue
        out += [f"## {title} — {len(rs)}개", "", "| 코드 | context | inv / id | 심각도 | 근거 | 설명 | 설정 |", "|---|---|---|---|---|---|---|"]
        for r in rs:
            out.append(f"| {r.code} | {r.context} | {r.inv or r.id} | {r.severity} | {r.source} | {r.ko} | {r.setting or ''} |")
        out.append("")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "spec-digest.md").write_text(spec_digest(), encoding="utf-8")
    (ROOT / "docs" / "rule-catalog.md").write_text(rule_catalog(), encoding="utf-8")
    print("docs/spec-digest.md, docs/rule-catalog.md written")
