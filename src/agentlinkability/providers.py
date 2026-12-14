"""离线脚本和真实兼容接口共用一套会话协议。"""

from dataclasses import dataclass, field
from hashlib import sha256
import math
from os import environ
from typing import Mapping, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .jsonio import decode, encode


class ConfigError(ValueError):
    """真实后端缺少必要且明确的配置。"""


class ModelError(Exception):
    """错误只暴露约定的代码，避免把响应正文写入产物。"""

    def __init__(self, code: str, retryable: bool = False):
        super().__init__(code)
        self.code = code
        self.retryable = retryable


@dataclass(frozen=True)
class ToolCall:
    call_id: str
    name: str
    arguments: str

    def message(self) -> dict:
        return {"id": self.call_id, "type": "function", "function": {
            "name": self.name, "arguments": self.arguments,
        }}


@dataclass(frozen=True)
class Decision:
    content: str | None = None
    calls: tuple[ToolCall, ...] = ()
    usage: dict[str, int] | None = None
    finish_reason: str = "stop"
    # 启用思考时，DeepSeek 工具协议需要在同一会话回传此字段。
    reasoning_content: str | None = field(default=None, repr=False)


class Provider(Protocol):
    def decide(self, messages: list[dict], tools: list[dict]) -> Decision:
        """按当前会话作一次决定。"""

    def provenance(self) -> dict:
        """给私有清单返回模型与参数，不返回密钥。"""


@dataclass(frozen=True)
class LiveSettings:
    base_url: str
    model: str
    api_key: str = field(repr=False)
    temperature: float | None
    timeout: float
    thinking: str | None = None

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None):
        settings = environ if env is None else env
        prefix = "AGENTLINKABILITY_"
        keys = ("BASE_URL", "MODEL", "API_KEY")
        values = [settings.get(prefix + key, "").strip() for key in keys]
        missing = [prefix + key for key, value in zip(keys, values) if not value]
        if missing:
            raise ConfigError("真实模式缺配置：" + "、".join(missing))
        base, model, api_key = values
        try:
            url = urlsplit(base)
            if (
                url.scheme not in ("https", "http") or not url.hostname or url.username or url.password
                or url.query or url.fragment or any(ch.isspace() for ch in base)
            ):
                raise ValueError
            # 读取 port 会验证非法的端口值。
            _ = url.port
        except ValueError as exc:
            raise ConfigError("BASE_URL 必须是无凭据、无查询参数的 HTTP(S) 接口基址") from exc
        try:
            temp_value = settings.get(prefix + "TEMPERATURE", "0.2").strip()
            temperature = None if temp_value.lower() == "omit" else float(temp_value)
            timeout = float(settings.get(prefix + "TIMEOUT", "60"))
            if temperature is not None and not 0 <= temperature <= 2:
                raise ValueError
            if timeout <= 0 or not math.isfinite(timeout):
                raise ValueError
        except ValueError as exc:
            raise ConfigError("温度应为 0 到 2 或 omit，超时应为有限的正数") from exc
        if any(ch.isspace() for ch in api_key) or not api_key.isascii() or not api_key.isprintable():
            raise ConfigError("API_KEY 含不合法的 HTTP 请求头字符")
        # 未设置时省略供应商扩展字段，让其他 OpenAI 兼容模型沿用原请求格式。
        thinking = settings.get(prefix + "THINKING", "").strip().lower()
        if thinking not in ("", "omit", "enabled", "disabled"):
            raise ConfigError("AGENTLINKABILITY_THINKING 必须为 omit、enabled 或 disabled")
        return cls(
            base.rstrip("/"), model, api_key, temperature, timeout,
            None if thinking in ("", "omit") else thinking,
        )


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # 禁止自动转发授权头和请求，所有传输只去用户配置的端点。
        return None


def _read_usage(raw) -> dict[str, int] | None:
    if not isinstance(raw, dict):
        return None
    fields = ("prompt_tokens", "completion_tokens", "total_tokens")
    usage = {key: raw[key] for key in fields if type(raw.get(key)) is int and raw[key] >= 0}
    return usage or None


def parse_decision(raw, *, replay_reasoning: bool = False) -> Decision:
    """读取下一轮所需字段，显式启用思考时才取回传所需的推理内容。"""
    try:
        choices = raw["choices"]
        if not isinstance(choices, list) or len(choices) != 1:
            raise ValueError
        choice = choices[0]
        reason = choice["finish_reason"]
        usage = _read_usage(raw.get("usage"))
        # 截断和拦截可能带半截正文或参数，仅保留状态与用量。
        if reason in ("length", "content_filter"):
            return Decision(usage=usage, finish_reason=reason)
        if reason not in ("stop", "tool_calls"):
            raise ValueError
        message = choice["message"]
        if message.get("role", "assistant") != "assistant" or message.get("function_call") is not None:
            raise ValueError
        content = message.get("content")
        if content is not None and not isinstance(content, str):
            raise ValueError
        calls = message.get("tool_calls")
        if calls is None:
            calls = []
        if not isinstance(calls, list) or bool(calls) != (reason == "tool_calls"):
            raise ValueError
        parsed = []
        for call in calls:
            function = call["function"]
            if call.get("type") != "function":
                raise ValueError
            call_id, name, arguments = call["id"], function["name"], function["arguments"]
            if not all(isinstance(v, str) for v in (call_id, name, arguments)) or not call_id or not name:
                raise ValueError
            parsed.append(ToolCall(call_id, name, arguments))
        if len({call.call_id for call in parsed}) != len(parsed):
            raise ValueError
        reasoning = message.get("reasoning_content") if replay_reasoning and parsed else None
        if reasoning is not None and not isinstance(reasoning, str):
            raise ValueError
        return Decision(content, tuple(parsed), usage, reason, reasoning)
    except (KeyError, IndexError, AttributeError, TypeError, ValueError) as exc:
        raise ModelError("PROTOCOL_ERROR") from exc


class OpenAICompatibleProvider:
    """发送无状态的 /chat/completions 请求，重试由会话循环统一处理。"""

    def __init__(self, settings: LiveSettings, opener=None):
        self.settings = settings
        self._opener = opener if opener is not None else build_opener(_NoRedirect())

    def provenance(self) -> dict:
        return {
            "model": self.settings.model,
            # 校验续跑端点是否一致，清单只保留指纹，不写端点或密钥原文。
            "endpoint_sha256": sha256(self.settings.base_url.encode("utf-8")).hexdigest(),
            "parameters": {
                "temperature": self.settings.temperature, "timeout_seconds": self.settings.timeout,
                "tool_choice": "auto", "stream": False, "transport_extra_retries": 1,
                **({"thinking": self.settings.thinking} if self.settings.thinking is not None else {}),
            },
        }

    def decide(self, messages: list[dict], tools: list[dict]) -> Decision:
        settings = self.settings
        payload = {"model": settings.model, "messages": messages, "tools": tools,
                   "tool_choice": "auto", "stream": False}
        if settings.temperature is not None:
            payload["temperature"] = settings.temperature
        if settings.thinking is not None:
            payload["thinking"] = {"type": settings.thinking}
        request = Request(
            settings.base_url + "/chat/completions", data=encode(payload).encode("utf-8"),
            headers={"Authorization": "Bearer " + settings.api_key, "Content-Type": "application/json",
                     "Cache-Control": "no-store"},
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=settings.timeout) as response:
                raw = response.read()
        except HTTPError as exc:
            status = exc.code
            exc.close()
            if status == 429:
                raise ModelError("MODEL_RATE_LIMIT", retryable=True) from exc
            if 500 <= status <= 599:
                raise ModelError("MODEL_SERVER_ERROR", retryable=True) from exc
            raise ModelError("MODEL_HTTP_ERROR") from exc
        except TimeoutError as exc:
            raise ModelError("MODEL_TIMEOUT", retryable=True) from exc
        except URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise ModelError("MODEL_TIMEOUT", retryable=True) from exc
            raise ModelError("MODEL_CONNECTION") from exc
        except (OSError, ValueError) as exc:
            raise ModelError("MODEL_CONNECTION") from exc
        try:
            return parse_decision(decode(raw), replay_reasoning=settings.thinking == "enabled")
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise ModelError("PROTOCOL_ERROR") from exc
