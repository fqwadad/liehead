"""可替换的 AI Provider；当前实现兼容 Chat Completions 风格接口。"""

import json
import os
from dataclasses import dataclass
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class AIConfigurationError(ValueError):
    pass


class AIProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class AIConfig:
    base_url: str
    model: str
    api_key: str

    @classmethod
    def from_env(cls) -> "AIConfig":
        return cls(
            base_url=os.getenv("LIEHEAD_AI_BASE_URL", "").strip(),
            model=os.getenv("LIEHEAD_AI_MODEL", "").strip(),
            api_key=os.getenv("LIEHEAD_AI_API_KEY", "").strip(),
        )

    def validate(self) -> None:
        if not self.base_url or not self.model or not self.api_key:
            raise AIConfigurationError("请先配置 AI 接口地址、模型和 API Key")
        if any(ord(char) < 32 for char in self.base_url + self.api_key):
            raise AIConfigurationError("AI 接口地址或 API Key 包含无效字符")
        try:
            url = urlsplit(self.base_url)
        except ValueError as exc:
            raise AIConfigurationError("AI 接口地址格式无效") from exc
        localhost = url.hostname in {"localhost", "127.0.0.1", "::1"}
        if (
            (url.scheme != "https" and not (url.scheme == "http" and localhost))
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise AIConfigurationError("AI 接口地址必须是 HTTPS；本机服务可使用 HTTP")
        if any(char.isspace() for char in self.model):
            raise AIConfigurationError("模型名称不能包含空白字符")


class AIProvider(Protocol):
    def generate(self, system_prompt: str, user_prompt: str) -> str: ...


class OpenAICompatibleProvider:
    def __init__(self, config: AIConfig):
        config.validate()
        self.config = config

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        payload = json.dumps({
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
        }).encode("utf-8")
        request = Request(
            self.config.base_url.rstrip("/") + "/chat/completions",
            data=payload,
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=20) as response:
                raw = response.read(1024 * 1024 + 1)
        except HTTPError as exc:
            raise AIProviderError(f"模型服务返回 HTTP {exc.code}，请检查地址、模型和密钥") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise AIProviderError("无法连接模型服务，请检查网络和接口地址") from exc
        if len(raw) > 1024 * 1024:
            raise AIProviderError("模型服务响应过大")
        try:
            content = json.loads(raw)["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AIProviderError("模型服务响应格式不符合 Chat Completions 接口") from exc
        if not isinstance(content, str) or not content.strip():
            raise AIProviderError("模型服务没有返回可用文字")
        return content.strip()
