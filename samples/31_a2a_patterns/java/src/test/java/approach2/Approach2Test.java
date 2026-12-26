package approach2;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

/**
 * 方式 2 规则单测: 验证工具装配和 HTTP 封装结构（不调模型、不连远程服务）。
 */
class Approach2Test {

    @Test
    void creditToolCard() {
        var tool = Approach2ToolWrap.createCreditTool();
        assertEquals("query_credit_summary", tool.getCard().getName());
        assertTrue(tool.getCard().getDescription().contains("征信"));
    }

    @Test
    void creditToolInputParams() {
        var tool = Approach2ToolWrap.createCreditTool();
        var params = tool.getCard().getInputParams();
        assertNotNull(params);
        assertTrue(params.toString().contains("customer_id"));
    }

    @Test
    void approvalAgentCreated() {
        var tool = Approach2ToolWrap.createCreditTool();
        var agent = Approach2ToolWrap.createApprovalAgent(tool);
        assertEquals("approval_agent", agent.getCard().getId());
    }

    @Test
    void remoteUrlFromEnv() {
        assertEquals("http://127.0.0.1:9999/credit", Approach2ToolWrap.REMOTE_AGENT_URL);
    }
}
