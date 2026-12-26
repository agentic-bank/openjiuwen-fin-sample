import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * WASM 沙箱 UT：验证 Chicory 进程内 WASM 运行时执行 DTI 计算的正确性。
 *
 * <p>WASM 模块从 classpath 资源 /dti_calc.wasm 加载，无需外部依赖。
 */
class WasmSandboxTest {

    @Test
    void testWasmDtiCalculation() {
        Map<String, Object> result = SandboxBackends.execute("2", 20000, 3000, 6000);
        assertNull(result.get("error"), "WASM沙箱不应返回错误: " + result.get("error"));
        assertEquals(9000.0, toDouble(result.get("total_monthly_debt_service")), 0.01);
        assertEquals(45.0, toDouble(result.get("debt_service_ratio")), 0.01);
        assertFalse(toBoolean(result.get("above_50_percent")), "DTI=45% 不应超过50%");
    }

    @Test
    void testWasmHighDti() {
        Map<String, Object> result = SandboxBackends.execute("2", 10000, 3000, 6000);
        assertNull(result.get("error"), "WASM沙箱不应返回错误: " + result.get("error"));
        assertEquals(90.0, toDouble(result.get("debt_service_ratio")), 0.01);
        assertTrue(toBoolean(result.get("above_50_percent")), "DTI=90% 应超过50%");
    }

    @Test
    void testWasmZeroDebt() {
        Map<String, Object> result = SandboxBackends.execute("2", 20000, 0, 0);
        assertNull(result.get("error"), "WASM沙箱不应返回错误: " + result.get("error"));
        assertEquals(0.0, toDouble(result.get("debt_service_ratio")), 0.01);
        assertFalse(toBoolean(result.get("above_50_percent")), "DTI=0% 不应超过50%");
    }

    @Test
    void testWasmRawRatio() {
        Map<String, Object> result = SandboxBackends.execute("2", 20000, 3000, 6000);
        assertNull(result.get("error"));
        double rawRatio = toDouble(result.get("raw_ratio"));
        assertEquals(0.45, rawRatio, 0.0001, "raw_ratio 应为 0.45");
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
