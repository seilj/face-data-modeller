# 수동 점검표

자동 테스트(`uv run pytest`, 76개) 외에 릴리스 전에 사람이 확인할 항목입니다. 괄호 안은 개발 중 Chrome headless로 확인한 결과입니다.

## Realization 뷰
- [ ] CDM·LDM·PDM 각각에서 + Characteristic으로 추가 (확인됨)
- [ ] rolename 인라인 변경 → Enter 저장, 한글 입력은 빨간 표시와 함께 저장 안 됨, 중복 rolename 경고, Esc로 되돌림 (확인됨)
- [ ] 레벨마다 다른 rolename 유지 (예: CDM weight / LDM grossWeight) (확인됨)
- [ ] multiplicity `0..1`, `1..*` 입력 (`*` = -1)
- [ ] 빈 LDM 셀 + realize → Measurement 미리 선택 → Enter (확인됨)
- [ ] 빈 PDM 셀 + realize → Table 4 자동 생성 (확인됨)
- [ ] Fig.24: LDM 셀 hover + 로 같은 Characteristic을 두 번째 Measurement로 realize
- [ ] 삭제: 하위가 있으면 cascade / 이것만 선택, 이것만 선택 시 orphan 행 표시 (확인됨)
- [ ] 삭제 알림의 "실행 취소" 동작
- [ ] type 변경: 하위도 맞춤 → 오류 0 유지 (자동 테스트)
- [ ] down-select와 해제 (확인됨)
- [ ] 빈 Entity → Characteristic이 1개 이상이어야 한다는 오류 표시 → realize 후 해소 (확인됨)

## 0.2.1
- [ ] 속성 패널을 닫은 뒤 Entity·Characteristic·엣지를 선택하면 다시 열림 (확인됨)
- [ ] Association 대화상자: Participant 2개 미만·rolename 중복이면 만들기 불가, source multiplicity 반영 (확인됨)
- [ ] Diagram CDM: ● 핸들 드래그 → Composition / Participant / 새 Association / specializes (확인됨)
- [ ] Diagram LDM/PDM: ● 핸들 드래그 → realize 메뉴, 해당 없음 안내 (확인됨)
- [ ] Association 육각형, Participant 엣지 라벨 `rolename [multiplicity]` (확인됨)
- [ ] 새 Entity + description + AI 범위 CDM+LDM+PDM → 초안 → 적용 → Realization 3열 채워짐 (가짜 Ollama로 확인됨)
- [ ] ⋯ → description으로 AI 초안: 기존 rolename은 "이미 있는 rolename이라 제외"

## SDM 트리 picker
- [ ] CDM type: SDM `Conceptual_Model / … / Observables` 아래 분류 유지 (확인됨)
- [ ] 검색 시 상위 경로 유지 (확인됨)
- [ ] LDM type: 상위 Observable을 realize하는 Measurement만 나옴, MeasurementSystem·Axis·VTU 미리보기 (확인됨)
- [ ] 키보드: ↑↓ → ← Enter

## 기타 기능
- [ ] 내보내기 closure: "모든 참조가 파일 안에서 해결됨", 한글 프로젝트명 파일 이름 (확인됨)
- [ ] 가져오기: 내보낸 파일 → 새 프로젝트, SDM 요소가 SDM 참조로 연결 (자동 테스트)
- [ ] AI: Ollama 꺼짐 → 안내 / 켜짐 → 초안 → 항목 선택 → 적용 (가짜 Ollama로 확인됨)
- [ ] Diagram: CDM/LDM/PDM 전환, 배치 저장, SVG/PNG

## 접근성·UI
- [ ] 키보드만으로 메뉴·picker·모달(Esc) 조작
- [ ] 포커스 링(보라)이 모든 버튼과 입력에서 보임
- [ ] 라이트/다크 모두 PDM 노랑 위 글자 대비 충분 (확인됨: 스크린샷)
- [ ] 1280px 폭에서 Realization 표가 깨지지 않음 (확인됨)
- [ ] 한국어/English 전환 (설정 → 화면)

## 성능
- [ ] SDM 로드 후 첫 화면 2초 이내
- [ ] Entity 수백 개에서 검증 100ms 이내 (SDM 2,530개 전체 검증 약 30ms)

## 오프라인 / Windows
- [ ] 브라우저 개발자도구 Network 탭에서 127.0.0.1 외 요청 0건
- [ ] `.js`가 text/plain으로 등록된 PC에서도 화면 표시 (0.1.1, 자동 테스트)
