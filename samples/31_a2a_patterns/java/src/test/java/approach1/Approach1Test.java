package approach1;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

/**
 * 方式 1 规则单测: 验证 Agent 装配和工具注册（不调模型）。
 */
class Approach1Test {

    @Test
    void approvalAgentCard() {
        var agent = Approach1Inprocess.createApprovalAgent();
        assertEquals("approval_agent", agent.getCard().getId());
        assertTrue(agent.getCard().getDescription().contains("审批"));
    }

    @Test
    void bureauAgentCard() {
        var agent = Approach1Inprocess.createBureauAgent();
        assertEquals("credit_bureau_agent", agent.getCard().getId());
        assertTrue(agent.getCard().getDescription().contains("征信"));
    }

    @Test
    void creditToolCard() {
        var tool = Approach1Inprocess.createCreditQueryTool();
        assertEquals("query_credit_record", tool.getCard().getName());
        assertTrue(tool.getCard().getDescription().contains("征信"));
    }

    @Test
    void creditToolReturnsData() {
        var tool = Approach1Inprocess.createCreditQueryTool();
        var result = tool.getFunction().apply(java.util.Map.of("customer_id", "C1001"));
        assertNotNull(result);
        assertTrue(result.toString().contains("C1001"));
        assertTrue(result.toString().contains("report_id"));
    }

    @Test
    void creditToolRejectsUnknownCustomer() {
        var tool = Approach1Inprocess.createCreditQueryTool();
        var result = tool.getFunction().apply(java.util.Map.of("customer_id", "UNKNOWN"));
        assertNotNull(result);
        assertTrue(result.toString().contains("UNKNOWN"));
    }
}
