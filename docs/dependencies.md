# 의존성

| 패키지 | 버전 | 용도 | 비고 |
|---|---|---|---|
| fastapi | >=0.110 | HTTP API, 정적 UI 제공 | 순수 Python |
| uvicorn | >=0.29 | ASGI 서버 | 순수 Python (선택적 C 확장 불필요) |
| defusedxml | >=0.7.1 | 안전한 XML 파싱 (XXE·엔티티 폭탄 차단) | 순수 Python |
| python-multipart | >=0.0.9 | `.face` 업로드(가져오기) | 순수 Python |
| pytest (dev) | >=8 | 테스트 | |
| httpx (dev) | >=0.27 | FastAPI TestClient | |

쓰지 않은 것: lxml(표준 ElementTree로 충분), DB 엔진(.face + JSON 저장), 프런트엔드 라이브러리·폰트·아이콘 팩(직접 구현, 오프라인 vendoring 불필요), Ollama SDK(표준 `urllib`).
