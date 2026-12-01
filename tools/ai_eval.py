"""Phase 5 DoD: run 5 description scenarios against the configured local Ollama and report the
rate of rule-violation-free proposals (errors == 0 after the repair/retry loop).

    uv run python tools/ai_eval.py [--model qwen2.5:14b] [--url http://localhost:11434]
"""
import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from facemodeler.ai import AIService, OllamaError  # noqa: E402
from facemodeler.config import Settings  # noqa: E402
from facemodeler.sdm import SdmLibrary  # noqa: E402
from facemodeler.store import ProjectManager  # noqa: E402

SCENARIOS = [
    "헬기 기체 상태를 다른 장비로 보낸다. 기체 식별자, 위치, 대기속도, 자세(roll/pitch/yaw), 총중량을 포함한다.",
    "엔진(최대 2개)마다 토크, 회전수, 배기가스 온도를 보고한다. 엔진은 기체에 장착된다.",
    "항법 경로는 순서가 있는 웨이포인트 목록이다. 각 웨이포인트는 위치와 도착 예정 시각을 가진다.",
    "센서가 탐지한 표적 트랙: 트랙 번호, 위치, 속도, 탐지 시각, 분류(종류), 신뢰도.",
    "무전기 설정: 채널 번호, 주파수, 송신 출력, 동작 모드. 무전기는 기체에 여러 대 장착될 수 있다.",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None)
    ap.add_argument("--url", default=None)
    args = ap.parse_args()
    home = Path(tempfile.mkdtemp())
    settings = Settings(home)
    if args.url:
        settings.values["ollama"]["url"] = args.url
    svc = AIService(settings, home)
    st = svc.status()
    if not st["reachable"]:
        print("Ollama unreachable:", st.get("error", {}).get("en"))
        sys.exit(2)
    pm = ProjectManager(home, SdmLibrary(home))
    ok = 0
    rows = []
    for i, text in enumerate(SCENARIOS, 1):
        p = pm.create(f"eval{i}")
        t0 = time.time()
        try:
            r = svc.propose(p.ws, p.package("conceptual").id, text, {}, {}, args.model)
            clean = r["errors"] == 0
            ok += clean
            rows.append({"scenario": i, "errors": r["errors"], "warnings": r["warnings"], "attempts": len(r["attempts"]),
                         "entities": [it["name"] for it in r["items"] if it["kind"] in ("entity", "association")],
                         "seconds": round(time.time() - t0, 1)})
        except OllamaError as e:
            rows.append({"scenario": i, "error": e.en})
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    print(f"\nviolation-free proposals: {ok}/{len(SCENARIOS)} ({ok / len(SCENARIOS):.0%}) – model {st['model'] or args.model}")


if __name__ == "__main__":
    main()
