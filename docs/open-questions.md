# Open questions — 표준이 모호하거나 문서 사이에 차이가 있는 지점

원칙: 표준 우선순위는 UDDL Ch.7(EMOF) > Ch.8(OCL) > Ch.5 > SDM 실측 > Vol.3 가이드입니다. 모호하면 가장 엄격한 해석으로 구현하고 여기에 기록합니다. "확인 필요" 항목은 FACE CTS나 공식 샘플로 교차 검증할 대상입니다.

| # | 주제 | 관찰 | 선택한 해석 | 상태 |
|---|---|---|---|---|
| 1 | `xmi:id` 형식 | UDDL Ch.4 #2는 "unique UUID as the ID"를 요구합니다. SDM 3.1.10에는 접두어 붙은 id(`EAID_…`, `SDM_…`)와 함께 순수 UUID id(`835212b9-95e3-…`)도 있습니다. | 신규 요소는 순수 uuid4 문자열을 씁니다. 기존 id는 그대로 보존합니다. | SDM 실측으로 근거 확보 |
| 2 | Entity·Composition·Association·Participant·PathNode·Query의 직렬화 | SDM에는 이 요소들의 예시가 없습니다. | EMOF `isComposite` 규칙을 따릅니다. 포함 관계는 feature 이름의 중첩 요소, 참조는 속성(다중값은 공백 구분)입니다. 예: `<composition xmi:type="conceptual:Composition" … type="…" realizes="…"/>` | **확인 필요 (CTS)** |
| 3 | 다중값 원시 속성 (`equation` 1..*) | SDM에 예시가 없습니다. | EMF 기본값인 반복 하위 요소 `<equation>…</equation>`로 씁니다. | 확인 필요 |
| 4 | 생략된 Integer/Float/Boolean 속성 | SDM의 `IntegerRangeConstraint`, `RealRangeConstraint` 6개는 값이 0인 `lowerBound`를 생략합니다(EMF 기본값 생략 관례). | 생략은 암묵적 기본값(0/0.0/false)으로 해석합니다. 필수 String만 누락을 오류로 봅니다. 도구가 새로 쓸 때는 기본값도 명시합니다. | SDM 실측으로 근거 확보 |
| 5 | `characteristicsHaveUniqueRolenames` | OCL은 `isUnique(rolename)`, 즉 속성값을 비교합니다. Participant의 rolename이 비어 있고 path로 투영되는 경우, 두 participant가 모두 빈 값이면 "중복"이 됩니다. | OCL 문자 그대로(엄격) 구현합니다. 도구가 만드는 participant는 항상 rolename을 명시합니다. | 결정 |
| 6 | `multiplicityConsistentWithRealization`의 상한 | OCL 식에서 realize 대상 상한이 유한하면 `self.upperBound <= realizes.upperBound`입니다. 그래서 `-1`(무제한)도 통과합니다(-1 ≤ 1). 주석은 "at least as restrictive"를 요구합니다. | OCL 식은 그대로 두고(L14/P14), 주석 의도를 어기는 경우를 경고 규칙 **G09**로 따로 알립니다. | 결정, 확인 필요 |
| 7 | Conceptual Entity의 Identifier Observable 필수 여부 | Vol.3 용어집("Association")에만 나오고 UDDL OCL에는 없습니다. | 경고 규칙 **G03**(설정에서 끌 수 있음)으로 구현하고, 새 Entity에 `identifier` 특성을 자동 추가하는 옵션을 둡니다. | 확인 필요 |
| 8 | CCB 관리 대상 타입의 범위 | Vol.3는 Observable, BasisEntity, MeasurementSystem 등을 예로 듭니다. | Observable, BasisEntity, Domain, Unit, ValueType, CoordinateSystem(+Axis), MeasurementSystem(+Axis), StandardMeasurementSystem, Landmark, ReferencePoint, Conversion을 사용자가 만들면 정보 규칙 **G05**와 "CCB 필요" 배지를 붙입니다. Measurement와 VTU는 제외합니다. | **확인 필요 (SDM Governance Plan)** |
| 9 | Export에 포함할 SDM 범위 | USM은 "published SDM을 사용"하고 "SDM과 정렬"해야 합니다. 파일에 SDM 전체가 필요한지는 문서로 확정되지 않습니다. | 기본값은 사용자 모델 + 참조한 SDM 요소의 폐포(closure)이며, 원본 id·이름·설명·패키지 경로를 그대로 둡니다. "전체 SDM" 모드도 제공합니다. | 확인 필요 (CTS) |
| 10 | Export 파일에서 SDM 패키지의 위치 | FACE 3.1 `ArchitectureModel.dm`의 다중도를 UDDL에서 확인할 수 없습니다. | `dm` 하나 아래에 사용자 패키지와 SDM 최상위 패키지(원본 id)를 형제로 둡니다. DataModel 직속 이름 유일성(DM03)을 지키도록 사용자 패키지 이름에 `<프로젝트>_Conceptual` 같은 접미어를 붙입니다. | 확인 필요 |
| 11 | OCL `closure`의 시작 요소 포함 여부 | `self->closure(specializes)`가 self를 포함하는지 OCL 2.4 본문이 모호합니다. | 포함으로 해석합니다(Eclipse OCL 동작). 포함하지 않으면 `getAllCharacteristics`가 자기 특성을 빠뜨리므로 이 해석이 유일하게 일관됩니다. | 결정 |
| 12 | Vol.3의 FACE 3.0 서술 | `IDLStruct`, `IDLComposition` 등 3.0 명칭이 섞여 있습니다. | UDDL 1.1 메타클래스(`Struct`, `StructMember`)만 사용합니다. 3.0 타입을 읽으면 보존(passthrough)하고 MM06 경고를 냅니다. | 결정 |
| 13 | Query 제약(§6.2) 구현 범위 | 제약이 매우 상세합니다(서브쿼리의 외부 참조 우선순위 등). | EBNF 전체 문법(키워드 대/소문자, 연산자, 서브쿼리, 열거 리터럴)을 파싱합니다. 의미 검사는 Entity 이름 유일성, 별칭·특성 해석(정확히 하나), JOIN 특성 타입, 개념 레벨 열거 리터럴 금지, 열거 label 존재, 서브쿼리 ORDER BY 금지까지입니다. "where 절에 선택된 Entity의 특성이 최소 하나" 같은 도달성 규칙은 아직 구현하지 않았습니다. | 부분 구현 |
| 14 | 개념 이름 유일성과 SDM | 개념 Element 이름은 SDM을 포함한 전체에서 유일해야 합니다. | 사용자 Entity를 `Speed`처럼 SDM Observable과 같은 이름으로 만들면 C01 오류가 납니다. AI 제안은 충돌하면 이름에 `Entity` 접미어를 붙여 보정합니다. | 결정 |
| 15 | 플랫폼 기본값 | 표준은 precision 값이나 Primitive 선택을 정하지 않습니다. | Real 계열은 Double(precision 0.001), Integer는 Long, Natural은 ULong, String은 String(FixedLengthStringConstraint가 있으면 CharArray), Enumerated는 Enumeration으로 합니다. 모두 설정이나 슬라이스에서 바꿀 수 있습니다. | 도구 기본값 (근거 없음) |
| 16 | 단일 Observable / Entity Uniqueness | Vol.3 §5.6은 CTS의 선택 제약이라고 합니다. | 경고 규칙 G01/G02로 두고 기본으로 켭니다. 설정에서 끌 수 있습니다. | 결정 |
| 17 | 개발 환경의 FastAPI | 개발 샌드박스에는 FastAPI가 없고 네트워크도 막혀 있었습니다. | HTTP 계층은 Starlette 기반 테스트 전용 shim(`tests/support/fastapi_shim`)으로 검증했습니다. 실제 실행은 `pyproject.toml`의 진짜 FastAPI를 씁니다. 첫 설치 후 `uv run pytest`를 한 번 돌려 실제 FastAPI로 재확인하세요. | **사용자 환경에서 확인 필요** |
| 18 | 레벨 간 rolename 일치 여부 | UDDL 1.1에는 LDM/PDM Characteristic의 rolename이 realize 대상과 같아야 한다는 제약이 없습니다. 있는 것은 `characteristicsHaveUniqueRolenames`(Entity 안 유일)와 `rolenameIsValidIdentifier`뿐입니다. | 레벨마다 rolename을 독립적으로 편집할 수 있게 했습니다. 새로 realize할 때만 상위 rolename을 기본값으로 제안합니다. | 결정 (UDDL 5.4, Ch.8 근거) |
| 19 | 하위 레벨 Characteristic의 realizes | UDDL 5.4 표에서 logical/platform Composition·Participant의 `realizes` multiplicity는 1입니다. | LDM/PDM에서 Characteristic을 추가할 때는 realize할 상위 Characteristic을 반드시 고르게 했습니다. 상위만 삭제하면("이것만 삭제") 하위는 realizes가 빈 orphan으로 남고 MM03 오류로 표시됩니다. 기본 권장은 cascade 삭제입니다. | 결정 |
| 20 | type 변경과 하위 레벨 | 상위 type을 바꾸면 하위 type이 `typeConsistentWithRealization`을 어기게 됩니다. | 하위 Characteristic이 있으면 하위 type도 맞출지 묻습니다. 맞추면 LDM은 새 Observable의 기본 Measurement, PDM은 Table 4 type으로 바꾸고 rolename은 유지합니다. 전체가 한 번에 실행 취소됩니다. | 결정 |
| 21 | 용어 표기 | 사용자 요구: 표준 문서 용어를 번역하지 않음. | UI·규칙 메시지·리포트는 한국어 문장 안에 표준 용어를 원문으로 씁니다(Entity, Characteristic, Observable, Measurement, realizes, specializes, rolename, multiplicity, precision, down-selection, CDM/LDM/PDM 등). "요소", "모델", "패키지 구조" 같은 일반어는 한국어로 둡니다. | 결정 |
| 22 | Diagram 연결의 specializes 범위 | UDDL은 Entity와 Association이 모두 `specializes Entity`를 갖지만, 서로 다른 metaclass 사이의 specialization이 의미 있는지는 명시하지 않습니다. | Diagram 연결 메뉴는 Entity→Entity, Association→Association만 제시합니다(순환은 제외). 속성 패널에서 직접 지정하는 것은 막지 않고 검증 규칙에 맡깁니다. | 결정 (보수적) |
| 23 | Participant 기본 multiplicity | 표준 기본값이 없습니다. | multiplicity 1..1, source multiplicity 0..*를 기본으로 제안합니다(AI 초안과 동일). | 도구 기본값 |

