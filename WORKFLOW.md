# TS8XXX DSH Plugin Workflow

本文件是 TS8XXX DSH 独立插件的统一流程规范。规则细节见
RULES/CODING_STANDARD.md（R01-R30）；宿主入口见 README.md 与 GPT_REMOTE.md。

## 1. 边界

| 规则 | 要求 |
|------|------|
| SDK | 目标 SDK 只读，应用目录按实际工程，不固定 APP/ 或 ts800x_sdk/ |
| 驱动 | 先查已集成模块、可复用模块、目标 SDK 范例和实际 API |
| 构建 | 0 Error / 0 Warning + 新鲜非空 HEX/BIN |
| 验证 | 没有新鲜证据不声称完成；没有真机证据不声称硬件成功 |
| 停止 | 用户说暂停时立即停止并汇报当前清单 |

ISR、阻塞、动态内存、Flash、LOG ASCII 等硬性红线见 `RULES/CODING_STANDARD.md` R12-R29。

## Mandatory WDT

Every TS8XXX application firmware build MUST enable hardware WDT: debug, test, factory, customer-validation and production. No build flag, test macro or runtime mode may disable or bypass it. Feed only after scheduler/critical-task health checks prove forward progress; never feed unconditionally from an ISR. Validate the target-specific timeout, sleep and Flash/OTA coordination, reset-cause capture, and controlled watchdog-reset behavior. See R30 in RULES/CODING_STANDARD.md.
## 2. 任务入口与自动分级（W02-W10）

开发等级、执行终点、正式交付相互独立。用户意图优先，不将分级等同于自动烧录或闭环授权。

| 等级 | 判断依据 | 日常流程 | 正式完成 |
|---|---|---|---|
| L1 快速开发 | 参数、局部修复、编译错误、调试日志，影响范围明确 | 定位相关代码 → 最小修改 → Build 0/0 → 已授权烧录校验 → 停止 | 按需专项测试；正式交付另行检查 |
| L2 模块开发 | 驱动、算法、独立模块、状态机或公共接口变更 | 模块需求/影响范围 → 本地 SDK/范例 → 实现集成 → Build → 已授权烧录校验 → 停止 | 质量审核、回归 Rebuild、依赖与专项测试 |
| L3 系统开发 | 新产品、跨芯片/SDK 移植、多模块架构变更 | 需求与架构 → 基线 → 逐模块 L2 → 系统集成 | 系统回归、功耗/稳定性（适用时）、终审 |

AI 按实际影响和风险自动选级，不按行数、不要求用户手选。L1 若涉及 BLE 协议、ISR 时序、Flash、休眠状态机、公共接口或多模块风险，升级 L2；跨架构升级 L3。单独查看、讨论、编译、烧录、OTA、抓日志、测功耗、审查等直接调用相应工具，不启动额外开发流程。用户已明确的需求、授权和方案不重复确认；只有需求冲突、核心行为/硬件映射未确定、非例行破坏性操作或缺关键安全信息才询问。**例外：用户明确要求调试且本次流程需要重新下载固件，或明确要求固件烧录时，默认包含整片 Flash 擦除，这是已授权的常规烧录步骤，不得因整片擦除再次询问；J-Link、UART RTS、UART 手动 RESET 均按目标芯片执行整片擦除，BLE OTA 继续使用独立 OTA 策略。** 用户明确要求只探测/只读时不得擦除。Git 提交/推送/发布仍需授权。

先从工程配置、实际 SDK 版本说明、头文件及范例核实芯片/版本/工具链；TS8001/TS8100 × SDK 1.x/2.0.x 执行相应 R01-R30。未知版本不得猜测或套用专属规则；SDK 只读，不复制内部源码。

### 已有项目与文档

先保护用户改动，读取相关代码；L1 不强制 Code Map、基线编译或全工程依赖报告。L2 依据公共接口、协议、时序、低功耗等风险检查调用链，必要时基线或专项依赖；L3 系统基线、模块边界和系统依赖必须明确。移植遵 R25。L1 不强制生成 PROGRESS/TODO/MEMORY 或 handoff；L2 重要节点记录，设计/Code Map/handoff 按需；L3 保留需求、架构、模块验收和项目状态。正式验收保留必要构建、依赖、测试与终审证据。

### 执行终点（适用于所有开发等级）

默认采用人机协作模式：用户已授权本轮开发烧录且目标、通道和硬件条件明确时，编译成功后烧录（或 OTA），完成工具级 Verify/协议完整性校验及必要启动操作即停止，汇报预期现象，标记待用户测试。未授权烧录、无硬件或目标不明确时，停在编译或当前安全阶段。用户明确要求只读、讨论、修改、编译、烧录、读取日志等终点时，以其指令为准；单独要求读日志不等于授权继续修改。
仅在用户明确要求闭环调试、自行调试或自行测试等相应任务时，才在授权范围内继续采集证据、分析、修改、编译、烧录和验证。自行测试不自动授权修改；遇到硬件阻塞、用户暂停或验收条件满足时停止。默认停止不代表模块完成，正式模块验收及交付的完整检查保持不变。

## 3. 每模块验证循环

L2/L3 按模块推进；以下是正式模块验收所需证据，不是每轮日常开发的强制步骤：

1. 确认输入/输出/时序/错误处理/验收标准
2. 查目标项目已集成/可复用模块；若工程或目标 SDK 实际存在 prebuilt_modules，再核对其内容；继续查目标 SDK examples、头文件和真实 API
3. 实现并接入实际调度、工程配置及目标工具链
4. build 0/0 + 新鲜产物
5. 按授权写入并校验（JLink / UART / BLE OTA 三选一），不强制 Gate；默认到此停止，按执行终点决定是否继续日志/行为验证
6. `ts800x-code-quality`（白名单项记录理由）
7. 强制 Rebuild，再次取得 0/0 与新鲜产物
8. `dependency_report.json`（推断项带 `file:line`，人工覆盖函数指针/宏分发）
9. 按需再次写入，完成 RTT/UART/BLE + 用户物理/视觉回归
10. 写 `[已验证]` 证据；无硬件写结构化 `[待硬件验证]`（测试步骤与验收标准）

待硬件 JSON 最小格式：`{"tests":[{"name":"...","procedure":"...","acceptance":"..."}]}`。

步骤 6-10 属于正式模块完成检查；默认烧录校验后停止，不声明功能通过。日常 Build；变更优化、链接、SDK、关键工程配置及正式模块完成/交付时 Rebuild。已授权单独烧录当前已核实的固件无需重复构建。

状态机：init（按需）→ verify-module（初次 Build）→ mark-code-quality → verify-module（直接 Rebuild，不重复初次 Build）。有证据缺失或变更时重验。依赖报告在正式模块完成或交付时生成；相同输入、分析范围和报告内容可复用。代码、配置、SDK、工具链、产物或测试设备/条件变化使相关证据失效；旧状态没有指纹时不得自动视为当前通过。正式交付始终 Rebuild。仅普通文档变化不触发编译；外部依赖或工具链不能确认时保守重验。

DSH 会话不依赖工作流仓库中的 PowerShell 状态机脚本。正式验收时，使用本包对应 Skills 记录 Build、质量、依赖、烧录和硬件验证证据；记录应绑定当前源码、芯片/SDK、工具链、固件 SHA256、设备和测试条件。缺少真实证据时标记 [待硬件验证]，不得将旧状态视为当前通过。

## 4. 烧录策略

日常测试烧录不要求完整流程检查。写入前只执行工具级必要检查：

```text
【测试烧录检查】
- [x] 固件文件存在且非空
- [x] 地址与长度落在目标 Flash 范围
- [x] 目标设备/通道明确
- [x] 写入后执行 verify 或协议完整性校验
- [ ] 日志/物理行为验证（用户测试，或明确授权后由 AI 执行）
```

`pre_flash_gate.ps1` 仅作为兼容的可选交付审计，可检查源码路径、
工程集成、依赖 JSON 和产物时间戳；审计失败不阻止开发测试烧录。正式模块完成及交付由有效构建、质量、依赖、测试及终审证据决定；日常不强制完整 Gate。

## 5. 写入通道

| 通道 | 何时用 | 实现 |
|------|--------|------|
| **JLink**（默认有线） | 有线烧录 / RTT / 调试 | `ts800x-flash`（策略 + `run_cli.ps1` CLI 实现一体，无 MCP server） |
| **TS-LINK Pro**（USB HID） | 编程器识别 / 在线芯片 ID 探测（当前只读） | `ts-link-pro-programmer` |
| **UART** | 串口烧录 / 无人值守 | `ts800x-uart-download`（RTS 自动复位推荐 + 人工 RESET 两模式合一） |
| **BLE OTA** | 无线升级 | `ts800x-ble-ota`；生产需 64 字节签名 |

### Product-domain Skills

| Domain | Tasks | Skill |
|---|---|---|
| Rope-skipping product development | Counting, display, power, connectivity, drivers and hardware verification | rope-skipping-dev |
| EasyEDA schematic design | Schematic drawing, netlist checks, save/reload verification and review | easyeda-schematic-design |

PPK2 不是普通 JLink 烧录的依赖。只有 PPK2 已为功耗测量接入，且用户明确确认
DUT 当前仅由 PPK2 供电时，才允许执行下列可选联动：

- 测量后紧接着烧录：测量使用 `--keep-power`，或在 JLink connect 前重新执行
  `power --state on`。
- JLink connect 因深度睡眠失败：当场通过 PPK2 `scan` + `info` 后执行一次
  `power --state cycle`，再重试一次 JLink connect。

未满足上述条件时不得扫描或操作 PPK2。`power cycle` 是冷启动复位，不是保留
RAM/运行状态的睡眠唤醒；PPK2 供电命令成功也只证明命令已发送，后续 JLink connect
成功才构成 DUT 已可调试的端到端证据。

## 6. 日志与硬件证据

核实目标 SDK 和工程的实际日志后端；仅按用户要求、明确闭环或正式验收执行日志采集。旧 SDK 的 APP_CFG_LOG_TYPE 按实际定义使用 RTT/UART。
`log_analyze.py` 把 ERROR/FAIL/WARN/空日志判为失败。日志通过只证明文本可观测；
LED/按键/马达等仍需人工观察。

## 7. R30 WDT 代码审查与量产门禁

- 每个 TS8XXX 应用工程必须维护 WDT_POLICY.json，从插件根目录的 WDT_POLICY.template.json 初始化。
- 所有 debug/test/factory/customer-validation/production 构建配置逐一列入；任一 profile 未明确启用 WDT 即 FAIL。
- 模块正式验收、客户交付和量产交付前，执行 node scripts/audit-wdt.cjs <PROJECT_ROOT> <PROJECT_ROOT>/reports/wdt/r30_audit.json。
- 必须有当前版本正常运行、受控停止关键任务后的 WDT 复位、所有构建配置复核证据。证据必须是工程内真实文件并绑定源码/固件版本。
- PASS 才可进入正式交付；BLOCKED 不可验收；发现 WDT 关闭配置为 FAIL。静态扫描不能代替真机故障注入。

## 8. Git 与独立正式交付

正式交付独立于 L1/L2/L3；明确要求客户正式版本才执行完整交付，不因普通开发或复制测试固件自动启动。按实际变更范围审核，完整最终 Rebuild、依赖、质量、适用 R01-R30、功能回归及终审，核实芯片/SDK/版本/HEX/BIN/OTA 产物与说明。旧项目历史证据未绑定当前版本不得直接用于交付。

- 默认功能分支；直接在 `main`/`master` 需用户授权。
- Commit：`feat|fix|refactor|docs|chore|test: <summary>`。`git add` 限定路径。
- 提交前需新鲜构建 + 模块验证；push 由用户请求。
- 终审：执行 `ts800x-build` 强制 Rebuild，再执行 `ts800x-final-reviewer`，输入含 diff、build、
  依赖报告、R01-R30 合规、硬件 PASS/PENDING。
- 阻断项为零且证据完整才交付；有待硬件项时结论只能是 `PASS_WITH_PENDING_HARDWARE`，不得写"功能正常"。

## 8. 项目状态

状态文件维护在**目标项目**根目录（非本仓库）：

```
PROGRESS.md   TODO.md   MEMORY.md   context/   reports/   logs/
```

按等级与实际需要维护；L1 不强制建档。声称已交接或正式完成时，所需证据必须存在且可解析。


## Notify 长包断连故障的 FAQ 路由

遇到 Notify 长包/连续发送返回 `-12`，Central 突然断电或无线失联，supervision timeout 后未进入 `GAPEVT_DISCONNECTED`、ADV 不恢复且 UART 仍运行时，必须检索 `ts800x-faq` 的 FAQ 2.14。先核对目标 SDK 的 errno、共享 BLE buffer pool、ACL TX 与 HCI Disconnect Complete 事件分发；证据匹配后，优先建议在现有 `userSimpleProfile_Notify()`（或等价公共 Notify 入口）内完成连接/MTU/pool/ACL/非阻塞退避保护，不要求新增自定义 `.h` 或辅助函数。上层必须保留 `-EAGAIN` 对应的 pending 数据，禁止忙等或丢弃。V1.6.4 案例参数不得跨 SDK 直接套用，按 FAQ 2.14 重新核实。
