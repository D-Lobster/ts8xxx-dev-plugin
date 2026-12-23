# GPT Remote Development

ChatGPT 通过 TS8XXX 系列开发 GPT 插件接入研发工作流，Windows 本地工程操作仅使用用户已配置、连接并授权的本机开发工具。若该工具不可用或缺少所需能力，报告 BLOCKED 并等待恢复，不切换其他执行器。ChatGPT 不是原生加载 DSH bundle。每个新会话先指定本插件绝对路径与目标工程路径。

1. 读取 VERSION、workflow.manifest.json、AGENTS.md、WORKFLOW.md、RULES/CODING_STANDARD.md。确认版本一致与用户目标，按 L1/L2/L3 路由。
2. 根据任务读取 _hook_skills/<skill>/SKILL.md 的完整正文，并核对其中真实脚本路径及工具参数。相对路径以本插件根为准。TS-LINK Pro 任务使用 `ts-link-pro-programmer`；当前仅支持 HID 枚举和只读 probe，不得把它当作 J-Link 或 UART 烧录通道。
3. For rope-skipping product/firmware tasks, load rope-skipping-dev; for EasyEDA schematic drawing and review, load easyeda-schematic-design.
4. 通过远程工具读取目标工程、执行 PowerShell/Node/Python；编译、烧录、OTA、RTT、功耗等仅用对应 Skill 的现有工具，禁止猜测地址、设备、API。烧录须用户意图明确并校验目标和产物；用户明确要求调试且本次流程需要重新下载固件，或明确要求固件烧录时，整片 Flash 擦除属于本次烧录授权，不得另行询问。J-Link、UART RTS、UART 手动 RESET 统一整片擦除；BLE OTA 使用独立策略。
5. L1 只执行必要闭环；L2 完成 APP 扫描/质量/Rebuild/依赖/回归；L3 独立终审并逐条提供 R01-R29 证据。未执行不得称通过。
6. 保护客户源码和日志：不将其上传到公开插件仓库；仅提交授权的插件改动。项目状态写入目标项目，不依赖聊天记忆。没有设备连接或工具权限时明确 BLOCKED。

## R30 硬件 WDT

所有 TS8XXX 应用固件（TS8001 / TS8100，SDK 1.x / 2.0.x）在调试、测试、工厂、客户验证和量产配置中都必须启用硬件 WDT。使用目标 SDK 的初始化和喂狗接口，禁止通过宏、构建配置或运行模式关闭或绕过。核对实际启动路径；未开启时在授权的应用范围内补上，不把配置声明当成已经启用。

新会话示例：使用 TS8XXX 系列开发 GPT 插件，通过已配置并授权的本机开发工具读取电脑上的 GPT_REMOTE.md，按其规范开发目标工程 <绝对路径>。先确认插件版本和目标工程，不自动烧录；若该工具不可用或缺少所需能力，报告 BLOCKED，不切换其他执行器。


## Notify 长包断连故障的 FAQ 路由

遇到 Notify 长包/连续发送返回 `-12`，Central 突然断电或无线失联，supervision timeout 后未进入 `GAPEVT_DISCONNECTED`、ADV 不恢复且 UART 仍运行时，必须检索 `ts800x-faq` 的 FAQ 2.14。先核对目标 SDK 的 errno、共享 BLE buffer pool、ACL TX 与 HCI Disconnect Complete 事件分发；证据匹配后，优先建议在现有 `userSimpleProfile_Notify()`（或等价公共 Notify 入口）内完成连接/MTU/pool/ACL/非阻塞退避保护，不要求新增自定义 `.h` 或辅助函数。上层必须保留 `-EAGAIN` 对应的 pending 数据，禁止忙等或丢弃。V1.6.4 案例参数不得跨 SDK 直接套用，按 FAQ 2.14 重新核实。
