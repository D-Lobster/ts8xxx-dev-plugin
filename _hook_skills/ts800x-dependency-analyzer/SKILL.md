---
name: ts800x-dependency-analyzer
description: Analyze TS800X change impact when risk, formal module completion or delivery requires it. Use for call/include graph, shared state, public API impact and regression scope; read-only, never modify source, and do not force a full report for every L1 edit.
---

# TS800X Dependency Analyzer

```powershell
# 包含 tracked diff 和未跟踪文件
powershell -NoProfile -File "<skill-dir>\analyze_dependencies.ps1" `
  -GitDiff -ProjectRoot <project> -JsonOutput `
  -OutputFile reports/dependency_report.json

# 限定文件
powershell -NoProfile -File "<skill-dir>\analyze_dependencies.ps1" `
  -Files "<relative-source-path>,<relative-header-path>" -ProjectRoot <project>
```

报告 schema 3 包含全部 changed files、非 C/H 配置改动、提取到的函数/`g_` 全局、直接调用者、
头文件 include dependent、`file:line` 推导证据、人工复核标记和总风险。SDK、`.uvprojx`、
linker/scatter 改动自动提高风险。

## 证据复用与触发

- L1 局部低风险修改不强制生成全工程依赖报告；按 `WORKFLOW.md` 的风险边界决定是否分析。
- 正式模块完成/正式交付按工作流要求生成或核验依赖报告。
- 仅当源码、工程配置、SDK、工具链或分析范围指纹一致，且报告可解析、报告 hash 一致时复用已有报告。
- 输入或分析范围变化、报告缺失/损坏、涉及公共接口/ISR/协议/Flash/低功耗等风险时，重新分析受影响范围。
- 复用报告不代表跳过人工复核；函数指针、宏分发、条件编译等局限仍按本文件“局限”处理。

## 局限

实现是保守的正则静态分析，不解析 C AST，也不可靠识别：

- 函数指针/回调和运行时 dispatch；
- 宏生成函数或 include；
- 条件编译、链接弱符号和汇编引用；
- 间接调用深度和数据语义。

因此报告不是“安全证明”。HIGH 风险、公共头文件、ISR、协议、Flash、低功耗和工程配置必须
结合 `git diff`、Code Map、符号搜索和人工调用链复核。报告 JSON 必须实际可解析，才能作为
模块完成和最终交付证据。
