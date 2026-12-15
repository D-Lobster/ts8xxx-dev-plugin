/*
 * SSD1306 128x32 I2C OLED 底层驱动。
 * 由 JX122117 的 oled_driver.c 抽取并整理：
 * - 底层 I2C 改为与其它驱动相同的 GPIO LL 接口
 * - 命令/数据/寻址 API 保留，修正列地址低 4 位（0x00）和屏幕几何常量
 * - 初始化序列沿用源工程（其中 0x8D,0x95 为源工程实测值；标准 SSD1306 若点不亮可试 0x14）
 * - 产品 UI 和专有字库不在本文件
 */
#include "ssd1306.h"
#include "ssd1306_font8x16.h"

#define SSD1306_SDA_LOW()                                                            \
    do {                                                                             \
        ts800x_LL_Gpio_Init(SSD1306_SDA_PIN, TS_GPIO_MODE_OUTPUT_PP,                  \
                            TS_GPIO_DRIVE_STRENTH2);                                  \
        ts800x_LL_Gpio_Output_Clr(SSD1306_SDA_PIN);                                   \
    } while (0)
#define SSD1306_SDA_RELEASE()                                                        \
    ts800x_LL_Gpio_Init(SSD1306_SDA_PIN, TS_GPIO_MODE_INPUT_PULLUP,                    \
                        TS_GPIO_DRIVE_STRENTH2)
#define SSD1306_SCL_LOW()                                                            \
    do {                                                                             \
        ts800x_LL_Gpio_Init(SSD1306_SCL_PIN, TS_GPIO_MODE_OUTPUT_PP,                  \
                            TS_GPIO_DRIVE_STRENTH2);                                  \
        ts800x_LL_Gpio_Output_Clr(SSD1306_SCL_PIN);                                   \
    } while (0)
#define SSD1306_SCL_RELEASE()                                                        \
    ts800x_LL_Gpio_Init(SSD1306_SCL_PIN, TS_GPIO_MODE_INPUT_PULLUP,                    \
                        TS_GPIO_DRIVE_STRENTH2)

static void ssd1306_delay(void)
{
    /* 源工程未加长延时；这里给极小延时，若 MCU 很快导致通信不稳可调大。 */
    for (volatile uint8_t i = 0; i < 4u; i++) {
        ;
    }
}

static void ssd1306_start(void)
{
    SSD1306_SCL_RELEASE();
    SSD1306_SDA_RELEASE();
    SSD1306_SDA_LOW();
    ssd1306_delay();
    SSD1306_SCL_LOW();
}

static void ssd1306_stop(void)
{
    SSD1306_SCL_LOW();
    SSD1306_SDA_LOW();
    ssd1306_delay();
    SSD1306_SDA_RELEASE();
    SSD1306_SCL_RELEASE();
}

static void ssd1306_send_byte(uint8_t data)
{
    for (uint8_t i = 0; i < 8u; i++) {
        if (data & 0x80u)
            SSD1306_SDA_RELEASE();
        else
            SSD1306_SDA_LOW();
        SSD1306_SCL_RELEASE();
        ssd1306_delay();
        SSD1306_SCL_LOW();
        data <<= 1;
    }
    /* 忽略 ACK：与源工程一致。后续如需检测通信失败，可释放 SDA 读第 9 个时钟。 */
    SSD1306_SDA_RELEASE();
    SSD1306_SCL_RELEASE();
    ssd1306_delay();
    SSD1306_SCL_LOW();
}

void SSD1306_WriteCmd(uint8_t cmd)
{
    ssd1306_start();
    ssd1306_send_byte((uint8_t)SSD1306_I2C_ADDR);
    ssd1306_send_byte(0x00u);
    ssd1306_send_byte(cmd);
    ssd1306_stop();
}

void SSD1306_WriteData(uint8_t data)
{
    ssd1306_start();
    ssd1306_send_byte((uint8_t)SSD1306_I2C_ADDR);
    ssd1306_send_byte(0x40u);
    ssd1306_send_byte(data);
    ssd1306_stop();
}

void SSD1306_SetPos(uint8_t x, uint8_t page)
{
    SSD1306_WriteCmd((uint8_t)(0xB0u + page));
    SSD1306_WriteCmd((uint8_t)(0x10u | ((x & 0xF0u) >> 4)));
    SSD1306_WriteCmd((uint8_t)(x & 0x0Fu));
}

void SSD1306_Clear(void)
{
    for (uint8_t page = 0; page < SSD1306_PAGES; page++) {
        SSD1306_SetPos(0, page);
        for (uint8_t x = 0; x < SSD1306_WIDTH; x++)
            SSD1306_WriteData(0x00u);
    }
}

void SSD1306_Fill(uint8_t pattern)
{
    for (uint8_t page = 0; page < SSD1306_PAGES; page++) {
        SSD1306_SetPos(0, page);
        for (uint8_t x = 0; x < SSD1306_WIDTH; x++)
            SSD1306_WriteData(pattern);
    }
}

void SSD1306_DisplayOn(void)
{
    SSD1306_WriteCmd(0xAFu);
}

void SSD1306_DisplayOff(void)
{
    SSD1306_WriteCmd(0xAEu);
}

void SSD1306_Init(void)
{
    ts800x_LL_Gpio_Init(SSD1306_SCL_PIN, TS_GPIO_MODE_OUTPUT_PP, TS_GPIO_DRIVE_STRENTH2);
    ts800x_LL_Gpio_Init(SSD1306_SDA_PIN, TS_GPIO_MODE_OUTPUT_PP, TS_GPIO_DRIVE_STRENTH2);
    SSD1306_SCL_RELEASE();
    SSD1306_SDA_RELEASE();

    /* 源工程初始化序列（JX122117 0.91" 128x32 面板） */
    SSD1306_WriteCmd(0xAEu); /* display off */
    SSD1306_WriteCmd(0x00u);
    SSD1306_WriteCmd(0x10u);
    SSD1306_WriteCmd(0x00u);
    SSD1306_WriteCmd(0xB0u);
    SSD1306_WriteCmd(0x81u);
    SSD1306_WriteCmd(0xFFu);
    SSD1306_WriteCmd(0xA1u);
    SSD1306_WriteCmd(0xC8u);
    SSD1306_WriteCmd(0xA6u);
    SSD1306_WriteCmd(0xA8u);
    SSD1306_WriteCmd(0x1Fu); /* 1/32 duty */
    SSD1306_WriteCmd(0xC8u);
    SSD1306_WriteCmd(0xD3u);
    SSD1306_WriteCmd(0x00u);
    SSD1306_WriteCmd(0xD5u);
    SSD1306_WriteCmd(0x80u);
    SSD1306_WriteCmd(0xD9u);
    SSD1306_WriteCmd(0x1Fu);
    SSD1306_WriteCmd(0xDAu);
    SSD1306_WriteCmd(0x00u);
    SSD1306_WriteCmd(0xDBu);
    SSD1306_WriteCmd(0x40u);
    SSD1306_WriteCmd(0x20u);
    SSD1306_WriteCmd(0x02u); /* page addressing */
    SSD1306_WriteCmd(0x8Du);
    SSD1306_WriteCmd(0x95u); /* 源工程值；标准 SSD1306 可尝试 0x14 */
    SSD1306_WriteCmd(0xA4u);
    SSD1306_WriteCmd(0xA6u);

    SSD1306_Clear();
    SSD1306_WriteCmd(0xAFu);
}

void SSD1306_DeInit(void)
{
    SSD1306_DisplayOff();
    SSD1306_SDA_LOW();
    SSD1306_SCL_LOW();
}

static uint8_t ssd1306_bit_reverse(uint8_t b)
{
    b = (uint8_t)((b & 0xF0u) >> 4 | (b & 0x0Fu) << 4);
    b = (uint8_t)((b & 0xCCu) >> 2 | (b & 0x33u) << 2);
    b = (uint8_t)((b & 0xAAu) >> 1 | (b & 0x55u) << 1);
    return b;
}

void SSD1306_DrawChar8x16(uint8_t x, uint8_t page, char ch)
{
    if (x > (uint8_t)(SSD1306_WIDTH - 8u) || page > (uint8_t)(SSD1306_PAGES - 2u))
        return;
    if ((ch < ' ') || (ch > '~'))
        ch = ' ';

    const uint8_t *glyph = ssd1306_font8x16[(uint8_t)ch - 32u];

    SSD1306_SetPos(x, page);
    for (uint8_t col = 0; col < 8u; col++)
        SSD1306_WriteData(ssd1306_bit_reverse(glyph[col * 2u]));

    SSD1306_SetPos(x, (uint8_t)(page + 1u));
    for (uint8_t col = 0; col < 8u; col++)
        SSD1306_WriteData(ssd1306_bit_reverse(glyph[col * 2u + 1u]));
}

void SSD1306_DrawString8x16(uint8_t x, uint8_t page, const char *str)
{
    if (str == 0)
        return;
    while (*str != '\0') {
        if (x > (uint8_t)(SSD1306_WIDTH - 8u)) {
            x = 0;
            page = (uint8_t)(page + 2u);
        }
        if (page > (uint8_t)(SSD1306_PAGES - 2u))
            return;
        SSD1306_DrawChar8x16(x, page, *str);
        x = (uint8_t)(x + 8u);
        str++;
    }
}
