"""方式 4 · 征信核查 A2A Agent 服务（:9991）—— 自注册到注册中心。

启动顺序: A2A 服务先上线 → 再向注册中心注册 → 心跳保活。
注册使用 async httpx，不阻塞事件循环。
注册信息含 gateway_url（经网关）和 direct_url（网关不可达时降级）。

运行: python approach4_credit_agent.py
"""
import asyncio
import os
import threading
import time

import httpx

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
LISTEN_PORT = 9991
AGENT_ID = "credit-bureau-agent"

REGISTRY_URL = os.getenv("REGISTRY_URL", "http://127.0.0.1:9000")
GATEWAY_URL = os.getenv("GATEWAY_URL", f"http://127.0.0.1:3001/a2a/jsonrpc/")
GATEWAY_CARD_URL = os.getenv("GATEWAY_CARD_URL", f"http://127.0.0.1:3001/.well-known/agent-card.json")
DIRECT_URL = f"http://{LISTEN_HOST}:{LISTEN_PORT}/a2a/jsonrpc/"

_bureau_agent: ReActAgent | None = None


def _build_agent() -> ReActAgent:
    return ReActAgent(card=AgentCard(
        id=AGENT_ID, name=AGENT_ID,
        description="征信核查智能体: 提供客户征信摘要查询")).configure(ReActAgentConfig(
        model_client_config=ModelClientConfig(
            client_provider=MODEL_PROVIDER, api_base=API_BASE, api_key=API_KEY,
            timeout=600, max_retries=1, verify_ssl=False),
        model_config_obj=ModelRequestConfig(model_name=MODEL_NAME, temperature=0.2),
        prompt_template=[{"role": "system", "content": (
            "你是征信核查助手。收到客户编号后，输出征信摘要，"
            "包括信用评分、逾期情况和受理建议。格式简洁，不要编造。")}],
        max_iterations=3))


async def credit_handler(payload: dict) -> AgentResult:
    global _bureau_agent
    if _bureau_agent is None:
        _bureau_agent = _build_agent()
    query = str(payload.get("query", ""))
    result = await Runner.run_agent(
        agent=_bureau_agent,
        inputs={"query": query, "conversation_id": payload.get("conversation_id", "approach4")})
    text = result.get("output", "")
    return AgentResult(
        status=TaskStatus.COMPLETED,
        artifacts=[Artifact(parts=[Part(text=text)])])


async def _register_to_registry():
    """向注册中心注册自己（async，不阻塞事件循环）。"""
    async with httpx.AsyncClient() as http:
        for attempt in range(3):
            try:
                resp = await http.post(f"{REGISTRY_URL}/register", json={
                    "agent_id": AGENT_ID,
                    "name": AGENT_ID,
                    "description": "征信核查智能体: 提供客户征信摘要查询",
                    "gateway_url": GATEWAY_URL,
                    "card_url": GATEWAY_CARD_URL,
                    "direct_url": DIRECT_URL,
                    "skills": [{"id": "credit-query", "name": "征信查询",
                                "description": "查询客户信用评分、逾期情况和受理建议"}],
                    "tags": ["征信", "credit", "信用", "评分"],
                }, timeout=5)
                print(f"[注册] {AGENT_ID} -> Registry: {resp.status_code}")
                return
            except Exception as e:
                if attempt < 2:
                    print(f"[注册] 重试 {attempt + 1}/3: {e}")
                    await asyncio.sleep(2)
                else:
                    print(f"[注册] {AGENT_ID} -> Registry 失败（已重试3次）: {e}")


def _heartbeat_loop():
    """后台心跳线程（sync，不影响 async 主循环）。"""
    while True:
        time.sleep(15)
        try:
            httpx.post(f"{REGISTRY_URL}/heartbeat",
                       json={"agent_id": AGENT_ID}, timeout=3)
        except Exception:
            pass


def _deregister():
    """从注册中心注销。"""
    try:
        httpx.delete(f"{REGISTRY_URL}/register/{AGENT_ID}", timeout=3)
        print(f"[注销] {AGENT_ID} -> Registry: OK")
    except Exception:
        pass


async def main():
    card = AgentCard(
        id=AGENT_ID, name=AGENT_ID,
        description="征信核查智能体: 提供客户征信摘要查询",
        interface_url=f"http://{LISTEN_HOST}:{LISTEN_PORT}/a2a/jsonrpc/")
    server = A2AServer(
        agent_card=card, adapter_id=AGENT_ID,
        invoke_handler=credit_handler, rpc_url="/a2a/jsonrpc/")

    # 1. 先启动 A2A 服务（后台任务）
    server_task = asyncio.create_task(
        server.start(host=LISTEN_HOST, port=LISTEN_PORT, log_level="warning"))
    print(f"=== 征信核查 A2A Agent 已上线: http://{LISTEN_HOST}:{LISTEN_PORT}/a2a/jsonrpc/ ===")

    # 2. 等服务绑定端口
    await asyncio.sleep(1)

    # 3. 注册到注册中心
    await _register_to_registry()

    # 4. 启动心跳
    hb = threading.Thread(target=_heartbeat_loop, daemon=True)
    hb.start()

    # 5. 等待服务结束
    try:
        await server_task
    finally:
        _deregister()


if __name__ == "__main__":
    asyncio.run(main())
