/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/dfu/mcuboot.h>
#include <zephyr/sys/reboot.h>
#include <zephyr/sys/printk.h>
#include "ota_manager.h"
static const struct gpio_dt_spec led=GPIO_DT_SPEC_GET(DT_ALIAS(led0),gpios);
int main(void)
{
    bool trial=!boot_is_img_confirmed();
    printk("Feather OTA lab: blink=%d ms, trial=%d\n",CONFIG_LAB_BLINK_MS,trial);
    int rc=gpio_is_ready_dt(&led) ? gpio_pin_configure_dt(&led,GPIO_OUTPUT_INACTIVE) : -1;
    if(!rc) rc=ota_manager_init();
    if(!rc) {
        /* Minimal health check: successful BLE initialization and LED toggles.
         * No OTA advertisements until the application confirms itself. */
        for(int i=0;i<10;i++) {
            rc=gpio_pin_toggle_dt(&led); if(rc) break;
            k_sleep(K_MSEC(200));
        }
    }
    if(trial && (rc || IS_ENABLED(CONFIG_LAB_FORCE_ROLLBACK))) {
        printk("Trial failed; reboot without confirm\n"); k_sleep(K_MSEC(250)); sys_reboot(SYS_REBOOT_COLD);
    }
    if(rc) { printk("Initialization error: %d\n",rc); return rc; }
    if(trial) {
        rc=boot_write_img_confirmed();
        if(rc) { printk("Confirm failed: %d\n",rc); sys_reboot(SYS_REBOOT_COLD); return rc; }
        printk("Image confirmed\n");
    }
    rc=ota_manager_start(); if(rc) return rc;
    for(;;) { gpio_pin_toggle_dt(&led); k_sleep(K_MSEC(CONFIG_LAB_BLINK_MS)); }
    return 0;
}
