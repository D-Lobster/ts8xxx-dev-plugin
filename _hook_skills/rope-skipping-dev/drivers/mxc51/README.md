# MXC51PXX — 段码 LCD 驱动模块（I2C）

- 适用：`多人跳绳资料/LCD/JX122122` 的旧 LCD 方案；新方案是 MXA1629（见 `drivers/mxa1629/`）。
- 通信：I2C，7 位地址 0x38（8 位写地址 0x70），有 ACK；源驱动用软件 GPIO 模拟。
- 源工程：`多人跳绳资料/LCD/JX122122/APP/source/mxc51Lcd_driver.c` / `mxc51Lcd_driver.h`。
- 抽取内容：I2C 时序、Init 配置、配置写、显示写、Clear。删除了产品 UI/模式/电池/闪烁。

## 配置

| 宏 | 源工程默认 | 说明 |
|---|---|---|
| `MXC51_SDA_PIN` | GPIO6 | I2C 数据 |
| `MXC51_SCL_PIN` | GPIO7 | I2C 时钟 |
| `MXC51_I2C_WRITE_ADDR` | 0x70 | 8 位写地址（7 位 0x38） |

- 源工程头文件残留在 0x38 的宏，而代码发送 0x70；按源代码使用 0x70。
- `Mxc51_lcd_InitChecked()` 依次写 LPCON（基准）、LCDPWR（VLCD/升压）、LCDCON1（LCDEN/分频/COM0-3/5COM），每一步都检查 ACK。源工程头文件保留 `REG_LEDCON` 枚举，但当前抽取版初始化未写该寄存器；本次不擅自添加。旧接口 `Mxc51_lcd_Init()` 仅作兼容包装。
- 源工程配置值：VLCD 2.90V（CP_VLCD_2_90V = 0x09）、LCDCK_SEL_DIV128、DUTY_5、COM0_3_EN。不同玻璃按规格书调整。

## 显示缓冲与面板映射

`Mxc51_lcd_Display()` 沿用源工程布局（必须匹配玻璃）：

1. 发命令 0x02、地址 0x27（源工程，即 SEG23 起）；
2. 发 `lcd_buff[0..4]` 5 字节；
3. 插入 2 个 0x00（跳过未用 SEG）；
4. 发 `lcd_buff[5..13]` 9 字节。

- 源工程产品层把逻辑段通过 `lcd_seg_map[]`（图标）和 `digit_seg_map[]`（8 位数字的 7 段）合并到 14 字节缓冲；这两张表在 `mxc51Lcd_driver.c` 内。它们与这块玻璃绑定；换玻璃必须重做。
- 本驱动只做“数据首地址固定 0x27 + 源布局”，若你的面板布局不同，需要按规格书改这一层的起始地址/插入空字节数，甚至新增配置宏。
- 源工程显示任务约每 100ms 检测变化，变化才发一次；该策略可保持。
- 源工程的 `Mxc51_lcd_Clear()` 是空实现；抽取版用全 0 的 14 字节缓冲真正清屏。
- 出错处理：本驱动在 NACK 时会发送 Stop 再返回错误码（源工程部分路径直接 return、未 Stop；这是为总线恢复做的改动）。调用方检查返回值并记录/重试。
- 初始化诊断：新增 Mxc51_lcd_InitChecked()，依次检查 LPCON、LCDPWR、LCDCON1 三步配置；返回 0x00 表示成功，0x1x/0x2x/0x3x 分别表示对应配置阶段失败，低 4 位沿用 Mxc51_lcd_WriteByte() 的 ACK 失败位置码。旧 Mxc51_lcd_Init() 保留为兼容包装，但会丢弃错误状态；新代码应使用 Checked 接口。
- 清屏诊断：新增 Mxc51_lcd_ClearChecked()，直接返回显示 RAM 写入结果；旧 Mxc51_lcd_Clear() 保留兼容，但不向调用方返回错误。

推荐新工程使用可检查接口：

```c
uint8_t init_status = Mxc51_lcd_InitChecked();
if (init_status != MXC51_INIT_OK) {
    /* 记录 init_status；高 4 位标识失败阶段，低 4 位标识该阶段的 ACK 失败位置 */
}

uint8_t clear_status = Mxc51_lcd_ClearChecked();
if (clear_status != 0u) {
    /* 记录清屏通信错误，按产品策略重试或关闭显示 */
}
```

旧的 Init/Clear 接口继续保留，适合暂时不需要错误诊断的既有工程；新项目优先调用 Checked 版本。

## 电源与调试

- LCD 供电如由 GPIO 门控：上电后等待稳定再 Init；关机/深睡前先清屏或关闭显示，再关电源；唤醒后重新 Init。
- 源工程 I2C 高电平通过输入上拉释放，低电平主动拉低；若你的板有外部上拉，也可改成标准开漏。
- 调试：先写全 0xFF 或逐段扫描，确认物理 SEG/COM 与逻辑表；再检查 Init 寄存器值和升压电压。I2C 地址/ACK 用逻辑分析仪确认。
