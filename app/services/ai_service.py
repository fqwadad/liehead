"""AI 业务入口，后续简历总结和岗位匹配均依赖同一 Provider 接口。"""

from app.services.ai_provider import AIProvider


class AIService:
    def __init__(self, provider: AIProvider):
        self.provider = provider

    def test_connection(self) -> str:
        return self.provider.generate(
            "你正在协助检查招聘助手的模型连接。",
            "请只回答：连接成功",
        )
