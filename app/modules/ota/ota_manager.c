/* SPDX-License-Identifier: Apache-2.0 */
#include <errno.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/hci.h>
#include <zephyr/bluetooth/uuid.h>
#include <zephyr/logging/log.h>
#include <zephyr/mgmt/mcumgr/mgmt/callbacks.h>
#include <zephyr/sys/util.h>
#include "ota_manager.h"
LOG_MODULE_REGISTER(ota_manager, LOG_LEVEL_INF);
#define AUTH_MS 30000U /* lab: human can enter serial passkey */
#define IDLE_MS 20000U
#define SESSION_MS 300000U
#define COOLDOWN_MS 30000U
#define SMP_UUID BT_UUID_128_ENCODE(0x8d53dc1d,0x1db7,0x4cd3,0x868b,0x8a527460aa84)
static const struct bt_data normal_ad[] = {
    BT_DATA_BYTES(BT_DATA_FLAGS, BT_LE_AD_GENERAL | BT_LE_AD_NO_BREDR),
    BT_DATA(BT_DATA_NAME_COMPLETE, "Feather-S3-Normal", sizeof("Feather-S3-Normal")-1),
};
static const struct bt_data ota_ad[] = {
    BT_DATA_BYTES(BT_DATA_FLAGS, BT_LE_AD_GENERAL | BT_LE_AD_NO_BREDR),
    BT_DATA_BYTES(BT_DATA_UUID128_ALL, SMP_UUID),
    BT_DATA(BT_DATA_NAME_SHORTENED, "S3-OTA", 6),
};
/* Legacy advertising: 1 s normal; 100 ms between events in the short burst.
 * Only the controller listens for connection requests after connectable PDUs. */
static const struct bt_le_adv_param normal_param = BT_LE_ADV_PARAM_INIT(0,1600,1600,NULL);
static const struct bt_le_adv_param ota_param = BT_LE_ADV_PARAM_INIT(BT_LE_ADV_OPT_CONN,160,160,NULL);
K_MUTEX_DEFINE(conn_lock);
K_SEM_DEFINE(wakeup,0,1);
static struct bt_conn *peer;
static atomic_t secure_link, last_activity, opened, cooldown_until;
static bool ready;
static uint32_t now_ms(void) { return k_uptime_get_32(); }
static uint32_t elapsed(atomic_t *v) { return now_ms()-(uint32_t)atomic_get(v); }
static struct bt_conn *peer_ref(void)
{
    struct bt_conn *c;
    k_mutex_lock(&conn_lock,K_FOREVER);
    c = peer ? bt_conn_ref(peer) : NULL;
    k_mutex_unlock(&conn_lock);
    return c;
}
static void connected(struct bt_conn *c,uint8_t err)
{
    if (err) { LOG_WRN("Connect failed: %u",err); return; }
    k_mutex_lock(&conn_lock,K_FOREVER);
    if (peer) { k_mutex_unlock(&conn_lock); (void)bt_conn_disconnect(c,BT_HCI_ERR_REMOTE_USER_TERM_CONN); return; }
    atomic_set(&secure_link,0);
    atomic_set(&opened,now_ms()); atomic_set(&last_activity,now_ms());
    peer=bt_conn_ref(c);
    k_mutex_unlock(&conn_lock);
    k_sem_give(&wakeup);
    LOG_INF("Connected; requesting authenticated encryption");
    int rc=bt_conn_set_security(c,BT_SECURITY_L3);
    if(rc) { LOG_WRN("Security request: %d",rc); (void)bt_conn_disconnect(c,BT_HCI_ERR_AUTH_FAIL); }
}
static void disconnected(struct bt_conn *c,uint8_t reason)
{
    k_mutex_lock(&conn_lock,K_FOREVER);
    if(peer==c) {
        if(!atomic_get(&secure_link)) atomic_set(&cooldown_until,now_ms()+COOLDOWN_MS);
        bt_conn_unref(peer); peer=NULL; atomic_set(&secure_link,0);
    }
    k_mutex_unlock(&conn_lock);
    k_sem_give(&wakeup);
    LOG_INF("Disconnected: 0x%02x",reason);
}
static void security_changed(struct bt_conn *c,bt_security_t level,enum bt_security_err err)
{
    if(err || level<BT_SECURITY_L3) {
        LOG_WRN("Authentication failed: %d",err);
        (void)bt_conn_disconnect(c,BT_HCI_ERR_AUTH_FAIL); return;
    }
    k_mutex_lock(&conn_lock,K_FOREVER);
    if(peer==c) { atomic_set(&secure_link,1); atomic_set(&last_activity,now_ms()); }
    k_mutex_unlock(&conn_lock);
    k_sem_give(&wakeup);
    LOG_INF("Authenticated link");
}
BT_CONN_CB_DEFINE(ota_conn_callbacks)={.connected=connected,.disconnected=disconnected,.security_changed=security_changed};
static void passkey_display(struct bt_conn *c,unsigned int key)
{
    ARG_UNUSED(c);
    /* Lab provisioning only: never expose this console in production. */
    printk("OTA pairing passkey: %06u\n",key);
}
static void auth_cancel(struct bt_conn *c) { ARG_UNUSED(c); LOG_WRN("Pairing cancelled"); }
static const struct bt_conn_auth_cb auth_cb={.passkey_display=passkey_display,.cancel=auth_cancel};
static enum mgmt_cb_return command_hook(uint32_t event,enum mgmt_cb_return prev,int32_t *rc,
        uint16_t *group,bool *abort_more,void *data,size_t size)
{
    ARG_UNUSED(event); ARG_UNUSED(group); ARG_UNUSED(abort_more); ARG_UNUSED(data); ARG_UNUSED(size);
    if(prev!=MGMT_CB_OK) return prev;
    if(!atomic_get(&secure_link)) { *rc=MGMT_ERR_EACCESSDENIED; return MGMT_CB_ERROR_RC; }
    atomic_set(&last_activity,now_ms());
    return MGMT_CB_OK;
}
static struct mgmt_callback activity_cb={.callback=command_hook,.event_id=MGMT_EVT_OP_CMD_RECV};
static int start_adv(bool connectable)
{
    int rc=bt_le_adv_stop();
    if(rc && rc!=-EALREADY) return rc;
    struct bt_conn *c=peer_ref();
    if(c) { bt_conn_unref(c); return -EBUSY; }
    if(connectable) return bt_le_adv_start(&ota_param,ota_ad,ARRAY_SIZE(ota_ad),NULL,0);
    return bt_le_adv_start(&normal_param,normal_ad,ARRAY_SIZE(normal_ad),NULL,0);
}
static void ota_thread(void *a,void *b,void *c)
{
    ARG_UNUSED(a); ARG_UNUSED(b); ARG_UNUSED(c);
    uint32_t next=now_ms();
    bool normal=false,burst=false;
    uint32_t burst_start=0;
    for(;;) {
        struct bt_conn *conn=peer_ref();
        if(conn) {
            normal=false; burst=false;
            bool secure=atomic_get(&secure_link);
            if((!secure && elapsed(&opened)>=AUTH_MS) ||
               (secure && elapsed(&last_activity)>=IDLE_MS) || elapsed(&opened)>=SESSION_MS) {
                (void)bt_conn_disconnect(conn,BT_HCI_ERR_REMOTE_USER_TERM_CONN);
            }
            bt_conn_unref(conn);
            next=now_ms()+CONFIG_LAB_OTA_PERIOD_MS;
            (void)k_sem_take(&wakeup,K_MSEC(250)); continue;
        }
        uint32_t now=now_ms();
        if(burst && now-burst_start>=CONFIG_LAB_OTA_WINDOW_MS) {
            (void)bt_le_adv_stop(); burst=false; normal=false;
        }
        if(!burst && (int32_t)(now-next)>=0 && (int32_t)(now-(uint32_t)atomic_get(&cooldown_until))>=0) {
            int rc=start_adv(true);
            normal=false; next=now+CONFIG_LAB_OTA_PERIOD_MS;
            if(!rc) { burst=true; burst_start=now_ms(); }
            else LOG_WRN("Connectable advertising: %d",rc);
        }
        if(!burst && !normal) {
            int rc=start_adv(false);
            if(!rc) normal=true;
            else if(rc!=-EBUSY) LOG_WRN("Normal advertising: %d",rc);
        }
        /* Sleep until the next scheduled change or a connection callback.
         * Avoid periodic CPU polling while normal advertising is running. */
        now=now_ms();
        int32_t wait;
        if(burst) wait=(int32_t)(burst_start+CONFIG_LAB_OTA_WINDOW_MS-now);
        else if(!normal) wait=100;
        else {
            int32_t until_next=(int32_t)(next-now);
            int32_t until_cooldown=(int32_t)((uint32_t)atomic_get(&cooldown_until)-now);
            wait=MAX(until_next,until_cooldown);
        }
        (void)k_sem_take(&wakeup,K_MSEC(MAX(wait,1)));
    }
}
K_THREAD_STACK_DEFINE(ota_stack,3072);
static struct k_thread ota_worker;
int ota_manager_init(void)
{
    int rc=bt_enable(NULL);
    if(rc) return rc;
    bt_set_bondable(false); /* Lab sessions use fresh passkeys, no persistent bond. */
    rc=bt_conn_auth_cb_register(&auth_cb);
    if(rc) return rc;
    mgmt_callback_register(&activity_cb);
    ready=true; return 0;
}
int ota_manager_start(void)
{
    if(!ready) return -EIO;
    atomic_set(&cooldown_until,now_ms());
    k_thread_create(&ota_worker,ota_stack,K_THREAD_STACK_SIZEOF(ota_stack),ota_thread,NULL,NULL,NULL,5,0,K_NO_WAIT);
    return 0;
}
