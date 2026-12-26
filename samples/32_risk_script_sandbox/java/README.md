# Java 版风控脚本沙箱执行

> 适配 `com.openjiuwen:agent-core-java:0.1.16` + `com.dylibso.chicory:runtime:1.7.5` + `com.github.docker-java:docker-java-core:3.7.1`

## 运行前提

- JDK 17+、Maven 3.9+
- Python 3.11+（本地目录沙箱需要，系统 PATH 可用）
- Docker Desktop（虚拟机沙箱需要，需先 `docker pull python:3.11-slim`）
- OpenAI 兼容模型服务（集成测试需要）

## 运行

```bash
cd samples/32_risk_script_sandbox/java
mvn -q compile exec:java
```

按提示输入：
1. `风控计算需求>` — 例如：月收入20000，既有月债3000，本次月供6000，计算DTI
2. `选择沙箱类型（1=本地目录 2=WASM 3=虚拟机）>` — 输入 1、2 或 3

## 验收

```bash
mvn test                   # 离线 UT
mvn -Preal-model test      # 含真实模型集成测试
```

### 实测结果

```text
LocalSandboxTest:   3/3 通过（DTI=45.0%、DTI=90%、脚本生成）
WasmSandboxTest:    4/4 通过（DTI=45.0%、DTI=90%、DTI=0%、raw_ratio=0.45）
VmSandboxTest:      2/2 通过（DTI=45.0%、DTI=90%；python:3.11-slim 镜像已拉取）
IntegrationTest:    需模型服务（-Preal-model），当前环境未运行 LM Studio
```

## 依赖说明

| 依赖 | 版本 | 用途 |
|---|---|---|
| `com.openjiuwen:agent-core-java` | 0.1.16 | Agent Core SDK（SysOperation、Skill、Runner） |
| `com.dylibso.chicory:wasm` | 1.7.5 | WASM 解析器（Parser、WasmModule） |
| `com.dylibso.chicory:runtime` | 1.7.5 | WASM 运行时（Instance、ExportFunction） |
| `com.github.docker-java:docker-java-core` | 3.7.1 | Docker Java SDK 核心 |
| `com.github.docker-java:docker-java-transport-httpclient5` | 3.7.1 | Docker HTTP 传输层 |
