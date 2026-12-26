import com.openjiuwen.core.runner.Runner;
import com.openjiuwen.core.runner.base.TagMatchStrategy;
import com.openjiuwen.core.session.checkpointer.CheckpointerFactory;
import com.openjiuwen.core.session.checkpointer.InMemoryCheckpointer;
import com.openjiuwen.core.singleagent.ReActAgent;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * 真实模型集成测试：Agent 读技能 → 调 execute_in_sandbox → 返回风控意见。
 *
 * <p>需要 OpenAI 兼容模型服务（API_BASE / API_KEY / MODEL_NAME）。
 * 仅在 -Preal-model 下运行。
 */
@Tag("integration")
class RiskScriptSandboxIntegrationTest {
    private static final String SESSION_ID = "risk-sandbox-it";

    @BeforeEach
    void setUp() {
        CheckpointerFactory.setDefaultCheckpointer(new InMemoryCheckpointer());
    }

    @AfterEach
    void tearDown() {
        Runner.resourceMgr().removeTool("execute_in_sandbox",
                "risk_script_sandbox_agent", TagMatchStrategy.ALL, true);
        Runner.resourceMgr().removeSysOperation("risk_fs_ops",
                "risk_script_sandbox_agent", TagMatchStrategy.ALL, true);
        Runner.release(SESSION_ID);
        Runner.stop();
    }

    @Test
    void testAgentLocalSandbox() {
        ReActAgent agent = RiskScriptSandbox.createAgent();
        @SuppressWarnings("unchecked")
        Map<String, Object> result = (Map<String, Object>) Runner.runAgent(agent,
                Map.of("query", "月收入20000，既有月债3000，本次月供6000，计算DTI。（使用沙箱类型1）",
                        "conversation_id", SESSION_ID), null, null);
        String output = String.valueOf(result.getOrDefault("output", ""));
        assertNotNull(output);
        assertFalse(output.isBlank(), "Agent 应返回非空结果");
        assertTrue(output.contains("45") || output.contains("DTI") || output.contains("偿债"),
                "Agent 结果应包含 DTI 计算结果, got: " + output.substring(0, Math.min(200, output.length())));
    }

    @Test
    void testAgentWasmSandbox() {
        ReActAgent agent = RiskScriptSandbox.createAgent();
        @SuppressWarnings("unchecked")
        Map<String, Object> result = (Map<String, Object>) Runner.runAgent(agent,
                Map.of("query", "月收入20000，既有月债3000，本次月供6000，计算DTI。（使用沙箱类型2）",
                        "conversation_id", SESSION_ID), null, null);
        String output = String.valueOf(result.getOrDefault("output", ""));
        assertNotNull(output);
        assertFalse(output.isBlank(), "Agent 应返回非空结果");
    }
}
