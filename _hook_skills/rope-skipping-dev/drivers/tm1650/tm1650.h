#ifndef TM1650_H
#define TM1650_H

#include <stdint.h>
#include "ts800x_ll_gpio.h"

#ifdef __cplusplus
extern "C" {
#endif

/*
 * TM1650 4 位 8 段 LED 驱动（2 线，SDA/SCL 类似 I2C）。
 * 源工程：JX122117/JX122120/JX122129 的 APP/source/tm1650_driver.c。
 *
 * 板级配置：按当前原理图改写下面三个宏（也可在编译选项中覆盖）。
 * 注意：源工程 SDA=GPIO7、SCL=GPIO6；不要把两个网络接反。
 */
#ifndef TM1650_SDA_PIN
#define TM1650_SDA_PIN TS_GPIO_PIN7
#endif
#ifndef TM1650_SCL_PIN
#define TM1650_SCL_PIN TS_GPIO_PIN6
#endif
/* bit4-6 为亮度 0..7，bit0 为显示开关；0x11 表示开显示 + 亮度 1 档（源工程 0x10 亮度）。 */
#ifndef TM1650_DISPLAY_CONTROL
#define TM1650_DISPLAY_CONTROL 0x11u
#endif

void TM1650_Init(void);
void TM1650_DeInit(void);
void TM1650_Clear(void);

/*
 * data[0..3] 对应数码管 1..4 的段码（bit0=A ... bit6=G，bit7=DP）。
 * 直接调用 display_utils 的七段码表即可。
 */
void TM1650_Display(const uint8_t data[4]);

/* level: 0..7（0 最暗，7 最亮） */
void TM1650_SetBrightness(uint8_t level);

#ifdef __cplusplus
}
#endif

#endif /* TM1650_H */
