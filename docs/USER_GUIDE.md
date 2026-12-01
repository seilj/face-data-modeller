# 사용자 가이드

화면 문구는 한국어이고, 표준 문서(UDDL 1.1, FACE TS Vol.3)의 용어는 원문 그대로 씁니다. 레벨 색은 CDM 파랑, LDM 초록, PDM 노랑입니다.

## 화면 구성

- **왼쪽 (모델)**
  - **Entities**: 모델링 중인 Conceptual Entity와 Association 목록입니다. 오른쪽의 작은 막대 세 개는 CDM·LDM·PDM realization이 있는지를 보여 줍니다.
  - **Packages**: 나머지 요소(직접 만든 Observable, Measurement, PlatformDataType, Query 등)가 있는 트리입니다. 기본으로 접혀 있습니다.
  - **SDM**: SDM을 원래 package 구조 그대로 둘러봅니다(읽기 전용).
- **가운데**: Realization 뷰(기본)와 Diagram입니다.
- **오른쪽 (속성)**: 선택한 요소의 모든 attribute와 reference를 봅니다. 요소를 선택하면 자동으로 열리고, X로 닫을 수 있습니다(다음에 선택하면 다시 열림).
- **아래 (문제)**: 기본으로 접힌 막대입니다. 각 문제는 Realization 뷰의 해당 Characteristic 옆에도 바로 표시됩니다.

## Realization 뷰

Entity 하나의 CDM, LDM, PDM을 세 열로 나란히 놓습니다. LDM과 PDM의 Characteristic은 자신이 realize하는 상위 Characteristic과 같은 행에 놓입니다.

| 하고 싶은 일 | 방법 |
|---|---|
| Characteristic 추가 | 열 머리글의 **+ Characteristic**. 레벨마다 따로 추가합니다. |
| rolename / multiplicity 변경 | 셀의 이름이나 `1..1`을 클릭해 바로 고치고 Enter. 영문 identifier 규칙과 Entity 안 중복은 입력하는 동안 검사하며, 잘못된 값은 저장하지 않습니다(Esc로 되돌림). |
| Entity name 변경 | 열 머리글의 큰 이름을 클릭해 고칩니다. 레벨마다 다른 이름을 써도 됩니다. |
| type 변경 | 셀의 type 칩을 클릭하면 SDM 트리 picker가 열립니다. 하위 레벨이 이 Characteristic을 realize하고 있으면 하위 type도 맞출지 묻습니다. |
| 하위 레벨에서 realize | 빈 셀의 **+ realize**. LDM에서는 Observable을 realize하는 Measurement가 미리 골라져 있어 Enter만 누르면 됩니다. PDM에서는 Vol.3 Table 4 규칙의 자동 생성이 기본입니다. |
| 같은 Characteristic을 다른 Measurement로 한 번 더 realize | LDM 셀에 마우스를 올리면 나오는 **+** (Vol.3 Fig.24, 예: speed와 speedMach) |
| 하위 레벨에서 의도적으로 생략 | 빈 셀의 **down-select**. 이유를 남길 수 있고 "down-selection 해제"로 되돌립니다. |
| 삭제 | 셀에 마우스를 올리면 나오는 휴지통, 또는 셀을 선택하고 Delete 키. 하위 레벨이 realize하고 있으면 **하위까지 함께 삭제**와 **이것만 삭제** 중에서 고릅니다. |
| LDM/PDM Entity 만들기 | 비어 있는 열의 **LDM 만들기**(모든 Characteristic을 기본값으로 realize), **LDM·PDM 함께**, **빈 Entity**(하나씩 추가) |
| 남은 것 채우기 | 열 머리글의 **나머지 n개 realize** |

"이것만 삭제"를 고르면 하위 Characteristic의 realizes가 비어 오류로 표시되고, 표 아래쪽에 "realize할 … Characteristic이 없습니다" 행으로 남습니다. LDM/PDM의 realizes는 multiplicity가 1이라서 그 Characteristic을 지우거나 다른 상위 Characteristic을 realize하도록 고쳐야 합니다.

## type picker (SDM 트리)

type을 고르는 곳은 모두 같은 트리 picker를 씁니다.
- 위쪽에 이 프로젝트의 요소, 아래쪽에 SDM이 원래 package 구조 그대로 나옵니다. 하위 package가 하나뿐인 경로는 `A / B`처럼 한 줄로 줄여 보여 줍니다.
- 검색어를 넣으면 일치하는 요소와 그 상위 경로만 남습니다.
- 규칙상 고를 수 없는 type은 나오지 않습니다. 예를 들어 LDM Characteristic에는 상위 Observable을 realize하는 Measurement만 나옵니다.
- 키보드는 ↑/↓로 이동, →/←로 펼치기·접기, Enter로 선택합니다.
- Measurement를 고르면 MeasurementSystem, MeasurementAxis, ValueTypeUnit(Unit·ValueType), PDM 형태(Primitive/Struct/Sequence)를 미리 보여 줍니다.
- 알맞은 Measurement가 없으면 **새 Measurement**로 만듭니다. 이 마법사의 Observable, MeasurementSystem, ValueTypeUnit 선택도 같은 트리 picker를 씁니다.

## 기본 흐름

1. 홈에서 **새 프로젝트**를 만듭니다. 모델 종류(DSDM/USM)와 SDM을 고릅니다.
2. 왼쪽 **Entities**의 + 또는 빈 화면의 **Entity**로 Entity를 만듭니다. name은 영문 identifier여야 하고, 한글 설명은 description에 적습니다. `identifier` Characteristic은 자동으로 추가됩니다(설정에서 끌 수 있음).
3. CDM 열의 **+ Characteristic**으로 Observable이나 다른 Entity를 type으로 고르고 rolename을 정합니다.
4. LDM 열의 **LDM 만들기**나 **빈 Entity**로 시작해 Characteristic을 하나씩 realize합니다. PDM도 같은 방식입니다.
5. 상단의 상태가 "규칙 위반 없음"이 되면 **내보내기**를 누릅니다. 권장 모드는 "모델 + 참조한 SDM 요소"입니다. 오류가 있으면 내보내기가 막히고, "오류가 있어도 내보내기"를 체크하면 강제로 내보낼 수 있습니다.

## Association과 Participant

**만들기**: Entities의 + → Association, 또는 Diagram에서 두 Entity를 연결한 뒤 "새 Association"을 고릅니다. 대화상자에서 Participant를 한 행씩 정합니다(2개 이상 필요).

| 항목 | 의미 (UDDL 5.3.11, Vol.3 Glossary) |
|---|---|
| type | 참여하는 Entity(Association도 가능) |
| rolename | Association 안에서의 이름. type 이름으로 자동 제안됩니다. |
| multiplicity | Association 하나에 그 type이 몇 개 참여하는지 (예: 엔진 장착 1건에 Engine 1..2) |
| source multiplicity | type의 인스턴스 하나가 이 Association에 몇 번 참여할 수 있는지 (예: AirVehicle 하나에 장착 0..*) |
| path | 특정 Characteristic만 가리킬 때. 만든 뒤 Participant 셀의 `path +`로 CharacteristicPathNode나 ParticipantPathNode를 차례로 고릅니다. |

Realization 뷰에서는 Participant 셀의 `source` 칸에서 source multiplicity를 바로 고칩니다. Association의 Participant가 2개 미만이면 + Characteristic이 Participant 추가로 열립니다.

## Diagram에서 연결하기

노드에 마우스를 올리면 오른쪽에 ● 핸들이 나타납니다. 이것을 끌어 다른 노드에 놓으면 그 레벨에서 만들 수 있는 것만 메뉴로 보여 줍니다.

| 레벨 | 메뉴 |
|---|---|
| CDM | Composition 추가(rolename·multiplicity 입력), Association에 Participant 추가, 두 Entity로 새 Association, specializes(같은 metaclass끼리) |
| LDM / PDM | `realize <rolename>`: 상위 레벨에서 이 두 Entity 사이에 있는 Characteristic 중 아직 realize하지 않은 것 |

Association은 육각형으로, Participant 엣지는 점선으로 그리고 `rolename [multiplicity]`를 붙입니다. 엣지를 클릭하면 그 Characteristic이 선택되고 Delete 키로 지울 수 있습니다. CDM Diagram 왼쪽 위의 + Entity / + Association으로 바로 추가할 수 있습니다.

## Query

Packages 트리의 package `+` → Query로 만들고 속성 패널의 specification에 UDDL Query를 적은 뒤 **Query 검사**를 누릅니다. 키워드는 전부 대문자이거나 전부 소문자여야 합니다(`Select`는 오류).

## AI 초안

**Entity 하나**: 새 Entity를 만들 때 description을 적고 "description으로 AI 초안 만들기"에서 범위(CDM / CDM+LDM / CDM+LDM+PDM)를 고르면, 만든 직후 그 Entity의 Characteristic 초안을 생성합니다. 항목을 확인하고 **선택 항목 적용**을 누르면 고른 범위까지 LDM과 PDM도 realize합니다. 이미 있는 Entity는 Realization 뷰의 ⋯ → "description으로 AI 초안…"으로 실행합니다. 이미 있는 rolename이나 같은 type은 건너뛰고, LDM/PDM이 이미 있으면 빠진 것만 채웁니다.

**여러 Entity**: 상단 **AI 초안** → 모델링할 대상을 한국어로 설명 → **초안 생성**. 근거 수집, 생성, 규칙 검증, 위반 시 수정 요청까지 진행 상황이 보입니다. Entity, Characteristic, participant를 항목별로 체크·해제하고 name을 고친 뒤 **선택 항목 적용**을 누릅니다. 적용 결과는 Ctrl+Z로 되돌릴 수 있습니다.

## 단축키

| 키 | 동작 |
|---|---|
| Ctrl+Z / Ctrl+Y | 실행 취소 / 다시 실행 |
| Ctrl+K | 요소 찾기·명령 |
| Delete | 선택한 Characteristic 삭제 (cascade 확인) |
| Enter / Esc (입력 중) | 저장 / 되돌리기 |
| Diagram: 휠 / 배경 드래그 / 노드 드래그 / 더블클릭 | 확대·축소 / 이동 / 배치 저장 / Realization 뷰 열기 |

## 기존 모델 가져오기

홈의 **.face 가져오기**로 기존 USM/DSDM을 엽니다. SDM과 같은 xmi:id를 가진 요소는 SDM 참조로 연결되고, 해석하지 못한 XML(UoP 모델 등)은 그대로 보존되어 다시 내보낼 때 함께 나갑니다.
