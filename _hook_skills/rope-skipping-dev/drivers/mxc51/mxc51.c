/*
 * MXC51PXX LCD 底层驱动。
 * 由 JX122122 的 mxc51Lcd_driver.c 抽取：保留 I2C 时序、配置/显示命令、
 * 源工程的显示 RAM 布局；去掉产品显示内容/模式/电池/闪烁。
 */
#include "mxc51.h"
#include "ts800x_ll_gpio.h"
#include "ts800x_clkcal.h"

#define MXC51_SDA_LOW()                                                              \
    do {                                                                             \
        ts800x_LL_Gpio_Init(MXC51_SDA_PIN, TS_GPIO_MODE_OUTPUT_PP,                    \
                            TS_GPIO_DRIVE_STRENTH2);                                  \
        ts800x_LL_Gpio_Output_Clr(MXC51_SDA_PIN);                                     \
    } while (0)
#define MXC51_SDA_RELEASE()                                                          \
    ts800x_LL_Gpio_Init(MXC51_SDA_PIN, TS_GPIO_MODE_INPUT_PULLUP,                      \
                        TS_GPIO_DRIVE_STRENTH2)
#define MXC51_SCL_LOW()                                                              \
    do {                                                                             \
        ts800x_LL_Gpio_Init(MXC51_SCL_PIN, TS_GPIO_MODE_OUTPUT_PP,                    \
                            TS_GPIO_DRIVE_STRENTH2);                                  \
        ts800x_LL_Gpio_Output_Clr(MXC51_SCL_PIN);                                     \
    } while (0)
#define MXC51_SCL_RELEASE()                                                          \
    ts800x_LL_Gpio_Init(MXC51_SCL_PIN, TS_GPIO_MODE_INPUT_PULLUP,                      \
                        TS_GPIO_DRIVE_STRENTH2)

static void mxc51_gpio_init(void)
{
    MXC51_SCL_RELEASE();
    MXC51_SDA_RELEASE();
}

static void mxc51_start(void)
{
    MXC51_SCL_RELEASE();
    MXC51_SDA_RELEASE();
    MXC51_SDA_LOW();
    ts800x_ClkCal_DelayUs(1);
    MXC51_SCL_LOW();
}

static void mxc51_stop(void)
{
    MXC51_SCL_LOW();
    MXC51_SDA_LOW();
    ts800x_ClkCal_DelayUs(1);
    MXC51_SCL_RELEASE();
    ts800x_ClkCal_DelayUs(1);
    MXC51_SDA_RELEASE();
}

static void mxc51_send_byte(uint8_t data)
{
    for (uint8_t i = 0; i < 8u; i++) {
        if (data & 0x80u)
            MXC51_SDA_RELEASE();
        else
            MXC51_SDA_LOW();
        MXC51_SCL_RELEASE();
        ts800x_ClkCal_DelayUs(1);
        MXC51_SCL_LOW();
        data <<= 1;
    }
}

/* 返回 0=ACK，1=NACK（与源工程一致）。 */
static uint8_t mxc51_check_ack(void)
{
    MXC51_SDA_RELEASE();
    ts800x_ClkCal_DelayUs(1);
    MXC51_SCL_RELEASE();
    ts800x_ClkCal_DelayUs(1);
    if (ts800x_LL_Gpio_Read_Input_PinState(MXC51_SDA_PIN) == 1)
        return 1u;
    MXC51_SCL_LOW();
    ts800x_ClkCal_DelayUs(1);
    return 0u;
}

void Mxc51_lcd_GPIO_DeInit(void)
{
    MXC51_SDA_LOW();
    MXC51_SCL_LOW();
}

uint8_t Mxc51_lcd_WriteByte(uint8_t cmd, uint8_t addr, uint8_t data)
{
    mxc51_start();
    mxc51_send_byte((uint8_t)MXC51_I2C_WRITE_ADDR);
    if (mxc51_check_ack()) { mxc51_stop(); return 1u; }
    mxc51_send_byte(cmd);
    if (mxc51_check_ack()) { mxc51_stop(); return 2u; }
    mxc51_send_byte(addr);
    if (mxc51_check_ack()) { mxc51_stop(); return 3u; }
    mxc51_send_byte(data);
    if (mxc51_check_ack()) { mxc51_stop(); return 4u; }
    mxc51_stop();
    return 0u;
}

uint8_t Mxc51_lcd_InitChecked(void)
{
    uint8_t status;

    mxc51_gpio_init();

    status = Mxc51_lcd_WriteByte(MXC51_CMD_CONFIG, REG_LPCON, MXC51_LCD_BGEN);
    if (status != 0u)
        return (uint8_t)(MXC51_INIT_ERR_LPCON_BASE | status);

    status = Mxc51_lcd_WriteByte(
        MXC51_CMD_CONFIG, REG_LCDPWR,
        (uint8_t)(MXC51_VLCD_EN | MXC51_CP_VLCD_2_90V | MXC51_LCD_CPREN));
    if (status != 0u)
        return (uint8_t)(MXC51_INIT_ERR_LCDPWR_BASE | status);

    status = Mxc51_lcd_WriteByte(
        MXC51_CMD_CONFIG, REG_LCDCON1,
        (uint8_t)(MXC51_LCD_EN | MXC51_LCDCK_SEL_DIV128 |
                  MXC51_LCD_COM0_3_EN | MXC51_LCDCK_DUTY_5));
    if (status != 0u)
        return (uint8_t)(MXC51_INIT_ERR_LCDCON1_BASE | status);

    return MXC51_INIT_OK;
}

void Mxc51_lcd_Init(void)
{
    /* 兼容旧工程；新代码请使用 Mxc51_lcd_InitChecked() 检查返回状态。 */
    (void)Mxc51_lcd_InitChecked();
}

uint8_t Mxc51_lcd_Display(const uint8_t *lcd_buff)
{
    if (lcd_buff == 0)
        return 0xFFu;

    mxc51_start();
    mxc51_send_byte((uint8_t)MXC51_I2C_WRITE_ADDR);
    if (mxc51_check_ack()) { mxc51_stop(); return 1u; }
    mxc51_send_byte(MXC51_CMD_DISPLAY);
    if (mxc51_check_ack()) { mxc51_stop(); return 2u; }
    /* 源工程实际数据首地址 0x27（SEG23 起），中间插入 2 个空字节 */
    mxc51_send_byte(0x27u);
    if (mxc51_check_ack()) { mxc51_stop(); return 3u; }

    for (uint8_t i = 0; i < 5u; i++) {
        mxc51_send_byte(lcd_buff[i]);
        if (mxc51_check_ack()) { mxc51_stop(); return (uint8_t)(i + 5u); }
    }
    for (uint8_t i = 0; i < 2u; i++) {
        mxc51_send_byte(0x00u);
        if (mxc51_check_ack()) { mxc51_stop(); return (uint8_t)(i + 10u); }
    }
    for (uint8_t i = 0; i < 9u; i++) {
        mxc51_send_byte(lcd_buff[i + 5u]);
        if (mxc51_check_ack()) { mxc51_stop(); return (uint8_t)(i + 12u); }
    }
    mxc51_stop();
    return 0u;
}

uint8_t Mxc51_lcd_ClearChecked(void)
{
    static const uint8_t zero[14] = {0};
    return Mxc51_lcd_Display(zero);
}

void Mxc51_lcd_Clear(void)
{
    /* 兼容旧工程；新代码如需诊断 NACK，请使用 Mxc51_lcd_ClearChecked()。 */
    (void)Mxc51_lcd_ClearChecked();
}
