import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Assumptions;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * 虚拟机沙箱 UT：验证 Docker 容器执行 DTI 脚本的正确性。
 *
 * <p>需要 Docker Desktop 运行。Docker 不可用时测试自动跳过（assumeTrue）。
 */
class VmSandboxTest {

    @Test
    void testVmDtiCalculation() {
        Map<String, Object> result = SandboxBackends.execute("3", 20000, 3000, 6000);
        Assumptions.assumeTrue(!result.containsKey("error"),
                "Docker 不可用，跳过虚拟机沙箱测试: " + result.get("error"));
        assertEquals(9000.0, toDouble(result.get("total_monthly_debt_service")), 0.01);
        assertEquals(45.0, toDouble(result.get("debt_service_ratio")), 0.01);
        assertFalse(toBoolean(result.get("above_50_percent")), "DTI=45% 不应超过50%");
    }

    @Test
    void testVmHighDti() {
        Map<String, Object> result = SandboxBackends.execute("3", 10000, 3000, 6000);
        Assumptions.assumeTrue(!result.containsKey("error"),
                "Docker 不可用，跳过虚拟机沙箱测试: " + result.get("error"));
        assertEquals(90.0, toDouble(result.get("debt_service_ratio")), 0.01);
        assertTrue(toBoolean(result.get("above_50_percent")), "DTI=90% 应超过50%");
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
