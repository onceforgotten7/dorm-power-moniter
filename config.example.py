# config.example.py
# ---------------------------------------------------------------
# 复制此文件为 config.py，并填入真实值。
# config.py 已被 .gitignore 排除，不会上传到 GitHub。
# ---------------------------------------------------------------

# --- MQTT / 巴法云 ---
HOST      = "bemfa.com"
PORT      = 9501
CLIENT_ID = "PUT_YOUR_32_BYTE_PRIVATE_KEY_HERE"   # 巴法云控制台首页的「私钥」
USERNAME  = ""
PASSWORD  = ""
TOPIC     = "dorm101"                              # 巴法云设备主题名

# --- 业务参数 ---
ROOM          = "101"          # 宿舍房间号
REPORT_SEC    = 10             # 上报间隔（秒）
POWER_LIMIT_W = 800            # 超功率阈值（瓦）
LIMIT_HOLD_S  = 3              # 持续多少秒判定为违规电器
PRICE_PER_KWH = 0.6            # 电费单价（元/度）
