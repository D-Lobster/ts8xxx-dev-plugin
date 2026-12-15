#ifndef MXA1629_H
#define MXA1629_H

#include <stdint.h>
#include "ts800x_ll_gpio.h"

#ifdef __cplusplus
extern "C" {
#endif

/*
 * MXA1629 段码 LCD 驱动（SCK/SDIO 同步串行，无地址/ACK）。
 * 源工程：JX122129/seg_rope_skipping/APP/source/mxa1629_driver.c 与
 * 多人跳绳资料/LCD/JX122122/APP/source/mxa1629_driver.c。
 * 板级配置按当前原理图修改（源工程 SCK=GPIO19、SDIO=GPIO21；LCD 供电由
 * working_process 的显示电源 GPIO 控制，驱动本身不包含电源开关）。
 */
#ifndef MXA1629_SCK_PIN
#define MXA1629_SCK_PIN TS_GPIO_PIN19
#endif
#ifndef MXA1629_SDIO_PIN
#define MXA1629_SDIO_PIN TS_GPIO_PIN21
#endif

/* LCD 配置：源工程为 JX122122 面板验证值（5COM / 1-3 BIAS / 14 段） */
#ifndef MXA1629_CFG_BIAS
#define MXA1629_CFG_BIAS MXA1629_BIAS_1_3
#endif
#ifndef MXA1629_CFG_DUTY
#define MXA1629_CFG_DUTY MXA1629_DUTY_5COM
#endif
#ifndef MXA1629_CFG_LCD_CNT
#define MXA1629_CFG_LCD_CNT 11u
#endif
#ifndef MXA1629_CFG_FCTS
#define MXA1629_CFG_FCTS 0u
#endif
#ifndef MXA1629_CFG_LCDVOL
#define MXA1629_CFG_LCDVOL 0u
#endif

/* 寄存器地址 */
#define MXA1629_REG_LCDCON1   0x3Eu
#define MXA1629_REG_LCDPWR    0x3Fu
#define MXA1629_REG_LCDDATA0  0x40u
#define MXA1629_REG_LCDDATA40 0x68u
#define MXA1629_REG_LCDCON2   0x69u
#define MXA1629_REG_LCDCON3   0x6Au
#define MXA1629_REG_LCDCON4   0x6Bu
#define MXA1629_REG_LCDCON5   0x6Cu
#define MXA1629_REG_LCDCON6   0x6Du

/* LCDCON1 */
#define MXA1629_LCDEN       (0x01u << 7)
#define MXA1629_BIAS_1_2    (0x00u << 4)
#define MXA1629_BIAS_1_3    (0x01u << 4)
#define MXA1629_BIAS_1_4    (0x02u << 4)
#define MXA1629_DUTY_4COM   (0x00u << 1)
#define MXA1629_DUTY_5COM   (0x01u << 1)
#define MXA1629_DUTY_6COM   (0x02u << 1)
#define MXA1629_DUTY_8COM   (0x03u << 1)
#define MXA1629_LCDBL_ON    (0x00u << 0)

/* LCDPWR（注意与旧 MXC51PXX 位序不同） */
#define MXA1629_VLCD_SW_VDD  (0x00u << 7)
#define MXA1629_VLCD_SW_VLCD (0x01u << 7)
#define MXA1629_CPREN_ON     (0x01u << 6)
#define MXA1629_VCPS(code)   ((code) & 0x1Fu)

/* LCDCON2~4 */
#define MXA1629_LCDVOL(val)  (((val) & 0x1Fu) << 3)
#define MXA1629_LCD_CNT(val) (((val) & 0x1Fu) << 3)
#define MXA1629_FCTS(val)    (((val) & 0x0Fu) << 4)
#define MXA1629_FCTS_REQUIRED (0x01u << 3)
#define MXA1629_LCDCON5_INIT 0xFFu /* 上电必须写 0xFF */
#define MXA1629_LCDCON6_INIT 0xFFu /* 上电必须写 0xFF */

#define MXA1629_PHYS_SEG_NUM 41u

void MXA1629_Init(void);
void MXA1629_DeInit(void);
void MXA1629_Clear(void);

/* 通用寄存器访问：reg 为 7 位寄存器地址，data 可连续写（地址自增）。 */
void MXA1629_WriteReg(uint8_t reg, uint8_t data);
void MXA1629_WriteRegs(uint8_t reg, const uint8_t *data, uint8_t len);

/*
 * 写物理显示 RAM：从 LCDDATA0(0x40) 起写 len 个 SEG 寄存器（每个字节的 bit0~
 * bit7 对应 COM0~COM7）。物理 SEG 顺序/COM 位序按当前 LCD 玻璃接线决定；
 * 逻辑面板映射见 README，不要把 JX122122 的映射直接用于别的玻璃。
 */
void MXA1629_WriteDisplayRam(const uint8_t *phys_data, uint8_t len);

#ifdef __cplusplus
}
#endif

#endif /* MXA1629_H */
