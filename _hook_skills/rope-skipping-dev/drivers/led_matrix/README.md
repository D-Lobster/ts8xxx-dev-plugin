# LED 矩阵直驱 — 7 线 charlieplex（无驱动芯片）

- 适用：`JX122123`、`JX122125`、`JX122127`、`CMLY102` 等的 4 位数码管 + 状态 LED 直驱方案；同一类型但**每个板子的扫描映射不同**。
- 源工程：`JX122123/seg_rope_skipping/APP/modules/led_driver.c`（本驱动采用它的映射）。
- 抽取内容：扫描时序、显存缓冲、初始化/反初始化、使能控制。删除了产品模式/电池/闪烁/开机自检逻辑。
- 对源工程的改进：加入 s_enabled 保护，Refresh() 在失能后不再写引脚；增加序列锁式缓存快照，避免主循环更新显示缓冲时刷新端读取到半帧数据。

## 这是最难跨板复用的显示类型

引脚只是 7 个，但 `Refresh()` 里的 switch 实际上是整张面板的 charlieplex 连接表：

- 每一拍选一个 COM（拉高），同时把需要点亮的段（拉低），其余高阻；
- 哪个 buffer 的哪一段对应哪两个引脚，取决于 PCB 和数码管/led 的公共端连接；
- `JX122123`、`JX122125`、`JX122127`、`CMLY102` 的 `Refresh()` 两两都不同（长度和映射都不一样）。

**换板/换屏时**：

1. 从原理图确认 7 个网络和每位/每个图标的段连接；
2. 用本文件的 `LED_Matrix_Refresh()` 作为扫描框架，按连接表重写 switch；
3. 先逐个 buffer 位点亮，对照实物确认每段/每个图标位置；
4. 保留“关闭时先禁止扫描、再拉低引脚”的顺序。

如果想完全避免手写扫描表，可以改造成表驱动（每拍 COM → 段列表），但需要重新验证；当前版本以能直接复用 JX122123 和保持原时序为目标。

## API

```c
uint8_t buffer[LED_MATRIX_BUF_SIZE] = {0};
/* 0..3 为 4 位数字，每个字节用 segment A..G（可选 bit7=DP，具体是否接出看面板） */
/* 索引 4 为状态位：CT/CO/FR/BLE/BAT/TET/DOT，按实际 LED 存在与否使用 */
display_split_digits4(value, digits);
for (i = 0; i < 4; i++) buffer[i] = display_seg7_digit(digits[i]);
buffer[LED_MATRIX_STATUS] |= LED_MATRIX_STATUS_FR;
LED_Matrix_SetBuffer(buffer);

/* 2ms 定时调用（中断或主循环定时任务，取决于你的时基） */
LED_Matrix_Refresh();

/* 关机/休眠前 */
LED_Matrix_Enable(0);   /* 或 LED_Matrix_DeInit()，先禁止扫描 */
```

- 初始化后先保持 buffer 全 0，再做上电全亮/自检；源工程有 500ms 延迟初始化 + 1s 全亮自检，属于产品层。
- 扫描放在 2ms 中断里（源工程如此）时，缓存通过序列锁快照与主循环更新隔离；GPIO 仍必须由唯一刷新源控制。若刷新由 RTOS 任务执行，停机前先停止该周期任务，再调用 DeInit。
- 关断/深睡前：应用可先写显示 OFF 一帧并延时，再 `LED_Matrix_Enable(0)` / `LED_Matrix_DeInit()`；然后才断显示电源、关霍尔电源、进睡眠。不要在 `DeInit()` 之后还有中断写引脚。
- 缓存并发约定：LED_Matrix_SetBuffer() 只能有一个写者，LED_Matrix_Refresh() 只能有一个周期调用源。序列号为奇数表示写入中，刷新端遇到奇数或前后序列号不一致时跳过本扫描槽位，保持 COM 索引不变，下一个节拍重试。
- 源工程同款驱动没有使能保护，已出现“关机后个别段亮”的复盘（见源工程 `context/led_sleep_glow_rca.md`），本驱动已包含对应修复模式。

## 调试顺序

1. 先确认 7 个引脚配置为推挽输出和高阻切换是否正常；
2. 逐 COM 单步扫描，用示波器/万用表确认哪个脚是高、哪些段被拉低；
3. 对照实物确认数字位和状态图标映射；
4. 再接业务数据。
