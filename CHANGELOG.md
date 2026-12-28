# 更新日志

版本号与本插件 workflow.manifest.json 的 workflow_version 保持一致.

## 2.2.15

- 源码自检核对 .npmignore，安装后直接检查包内缓存和文件完整性。

## 2.2.14

- 项目状态只维护工程根目录的 PROJECT_HANDOFF.md。先读后合并进度、决策和待办，写后回读核验。保留已有 README 和历史文件，不自动创建或更新其他状态文档。
- R27 仅 TS8001 SDK 1.x BLE 强制检测，TS8100 不添加 BBTIME。R30 只开启 TS_EN_WDG。

## 2.2.13

- FAQ 2.9 Q5：增加 TS8001 SDK 1.6.4 透传 UART RX 921600 丢字节的排查、FIFO 接收回调修改及验证范围。

## v2.2.12

- 修正 R20：GPIO2 禁止 PWM 仅适用于 TS8001（SDK 1.x / 2.0.x），TS8100 不套用该禁令，仍需核对实际引脚复用能力。
- 同步权威编码规范、审查清单、适用矩阵、FAQ、开发/静态分析/终审 Skill 及 DSH 预设；保留 R30 和既有 27 个 Skill。
- 本次为规则纠错，未新增硬件实测。

## v2.2.11

- R30 保留所有构建必须开启硬件 WDT 的规则，不附加项目策略文件、专项脚本或交付门禁。
- 新增 FAQ 2.14：Notify 长包资源耗尽导致 supervision timeout 后 GAPEVT_DISCONNECTED 不分发、ADV 不恢复的现场案例。
- 在 ts800x-faq 中增加症状匹配与自动推荐规则：核实目标 SDK errno、共享 BLE buffer pool、ACL TX 与 HCI Disconnect Complete 事件路径后，优先建议在现有 userSimpleProfile_Notify（或等价公共 Notify 入口）内做资源 admission control 和非阻塞退避；无需新增自定义 .h/辅助函数。
- 明确 -EAGAIN pending 数据保留、禁止忙等/丢包/伪造断连事件；V1.6.4 参数仅为现场案例验证起点，不跨 SDK 直接套用。
- 在 ts800x-sdk-bug-reference 中补充案例交叉索引，并明确该应用层 workaround 不等于通用 ROM 缺陷结论。

## v2.2.10

- 新增 R30：所有 TS8XXX 应用固件（调试、测试、客户验证、量产）必须启用硬件 WDT，禁止测试配置关闭或绕过。
- 同步编码规范 Skill、工作流、GPT/DSH 入口和最终审查清单。

## v2.2.8

- Make Chengxu Desktop Agent the sole Windows execution path for ChatGPT-assisted development; when unavailable, report BLOCKED and wait rather than switching executors.
- Remove legacy fallback-executor references from the GPT instructions, README, manifest, and TS-LINK Pro Skill.
- Keep the existing 27-Skill bundle and marketplace catalog entry; the stable latest-release asset will serve this version.

## v2.2.7

- Clarify that all 27 bundled Skills can be discovered and used directly in a standard DSH session; selecting the dedicated 「TS8XXX 系列开发」Agent Preset is no longer required.
- Retain the dedicated Agent Preset as an optional workflow entry point for users who prefer it.
- Correct both plugin-manager and ZIP installation instructions to recommend standard mode by default.

## v2.2.6

新增 TS-LINK Pro 独立开发技能：

- 新增 USB HID 设备枚举、唯一设备选择、CMSIS-DAP DAP_Info 查询和 0x51/0x03 目标芯片 ID 只读探测。
- 使用 Windows HID / SetupAPI ctypes 实现，不依赖额外 Python HID 第三方包。
- 固化实机验证基线：TS-Link CMSIS-DAP VID/PID 0x5453/0x1002、固件 2.0.0、报告长度 65、目标原始 ID 0x00000054，三次响应及校验和一致。
- 明确与 SEGGER J-Link、TS800X UART ROM 下载分离；当前版本不开放擦除、烧录、配置字、MAC、密码、次数或 IAP 写入。
- 标记 0xFF 离线协议长度问题及 CMSIS-DAP DP-IDCODE 读取待验证项，不把未验证行为作为已实现能力。

- Added rope-skipping-dev with reusable counting, display, power, connectivity guidance, 39 source/reference/template files and display-driver examples.
- Refined the verified driver notes: TM1668 remains unchanged and is marked as hardware-verified by the user; three-Hall algorithm finalization is deferred until waveform-based confirmation; LED-matrix shared display-buffer reads now use a sequence-locked snapshot; MXC51 adds checked initialization/clear APIs while retaining legacy wrappers.
- Updated rope-skipping display shutdown and verification guidance to distinguish communication-driven displays from direct-scan LED matrices.
- Registered easyeda-schematic-design with its 11-file scripts/assets/reference bundle; source and local copy SHA-256 verified identical.

## v2.2.5

统一固件烧录授权和整片擦除策略：

- 用户明确要求调试且本次流程需要重新下载固件，或明确要求固件烧录时，整片 Flash 擦除属于本次烧录授权，不再重复询问。
- J-Link、UART RTS、UART 手动 RESET 统一执行 TS8001 / TS8100 整片擦除；只探测/只读操作不擦除，BLE OTA 保持独立策略。
- J-Link 底层拒绝显式范围擦除；先校验固件所有段的地址范围，再执行 Chip Erase。
- 增加 TS8001 / TS8100 整片擦除与拒绝局部擦除的参数化测试。
- 同步 DSH 与 ChatGPT 远程开发入口和相关 Skills。

## v2.2.4

同步 2026-12-02 的 TS8XXX 工作流源码，发布内容与工作流仓库保持一致：

- 更新 DSH 随包 24 个技能、R01-R29 规范、终审清单及 L1/L2/L3 流程。
- 按实际芯片与 SDK 明确 R20、R22、R27、R28、R29 的适用范围，移除旧版将 SDK 1.x 规则套用于所有目标的表述。
- 同步 UART 下载流程：仅保留 RTS 硬件复位自动烧录和手动 RESET 进入 ROM Bootloader；移除 A0/A1 + Magic Key、BREAK 唤醒和 MCU 解析器示例。
- 保留插件管理器/市场安装的 `customSkillDirs` 技能自注册能力，以及 ZIP 安装路线的 Junction 技能链接。
- 修正插件构建流程：只打包 manifest 注册且位于 `_hook_skills` 的 DSH 技能；保留 GPT Remote 说明、插件检查/APP 审计脚本；构建时执行一致性和测试校验。
- 清理旧发布包中不再属于当前 UART 流程的文件及缓存产物。
- 修复 install.ps1 -DryRun 在未安装状态下错误读取目标目录，以及预览链接目标和完成状态不准确的问题。

## v2.2.3

修复插件管理器/市场安装路线下技能不注册的问题：

- 预设声明为 `skill-filesystem` 补 `customSkillDirs`，指向包内 `_hook_skills`。此前只有 `install.ps1` 的 Junction 路线能发现技能。
- README 修正预设行 id（`preset-ts8xxx-dev`），并新增两条安装路线的技能注册对照表（二选一，同时使用会重复列出）。

## v2.2.2

- 单一编码规范源、自动同步 Skill、逐条终审证据；R08 统一 Allman。
- 新增 APP 基础扫描与 R24 近似直接调用深度、正反例测试。
- 明确 L1/L2/L3，清理不存在的旧工作流入口，新增 GPT 远程开发入口。
- 保留 2.2.1 市场入口与现有硬件工具。

## v2.2.1

插件市场收录准备：

- 新增 `index.js` 导出 `apply(ctx)`（bundle patch 层本身不产生 Host 行，该导出为兼容性空实现）。
- `package.json` 增加 `main` / `exports` 与 `dsh-plugin` 等 keywords。
- GitHub 仓库添加 `dsh-plugin` topic（市场按 topic 自动聚合）。

## v2.2.0

插件家族化重命名：

- 仓库/包名：`ts8xxx-dev-plugin`；预设 id：`ts8xxx-dev`；显示名：「TS8XXX 系列开发」。
- 移除旧仓库名绑定，为后续在同一插件内扩展芯片和 SDK 版本预留空间。
- `package.json` 移除 `private`，为插件市场发布准备。

## v2.1.0

首个公开版本：

- DeepSeek Harness Agent Preset「TS8XXX 系列开发」。
- 自包含安装包：预设 + 24 个 TS8XXX 技能 + R01-R29 规则 + 工作流规范。
- `install.ps1` 支持预设合并、技能 Junction、环境变量、`-Check` / `-DryRun` / `-Uninstall` / `-Force` / `-Profile` / `-Mode Copy`。
- `check_preset_patch.mjs` 使用已安装 DSH 解析器校验预设声明。
