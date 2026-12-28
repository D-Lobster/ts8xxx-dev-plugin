---
name: ts800x-module-dev
description: TS800X L2 独立模块设计、实现与工程集成。日常按用户指定终点推进；仅正式模块完成时补齐代码质量、Rebuild、依赖和测试证据，handoff 按等级及交接需要生成。
---

# TS800X 单模块开发

边界清晰、可独立验证的模块用本 Skill。涉及多模块边界或已有项目广泛改动时，分别见
`ts800x-workflow`（新项目流程）或 `ts800x-maintenance`（维护）。不负责改需求或跨模块架构决策。

## 输入契约

实现前核对：模块名、职责、API、调用周期、状态/错误、硬件资源、依赖、并发/ISR 边界、功耗要求和验收测试。已在当前对话或项目资料中明确的信息直接复用；只有缺失信息会改变设计、公共接口或硬件行为时才暂停确认。输入冲突时返回架构阶段，不自行改变公共接口。

## 实现步骤

1. 按 L2 风险核对相关调用链和符号冲突，完整依赖报告仅正式完成或必要时生成。
2. 搜索目标项目已集成和可复用模块；可复用则优先复用。
3. 搜索 SDK examples 和 `ts800x-code-reader`，核对真实 API 与已知缺陷。
4. 定义最小 `.h` 接口；实现直接逻辑，不增加单调用者 wrapper、回调链或未来抽象。
5. 遵循实际芯片和 SDK 适用的 R01-R30。R12 ISR 日志按需；R20 GPIO2 PWM 禁令仅 TS8001；R22 仅 SDK 1.x；R27 仅 TS8001 SDK 1.x 启用 BLE 时强制 BBTIME 检测。TS8001 SDK 2.x 不强制，TS8100 全版本不添加 BBTIME。R30 所有 TS8XXX 应用构建仅开启 SDK 的 WDT 宏 TS_EN_WDG，已开启则不改。保持初始化、喂狗逻辑、时间参数和其他代码不变。R28 按实际 RAM/map/保留区；R29 SDK 1.x 强制 -O1，SDK 2.0 参考范例且无统一等级。所有环境遵共享变量并发安全；Flash 遵 R23 不跨页及优先四字节对齐。
6. 接入实际 SDK 调度和工程配置（Keil 时为 .uvprojx）；仅生成未调用的文件不算集成（见下方集成诊断）。
7. 日常使用对应 build 工具初验；正式模块验证使用 workflow.ps1 verify-module，R28 按目标核实。
8. 按需通过 JLink/UART/OTA 快速验证；开发测试烧录不强制 Gate，写入后必须 verify/完整性确认。
9. 仅正式模块验收时运行 `ts800x-code-quality` 并记录证据，再次执行 `verify-module` 完成 Rebuild 和依赖报告。
10. 按正式验收范围完成日志、测试输入和回归；无硬件时记录测试步骤和验收标准。

步骤 9-10 是模块完成检查。日常人机协作在步骤 7 构建成功、步骤 8 已授权烧录及校验完成后默认停止，汇报预期现象并等待用户测试；没有烧录授权或硬件条件不足则停在编译或安全阶段。仅明确要求闭环调试才自动读日志、修改并迭代，
不要求每轮都执行 code-quality、依赖分析和终审；未完成这些检查时不得宣称模块正式完成。

## 集成诊断

只依据目标工程的实际 `.uvprojx`、源文件和构建日志操作。不要假设工程名、目录、调度周期、
引脚或工具链中存在 GNU `nm`。

集成检查：
1. 找到用户指定或项目中唯一的 `.uvprojx`，记录绝对路径。
2. 确认新代码位于目标工程的实际应用目录，SDK 保持只读。
3. 在 `.uvprojx` 中加入需要编译的 `.c`，路径相对工程文件有效且无重复条目。
4. 仅在编译确实需要时增加 include path；不要用宽泛根目录掩盖错误依赖。
5. 核对 `.h` 声明与 `.c` 定义的名称、类型、链接属性和条件编译一致。
6. 从目标项目现有入口确定初始化、周期任务或事件入口；事件驱动模块不强制伪造 `process_10ms`。

错误定位：
- 头文件缺失：报告 include 语句、当前 include 路径和缺失文件的真实位置。
- 未定义符号：确认调用点、声明、定义、源文件是否入工程以及定义是否被 `static`/宏排除。
- 重复符号：定位所有定义，保留唯一所有者，不用弱符号掩盖冲突。
- 签名不一致：以头文件和实际 ABI 为证据修正，不做强制类型转换规避。
- 链接区域溢出：读取 map/build 输出和链接配置；不要先删功能或改 SDK。

## 代码质量白名单

硬件时序、ISR、协议帧、状态机 switch 和 SDK 固定调用序列可以不做结构简化，但仍检查边界、
错误处理和规则合规，并在 code-quality evidence 中记录白名单理由。

## handoff 输出（按需；L3 或正式交接保留）

写入 `<project>/context/handoffs/<module>/worker_output.json`：

```json
{
  "schema_version": 1,
  "handoff_type": "WORKER_OUTPUT",
  "project": "<project>",
  "module": "<module>",
  "timestamp": "RFC3339",
  "status": "PASS|FAIL|PENDING_HARDWARE",
  "inputs": ["context/handoffs/module_specs/<module>.md"],
  "outputs": ["<actual-application-root>/modules/<module>.c", "<actual-application-root>/modules/<module>.h"],
  "evidence": ["build", "code-quality", "dependency", "test/log"],
  "open_issues": [],
  "next_action": "<explicit action>"
}
```

写后重新解析 JSON，并同步项目 `PROJECT_HANDOFF.md`。

## 退出条件

模块只有同时满足以下条件才完成：

- 源文件已在项目和 `.uvprojx`；
- 两次 build 均 0/0 且产物新鲜；
- code-quality 与依赖报告存在；
- 测试烧录、verify/完整性和硬件验证状态明确；
- 硬件 PASS 或明确 PENDING_HARDWARE；
- 必要的进度与交接证据已更新（L2 按需，L3 保留）。

用户提供"已验证模块"也必须至少核对接口、工程集成和当前项目 build，不能直接信任标签。
