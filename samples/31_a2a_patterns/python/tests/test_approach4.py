"""UT: 方式 4 网关发现 —— 注册中心 + 自注册 + 能力搜索 + 降级 + 自动清除。"""
import asyncio
import os
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

_HAS_REGISTRY = os.getenv("REGISTRY_RUNNING", "").lower() in ("1", "true", "yes")


class RegistryLogicTest(unittest.TestCase):
    """注册中心逻辑: 注册/搜索/心跳/注销/自动清除。"""

    def setUp(self):
        from approach4_registry import _registry
        _registry.clear()

    def test_register_and_list(self):
        from approach4_registry import app
        from fastapi.testclient import TestClient
        client = TestClient(app)
        client.post("/register", json={
            "agent_id": "test", "name": "test", "description": "测试",
            "gateway_url": "http://localhost:3000/", "tags": ["测试"]})
        resp = client.get("/agents")
        self.assertEqual(resp.json()["count"], 1)

    def test_keyword_search(self):
        from approach4_registry import app
        from fastapi.testclient import TestClient
        client = TestClient(app)
        client.post("/register", json={
            "agent_id": "c1", "name": "credit", "description": "征信摘要查询",
            "gateway_url": "http://localhost:3001/", "tags": ["征信", "credit"]})
        client.post("/register", json={
            "agent_id": "f1", "name": "fraud", "description": "欺诈风险评估",
            "gateway_url": "http://localhost:3002/", "tags": ["欺诈", "fraud"]})
        self.assertEqual(len(client.get("/agents", params={"keyword": "征信"}).json()["agents"]), 1)
        self.assertEqual(len(client.get("/agents", params={"keyword": "欺诈"}).json()["agents"]), 1)

    def test_tag_search(self):
        from approach4_registry import app
        from fastapi.testclient import TestClient
        client = TestClient(app)
        client.post("/register", json={
            "agent_id": "a1", "name": "a1", "description": "t",
            "gateway_url": "http://localhost:3001/", "tags": ["征信"]})
        client.post("/register", json={
            "agent_id": "a2", "name": "a2", "description": "t",
            "gateway_url": "http://localhost:3002/", "tags": ["欺诈"]})
        self.assertEqual(len(client.get("/agents", params={"tag": "征信"}).json()["agents"]), 1)

    def test_heartbeat(self):
        from approach4_registry import app, _registry
        from fastapi.testclient import TestClient
        client = TestClient(app)
        client.post("/register", json={
            "agent_id": "hb", "name": "hb", "description": "t",
            "gateway_url": "http://localhost:3000/", "tags": []})
        old = _registry["hb"]["last_heartbeat"]
        time.sleep(0.1)
        self.assertEqual(client.post("/heartbeat", json={"agent_id": "hb"}).status_code, 200)
        self.assertGreater(_registry["hb"]["last_heartbeat"], old)

    def test_deregister(self):
        from approach4_registry import app, _registry
        from fastapi.testclient import TestClient
        client = TestClient(app)
        client.post("/register", json={
            "agent_id": "del", "name": "del", "description": "t",
            "gateway_url": "http://localhost:3000/", "tags": []})
        self.assertEqual(len(_registry), 1)
        client.delete("/register/del")
        self.assertEqual(len(_registry), 0)

    def test_deregister_not_found(self):
        from approach4_registry import app
        from fastapi.testclient import TestClient
        client = TestClient(app)
        self.assertEqual(client.delete("/register/nope").status_code, 404)

    def test_health(self):
        from approach4_registry import app
        from fastapi.testclient import TestClient
        client = TestClient(app)
        self.assertEqual(client.get("/health").json()["total_agents"], 0)

    def test_heartbeat_not_found(self):
        from approach4_registry import app
        from fastapi.testclient import TestClient
        client = TestClient(app)
        self.assertEqual(client.post("/heartbeat", json={"agent_id": "nope"}).status_code, 404)

    def test_direct_url_field(self):
        """注册信息应包含 direct_url（降级用）。"""
        from approach4_registry import app, _registry
        from fastapi.testclient import TestClient
        client = TestClient(app)
        client.post("/register", json={
            "agent_id": "d1", "name": "d1", "description": "t",
            "gateway_url": "http://gw:3001/", "direct_url": "http://direct:9991/",
            "card_url": "http://gw:3001/.well-known/agent-card.json", "tags": []})
        self.assertEqual(_registry["d1"]["direct_url"], "http://direct:9991/")


class AgentRegistrationTest(unittest.TestCase):
    """Agent 自注册参数。"""

    def test_credit_agent_config(self):
        from approach4_credit_agent import AGENT_ID, LISTEN_PORT, DIRECT_URL
        self.assertEqual(AGENT_ID, "credit-bureau-agent")
        self.assertEqual(LISTEN_PORT, 9991)
        self.assertIn("9991", DIRECT_URL)

    def test_fraud_agent_config(self):
        from approach4_fraud_agent import AGENT_ID, LISTEN_PORT, DIRECT_URL
        self.assertEqual(AGENT_ID, "fraud-check-agent")
        self.assertEqual(LISTEN_PORT, 9992)
        self.assertIn("9992", DIRECT_URL)

    def test_credit_agent_registry_url(self):
        from approach4_credit_agent import REGISTRY_URL
        self.assertIn("9000", REGISTRY_URL)

    def test_credit_agent_has_direct_url(self):
        from approach4_credit_agent import DIRECT_URL, GATEWAY_URL
        self.assertNotEqual(DIRECT_URL, GATEWAY_URL)

    def test_credit_agent_register_is_async(self):
        import inspect
        from approach4_credit_agent import _register_to_registry
        self.assertTrue(inspect.iscoroutinefunction(_register_to_registry))


class ClientSearchTest(unittest.TestCase):
    """客户端搜索和选择逻辑。"""

    def test_select_credit_by_tags(self):
        from approach4_client import select_agent
        agents = [
            {"name": "credit-agent", "description": "征信核查",
             "tags": ["征信", "credit"], "skills": [], "status": "online"},
            {"name": "fraud-agent", "description": "反欺诈",
             "tags": ["欺诈", "fraud"], "skills": [], "status": "online"},
        ]
        selected = select_agent(agents, "征信")
        self.assertEqual(selected["name"], "credit-agent")

    def test_select_fraud_by_tags(self):
        from approach4_client import select_agent
        agents = [
            {"name": "credit-agent", "description": "征信",
             "tags": ["征信"], "skills": [], "status": "online"},
            {"name": "fraud-agent", "description": "反欺诈",
             "tags": ["欺诈"], "skills": [], "status": "online"},
        ]
        selected = select_agent(agents, "欺诈")
        self.assertEqual(selected["name"], "fraud-agent")

    def test_select_by_skills(self):
        """skills 也参与评分。"""
        from approach4_client import select_agent
        agents = [
            {"name": "agent-a", "description": "通用",
             "tags": [], "skills": [{"name": "征信查询", "description": "信用评分"}],
             "status": "online"},
            {"name": "agent-b", "description": "通用",
             "tags": [], "skills": [{"name": "欺诈检测", "description": "风险"}],
             "status": "online"},
        ]
        selected = select_agent(agents, "征信")
        self.assertEqual(selected["name"], "agent-a")

    def test_select_skips_offline(self):
        from approach4_client import select_agent
        agents = [
            {"name": "offline", "description": "征信", "tags": ["征信"],
             "skills": [], "status": "offline"},
            {"name": "online", "description": "征信", "tags": ["征信"],
             "skills": [], "status": "online"},
        ]
        selected = select_agent(agents, "征信")
        self.assertEqual(selected["name"], "online")

    def test_select_fallback(self):
        from approach4_client import select_agent
        agents = [{"name": "a", "description": "未知", "tags": [],
                   "skills": [], "status": "online"}]
        self.assertIsNotNone(select_agent(agents, "未知需求"))


class GatewayConfigTest(unittest.TestCase):
    def test_yaml_exists(self):
        self.assertTrue((Path(__file__).resolve().parents[1] / "approach4_gateway.yaml").exists())

    def test_yaml_content(self):
        content = (Path(__file__).resolve().parents[1] / "approach4_gateway.yaml").read_text("utf-8")
        for s in ["9991", "9992", "3001", "3002", "a2a: {}"]:
            self.assertIn(s, content)


@unittest.skipUnless(_HAS_REGISTRY, "需要完整环境 (REGISTRY_RUNNING=1)")
class IntegrationTest(unittest.TestCase):
    def test_full_flow(self):
        from approach4_client import search_agents, select_agent, call_agent
        agents = asyncio.run(search_agents(keyword="征信"))
        self.assertGreater(len(agents), 0)
        selected = select_agent(agents, "征信")
        self.assertIsNotNone(selected)
        text = asyncio.run(call_agent(selected, "C1001"))
        self.assertTrue(text.strip())


if __name__ == "__main__":
    unittest.main()
