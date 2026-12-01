# FACE 데이터 모델러

Open UDDL 1.1 문법으로 FACE 데이터 모델(CDM·LDM·PDM)을 한 흐름으로 만들고 `.face`(XMI) 파일로 내보내는 로컬 웹 도구입니다. 인터넷 없이 Windows + Python 3.13에서 동작하고, 로컬 Ollama가 있으면 자연어 설명으로 CDM 초안을 만들어 줍니다.

화면 문구는 한국어지만 표준 문서의 용어(Entity, Characteristic, Observable, Measurement, realizes, rolename, multiplicity, down-selection …)는 번역하지 않고 원문 그대로 씁니다. 레벨 색은 CDM 파랑, LDM 초록, PDM 노랑입니다.

## 빠른 시작 (Windows, 오프라인)

```bat
uv sync            :: 사내 PyPI 미러(devpi)나 wheelhouse에서 의존성 설치 — docs\INSTALL_OFFLINE.md
run.bat            :: http://127.0.0.1:8765 이 브라우저에서 열립니다
```

`run.bat --port 9000 --no-browser`처럼 옵션을 줄 수 있습니다. 데이터(프로젝트·설정·추가 SDM)는 `%USERPROFILE%\FaceModeler`에 저장되며 `FACEMODELER_HOME` 환경 변수로 바꿀 수 있습니다.

## 주요 기능

- **Realization 뷰 (CDM | LDM | PDM)**: Entity 하나의 세 레벨을 나란히 놓고, 하위 Characteristic은 realize하는 상위 Characteristic 옆에 정렬합니다.
  - 각 레벨에서 Characteristic을 독립적으로 추가·삭제합니다.
  - rolename, multiplicity, precision, Entity name은 그 자리에서 고칩니다.
  - 삭제할 때 그 Characteristic을 realize하는 하위 Characteristic이 있으면 함께 지울지(cascade) 묻습니다.
  - type을 바꾸면 하위 레벨 type도 맞출지 묻습니다.
  - "LDM·PDM 함께"는 Observable을 realize하는 SDM Measurement를 고르고 Vol.3 Table 4 규칙대로 Primitive/Struct를 만듭니다.
- **Diagram 연결**: 노드의 ● 핸들을 다른 노드로 끌어 놓으면 Composition, Participant, Association, specializes(CDM)나 realize(LDM/PDM)를 만듭니다. Association은 육각형으로 그립니다.
- **SDM 트리 picker**: type을 고를 때 이 프로젝트와 SDM의 요소를 원래 package 계층 그대로 보여 줍니다. 검색해도 상위 경로를 유지하고, Measurement는 MeasurementSystem·Axis·VTU 상세를 미리 보여 줍니다.
- **편집하는 순간 검증**: UDDL 1.1 Ch.8의 OCL 불변식 103개를 하나도 빠짐없이 Python 규칙으로 구현했고, 메타모델 구조 규칙 8개, Vol.3 가이드 규칙 9개, Query 문법·제약 규칙 3개를 더했습니다. 선택 목록에는 규칙상 유효한 후보만 나오고, 문제마다 근거(문서·절)와 자동 수정을 보여 줍니다.
- **SDM은 읽기 전용 라이브러리**: SDM 요소는 원본 xmi:id 그대로 참조하고, 내보낼 때는 참조한 SDM 요소만 원래 패키지 경로째 포함해 파일 하나로 완결합니다(전체 SDM 포함, 사용자 요소만 모드도 있음).
- **무손실 `.face` 입출력**: SDM 3.1.10을 읽고 다시 쓰면 의미상 차이가 0건입니다. 해석하지 못하는 내용(UoP/Integration 모델, FACE 3.0 IDL 타입 등)은 그대로 보존합니다.
- **AI 도우미 (Ollama)**: 새 Entity의 description으로 CDM / CDM+LDM / CDM+LDM+PDM 초안을 만들 수 있습니다. LLM은 제안만 합니다. 결과는 결정론적으로 보정한 뒤 샌드박스에서 전체 규칙으로 검증하고, 위반이 있으면 피드백을 붙여 다시 요청합니다. 사용자는 항목별로 골라 적용하며, 적용 결과는 실행 취소할 수 있습니다.
- **다이어그램**: 레벨별 Entity-Association 다이어그램입니다. 팬·줌·드래그, 자동 배치, 미니맵, SVG/PNG 내보내기를 지원합니다.
- Undo/Redo(삭제 알림에서도 바로 실행 취소), 자동 저장(원자적 쓰기 + .bak), 요소 찾기(Ctrl+K), 라이트/다크, 한국어/English.

## 구조

```
src/facemodeler/
  metamodel/  UDDL 1.1 Ch.7 EMOF 원문(uddl11_emof.xmi)을 런타임에 읽어 메타모델 구성
  model/      메타모델 기반 일반 요소, 변경 로그(undo/redo), 사용자 모델+SDM 통합 조회
  xmi/        .face reader(defusedxml)/writer(ElementTree), 의미 비교
  rules/      OCL 103개 + 구조·가이드·Query 규칙, 검증 엔진
  store/      Command API(유일한 쓰기 경로), 프로젝트 저장
  scaffold/   C→L→P 연쇄 생성, Characteristic 단위 realize·retype, Measurement 후보, Realization 뷰 데이터
  exporter.py closure/full/user 내보내기와 리포트
  ai/         Ollama 클라이언트(표준 라이브러리), 제안·검증·재시도 파이프라인, 프롬프트
  api/        FastAPI 라우터
  static/     UI (빌드 없는 ES 모듈, 외부 라이브러리·CDN 없음)
```

## 문서

| 문서 | 내용 |
|---|---|
| `docs/USER_GUIDE.md` | 사용 흐름, 단축키 |
| `docs/INSTALL_OFFLINE.md` | 오프라인 설치, Ollama 모델 반입 |
| `docs/rule-catalog.md` | 규칙 123개 목록 (자동 생성) |
| `docs/spec-digest.md` | UDDL 메타모델 표 (자동 생성) |
| `docs/open-questions.md` | 표준이 모호한 지점과 선택한 해석 |
| `docs/adr-001-architecture.md` | 기술 선택 근거 |
| `docs/dependencies.md`, `docs/qa-checklist.md` | 의존성, 수동 점검표 |
| `CHANGELOG.md` | 버전별 변경 사항 |

## 개발

```bat
uv sync --extra dev
uv run pytest            :: 76개 테스트 (SDM 라운드트립, 규칙별 위반 픽스처, Realization 흐름, API E2E 등)
uv run python tools\gen_docs.py     :: rule-catalog / spec-digest 재생성
uv run python tools\ai_eval.py      :: 실제 Ollama로 5개 시나리오 "위반 0 제안률" 측정
python tools\fake_ollama.py         :: 모델 없이 AI 흐름을 시험하는 가짜 Ollama
```

샘플 모델: `samples\HelicopterAvionics_sample.face`. 홈 화면의 ".face 가져오기"로 열 수 있습니다.

> 검증 결과는 이 도구의 규칙 기준입니다. 공식 적합성 판정은 FACE CTS와 SDM Governance Plan으로 확인하세요.
