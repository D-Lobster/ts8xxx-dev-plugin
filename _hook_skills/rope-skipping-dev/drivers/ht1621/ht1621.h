#ifndef HT1621_H
#define HT1621_H

#include <stdint.h>
#include "ts800x_ll_gpio.h"

#ifdef __cplusplus
extern "C" {
#endif

/*
 * HT1621 / TM1621D 兼容段码 LCD 驱动（3 线：CLK/DIO/CS）。
 * 源工程：JX122121/JX122121/APP/source/ht1621_driver.c。
 * 板级引脚按当前原理图修改（源工程 CLK=GPIO6、DIO=GPIO7、CS=GPIO5）。
 */
#ifndef HT1621_CLK_PIN
#define HT1621_CLK_PIN TS_GPIO_PIN6
#endif
#ifndef HT1621_DIO_PIN
#define HT1621_DIO_PIN TS_GPIO_PIN7
#endif
#ifndef HT1621_CS_PIN
#define HT1621_CS_PIN TS_GPIO_PIN5
#endif

/* 源工程的命令常量（HT1621 兼容集；不同 LCD 玻璃请看 datasheet 核对） */
#define HT1621_SYS_ENABLE     0x01u
#define HT1621_SYS_RC256K     0x18u
#define HT1621_LCD_OFF        0x02u
#define HT1621_LCD_ON         0x03u
#define HT1621_BIAS_HALF      0x28u
#define HT1621_BIAS_THIRD     0x29u

void HT1621_Init(void);
void HT1621_DeInit(void);
void HT1621_Clear(void);
void HT1621_WriteCmd(uint8_t cmd);
/*
 * 写入连续的 LCD 显存 nibble（源工程从地址 12 起写 11 个字节，
 * 每字节只使用低 4 位）。len <= 11；数据布局依赖面板 SEG/COM 接线。
 */
void HT1621_WriteDisplay(const uint8_t *pData, uint8_t len);

#ifdef __cplusplus
}
#endif

#endif /* HT1621_H */
