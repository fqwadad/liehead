import json
import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers.ai import get_ai_config_store, router
from app.services.ai_config_store import AIConfigStore
from app.services.ai_provider import (
    AIConfig,
    AIConfigurationError,
    OpenAICompatibleProvider,
)


class AIProviderTests(unittest.TestCase):
    def test_missing_configuration_does_not_call_provider(self):
        with tempfile.TemporaryDirectory() as folder:
            app = FastAPI()
            app.include_router(router)
            app.dependency_overrides[get_ai_config_store] = lambda: AIConfigStore(Path(folder) / "empty.bin")
            with patch.dict(os.environ, {
                "LIEHEAD_AI_BASE_URL": "", "LIEHEAD_AI_MODEL": "", "LIEHEAD_AI_API_KEY": "",
            }):
                client = TestClient(app)
                self.assertFalse(client.get("/api/v1/ai/config").json()["configured"])
                response = client.post("/api/v1/ai/test")
                self.assertEqual(response.status_code, 503)

    def test_key_is_never_returned_by_config_api(self):
        with tempfile.TemporaryDirectory() as folder:
            app = FastAPI()
            app.include_router(router)
            app.dependency_overrides[get_ai_config_store] = lambda: AIConfigStore(Path(folder) / "empty.bin")
            with patch.dict(os.environ, {
                "LIEHEAD_AI_BASE_URL": "https://example.com/v1",
                "LIEHEAD_AI_MODEL": "example-model",
                "LIEHEAD_AI_API_KEY": "private-test-key",
            }):
                response = TestClient(app).get("/api/v1/ai/config")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["configured"])
        self.assertTrue(response.json()["key_configured"])
        self.assertNotIn("private-test-key", response.text)

    def test_chat_completion_request_and_response(self):
        provider = OpenAICompatibleProvider(AIConfig(
            "https://example.com/v1", "example-model", "private-test-key"
        ))
        fake_response = BytesIO(json.dumps({
            "choices": [{"message": {"content": "连接成功"}}]
        }).encode("utf-8"))
        with patch("app.services.ai_provider.urlopen", return_value=fake_response) as mocked:
            reply = provider.generate("系统提示", "测试消息")
        self.assertEqual(reply, "连接成功")
        request = mocked.call_args.args[0]
        self.assertEqual(request.full_url, "https://example.com/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer private-test-key")
        body = json.loads(request.data)
        self.assertEqual(body["model"], "example-model")
        self.assertEqual(body["messages"][1]["content"], "测试消息")

    def test_plain_http_remote_endpoint_is_rejected(self):
        with self.assertRaises(AIConfigurationError):
            AIConfig("http://example.com/v1", "model", "key").validate()

    def test_draft_requires_confirmation_and_uses_configured_provider(self):
        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)
        body = {"task": "match", "candidate_text": "有 Python 开发经验",
                "job_text": "需要 Python", "consent": True}
        self.assertEqual(client.post("/api/v1/ai/draft", json=body).status_code, 403)
        body["consent"] = False
        self.assertEqual(client.post("/api/v1/ai/draft", json=body,
                                     headers={"X-LieHead-Request": "ai-draft"}).status_code, 403)
        body["consent"] = True
        with patch("app.routers.ai.OpenAICompatibleProvider") as provider, \
             patch("app.routers.ai.AIConfigStore.load", return_value=AIConfig(
                 "https://example.com/v1", "example-model", "test-key")):
            provider.return_value.generate.return_value = "事实匹配，仍需人工核实。"
            result = client.post("/api/v1/ai/draft", json=body,
                                 headers={"X-LieHead-Request": "ai-draft"})
        self.assertEqual(result.status_code, 200)
        self.assertIn("人工核实", result.json()["draft"])

    @unittest.skipUnless(os.name == "nt", "DPAPI is Windows-only")
    def test_web_config_is_encrypted_and_key_is_never_returned(self):
        with tempfile.TemporaryDirectory() as folder:
            store = AIConfigStore(Path(folder) / "ai-config.bin")
            app = FastAPI()
            app.include_router(router)
            app.dependency_overrides[get_ai_config_store] = lambda: store
            client = TestClient(app)
            saved = client.put("/api/v1/ai/config", json={
                "base_url": "https://example.com/v1", "model": "example-model",
                "api_key": "private-test-key",
            })
            self.assertEqual(saved.status_code, 200)
            self.assertTrue(saved.json()["configured"])
            self.assertNotIn("private-test-key", saved.text)
            self.assertNotIn(b"private-test-key", store.path.read_bytes())
            self.assertEqual(store.load().api_key, "private-test-key")
            updated = client.put("/api/v1/ai/config", json={
                "base_url": "https://example.com/v1", "model": "second-model", "api_key": None,
            })
            self.assertEqual(updated.status_code, 200)
            self.assertEqual(store.load().model, "second-model")
            self.assertEqual(store.load().api_key, "private-test-key")
            self.assertEqual(client.delete("/api/v1/ai/config").status_code, 204)
            self.assertFalse(store.path.exists())


if __name__ == "__main__":
    unittest.main()
