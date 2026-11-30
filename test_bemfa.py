# test_bemfa.py
# ---------------------------------------------------------------
# 4G + MQTT 连通性验证：巴法云上下行
# 运行方式：Thonny 打开 → F5
# 注意：运行前把 CLIENT_ID 换成你自己的 32 位私钥
# ---------------------------------------------------------------
import time
from quectel import Network
from umqtt.simple import MQTTClient

# ---------- 1. 配置 ----------
HOST      = "bemfa.com"
PORT      = 9501
CLIENT_ID = "PUT_YOUR_32_BYTE_PRIVATE_KEY_HERE"
USERNAME  = ""
PASSWORD  = ""
TOPIC     = "dorm101"
INTERVAL  = 10            # 上报间隔（秒）

# ---------- 2. 传感器（PZEM 到货后替换这一块） ----------
class FakeMeter:
    """假传感器：固定值，用于在硬件到货前跑通业务链路"""
    def read(self):
        return {"v": 220.1, "i": 0.45, "p": 99.0, "e": 1.23, "sw": 1}

meter = FakeMeter()

# ---------- 3. 网络 ----------
def net_up():
    net = Network()
    net.init()
    net.attach()
    print("net ok")

# ---------- 4. MQTT ----------
c = None

def on_msg(topic, msg):
    print("下行:", msg)
    # MQTT 会把消息回显给自己，遥测数据以 { 开头，直接忽略
    if msg.startswith(b"{"):
        return
    if msg == b"on":
        print("  -> 开")
    elif msg == b"off":
        print("  -> 关")

def mqtt_connect():
    global c
    c = MQTTClient(CLIENT_ID, HOST, port=PORT,
                   user=USERNAME, password=PASSWORD, keepalive=60)
    c.set_callback(on_msg)
    c.connect()
    c.subscribe(TOPIC.encode())
    print("mqtt ok")

def safe_publish(payload):
    """发布失败时自动重连一次"""
    global c
    try:
        c.publish(TOPIC.encode(), payload.encode())
        return True
    except OSError as e:
        print("publish 失败:", e)
        try:
            c.disconnect()
        except Exception:
            pass
        time.sleep(3)
        try:
            mqtt_connect()
            return True
        except Exception as e2:
            print("重连失败:", e2)
            return False

# ---------- 5. 主流程 ----------
net_up()
mqtt_connect()

n = 0
while True:
    d = meter.read()
    payload = '{"v":%.1f,"i":%.3f,"p":%.1f,"e":%.3f,"sw":%d}' % (
        d["v"], d["i"], d["p"], d["e"] + n * 0.0001, d["sw"])
    if safe_publish(payload):
        print("up", n, payload)
    n += 1
    for _ in range(INTERVAL):
        try:
            c.check_msg()
        except OSError as e:
            print("收包异常:", e)
        time.sleep(1)
