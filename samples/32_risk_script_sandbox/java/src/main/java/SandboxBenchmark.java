import com.dylibso.chicory.runtime.ExportFunction;
import com.dylibso.chicory.runtime.Instance;
import com.dylibso.chicory.wasm.WasmModule;
import com.dylibso.chicory.wasm.Parser;

import java.io.InputStream;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 三种沙箱性能基准测试：对比本地目录沙箱、WASM 沙箱、虚拟机沙箱的启动时长与执行效率。
 *
 * <p>每种沙箱运行 1 次 warmup + 20 次计时；WASM 额外测「缓存 Instance」后的热执行。
 *
 * <p>运行：{@code mvn -q compile exec:java -Dexec.mainClass=SandboxBenchmark}
 */
public final class SandboxBenchmark {
    private static final int WARMUP = 1;
    private static final int ITERATIONS = 20;
    private static final double INCOME = 20000;
    private static final double DEBT = 3000;
    private static final double PAYMENT = 6000;

    private SandboxBenchmark() {
    }

    public static void main(String[] args) throws Exception {
        System.out.println("=== 三种沙箱性能基准测试 ===");
        System.out.println("参数: income=" + INCOME + ", debt=" + DEBT + ", payment=" + PAYMENT);
        System.out.println("warmup=" + WARMUP + ", iterations=" + ITERATIONS);
        System.out.println();

        Stats local = benchmarkLocal();
        Stats wasmCold = benchmarkWasmCold();
        Stats wasmCached = benchmarkWasmCached();
        Stats vm = benchmarkVm();

        printComparisonTable(local, wasmCold, wasmCached, vm);
    }

    // ---- 本地目录沙箱 ----

    private static Stats benchmarkLocal() {
        System.out.println(">> 本地目录沙箱: 基准测试中...");
        for (int i = 0; i < WARMUP; i++) {
            SandboxBackends.execute("1", INCOME, DEBT, PAYMENT);
        }
        long[] times = new long[ITERATIONS];
        for (int i = 0; i < ITERATIONS; i++) {
            long start = System.nanoTime();
            SandboxBackends.execute("1", INCOME, DEBT, PAYMENT);
            times[i] = System.nanoTime() - start;
        }
        Stats stats = new Stats("本地目录沙箱", times);
        stats.print();
        return stats;
    }

    // ---- WASM 沙箱（每次重新 parse + 创建 Instance）----

    private static Stats benchmarkWasmCold() {
        System.out.println(">> WASM沙箱(每次parse): 基准测试中...");
        for (int i = 0; i < WARMUP; i++) {
            SandboxBackends.execute("2", INCOME, DEBT, PAYMENT);
        }
        long[] times = new long[ITERATIONS];
        for (int i = 0; i < ITERATIONS; i++) {
            long start = System.nanoTime();
            SandboxBackends.execute("2", INCOME, DEBT, PAYMENT);
            times[i] = System.nanoTime() - start;
        }
        Stats stats = new Stats("WASM沙箱(每次parse)", times);
        stats.print();
        return stats;
    }

    // ---- WASM 沙箱（缓存 Instance，仅测函数调用）----

    private static Stats benchmarkWasmCached() throws Exception {
        System.out.println(">> WASM沙箱(缓存Instance): 基准测试中...");
        try (InputStream is = SandboxBenchmark.class.getResourceAsStream("/dti_calc.wasm")) {
            byte[] wasmBytes = is.readAllBytes();
            WasmModule module = Parser.parse(wasmBytes);
            Instance instance = Instance.builder(module).build();
            ExportFunction calcDti = instance.export("calculate_dti");
            ExportFunction isAbove50 = instance.export("is_above_50");

            long[] warmupArgs = {
                    Double.doubleToRawLongBits(INCOME),
                    Double.doubleToRawLongBits(DEBT),
                    Double.doubleToRawLongBits(PAYMENT)
            };

            for (int i = 0; i < WARMUP; i++) {
                calcDti.apply(warmupArgs);
                isAbove50.apply(warmupArgs);
            }
            long[] times = new long[ITERATIONS];
            for (int i = 0; i < ITERATIONS; i++) {
                long start = System.nanoTime();
                calcDti.apply(warmupArgs);
                isAbove50.apply(warmupArgs);
                times[i] = System.nanoTime() - start;
            }
            Stats stats = new Stats("WASM沙箱(缓存Instance)", times);
            stats.print();
            return stats;
        }
    }

    // ---- 虚拟机沙箱 ----

    private static Stats benchmarkVm() {
        System.out.println(">> 虚拟机沙箱: 基准测试中...");
        Map<String, Object> probe = SandboxBackends.execute("3", INCOME, DEBT, PAYMENT);
        if (probe.containsKey("error")) {
            System.out.println("   虚拟机沙箱不可用: " + probe.get("error"));
            System.out.println();
            return Stats.unavailable("虚拟机沙箱");
        }
        for (int i = 0; i < WARMUP; i++) {
            SandboxBackends.execute("3", INCOME, DEBT, PAYMENT);
        }
        long[] times = new long[ITERATIONS];
        for (int i = 0; i < ITERATIONS; i++) {
            long start = System.nanoTime();
            SandboxBackends.execute("3", INCOME, DEBT, PAYMENT);
            times[i] = System.nanoTime() - start;
        }
        Stats stats = new Stats("虚拟机沙箱", times);
        stats.print();
        return stats;
    }

    // ---- 对比表 ----

    private static void printComparisonTable(Stats local, Stats wasmCold, Stats wasmCached, Stats vm) {
        System.out.println();
        System.out.println("=================== 三种沙箱性能对比 ===================");
        System.out.println();
        System.out.printf("%-22s | %12s | %12s | %12s | %12s%n",
                "指标", "本地目录沙箱", "WASM(每次parse)", "WASM(缓存Inst)", "虚拟机沙箱");
        System.out.println("-".repeat(95));
        System.out.printf("%-22s | %12s | %12s | %12s | %12s%n",
                "冷启动 (ms)", local.coldMs(), wasmCold.coldMs(), wasmCached.coldMs(), vm.coldMs());
        System.out.printf("%-22s | %12.2f | %12.2f | %12.2f | %12s%n",
                "热执行 avg (ms)", local.avgMs(), wasmCold.avgMs(), wasmCached.avgMs(), vm.avgMsStr());
        System.out.printf("%-22s | %12.2f | %12.2f | %12.2f | %12s%n",
                "热执行 min (ms)", local.minMs(), wasmCold.minMs(), wasmCached.minMs(), vm.minMsStr());
        System.out.printf("%-22s | %12.2f | %12.2f | %12.2f | %12s%n",
                "热执行 max (ms)", local.maxMs(), wasmCold.maxMs(), wasmCached.maxMs(), vm.maxMsStr());
        System.out.printf("%-22s | %12.2f | %12.2f | %12.2f | %12s%n",
                "热执行 median (ms)", local.medianMs(), wasmCold.medianMs(), wasmCached.medianMs(), vm.medianMsStr());
        System.out.printf("%-22s | %12.2f | %12.2f | %12.2f | %12s%n",
                "热执行 p95 (ms)", local.p95Ms(), wasmCold.p95Ms(), wasmCached.p95Ms(), vm.p95MsStr());
        System.out.printf("%-22s | %12.2f | %12.2f | %12.2f | %12s%n",
                "启动开销 (ms)", local.startupOverheadMs(), wasmCold.startupOverheadMs(),
                wasmCached.startupOverheadMs(), vm.startupOverheadMsStr());
        System.out.printf("%-22s | %12.0f | %12.0f | %12.0f | %12s%n",
                "吞吐量 (ops/s)", local.throughput(), wasmCold.throughput(),
                wasmCached.throughput(), vm.throughputStr());
        System.out.printf("%-22s | %12.2f | %12.2f | %12.2f | %12s%n",
                "标准差 (ms)", local.stdDevMs(), wasmCold.stdDevMs(), wasmCached.stdDevMs(), vm.stdDevMsStr());
        System.out.println("-".repeat(95));
        System.out.printf("%-22s | %12s | %12s | %12s | %12s%n",
                "隔离级别", "目录级", "语言级(WASM)", "语言级(WASM)", "OS级(容器)");
        System.out.printf("%-22s | %12s | %12s | %12s | %12s%n",
                "进程创建", "是(Python子进程)", "否(进程内)", "否(进程内)", "是(容器进程)");
        System.out.printf("%-22s | %12s | %12s | %12s | %12s%n",
                "内存开销", "中(子进程)", "极低(进程内)", "极低(进程内)", "高(容器)");
        System.out.printf("%-22s | %12s | %12s | %12s | %12s%n",
                "网络隔离", "否", "是(无网络API)", "是(无网络API)", "是(network=none)");
        System.out.printf("%-22s | %12s | %12s | %12s | %12s%n",
                "文件系统隔离", "路径限制+模式拦截", "完全隔离", "完全隔离", "完全隔离");
        System.out.println("========================================================");
    }

    // ---- 统计工具 ----

    static final class Stats {
        final String name;
        final long[] nanos;
        final long coldNano;
        boolean available;

        Stats(String name, long[] nanos) {
            this.name = name;
            this.nanos = nanos;
            this.coldNano = nanos[0];
            this.available = true;
        }

        static Stats unavailable(String name) {
            Stats s = new Stats(name, new long[0]);
            s.available = false;
            return s;
        }

        void print() {
            if (!available) {
                System.out.printf("  %s: 不可用%n%n", name);
                return;
            }
            System.out.printf("  %s:%n", name);
            System.out.printf("    冷启动:      %.2f ms%n", coldMs());
            System.out.printf("    热执行 avg:  %.2f ms (min=%.2f, max=%.2f, median=%.2f, p95=%.2f)%n",
                    avgMs(), minMs(), maxMs(), medianMs(), p95Ms());
            System.out.printf("    启动开销:    %.2f ms%n", startupOverheadMs());
            System.out.printf("    吞吐量:      %.0f ops/s%n", throughput());
            System.out.printf("    标准差:      %.2f ms%n%n", stdDevMs());
        }

        double coldMs() { return available ? nanos[0] / 1_000_000.0 : -1; }
        double avgMs() {
            if (!available) return -1;
            return Arrays.stream(nanos).average().orElse(0) / 1_000_000.0;
        }
        double minMs() { return available ? Arrays.stream(nanos).min().orElse(0) / 1_000_000.0 : -1; }
        double maxMs() { return available ? Arrays.stream(nanos).max().orElse(0) / 1_000_000.0 : -1; }
        double medianMs() {
            if (!available) return -1;
            long[] sorted = nanos.clone();
            Arrays.sort(sorted);
            return sorted[sorted.length / 2] / 1_000_000.0;
        }
        double p95Ms() {
            if (!available) return -1;
            long[] sorted = nanos.clone();
            Arrays.sort(sorted);
            int idx = (int) Math.ceil(sorted.length * 0.95) - 1;
            return sorted[Math.max(0, idx)] / 1_000_000.0;
        }
        double startupOverheadMs() { return available ? coldMs() - avgMs() : -1; }
        double throughput() { return available ? 1000.0 / avgMs() : -1; }
        double stdDevMs() {
            if (!available) return -1;
            double avg = Arrays.stream(nanos).average().orElse(0);
            double variance = Arrays.stream(nanos).mapToDouble(n -> (n - avg) * (n - avg)).average().orElse(0);
            return Math.sqrt(variance) / 1_000_000.0;
        }

        String avgMsStr() { return available ? String.format("%.2f", avgMs()) : "N/A"; }
        String minMsStr() { return available ? String.format("%.2f", minMs()) : "N/A"; }
        String maxMsStr() { return available ? String.format("%.2f", maxMs()) : "N/A"; }
        String medianMsStr() { return available ? String.format("%.2f", medianMs()) : "N/A"; }
        String p95MsStr() { return available ? String.format("%.2f", p95Ms()) : "N/A"; }
        String startupOverheadMsStr() { return available ? String.format("%.2f", startupOverheadMs()) : "N/A"; }
        String throughputStr() { return available ? String.format("%.0f", throughput()) : "N/A"; }
        String stdDevMsStr() { return available ? String.format("%.2f", stdDevMs()) : "N/A"; }
    }
}
