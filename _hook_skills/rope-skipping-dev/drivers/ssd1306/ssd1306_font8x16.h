#ifndef SSD1306_FONT8X16_H
#define SSD1306_FONT8X16_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/*
 * 8x16 ASCII 字体，取自 SDK oledfont.h 的 asc2_1608[95][16]。
 * 原始布局：每个字符 16 字节，按列存储，每列 2 字节（上 8 行/下 8 行，MSB 在上）。
 * 驱动绘制时会逐字节位反转后写入 SSD1306 的页格式。
 */
extern const uint8_t ssd1306_font8x16[95][16];

#ifdef __cplusplus
}
#endif

#endif /* SSD1306_FONT8X16_H */
