"""方式 1 · 进程内委派 —— 审批助手通过 Agent-as-Tool 调用征信核查子 Agent。

使用开源 openjiuwen Agent Core（v0.1.16）真实 API:
- @tool + Runner.run_agent: 把子 Agent 包装为父 Agent 可调用的工具
- ReActAgent: 父子各自配真实模型，子 Agent 返回征信摘要后父 Agent 继续推理

场景: 审批助手接收客户审批请求，需要征信核查能力。
       征信核查作为本地子 Agent，被审批助手以工具方式直接调用（同进程）。

运行: python approach1_inprocess.py
"""
import asyncio
import os

from openjiuwen.core.foundation.llm import ModelClientConfig, ModelRequestConfig
from openjiuwen.core.foundation.tool import tool
from openjiuwen.core.runner import Runner
from openjiuwen.core.single_agent import AgentCard, ReActAgent, ReActAgentConfig

API_BASE = os.getenv("API_BASE", "http://127.0.0.1:1234/v1")
API_KEY = os.getenv("API_KEY", "lm-studio")
MODEL_NAME = os.getenv("MODEL_NAME", "google/gemma-4-e2b")
MODEL_PROVIDER = os.getenv("MODEL_PROVIDER", "openai")


def _model_cfg() -> ModelClientConfig:
    return ModelClientConfig(
        client_provider=MODEL_PROVIDER, api_base=API_BASE, api_key=API_KEY,
        timeout=600, max_retries=1, verify_ssl=False)


def _build_bureau_agent() -> ReActAgent:
    """征信核查子 Agent: 接收客户编号，返回征信摘要。"""
    agent = ReActAgent(card=AgentCard(
        id="credit_bureau_agent", name="credit_bureau_agent",
        description="征信核查智能体: 提供客户征信摘要查询")).configure(ReActAgentConfig(
        model_client_config=_model_cfg(),
        model_config_obj=ModelRequestConfig(model_name=MODEL_NAME, temperature=0.2),
        prompt_template=[{"role": "system", "content": (
            "你是征信核查助手。收到客户编号后，输出该客户的征信摘要，"
            "包括信用评分、逾期情况和受理建议。格式简洁，不要编造数据。")}],
        max_iterations=3))
    return agent


_bureau_agent: ReActAgent | None = None


@tool(description=(
    "查询客户征信摘要。入参为客户编号（如 C1001），"
    "返回征信摘要文本（信用评分、逾期情况、受理建议）。"))
async def consult_credit_bureau(customer_id: str) -> str:
    """调用征信核查子 Agent，返回征信摘要。"""
    global _bureau_agent
    if _bureau_agent is None:
        _bureau_agent = _build_bureau_agent()
    result = await Runner.run_agent(
        agent=_bureau_agent,
        inputs={"query": f"请提供客户 {customer_id} 的征信摘要", "conversation_id": "approach1"})
    return result.get("output", "")


def build_approval_agent() -> ReActAgent:
    """审批助手 Agent: 接收审批请求，调用征信核查工具后给出审批建议。"""
    agent = ReActAgent(card=AgentCard(
        id="approval_agent", name="approval_agent",
        description="信贷审批助手: 查询征信后给出审批建议")).configure(ReActAgentConfig(
        model_client_config=_model_cfg(),
        model_config_obj=ModelRequestConfig(model_name=MODEL_NAME, temperature=0.2),
        prompt_template=[{"role": "system", "content": (
            "你是信贷审批助手。收到客户审批请求后：\n"
            "1. 先调用 consult_credit_bureau 工具查询客户征信（参数 customer_id）\n"
            "2. 根据征信摘要给出审批建议\n"
            "不要编造征信信息，必须基于工具返回结果回答。")}],
        max_iterations=4))
    agent.ability_manager.add_ability(consult_credit_bureau.card, consult_credit_bureau)
    return agent


async def run_approval(customer_id: str) -> str:
    """跑一次审批: 审批助手调用征信核查子 Agent，返回审批建议。"""
    agent = build_approval_agent()
    result = await Runner.run_agent(
        agent=agent,
        inputs={"query": f"客户 {customer_id} 申请贷款，请查询征信并给出审批建议。",
                "conversation_id": "approach1"})
    return result.get("output", "")


async def main():
    customer_id = input("客户编号> ").strip()
    if not customer_id:
        customer_id = "C1001"
        print(f"未输入，使用默认客户编号: {customer_id}")
    print(f"\n=== 审批助手开始处理客户 {customer_id} 的申请 ===")
    opinion = await run_approval(customer_id)
    print("\n=== 审批建议 ===")
    print(opinion)


if __name__ == "__main__":
    asyncio.run(main())
