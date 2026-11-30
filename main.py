# main.py —— 宿舍用电监测与远程开关
# PZEM-004T(UART2) -> STM32F413 -> 4G(EC200U) -> 巴法云 MQTT
#
# 部署：保存到开发板 /flash/main.py，上电自动运行
# 配置：/flash/config.py 里填巴法云私钥（参考 config.example.py）

import machine, utime
from quectel import Network
from umqtt.simple import MQTTClient

# ==================== 配置 ====================
try:
    import config
    HOST      = config.HOST
    PORT      = config.PORT
    CLIENT_ID = config.CLIENT_ID
    TOPIC     = config.TOPIC
    INTERVAL  = getattr(config, "REPORT_SEC", 10)
except ImportError:
    # 没有 config.py 时的占位值（不要在这里填真实私钥）
    HOST      = "bemfa.com"
    PORT      = 9501
    CLIENT_ID = "YOUR_BEMFA_PRIVATE_KEY_HERE"
    TOPIC     = "dorm101"
    INTERVAL  = 10

RELAY_PIN     = 'D3'       # 继电器 IN 接的板子引脚，按实际改
HIGH_TRIGGER  = True       # 高电平触发填 True，低电平触发填 False
POWER_LIMIT_W = 800        # 超功率阈值（瓦）
LIMIT_HITS    = 2          # 连续几次超阈值后自动断电（每次间隔 INTERVAL 秒）

PZEM_CMD = b'\xF8\x04\x00\x00\x00\x0A\x64\x64'

# ==================== 初始化 ====================
utime.sleep(3)                      # 留 3 秒，方便上电后 Ctrl-C 中断
print("=== dorm-power-monitor boot ===")

uart  = machine.UART(2, 9600)       # UART2 = PD5(TX) / PD6(RX)
relay = machine.Pin(RELAY_PIN, machine.Pin.OUT)

sw_state = False                    # 逻辑开关状态（不是引脚电平）
hits     = 0                        # 连续超功率计数
c        = None


def apply_relay():
    """把 sw_state 输出到引脚，自动处理触发极性"""
    lv = 1 if HIGH_TRIGGER else 0
    relay.value(lv if sw_state else (1 - lv))


def set_switch(on):
    global sw_state
    sw_state = bool(on)
    apply_relay()
    print("  -> 继电器", "吸合" if sw_state else "断开")


apply_relay()                       # 上电默认断开，安全
print("relay pin:", RELAY_PIN, "high_trigger:", HIGH_TRIGGER)


# ==================== PZEM ====================
def wd(hi, lo):
    return hi * 256 + lo


def read_pzem():
    """读一次 PZEM，返回 (电压V, 电流A, 功率W, 电量kWh)，失败返回 None"""
    while uart.any():
        uart.read()
    uart.write(PZEM_CMD)
    utime.sleep_ms(300)
    if uart.any() < 25:
        return None
    d = uart.read()
    if d[0] != 0xF8:
        return None
    p = d[3:23]
    v = wd(p[0], p[1]) / 10.0
    i = (wd(p[4], p[5]) * 65536 + wd(p[2], p[3])) / 1000.0
    w = (wd(p[8], p[9]) * 65536 + wd(p[6], p[7])) / 10.0
    e = (wd(p[12], p[13]) * 65536 + wd(p[10], p[11])) / 1000.0
    return (v, i, w, e)


# ==================== 通信 ====================
def on_msg(topic, msg):
    """云端下行：on 通电，off 断电"""
    print("下行:", msg)
    if msg == b"on":
        set_switch(True)
    elif msg == b"off":
        set_switch(False)


def net_up():
    net = Network()
    net.init()
    net.attach()
    print("net ok")


def mqtt_up():
    global c
    c = MQTTClient(CLIENT_ID, HOST, port=PORT, user="", password="", keepalive=60)
    c.set_callback(on_msg)          # 必须在 connect 之前
    c.connect()
    c.subscribe(TOPIC.encode())
    print("mqtt ok")


def ensure_online():
    """心跳检测，断了就重连"""
    global c
    try:
        c.ping()
        return True
    except Exception as e:
        print("连接异常:", e)
        try:
            mqtt_up()
            return True
        except Exception as e2:
            print("重连失败:", e2)
            return False


# ==================== 启动 ====================
net_up()
mqtt_up()
print("=== 开始上报，Ctrl-C 停止 ===")

n = 0
while True:
    try:
        r = read_pzem()

        if r:
            v, a, w, e = r

            # 超功率保护：连续 LIMIT_HITS 次超阈值就断电
            if w > POWER_LIMIT_W:
                hits += 1
                print("超功率 %d/%d: %.1f W" % (hits, LIMIT_HITS, w))
                if hits >= LIMIT_HITS:
                    set_switch(False)
                    print("  !! 已自动断电")
                    hits = 0
            else:
                hits = 0

            payload = '{"v":%.1f,"i":%.3f,"p":%.1f,"e":%.3f,"sw":%d,"n":%d}' % (
                v, a, w, e, 1 if sw_state else 0, n)
            c.publish(TOPIC.encode(), payload.encode())
            print("up", n, payload)
            n += 1
        else:
            print("pzem 无数据")

        # 每 INTERVAL 秒内，每秒查一次下行
        for _ in range(INTERVAL):
            try:
                c.check_msg()
            except Exception as e:
                print("收包异常:", e)
                ensure_online()
                break
            utime.sleep(1)

    except OSError as e:
        print("网络错误:", e)
        ensure_online()
        utime.sleep(3)
    except Exception as e:
        print("其他错误:", e)
        utime.sleep(3)
