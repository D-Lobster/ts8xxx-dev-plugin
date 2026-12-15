/*
 * MXA1629 段码 LCD 底层驱动。
 * 由 JX122129 / JX122122 的 mxa1629_driver.c 抽取：保留 SCK/SDIO 时序、
 * 寄存器初始化、清屏、通用寄存器写；去掉产品显示内容/模式/电池/闪烁。
 */
#include "mxa1629.h"
#include "ts800x_ll_gpio.h"

#define MXA1629_SCK_LOW()  ts800x_LL_Gpio_Set_Output(MXA1629_SCK_PIN, LOW)
#define MXA1629_SCK_HIGH() ts800x_LL_Gpio_Set_Output(MXA1629_SCK_PIN, HIGH)
#define MXA1629_SDIO_LOW()  ts800x_LL_Gpio_Set_Output(MXA1629_SDIO_PIN, LOW)
#define MXA1629_SDIO_HIGH() ts800x_LL_Gpio_Set_Output(MXA1629_SDIO_PIN, HIGH)

/* 源工程的 GPIO 延时（tclk >= 400ns）；如时钟/优化变化请重新核对。 */
static void mxa1629_delay_us(uint16_t us)
{
    volatile uint16_t i;
    for (i = 0; i < (uint16_t)(us * 6u); i++) {
        ;
    }
}
#define MXA1629_DELAY_US() mxa1629_delay_us(2u)

static void mxa1629_gpio_init(void)
{
    ts800x_LL_Gpio_Init(MXA1629_SCK_PIN, TS_GPIO_MODE_OUTPUT_PP, TS_GPIO_DRIVE_STRENTH3);
    ts800x_LL_Gpio_Init(MXA1629_SDIO_PIN, TS_GPIO_MODE_OUTPUT_PP, TS_GPIO_DRIVE_STRENTH3);
    MXA1629_SCK_LOW();
    MXA1629_SDIO_LOW();
}

static void mxa1629_write_bit(uint8_t bit)
{
    if (bit)
        MXA1629_SDIO_HIGH();
    else
        MXA1629_SDIO_LOW();
    MXA1629_DELAY_US();
    MXA1629_SCK_HIGH();
    MXA1629_DELAY_US();
    MXA1629_SCK_LOW();
    MXA1629_DELAY_US();
}

/* 时序复位：SCK 低，SDIO 产生 10 个脉冲。 */
static void mxa1629_bus_reset(void)
{
    MXA1629_SCK_LOW();
    MXA1629_SDIO_LOW();
    for (uint8_t i = 0; i < 10u; i++) {
        MXA1629_SDIO_HIGH();
        MXA1629_DELAY_US();
        MXA1629_SDIO_LOW();
        MXA1629_DELAY_US();
    }
}

void MXA1629_WriteRegs(uint8_t reg, const uint8_t *data, uint8_t len)
{
    uint8_t addr = (uint8_t)(reg << 1);

    if ((data == 0) || (len == 0u))
        return;

    mxa1629_bus_reset();
    /* 7 位寄存器地址 + 0 */
    for (uint8_t i = 0; i < 8u; i++)
        mxa1629_write_bit((uint8_t)((addr >> (7u - i)) & 0x01u));

    for (uint8_t i = 0; i < len; i++) {
        for (uint8_t j = 0; j < 8u; j++)
            mxa1629_write_bit((uint8_t)((data[i] >> (7u - j)) & 0x01u));
    }
    MXA1629_SCK_LOW();
}

void MXA1629_WriteReg(uint8_t reg, uint8_t data)
{
    MXA1629_WriteRegs(reg, &data, 1u);
}

static void mxa1629_lcd_init(void)
{
    static const uint8_t zero[MXA1629_PHYS_SEG_NUM] = {0};

    mxa1629_gpio_init();
    /* 这些固定值/位顺序是 MXA1629 上电要求，不能省略（尤其 CON5/CON6=0xFF、CON4.bit3=1） */
    MXA1629_WriteReg(MXA1629_REG_LCDCON5, MXA1629_LCDCON5_INIT);
    MXA1629_WriteReg(MXA1629_REG_LCDCON6, MXA1629_LCDCON6_INIT);
    MXA1629_WriteReg(MXA1629_REG_LCDCON4,
                     (uint8_t)(MXA1629_FCTS(MXA1629_CFG_FCTS) | MXA1629_FCTS_REQUIRED));
    MXA1629_WriteReg(MXA1629_REG_LCDCON2, (uint8_t)MXA1629_LCDVOL(MXA1629_CFG_LCDVOL));
    MXA1629_WriteReg(MXA1629_REG_LCDCON3, (uint8_t)MXA1629_LCD_CNT(MXA1629_CFG_LCD_CNT));
    MXA1629_WriteReg(MXA1629_REG_LCDPWR, (uint8_t)MXA1629_VLCD_SW_VDD);
    MXA1629_WriteReg(MXA1629_REG_LCDCON1,
                     (uint8_t)(MXA1629_LCDEN | MXA1629_CFG_BIAS | MXA1629_CFG_DUTY |
                               MXA1629_LCDBL_ON));
    MXA1629_WriteRegs(MXA1629_REG_LCDDATA0, zero, MXA1629_PHYS_SEG_NUM);
}

void MXA1629_Init(void)
{
    mxa1629_lcd_init();
}

void MXA1629_DeInit(void)
{
    MXA1629_SCK_LOW();
    MXA1629_SDIO_LOW();
}

void MXA1629_Clear(void)
{
    static const uint8_t zero[MXA1629_PHYS_SEG_NUM] = {0};
    MXA1629_WriteRegs(MXA1629_REG_LCDDATA0, zero, MXA1629_PHYS_SEG_NUM);
}

void MXA1629_WriteDisplayRam(const uint8_t *phys_data, uint8_t len)
{
    if (phys_data == 0)
        return;
    if (len > MXA1629_PHYS_SEG_NUM)
        len = MXA1629_PHYS_SEG_NUM;
    MXA1629_WriteRegs(MXA1629_REG_LCDDATA0, phys_data, len);
}
