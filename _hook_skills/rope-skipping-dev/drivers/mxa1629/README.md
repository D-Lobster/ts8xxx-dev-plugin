# MXA1629 — 段码 LCD 驱动（SCK / SDIO）

- 适用：`JX122129`、`多人跳绳资料/LCD/JX122122` 的 LCD 面板（新方案，替代 MXC51PXX）。
- 通信：SCK + SDIO 同步串行，**没有器件地址、没有 ACK**；起始为 SDIO 10 个脉冲的时序复位。
- 源工程：`JX122129/seg_rope_skipping/APP/source/mxa1629_driver.c`、`JX122122/APP/source/mxa1629_driver.c`。
- 抽取内容：时序、上电初始化序列、寄存器读写、清屏、写物理显示 RAM。删除了产品显示内容、闪烁、电池/模式逻辑。
- 与旧 MXC51PXX 的差异与移植要点，见源工程 `多人跳绳资料/LCD/JX122122/MXA1629_vs_旧LCD_差异与移植要点.md`。

## 板级配置

| 宏 | 源工程默认 | 说明 |
|---|---|---|
| `MXA1629_SCK_PIN` | GPIO19 | 时钟（源工程 129 电路 WR 网络） |
| `MXA1629_SDIO_PIN` | GPIO21 | 数据（源工程 129 电路 DAT 网络） |
| `MXA1629_CFG_BIAS` | 1/3 | 按 LCD 玻璃规格 |
| `MXA1629_CFG_DUTY` | 5COM | 5COM 面板；若 4COM 屏需改为 `DUTY_4COM` |
| `MXA1629_CFG_LCD_CNT` | 11 | 帧频分频，5COM 推荐值；4COM 时按手册改 |
| `MXA1629_CFG_FCTS` | 0 | 驱动电流 |
| `MXA1629_CFG_LCDVOL` | 0 | 灰度/电压等级 |

- **上电必须写 `LCDCON5=0xFF`、`LCDCON6=0xFF`、`LCDCON4 bit3=1`**，否则可能不显示或显示异常。
- MXA1629 的 `LCDPWR` 位序与旧 MXC51PXX 不同（新：bit7=VLCD_SW、bit6=CPREN、bit5=CPCKS）；VCPS 电压码表也不同。移植旧参数前先看手册。
- LCD 供电（源工程 VCC_1668）由显示电源 GPIO 控制，**不在本驱动内**：开机先给显示供电、等待稳定后 `MXA1629_Init()`；关机先清屏/关显示，再断显示电源。上电复位最长约 60ms，必要时等待后再初始化。

## 面板映射（重要）

驱动层只接受“物理显示 RAM”：41 个字节，每字节 bit0~bit7 对应 COM0~COM7。实际玻璃的 SEG/COM 接线决定逻辑数字/图标如何落到物理字节和位：

- 源工程 `MXA1629` 用 14 个逻辑段（5COM/1-3 BIAS）放在物理地址 `0x68..0x59`，并将 COM 位序反转（`mxa1629_reverse_com_bits`）：`0x01→0x10, 0x02→0x08, 0x04→0x04, 0x08→0x02, 0x10→0x01`。
- 逻辑数字到段的映射在源文件 `digit_seg_map[]`（8 位数字 × 7 段），图标在 `lcd_seg_map[]`（电池/模式/冒号等）。
- 换一块玻璃时，必须按规格书重做这两部分：SEG 地址表、COM 位序（有些面板无需反转）、数字/图标映射。可先写全 `0xFF`/逐段扫描确认物理到玻璃的对应关系。
- 建议产品层：逻辑缓冲（数字 + 图标）→ 面板映射 → `MXA1629_WriteDisplayRam(phys, 41)`；逻辑映射代码可照源工程 `mxa1629_build_logical()` 移植并单独验证。

## 好用的排查顺序

1. 不显示：先确认显示电源、SCK/SDIO 波形、CON5/CON6 是否 0xFF、CON4 bit3、CON1 的 LCDEN/DUTY/BIAS。
2. 显示淡或错位：核对 VCPS/LCDVOL/FCTS、DUTY、COM 位序与物理地址映射。
3. 只显示部分段：先逐段扫描确认 SEG/COM 物理映射，再改数字/图标表。
4. 极性与上电：SDIO 写时输出，读操作未在源工程验证过；不要在移植时假设可回读寄存器。
