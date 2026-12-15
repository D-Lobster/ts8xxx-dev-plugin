#ifndef TM1668_H
#define TM1668_H

#include <stdint.h>
#include "ts800x_ll_gpio.h"

#ifdef __cplusplus
extern "C" {
#endif

/*
 * TM1668 LED 驱动（3 线：CLK/DIO/STB）。
 * 源工程：JX122118/JX122128 的 APP/modules/tm1668_driver.c（以及多人/移动跳绳项目）。
 *
 * 板级配置：按当前原理图改写（源工程 CLK=GPIO7、DIO=GPIO6、STB=GPIO3）。
 */
#ifndef TM1668_CLK_PIN
#define TM1668_CLK_PIN TS_GPIO_PIN7
#endif
#ifndef TM1668_DIO_PIN
#define TM1668_DIO_PIN TS_GPIO_PIN6
#endif
#ifndef TM1668_STB_PIN
#define TM1668_STB_PIN TS_GPIO_PIN3
#endif

/* 显示模式命令 */
#define TM1668_GRID4_SEG13 0x00u
#define TM1668_GRID5_SEG12 0x01u
#define TM1668_GRID6_SEG11 0x02u
#define TM1668_GRID7_SEG10 0x03u

/* 数据命令 */
#define TM1668_DATA_WRITE_INC 0x40u

/* 显示控制命令：0x80 关显示；0x88..0x8F 为不同占空/亮度 */
#define TM1668_DSP_OFF    0x80u
#define TM1668_DSP_01_16  0x88u
#define TM1668_DSP_12_16  0x8Du
#define TM1668_DSP_14_16  0x8Fu

/*
 * 源工程验证时序：
 * - Init 用 GRID7_SEG10 清 14 字节并以“显示关”结束；
 * - SetDisplayData 用 GRID5_SEG12 写 len 字节（通常 5）并发送 0x8D 点亮。
 * 若你的面板/接入方式不同，在这里统一修改这两个模式并重新验证。
 */
#ifndef TM1668_INIT_GRID_MODE
#define TM1668_INIT_GRID_MODE TM1668_GRID7_SEG10
#endif
#ifndef TM1668_WRITE_GRID_MODE
#define TM1668_WRITE_GRID_MODE TM1668_GRID5_SEG12
#endif
#ifndef TM1668_INIT_DISPLAY_CONTROL
#define TM1668_INIT_DISPLAY_CONTROL TM1668_DSP_OFF
#endif
#ifndef TM1668_WRITE_DISPLAY_CONTROL
#define TM1668_WRITE_DISPLAY_CONTROL TM1668_DSP_12_16
#endif

void TM1668_Init(void);
void TM1668_DeInit(void);

/*
 * 从地址 0xC0 起连续写入 len 字节显存（每地址一个网格数据，具体位定义取决于
 * 面板的 SEG 映射）。源工程使用 5 字节：4 位数字 + 1 字节状态/图标。
 * 调用后会点亮显示（发送 TM1668_WRITE_DISPLAY_CONTROL）。
 */
void TM1668_SetDisplayData(const uint8_t *data, uint8_t len);

void TM1668_DisplayOn(void);
void TM1668_DisplayOff(void);

#ifdef __cplusplus
}
#endif

#endif /* TM1668_H */
