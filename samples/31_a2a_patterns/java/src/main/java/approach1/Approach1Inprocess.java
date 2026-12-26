package approach1;

import com.openjiuwen.core.foundation.llm.schema.ModelClientConfig;
import com.openjiuwen.core.foundation.llm.schema.ModelRequestConfig;
import com.openjiuwen.core.foundation.tool.ToolCard;
import com.openjiuwen.core.foundation.tool.function.LocalFunction;
import com.openjiuwen.core.multiagent.schema.TeamCard;
import com.openjiuwen.core.multiagent.teams.hierarchical_tools.HierarchicalToolsTeam;
import com.openjiuwen.core.multiagent.teams.hierarchical_tools.HierarchicalToolsTeamConfig;
import com.openjiuwen.core.runner.Runner;
import com.openjiuwen.core.runner.base.TagMatchStrategy;
import com.openjiuwen.core.session.AgentGroupSessionApi;
import com.openjiuwen.core.singleagent.agents.ReActAgent;
import com.openjiuwen.core.singleagent.agents.ReActAgentConfig;
import com.openjiuwen.core.singleagent.schema.AgentCard;

import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * 方式 1 · 进程内委派（Java 版）—— HierarchicalToolsTeam: 审批主管 → 征信核查子 Agent。
 *
 * 框架自动把子 Agent 注册为父 Agent 可调用的工具；
 * 父 Agent 调用子 Agent 后汇总结果，形成"Agent 调 Agent"的进程内等价形态。
 */
public final class Approach1Inprocess {

    static final String MODEL = env("MODEL_NAME", "google/gemma-4-e4b");
    static final ModelClientConfig CLIENT = ModelClientConfig.builder()
            .clientProvider(env("MODEL_PROVIDER", "openai"))
            .apiBase(env("API_BASE", "http://127.0.0.1:1234/v1"))
            .apiKey(env("API_KEY", "lm-studio"))
            .timeout(600).maxRetries(1).build();

    public static void main(String[] args) {
        String customerId = args.length > 0 ? args[0] : "C1001";
        ReActAgent master = createApprovalAgent();
        ReActAgent bureau = createBureauAgent();
        LocalFunction queryCredit = createCreditQueryTool();
        AgentGroupSessionApi session = new AgentGroupSessionApi("a2a-approach1-" + UUID.randomUUID());
        try {
            TeamCard card = new TeamCard();
            card.setId("a2a_approach1_team");
            card.setName("进程内委派团队");
            session.setTeamId(card.getId());

            Runner.resourceMgr().addTool(queryCredit, bureau.getCard().getId());
            bureau.getAbilityManager().add(queryCredit.getCard());

            HierarchicalToolsTeamConfig config = new HierarchicalToolsTeamConfig(master.getCard());
            config.setMessageTimeout(600);
            HierarchicalToolsTeam team = new HierarchicalToolsTeam(card, config);
            team.addAgent(master.getCard(), () -> master);
            team.addAgent(bureau.getCard(), () -> bureau, master.getCard().getId());

            System.out.println("=== 方式 1 · 进程内委派 ===");
            System.out.println("SDK: com.openjiuwen:agent-core-java:0.1.16");
            System.out.println("MODEL: " + MODEL);
            System.out.println("客户: " + customerId);

            Object result = team.invoke(Map.of("query",
                    "客户 " + customerId + " 申请贷款，请查询征信并给出审批建议。"), session);
            printResult(result);
        } finally {
            Runner.resourceMgr().removeTool(queryCredit.getCard().getId(), bureau.getCard().getId(),
                    TagMatchStrategy.ALL, true);
            Runner.release(session.getSessionId());
            Runner.stop();
        }
    }

    static void printResult(Object result) {
        if (result instanceof Map<?, ?> response && "error".equals(response.get("result_type"))) {
            throw new IllegalStateException("审批失败: " + response.get("output"));
        }
        System.out.println("\n=== 审批建议 ===");
        System.out.println(result);
    }

    static ReActAgent createApprovalAgent() {
        return createAgent("approval_agent", "信贷审批助手，调用征信核查后给出审批建议", """
                你是信贷审批助手。收到客户审批请求后：
                1. 先调用 credit_bureau_agent 工具查询客户征信（query 中带客户编号）
                2. 根据征信摘要给出审批建议
                不要编造征信信息，必须基于工具返回结果回答。
                """);
    }

    static ReActAgent createBureauAgent() {
        return createAgent("credit_bureau_agent", "征信核查智能体", """
                你是征信核查助手。收到查询请求后：
                1. 先调用 query_credit_record 工具（customer_id 用请求中的客户编号）
                2. 用中文概括征信摘要，必须保留 report_id
                不要编造数据。
                """);
    }

    static LocalFunction createCreditQueryTool() {
        return new LocalFunction(ToolCard.builder()
                .id("approach1.query_credit_record")
                .name("query_credit_record")
                .description("查询客户征信记录，返回报告编号和征信事实")
                .inputParams(schema("customer_id", "客户编号，例如 C1001"))
                .build(), inputs -> {
                    String cid = String.valueOf(inputs.get("customer_id"));
                    String reference = "CR-" + UUID.randomUUID().toString().substring(0, 8);
                    return Map.of("customer_id", cid, "report_id", reference,
                            "credit_score", 712, "overdue_count_24m", 0,
                            "data_source", "虚构演示记录");
                });
    }

    private static ReActAgent createAgent(String id, String description, String prompt) {
        AgentCard card = AgentCard.builder().id(id).name(id).description(description)
                .inputParams(schema("query", "需要处理的完整任务")).build();
        ReActAgent agent = new ReActAgent(card);
        agent.configure(ReActAgentConfig.builder()
                .modelName(MODEL).modelClientConfig(CLIENT)
                .modelConfigObj(ModelRequestConfig.builder().modelName(MODEL)
                        .temperature(0.0).topP(1.0).maxTokens(512).build())
                .promptTemplate(List.of(Map.of("role", "system", "content", prompt)))
                .maxIterations(4).maxParallelToolCalls(1).build());
        return agent;
    }

    private static Map<String, Object> schema(String field, String description) {
        return Map.of("type", "object", "properties",
                Map.of(field, Map.of("type", "string", "description", description)),
                "required", List.of(field));
    }

    static String env(String name, String fallback) {
        String value = System.getenv(name);
        return value == null || value.isBlank() ? fallback : value;
    }
}
