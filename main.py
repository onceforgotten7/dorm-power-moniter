# main.py —— 宿舍远程开关与用电监控系统（主程序）
# PZEM-004T -> STM32(UART2) -> 4G -> 巴法云 MQTT
#
# 运行方式：
#   保存到开发板 /flash/main.py，上电自动运行
#
# 配置：复制 config.example.py 为 config.py，填入巴法云私钥
#       （config.py 已被 .gitignore 排除，不会上传到 GitHub）

import machine, utime
from quectel import Network
from umqtt.simple import MQTTClient

# ---------------- 配置 ----------------
try:
    import config
    HOST      = config.HOST
    PORT      = config.PORT
    CLIENT_ID = config.CLIENT_ID
    TOPIC     = config.TOPIC
    INTERVAL  = getattr(config, "REPORT_SEC", 10)
except ImportError:
    # 没有 config.py 时的占位配置（请勿在此填写真实私钥）
    HOST      = "bemfa.com"
    PORT      = 9501
    CLIENT_ID = "YOUR_BEMFA_PRIVATE_KEY_HERE"
    TOPIC     = "dorm101"
    INTERVAL  = 10

CMD = b'\xF8\x04\x00\x00\x00\x0A\x64\x64'

utime.sleep(3)              # 留 3 秒，方便上电后 Ctrl-C 中断
print("=== dorm-power-monitor boot ===")

uart = machine.UART(2, 9600)     # UART2 = PD5(TX) / PD6(RX)
c = None


def wd(hi, lo):
    return hi * 256 + lo


def read_pzem():
    """读取 PZEM-004T：返回 (电压V, 电流A, 功率W, 电量kWh)，失败返回 None"""
    while uart.any():
        uart.read()
    uart.write(CMD)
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


def on_msg(topic, msg):
    """云端下行命令（目前仅打印，接继电器后可在这里驱动 GPIO）"""
    print("下行:", msg)
    if msg == b"on":
        print("  -> 开")
    elif msg == b"off":
        print("  -> 关")


def net_up():
    net = Network()
    net.init()
    net.attach()
    print("net ok")


def mqtt_up():
    global c
    c = MQTTClient(CLIENT_ID, HOST, port=PORT, user="", password="", keepalive=60)
    c.set_callback(on_msg)
    c.connect()
    c.subscribe(TOPIC.encode())
    print("mqtt ok")


def ensure_online():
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


# ---------------- 启动 ----------------
net_up()
mqtt_up()

n = 0
while True:
    try:
        r = read_pzem()
        if r:
            v, a, w, e = r
            payload = '{"v":%.1f,"i":%.3f,"p":%.1f,"e":%.3f,"sw":1,"n":%d}' % (v, a, w, e, n)
            c.publish(TOPIC.encode(), payload.encode())
            print("up", n, payload)
            n += 1
        else:
            print("pzem 无数据")

        for _ in range(INTERVAL):
            try:
                c.check_msg()
            except Exception:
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
