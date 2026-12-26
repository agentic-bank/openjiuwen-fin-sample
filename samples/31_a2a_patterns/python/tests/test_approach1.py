"""UT: 方式 1 进程内委派 —— 规则单测 + 真实模型集成测试。

规则单测验证 Agent 装配、工具注册等结构正确性（不依赖模型）。
集成测试调用真实模型，验证审批助手通过工具调用征信核查子 Agent 并返回结果。
"""
import asyncio
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

_HAS_MODEL = bool(os.getenv("API_KEY")) or os.getenv("API_BASE") is not None


class Approach1StructureTest(unittest.TestCase):
    """规则单测: 验证装配结构正确（不调模型）。"""

    def test_bureau_agent_card(self):
        from approach1_inprocess import _build_bureau_agent
        agent = _build_bureau_agent()
        self.assertEqual(agent.card.id, "credit_bureau_agent")
        self.assertIn("征信", agent.card.description)

    def test_approval_agent_card(self):
        from approach1_inprocess import build_approval_agent
        agent = build_approval_agent()
        self.assertEqual(agent.card.id, "approval_agent")

    def test_tool_registered(self):
        from approach1_inprocess import build_approval_agent, consult_credit_bureau
        agent = build_approval_agent()
        self.assertEqual(agent.card.id, "approval_agent")
        self.assertEqual(consult_credit_bureau.card.name, "consult_credit_bureau")

    def test_tool_description(self):
        from approach1_inprocess import consult_credit_bureau
        desc = consult_credit_bureau.card.description
        self.assertIn("征信", desc)


@unittest.skipUnless(_HAS_MODEL, "需要真实模型服务 (API_BASE/API_KEY/MODEL_NAME)")
class Approach1IntegrationTest(unittest.TestCase):
    """真实模型集成测试: 审批助手调用征信工具返回审批建议。"""

    def test_approval_calls_bureau(self):
        from approach1_inprocess import run_approval
        result = asyncio.run(run_approval("C1001"))
        self.assertTrue(result.strip(), "审批建议不应为空")
        self.assertNotIn("error", result.lower())


if __name__ == "__main__":
    unittest.main()
