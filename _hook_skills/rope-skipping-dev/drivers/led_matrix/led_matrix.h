#ifndef LED_MATRIX_H
#define LED_MATRIX_H

#include <stdint.h>
#include "ts800x_ll_gpio.h"

#ifdef __cplusplus
extern "C" {
#endif

/*
 * 7 线 charlieplex 数码管/LED 矩阵直驱（无驱动芯片）。
 * 源工程：JX122123/seg_rope_skipping/APP/modules/led_driver.c（同一类型见 JX122125/127、CMLY102 等）。
 *
 * 板级配置：
 * - 7 个引脚默认取 JX122123（P_LED1..7 = GPIO4,5,6,7,3,11,12）；
 * - 引脚到 COM/段 的扫描映射在本文件 switch 中，是“面板+PCB”强相关代码。
 *   换板/换显示时要按实际电路重写映射，不能只改引脚宏。
 */
#ifndef LED_MATRIX_PIN1
#define LED_MATRIX_PIN1 TS_GPIO_PIN4
#endif
#ifndef LED_MATRIX_PIN2
#define LED_MATRIX_PIN2 TS_GPIO_PIN5
#endif
#ifndef LED_MATRIX_PIN3
#define LED_MATRIX_PIN3 TS_GPIO_PIN6
#endif
#ifndef LED_MATRIX_PIN4
#define LED_MATRIX_PIN4 TS_GPIO_PIN7
#endif
#ifndef LED_MATRIX_PIN5
#define LED_MATRIX_PIN5 TS_GPIO_PIN3
#endif
#ifndef LED_MATRIX_PIN6
#define LED_MATRIX_PIN6 TS_GPIO_PIN11
#endif
#ifndef LED_MATRIX_PIN7
#define LED_MATRIX_PIN7 TS_GPIO_PIN12
#endif

/* 显示缓冲：索引 0..3 为 4 位数字，索引 4 为状态位 */
#define LED_MATRIX_BUF_SIZE 5u
#define LED_MATRIX_DIGIT1 0u
#define LED_MATRIX_DIGIT2 1u
#define LED_MATRIX_DIGIT3 2u
#define LED_MATRIX_DIGIT4 3u
#define LED_MATRIX_STATUS 4u

/* 段码位 */
#define LED_MATRIX_SEG_A 0x01u
#define LED_MATRIX_SEG_B 0x02u
#define LED_MATRIX_SEG_C 0x04u
#define LED_MATRIX_SEG_D 0x08u
#define LED_MATRIX_SEG_E 0x10u
#define LED_MATRIX_SEG_F 0x20u
#define LED_MATRIX_SEG_G 0x40u

/* 状态字位（源 JX122123 定义；具体哪些位有实际 LED 取决于面板） */
#define LED_MATRIX_STATUS_CT  0x01u
#define LED_MATRIX_STATUS_CO  0x02u
#define LED_MATRIX_STATUS_FR  0x04u
#define LED_MATRIX_STATUS_BLE 0x08u
#define LED_MATRIX_STATUS_BAT 0x10u
#define LED_MATRIX_STATUS_TET 0x20u
#define LED_MATRIX_STATUS_DOT 0x40u

/*
 * 缓存并发约定：
 * - LED_Matrix_SetBuffer() 采用序列锁式快照；更新过程中若扫描端被打断，
 *   本次 Refresh 跳过该扫描槽位，下一节拍重试，不读取半帧数据。
 * - SetBuffer 必须只有一个写者；Refresh 必须只有一个周期调用源。
 * - 推荐由定时器 ISR 调用 Refresh；若由 RTOS 任务调用，停机时先停止刷新任务。
 * - 若 SetBuffer 由独立任务调用，停机前也先停止该写入任务，再调用 Enable(0)/DeInit。
 *   这样可避免停机流程与刷新或缓存写入任务并发访问 GPIO/缓存。
 */
void LED_Matrix_Init(void);
void LED_Matrix_DeInit(void);
void LED_Matrix_Enable(uint8_t enable);
void LED_Matrix_SetBuffer(const uint8_t seg[LED_MATRIX_BUF_SIZE]);

/* 每 2ms（或按面板要求的扫描节拍）调用一次；同一时刻只能有一个调用源。 */
void LED_Matrix_Refresh(void);

#ifdef __cplusplus
}
#endif

#endif /* LED_MATRIX_H */
