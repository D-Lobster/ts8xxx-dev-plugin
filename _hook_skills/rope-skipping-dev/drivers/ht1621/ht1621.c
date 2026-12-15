/*
 * HT1621/TM1621D 段码 LCD 底层驱动。
 * 由 JX122121 的 ht1621_driver.c 抽取：保留三线时序、命令、写显存、初始化，
 * 去掉产品 UI/电池/模式/闪烁。初始化最后改为清空显存（源工程为全 0xFF 点亮全部段，
 * 属于开机自检；如需要可自行改写为 0xFF）。
 */
#include "ht1621.h"
#include "ts800x_ll_gpio.h"
#include "ts800x_clkcal.h"

#define HT1621_CMD_WRITE 0xA0u /* 前 3 位 101 */
#define HT1621_CMD_READ  0x80u /* 前 3 位 100，源工程用于写命令 */
#define HT1621_DISPLAY_START_ADDR 12u
#define HT1621_DISPLAY_BYTES 11u

#define HT1621_CLK_LOW()  ts800x_LL_Gpio_Set_Output(HT1621_CLK_PIN, LOW)
#define HT1621_CLK_HIGH() ts800x_LL_Gpio_Set_Output(HT1621_CLK_PIN, HIGH)
#define HT1621_DIO_LOW()  ts800x_LL_Gpio_Set_Output(HT1621_DIO_PIN, LOW)
#define HT1621_DIO_HIGH() ts800x_LL_Gpio_Set_Output(HT1621_DIO_PIN, HIGH)
#define HT1621_CS_LOW()   ts800x_LL_Gpio_Set_Output(HT1621_CS_PIN, LOW)
#define HT1621_CS_HIGH()  ts800x_LL_Gpio_Set_Output(HT1621_CS_PIN, HIGH)

static void ht1621_gpio_init(void)
{
    ts800x_LL_Gpio_Init(HT1621_CLK_PIN, TS_GPIO_MODE_OUTPUT_PP, TS_GPIO_DRIVE_STRENTH1);
    ts800x_LL_Gpio_Init(HT1621_DIO_PIN, TS_GPIO_MODE_OUTPUT_PP, TS_GPIO_DRIVE_STRENTH1);
    ts800x_LL_Gpio_Init(HT1621_CS_PIN, TS_GPIO_MODE_OUTPUT_PP, TS_GPIO_DRIVE_STRENTH1);
    HT1621_CLK_HIGH();
    HT1621_DIO_HIGH();
    HT1621_CS_HIGH();
}

static void ht1621_start(void)
{
    HT1621_CS_LOW();
    ts800x_ClkCal_DelayUs(1);
}

static void ht1621_stop(void)
{
    HT1621_CS_HIGH();
    ts800x_ClkCal_DelayUs(1);
}

/* 发送 data 的高 len 位（MSB first），len 最大 8。 */
static void ht1621_send_bits(uint8_t data, uint8_t len)
{
    for (uint8_t i = 0; i < len; i++) {
        HT1621_CLK_LOW();
        ts800x_ClkCal_DelayUs(1);
        if (data & 0x80u)
            HT1621_DIO_HIGH();
        else
            HT1621_DIO_LOW();
        ts800x_ClkCal_DelayUs(1);
        HT1621_CLK_HIGH();
        ts800x_ClkCal_DelayUs(1);
        data <<= 1;
    }
}

/* 发送一个显存 nibble（低 4 位，LSB first）。 */
static void ht1621_send_nibble(uint8_t data)
{
    for (uint8_t i = 0; i < 4u; i++) {
        HT1621_CLK_LOW();
        ts800x_ClkCal_DelayUs(1);
        if (data & 0x01u)
            HT1621_DIO_HIGH();
        else
            HT1621_DIO_LOW();
        ts800x_ClkCal_DelayUs(1);
        HT1621_CLK_HIGH();
        ts800x_ClkCal_DelayUs(1);
        data >>= 1;
    }
}

void HT1621_WriteCmd(uint8_t cmd)
{
    ht1621_start();
    ht1621_send_bits(HT1621_CMD_READ, 3u);
    ht1621_send_bits(cmd, 8u);
    ht1621_send_bits(0u, 1u);
    ht1621_stop();
}

void HT1621_WriteDisplay(const uint8_t *pData, uint8_t len)
{
    if ((pData == 0) || (len == 0u))
        return;
    if (len > HT1621_DISPLAY_BYTES)
        len = HT1621_DISPLAY_BYTES;

    ht1621_start();
    ht1621_send_bits(HT1621_CMD_WRITE, 3u);
    ht1621_send_bits((uint8_t)(HT1621_DISPLAY_START_ADDR << 2), 6u);
    for (uint8_t i = 0; i < len; i++)
        ht1621_send_nibble(pData[i]);
    ht1621_stop();
}

void HT1621_Init(void)
{
    static const uint8_t clear_tab[HT1621_DISPLAY_BYTES] = {0};

    ht1621_gpio_init();
    HT1621_WriteCmd(HT1621_SYS_ENABLE);
    HT1621_WriteCmd(HT1621_SYS_RC256K);
    HT1621_WriteCmd(HT1621_BIAS_HALF);
    HT1621_WriteCmd(HT1621_LCD_OFF);
    ts800x_ClkCal_DelayUs(1000);
    HT1621_WriteCmd(HT1621_LCD_ON);
    HT1621_WriteDisplay(clear_tab, HT1621_DISPLAY_BYTES);
}

void HT1621_DeInit(void)
{
    HT1621_CLK_LOW();
    HT1621_DIO_LOW();
    HT1621_CS_LOW();
}

void HT1621_Clear(void)
{
    static const uint8_t clear_tab[HT1621_DISPLAY_BYTES] = {0};
    HT1621_WriteDisplay(clear_tab, HT1621_DISPLAY_BYTES);
}
