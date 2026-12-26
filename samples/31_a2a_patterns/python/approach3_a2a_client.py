"""方式 3 · A2A 客户端 —— 审批助手通过 A2A 协议调用征信核查 Agent。

使用开源 openjiuwen Agent Core（v0.1.16）真实 API:
- A2AClient: 跨进程调用远程 A2A Agent
- 客户端 card 用 a2a SDK 的 AgentCard（带 supported_interfaces）

关键踩坑（沿用 sample 16）:
- 客户端 card 必须用 a2a.types.AgentCard（SDK 类型），不能用 jiuwen 的 AgentCard
- jiuwen 的 AgentCard 没有 supported_interfaces 字段，传错会 RuntimeError

运行: 先启动 approach3_a2a_server.py，再运行本文件。
       python approach3_a2a_client.py
"""
import asyncio
import os
import time

from openjiuwen.extensions.a2a.a2a_client import A2AClient

SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8791
INTERFACE_URL = f"http://{SERVER_HOST}:{SERVER_PORT}/a2a/jsonrpc/"
AGENT_ID = "credit-bureau-agent"


async def query_credit_bureau(customer_id: str) -> str:
    """通过 A2A 协议调用征信核查 Agent，返回征信摘要文本。"""
    from a2a.types import AgentCard as SdkAgentCard, AgentInterface

    sdk_card = SdkAgentCard(
        name=AGENT_ID, description="征信中心智能体", version="1.0.0",
        supported_interfaces=[AgentInterface(
            url=INTERFACE_URL, protocol_binding="JSONRPC", protocol_version="1.0")])
    client = A2AClient(card=sdk_card)
    result = await client.invoke({
        "query": f"请提供客户 {customer_id} 的征信摘要",
        "conversation_id": "approach3-client"})
    text = "".join(
        p.text for a in (getattr(result, "artifacts", None) or [])
        for p in (a.parts or []) if p.text) or str(result)
    return text


async def main():
    customer_id = input("客户编号> ").strip()
    if not customer_id:
        customer_id = "C1001"
        print(f"未输入，使用默认客户编号: {customer_id}")

    print(f"\n=== 通过 A2A 协议调用征信核查 Agent ===")
    print(f"目标: {INTERFACE_URL}")
    print("等待服务端响应（首次调用需等模型推理）...\n")

    text = await query_credit_bureau(customer_id)
    print("=== 征信摘要 ===")
    print(text)


if __name__ == "__main__":
    asyncio.run(main())
