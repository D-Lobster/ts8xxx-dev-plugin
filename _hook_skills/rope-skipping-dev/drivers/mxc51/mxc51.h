#ifndef MXC51_H
#define MXC51_H

#include <stdint.h>
#include "ts800x_ll_gpio.h"

#ifdef __cplusplus
extern "C" {
#endif

/*
 * MXC51PXX LCD 显示驱动模块（I2C 从机，7 位地址 0x38；8 位写地址 0x70）。
 * 源工程：多人跳绳资料/LCD/JX122122/APP/source/mxc51Lcd_driver.c。
 * 板级配置：源工程 SDA=GPIO6、SCL=GPIO7；按当前原理图修改。
 */
#ifndef MXC51_SDA_PIN
#define MXC51_SDA_PIN TS_GPIO_PIN6
#endif
#ifndef MXC51_SCL_PIN
#define MXC51_SCL_PIN TS_GPIO_PIN7
#endif
#ifndef MXC51_I2C_WRITE_ADDR
#define MXC51_I2C_WRITE_ADDR 0x70u
#endif

/* 命令：0x01 写配置区，0x02 写显示区（源工程） */
#define MXC51_CMD_CONFIG  0x01u
#define MXC51_CMD_DISPLAY 0x02u

/* MXC51 配置寄存器（源工程头文件） */
typedef enum {
    REG_LCDPWR = 0x00,
    REG_LPCON,
    REG_LEDCON,
    REG_LCDCON1,
} mxc51_reg_t;

/* LCDPWR / LPCON / LCDCON1 位 */
#define MXC51_LCD_EN          0x80u
#define MXC51_LCDCK_SEL_DIV8  (0x00u << 4)
#define MXC51_LCDCK_SEL_DIV16 (0x01u << 4)
#define MXC51_LCDCK_SEL_DIV32 (0x02u << 4)
#define MXC51_LCDCK_SEL_DIV64 (0x03u << 4)
#define MXC51_LCDCK_SEL_DIV128 (0x04u << 4)
#define MXC51_LCDCK_SEL_DIV256 (0x05u << 4)
#define MXC51_LCDCK_SEL_DIV512 (0x06u << 4)
#define MXC51_LCDCK_DUTY_4 (0x00u << 1)
#define MXC51_LCDCK_DUTY_5 (0x02u << 1)
#define MXC51_LCDCK_DUTY_6 (0x04u << 1)
#define MXC51_LCDCK_DUTY_8 (0x06u << 1)
#define MXC51_LCD_COM0_3_EN (0x01u << 3)
#define MXC51_VLCD_EN   (0x01u << 7)
#define MXC51_LCD_CPREN (0x01u << 5)
#define MXC51_LCD_BGEN  (0x01u << 5)

/* 源工程使用的 VLCD 档位：2.90V（CP_VLCD_2_90V） */
#define MXC51_CP_VLCD_2_90V 0x09u

/*
 * 初始化状态码：
 * 0x00 成功；0x11..0x14 表示 LPCON 写入阶段失败；
 * 0x21..0x24 表示 LCDPWR 写入阶段失败；
 * 0x31..0x34 表示 LCDCON1 写入阶段失败。
 * 每组低 4 位沿用 Mxc51_lcd_WriteByte() 的失败位置码。
 */
#define MXC51_INIT_OK                 0x00u
#define MXC51_INIT_ERR_LPCON_BASE     0x10u
#define MXC51_INIT_ERR_LCDPWR_BASE    0x20u
#define MXC51_INIT_ERR_LCDCON1_BASE   0x30u

/* 推荐使用 Checked 接口获取初始化结果；旧接口保留以兼容既有调用点。 */
uint8_t Mxc51_lcd_InitChecked(void);
void Mxc51_lcd_Init(void);
void Mxc51_lcd_GPIO_DeInit(void);

/* 配置区写：addr 为 7 位寄存器地址，data 为写入值。 */
uint8_t Mxc51_lcd_WriteByte(uint8_t cmd, uint8_t addr, uint8_t data);

/*
 * 写显示缓冲（源工程布局）：lcd_buff[0..13]，驱动实际发送
 * 首地址 0x27，先 5 字节 lcd_buff[0..4]，再插 2 个 0，再 9 字节 lcd_buff[5..13]。
 * 这段布局与面板物理 SEG 映射绑定，换玻璃时按规格书重做。
 * 返回 0 成功；非 0 为通信失败位置。
 */
uint8_t Mxc51_lcd_Display(const uint8_t *lcd_buff);
/* 返回 0 表示清屏成功；非 0 沿用 Mxc51_lcd_Display() 的通信错误码。 */
uint8_t Mxc51_lcd_ClearChecked(void);
/* 兼容旧调用点；如需判断清屏是否成功，请使用 ClearChecked。 */
void Mxc51_lcd_Clear(void);

#ifdef __cplusplus
}
#endif

#endif /* MXC51_H */
