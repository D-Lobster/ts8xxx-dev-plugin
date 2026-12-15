/*
 * TM1668 底层驱动。
 * 由 JX122118/JX122128 的 tm1668_driver.c 抽取：保留 3 线时序、初始化和写显存，
 * 去掉产品显示内容、闪烁、提示和电池/RGB 逻辑。
 */
#include "tm1668.h"
#include "ts800x_ll_gpio.h"
#include "ts800x_clkcal.h"

#define TM1668_CLK_LOW()  ts800x_LL_Gpio_Set_Output(TM1668_CLK_PIN, LOW)
#define TM1668_CLK_HIGH() ts800x_LL_Gpio_Set_Output(TM1668_CLK_PIN, HIGH)
#define TM1668_DIO_LOW()  ts800x_LL_Gpio_Set_Output(TM1668_DIO_PIN, LOW)
#define TM1668_DIO_HIGH() ts800x_LL_Gpio_Set_Output(TM1668_DIO_PIN, HIGH)
#define TM1668_STB_LOW()  ts800x_LL_Gpio_Set_Output(TM1668_STB_PIN, LOW)
#define TM1668_STB_HIGH() ts800x_LL_Gpio_Set_Output(TM1668_STB_PIN, HIGH)

static void tm1668_gpio_init(void)
{
    ts800x_LL_Gpio_Init(TM1668_CLK_PIN, TS_GPIO_MODE_OUTPUT_PP, TS_GPIO_DRIVE_STRENTH1);
    ts800x_LL_Gpio_Init(TM1668_DIO_PIN, TS_GPIO_MODE_OUTPUT_PP, TS_GPIO_DRIVE_STRENTH1);
    ts800x_LL_Gpio_Init(TM1668_STB_PIN, TS_GPIO_MODE_OUTPUT_PP, TS_GPIO_DRIVE_STRENTH1);
    TM1668_CLK_HIGH();
    TM1668_DIO_HIGH();
    TM1668_STB_HIGH();
}

static void tm1668_start(void)
{
    TM1668_STB_LOW();
    ts800x_ClkCal_DelayUs(1);
}

static void tm1668_stop(void)
{
    TM1668_DIO_HIGH();
    TM1668_CLK_HIGH();
    TM1668_STB_HIGH();
}

static void tm1668_send_byte(uint8_t data)
{
    for (uint8_t i = 0; i < 8u; i++) {
        TM1668_CLK_LOW();
        ts800x_ClkCal_DelayUs(1);
        if (data & 0x01u)
            TM1668_DIO_HIGH();
        else
            TM1668_DIO_LOW();
        data >>= 1;
        ts800x_ClkCal_DelayUs(1);
        TM1668_CLK_HIGH();
        ts800x_ClkCal_DelayUs(1);
    }
}

static void tm1668_send_command(uint8_t cmd)
{
    tm1668_start();
    tm1668_send_byte(cmd);
    tm1668_stop();
}

void TM1668_Init(void)
{
    tm1668_gpio_init();

    tm1668_send_command(TM1668_INIT_GRID_MODE);
    tm1668_send_command(TM1668_DATA_WRITE_INC);
    tm1668_start();
    tm1668_send_byte(0xC0u);
    for (uint8_t i = 0; i < 14u; i++)
        tm1668_send_byte(0x00u);
    tm1668_stop();
    /* 源工程此处发送 0x80（关显示）；保持原顺序，显示内容由 SetDisplayData 点亮。 */
    tm1668_send_command(TM1668_INIT_DISPLAY_CONTROL);
}

void TM1668_DeInit(void)
{
    TM1668_CLK_LOW();
    TM1668_DIO_LOW();
    TM1668_STB_LOW();
}

void TM1668_SetDisplayData(const uint8_t *data, uint8_t len)
{
    if ((data == 0) || (len == 0u))
        return;
    if (len > 14u)
        len = 14u;

    tm1668_send_command(TM1668_WRITE_GRID_MODE);
    tm1668_send_command(TM1668_DATA_WRITE_INC);

    tm1668_start();
    for (uint8_t i = 0; i < len; i++) {
        tm1668_send_byte((uint8_t)(0xC0u + i));
        tm1668_send_byte(data[i]);
    }
    tm1668_stop();

    tm1668_send_command(TM1668_WRITE_DISPLAY_CONTROL);
}

void TM1668_DisplayOn(void)
{
    tm1668_send_command(TM1668_DSP_12_16);
}

void TM1668_DisplayOff(void)
{
    tm1668_send_command(TM1668_DSP_OFF);
}
