import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * 本地目录沙箱 UT：验证 SysOperation(LOCAL) 执行 DTI 脚本的正确性。
 */
class LocalSandboxTest {

    @Test
    void testLocalSandboxDtiCalculation() {
        Map<String, Object> result = SandboxBackends.execute("1", 20000, 3000, 6000);
        assertNull(result.get("error"), "本地沙箱不应返回错误: " + result.get("error"));
        assertEquals(9000.0, toDouble(result.get("total_monthly_debt_service")), 0.01);
        assertEquals(45.0, toDouble(result.get("debt_service_ratio")), 0.01);
        assertFalse(toBoolean(result.get("above_50_percent")), "DTI=45% 不应超过50%");
    }

    @Test
    void testLocalSandboxHighDti() {
        Map<String, Object> result = SandboxBackends.execute("1", 10000, 3000, 6000);
        assertNull(result.get("error"), "本地沙箱不应返回错误: " + result.get("error"));
        assertEquals(90.0, toDouble(result.get("debt_service_ratio")), 0.01);
        assertTrue(toBoolean(result.get("above_50_percent")), "DTI=90% 应超过50%");
    }

    @Test
    void testGenerateDtiScript() {
        String script = SandboxBackends.generateDtiScript(20000, 3000, 6000);
        assertNotNull(script);
        assertTrue(script.contains("20000.0"), "脚本应包含 income 值");
        assertTrue(script.contains("3000.0"), "脚本应包含 debt 值");
        assertTrue(script.contains("6000.0"), "脚本应包含 payment 值");
        assertTrue(script.contains("json.dumps"), "脚本应输出 JSON");
    }

    private static double toDouble(Object value) {
        if (value instanceof Number num) {
            return num.doubleValue();
        }
        return Double.parseDouble(String.valueOf(value));
    }

    private static boolean toBoolean(Object value) {
        if (value instanceof Boolean bool) {
            return bool;
        }
        return Boolean.parseBoolean(String.valueOf(value));
    }
}
