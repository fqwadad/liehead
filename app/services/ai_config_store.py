"""Windows 当前用户加密的本地 AI 配置；不把 API Key 明文写入磁盘。"""

import ctypes
import json
import os
from ctypes import wintypes
from pathlib import Path
from uuid import uuid4

from app.database import DATA_DIR
from app.services.ai_provider import AIConfig, AIConfigurationError


CONFIG_PATH = DATA_DIR / "ai-config.bin"


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def _dpapi(data: bytes, *, decrypt: bool) -> bytes:
    if os.name != "nt":
        raise AIConfigurationError("网页保存密钥目前仅支持 Windows；其他系统请使用环境变量")
    source_buffer = ctypes.create_string_buffer(data)
    source = _Blob(len(data), ctypes.cast(source_buffer, ctypes.POINTER(ctypes.c_ubyte)))
    result = _Blob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    name = "CryptUnprotectData" if decrypt else "CryptProtectData"
    function = getattr(crypt32, name)
    function.argtypes = (
        [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.POINTER(_Blob), ctypes.c_void_p,
         ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
        if decrypt else
        [ctypes.POINTER(_Blob), wintypes.LPCWSTR, ctypes.POINTER(_Blob), ctypes.c_void_p,
         ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
    )
    function.restype = wintypes.BOOL
    if not function(ctypes.byref(source), None, None, None, None, 0x1, ctypes.byref(result)):
        raise AIConfigurationError("无法读取或保存加密的 AI 配置，请检查 Windows 用户权限")
    try:
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree(ctypes.cast(result.pbData, ctypes.c_void_p))


class AIConfigStore:
    def __init__(self, path: Path = CONFIG_PATH):
        self.path = path

    def load(self) -> AIConfig:
        if not self.path.exists():
            return AIConfig.from_env()
        try:
            payload = json.loads(_dpapi(self.path.read_bytes(), decrypt=True))
            return AIConfig(payload["base_url"], payload["model"], payload["api_key"])
        except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
            raise AIConfigurationError("本机 AI 配置无法解密，请重新保存配置") from exc

    def save(self, config: AIConfig) -> None:
        config.validate()
        encoded = json.dumps({
            "base_url": config.base_url, "model": config.model, "api_key": config.api_key,
        }, ensure_ascii=False).encode("utf-8")
        encrypted = _dpapi(encoded, decrypt=False)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(f".{self.path.name}.{uuid4().hex}.tmp")
        try:
            temporary.write_bytes(encrypted)
            temporary.replace(self.path)
        finally:
            temporary.unlink(missing_ok=True)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
