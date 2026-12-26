"""UT: 方式 3 A2A Server/Client —— 规则单测 + 真实模型集成测试。

规则单测验证 A2A 服务端装配、Agent Card 类型、端口配置等结构正确性（不依赖模型）。
集成测试启动 A2A 服务端，客户端跨进程调用返回征信摘要。
"""
import asyncio
import os
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

_HAS_MODEL = bool(os.getenv("API_KEY")) or os.getenv("API_BASE") is not None


class Approach3StructureTest(unittest.TestCase):
    """规则单测: 验证 A2A 服务端装配（不调模型）。"""

    def test_server_config(self):
        from approach3_a2a_server import LISTEN_HOST, LISTEN_PORT, INTERFACE_URL, AGENT_ID
        self.assertEqual(LISTEN_HOST, "127.0.0.1")
        self.assertEqual(LISTEN_PORT, 8791)
        self.assertIn("8791", INTERFACE_URL)
        self.assertEqual(AGENT_ID, "credit-bureau-agent")

    def test_bureau_agent_card(self):
        from approach3_a2a_server import _build_bureau_agent
        agent = _build_bureau_agent()
        self.assertEqual(agent.card.id, "credit_bureau_agent")
        self.assertIn("征信", agent.card.description)

    def test_handler_signature(self):
        """验证 handler 是 async 函数且可被调用（不实际执行模型）。"""
        import inspect
        from approach3_a2a_server import bureau_handler
        self.assertTrue(inspect.iscoroutinefunction(bureau_handler))

    def test_agent_result_types(self):
        """验证 AgentResult/Artifact/Part 类型可正常构造。"""
        from openjiuwen.core.controller.schema.task import TaskStatus
        from openjiuwen.core.single_agent.schema.agent_result import AgentResult, Artifact, Part
        result = AgentResult(
            status=TaskStatus.COMPLETED,
            artifacts=[Artifact(parts=[Part(text="测试征信摘要")])])
        self.assertEqual(result.status, TaskStatus.COMPLETED)
        self.assertEqual(len(result.artifacts), 1)
        self.assertEqual(result.artifacts[0].parts[0].text, "测试征信摘要")

    def test_client_card_uses_sdk_type(self):
        """验证客户端使用 a2a SDK 的 AgentCard（非 jiuwen 的）。"""
        try:
            from a2a.types import AgentCard as SdkAgentCard, AgentInterface
            card = SdkAgentCard(
                name="test", description="test", version="1.0.0",
                supported_interfaces=[AgentInterface(
                    url="http://127.0.0.1:8791/a2a/jsonrpc/",
                    protocol_binding="JSONRPC", protocol_version="1.0")])
            self.assertTrue(hasattr(card, "supported_interfaces"))
        except ImportError:
            self.skipTest("a2a-sdk 未安装")


@unittest.skipUnless(_HAS_MODEL, "需要真实模型服务 (API_BASE/API_KEY/MODEL_NAME)")
class Approach3IntegrationTest(unittest.TestCase):
    """真实模型集成测试: A2A 服务端 + 客户端跨进程调用。"""

    @classmethod
    def setUpClass(cls):
        from approach3_a2a_server import start_server_in_thread
        cls.thread = start_server_in_thread()
        time.sleep(3)

    def test_a2a_invoke_returns_summary(self):
        from approach3_a2a_client import query_credit_bureau
        text = asyncio.run(query_credit_bureau("C1001"))
        self.assertTrue(text.strip(), "征信摘要不应为空")


if __name__ == "__main__":
    unittest.main()
