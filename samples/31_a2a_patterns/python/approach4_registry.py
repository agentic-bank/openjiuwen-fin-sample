"""方式 4 · Agent 注册中心 —— Agent 自注册 + 能力搜索 + 健康监测 + 自动清除。

业务级 HTTP 服务（FastAPI），不是框架封装。
Agent 启动时向注册中心注册自己的 Card 和能力；
客户端通过能力关键词搜索合适的 Agent。

架构:
  Agent (:9991) ──POST /register──→ Registry (:9000)
  Agent (:9992) ──POST /register──→ Registry (:9000)
  Agent (:9991) ──POST /heartbeat─→ Registry (:9000)  (每 15s)
  Client ───GET /agents?keyword=征信──→ Registry → 返回匹配的 Agent 清单

运行: python approach4_registry.py
"""
import threading
import time

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="A2A Agent Registry", version="1.1.0")

HEARTBEAT_TIMEOUT = 30       # 秒：超过此时间无心跳则标记 offline
EVICT_AFTER = 90             # 秒：offline 超过此时间则从注册表移除
CLEANUP_INTERVAL = 10        # 秒：后台清理周期


class AgentRegistration(BaseModel):
    """Agent 注册信息。"""
    agent_id: str = Field(..., description="Agent 唯一标识")
    name: str = Field(..., description="Agent 名称")
    description: str = Field("", description="Agent 能力描述")
    gateway_url: str = Field(..., description="经 agentgateway 暴露的 URL")
    card_url: str = Field("", description="Agent Card well-known URL（经网关）")
    direct_url: str = Field("", description="Agent 直连 URL（网关不可达时降级用）")
    skills: list[dict] = Field(default_factory=list, description="技能列表")
    tags: list[str] = Field(default_factory=list, description="能力标签")


class Heartbeat(BaseModel):
    agent_id: str


_registry: dict[str, dict] = {}
_lock = threading.Lock()


def _cleanup_once():
    """执行一次清理：标记超时 Agent 为 offline，移除长期 offline 的 Agent。"""
    now = time.time()
    to_evict = []
    with _lock:
        for aid, info in _registry.items():
            elapsed = now - info["last_heartbeat"]
            if elapsed > HEARTBEAT_TIMEOUT:
                if info["status"] != "offline":
                    info["status"] = "offline"
                    info["offline_since"] = now
                if elapsed > EVICT_AFTER:
                    to_evict.append(aid)
            else:
                info["status"] = "online"
        for aid in to_evict:
            del _registry[aid]
    return to_evict


def _cleanup_loop():
    """后台定时清理线程。"""
    while True:
        time.sleep(CLEANUP_INTERVAL)
        evicted = _cleanup_once()
        for aid in evicted:
            print(f"[Registry] 自动清除过期 Agent: {aid}")


# 启动后台清理线程
_cleanup_thread = threading.Thread(target=_cleanup_loop, daemon=True)
_cleanup_thread.start()


@app.post("/register")
def register(agent: AgentRegistration):
    """Agent 自注册：启动时调用，注册自己的能力和网关 URL。"""
    with _lock:
        _registry[agent.agent_id] = {
            "agent_id": agent.agent_id,
            "name": agent.name,
            "description": agent.description,
            "gateway_url": agent.gateway_url,
            "card_url": agent.card_url,
            "direct_url": agent.direct_url,
            "skills": agent.skills,
            "tags": agent.tags,
            "last_heartbeat": time.time(),
            "status": "online",
            "offline_since": None,
        }
    return {"ok": True, "agent_id": agent.agent_id, "registered_at": time.time()}


@app.delete("/register/{agent_id}")
def deregister(agent_id: str):
    """Agent 注销：关闭时调用，从注册表移除。"""
    with _lock:
        removed = _registry.pop(agent_id, None)
    if not removed:
        raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")
    return {"ok": True, "agent_id": agent_id, "deregistered": True}


@app.post("/heartbeat")
def heartbeat(hb: Heartbeat):
    """Agent 心跳：定期调用，保持 online 状态。"""
    with _lock:
        info = _registry.get(hb.agent_id)
        if not info:
            raise HTTPException(status_code=404, detail=f"Agent {hb.agent_id} not registered")
        info["last_heartbeat"] = time.time()
        info["status"] = "online"
        info["offline_since"] = None
    return {"ok": True, "agent_id": hb.agent_id, "timestamp": time.time()}


@app.get("/agents")
def list_agents(keyword: str = "", tag: str = "", status: str = "online"):
    """能力搜索：按关键词/标签搜索可用 Agent。

    - keyword: 在 name/description/skills/tags 中全文匹配
    - tag: 精确匹配 tags
    - status: 只返回指定状态（online/offline/all）
    """
    _cleanup_once()
    keyword_lower = keyword.lower() if keyword else ""
    results = []
    with _lock:
        for info in _registry.values():
            if status and status != "all" and info["status"] != status:
                continue
            if tag and tag not in info["tags"]:
                continue
            if keyword_lower:
                searchable = " ".join([
                    info["name"], info["description"],
                    " ".join(info["tags"]),
                    " ".join(s.get("name", "") + " " + s.get("description", "")
                             for s in info["skills"]),
                ]).lower()
                if keyword_lower not in searchable:
                    continue
            results.append(dict(info))
    return {"agents": results, "count": len(results)}


@app.get("/agents/{agent_id}")
def get_agent(agent_id: str):
    _cleanup_once()
    with _lock:
        info = _registry.get(agent_id)
    if not info:
        raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")
    return dict(info)


@app.get("/health")
def health():
    with _lock:
        total = len(_registry)
        online = sum(1 for v in _registry.values() if v["status"] == "online")
    return {"status": "ok", "total_agents": total, "online_agents": online}


def start_registry(host: str = "127.0.0.1", port: int = 9000) -> threading.Thread:
    """在后台线程启动注册中心。"""
    import uvicorn
    config = uvicorn.Config(app, host=host, port=port, log_level="warning")
    server = uvicorn.Server(config)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    return t


if __name__ == "__main__":
    import uvicorn
    print("=== A2A Agent Registry v1.1 已启动: http://127.0.0.1:9000 ===")
    print(f"  心跳超时: {HEARTBEAT_TIMEOUT}s | 自动清除: {EVICT_AFTER}s | 清理周期: {CLEANUP_INTERVAL}s")
    print("  POST   /register        Agent 自注册")
    print("  DELETE /register/{id}   Agent 注销")
    print("  POST   /heartbeat       Agent 心跳")
    print("  GET    /agents          能力搜索（keyword=/tag=/status=）")
    uvicorn.run(app, host="127.0.0.1", port=9000)
