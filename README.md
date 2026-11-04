# 🌱 Fagus (파구스): 스마트팜 AI 챗봇

Claude API로 만든 시설원예 스마트팜 도우미입니다. 대화로 구역별 센서 값을 확인하고, 경고를 분석하고, 관수·환기 같은 장치를 제어하며, 작물 재배 상담을 받을 수 있습니다.

![screenshot](docs/screenshot.png)

## 기능

| 도구 | 하는 일 |
|---|---|
| `get_sensor_readings` | 구역별 기온, 습도, 토양수분, CO2, 광량, pH, EC와 장치 상태 조회 |
| `get_alerts` | 작물별 적정 범위를 벗어난 값 찾기 |
| `get_crop_guide` | 토마토, 딸기, 상추, 파프리카, 오이의 적정 환경과 재배 요령 |
| `control_device` | 관수 펌프, 천창, 유동팬, 난방기, 보광등, 차광막 ON/OFF (사용자가 요청할 때만) |

- 응답이 스트리밍되어 글자 단위로 표시됩니다.
- 웹 채팅 UI(왼쪽에 실시간 농장 현황)와 터미널 CLI를 모두 제공합니다.
- 모델: `claude-opus-5-5`, adaptive thinking, 프롬프트 캐싱, 거절 시 서버 측 fallback.

> 센서 값은 **시뮬레이션**입니다(`fagus/farm.py`). 실제 농장에 연결하려면 같은 메서드(`read_sensors`, `get_alerts`, `crop_guide`, `control_device`)를 가진 클래스로 `SmartFarm`을 교체하세요.

## 실행

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...
```

웹 UI (http://localhost:8000):

```bash
uvicorn app:app --reload
```

터미널:

```bash
python cli.py
```

## 테스트

API 키 없이 가짜 스트림으로 도구 호출 루프와 시뮬레이터를 검증합니다.

```bash
pip install -r requirements-dev.txt
pytest
```

## 구조

```
fagus/farm.py   스마트팜 시뮬레이터 (구역, 센서, 장치, 작물 가이드)
fagus/bot.py    Claude 스트리밍 + 도구 호출 루프
app.py          FastAPI 서버 (SSE 채팅 API, 농장 현황 API)
static/         웹 채팅 UI
cli.py          터미널 채팅
tests/          pytest
```
