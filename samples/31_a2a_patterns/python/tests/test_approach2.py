"""UT: 方式 2 Tool/MCP 封装 —— 规则单测 + 真实模型集成测试。

规则单测验证 HTTP 服务启动、工具 Card 构建等结构正确性（不依赖模型）。
集成测试验证审批助手通过工具调用远程 Agent 并返回结果。
"""
import asyncio
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

_HAS_MODEL = bool(os.getenv("API_KEY")) or os.getenv("API_BASE") is not None


class Approach2StructureTest(unittest.TestCase):
    """规则单测: 验证 HTTP 服务和工具装配（不调模型）。"""

    def test_bureau_agent_card(self):
        from approach2_tool_wrap import _build_bureau_agent
        agent = _build_bureau_agent()
        self.assertEqual(agent.card.id, "credit_bureau_agent")

    def test_credit_tool_card(self):
        from approach2_tool_wrap import build_credit_tool
        tool = build_credit_tool("http://127.0.0.1:9999/credit")
        self.assertEqual(tool.card.name, "query_credit_summary")
        self.assertIn("征信", tool.card.description)

    def test_credit_tool_url(self):
        from approach2_tool_wrap import build_credit_tool
        tool = build_credit_tool("http://127.0.0.1:9999/credit")
        self.assertEqual(tool.card.url, "http://127.0.0.1:9999/credit")

    def test_credit_tool_input_params(self):
        from approach2_tool_wrap import build_credit_tool
        tool = build_credit_tool("http://127.0.0.1:9999/credit")
        params = tool.card.input_params
        self.assertIn("customer_id", params.get("properties", {}))
        self.assertIn("customer_id", params.get("required", []))

    def test_approval_agent_has_tool(self):
        from approach2_tool_wrap import build_approval_agent, build_credit_tool
        tool = build_credit_tool("http://127.0.0.1:9999/credit")
        agent = build_approval_agent(tool)
        self.assertEqual(agent.card.id, "approval_agent")
        self.assertEqual(tool.card.name, "query_credit_summary")

    def test_http_server_starts(self):
        from approach2_tool_wrap import start_bureau_server
        url, thread, server = start_bureau_server()
        try:
            self.assertIn("127.0.0.1", url)
            self.assertTrue(url.endswith("/credit"))
            self.assertTrue(thread.is_alive())
        finally:
            server.shutdown()


@unittest.skipUnless(_HAS_MODEL, "需要真实模型服务 (API_BASE/API_KEY/MODEL_NAME)")
class Approach2IntegrationTest(unittest.TestCase):
    """真实模型集成测试: 审批助手通过工具调用远程 Agent。"""

    def test_approval_via_tool(self):
        from approach2_tool_wrap import run_approval
        result = asyncio.run(run_approval("C1001"))
        self.assertTrue(result.strip(), "审批建议不应为空")
        self.assertNotIn("error", result.lower())


if __name__ == "__main__":
    unittest.main()
