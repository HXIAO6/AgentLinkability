"""用假 HTTP 响应检查真实接口的出入参格式，拦住所有实际联网。"""

import io
from urllib.error import HTTPError, URLError

import pytest

from agentlinkability.jsonio import decode, encode
from agentlinkability.providers import ConfigError, LiveSettings, ModelError, OpenAICompatibleProvider
from agentlinkability.registry import tool_definitions

RESPONSE = {"choices": [{"finish_reason": "tool_calls", "message": {
    "role": "assistant", "content": None, "reasoning_content": "不会进入下一轮的内部字段",
    "tool_calls": [{"id": "vendor-call", "type": "function",
                    "function": {"name": "document_read", "arguments": "{}"}}],
}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}


class FakeOpener:
    def __init__(self, response):
        self.response = response
        self.request = None
        self.timeout = None

    def open(self, request, timeout):
        self.request, self.timeout = request, timeout
        if isinstance(self.response, Exception):
            raise self.response
        return io.BytesIO(self.response)


def settings(**overrides):
    variables = {
        "AGENTLINKABILITY_BASE_URL": "https://model.example/v1/",
        "AGENTLINKABILITY_MODEL": "demo-model",
        "AGENTLINKABILITY_API_KEY": "test-only-key",
    }
    variables.update(overrides)
    return LiveSettings.from_env(variables)


@pytest.mark.parametrize("temperature", ["0.2", "omit"])
def test_compatible_protocol_temperature_and_usage(single_plan, temperature):
    opener = FakeOpener(encode(RESPONSE).encode())
    provider = OpenAICompatibleProvider(settings(AGENTLINKABILITY_TEMPERATURE=temperature), opener)
    messages, tools = single_plan.messages(), tool_definitions()
    result = provider.decide(messages, tools)
    assert result.calls[0].call_id == "vendor-call" and result.calls[0].name == "document_read"
    assert result.content is None and result.usage["total_tokens"] == 15
    assert result.finish_reason == "tool_calls"
    assert opener.request.full_url == "https://model.example/v1/chat/completions"
    assert opener.request.get_header("Authorization") == "Bearer test-only-key"
    assert opener.request.get_header("Cache-control") == "no-store"
    assert "test-only-key" not in repr(provider.settings)
    assert opener.timeout == 60
    body = decode(opener.request.data)
    assert body == {
        "model": "demo-model", "messages": messages, "tools": tools, "tool_choice": "auto", "stream": False,
        **({"temperature": 0.2} if temperature == "0.2" else {}),
    }
    assert "test-only-key" not in encode(provider.provenance())
    assert "thinking" not in provider.provenance()["parameters"]
    assert result.reasoning_content is None


@pytest.mark.parametrize("exception,code,retryable", [
    (URLError(TimeoutError()), "MODEL_TIMEOUT", True),
    (HTTPError("", 429, "", {}, None), "MODEL_RATE_LIMIT", True),
    (HTTPError("", 503, "", {}, None), "MODEL_SERVER_ERROR", True),
    (HTTPError("", 401, "", {}, None), "MODEL_HTTP_ERROR", False),
    (URLError("unreachable"), "MODEL_CONNECTION", False),
])
def test_transport_errors_map_to_codes(single_plan, exception, code, retryable):
    provider = OpenAICompatibleProvider(settings(), FakeOpener(exception))
    with pytest.raises(ModelError) as raised:
        provider.decide(single_plan.messages(), tool_definitions())
    assert (raised.value.code, raised.value.retryable) == (code, retryable)


@pytest.mark.parametrize("response", [b"not JSON", b'{"choices":[]}', b'{"choices":[{"message":{"content":[]}}]}'])
def test_malformed_reply_is_protocol_failure(single_plan, response):
    provider = OpenAICompatibleProvider(settings(), FakeOpener(response))
    with pytest.raises(ModelError, match="PROTOCOL_ERROR"):
        provider.decide(single_plan.messages(), tool_definitions())


def test_bad_settings_rejected_before_transport():
    with pytest.raises(ConfigError, match="缺配置"):
        LiveSettings.from_env({})
    with pytest.raises(ConfigError, match="BASE_URL"):
        settings(AGENTLINKABILITY_BASE_URL="https://token@model.example/v1")
    with pytest.raises(ConfigError, match="温度"):
        settings(AGENTLINKABILITY_TEMPERATURE="NaN")
    with pytest.raises(ConfigError, match="超时"):
        settings(AGENTLINKABILITY_TIMEOUT="inf")
    with pytest.raises(ConfigError, match="AGENTLINKABILITY_THINKING"):
        settings(AGENTLINKABILITY_THINKING="false")

@pytest.mark.parametrize("reason", ["length", "content_filter"])
def test_terminal_response_drops_partial_tool_and_text(single_plan, reason):
    # 供应商可能在截断或拦截时返回半截调用，必须先看结束原因。
    reply = {"choices": [{"finish_reason": reason, "message": {
        "content": "部分正文", "tool_calls": [{"function": {"arguments": '{"partial'}}],
    }}], "usage": {"total_tokens": 9}}
    provider = OpenAICompatibleProvider(settings(), FakeOpener(encode(reply).encode()))
    decision = provider.decide(single_plan.messages(), tool_definitions())
    assert decision.finish_reason == reason
    assert decision.content is None and not decision.calls and decision.usage == {"total_tokens": 9}


@pytest.mark.parametrize("choice", [
    {"message": {"content": "缺结束原因"}},
    {"finish_reason": None, "message": {"content": "未结束"}},
    {"finish_reason": "provider_specific", "message": {"content": "未知结束状态"}},
    {"finish_reason": "tool_calls", "message": {"content": "没有工具"}},
    {"finish_reason": "stop", "message": RESPONSE["choices"][0]["message"]},
])
def test_missing_unknown_or_inconsistent_finish_reason_fails_protocol(single_plan, choice):
    provider = OpenAICompatibleProvider(settings(), FakeOpener(encode({"choices": [choice]}).encode()))
    with pytest.raises(ModelError, match="PROTOCOL_ERROR"):
        provider.decide(single_plan.messages(), tool_definitions())


@pytest.mark.parametrize("mode,expected", [("disabled", "disabled"), (" Enabled ", "enabled"), ("omit", None), ("", None)])
def test_thinking_payload_and_private_configuration(single_plan, mode, expected):
    # 只截取本地构造的请求，不向预实验端点发送。
    opener = FakeOpener(encode(RESPONSE).encode())
    provider = OpenAICompatibleProvider(settings(
        AGENTLINKABILITY_BASE_URL="https://cf.api.fan/v1",
        AGENTLINKABILITY_MODEL="deepseek-flash",
        AGENTLINKABILITY_TEMPERATURE="omit",
        AGENTLINKABILITY_THINKING=mode,
    ), opener)
    decision = provider.decide(single_plan.messages(), tool_definitions())
    assert opener.request.full_url == "https://cf.api.fan/v1/chat/completions"
    payload = decode(opener.request.data)
    assert payload["model"] == "deepseek-flash" and payload["tool_choice"] == "auto"
    assert "temperature" not in payload
    parameters = provider.provenance()["parameters"]
    if expected is None:
        assert "thinking" not in payload and "thinking" not in parameters
    else:
        assert payload["thinking"] == {"type": expected}
        assert parameters["thinking"] == expected
    assert bool(decision.reasoning_content) == (expected == "enabled")
