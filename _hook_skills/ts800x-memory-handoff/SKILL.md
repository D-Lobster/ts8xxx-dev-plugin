---
name: ts800x-memory-handoff
description: TS800X 项目内重要状态持久化、上下文风险预警与跨会话/跨 Agent 接管。用于持续研发任务的阶段检查点、上下文接近上限时的提前交接，以及用户明确要求交接时；日常 L1 小修改不强制生成全套状态文档。
---

# TS800X 项目内 Handoff

本 Skill 负责 TS8XXX 工程状态交接；全局会话风险判断遵循「承序 · Project Relay」。项目研发会话不应等到 ChatGPT 显示长度上限才开始交接。

## 1. 上下文生命周期触发

在持续研发、多阶段任务、代码审查、构建/调试和多设备联调中，每轮轻量检查是否存在上下文风险。不得声称能够读取 ChatGPT 精确 Token、剩余窗口或后台监控。

### GREEN — 正常

工程状态清晰、任务跨度有限，继续工作。日常 L1 小修改不强制创建全套交接文档。

### AMBER — 提前检查点

当以下风险信号中出现两项或以上，且仍有重要未完成任务时，建立项目检查点：
- 多次读取/修改源码、工程配置或 SDK 资料；
- 大量编译日志、串口日志、抓包、功耗数据或工具输出进入会话；
- 已跨越多个开发阶段或形成多项关键技术决策；
- 多模块、多设备或多个分支并行推进；
- 后续步骤依赖早期时序、寄存器、协议或硬件决策；
- 出现历史细节遗漏、重复核对或内容截断迹象。

AMBER 时：
1. 在安全工作边界保存当前检查点；
2. 更新项目 PROGRESS.md、TODO.md、MEMORY.md 和必要的 context/ 产物；
3. 立即生成或更新 PROJECT_HANDOFF.md，不要等到 RED；
4. 同时生成可复制的新会话接管提示词，并提醒用户建议准备切换新会话。

### RED — 立即交接

出现 ChatGPT 会话长度上限提示、用户报告无法继续、上下文明显截断，或 AMBER 后继续进行了高密度研发时，立即完成交接：
1. 停止引入非必要的新工作；
2. 核对工程路径、Git 分支/Commit/dirty 状态；
3. 读取最新 build/test/flash/UART/硬件证据；
4. 生成或更新工程根目录 PROJECT_HANDOFF.md；
5. 生成可复制的新会话接管提示词，要求新会话先读交接文件并核验工程；
6. 本地写入失败时，明确说明并在回复中输出完整交接内容。

不能自动创建 ChatGPT 新会话；必须提供启动提示词，由用户开启新会话。

## 2. 交接物目录

仅在用户要求交接、AMBER/RED 风险触发、跨阶段/Agent 协作、L3 系统项目或需要持久化重要决策/证据时创建完整交接物。交接物放在目标项目，不放在宿主 home 目录：

    <project>/
    ├── PROJECT_HANDOFF.md
    ├── PROGRESS.md
    ├── TODO.md
    ├── MEMORY.md
    └── context/
        ├── module_status.json
        ├── code_map.yaml
        └── handoffs/
            ├── requirements.md
            ├── architecture.md
            ├── module_specs/<module>.md
            ├── <module>/worker_output.json
            ├── <module>/test_report.json
            ├── <module>/review_result.json
            └── ops/ops_report.json

## 3. 最小 JSON 字段

每个 JSON 交接物至少包含 schema_version、handoff_type、project、module、timestamp、status、inputs、outputs、evidence、open_issues 和 next_action。阶段可以增加字段，但不得删除这些公共字段。路径使用项目相对路径；外部工具路径可另行注明，不要把宿主用户名或机器绝对路径写成接口契约。

## 4. 写入规则

1. 先验证输入产物存在且可解析。
2. 写入本阶段产物后重新读取，验证 JSON/Markdown 非空。
3. 同步更新 PROGRESS.md；重要决策写 MEMORY.md，未完成项写 TODO.md。
4. 状态为 PASS 时必须附实际命令、退出码或硬件证据；推测不能作为 evidence。
5. 无硬件时使用 PENDING_HARDWARE，不能伪装成 PASS。
6. 下一宿主从项目文件恢复，不依赖聊天历史或 Claude/Codex/Pi 私有缓存。
7. 新会话必须核验实际源码、Git 和最新证据；源码和证据优先于旧交接摘要。
8. 不在交接资料中写入凭据、密钥、Token 或客户隐私数据。

workflow.ps1 管理 context/module_status.json；不要手工创造同义字段或平行状态文件。
