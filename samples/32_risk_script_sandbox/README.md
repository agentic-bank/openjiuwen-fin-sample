# 样例 32 · 风控脚本沙箱执行 —— 三种隔离级别的代码沙箱对比

> Java 版适配 `com.openjiuwen:agent-core-java:0.1.16`；Python 版待实现。

## 场景

银行风控分析师提交 Python 风控计算脚本（如偿债收入比 DTI 计算），Agent 加载「风控脚本执行」技能（Skill），按技能指引在沙箱中执行脚本并返回结果。提供三种隔离级别递增的沙箱方式，让开发者直观对比不同隔离级别的实现与适用场景。

## 三种沙箱方式

| 沙箱类型 | 技术方案 | 隔离级别 | 适用场景 |
|---|---|---|---|
| **1. 本地目录沙箱** | 框架 `SysOperation(mode=LOCAL)` + `LocalWorkConfig(sandboxRoot, restrictToSandbox, dangerousPatterns)` | 目录级路径限制 + 危险模式拦截 | 可信内部脚本 |
| **2. WASM 沙箱** | Chicory 纯 Java WASM 运行时（`com.dylibso.chicory:runtime:1.7.5`），进程内执行预编译 WAT 模块 | 语言级隔离：无主机文件/网络/系统调用 | 半可信脚本 |
| **3. 虚拟机沙箱** | Docker Java SDK（`docker-java:3.7.1`），容器内执行 Python 脚本，内存限制 + 网络禁用 | OS 级完全隔离 | 不可信脚本 |

## 目录结构

```text
samples/32_risk_script_sandbox/
├── README.md                          本文件
├── python/
│   └── README.md                      Python 版待实现
└── java/
    ├── pom.xml                        Maven 依赖（agent-core-java + chicory + docker-java）
    ├── README.md                      Java 版运行前提、交互说明、实测输出
    ├── src/
    │   ├── main/
    │   │   ├── java/
    │   │   │   ├── RiskScriptSandbox.java     业务入口：输入需求+选沙箱→Agent执行
    │   │   │   └── SandboxBackends.java       三种沙箱后端实现
    │   │   └── resources/
    │   │       ├── logback-risk-sandbox.xml
    │   │       ├── dti_calc.wat              WASM 源码（WebAssembly Text）
    │   │       ├── dti_calc.wasm             编译后的 WASM 二进制（197 bytes）
    │   │       └── skills/risk_script_exec/
    │   │           ├── SKILL.md              技能定义
    │   │           └── scripts/dti_calc.py   DTI 计算脚本
    │   └── test/java/
    │       ├── LocalSandboxTest.java          本地沙箱 UT
    │       ├── WasmSandboxTest.java           WASM 沙箱 UT
    │       ├── VmSandboxTest.java             虚拟机沙箱 UT
    │       └── RiskScriptSandboxIntegrationTest.java  真实模型集成测试
```

## Agent + Skill 流程

1. **运行者输入**：风控计算需求（如"月收入20000，既有月债3000，本次月供6000，计算DTI"）+ 沙箱类型选择（1/2/3）
2. **Agent 读技能**：`agent.registerSkill(skillsDir)` → 框架注入技能提示 → Agent 用 `read_file` 读 `SKILL.md`
3. **Agent 调工具**：Agent 调用 `execute_in_sandbox(sandbox_type, income, existing_debt, new_payment)` 工具
4. **沙箱执行**：`SandboxBackends.execute()` 分发到对应后端
5. **返回结果**：Agent 将 DTI 计算结果组织为风控意见输出

## 交互步骤（运行者每步输入什么、输出什么）

| 步骤 | 终端显示 | 运行者输入 | Agent 输出 |
|---|---|---|---|
| 1 | `风控计算需求>` | 月收入20000，既有月债3000，本次月供6000，计算DTI | — |
| 2 | `选择沙箱类型（1=本地目录 2=WASM 3=虚拟机）>` | 1（或 2、3） | — |
| 3 | — | — | Agent 读技能 → 调 execute_in_sandbox → 返回风控意见 |

## 运行方式

```bash
cd samples/32_risk_script_sandbox/java
mvn -q compile exec:java
```

模型配置（环境变量）：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `API_BASE` | `http://127.0.0.1:1234/v1` | OpenAI 兼容网关地址 |
| `API_KEY` | `lm-studio` | 网关密钥 |
| `MODEL_NAME` | `google/gemma-4-e4b` | 模型名 |
| `MODEL_PROVIDER` | `openai` | 客户端类型 |

## 验收方式

```bash
cd samples/32_risk_script_sandbox/java
mvn test                         # 离线 UT（WASM 沙箱 4 项 + 本地沙箱 3 项）
mvn -Preal-model test            # 含真实模型集成测试（需模型服务可用）
```

### 实测结果（真实运行）

```text
[INFO] Running LocalSandboxTest
Tests run: 3, Failures: 0, Errors: 0, Skipped: 0, Time elapsed: 1.330 s
[INFO] Running VmSandboxTest
Tests run: 2, Failures: 0, Errors: 0, Skipped: 0, Time elapsed: 2.308 s
[INFO] Running WasmSandboxTest
Tests run: 4, Failures: 0, Errors: 0, Skipped: 0, Time elapsed: 0.184 s

Tests run: 9, Failures: 0, Errors: 0, Skipped: 0
BUILD SUCCESS
```

- **本地目录沙箱**：3/3 通过。`SysOperation(LOCAL)` 执行 DTI Python 脚本，stdout 返回正确 JSON（DTI=45.0%、above_50=false）。
- **WASM 沙箱**：4/4 通过。Chicory 进程内 WASM 运行时执行 `calculate_dti` 和 `is_above_50` 函数，结果与 Python 脚本一致（DTI=45.0%、raw_ratio=0.45）。
- **虚拟机沙箱**：2/2 通过。Docker 容器内执行 Python 脚本，`python:3.11-slim` 镜像从镜像站拉取，容器执行后自动销毁，结果正确（DTI=45.0%）。
- **集成测试**（`-Preal-model`）：需模型服务（`localhost:1234`），当前环境未运行 LM Studio。

## 性能基准测试

运行 `SandboxBenchmark`（1 次 warmup + 20 次计时），对比三种沙箱的启动时长与执行效率：

```bash
cd samples/32_risk_script_sandbox/java
mvn -q dependency:build-classpath "-Dmdep.outputFile=target/cp.txt"
java -cp "target/classes;$(cat target/cp.txt)" SandboxBenchmark
```

### 性能对比表（实测）

| 指标 | 本地目录沙箱 | WASM(每次parse) | WASM(缓存Instance) | 虚拟机沙箱 |
|---|---|---|---|---|
| **冷启动 (ms)** | 243.32 | 1.72 | 0.05 | 667.70 |
| **热执行 avg (ms)** | 215.35 | 1.28 | 0.09 | 666.77 |
| **热执行 min (ms)** | 186.53 | 0.91 | 0.04 | 587.65 |
| **热执行 max (ms)** | 274.35 | 2.54 | 0.35 | 766.77 |
| **热执行 median (ms)** | 210.56 | 1.09 | 0.07 | 664.85 |
| **热执行 p95 (ms)** | 250.48 | 2.31 | 0.14 | 742.93 |
| **启动开销 (ms)** | 27.97 | 0.44 | -0.04 | 0.94 |
| **吞吐量 (ops/s)** | 5 | 783 | 11,699 | 1 |
| **标准差 (ms)** | 25.65 | 0.43 | 0.07 | 50.47 |
| **隔离级别** | 目录级路径限制 | 语言级(WASM) | 语言级(WASM) | OS级(容器) |
| **进程创建** | 是(Python子进程) | 否(进程内) | 否(进程内) | 是(容器进程) |
| **内存开销** | 中(子进程) | 极低(进程内) | 极低(进程内) | 高(容器) |
| **网络隔离** | 否 | 是(无网络API) | 是(无网络API) | 是(network=none) |
| **文件系统隔离** | 路径限制+模式拦截 | 完全隔离 | 完全隔离 | 完全隔离 |

### 性能分析

- **WASM(缓存Instance)** 最快：0.09ms/次、11,699 ops/s —— 进程内 WASM 函数调用，无子进程/容器开销，适合高频重复计算。
- **WASM(每次parse)** 次之：1.28ms/次、783 ops/s —— 每次重新解析 WASM 二进制并创建 Instance，解析开销 ~0.44ms，适合低频单次执行。
- **本地目录沙箱** 中等：215ms/次、5 ops/s —— Python 子进程启动+执行，主要瓶颈在子进程创建与 Python 解释器初始化。
- **虚拟机沙箱** 最慢：667ms/次、1 ops/s —— Docker 容器创建+启动+Python 执行+销毁，每次调用约 0.6-0.8 秒。

### 隔离 vs 性能权衡

```
性能 ↑
 │  WASM(缓存)     WASM(每次parse)
 │    ~0.09ms         ~1.3ms
 │
 │           本地目录沙箱
 │            ~215ms
 │
 │                    虚拟机沙箱
 │                     ~667ms
 └──────────────────────────────────→ 隔离强度
  进程内           目录级          OS级
```

**选型建议**：
- 可信内部脚本 → 本地目录沙箱（简单直接，框架原生）
- 高频半可信计算 → WASM 沙箱缓存 Instance（极速，完全隔离）
- 低频半可信计算 → WASM 沙箱每次 parse（安全，无状态）
- 不可信外部脚本 → 虚拟机沙箱（最强隔离，可接受高延迟）

## 代码讲解

### 三种沙箱后端（SandboxBackends.java）

| 后端 | 关键 API | 说明 |
|---|---|---|
| `executeLocal` | `SysOperationCard(LOCAL) + LocalWorkConfig(sandboxRoot, restrictToSandbox, dangerousPatterns)` → `sysOp.code().executeCode(script, "python", 30, null, null)` | 框架原生 API；Python 子进程执行，路径限制覆盖 fs/shell |
| `executeWasm` | `Parser.parse(wasmBytes)` → `Instance.builder(module).build()` → `instance.export("calculate_dti").apply(longBits...)` | Chicory 纯 Java WASM 运行时；f64 参数用 `Double.doubleToRawLongBits()` 传递 |
| `executeVm` | `DockerClientImpl + ApacheDockerHttpClient` → `createContainerCmd("python:3.11-slim").withCmd("python","-c",script).withHostConfig(memory=128MB, network=none)` → `waitContainer + logContainer + removeContainer` | Docker Java SDK；容器级隔离，内存限制 + 网络禁用 |

### WASM 模块（dti_calc.wat → dti_calc.wasm）

WAT 源码定义两个函数：
- `calculate_dti(income, debt, payment) -> f64`：返回 `(debt + payment) / income`
- `is_above_50(income, debt, payment) -> i32`：返回 DTI > 0.5 ? 1 : 0

编译方式：`python -c "from wasmtime import wat2wasm; ..."` 生成 197 字节 WASM 二进制。

### Agent 构建（RiskScriptSandbox.java）

| 关键点 | API | 说明 |
|---|---|---|
| SysOperation | `SysOperationCard(LOCAL) + LocalWorkConfig` → `Runner.resourceMgr().addSysOperation()` | 为技能提供 read_file 文件操作底座 |
| 技能注册 | `agent.registerSkill(skillsDir)` | 注册 `skills/risk_script_exec/` 下的 SKILL.md |
| 工具注册 | `LocalFunction(card, inputs -> SandboxBackends.execute(...))` → `Runner.resourceMgr().addTool()` | `execute_in_sandbox` 工具分发到三种沙箱 |
| Agent 运行 | `Runner.runAgent(agent, Map.of("query", ...), null, null)` | 同步执行，返回 Map |

## 注意点

- **WASM 沙箱执行的是 WASM 字节码，不是 Python 源码**：WAT 模块实现了等价的 DTI 计算逻辑。生产环境如需在 WASM 中执行任意 Python，可使用 Pyodide（CPython 编译为 WASM）或 RustPython WASM。
- **虚拟机沙箱需要 Docker 和 python:3.11-slim 镜像**：首次运行需 `docker pull python:3.11-slim`。网络受限时测试自动跳过。
- **Firecracker 替代**：Linux 生产环境可用 Firecracker microVM 替代 Docker，提供更强的 VM 级隔离。框架的 `OperationMode.SANDBOX + SandboxGatewayConfig` 可对接 E2B（基于 Firecracker 的云沙箱服务）。
- **LOCAL 模式的隔离边界**：`fs`/`shell` 严格校验沙箱路径；`code` 是本机 Python 子进程，可读写沙箱外文件（与样例 15 实测一致）。不可信代码必须用 WASM 或 VM 沙箱。
- **Chicory 依赖两个模块**：`com.dylibso.chicory:wasm`（解析器）和 `com.dylibso.chicory:runtime`（运行时），缺一不可。
