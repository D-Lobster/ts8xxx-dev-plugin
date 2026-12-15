/*
 * 7 线 charlieplex LED 矩阵直驱。
 * 扫描映射来自 JX122123 的面板；通用部分（缓冲、使能、刷新、DeInit）做了抽取。
 * 这是“不同显示=不同映射”的典型：换玻璃/换板时重写 Refresh() 中的 switch 映射。
 */
#include "led_matrix.h"
#include "ts800x_ll_gpio.h"

#define LED_PIN_INPUT(p) \
    ts800x_LL_Gpio_Init((p), TS_GPIO_MODE_INPUT_FLOATING, TS_GPIO_DRIVE_STRENTH3)
#define LED_PIN_OUT_0(p)                                                           \
    do {                                                                           \
        ts800x_LL_Gpio_Init((p), TS_GPIO_MODE_OUTPUT_PP, TS_GPIO_DRIVE_STRENTH3);   \
        ts800x_LL_Gpio_Output_Clr((p));                                             \
    } while (0)
#define LED_PIN_OUT_1(p)                                                           \
    do {                                                                           \
        ts800x_LL_Gpio_Init((p), TS_GPIO_MODE_OUTPUT_PP, TS_GPIO_DRIVE_STRENTH3);   \
        ts800x_LL_Gpio_Output_Set((p));                                             \
    } while (0)

/*
 * 单写者序列锁：
 * s_seg_seq 为奇数表示写入进行中，为偶数表示缓存稳定。
 * 缓冲区和序列号均使用 volatile，保证 ISR 与主循环之间的实际读写可见。
 */
static volatile uint8_t s_seg[LED_MATRIX_BUF_SIZE];
static volatile uint8_t s_seg_seq = 0u;
static volatile uint8_t s_enabled = 0u;

static void led_matrix_write_buffer(const uint8_t *src)
{
    s_seg_seq++; /* 进入写入区：变为奇数 */
    for (uint8_t i = 0; i < LED_MATRIX_BUF_SIZE; i++)
        s_seg[i] = (src != 0) ? src[i] : 0u;
    s_seg_seq++; /* 离开写入区：恢复偶数 */
}

static uint8_t led_matrix_read_snapshot(uint8_t dst[LED_MATRIX_BUF_SIZE])
{
    uint8_t seq_before = s_seg_seq;

    if ((seq_before & 0x01u) != 0u)
        return 0u; /* 写者尚未完成，本扫描槽位稍后重试 */

    for (uint8_t i = 0; i < LED_MATRIX_BUF_SIZE; i++)
        dst[i] = s_seg[i];

    uint8_t seq_after = s_seg_seq;
    if ((seq_after & 0x01u) != 0u || seq_before != seq_after)
        return 0u; /* 读取期间缓存发生变化，丢弃不完整快照 */

    return 1u;
}

void LED_Matrix_Init(void)
{
    s_enabled = 0u;
    led_matrix_write_buffer(0);

    LED_PIN_INPUT(LED_MATRIX_PIN1);
    LED_PIN_INPUT(LED_MATRIX_PIN2);
    LED_PIN_INPUT(LED_MATRIX_PIN3);
    LED_PIN_INPUT(LED_MATRIX_PIN4);
    LED_PIN_INPUT(LED_MATRIX_PIN5);
    LED_PIN_INPUT(LED_MATRIX_PIN6);
    LED_PIN_INPUT(LED_MATRIX_PIN7);

    s_enabled = 1u;
}

void LED_Matrix_DeInit(void)
{
    s_enabled = 0u; /* 先禁止后续扫描访问 GPIO */
    LED_PIN_OUT_0(LED_MATRIX_PIN1);
    LED_PIN_OUT_0(LED_MATRIX_PIN2);
    LED_PIN_OUT_0(LED_MATRIX_PIN3);
    LED_PIN_OUT_0(LED_MATRIX_PIN4);
    LED_PIN_OUT_0(LED_MATRIX_PIN5);
    LED_PIN_OUT_0(LED_MATRIX_PIN6);
    LED_PIN_OUT_0(LED_MATRIX_PIN7);
    led_matrix_write_buffer(0);
}

void LED_Matrix_Enable(uint8_t enable)
{
    if (enable != 0u) {
        s_enabled = 1u;
    } else {
        s_enabled = 0u; /* 先禁止扫描，再将引脚置为安全电平 */
        LED_PIN_OUT_0(LED_MATRIX_PIN1);
        LED_PIN_OUT_0(LED_MATRIX_PIN2);
        LED_PIN_OUT_0(LED_MATRIX_PIN3);
        LED_PIN_OUT_0(LED_MATRIX_PIN4);
        LED_PIN_OUT_0(LED_MATRIX_PIN5);
        LED_PIN_OUT_0(LED_MATRIX_PIN6);
        LED_PIN_OUT_0(LED_MATRIX_PIN7);
    }
}

void LED_Matrix_SetBuffer(const uint8_t seg[LED_MATRIX_BUF_SIZE])
{
    if (seg == 0)
        return;
    led_matrix_write_buffer(seg);
}

void LED_Matrix_Refresh(void)
{
    static uint8_t current_com = 0;
    uint8_t seg_buff[LED_MATRIX_BUF_SIZE];

    if (!s_enabled)
        return;

    if (!led_matrix_read_snapshot(seg_buff))
        return; /* 保持 current_com 不变，下一个扫描节拍重试 */

    /* 先关闭上一次 COM（拉低），再全部释放为高阻 */
    switch (current_com) {
    case 0: LED_PIN_OUT_0(LED_MATRIX_PIN7); break;
    case 1: LED_PIN_OUT_0(LED_MATRIX_PIN1); break;
    case 2: LED_PIN_OUT_0(LED_MATRIX_PIN2); break;
    case 3: LED_PIN_OUT_0(LED_MATRIX_PIN3); break;
    case 4: LED_PIN_OUT_0(LED_MATRIX_PIN4); break;
    case 5: LED_PIN_OUT_0(LED_MATRIX_PIN5); break;
    case 6: LED_PIN_OUT_0(LED_MATRIX_PIN6); break;
    default: current_com = 0; break;
    }

    LED_PIN_INPUT(LED_MATRIX_PIN1);
    LED_PIN_INPUT(LED_MATRIX_PIN2);
    LED_PIN_INPUT(LED_MATRIX_PIN3);
    LED_PIN_INPUT(LED_MATRIX_PIN4);
    LED_PIN_INPUT(LED_MATRIX_PIN5);
    LED_PIN_INPUT(LED_MATRIX_PIN6);
    LED_PIN_INPUT(LED_MATRIX_PIN7);

    /* 面板扫描映射（JX122123）：当前 COM 拉高，承载该 COM 的段脚拉低。 */
    switch (current_com) {
    case 0:
        if (seg_buff[LED_MATRIX_DIGIT1] & LED_MATRIX_SEG_A) LED_PIN_OUT_0(LED_MATRIX_PIN2);
        if (seg_buff[LED_MATRIX_DIGIT1] & LED_MATRIX_SEG_B) LED_PIN_OUT_0(LED_MATRIX_PIN3);
        if (seg_buff[LED_MATRIX_DIGIT1] & LED_MATRIX_SEG_C) LED_PIN_OUT_0(LED_MATRIX_PIN4);
        if (seg_buff[LED_MATRIX_DIGIT1] & LED_MATRIX_SEG_D) LED_PIN_OUT_0(LED_MATRIX_PIN5);
        if (seg_buff[LED_MATRIX_DIGIT4] & LED_MATRIX_SEG_A) LED_PIN_OUT_0(LED_MATRIX_PIN6);
        if (seg_buff[LED_MATRIX_STATUS] & LED_MATRIX_STATUS_DOT) LED_PIN_OUT_0(LED_MATRIX_PIN7);
        LED_PIN_OUT_1(LED_MATRIX_PIN1);
        break;
    case 1:
        if (seg_buff[LED_MATRIX_DIGIT1] & LED_MATRIX_SEG_E) LED_PIN_OUT_0(LED_MATRIX_PIN1);
        if (seg_buff[LED_MATRIX_DIGIT1] & LED_MATRIX_SEG_F) LED_PIN_OUT_0(LED_MATRIX_PIN3);
        if (seg_buff[LED_MATRIX_DIGIT1] & LED_MATRIX_SEG_G) LED_PIN_OUT_0(LED_MATRIX_PIN4);
        if (seg_buff[LED_MATRIX_DIGIT4] & LED_MATRIX_SEG_B) LED_PIN_OUT_0(LED_MATRIX_PIN6);
        if (seg_buff[LED_MATRIX_STATUS] & LED_MATRIX_STATUS_FR) LED_PIN_OUT_0(LED_MATRIX_PIN7);
        LED_PIN_OUT_1(LED_MATRIX_PIN2);
        break;
    case 2:
        if (seg_buff[LED_MATRIX_DIGIT2] & LED_MATRIX_SEG_A) LED_PIN_OUT_0(LED_MATRIX_PIN1);
        if (seg_buff[LED_MATRIX_DIGIT2] & LED_MATRIX_SEG_B) LED_PIN_OUT_0(LED_MATRIX_PIN2);
        if (seg_buff[LED_MATRIX_DIGIT2] & LED_MATRIX_SEG_C) LED_PIN_OUT_0(LED_MATRIX_PIN4);
        if (seg_buff[LED_MATRIX_DIGIT2] & LED_MATRIX_SEG_D) LED_PIN_OUT_0(LED_MATRIX_PIN5);
        if (seg_buff[LED_MATRIX_DIGIT4] & LED_MATRIX_SEG_C) LED_PIN_OUT_0(LED_MATRIX_PIN6);
        if (seg_buff[LED_MATRIX_STATUS] & LED_MATRIX_STATUS_CT) LED_PIN_OUT_0(LED_MATRIX_PIN7);
        LED_PIN_OUT_1(LED_MATRIX_PIN3);
        break;
    case 3:
        if (seg_buff[LED_MATRIX_DIGIT2] & LED_MATRIX_SEG_E) LED_PIN_OUT_0(LED_MATRIX_PIN1);
        if (seg_buff[LED_MATRIX_DIGIT2] & LED_MATRIX_SEG_F) LED_PIN_OUT_0(LED_MATRIX_PIN2);
        if (seg_buff[LED_MATRIX_DIGIT2] & LED_MATRIX_SEG_G) LED_PIN_OUT_0(LED_MATRIX_PIN3);
        if (seg_buff[LED_MATRIX_DIGIT4] & LED_MATRIX_SEG_D) LED_PIN_OUT_0(LED_MATRIX_PIN6);
        if (seg_buff[LED_MATRIX_STATUS] & LED_MATRIX_STATUS_CO) LED_PIN_OUT_0(LED_MATRIX_PIN7);
        LED_PIN_OUT_1(LED_MATRIX_PIN4);
        break;
    case 4:
        if (seg_buff[LED_MATRIX_DIGIT3] & LED_MATRIX_SEG_A) LED_PIN_OUT_0(LED_MATRIX_PIN1);
        if (seg_buff[LED_MATRIX_DIGIT3] & LED_MATRIX_SEG_B) LED_PIN_OUT_0(LED_MATRIX_PIN2);
        if (seg_buff[LED_MATRIX_DIGIT3] & LED_MATRIX_SEG_C) LED_PIN_OUT_0(LED_MATRIX_PIN3);
        if (seg_buff[LED_MATRIX_DIGIT3] & LED_MATRIX_SEG_D) LED_PIN_OUT_0(LED_MATRIX_PIN4);
        if (seg_buff[LED_MATRIX_DIGIT4] & LED_MATRIX_SEG_E) LED_PIN_OUT_0(LED_MATRIX_PIN6);
        LED_PIN_OUT_1(LED_MATRIX_PIN5);
        break;
    case 5:
        if (seg_buff[LED_MATRIX_DIGIT3] & LED_MATRIX_SEG_E) LED_PIN_OUT_0(LED_MATRIX_PIN1);
        if (seg_buff[LED_MATRIX_DIGIT3] & LED_MATRIX_SEG_F) LED_PIN_OUT_0(LED_MATRIX_PIN2);
        if (seg_buff[LED_MATRIX_DIGIT3] & LED_MATRIX_SEG_G) LED_PIN_OUT_0(LED_MATRIX_PIN3);
        if (seg_buff[LED_MATRIX_DIGIT4] & LED_MATRIX_SEG_G) LED_PIN_OUT_0(LED_MATRIX_PIN4);
        if (seg_buff[LED_MATRIX_DIGIT4] & LED_MATRIX_SEG_F) LED_PIN_OUT_0(LED_MATRIX_PIN5);
        LED_PIN_OUT_1(LED_MATRIX_PIN6);
        break;
    case 6:
        if (seg_buff[LED_MATRIX_STATUS] & LED_MATRIX_STATUS_BLE) LED_PIN_OUT_0(LED_MATRIX_PIN3);
        LED_PIN_OUT_1(LED_MATRIX_PIN7);
        break;
    default:
        break;
    }

    current_com++;
    if (current_com >= 7u)
        current_com = 0;
}
