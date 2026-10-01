import json
import os
import unittest
from io import BytesIO
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers.ai import router
from app.services.ai_provider import (
    AIConfig,
    AIConfigurationError,
    OpenAICompatibleProvider,
)


class AIProviderTests(unittest.TestCase):
    def test_missing_configuration_does_not_call_provider(self):
        app = FastAPI()
        app.include_router(router)
        with patch.dict(os.environ, {
            "LIEHEAD_AI_BASE_URL": "",
            "LIEHEAD_AI_MODEL": "",
            "LIEHEAD_AI_API_KEY": "",
        }):
            client = TestClient(app)
            self.assertFalse(client.get("/api/v1/ai/config").json()["configured"])
            response = client.post("/api/v1/ai/test")
            self.assertEqual(response.status_code, 503)

    def test_key_is_never_returned_by_config_api(self):
        app = FastAPI()
        app.include_router(router)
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


if __name__ == "__main__":
    unittest.main()
