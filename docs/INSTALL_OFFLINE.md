# 오프라인 설치 (Windows, Python 3.13)

## 1. 의존성 준비

필요한 패키지는 4개입니다: `fastapi`, `uvicorn`, `defusedxml`, `python-multipart` (개발용: `pytest`, `httpx`). 모두 순수 Python이거나 Windows wheel이 제공됩니다.

### A. 사내 PyPI 미러(devpi)가 있는 경우

```bat
set UV_INDEX_URL=http://<devpi-host>/root/pypi/+simple/
uv sync               :: 실행용
uv sync --extra dev   :: 테스트까지
```

### B. wheelhouse로 반입하는 경우

인터넷이 되는 PC에서:

```bat
pip download -d wheelhouse --only-binary=:all: --platform win_amd64 --python-version 3.13 ^
  "fastapi>=0.110" "uvicorn>=0.29" "defusedxml>=0.7.1" "python-multipart>=0.0.9" setuptools pytest httpx
```

`wheelhouse` 폴더를 사내망 PC로 옮긴 뒤:

```bat
uv sync --no-index --find-links wheelhouse
:: uv가 없으면
python -m venv .venv && .venv\Scripts\activate
pip install --no-index --find-links wheelhouse -e .[dev]
```

## 2. 실행

```bat
run.bat                 :: http://127.0.0.1:8765
run.bat --port 9000 --no-browser
```

uv가 없으면 `run.bat`이 `PYTHONPATH=src`로 직접 실행합니다(의존성은 현재 Python에 설치되어 있어야 합니다).

## 3. 설치 확인

```bat
uv run pytest -q
```

60개 테스트가 통과해야 합니다. 개발 환경에는 FastAPI가 없어 HTTP 계층을 테스트용 shim으로 검증했으므로, 첫 설치 때 이 명령으로 실제 FastAPI 기준으로 한 번 더 확인하세요. FastAPI가 설치되어 있으면 shim은 자동으로 쓰이지 않습니다.

## 4. Ollama (선택)

1. 인터넷이 되는 PC에서 `ollama pull qwen2.5:14b`처럼 모델을 받은 뒤, `%USERPROFILE%\.ollama\models`를 통째로 사내 PC의 같은 위치에 복사합니다.
2. 사내 PC에서 `ollama serve`를 실행하고 `ollama list`로 모델이 보이는지 확인합니다.
3. 도구의 설정(톱니바퀴)에서 Ollama 주소와 모델을 지정하고 "연결 확인"을 누릅니다. 팀 A6000 서버의 Ollama를 쓰려면 `http://<서버>:11434`를 입력하세요.

JSON Schema 구조화 출력을 지원하는 Ollama 0.5 이상을 권장합니다. 그보다 낮은 버전에서는 자동으로 `format: "json"`으로 폴백합니다. 모델은 지시를 잘 따르는 14B 이상을 권장하며, `tools\ai_eval.py`로 5개 시나리오의 위반 0 제안률을 측정해 고를 수 있습니다.

## 5. 데이터 위치

- `%USERPROFILE%\FaceModeler\projects\<id>\model.face`: 프로젝트 모델(표준 .face)
- `%USERPROFILE%\FaceModeler\sdm\`: 추가 SDM 파일(.xml/.face). 넣으면 새 프로젝트에서 고를 수 있습니다
- `%USERPROFILE%\FaceModeler\settings.json`, `ai_logs\`: 설정, AI 로그(설정에서 끌 수 있음)
- `FACEMODELER_HOME` 환경 변수로 위치를 바꿀 수 있습니다

외부로 나가는 요청은 없습니다. 웹폰트, CDN, 텔레메트리, 업데이트 확인을 쓰지 않습니다.

## 6. 문제 해결

| 증상 | 원인과 조치 |
|---|---|
| 접속은 되는데 화면이 비어 있음 (0.1.0) | Windows 레지스트리에 `.js`가 `text/plain`으로 등록된 PC에서는 Python이 JS를 text/plain으로 보내고, 브라우저가 ES 모듈 실행을 거부합니다. 0.1.1부터는 레지스트리와 상관없이 고정된 MIME 타입으로 보내고, UI 경로에 내용 해시(`/ui/<해시>/`)를 붙여 예전 캐시도 쓰지 않습니다. 새 버전으로 덮어쓴 뒤 `run.bat`을 다시 실행하세요. |
| "화면을 불러오지 못했습니다" 안내가 뜸 | 안내의 순서대로 Ctrl+F5, 브라우저 버전(Chrome/Edge 111 이상), 서버 재시작을 확인하세요. 그래도 안 되면 회색 상자의 오류 문구와 F12 → Console의 빨간 메시지를 전달해 주세요. |
| 포트 사용 중 오류 | `run.bat --port 9000`으로 다른 포트를 씁니다. |
| 설정·보기 상태가 매번 초기화됨 | 브라우저 정책이 사이트 데이터(localStorage)를 막고 있습니다. 앱은 계속 동작하며, 테마·언어 같은 화면 설정만 탭을 닫으면 초기화됩니다. 모델 데이터는 서버 쪽 파일에 저장되므로 영향이 없습니다. |
