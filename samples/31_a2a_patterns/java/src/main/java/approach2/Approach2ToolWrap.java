package approach2;

import com.openjiuwen.core.foundation.llm.schema.ModelClientConfig;
import com.openjiuwen.core.foundation.llm.schema.ModelRequestConfig;
import com.openjiuwen.core.foundation.tool.ToolCard;
import com.openjiuwen.core.foundation.tool.function.LocalFunction;
import com.openjiuwen.core.runner.Runner;
import com.openjiuwen.core.runner.base.TagMatchStrategy;
import com.openjiuwen.core.session.AgentSessionApi;
import com.openjiuwen.core.singleagent.agents.ReActAgent;
import com.openjiuwen.core.singleagent.agents.ReActAgentConfig;
import com.openjiuwen.core.singleagent.schema.AgentCard;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;

/**
 * 方式 2 · Tool 封装（Java 版）—— 远程 Agent 的 HTTP API 封装成 LocalFunction 工具。
 *
 * 审批助手通过 LocalFunction 调用远程 HTTP API（该 API 背后是一个 Agent），
 * 审批助手不感知对方是 Agent——只看到一个普通工具。
 *
 * 运行前先启动 Python 远程 Agent 服务:
 *   cd samples/31_a2a_patterns/python
 *   python approach2_tool_wrap.py  (会自动起 HTTP 服务)
 *
 * 或手动启动一个返回 JSON 的 HTTP 服务在 localhost:9999/credit。
 */
public final class Approach2ToolWrap {

    static final String MODEL = env("MODEL_NAME", "google/gemma-4-e4b");
    static final ModelClientConfig CLIENT = ModelClientConfig.builder()
            .clientProvider(env("MODEL_PROVIDER", "openai"))
            .apiBase(env("API_BASE", "http://127.0.0.1:1234/v1"))
            .apiKey(env("API_KEY", "lm-studio"))
            .timeout(600).maxRetries(1).build();

    static final String REMOTE_AGENT_URL = env("REMOTE_AGENT_URL",
            "http://127.0.0.1:9999/credit");

    public static void main(String[] args) {
        String customerId = args.length > 0 ? args[0] : "C1001";
        LocalFunction creditTool = createCreditTool();
        ReActAgent agent = createApprovalAgent(creditTool);
        AgentSessionApi session = new AgentSessionApi("a2a-approach2");
        try {
            Runner.resourceMgr().addTool(creditTool, agent.getCard().getId());

            System.out.println("=== 方式 2 · Tool 封装 ===");
            System.out.println("SDK: com.openjiuwen:agent-core-java:0.1.16");
            System.out.println("MODEL: " + MODEL);
            System.out.println("REMOTE_AGENT_URL: " + REMOTE_AGENT_URL);
            System.out.println("客户: " + customerId);
            System.out.println("(审批助手通过工具调用远程 Agent HTTP API，不感知对方是 Agent)\n");

            Object result = agent.invoke(Map.of(
                    "query", "客户 " + customerId + " 申请贷款，请查询征信并给出审批建议。",
                    "conversation_id", "approach2"), session);
            printResult(result);
        } finally {
            Runner.resourceMgr().removeTool(creditTool.getCard().getId(), agent.getCard().getId(),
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

    static LocalFunction createCreditTool() {
        return new LocalFunction(ToolCard.builder()
                .id("approach2.query_credit_summary")
                .name("query_credit_summary")
                .description("查询客户征信摘要（信用评分、逾期情况、受理建议）")
                .inputParams(Map.of("type", "object", "properties",
                        Map.of("customer_id", Map.of("type", "string", "description", "客户编号")),
                        "required", List.of("customer_id")))
                .build(), inputs -> {
                    String customerId = String.valueOf(inputs.get("customer_id"));
                    String url = REMOTE_AGENT_URL + "?customer_id="
                            + URLEncoder.encode(customerId, StandardCharsets.UTF_8);
                    try {
                        HttpClient http = HttpClient.newHttpClient();
                        HttpResponse<String> resp = http.send(
                                HttpRequest.newBuilder().uri(URI.create(url)).GET().build(),
                                HttpResponse.BodyHandlers.ofString());
                        return Map.of("customer_id", customerId, "raw_response", resp.body());
                    } catch (Exception e) {
                        return Map.of("customer_id", customerId, "error", e.getMessage());
                    }
                });
    }

    static ReActAgent createApprovalAgent(LocalFunction creditTool) {
        AgentCard card = AgentCard.builder()
                .id("approval_agent").name("approval_agent")
                .description("信贷审批助手").build();
        ReActAgent agent = new ReActAgent(card);
        agent.configure(ReActAgentConfig.builder()
                .modelName(MODEL).modelClientConfig(CLIENT)
                .modelConfigObj(ModelRequestConfig.builder().modelName(MODEL)
                        .temperature(0.0).topP(1.0).maxTokens(512).build())
                .promptTemplate(List.of(Map.of("role", "system", "content", """
                        你是信贷审批助手。收到客户审批请求后：
                        1. 先调用 query_credit_summary 工具查询客户征信（参数 customer_id）
                        2. 根据征信摘要给出审批建议
                        不要编造征信信息，必须基于工具返回结果回答。
                        """)))
                .maxIterations(4).maxParallelToolCalls(1).build());
        agent.getAbilityManager().add(creditTool.getCard());
        return agent;
    }

    static String env(String name, String fallback) {
        String value = System.getenv(name);
        return value == null || value.isBlank() ? fallback : value;
    }
}
