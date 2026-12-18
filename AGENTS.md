# TS8XXX workflow instructions for DeepSeek Harness

This standalone DSH plugin is the authoritative workflow package for its installed session. Do not silently fall back to an older workflow checkout or edit installed global Skill copies as source files.

> First read `README.md` for installation, then follow the canonical files below.

## Canonical sources

1. `workflow.manifest.json`: skill inventory, hooks and execution-level metadata.
2. `WORKFLOW.md`: task routing, development loops, evidence and delivery process.
3. `RULES/CODING_STANDARD.md`: authoritative R01-R30 coding rules and applicability matrix.
4. `RULES/REVIEW_CHECKLIST.md`: final review checklist.
5. `cordis.patch.yml`: DSH preset and host composition.

## Entry and execution
- For rope-skipping product/firmware work, load rope-skipping-dev; for EasyEDA schematic drawing and review, load easyeda-schematic-design.

- Start with `ts800x-workflow`; load the relevant Skill's complete `SKILL.md` and verify its real script paths and parameters before using tools.
- For requirements or architecture work, use `ts800x-requirements-analyst` and `ts800x-architect`; for implementation use the relevant module Skill.
- Build with `_hook_skills/ts800x-build/build.ps1`. Require 0 errors, 0 warnings and fresh, non-empty output artifacts.
- SEGGER J-Link/SWD and RTT use `ts800x-flash`; TS-LINK Pro USB HID uses `ts-link-pro-programmer`; UART uses `ts800x-uart-download`; BLE OTA uses `ts800x-ble-ota`. Do not conflate these transports or invent tool arguments, addresses, device identities or flash layouts.
- The initial TS-LINK Pro skill is read-only (`list` / `probe`); do not infer target model from raw chip ID 0x54 or claim Flash programming support until the remaining protocol is verified.
- UART supports RTS hardware-reset automatic flashing and manual RESET entry to ROM Bootloader. The removed A0/A1 + Magic Key software-reset/BREAK parser path must not be reintroduced.
- Flash authorization: when the user explicitly asks to debug and that workflow requires downloading firmware again, or explicitly asks to flash, full-chip erase is included in that authorization; do not ask for erase approval again. This applies to J-Link, UART RTS and manual RESET. Read-only probes and --sync-only must not erase; BLE OTA keeps its independent strategy. Verify the chip, image, address range and target before writing.
- PPK2 is optional. Use its power-control functions only when the PPK2 wiring and DUT power source are confirmed and the user authorizes the action.
- A successful build or flash verify is not proof of hardware behavior. Never claim hardware success without corresponding device evidence.

## Chip and SDK applicability

Identify the actual chip, exact SDK version, toolchain and board configuration before applying version-specific rules. Do not treat one SDK generation's behavior as universal.

- R20: the GPIO2 PWM prohibition applies only to TS8100; do not apply it to TS8001.
- R22: the unified multi-rate timebase requirement applies to SDK 1.x. SDK 2.0 follows its actual architecture.
- R27: BBTIME liveness detection is mandatory only for BLE-enabled SDK 1.x applications. Do not transplant the old mechanism into SDK 2.0 without evidence.
- R28: record actual RAM use and verify linker/map placement, retained regions and sleep configuration. Do not assume a universal 16K/24K boundary or enable a retention macro without checking the target.
- R29: SDK 1.x requires -O1 without per-file optimization overrides. SDK 2.0 has no universal fixed optimization level. Shared-variable visibility and concurrency safety apply to all versions; after optimization changes, Rebuild and inspect actual compiler flags.

Before formal module acceptance, customer delivery or production release, run the R30 audit script against the target project. Require WDT_POLICY.json, all build profiles and current normal-run plus controlled watchdog-reset evidence. Missing evidence is BLOCKED; a disabled build profile is FAIL.

R30 is mandatory for every application build (debug, test, customer validation and production): enable hardware WDT, feed only after scheduler/task health checks, never feed unconditionally from an ISR, coordinate sleep/Flash/OTA with bounded progress, and verify watchdog reset by controlled fault injection. No test or production configuration may disable or bypass WDT.

Apply R12-R16 as written: ISR logging may be added when needed for debugging after timing review; ISR work and hardware waits must be bounded; ISR code must not perform Flash erase/write or unbounded blocking; application memory must have explicit bounds and ownership. Device LOG strings use printable ASCII.

## L1 / L2 / L3

- L1 — daily development: make the smallest justified change, run targeted risk checks and build 0/0; flash/OTA only when authorized and stop at the user's requested endpoint.
- L2 — module completion: add APP/static/code-quality checks, a second 0/0 Rebuild, dependency analysis and functional regression evidence.
- L3 — formal delivery: perform the full applicable R01-R30 review, fresh Rebuild, dependency/regression evidence and independent `ts800x-final-reviewer` review.

High-risk protocol, ISR, Flash, sleep-state, shared-state or public-interface changes require targeted checks regardless of level. Do not run automatic multi-round test/fix/flash loops unless the user explicitly authorizes that workflow. Do not repeat confirmed decisions or claim a check passed if it was not run.

## Repository and customer-data safety

- Keep the target SDK read-only; inspect its actual headers, examples and integrated modules before implementing drivers.
- Keep customer firmware, source code, logs, credentials and project-specific files out of this public plugin repository.
- Persist project state and handoffs in the target project, not in this plugin package or chat memory.
- Use a feature branch by default. Commit, push and publish only within the user's explicit authorization and report the exact evidence and resulting revision.


## Notify 长包断连故障的 FAQ 路由

遇到 Notify 长包/连续发送返回 `-12`，Central 突然断电或无线失联，supervision timeout 后未进入 `GAPEVT_DISCONNECTED`、ADV 不恢复且 UART 仍运行时，必须检索 `ts800x-faq` 的 FAQ 2.14。先核对目标 SDK 的 errno、共享 BLE buffer pool、ACL TX 与 HCI Disconnect Complete 事件分发；证据匹配后，优先建议在现有 `userSimpleProfile_Notify()`（或等价公共 Notify 入口）内完成连接/MTU/pool/ACL/非阻塞退避保护，不要求新增自定义 `.h` 或辅助函数。上层必须保留 `-EAGAIN` 对应的 pending 数据，禁止忙等或丢弃。V1.6.4 案例参数不得跨 SDK 直接套用，按 FAQ 2.14 重新核实。
