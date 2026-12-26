# Java 版 A2A 四种实现模式

> 依赖 `com.openjiuwen:agent-core-java:0.1.16`，JDK 17+、Maven 3.9+。

## 实现状态

| 方式 | 状态 | 说明 |
|---|---|---|
| 1 进程内委派 | ✅ 已实现 | `HierarchicalToolsTeam`：审批主管 → 征信核查子 Agent |
| 2 Tool 封装 | ✅ 已实现 | `LocalFunction` + `HttpClient`：HTTP API 封装成工具 |
| 3 A2A Server/Client | 待实现 | Java SDK 暂无 A2A 扩展（`openjiuwen.extensions.a2a`） |
| 4 网关发现 | 待实现 | 同上；agentgateway 的 A2A 代理不依赖 Java SDK |

方式 3、4 待 agent-core-java 补齐 A2A 扩展后实现。届时可参考 Python 版的 `approach3_a2a_server.py` / `approach3_a2a_client.py` 和 `approach4_*.py`。

## 运行

```bash
cd samples/31_a2a_patterns/java

# 方式 1：进程内委派
mvn compile exec:java -Dexec.mainClass=approach1.Approach1Inprocess

# 方式 2：Tool 封装（需先启动 Python 远程 Agent 服务）
cd ../python && python approach2_tool_wrap.py &
cd ../java
mvn compile exec:java -Dexec.mainClass=approach2.Approach2ToolWrap
```

## 验收

```bash
mvn test                      # 规则单测（不调模型）
mvn -Preal-model test         # 单测 + 真实模型集成测试
```

环境变量与仓库其它 Java 样例一致：`API_BASE`、`API_KEY`、`MODEL_NAME`、`MODEL_PROVIDER`。
方式 2 额外支持 `REMOTE_AGENT_URL` 环境变量（默认 `http://127.0.0.1:9999/credit`）。

## 注意点

- 方式 1 用 `HierarchicalToolsTeam`，框架自动把子 Agent 注册为父可调用的工具，无需手动封装；
- 方式 2 的 `LocalFunction` 内部用 JDK 17 `HttpClient` 调远程 HTTP API，无额外依赖；
- 两种方式都调用真实模型（LM Studio 或云端网关），验收断言锚结构性事实，不断言措辞。
