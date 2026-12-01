# 변경 이력

## 0.2.1

**속성 패널**
- 요소를 선택하면 닫혀 있던 속성 패널이 열리고 그 요소를 보여 줍니다. Realization 뷰에서 Characteristic의 입력칸을 클릭하거나 Tab으로 들어가는 것도 선택으로 봅니다.

**Diagram**
- Association을 육각형으로 그립니다. Participant는 "◦"로 표시하고, 엣지에 rolename과 multiplicity를 붙입니다.
- 노드 오른쪽의 ● 핸들을 다른 노드로 끌어 놓으면, 그 레벨에서 표준이 허용하는 관계만 메뉴로 보여 줍니다.
  - CDM: Composition 추가, Association에 Participant 추가, 두 Entity로 새 Association 만들기, specializes(같은 metaclass끼리, 순환 제외).
  - LDM/PDM: 아직 realize하지 않은 상위 Characteristic 중 type이 맞는 것의 realize.
- 엣지를 클릭하면 해당 Characteristic이 선택되고, Delete 키로 지울 수 있습니다(cascade 확인).
- CDM Diagram에서 Entity와 Association을 바로 추가할 수 있습니다.

**Association**
- 생성 대화상자를 새로 만들었습니다.
  - Participant를 2개 이상 받습니다(hasAtLeastTwoParticipants).
  - 각 Participant의 type, rolename, multiplicity, source multiplicity를 한 번에 정합니다.
  - rolename 중복과 형식은 입력하는 동안 검사합니다.
- Realization 뷰의 Participant 셀에서 source multiplicity를 바로 편집합니다. Participant가 2개 미만이면 + Characteristic이 Participant 추가로 열립니다.

**AI**
- 새 Entity를 만들 때 description이 있으면 AI 초안 범위를 고를 수 있습니다(사용 안 함 / CDM / CDM+LDM / CDM+LDM+PDM).
  - 만든 직후 그 Entity를 대상으로 Characteristic 초안을 생성합니다.
  - 항목별로 확인한 뒤 적용하고, 고른 범위까지 LDM/PDM을 realize합니다.
- 이미 있는 Entity도 Realization 뷰의 ⋯ 메뉴에서 같은 초안을 실행할 수 있습니다.
- 이미 있는 rolename이나 같은 type의 Characteristic은 중복으로 추가하지 않습니다.
- 대상 Entity의 LDM/PDM이 이미 있으면 새로 만들지 않고 빠진 Characteristic만 채웁니다.

## 0.2.0

**모델링 화면**
- Realization 뷰(CDM | LDM | PDM)를 새로 만들었습니다.
  - 레벨마다 Characteristic을 독립적으로 추가하고 삭제합니다.
  - rolename, multiplicity, precision, Entity name, description을 그 자리에서 편집합니다.
  - 하위 Characteristic은 realize하는 상위 Characteristic 옆에 정렬됩니다.
  - realize 대상을 잃은 Characteristic(orphan)과 down-selection을 표시합니다.
- 삭제 시 하위 레벨에서 realize하는 요소를 보여 주고, cascade 삭제와 단독 삭제 중에서 고르게 합니다. Entity 삭제에도 같은 확인을 거칩니다.
- type 변경 시 하위 레벨 type을 함께 맞출지 묻습니다(retype). 여러 레벨에 걸친 변경도 한 번에 실행 취소됩니다.
- SDM 트리 picker를 추가했습니다.
  - SDM의 package 계층을 유지하고, 검색 결과도 상위 경로와 함께 보여 줍니다.
  - Measurement 상세를 미리 보여 줍니다.
  - 새 Measurement 마법사에도 같은 picker를 씁니다.
- LDM/PDM에서는 Characteristic 단위로 realize할 수 있습니다. PDM에서 type을 지정하지 않으면 Vol.3 Table 4 규칙으로 PlatformDataType을 자동으로 만듭니다.

**표현과 정리**
- 화면, 규칙 메시지, 검증 리포트에서 표준 용어를 번역하지 않고 원문을 씁니다(Characteristic, multiplicity, type, Enumerated, identifier …). AI가 쓰는 한국어 description에도 같은 원칙을 적용합니다.
- 레벨 색을 CDM 파랑, LDM 초록, PDM 노랑으로 바꿨습니다. 노랑 위 글자는 대비용 짙은 색을 쓰고, 포커스와 선택은 레벨과 겹치지 않는 보라색입니다.
- 화면을 정돈했습니다.
  - Entity 중심의 탐색기로 바꿨습니다.
  - 속성 패널과 문제 패널은 기본으로 접어 둡니다.
  - 상단바를 간소화했습니다(테마·언어는 설정으로 이동).
  - 홈 화면을 간결하게 줄였습니다.
  - 인스펙터의 중복 Characteristic 편집기를 제거했습니다.
- 쓰임이 모호하던 AI "문제 설명"과 "모델 리뷰"를 제거했습니다. AI는 CDM 초안 작성과 description 작성에 집중합니다.
- 내보낸 파일 이름에 한글 프로젝트명을 그대로 씁니다(RFC 6266 `filename*`).

## 0.1.1

- Windows 레지스트리가 `.js`를 `text/plain`으로 등록한 PC에서 화면이 비던 문제를 고쳤습니다.
  - MIME 타입을 고정했습니다.
  - UI 경로에 내용 해시를 붙여 예전 캐시를 쓰지 않습니다.
  - 화면 로딩이 실패하면 안내를 보여 줍니다.

## 0.1.0

- 첫 버전.
