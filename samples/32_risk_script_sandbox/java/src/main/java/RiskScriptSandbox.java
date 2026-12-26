import com.openjiuwen.core.foundation.llm.schema.ModelClientConfig;
import com.openjiuwen.core.foundation.llm.schema.ModelRequestConfig;
import com.openjiuwen.core.foundation.tool.Tool;
import com.openjiuwen.core.foundation.tool.ToolCard;
import com.openjiuwen.core.foundation.tool.function.LocalFunction;
import com.openjiuwen.core.runner.Runner;
import com.openjiuwen.core.runner.base.TagMatchStrategy;
import com.openjiuwen.core.session.checkpointer.CheckpointerFactory;
import com.openjiuwen.core.session.checkpointer.InMemoryCheckpointer;
import com.openjiuwen.core.singleagent.ReActAgent;
import com.openjiuwen.core.singleagent.agents.ReActAgentConfig;
import com.openjiuwen.core.singleagent.schema.AgentCard;
import com.openjiuwen.core.sysop.OperationMode;
import com.openjiuwen.core.sysop.SysOperation;
import com.openjiuwen.core.sysop.SysOperationCard;
import com.openjiuwen.core.sysop.config.LocalWorkConfig;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.UncheckedIOException;
import java.net.URISyntaxException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * 风控脚本沙箱执行 Agent（Java 版）—— 在三种沙箱中执行 DTI 计算脚本。
 *
 * <p>使用开源 openjiuwen Agent Core 真实 API（com.openjiuwen:agent-core-java:0.1.16）：
 * <ul>
 *   <li>{@link ReActAgent#registerSkill} 注册「风控脚本执行」技能；</li>
 *   <li>{@code execute_in_sandbox} 工具分发到三种沙箱后端执行 DTI 计算；</li>
 *   <li>三种沙箱：本地目录沙箱（SysOperation LOCAL）、WASM 沙箱（Chicory）、虚拟机沙箱（Docker）。</li>
 * </ul>
 *
 * <p>运行：在本目录执行 {@code mvn -q compile exec:java}，按提示输入计算需求与沙箱类型。
 */
public final class RiskScriptSandbox {
    private static final String SESSION_ID = "risk-script-sandbox";
    private static final String AGENT_ID = "risk_script_sandbox_agent";
    private static final String SYSOP_ID = "risk_fs_ops";
    private static final String EXEC_TOOL = "execute_in_sandbox";

    private static final String SYSTEM_PROMPT =
            "你是银行风控脚本沙箱执行助手。开始任务前，先用 read_file 查看已装配的技能文档（SKILL.md），"
                    + "并严格按技能规定的工作流程执行。"
                    + "必须调用 execute_in_sandbox 工具执行DTI计算，传入用户指定的 sandbox_type。"
                    + "根据工具返回的 debt_service_ratio 给出风控意见："
                    + "DTI≤30%风险可控；30%<DTI≤50%需关注；DTI>50%建议拒绝或追加担保。";

    private RiskScriptSandbox() {
    }

    public static void main(String[] args) {
        BufferedReader stdin = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        CheckpointerFactory.setDefaultCheckpointer(new InMemoryCheckpointer());
        try {
            String query = readQuery(stdin);
            if (query == null) {
                return;
            }
            String sandboxType = readSandboxType(stdin);
            String fullQuery = query + "（使用沙箱类型" + sandboxType + "）";
            @SuppressWarnings("unchecked")
            Map<String, Object> result = (Map<String, Object>) Runner.runAgent(createAgent(),
                    Map.of("query", fullQuery, "conversation_id", SESSION_ID), null, null);
            System.out.println("\n=== 风控计算结果 ===");
            System.out.println(result.getOrDefault("output", ""));
        } finally {
            Runner.resourceMgr().removeTool(EXEC_TOOL, AGENT_ID, TagMatchStrategy.ALL, true);
            Runner.resourceMgr().removeSysOperation(SYSOP_ID, AGENT_ID, TagMatchStrategy.ALL, true);
            Runner.release(SESSION_ID);
            Runner.stop();
        }
    }

    // ---- Agent 构建 ----

    static ReActAgent createAgent() {
        SysOperationCard sysopCard = SysOperationCard.builder()
                .id(SYSOP_ID).name(SYSOP_ID)
                .description("Skill file operations for risk script sandbox")
                .mode(OperationMode.LOCAL)
                .workConfig(LocalWorkConfig.builder().build())
                .build();
        Runner.resourceMgr().addSysOperation(sysopCard, AGENT_ID);

        String model = env("MODEL_NAME", "google/gemma-4-e4b");
        ReActAgent agent = new ReActAgent(AgentCard.builder()
                .id(AGENT_ID).name("风控脚本沙箱执行助手")
                .description("在三种沙箱中执行风控计算脚本").build());
        agent.configure(ReActAgentConfig.builder()
                .modelName(model)
                .modelClientConfig(ModelClientConfig.builder()
                        .clientProvider(env("MODEL_PROVIDER", "openai"))
                        .apiBase(env("API_BASE", "http://127.0.0.1:1234/v1"))
                        .apiKey(env("API_KEY", "lm-studio"))
                        .timeout(600.0).maxRetries(1).verifySsl(false).build())
                .modelConfigObj(ModelRequestConfig.builder().modelName(model).temperature(0.2).build())
                .promptTemplate(List.of(Map.of("role", "system", "content", SYSTEM_PROMPT)))
                .maxIterations(5).maxParallelToolCalls(1)
                .shouldFailTaskOnToolError(true)
                .sysOperationId(sysopCard.getId())
                .build());

        Tool execTool = createExecTool();
        Runner.resourceMgr().addTool(execTool, agent.getCard().getId());
        agent.getAbilityManager().add(execTool.getCard());

        addReadFileTool(agent, sysopCard);

        Path skillsDir = resolveSkillsDir();
        agent.registerSkill(skillsDir);

        return agent;
    }

    private static Tool createExecTool() {
        ToolCard card = ToolCard.builder()
                .id(EXEC_TOOL).name(EXEC_TOOL)
                .description("在沙箱中执行DTI风控计算脚本。传入沙箱类型和计算参数，"
                        + "返回JSON格式的DTI计算结果，包括 debt_service_ratio（DTI百分比）、"
                        + "above_50_percent（是否超过50%）、total_monthly_debt_service（合计月债）等字段。")
                .inputParams(Map.of(
                        "type", "object",
                        "properties", Map.of(
                                "sandbox_type", Map.of("type", "string",
                                        "description", "沙箱类型：1=本地目录沙箱，2=WASM沙箱，3=虚拟机沙箱"),
                                "income", Map.of("type", "number", "description", "月收入（元）"),
                                "existing_debt", Map.of("type", "number", "description", "既有月债务（元）"),
                                "new_payment", Map.of("type", "number", "description", "本次月供（元）")
                        ),
                        "required", List.of("sandbox_type", "income", "existing_debt", "new_payment")
                ))
                .build();
        return new LocalFunction(card, inputs -> {
            String sandboxType = toSandboxType(inputs.get("sandbox_type"));
            double income = toDouble(inputs.get("income"));
            double debt = toDouble(inputs.get("existing_debt"));
            double payment = toDouble(inputs.get("new_payment"));
            return SandboxBackends.execute(sandboxType, income, debt, payment);
        });
    }

    @SuppressWarnings("unchecked")
    private static void addReadFileTool(ReActAgent agent, SysOperationCard sysopCard) {
        Object cardObj = Runner.resourceMgr().getSysOpToolCards(sysopCard.getId(), "fs", "read_file");
        if (cardObj instanceof ToolCard tc) {
            agent.getAbilityManager().add(tc);
        } else if (cardObj instanceof List<?> list) {
            for (Object item : list) {
                if (item instanceof ToolCard tc) {
                    agent.getAbilityManager().add(tc);
                }
            }
        } else {
            SysOperation sysOp = new SysOperation(sysopCard);
            for (ToolCard tc : sysOp.fs().listTools()) {
                if ("read_file".equals(tc.getName())) {
                    agent.getAbilityManager().add(tc);
                    break;
                }
            }
        }
    }

    private static Path resolveSkillsDir() {
        URL resource = RiskScriptSandbox.class.getResource("/skills/risk_script_exec/SKILL.md");
        if (resource != null && "file".equals(resource.getProtocol())) {
            try {
                return Path.of(resource.toURI()).getParent().getParent();
            } catch (URISyntaxException e) {
                // fall through
            }
        }
        return Path.of("src", "main", "resources", "skills");
    }

    // ---- CLI 输入 ----

    private static String readQuery(BufferedReader stdin) {
        while (true) {
            System.out.print("风控计算需求> ");
            System.out.flush();
            String line = readLine(stdin);
            if (line == null) {
                return null;
            }
            if (!line.isBlank()) {
                return line.trim();
            }
            System.out.println("请输入风控计算需求，例如：月收入20000，既有月债3000，本次月供6000，计算DTI");
        }
    }

    private static String readSandboxType(BufferedReader stdin) {
        while (true) {
            System.out.print("选择沙箱类型（1=本地目录 2=WASM 3=虚拟机）> ");
            System.out.flush();
            String line = readLine(stdin);
            if (line != null) {
                line = line.trim();
                if ("1".equals(line) || "2".equals(line) || "3".equals(line)) {
                    return line;
                }
            }
            System.out.println("请输入 1、2 或 3");
        }
    }

    private static String readLine(BufferedReader stdin) {
        try {
            return stdin.readLine();
        } catch (IOException error) {
            throw new UncheckedIOException("读取终端输入失败", error);
        }
    }

    // ---- 类型转换 ----

    private static String toSandboxType(Object value) {
        if (value instanceof Number num) {
            return String.valueOf(num.intValue());
        }
        return String.valueOf(value);
    }

    private static double toDouble(Object value) {
        if (value instanceof Number num) {
            return num.doubleValue();
        }
        return Double.parseDouble(String.valueOf(value));
    }

    private static String env(String name, String fallback) {
        String value = System.getenv(name);
        return value == null || value.isBlank() ? fallback : value;
    }
}
