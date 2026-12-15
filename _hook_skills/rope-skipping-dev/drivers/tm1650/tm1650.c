/*
 * TM1650 底层驱动。
 * 由 JX122117/JX122120 的 tm1650_driver.c 抽取：只保留总线时序和显存写入，
 * 去掉产品显示内容/闪烁/电池逻辑。时序和命令与源工程一致。
 */
#include "tm1650.h"
#include "ts800x_ll_gpio.h"
#include "ts800x_clkcal.h"

#define TM1650_CMD_DISPLAY_CTRL 0x48u
#define TM1650_DIGIT1_ADDR      0x68u
#define TM1650_DIGIT2_ADDR      0x6Au
#define TM1650_DIGIT3_ADDR      0x6Cu
#define TM1650_DIGIT4_ADDR      0x6Eu

#define TM1650_SDA_LOW()                                                             \
    do {                                                                             \
        ts800x_LL_Gpio_Init(TM1650_SDA_PIN, TS_GPIO_MODE_OUTPUT_PP,                   \
                            TS_GPIO_DRIVE_STRENTH2);                                  \
        ts800x_LL_Gpio_Output_Clr(TM1650_SDA_PIN);                                    \
    } while (0)
#define TM1650_SDA_RELEASE()                                                         \
    ts800x_LL_Gpio_Init(TM1650_SDA_PIN, TS_GPIO_MODE_INPUT_PULLUP,                     \
                        TS_GPIO_DRIVE_STRENTH2)
#define TM1650_SCL_LOW()                                                             \
    do {                                                                             \
        ts800x_LL_Gpio_Init(TM1650_SCL_PIN, TS_GPIO_MODE_OUTPUT_PP,                   \
                            TS_GPIO_DRIVE_STRENTH2);                                  \
        ts800x_LL_Gpio_Output_Clr(TM1650_SCL_PIN);                                    \
    } while (0)
#define TM1650_SCL_RELEASE()                                                         \
    ts800x_LL_Gpio_Init(TM1650_SCL_PIN, TS_GPIO_MODE_INPUT_PULLUP,                     \
                        TS_GPIO_DRIVE_STRENTH2)

static void tm1650_gpio_init(void)
{
    ts800x_LL_Gpio_Init(TM1650_SCL_PIN, TS_GPIO_MODE_OUTPUT_PP, TS_GPIO_DRIVE_STRENTH1);
    ts800x_LL_Gpio_Init(TM1650_SDA_PIN, TS_GPIO_MODE_OUTPUT_PP, TS_GPIO_DRIVE_STRENTH1);
    TM1650_SCL_RELEASE();
    TM1650_SDA_RELEASE();
}

static void tm1650_start(void)
{
    TM1650_SCL_RELEASE();
    TM1650_SDA_RELEASE();
    TM1650_SDA_LOW();
    ts800x_ClkCal_DelayUs(1);
    TM1650_SCL_LOW();
}

static void tm1650_stop(void)
{
    TM1650_SCL_LOW();
    TM1650_SDA_LOW();
    ts800x_ClkCal_DelayUs(1);
    TM1650_SCL_RELEASE();
    ts800x_ClkCal_DelayUs(1);
    TM1650_SDA_RELEASE();
}

static void tm1650_send_byte(uint8_t data)
{
    for (uint8_t i = 0; i < 8u; i++)
    {
        if (data & 0x80u)
            TM1650_SDA_RELEASE();
        else
            TM1650_SDA_LOW();
        TM1650_SCL_RELEASE();
        ts800x_ClkCal_DelayUs(1);
        TM1650_SCL_LOW();
        data <<= 1;
    }
}

/* 返回 0=收到 ACK，1=无应答。 */
static uint8_t tm1650_check_ack(void)
{
    TM1650_SDA_RELEASE();
    ts800x_ClkCal_DelayUs(1);
    TM1650_SCL_RELEASE();
    ts800x_ClkCal_DelayUs(1);

    if (ts800x_LL_Gpio_Read_Input_PinState(TM1650_SDA_PIN) == 1)
        return 1u;

    TM1650_SCL_LOW();
    ts800x_ClkCal_DelayUs(1);
    return 0u;
}

void TM1650_Init(void)
{
    static const uint8_t clear_data[4] = {0, 0, 0, 0};

    tm1650_gpio_init();
    tm1650_start();
    tm1650_send_byte(TM1650_CMD_DISPLAY_CTRL);
    tm1650_send_byte(TM1650_DISPLAY_CONTROL);
    tm1650_stop();
    TM1650_Display(clear_data);
}

void TM1650_DeInit(void)
{
    TM1650_SDA_LOW();
    TM1650_SCL_LOW();
}

void TM1650_Clear(void)
{
    static const uint8_t clear_data[4] = {0, 0, 0, 0};
    TM1650_Display(clear_data);
}

void TM1650_Display(const uint8_t data[4])
{
    static const uint8_t digit_addr[4] = {
        TM1650_DIGIT1_ADDR, TM1650_DIGIT2_ADDR, TM1650_DIGIT3_ADDR, TM1650_DIGIT4_ADDR
    };

    if (data == 0)
        return;

    tm1650_start();
    tm1650_send_byte(TM1650_CMD_DISPLAY_CTRL);
    if (tm1650_check_ack() != 0u) {
        tm1650_stop();
        return;
    }
    tm1650_send_byte(TM1650_DISPLAY_CONTROL);
    if (tm1650_check_ack() != 0u) {
        tm1650_stop();
        return;
    }
    tm1650_stop();

    for (uint8_t i = 0; i < 4u; i++) {
        tm1650_start();
        tm1650_send_byte(digit_addr[i]);
        if (tm1650_check_ack() != 0u) {
            tm1650_stop();
            return;
        }
        tm1650_send_byte(data[i]);
        if (tm1650_check_ack() != 0u) {
            tm1650_stop();
            return;
        }
        tm1650_stop();
    }
}

void TM1650_SetBrightness(uint8_t level)
{
    tm1650_start();
    tm1650_send_byte(TM1650_CMD_DISPLAY_CTRL);
    tm1650_send_byte((uint8_t)(0x01u | ((level & 0x07u) << 4)));
    tm1650_stop();
}
