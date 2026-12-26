"""方式 4 · 网关发现客户端 —— 注册中心搜索 + 网关拉取 Agent Card + 按需调用。

完整链路:
  1. GET /agents?keyword=征信 → 注册中心返回匹配的 Agent（含 gateway_url, card_url, direct_url）
  2. A2ACardResolver(card_url) → 从 agentgateway 拉取真实 Agent Card（URL 被网关重写）
  3. A2AClient(card) → 经网关调用 Agent → 真实模型推理
  4. 如果网关不可达，降级为 direct_url 直连 Agent

运行前提:
  1. 注册中心: python approach4_registry.py (:9000)
  2. agentgateway: Docker 或本地 binary (:3001/:3002)
  3. Agent 服务: approach4_credit_agent.py / approach4_fraud_agent.py

运行: python approach4_client.py
"""
import asyncio
import os

import httpx

REGISTRY_URL = os.getenv("REGISTRY_URL", "http://127.0.0.1:9000")


async def search_agents(keyword: str = "", tag: str = "") -> list[dict]:
    """通过注册中心搜索 Agent。"""
    params = {}
    if keyword:
        params["keyword"] = keyword
    if tag:
        params["tag"] = tag
    async with httpx.AsyncClient() as http:
        resp = await http.get(f"{REGISTRY_URL}/agents", params=params, timeout=5)
        return resp.json().get("agents", [])


def select_agent(agents: list[dict], need: str) -> dict | None:
    """根据需求文本 + Agent 的 tags/skills/description 综合评分选择。"""
    need_lower = need.lower()
    best, best_score = None, 0
    for a in agents:
        if a.get("status") != "online":
            continue
        score = 0
        # tags 精确匹配（权重 3）
        for tag in a.get("tags", []):
            if tag.lower() in need_lower:
                score += 3
        # skills 匹配（权重 2）
        for skill in a.get("skills", []):
            skill_text = (skill.get("name", "") + " " + skill.get("description", "")).lower()
            for word in need_lower.split():
                if word in skill_text:
                    score += 2
        # description 匹配（权重 1）
        desc = (a.get("description") or "").lower()
        for word in need_lower.split():
            if word in desc:
                score += 1
        if score > best_score:
            best, best_score = a, score
    if best is None:
        for a in agents:
            if a.get("status") == "online":
                return a
    return best


async def resolve_card(agent: dict) -> tuple[str, object | None]:
    """尝试从 agentgateway 拉取真实 Agent Card。

    返回 (call_url, card_or_none):
    - 网关可达: call_url = 网关重写后的 URL, card = A2ACardResolver 拉取的 Card
    - 网关不可达: call_url = direct_url (降级直连), card = None
    """
    from a2a.client.card_resolver import A2ACardResolver

    card_url = agent.get("card_url", "")
    gateway_url = agent.get("gateway_url", "")
    direct_url = agent.get("direct_url", "")

    # 尝试从网关拉取 Agent Card
    if card_url:
        try:
            base_url = card_url.rsplit("/.well-known/", 1)[0]
            async with httpx.AsyncClient() as http:
                resolver = A2ACardResolver(
                    httpx_client=http, base_url=base_url,
                    agent_card_path="/.well-known/agent-card.json")
                card = await resolver.get_agent_card()
                # 从 Card 中提取 URL（已被网关重写）
                interfaces = getattr(card, "supported_interfaces", None) or []
                if interfaces:
                    rewritten_url = getattr(interfaces[0], "url", gateway_url)
                    return rewritten_url, card
                return gateway_url, card
        except Exception as e:
            print(f"  [降级] 网关拉取 Card 失败 ({type(e).__name__}): {e}")
            if direct_url:
                print(f"  [降级] 使用直连 URL: {direct_url}")
                return direct_url, None
            return gateway_url, None

    # 无 card_url，直接用 gateway_url
    return gateway_url, None


async def call_agent(agent: dict, customer_id: str) -> str:
    """调用选中的 Agent：先经网关，网关不可达则降级直连。"""
    from a2a.types import AgentCard as SdkAgentCard, AgentInterface
    from openjiuwen.extensions.a2a.a2a_client import A2AClient

    call_url, fetched_card = await resolve_card(agent)

    # 如果从网关拉到了真实 Card，直接用它；否则用注册信息构造
    if fetched_card:
        name = getattr(fetched_card, "name", agent["name"])
        desc = getattr(fetched_card, "description", agent.get("description", ""))
        sdk_card = SdkAgentCard(
            name=name, description=desc, version="1.0.0",
            supported_interfaces=[AgentInterface(
                url=call_url, protocol_binding="JSONRPC", protocol_version="1.0")])
    else:
        sdk_card = SdkAgentCard(
            name=agent["name"], description=agent.get("description", ""), version="1.0.0",
            supported_interfaces=[AgentInterface(
                url=call_url, protocol_binding="JSONRPC", protocol_version="1.0")])

    client = A2AClient(card=sdk_card)
    result = await client.invoke({
        "query": f"请提供客户 {customer_id} 的核查结果",
        "conversation_id": "approach4-client"})
    text = "".join(
        p.text for a in (getattr(result, "artifacts", None) or [])
        for p in (a.parts or []) if p.text) or str(result)
    return text


async def main():
    customer_id = input("客户编号> ").strip()
    if not customer_id:
        customer_id = "C1001"
        print(f"未输入，使用默认客户编号: {customer_id}")

    need = input("核查需求（征信/欺诈）> ").strip()
    if not need:
        need = "征信"
        print(f"未输入，默认查询: {need}")

    print(f"\n=== 1. 向注册中心搜索 Agent（keyword='{need}'）===")
    agents = await search_agents(keyword=need)
    if not agents:
        print(f"  未找到匹配 '{need}' 的 Agent，列出所有在线 Agent...")
        agents = await search_agents()
    for a in agents:
        tags = ", ".join(a.get("tags", []))
        print(f"  [{a.get('status', '?')}] {a['name']}: {a.get('description', '')[:40]}  tags=[{tags}]")

    if not agents:
        print("\n未找到任何 Agent。请确认注册中心 (:9000) 和 Agent 服务已启动。")
        return

    print(f"\n=== 2. 选择最匹配的 Agent ===")
    selected = select_agent(agents, need)
    if selected is None:
        print("无在线 Agent 可用。")
        return
    print(f"  选中: {selected['name']}")
    print(f"  网关 URL: {selected.get('gateway_url', '?')}")
    print(f"  直连 URL: {selected.get('direct_url', '?')}")

    print(f"\n=== 3. 从 agentgateway 拉取 Agent Card ===")
    print("  尝试 A2ACardResolver 从网关拉取...")
    # resolve_card 在 call_agent 内部调用，这里先展示意图

    print(f"\n=== 4. 调用 {selected['name']}（经网关或降级直连）===")
    print("等待响应（首次调用需等模型推理）...\n")
    text = await call_agent(selected, customer_id)
    print("=== 核查结果 ===")
    print(text)


if __name__ == "__main__":
    asyncio.run(main())
