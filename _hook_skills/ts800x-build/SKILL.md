---
name: ts800x-build
description: 用于 TS800X Keil MDK UV4/.uvprojx 工程的编译、链接及 HEX/BIN 新鲜度验证。仅在目标工程确实使用 Keil 时调用本脚本；其他 SDK/工具链必须按实际构建入口验证，不伪称 UV4 支持。
---

# TS800X MDK Build

```powershell
powershell -NoProfile -File "<skill-dir>\build.ps1" `
  -Uvprojx <project.uvprojx> [-Rebuild] [-Uv4Path <UV4.exe>]
```

脚本依次从 `-Uv4Path`、`KEIL_UV4`、常见安装目录和注册表定位 UV4。输出目录和
`OutputName` 从 `.uvprojx` 读取，不假定固定 `obj/ble_project`。

## 成功条件

UV4 进程退出码为 0、且日志存在明确的 Keil `0 Error(s), 0 Warning(s)` 汇总，是两种构建模式的共同前提。产物校验按模式区分：

- **增量构建（`-b`，默认）**：优先日常增量构建；若 Keil 成功但 HEX/BIN 未刷新、缺失或为空，自动一次 Rebuild 证明新鲜度，不将旧产物当本次构建证据。已由 workflow 状态机核实输入及产物指纹一致时，可直接复用有效证据而不启动 Build。单独烧录已核实固件无需重新编译。
- **Rebuild（`-r`，即 `-Rebuild`/`-Clean`）**：HEX/BIN 必须非空且修改时间属于本次构建，否则判定失败。

只有项目明确不生成 BIN 时才可使用 `-AllowMissingBin` 并记录理由。缺少汇总、空产物、警告和编译错误都返回非 0。
`-Clean` 使用 rebuild 语义，以确保清理后立刻产生可验证产物。

## 构建策略

L1/L2/L3 日常增量 Build；优化、链接、SDK 或关键工程配置变化，以及正式模块完成和正式交付，执行 Rebuild。单独烧录已经核实的当前固件无需再次构建。有效证据须关联当前输入和产物；不将旧产物或未确认外部依赖当成新证据。

## 编译后 RAM 检查（R28）

每次构建记录实际 RAM 占用，并查 map/linker 的地址分布、保留区及目标 SDK 深睡配置。仅已核实使用旧 TS8001 16K/24K 机制的工程按实际地址边界启用 TS_RAM_SAVE_24K；其他环境不得套用。未核实的保留机制不得判通过。

## 编译配置校验（R29）

先核实芯片、SDK 及工具链。SDK 1.x 强制 -O1，Keil Target <Optim>1</Optim>，无按文件覆盖；SDK 2.0 暂不限等级，必要时参考官方范例。所有环境核查共享变量 volatile、原子性与同步；改变优化设置后全量 Rebuild，核对实际编译参数（如 .dep）。详见权威规范。

## 静态检查

```powershell
powershell -NoProfile -File "<skill-dir>\auto_check.ps1" `
  -Check banned_functions -SourceDir <APP-source>
powershell -NoProfile -File "<skill-dir>\auto_check.ps1" `
  -Check isr_logging -SourceDir <APP-source>
```

其他检查包括 `compile_output`、`flash_layout` 和 `stack_size`。静态正则检查只是补充，不能替代
编译或人工审查。

初次 build 通过后，已授权且目标明确时可直接测试烧录，不强制 Gate；Verify/OTA 完整性校验完成后默认停止并等待用户测试，明确要求闭环调试才继续自动迭代。模块正式完成、
准备提交/交付或用户明确要求时，再执行 code-quality、回归 Rebuild、依赖分析和终审。
构建成功本身不代表功能或硬件验证成功。
