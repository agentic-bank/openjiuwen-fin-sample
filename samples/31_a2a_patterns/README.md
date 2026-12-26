# A2A 四种实现模式 —— 从进程内委派到网关发现

> 新结构场景样例：`python/` 用开源 **openjiuwen Agent Core**（`openjiuwen==0.1.16`），`java/` 用 **agent-core-java**（`com.openjiuwen:agent-core-java:0.1.16`）。方式 3、4 仅 Python（Java SDK 暂无 A2A 扩展，`java/README.md` 标注待实现）。
>
> 交互由**运行样例的人**完成：客户编号、审批需求由运行者输入。验收全部写在 UT 中。

## 场景

信贷审批助手需要查询客户征信信息。征信核查作为独立能力，以四种不同方式被审批助手调用——从最简单的进程内直接调用，到通过网关自动发现并选择合适的远程 Agent。

四种方式按复杂度递进，使用统一业务场景便于横向对比：

| 方式 | 一句话 | 进程关系 | 调用方是否知道对方是 Agent |
|---|---|---|---|
| 1 进程内委派 | 审批助手把征信核查子 Agent 当工具调 | 同进程 | 是 |
| 2 Tool/MCP 封装 | 远程 Agent 的 API 封装成工具，审批助手调工具 | 跨进程 | **否**（视为工具） |
| 3 A2A Server/Client | 征信核查发布为 A2A 服务，标准协议调用 | 跨进程 | 是 |
| 4 网关发现 | agentgateway 代理多个 Agent，客户端发现并选择 | 跨进程 + 网关 | 是 |

## 目录结构

```text
samples/31_a2a_patterns/
├── README.md                             本文件：总览 + 四种方式对比
├── python/
│   ├── approach1_inprocess.py            方式1：进程内 Agent-as-Tool 委派
│   ├── approach2_tool_wrap.py            方式2：REST Tool 封装远程 Agent
│   ├── approach3_a2a_server.py           方式3：A2A 服务端（后台线程）
│   ├── approach3_a2a_client.py           方式3：A2A 客户端调用
│   ├── approach4_credit_agent.py         方式4：征信核查 A2A Agent (:9991)
│   ├── approach4_fraud_agent.py          方式4：反欺诈 A2A Agent (:9992)
│   ├── approach4_client.py               方式4：客户端发现→选择→调用
│   ├── approach4_gateway.yaml            方式4：agentgateway 配置
│   └── tests/
│       ├── test_approach1.py             方式1 规则单测 + 真实模型集成测试
│       ├── test_approach2.py             方式2 规则单测 + 真实模型集成测试
│       ├── test_approach3.py             方式3 规则单测 + 真实模型集成测试
│       └── test_approach4.py             方式4 规则单测 + 真实模型集成测试
└── java/
    ├── pom.xml
    ├── src/main/java/approach1/          方式1：HierarchicalToolsTeam 委派
    ├── src/main/java/approach2/          方式2：LocalFunction + HTTP 封装
    ├── src/test/java/approach1/          JUnit 验收
    ├── src/test/java/approach2/
    └── README.md                         方式3、4 待实现说明
```

## 四种方式详解

### 方式 1 · 进程内委派（`approach1_inprocess.py`）

审批助手 ReActAgent 通过 `@tool` 注册了一个 `consult_credit_bureau` 工具；工具函数体内调用 `Runner.run_agent(bureau_agent, ...)` 把子 Agent 当工具调，子 Agent 返回征信摘要后父 Agent 继续推理给出审批建议。

- **Python API**：`@tool` + `Runner.run_agent` + `ReActAgent`
- **Java API**：`HierarchicalToolsTeam.addAgent(card, provider, parentAgentId)`，框架自动注册子 Agent 为父可调用工具

### 方式 2 · Tool/MCP 封装（`approach2_tool_wrap.py`）

征信核查 Agent 跑在独立进程，暴露 HTTP API。审批助手通过 `@tool` 函数（内部 `httpx.post`）调用远程 API——**审批助手不知道对方是 Agent**，只看到一个普通工具。

- **Python API**：`@tool` + `httpx` + `ReActAgent`
- **Java API**：`LocalFunction` + HTTP 客户端

### 方式 3 · A2A Server/Client（`approach3_a2a_server.py` + `approach3_a2a_client.py`）

征信核查通过 `A2AServer` 发布为标准 A2A 服务（JSON-RPC + Agent Card）；审批助手通过 `A2AClient` 获取 Agent Card 并按 A2A 协议调用。本样例是 [sample 16](../16_a2a_interop/) 的新结构升级版：handler 内部调用真实模型（16 用硬编码），业务与验收分离。

- **Python API**：`openjiuwen.extensions.a2a.A2AServer` + `A2AClient`
- **关键踩坑**：客户端 card 必须用 `a2a.types.AgentCard`（带 `supported_interfaces`），不能用 jiuwen 的

### 方式 4 · 网关发现（`approach4_*.py`）

[agentgateway](https://github.com/agentgateway/agentgateway)（Linux Foundation，6.8k stars，Rust）作为 A2A 代理，配置多个路由指向不同后端 Agent。客户端用 a2a SDK 的 `A2ACardResolver` 从网关拉取每张 Agent Card，对比 skills 选择合适的 Agent，再通过网关调用。

- **组件**：agentgateway binary（外部基础设施）+ `A2AServer`（后端 Agent）+ `A2ACardResolver`（发现）+ `A2AClient`（调用）
- **发现机制**：A2A 协议原生的 Well-Known URI（`/.well-known/agent-card.json`），由 `A2ACardResolver` 自动拉取
- **网关能力**：Agent Card URL 重写、A2A 协议感知日志、安全（JWT/限流/TLS）

## 对比矩阵

| 维度 | 方式1 | 方式2 | 方式3 | 方式4 |
|---|---|---|---|---|
| 进程关系 | 同进程 | 跨进程 | 跨进程 | 跨进程 + 网关 |
| 协议 | 函数调用 | HTTP | A2A JSON-RPC | A2A + Well-Known URI |
| 调用方知道对方是 Agent | 是 | 否 | 是 | 是 |
| 需要 Agent Card | 否 | 否 | 是 | 是（网关拉取） |
| 动态发现 | 否 | 否 | 否 | 是（Card Resolver） |
| 生产级基础设施 | 否 | 否 | 否 | 是（agentgateway） |
| Python | ✅ | ✅ | ✅ | ✅ |
| Java | ✅ | ✅ | 待实现 | 待实现 |

## 运行

### 前提

Python 3.11+，OpenAI 兼容模型服务（默认连本机 LM Studio）：

```bash
pip install -U "openjiuwen[a2a]" a2a-sdk httpx
```

环境变量与仓库其它 Python 样例一致：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `API_BASE` | `http://127.0.0.1:1234/v1` | OpenAI 兼容模型服务 |
| `API_KEY` | `lm-studio` | 模型服务密钥 |
| `MODEL_NAME` | `google/gemma-4-e2b` | 模型名 |
| `MODEL_PROVIDER` | `openai` | 客户端类型 |

方式 4 额外需要 agentgateway binary（见方式 4 README 章节）。

### 各方式运行

```bash
cd samples/31_a2a_patterns/python

# 方式1：进程内委派
python approach1_inprocess.py

# 方式2：先起远程 Agent 服务，再跑客户端
python approach2_tool_wrap.py

# 方式3：先起 A2A 服务端，再跑客户端（两个终端）
python approach3_a2a_server.py    # 终端1：服务端
python approach3_a2a_client.py    # 终端2：客户端

# 方式4：先起 agentgateway + 后端 Agent，再跑客户端
# 详见方式 4 章节
```

### 验收（UT）

```bash
cd samples/31_a2a_patterns/python
python -m unittest discover -s tests -v
```

## 注意点

- 方式 3、4 依赖 `a2a` SDK（`pip install a2a-sdk`）和 `openjiuwen[a2a]` extras；
- 方式 3 是 sample 16 的升级版（handler 调真实模型、新结构、UT 验收）；16 保留不动；
- 方式 4 的 agentgateway 是外部 Rust binary（基础设施），不是 Python 代码依赖——类比 Nginx 之于 Web 服务；
- 四种方式各自独立，可单独运行；`tests/` 目录下的 UT 可通过 `run_all_samples.py` 统一回归。
