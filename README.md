# TS8XXX 系列开发插件 · DeepSeek Harness

将 TS8XXX BLE 固件开发工作流接入 DeepSeek Harness（DSH）。插件提供「TS8XXX 系列开发」Agent Preset，以及 27 个随包技能、R01-R30 编码规范、L1/L2/L3 执行流程和正式交付审查。

**当前支持范围：TS8001 / TS8100，SDK 1.x / 2.0.x。** 规则按实际芯片、SDK 版本和板级配置选择，不把 SDK 1.x 专属规则套用到 SDK 2.0。

**使用方式：安装后直接在 DSH 标准模式中使用即可，无需选择或切换到「TS8XXX 系列开发」Agent Preset。** 插件中的 27 个 Skill 可通过技能目录自动发现并按任务调用；专用 Preset 仅作为可选的工作流入口保留。

- 版本：`VERSION`（与 `workflow.manifest.json` 的 `workflow_version` 一致）
- 许可：MIT
- 运行环境：Windows + DeepSeek Harness；ZIP 安装路线需要 PowerShell 5.1+
- 技能：27 个，新增 TS-LINK Pro USB HID 编程器识别与在线协议探测；另含构建、J-Link、UART、BLE OTA、日志、功耗、代码质量、依赖分析和终审

## 本版重点

- rope-skipping-dev Skill: rope-skipping product development, counting/display/power/connectivity, reusable drivers and verification templates.
- easyeda-schematic-design Skill: EasyEDA schematic drawing, netlist validation and save/reload review.
- 新增独立 `ts-link-pro-programmer` 技能：TS-LINK Pro USB HID 枚举、CMSIS-DAP 信息读取和 0x51 目标芯片 ID 只读探测；烧录/擦除协议仍待进一步验证。
- 统一有线烧录授权：明确调试中重新下载固件时默认包含整片擦除，覆盖 J-Link、UART RTS 和手动 RESET；只探测/只读不擦除，BLE OTA 保持独立策略。
- 同步 2026-12-02 的工作流源码：更新 L1/L2/L3、R01-R30 条件适用规则及技能内容。
- 明确 R20 / R22 / R27 / R28 / R29 的芯片和 SDK 适用边界。
- UART 仅保留 RTS 硬件复位自动烧录，以及手动 RESET 进入 ROM Bootloader；不再提供 A0/A1 + Magic Key 软件复位、BREAK 唤醒和 MCU 解析器示例。
- DSH 插件管理器/市场安装通过 `customSkillDirs` 自动发现包内技能；ZIP 安装脚本则使用 Junction 链接。两条路线二选一，避免重复列出技能。
- ChatGPT 远程开发仅使用 Chengxu Desktop Agent；连接不可用或能力不足时报告 BLOCKED，不切换其他执行器，见 [GPT_REMOTE.md](GPT_REMOTE.md)。

## R30 WDT 工程门禁

所有调试、测试、工厂、客户验证和量产构建均必须启用硬件 WDT。首次接入目标工程时，将 WDT_POLICY.template.json 复制为工程根目录 WDT_POLICY.json，按实际芯片/SDK/API、全部构建配置和真实验证证据填写。正式模块验收、客户交付及量产前执行：

node scripts/audit-wdt.cjs <PROJECT_ROOT> <PROJECT_ROOT>/reports/wdt/r30_audit.json
npm run test:wdt-audit

审计结果 FAIL 表示存在明确阻断项；BLOCKED 表示缺少人工复核或测试证据。静态扫描不替代实机 WDT 故障注入。

## 安装

### 方式一：DSH 插件管理器（推荐）

需要本机已安装 DSH，且具备插件安装权限：

```powershell
dsh plugin --profile desktop add github:D-Lobster/ts8xxx-dev-plugin
```

安装后按 DSH 提示刷新/重启宿主，直接新建标准模式会话即可使用插件 Skill，无需选择「TS8XXX 系列开发」Agent Preset。

### 方式二：插件市场

在 DSH 插件市场搜索「TS8XXX 系列开发」或 `ts8xxx-dev-plugin`。本仓库保留 `dsh-plugin` topic 和 `index.js` 市场入口。

### 方式三：ZIP + install.ps1

1. 在 GitHub 仓库选择 **Code → Download ZIP** 并解压。
2. 打开 PowerShell，在插件目录运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

3. 刷新/重启 DSH，直接新建标准模式会话即可使用插件 Skill，无需选择「TS8XXX 系列开发」Agent Preset。

常用命令：

```powershell
# 校验安装
.\install.ps1 -Check

# 预览，不写入
.\install.ps1 -DryRun

# 指定 DSH profile
.\install.ps1 -Profile desktop

# 更新已有安装/替换冲突的同名技能链接
.\install.ps1 -Force

# 不复制到安装目录，直接使用当前目录
.\install.ps1 -NoCopy

# 卸载托管块、技能链接和安装目录
.\install.ps1 -Uninstall
```

### 两种技能发现方式必须二选一

| 安装路线 | 预设来源 | 技能发现方式 |
|---|---|---|
| 插件管理器 / 市场 | bundle 内 `cordis.patch.yml` | `skill-filesystem.customSkillDirs` 指向包内 `_hook_skills` |
| ZIP / 本地目录 + `install.ps1` | 合并到 profile patch 的托管块 | Junction 链接到 `%USERPROFILE%\.agents\skills` |

不要同时安装两条路线，否则技能可能重复显示。

## 规则适用说明

先识别芯片和 SDK，再选择规则：

- R20：GPIO2 禁止 PWM 仅适用于 TS8100。
- R22：统一多速率时基适用于 SDK 1.x；SDK 2.0 按自身架构处理。
- R27：BBTIME 存活检测仅对启用 BLE 的 SDK 1.x 工程强制。
- R28：依据实际 RAM、linker/map、保留区和休眠配置核验，不假定固定 16K/24K。
- R29：SDK 1.x 强制 -O1 且无单文件优化覆盖；SDK 2.0 不设统一优化等级。共享变量并发安全适用于所有版本。

完整规则见 [RULES/CODING_STANDARD.md](RULES/CODING_STANDARD.md)，其中 R30 强制所有调试/测试/量产固件启用 WDT。正式验收使用 scripts/audit-wdt.cjs，并在目标工程维护 WDT_POLICY.json；流程见 [WORKFLOW.md](WORKFLOW.md)。

## GPT 远程开发

ChatGPT 仅通过用户已连接的 Chengxu Desktop Agent 读取本插件 Skill 并在 Windows 上操作工程。若 Chengxu 不可用或缺少所需能力，报告 BLOCKED 并等待恢复，不切换其他执行器。ChatGPT 不是原生加载 DSH bundle。每个新会话先提供插件绝对路径和目标工程路径，并遵循 [GPT_REMOTE.md](GPT_REMOTE.md)。

## 维护与验证

本仓库不需要安装 npm 依赖。安装 Node.js 后可在插件根目录执行：

```powershell
npm run check:plugin
npm run test:app-audit
```

- `check:plugin`：检查版本一致性、27 个随包技能、hooks、R01-R30、清单路径和包文件。
- `test:app-audit`：运行 APP 静态扫描器的正向/反向样例测试。
- APP 扫描结果是静态候选项，不是自动 PASS；需人工复核。

## 包内结构

| 路径 | 说明 |
|---|---|
| `cordis.patch.yml` | DSH Agent Preset 声明及插件管理器技能发现配置 |
| `package.json` / `index.js` | DSH bundle 与市场入口 |
| `workflow.manifest.json` | 版本、技能、hooks、执行等级和宿主映射 |
| `AGENTS.md` / `WORKFLOW.md` | DSH 会话规则与开发流程 |
| `GPT_REMOTE.md` | ChatGPT + Chengxu Desktop Agent 远程开发接入说明（唯一 Windows 执行通道） |
| `RULES/` | R01-R30 编码规范和终审清单 |
| `TEMPLATES/` | PROGRESS / TODO / MEMORY 模板 |
| `_hook_skills/` | 27 个技能及其脚本、参考资料 |
| `scripts/` | 插件一致性检查和 APP 审计工具 |
| `install.ps1` | 独立安装、校验和卸载脚本 |


## BLE Notify 断连异常 FAQ

Notify 长包连续发送出现 `-12`，主机突然失联后不进入 `GAPEVT_DISCONNECTED` 且广播不恢复时，先检索 FAQ 2.14。确认目标 SDK 的错误码、共享内存池和 HCI 断连事件路径后，优先在现有 `userSimpleProfile_Notify()` 内增加资源保护；不要求新增自定义头文件。返回 `-EAGAIN` 时必须保留待发送数据并非阻塞重试，不能跨 SDK 直接复制 V1.6.4 参数。
