"""方式 2 · Tool/MCP 封装 —— 远程 Agent 的 API 封装成工具，审批助手调工具。

使用开源 openjiuwen Agent Core（v0.1.16）真实 API:
- @tool + RestfulApi: 把远程 Agent 的 HTTP API 包装成工具
- ReActAgent: 审批助手调用工具，不知道对方是 Agent

场景: 征信核查 Agent 跑在独立进程（HTTP 服务），审批助手通过工具调用其 API。
       审批助手不感知对方是 Agent——只看到一个普通工具。

运行: python approach2_tool_wrap.py
"""
import asyncio
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

os.environ.setdefault("SSRF_PROTECT_ENABLED", "false")

from openjiuwen.core.foundation.llm import ModelClientConfig, ModelRequestConfig
from openjiuwen.core.foundation.tool import RestfulApi, RestfulApiCard, tool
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
    """征信核查 Agent: 独立进程，通过 HTTP API 对外提供服务。"""
    return ReActAgent(card=AgentCard(
        id="credit_bureau_agent", name="credit_bureau_agent",
        description="征信核查智能体")).configure(ReActAgentConfig(
        model_client_config=_model_cfg(),
        model_config_obj=ModelRequestConfig(model_name=MODEL_NAME, temperature=0.2),
        prompt_template=[{"role": "system", "content": (
            "你是征信核查助手。收到客户编号后，输出征信摘要，"
            "包括信用评分、逾期情况和受理建议。格式简洁，不要编造。")}],
        max_iterations=3))


_bureau_agent: ReActAgent | None = None


async def _bureau_query(customer_id: str) -> str:
    """调用征信核查 Agent，返回摘要文本。"""
    global _bureau_agent
    if _bureau_agent is None:
        _bureau_agent = _build_bureau_agent()
    result = await Runner.run_agent(
        agent=_bureau_agent,
        inputs={"query": f"请提供客户 {customer_id} 的征信摘要", "conversation_id": "approach2"})
    return result.get("output", "")


class BureauHTTPHandler(BaseHTTPRequestHandler):
    """HTTP handler: /credit?customer_id=C1001 → 征信摘要。"""

    def log_message(self, *a):
        pass

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path != "/credit":
            self.send_response(404)
            self.end_headers()
            return
        customer_id = parse_qs(parsed.query).get("customer_id", [""])[0]
        if not customer_id:
            self.send_response(400)
            self.end_headers()
            return
        summary = asyncio.new_event_loop().run_until_complete(_bureau_query(customer_id))
        body = json.dumps({"customer_id": customer_id, "summary": summary},
                          ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def start_bureau_server() -> tuple[str, threading.Thread, ThreadingHTTPServer]:
    """启动征信核查 HTTP 服务（后台线程），返回 (url, thread, server)。"""
    server = ThreadingHTTPServer(("127.0.0.1", 0), BureauHTTPHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}/credit"
    return url, thread, server


def build_credit_tool(server_url: str) -> RestfulApi:
    """把征信核查 HTTP API 包装成 RestfulApi 工具——审批助手只看到工具，不知道对方是 Agent。"""
    card = RestfulApiCard(
        id="credit_bureau_tool", name="query_credit_summary",
        description="查询客户征信摘要（信用评分、逾期情况、受理建议）",
        input_params={"type": "object",
                      "properties": {"customer_id": {"type": "string", "description": "客户编号"}},
                      "required": ["customer_id"]},
        url=server_url,
        method="GET",
    )
    return RestfulApi(card=card)


def build_approval_agent(credit_tool: RestfulApi) -> ReActAgent:
    """审批助手 Agent: 调用征信工具后给出审批建议。"""
    agent = ReActAgent(card=AgentCard(
        id="approval_agent", name="approval_agent",
        description="信贷审批助手")).configure(ReActAgentConfig(
        model_client_config=_model_cfg(),
        model_config_obj=ModelRequestConfig(model_name=MODEL_NAME, temperature=0.2),
        prompt_template=[{"role": "system", "content": (
            "你是信贷审批助手。收到客户审批请求后：\n"
            "1. 先调用 query_credit_summary 工具查询客户征信（参数 customer_id）\n"
            "2. 根据征信摘要给出审批建议\n"
            "不要编造征信信息，必须基于工具返回结果回答。")}],
        max_iterations=4))
    agent.ability_manager.add_ability(credit_tool.card, credit_tool)
    return agent


async def run_approval(customer_id: str) -> str:
    """跑一次审批: 启动远程 Agent 服务 → 审批助手调工具 → 返回审批建议。"""
    url, thread, server = start_bureau_server()
    try:
        credit_tool = build_credit_tool(url)
        agent = build_approval_agent(credit_tool)
        result = await Runner.run_agent(
            agent=agent,
            inputs={"query": f"客户 {customer_id} 申请贷款，请查询征信并给出审批建议。",
                    "conversation_id": "approach2"})
        return result.get("output", "")
    finally:
        server.shutdown()


async def main():
    customer_id = input("客户编号> ").strip()
    if not customer_id:
        customer_id = "C1001"
        print(f"未输入，使用默认客户编号: {customer_id}")
    print(f"\n=== 审批助手开始处理客户 {customer_id} 的申请 ===")
    print("(征信核查 Agent 作为独立 HTTP 服务运行，审批助手通过工具调用)")
    opinion = await run_approval(customer_id)
    print("\n=== 审批建议 ===")
    print(opinion)


if __name__ == "__main__":
    asyncio.run(main())
