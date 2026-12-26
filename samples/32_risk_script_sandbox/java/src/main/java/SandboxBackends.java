import com.dylibso.chicory.runtime.ExportFunction;
import com.dylibso.chicory.runtime.Instance;
import com.dylibso.chicory.wasm.WasmModule;
import com.dylibso.chicory.wasm.Parser;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.github.dockerjava.api.DockerClient;
import com.github.dockerjava.api.command.CreateContainerResponse;
import com.github.dockerjava.api.command.WaitContainerResultCallback;
import com.github.dockerjava.api.model.Frame;
import com.github.dockerjava.api.model.HostConfig;
import com.github.dockerjava.core.DefaultDockerClientConfig;
import com.github.dockerjava.core.DockerClientImpl;
import com.github.dockerjava.core.command.LogContainerResultCallback;
import com.github.dockerjava.transport.DockerHttpClient;
import com.github.dockerjava.httpclient5.ApacheDockerHttpClient;
import com.openjiuwen.core.sysop.OperationMode;
import com.openjiuwen.core.sysop.SysOperation;
import com.openjiuwen.core.sysop.SysOperationCard;
import com.openjiuwen.core.sysop.config.LocalWorkConfig;
import com.openjiuwen.core.sysop.result.ExecuteCodeResult;

import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Three sandbox backends for risk script execution, with increasing isolation levels.
 *
 * <ul>
 *   <li><b>Local directory sandbox</b>: framework {@code SysOperation(LOCAL)} with path restrictions + dangerous patterns.</li>
 *   <li><b>WASM sandbox</b>: Chicory pure-Java WASM runtime, in-process execution with no host access.</li>
 *   <li><b>VM sandbox</b>: Docker container with resource limits and network isolation.</li>
 * </ul>
 */
public final class SandboxBackends {
    private static final ObjectMapper JSON = new ObjectMapper();

    private SandboxBackends() {
    }

    /** Dispatch to the appropriate sandbox backend based on sandboxType ("1", "2", or "3"). */
    public static Map<String, Object> execute(String sandboxType, double income, double debt, double payment) {
        try {
            return switch (sandboxType) {
                case "1" -> executeLocal(income, debt, payment);
                case "2" -> executeWasm(income, debt, payment);
                case "3" -> executeVm(income, debt, payment);
                default -> errorMap("未知沙箱类型: " + sandboxType + "，可选值: 1=本地目录沙箱, 2=WASM沙箱, 3=虚拟机沙箱");
            };
        } catch (Exception e) {
            return errorMap("沙箱执行失败[" + sandboxTypeName(sandboxType) + "]: " + e.getMessage());
        }
    }

    public static String sandboxTypeName(String sandboxType) {
        return switch (sandboxType) {
            case "1" -> "本地目录沙箱";
            case "2" -> "WASM沙箱";
            case "3" -> "虚拟机沙箱";
            default -> "未知";
        };
    }

    // ---- 1. Local directory sandbox: framework SysOperation(LOCAL) ----

    private static Map<String, Object> executeLocal(double income, double debt, double payment) throws Exception {
        Path sandboxDir = Files.createTempDirectory("risk_sandbox_local");
        SysOperationCard card = SysOperationCard.builder()
                .id("risk_local_sandbox").name("risk_local_sandbox")
                .description("Local directory sandbox for risk script execution")
                .mode(OperationMode.LOCAL)
                .workConfig(LocalWorkConfig.builder()
                        .sandboxRoot(List.of(sandboxDir.toString()))
                        .restrictToSandbox(true)
                        .dangerousPatterns(List.of("import os", "import subprocess", "__import__"))
                        .build())
                .build();
        SysOperation sysOp = new SysOperation(card);
        String script = generateDtiScript(income, debt, payment);
        ExecuteCodeResult result = sysOp.code().executeCode(script, "python", 30, null, null);
        if (result.getCode() == 0 && result.getData() != null) {
            return parseJsonResult(result.getData().getStdout());
        }
        return errorMap("本地沙箱执行失败: " + result.getMessage());
    }

    // ---- 2. WASM sandbox: Chicory in-process WASM runtime ----

    private static Map<String, Object> executeWasm(double income, double debt, double payment) throws Exception {
        try (InputStream is = SandboxBackends.class.getResourceAsStream("/dti_calc.wasm")) {
            if (is == null) {
                return errorMap("WASM模块未找到: /dti_calc.wasm");
            }
            byte[] wasmBytes = is.readAllBytes();
            WasmModule module = Parser.parse(wasmBytes);
            Instance instance = Instance.builder(module).build();
            ExportFunction calcDti = instance.export("calculate_dti");
            ExportFunction isAbove50 = instance.export("is_above_50");

            long[] dtiResult = calcDti.apply(
                    Double.doubleToRawLongBits(income),
                    Double.doubleToRawLongBits(debt),
                    Double.doubleToRawLongBits(payment));
            double ratio = Double.longBitsToDouble(dtiResult[0]);

            long[] aboveResult = isAbove50.apply(
                    Double.doubleToRawLongBits(income),
                    Double.doubleToRawLongBits(debt),
                    Double.doubleToRawLongBits(payment));
            boolean above50 = aboveResult[0] != 0;

            Map<String, Object> result = new LinkedHashMap<>();
            result.put("monthly_income", income);
            result.put("existing_monthly_debt", debt);
            result.put("new_monthly_payment", payment);
            result.put("total_monthly_debt_service", debt + payment);
            result.put("debt_service_ratio", Math.round(ratio * 10000) / 100.0);
            result.put("raw_ratio", ratio);
            result.put("above_50_percent", above50);
            return result;
        }
    }

    // ---- 3. VM sandbox: Docker container ----

    private static Map<String, Object> executeVm(double income, double debt, double payment) throws Exception {
        DockerClient dockerClient = createDockerClient();
        String script = generateDtiScript(income, debt, payment);
        String imageName = "python:3.11-slim";
        HostConfig hostConfig = HostConfig.newHostConfig()
                .withMemory(128L * 1024 * 1024)
                .withNetworkMode("none");

        CreateContainerResponse container;
        try {
            container = dockerClient.createContainerCmd(imageName)
                    .withCmd("python", "-c", script)
                    .withHostConfig(hostConfig)
                    .exec();
        } catch (Exception e) {
            dockerClient.pullImageCmd(imageName).start().awaitCompletion();
            container = dockerClient.createContainerCmd(imageName)
                    .withCmd("python", "-c", script)
                    .withHostConfig(hostConfig)
                    .exec();
        }
        String containerId = container.getId();
        try {
            dockerClient.startContainerCmd(containerId).exec();
            dockerClient.waitContainerCmd(containerId)
                    .start().awaitStatusCode();
            final StringBuilder logBuilder = new StringBuilder();
            LogContainerResultCallback callback = new LogContainerResultCallback() {
                @Override
                public void onNext(Frame frame) {
                    logBuilder.append(new String(frame.getPayload(), StandardCharsets.UTF_8));
                }
            };
            dockerClient.logContainerCmd(containerId)
                    .withStdOut(true).withStdErr(true)
                    .exec(callback).awaitCompletion();
            return parseJsonResult(logBuilder.toString().trim());
        } finally {
            dockerClient.removeContainerCmd(containerId).withForce(true).exec();
        }
    }

    private static DockerClient createDockerClient() {
        DefaultDockerClientConfig config = DefaultDockerClientConfig.createDefaultConfigBuilder().build();
        DockerHttpClient httpClient = new ApacheDockerHttpClient.Builder()
                .dockerHost(config.getDockerHost())
                .sslConfig(config.getSSLConfig())
                .build();
        return DockerClientImpl.getInstance(config, httpClient);
    }

    // ---- Helpers ----

    static String generateDtiScript(double income, double debt, double payment) {
        return "import json\n"
                + "income = " + income + "\n"
                + "existing_debt = " + debt + "\n"
                + "new_payment = " + payment + "\n"
                + "total = existing_debt + new_payment\n"
                + "ratio = total / income\n"
                + "result = {\n"
                + "    \"monthly_income\": income,\n"
                + "    \"existing_monthly_debt\": existing_debt,\n"
                + "    \"new_monthly_payment\": new_payment,\n"
                + "    \"total_monthly_debt_service\": total,\n"
                + "    \"debt_service_ratio\": round(ratio * 100, 2),\n"
                + "    \"raw_ratio\": ratio,\n"
                + "    \"above_50_percent\": ratio > 0.5\n"
                + "}\n"
                + "print(json.dumps(result, ensure_ascii=False, indent=2))\n";
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> parseJsonResult(String stdout) throws Exception {
        if (stdout == null || stdout.isBlank()) {
            return errorMap("沙箱脚本无输出");
        }
        JsonNode node = JSON.readTree(stdout);
        Map<String, Object> result = new LinkedHashMap<>();
        node.fields().forEachRemaining(entry -> result.put(entry.getKey(), entry.getValue().isNumber()
                ? entry.getValue().doubleValue() : entry.getValue().asText()));
        if (node.has("above_50_percent")) {
            result.put("above_50_percent", node.get("above_50_percent").asBoolean());
        }
        return result;
    }

    private static Map<String, Object> errorMap(String message) {
        Map<String, Object> error = new LinkedHashMap<>();
        error.put("error", message);
        return error;
    }
}
