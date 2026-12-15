#ifndef DISPLAY_UTILS_H
#define DISPLAY_UTILS_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/*
 * 共用七段码表（共阴，bit0=A ... bit6=G，bit7=DP）。
 * 索引：0-9 数字，10='E'，11=空，12='-'，13='C'，14='F'，15='L'，16='A'。
 * 各 LED 驱动和产品 UI 可以共用；LCD 面板的段码映射见各 LCD 驱动。
 */
extern const uint8_t display_seg7_table[17];

/* 0..9 显示数字；其他值返回“空”。 */
uint8_t display_seg7_digit(uint8_t index);

/* 把 0..9999 拆成四位十进制数字（高位在前，保留前导 0）。 */
void display_split_digits4(uint16_t value, uint8_t digits[4]);

/* 把秒数拆成 MM:SS 四位数字（最大 99:59，高位在前，保留前导 0）。 */
void display_split_time4(uint16_t seconds, uint8_t digits[4]);

#ifdef __cplusplus
}
#endif

#endif /* DISPLAY_UTILS_H */
