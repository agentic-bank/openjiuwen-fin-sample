"""方式 3 · A2A 服务端 —— 征信核查 Agent 发布为 A2A 服务（JSON-RPC + Agent Card）。

使用开源 openjiuwen Agent Core（v0.1.16）真实 API:
- A2AServer: 把本地 Agent 发布为 A2A 服务
- invoke_handler: 内部调用真实 ReActAgent（升级 sample 16 的硬编码 handler）

与 sample 16 的区别:
- handler 调用真实模型（16 用硬编码文本）
- 新结构规范（业务与验收分离，UT 验收）
- 服务端可独立运行

运行: python approach3_a2a_server.py
"""
import asyncio
import os
import threading

from openjiuwen.core.controller.schema.task import TaskStatus
from openjiuwen.core.foundation.llm import ModelClientConfig, ModelRequestConfig
from openjiuwen.core.runner import Runner
from openjiuwen.core.single_agent import AgentCard, ReActAgent, ReActAgentConfig
from openjiuwen.core.single_agent.schema.agent_result import AgentResult, Artifact, Part
from openjiuwen.extensions.a2a.a2a_server import A2AServer

API_BASE = os.getenv("API_BASE", "http://127.0.0.1:1234/v1")
API_KEY = os.getenv("API_KEY", "lm-studio")
MODEL_NAME = os.getenv("MODEL_NAME", "google/gemma-4-e2b")
MODEL_PROVIDER = os.getenv("MODEL_PROVIDER", "openai")

LISTEN_HOST = "127.0.0.1"
LISTEN_PORT = 8791
INTERFACE_URL = f"http://{LISTEN_HOST}:{LISTEN_PORT}/a2a/jsonrpc/"
AGENT_ID = "credit-bureau-agent"

_bureau_agent: ReActAgent | None = None


def _build_bureau_agent() -> ReActAgent:
    return ReActAgent(card=AgentCard(
        id="credit_bureau_agent", name="credit_bureau_agent",
        description="征信核查智能体: 提供客户征信摘要查询")).configure(ReActAgentConfig(
        model_client_config=ModelClientConfig(
            client_provider=MODEL_PROVIDER, api_base=API_BASE, api_key=API_KEY,
            timeout=600, max_retries=1, verify_ssl=False),
        model_config_obj=ModelRequestConfig(model_name=MODEL_NAME, temperature=0.2),
        prompt_template=[{"role": "system", "content": (
            "你是征信核查助手。收到客户编号后，输出征信摘要，"
            "包括信用评分、逾期情况和受理建议。格式简洁，不要编造。")}],
        max_iterations=3))


async def bureau_handler(payload: dict) -> AgentResult:
    """征信核查 A2A 服务处理: 调用真实 ReActAgent 返回征信摘要。"""
    global _bureau_agent
    if _bureau_agent is None:
        _bureau_agent = _build_bureau_agent()
    query = str(payload.get("query", ""))
    result = await Runner.run_agent(
        agent=_bureau_agent,
        inputs={"query": query, "conversation_id": payload.get("conversation_id", "approach3")})
    text = result.get("output", "")
    return AgentResult(
        status=TaskStatus.COMPLETED,
        artifacts=[Artifact(parts=[Part(text=text)])])


async def run_server():
    """启动 A2A 服务，阻塞直到 Ctrl+C。"""
    card = AgentCard(
        id=AGENT_ID, name=AGENT_ID,
        description="征信中心智能体: 提供客户征信摘要查询",
        interface_url=INTERFACE_URL)
    server = A2AServer(
        agent_card=card, adapter_id=AGENT_ID,
        invoke_handler=bureau_handler, rpc_url="/a2a/jsonrpc/")
    print(f"=== 征信中心 A2A 服务已上线: {INTERFACE_URL} ===")
    await server.start(host=LISTEN_HOST, port=LISTEN_PORT, log_level="warning")


def start_server_in_thread() -> threading.Thread:
    """在后台线程启动 A2A 服务（供 UT 和客户端调用）。"""
    def serve():
        asyncio.run(run_server())
    t = threading.Thread(target=serve, daemon=True)
    t.start()
    return t


async def main():
    await run_server()


if __name__ == "__main__":
    asyncio.run(main())
