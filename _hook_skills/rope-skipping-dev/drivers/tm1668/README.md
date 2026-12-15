# TM1668 — LED 数码管/图标驱动（3 线）

> 验证状态：用户已确认现有 TM1668 驱动在原目标工程中完成过实机验证。本次审核保留现有 tm1668.c/.h，不按通用协议推断修改其实现。此验证结论仅对应原验证工程的芯片、面板、接线和配置；移植到其他板卡/玻璃时仍需重新核对。

- 适用：多位七段数码管 + 状态图标，`JX122118`、`JX122128`、多人/移动跳绳项目使用。
- 通信：CLK / DIO / STB 三线，STB 为片选。
- 源工程：`JX122118/seg_rope_skipping/APP/modules/tm1668_driver.c`；较新版本见 `JX122128/seg_rope_skipping/APP/modules/tm1668_driver.c`。
- 抽取内容：时序、初始化、写显存、开关显示。删除了产品显示内容、闪烁、提示、电池和 RGB 逻辑。

## 板级配置

| 宏 | 源工程默认 | 说明 |
|---|---|---|
| `TM1668_CLK_PIN` | GPIO7 | 时钟 |
| `TM1668_DIO_PIN` | GPIO6 | 数据 |
| `TM1668_STB_PIN` | GPIO3 | 片选 |
| `TM1668_INIT_GRID_MODE` | `TM1668_GRID7_SEG10` | 源工程 Init 使用 |
| `TM1668_WRITE_GRID_MODE` | `TM1668_GRID5_SEG12` | 源工程 SetDisplayData 使用 |
| `TM1668_INIT_DISPLAY_CONTROL` | `0x80`（关显示） | 源工程 Init 使用 |
| `TM1668_WRITE_DISPLAY_CONTROL` | `0x8D`（显示开+亮度） | SetDisplayData 末尾发送 |

> **必须注意的原始细节**：源工程 Init 使用 `GRID7_SEG10` 并按 0x80 关显示；`SetDisplayData()` 又切换为 `GRID5_SEG12`，并在末尾发送 `0x8D` 点亮。`Init()` 之后必须调用一次 `SetDisplayData()`，显示才会点亮。抽出的代码保持了这个已验证时序。若你确认面板使用其它 grid 模式，请在头文件中统一 `TM1668_INIT_GRID_MODE` 和 `TM1668_WRITE_GRID_MODE`，然后按 datasheet 重新验证。

## 显存与内容

- `TM1668_SetDisplayData(data, len)` 从地址 `0xC0` 连续写入 `len` 字节；源工程传 `len=5`：前 4 字节为 4 位数字，第 5 字节为状态/图标与电池。具体每个 bit 对应哪个数码管段/图标，由 TM1668 模式和面板布局决定。
- 段的 7 段编码可使用 `drivers/common/display_utils.h` 的标准共阴表；源工程第 5 字节的图标位（如冒号、计数/计时指示）以实际面板接线为准。
- 只更新变化后的显示内容：保存上一帧，比较后调用 `SetDisplayData`；避免每个 10ms 周期都发总线。
- 源工程显示任务约每 100ms（或每 10ms 任务计数 10 次）检测一次变化，同时有 500ms 闪烁节拍、系统上电 500ms 后初始化、初始全亮自检约 1 秒；这些属于产品 UI，不在本驱动里。

## 电源与深睡

- 关机/深睡时：先写全 0 或调用 `TM1668_DisplayOff()`，再 `TM1668_DeInit()` 拉低引脚；如果显示供电受 GPIO 控制，关闭电源。
- `JX122128` 的记录提醒：深度睡眠（SLEEPMODE_NOTIMER）后，GPIO 配置可能不保留；唤醒后**必须重新初始化 TM1668**（源工程用 `tm1668_request_reinit()` 请求重初始化）。移植到有深睡的产品时不要假设驱动初始化状态还在。
- 马达/RGB 大电流可能把显示驱动拉复位（源工程出现后需整帧重发恢复）：如果产品有大电流模式，做“显示缓存失效 + 下一拍完整重发”，不要只依赖差分更新。

## 调试

- 示波器/逻辑分析仪看 CLK/DIO/STB 的起始、三个字节命令、8 位数据和停止；STB 低有效。
- 先发一次 `SetDisplayData` 看是否亮；不亮时优先检查 `TM1668_WRITE_GRID_MODE` 与 `TM1668_WRITE_DISPLAY_CONTROL`，而不是先怀疑数据。
- 注意 STB/CLK/DIO 与下载/调试脚或按键的复用，以当前原理图为准。
