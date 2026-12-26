---
name: risk_script_exec
description: 需要在沙箱中执行风控计算脚本（如偿债收入比DTI）时使用。规定脚本执行的工作流程：从用户需求提取计算参数→选择沙箱类型→调用execute_in_sandbox工具→解析JSON结果→给出风控意见。
---

# 风控脚本沙箱执行技能

## 何时使用

需要为客户计算偿债收入比（DTI）或其他风控指标时使用本技能。用户会指定沙箱类型（1=本地目录沙箱、2=WASM沙箱、3=虚拟机沙箱）。

## 工作流程

1. **提取参数**：从用户需求中提取月收入（income）、既有月债务（existing_debt）、本次月供（new_payment）三个数值参数；
2. **确定沙箱类型**：用户指定沙箱类型（sandbox_type），取值为 "1"、"2" 或 "3"；
3. **调用工具**：调用 `execute_in_sandbox` 工具，传入 sandbox_type、income、existing_debt、new_payment 四个参数；
4. **解析结果**：工具返回 JSON，包含 debt_service_ratio（DTI百分比）、above_50_percent（是否超过50%）、total_monthly_debt_service（合计月债）等字段；
5. **给出意见**：根据 DTI 比例给出风控意见：
   - DTI ≤ 30%：还款能力良好，风险可控；
   - 30% < DTI ≤ 50%：有一定还款压力，需关注；
   - DTI > 50%：偿债负担过重，建议拒绝或要求追加担保。

## 沙箱类型说明

- **1 = 本地目录沙箱**：在受限目录中执行 Python 脚本，路径限制 + 危险模式拦截。适合可信内部脚本。
- **2 = WASM 沙箱**：在进程内 WASM 运行时中执行计算逻辑，无主机文件/网络访问。适合半可信脚本，隔离级别中等。
- **3 = 虚拟机沙箱**：在 Docker 容器中执行 Python 脚本，OS 级完全隔离，资源限制 + 网络禁用。适合不可信脚本。

## 脚本

- `scripts/dti_calc.py`：确定性偿债收入比计算器，使用 Python 标准库，接收 `--income`、`--existing-debt`、`--new-payment` 参数，输出 JSON 结果。
