#ifndef SSD1306_H
#define SSD1306_H

#include <stdint.h>
#include "ts800x_ll_gpio.h"

#ifdef __cplusplus
extern "C" {
#endif

/*
 * SSD1306 OLED 驱动（I2C，源工程为 0.91" 128x32，软件 I2C）。
 * 源工程：JX122117/seg_rope_skipping/APP/source/oled_driver.c（低层 I2C/命令/位置）。
 * 本版改用与其它驱动一致的 GPIO LL 接口，去掉产品 UI/专有字库/旧版直写寄存器。
 */
#ifndef SSD1306_SDA_PIN
#define SSD1306_SDA_PIN TS_GPIO_PIN19
#endif
#ifndef SSD1306_SCL_PIN
#define SSD1306_SCL_PIN TS_GPIO_PIN15
#endif
#ifndef SSD1306_I2C_ADDR
#define SSD1306_I2C_ADDR 0x78u /* 8 位写地址，对应 7 位 0x3C */
#endif
#ifndef SSD1306_WIDTH
#define SSD1306_WIDTH 128u
#endif
#ifndef SSD1306_HEIGHT
#define SSD1306_HEIGHT 32u
#endif

#define SSD1306_PAGES (SSD1306_HEIGHT / 8u)

void SSD1306_Init(void);
void SSD1306_DeInit(void);
void SSD1306_DisplayOn(void);
void SSD1306_DisplayOff(void);

void SSD1306_WriteCmd(uint8_t cmd);
void SSD1306_WriteData(uint8_t data);
void SSD1306_SetPos(uint8_t x, uint8_t page);
void SSD1306_Clear(void);
void SSD1306_Fill(uint8_t pattern);

/*
 * 通用 8x16 ASCII 字体（从 SDK oledfont.h 的 asc2_1608 提取并转为页格式）。
 * x 为起始列，page 为上页（0..PAGES-2）；每个字占 8 列 × 2 页。
 * 字符串自动换行/自动分页；超出屏幕范围的部分不绘制。
 */
void SSD1306_DrawChar8x16(uint8_t x, uint8_t page, char ch);
void SSD1306_DrawString8x16(uint8_t x, uint8_t page, const char *str);

#ifdef __cplusplus
}
#endif

#endif /* SSD1306_H */
