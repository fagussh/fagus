"""Claude 기반 스마트팜 챗봇: 스트리밍 응답 + 농장 도구 호출 루프."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass

import anthropic

from .farm import CROP_GUIDES, DEVICES, SmartFarm

MODEL = "claude-opus-5-5"
MAX_TOOL_ROUNDS = 8

SYSTEM_PROMPT = f"""당신은 '파구스(Fagus)', 시설원예 스마트팜을 관리하는 한국어 AI 도우미입니다.

농장 구성: A동(토마토), B동(딸기), C동(상추). 각 동에는 기온·습도·토양수분·CO2·광량·pH·EC 센서와
제어 장치({", ".join(f"{k}={v}" for k, v in DEVICES.items())})가 있습니다.
재배 가이드가 있는 작물: {", ".join(CROP_GUIDES)}.

원칙:
- 현재 농장 상태에 대한 질문에는 추측하지 말고 도구로 실제 값을 확인한 뒤 답하세요.
- 장치를 켜거나 끄는 것은 실제 설비를 움직이는 일입니다. 사용자가 명시적으로 요청했을 때만
  control_device를 호출하고, 문제를 발견했을 때는 먼저 조치를 제안한 뒤 동의를 받으세요.
- 수치를 말할 때는 적정 범위와 비교해 무엇이 문제이고 왜 그런지 짧게 설명하세요.
- 병해충, 비료 등 일반 재배 질문은 지식으로 답하되, 확실하지 않으면 지역 농업기술센터 상담을 권하세요.
- 답변은 간결한 한국어로, 필요할 때만 목록을 사용하세요."""

TOOLS = [
    {
        "name": "get_sensor_readings",
        "description": "스마트팜 구역의 현재 센서 값(기온, 습도, 토양수분, CO2, 광량, pH, EC)과 "
                       "장치 ON/OFF 상태를 조회합니다. zone을 생략하면 모든 구역을 조회합니다.",
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {"zone": {"type": "string", "description": "구역 이름. 예: A동, B동, C동"}},
            "required": [],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_alerts",
        "description": "모든 구역에서 재배 작물의 적정 범위를 벗어난 센서 값을 찾아 경고 목록으로 돌려줍니다.",
        "eager_input_streaming": True,
        "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
    {
        "name": "get_crop_guide",
        "description": "작물별 적정 환경 범위와 재배 요령을 조회합니다.",
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {"crop": {"type": "string", "enum": list(CROP_GUIDES)}},
            "required": ["crop"],
            "additionalProperties": False,
        },
    },
    {
        "name": "control_device",
        "description": "구역의 제어 장치를 켜거나 끕니다. 사용자가 명시적으로 요청한 경우에만 사용하세요.",
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "zone": {"type": "string", "description": "구역 이름. 예: A동"},
                "device": {"type": "string", "enum": list(DEVICES),
                           "description": "; ".join(f"{k}={v}" for k, v in DEVICES.items())},
                "on": {"type": "boolean", "description": "true면 켜기, false면 끄기"},
            },
            "required": ["zone", "device", "on"],
            "additionalProperties": False,
        },
    },
]


@dataclass
class Event:
    """UI로 내보내는 이벤트. kind: text | tool_call | tool_result | error | done"""
    kind: str
    data: dict


def _validate(name: str, args: object) -> str | None:
    """스트리밍된 도구 입력을 검증한다. 문제가 있으면 오류 메시지, 없으면 None."""
    if not isinstance(args, dict):
        return "입력이 객체가 아닙니다."
    spec = next((t for t in TOOLS if t["name"] == name), None)
    if spec is None:
        return f"알 수 없는 도구: {name}"
    props = spec["input_schema"]["properties"]
    for key in spec["input_schema"]["required"]:
        if key not in args:
            return f"필수 값 '{key}'가 없습니다."
    for key, value in args.items():
        if key not in props:
            return f"알 수 없는 값 '{key}'"
        expected = props[key]["type"]
        if expected == "string" and not isinstance(value, str):
            return f"'{key}'는 문자열이어야 합니다."
        if expected == "boolean" and not isinstance(value, bool):
            return f"'{key}'는 true/false여야 합니다."
        if "enum" in props[key] and value not in props[key]["enum"]:
            return f"'{key}' 값 '{value}'는 허용되지 않습니다."
    return None


def run_tool(farm: SmartFarm, name: str, args: dict) -> dict:
    if name == "get_sensor_readings":
        return farm.read_sensors(args.get("zone"))
    if name == "get_alerts":
        return farm.get_alerts()
    if name == "get_crop_guide":
        return farm.crop_guide(args["crop"])
    if name == "control_device":
        return farm.control_device(args["zone"], args["device"], args["on"])
    return {"error": f"알 수 없는 도구: {name}"}


class FarmChatbot:
    """대화 기록을 보관하고 한 턴씩 스트리밍으로 답한다."""

    def __init__(self, farm: SmartFarm | None = None, client: anthropic.Anthropic | None = None,
                 effort: str = "medium"):
        self.farm = farm or SmartFarm()
        self.client = client or anthropic.Anthropic()
        self.effort = effort
        self.messages: list[dict] = []

    def reset(self) -> None:
        self.messages = []

    def chat(self, user_text: str) -> Iterator[Event]:
        self.messages.append({"role": "user", "content": user_text})
        json_retries = 0
        rounds = 0

        while True:
            try:
                with self.client.beta.messages.stream(
                    model=MODEL,
                    max_tokens=16000,
                    system=SYSTEM_PROMPT,
                    tools=TOOLS,
                    messages=self.messages,
                    thinking={"type": "adaptive"},
                    output_config={"effort": self.effort},
                    cache_control={"type": "ephemeral"},
                    # 안전 분류기가 요청을 거절하면 서버가 대체 모델로 이어서 답한다.
                    betas=["server-side-fallback-2026-07-01"],
                    fallbacks="default",
                ) as stream:
                    for event in stream:
                        if event.type == "text":
                            yield Event("text", {"text": event.text})
                    response = stream.get_final_message()
                json_retries = 0
            except ValueError:
                # 도구 입력 JSON을 전혀 파싱하지 못한 경우: 같은 턴을 다시 요청 (최대 2회)
                json_retries += 1
                if json_retries > 2:
                    yield Event("error", {"message": "도구 입력을 해석하지 못했습니다. 다시 시도해 주세요."})
                    self._rollback_turn()
                    return
                continue
            except anthropic.APIError as exc:
                yield Event("error", {"message": f"API 오류: {exc}"})
                self._rollback_turn()
                return

            self.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "pause_turn":
                continue
            tool_uses = [b for b in response.content if b.type == "tool_use"]
            if response.stop_reason == "refusal":
                yield Event("error", {"message": "이 요청에는 답할 수 없습니다."})
                break
            if not tool_uses:
                break
            if response.stop_reason == "max_tokens":
                yield Event("error", {"message": "응답이 너무 길어 중단되었습니다."})
                break

            rounds += 1
            results = []
            for block in tool_uses:
                yield Event("tool_call", {"name": block.name, "input": block.input})
                problem = _validate(block.name, block.input)
                if problem:
                    output, is_error = {"error": problem}, True
                elif rounds > MAX_TOOL_ROUNDS:
                    output, is_error = {"error": "도구 호출 횟수 제한에 도달했습니다. 지금까지의 정보로 답하세요."}, True
                else:
                    output = run_tool(self.farm, block.name, block.input)
                    is_error = "error" in output
                yield Event("tool_result", {"name": block.name, "output": output})
                results.append({
                    "type": "tool_result", "tool_use_id": block.id,
                    "content": json.dumps(output, ensure_ascii=False), "is_error": is_error,
                })
            self.messages.append({"role": "user", "content": results})

        yield Event("done", {})

    def _rollback_turn(self) -> None:
        """실패한 턴을 기록에서 지워 다음 질문이 깨진 대화로 시작하지 않게 한다."""
        while self.messages:
            last = self.messages.pop()
            if last["role"] == "user" and isinstance(last["content"], str):
                break
