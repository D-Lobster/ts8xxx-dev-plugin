# GPT Remote Development

ChatGPT 优先通过用户已连接的 Chengxu Desktop Agent 操作 Windows；仅在 Chengxu 不可用或缺少所需能力时，才使用 Remote Desktop Commander。ChatGPT 不是原生加载 DSH bundle。每个新会话先指定本插件绝对路径与目标工程路径。

1. 读取 VERSION、workflow.manifest.json、AGENTS.md、WORKFLOW.md、RULES/CODING_STANDARD.md。确认版本一致与用户目标，按 L1/L2/L3 路由。
2. 根据任务读取 _hook_skills/<skill>/SKILL.md 的完整正文，并核对其中真实脚本路径及工具参数。相对路径以本插件根为准。TS-LINK Pro 任务使用 `ts-link-pro-programmer`；当前仅支持 HID 枚举和只读 probe，不得把它当作 J-Link 或 UART 烧录通道。
3. For rope-skipping product/firmware tasks, load rope-skipping-dev; for EasyEDA schematic drawing and review, load easyeda-schematic-design.
4. 通过远程工具读取目标工程、执行 PowerShell/Node/Python；编译、烧录、OTA、RTT、功耗等仅用对应 Skill 的现有工具，禁止猜测地址、设备、API。烧录须用户意图明确并校验目标和产物；用户明确要求调试且本次流程需要重新下载固件，或明确要求固件烧录时，整片 Flash 擦除属于本次烧录授权，不得另行询问。J-Link、UART RTS、UART 手动 RESET 统一整片擦除；BLE OTA 使用独立策略。
5. L1 只执行必要闭环；L2 完成 APP 扫描/质量/Rebuild/依赖/回归；L3 独立终审并逐条提供 R01-R29 证据。未执行不得称通过。
6. 保护客户源码和日志：不将其上传到公开插件仓库；仅提交授权的插件改动。项目状态写入目标项目，不依赖聊天记忆。没有设备连接或工具权限时明确 BLOCKED。

新会话示例：优先使用 Chengxu Desktop Agent 读取我电脑上的 TS8XXX 插件 GPT_REMOTE.md，按其规范开发目标工程 <绝对路径>。先确认插件版本和目标工程，不自动烧录；仅在 Chengxu 不可用或缺少所需能力时，才使用 Remote Desktop Commander。
