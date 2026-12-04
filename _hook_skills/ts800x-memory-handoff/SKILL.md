---
name: ts800x-memory-handoff
description: TS800X 项目内重要状态与跨 Agent 交接。用于用户明确要求交接、跨阶段协作或需要持久化关键决策/证据时；日常 L1 小修改不强制生成 handoff 或全套状态文档。
---

# TS800X 项目内 Handoff

仅在用户要求交接、跨阶段/Agent 协作、L3 系统项目或需要持久化重要决策/证据时创建交接物。L1 日常任务不强制生成 PROGRESS/TODO/MEMORY/context。交接物放在目标项目，不放在宿主 home 目录：

```
<project>/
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
```

## 最小 JSON 字段

每个 JSON 交接物至少包含：

```json
{
  "schema_version": 1,
  "handoff_type": "WORKER_OUTPUT",
  "project": "<project>",
  "module": "<module-or-empty>",
  "timestamp": "RFC3339",
  "status": "PASS|FAIL|PENDING_HARDWARE",
  "inputs": [],
  "outputs": [],
  "evidence": [],
  "open_issues": [],
  "next_action": "<explicit action>"
}
```

阶段可以增加字段，但不得删除这些公共字段。路径使用项目相对路径；外部工具路径可另行注明，
不要把宿主用户名或机器绝对路径写成接口契约。

## 写入规则

1. 仅在确有交接需求时，先验证输入产物存在且可解析。
2. 写入本阶段产物后重新读取，验证 JSON/Markdown 非空。
3. 同步更新 `PROGRESS.md`；重要决策写 `MEMORY.md`，未完成项写 `TODO.md`。
4. 状态为 PASS 时必须附实际命令、退出码或硬件证据；推测不能作为 evidence。
5. 无硬件时使用 `PENDING_HARDWARE`，不能伪装成 PASS。
6. 下一宿主从项目文件恢复，不依赖聊天历史或 Claude/Codex/Pi 私有缓存。

`workflow.ps1` 管理 `context/module_status.json`；不要手工创造同义字段或平行状态文件。
