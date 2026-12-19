---
name: ts800x-workflow
description: TS800X 会话级开发规则，统一 L1/L2/L3 分级、执行终点、证据和正式验收语义；独立工具/只读/讨论任务直接路由，不强制启动完整开发流程。
---

# TS800X Workflow

规范与职责边界：

1. `WORKFLOW.md`：L1/L2/L3、执行终点、模块验收及正式交付规则。
2. `ROUTING.md`：意图识别、授权边界和 Skill 调度。
3. `RULES/CODING_STANDARD.md`：R01-R29 唯一权威规则。
4. `workflow.manifest.json`：Skill 注册、Hook 和宿主映射清单。
5. `RULES/REVIEW_CHECKLIST.md`：正式终审检查项。

宿主适配文件不得覆盖上述规则。以下模块循环仅用于模块正式完成，不是每次修改的强制 Gate：

```
prebuilt/examples → implement/integrate → build 0/0
→ 按需 JLink/UART/OTA 快速验证 → ts800x-code-quality
→ build 0/0 → dependency report → log/hardware verify
→ final-reviewer
```

该循环用于模块正式完成，不是每次修改的强制 Gate。日常迭代直接使用 `ts800x-build`，
构建成功后，已授权且目标明确时烧录 verify（OTA 做协议完整性校验），默认停止并汇报预期现象、等待用户测试；无授权或硬件条件不足则停在编译或安全阶段。只有明确要求闭环/自行调试才继续自动读日志、修改和迭代；单独读取日志或自行测试不自动授权修改。用户指定的更早终点优先，正式模块验收和交付检查不变。

## R30 硬件 WDT

所有 TS8XXX 应用固件（TS8001 / TS8100，SDK 1.x / 2.0.x）在调试、测试、工厂、客户验证和量产配置中都必须启用硬件 WDT。使用目标 SDK 的初始化和喂狗接口，禁止通过宏、构建配置或运行模式关闭或绕过。核对实际启动路径；未开启时在授权的应用范围内补上，不把配置声明当成已经启用。

## 工具入口

表中相对路径均以 `TS800X_WORKFLOW_ROOT` 为基准；各工具 Skill 中的 `<skill-dir>` 表示当前
`SKILL.md` 所在目录，不能把占位符原样传给 shell，也不能假设当前工作目录是工作流仓库。

| 目的 | 入口 |
|------|------|
| 状态机 | `workflow.ps1` |
| 编译 | `_hook_skills/ts800x-build/build.ps1` |
| 依赖 | `_hook_skills/ts800x-dependency-analyzer/analyze_dependencies.ps1` |
| 可选交付审计 | `_hook_skills/ts800x-flash/pre_flash_gate.ps1` |
| SEGGER J-Link（烧录/RTT/调试） | `_hook_skills/ts800x-flash/`（策略 + `run_cli.ps1` CLI 实现） |
| TS-LINK Pro（USB HID / 在线协议） | `_hook_skills/ts-link-pro-programmer/`（当前为只读枚举与芯片 ID 探测） |
| UART（RTS 自动 + 人工 RESET） | `_hook_skills/ts800x-uart-download/`（rts_uart_download.py / uart_download.py） |
| OTA | `_hook_skills/ts800x-ble-ota/ble_ota.py` |
| UART 日志 | `_hook_skills/ts800x-log-system/uart_capture.py` |
| 日志分析 | `_hook_skills/ts800x-log-system/log_analyze.py` |
| 功耗测量 | `_hook_skills/ppk2-power-measure/ppk2.py` |

## 自动分级与执行

以 WORKFLOW.md 为准：L1 局部参数/修复，L2 模块或高风险接口/时序，L3 系统/跨 SDK/芯片。自动判断等级，独立工具请求直接执行，默认已授权烧录校验后停止。L1 不强制 Code Map、基线、文档、全工程依赖或终审；L2 风险驱动，正式模块完成才补齐；L3 保留系统设计、基线和验收。已明确需求不重复确认。正式交付独立，必须 Rebuild 和完整审查；仅复用当前有效证据。识别实际芯片/SDK，适用 R01-R29，不硬套旧 SDK 目录或机制。

## 新项目/多模块开发（L3）

先读取已确认的需求和项目资料，直接复用已确定的产品行为、芯片/板卡、GPIO、电平、外设、时钟、UART/BLE 参数、电源/休眠/唤醒、安全要求及测试条件。只有缺失信息会改变公共接口、硬件映射、安全边界或验收结论时才提出确认；不重复询问已确认事项。

局部低风险修改走 L1；BLE 协议、ISR 时序、Flash、电源状态机、公共接口等高风险变更至少 L2。

### 建立项目

1. `create_project.ps1` 创建目标项目，不在规范仓库内直接开发业务固件。
2. 检查生成文件，初始化项目 `PROGRESS.md/TODO.md/MEMORY.md/context/`。
3. 创建功能分支；直接使用 `main/master` 需要用户明确授权。
4. 不加业务代码先运行基线 build，要求 0/0 和新鲜 HEX/BIN。
5. 有硬件时先用最小测试确认供电、下载、日志及关键外设；无硬件时记录限制。

### 设计产物

依次使用 `requirements-analyst → architect`，输出到 `context/handoffs/requirements.md`、
`architecture.md` 和 `module_specs/<module>.md`。每个模块 Spec 至少包含 API、输入输出、
调用周期、状态、错误码、资源、依赖和验收测试。

### 实现顺序

按依赖拓扑逐模块执行 `ts800x-module-dev`。交叉依赖时可先建立最小可编译骨架，但禁止一次
填完所有实现后再统一验证。硬件验证失败时留在当前模块；只有明确闭环授权才自动迭代，日常不重复完整验收。

### 集成与交付

全部模块结束后：

1. `engineering-ops` 校验工程配置和可复现构建。
2. `rigorous-test` 覆盖启动、正常、边界、故障、低功耗、BLE 和恢复路径。
3. `workflow.ps1 final-check` 生成最终构建/依赖状态。
4. `final-reviewer` 独立终审。
5. 更新项目状态和交付说明；未做的硬件项必须显式列为待验证。

不得自动烧录、提交、推送或发布；烧录不强制 Gate，但仍需用户意图和工具级范围/verify 校验。

## 状态与边界

状态只写目标项目的 `PROGRESS.md`、`TODO.md`、`MEMORY.md`、`context/`、`reports/`、
`logs/`。没有硬件时使用 `PENDING_HARDWARE/[待硬件验证]`；绝不把静态检查当作真机成功。

用户说暂停时立即停止。测试烧录可直接进行；仅模块正式完成、准备提交/交付或用户明确要求时，
才执行完整构建、依赖、测试和终审证据。
