#include "display_utils.h"

const uint8_t display_seg7_table[17] = {
    0x3F, /* 0 */
    0x06, /* 1 */
    0x5B, /* 2 */
    0x4F, /* 3 */
    0x66, /* 4 */
    0x6D, /* 5 */
    0x7D, /* 6 */
    0x07, /* 7 */
    0x7F, /* 8 */
    0x6F, /* 9 */
    0x79, /* E */
    0x00, /* blank */
    0x40, /* - */
    0x39, /* C */
    0x71, /* F */
    0x38, /* L */
    0x77, /* A */
};

uint8_t display_seg7_digit(uint8_t index)
{
    return (index <= 9u) ? display_seg7_table[index] : display_seg7_table[11];
}

void display_split_digits4(uint16_t value, uint8_t digits[4])
{
    digits[0] = (uint8_t)((value / 1000u) % 10u);
    digits[1] = (uint8_t)((value / 100u) % 10u);
    digits[2] = (uint8_t)((value / 10u) % 10u);
    digits[3] = (uint8_t)(value % 10u);
}

void display_split_time4(uint16_t seconds, uint8_t digits[4])
{
    uint16_t minutes = (uint16_t)(seconds / 60u);
    uint16_t sec = (uint16_t)(seconds % 60u);

    digits[0] = (uint8_t)((minutes / 10u) % 10u);
    digits[1] = (uint8_t)(minutes % 10u);
    digits[2] = (uint8_t)((sec / 10u) % 10u);
    digits[3] = (uint8_t)(sec % 10u);
}
