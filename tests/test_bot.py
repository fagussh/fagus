"""API를 호출하지 않고 가짜 스트림으로 도구 호출 루프를 검증한다."""

from types import SimpleNamespace as NS

from fagus.bot import FarmChatbot, _validate
from fagus.farm import SmartFarm


class FakeStream:
    def __init__(self, message, texts):
        self.message, self.texts = message, texts

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        return iter(NS(type="text", text=t) for t in self.texts)

    def get_final_message(self):
        return self.message


class FakeClient:
    def __init__(self, turns):
        self.turns = list(turns)
        self.calls = []
        self.beta = NS(messages=NS(stream=self._stream))

    def _stream(self, **kwargs):
        self.calls.append(kwargs)
        return self.turns.pop(0)


def tool_use(id_, name, input_):
    return NS(type="tool_use", id=id_, name=name, input=input_)


def text(t):
    return NS(type="text", text=t)


def test_tool_loop_runs_device_control_and_answers():
    farm = SmartFarm(seed=1)
    client = FakeClient([
        FakeStream(NS(stop_reason="tool_use", content=[
            text("B동 관수를 켤게요."),
            tool_use("t1", "control_device", {"zone": "B동", "device": "irrigation", "on": True})]),
            ["B동 관수를 켤게요."]),
        FakeStream(NS(stop_reason="end_turn", content=[text("켰습니다.")]), ["켰습니다."]),
    ])
    bot = FarmChatbot(farm=farm, client=client)
    events = list(bot.chat("B동 관수 켜줘"))

    kinds = [e.kind for e in events]
    assert kinds == ["text", "tool_call", "tool_result", "text", "done"]
    assert farm.zones["B동"].devices["irrigation"] is True
    # 대화 기록: user, assistant(tool_use), user(tool_result), assistant(답변)
    history = bot.messages
    assert [m["role"] for m in history] == ["user", "assistant", "user", "assistant"]
    last_user = history[2]
    assert last_user["role"] == "user" and last_user["content"][0]["tool_use_id"] == "t1"
    assert client.calls[0]["model"] == "claude-opus-5-5"


def test_invalid_tool_input_returns_error_result_without_running():
    farm = SmartFarm(seed=1)
    client = FakeClient([
        FakeStream(NS(stop_reason="tool_use", content=[
            tool_use("t1", "control_device", {"zone": "B동", "device": "irrigation", "on": "yes"})]), []),
        FakeStream(NS(stop_reason="end_turn", content=[text("다시 시도할게요.")]), ["다시 시도할게요."]),
    ])
    bot = FarmChatbot(farm=farm, client=client)
    events = list(bot.chat("관수 켜"))
    result = next(e for e in events if e.kind == "tool_result")
    assert "error" in result.data["output"]
    assert farm.zones["B동"].devices["irrigation"] is False


def test_validate():
    assert _validate("get_alerts", {}) is None
    assert _validate("get_crop_guide", {"crop": "토마토"}) is None
    assert _validate("get_crop_guide", {"crop": "바나나"})
    assert _validate("get_crop_guide", {})
    assert _validate("nope", {})
