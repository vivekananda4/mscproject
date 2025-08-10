#!/usr/bin/env python3
import time, json, random, ssl
from pathlib import Path
import paho.mqtt.client as mqtt

# ----------------------------
# AWS IoT Core Configuration
# ----------------------------
ENDPOINT  = "a2bevs886h8h5i-ats.iot.us-east-1.amazonaws.com"
PORT      = 8883
CLIENTID  = "SmartFarmDevice1"
TOPIC     = "smartfarm/device1/data"
INTERVAL  = 5  # seconds

# Log file for your Streamlit dashboard
LOG_PATH  = "/home/ec2-user/simulation.log"

# Paths to certificates/keys
CA_PATH   = "/home/ec2-user/AmazonRootCA1.pem"
CERT_PATH = "/home/ec2-user/cert.pem"
KEY_PATH  = "/home/ec2-user/private.key"

# Sanity-check files
for label, p in [("CA", CA_PATH), ("CERT", CERT_PATH), ("KEY", KEY_PATH)]:
    if not Path(p).exists():
        raise FileNotFoundError(f"{label} not found at: {p}")
    else:
        print(f"{label} OK at: {p}", flush=True)

# ----------------------------
# MQTT Callbacks (Paho v2 API, MQTT v5)
# ----------------------------
def on_connect(client, userdata, flags, rc, properties=None):
    if rc == 0:
        print("✅ Connected to AWS IoT", flush=True)
        client.publish(
            f"{TOPIC}/status",
            json.dumps({"device_id": CLIENTID, "status": "online"}),
            qos=1
        )
    else:
        print(f"⚠️ Connection failed with code: {rc}", flush=True)

def on_disconnect(client, userdata, disconnect_flags, rc, properties=None):
    if rc != 0:
        print(f"⚠️ Unexpected disconnect (rc={rc}), flags={disconnect_flags}.", flush=True)
    else:
        print("🔌 Disconnected cleanly.", flush=True)

def on_publish(client, userdata, mid, reason_code, properties=None):
    # Quiet by default; you can print reason_code if needed
    pass

# ----------------------------
# MQTT Client Setup
# ----------------------------
client = mqtt.Client(
    client_id=CLIENTID,
    protocol=mqtt.MQTTv5,
    callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
)
client.on_connect = on_connect
client.on_disconnect = on_disconnect
client.on_publish = on_publish
client.enable_logger()

# TLS setup
client.tls_set(
    ca_certs=CA_PATH,
    certfile=CERT_PATH,
    keyfile=KEY_PATH,
    tls_version=ssl.PROTOCOL_TLS_CLIENT,
    cert_reqs=ssl.CERT_REQUIRED,
)
client.tls_insecure_set(False)

# Last Will
client.will_set(
    f"{TOPIC}/status",
    json.dumps({"device_id": CLIENTID, "status": "offline"}),
    qos=1,
    retain=False
)

client.reconnect_delay_set(min_delay=1, max_delay=60)
client.max_inflight_messages_set(20)
client.max_queued_messages_set(0)

client.connect(ENDPOINT, PORT, keepalive=60)
client.loop_start()

# ----------------------------
# Main loop
# ----------------------------
try:
    while True:
        # Simulated sensor values
        temperature     = round(random.uniform(20.0, 40.0), 1)
        humidity        = round(random.uniform(40.0, 90.0), 1)
        soil_moisture   = round(random.uniform(10.0, 60.0), 1)
        light_intensity = round(random.uniform(200, 800), 1)
        rain_status     = random.choice(["yes", "no"])
        co2_level       = round(random.uniform(300.0, 600.0), 1)

        # Simulated ML prediction: 0 = No irrigation, 1 = Irrigation needed
        ml_pred         = random.choice([0, 1])

        payload = {
            "device_id": CLIENTID,
            "timestamp": int(time.time()),
            "ambient_temperature": temperature,
            "humidity": humidity,
            "soil_moisture": soil_moisture,
            "light_intensity": light_intensity,
            "rainfall": 1 if rain_status.lower() == "yes" else 0,
            "annual_co2_ppm": co2_level,
            "ml_prediction": ml_pred,
        }

        # Publish to AWS IoT
        info = client.publish(TOPIC, json.dumps(payload), qos=1)
        info.wait_for_publish()

        log_line = f"📡 Data sent: {payload}\n"
        if info.rc == mqtt.MQTT_ERR_SUCCESS and info.is_published():
            print(log_line.strip(), flush=True)
        else:
            print(f"⚠️ Publish failed. rc={info.rc} mid={info.mid}", flush=True)

        # Write to the log file that dashboard.py reads
        try:
            with open(LOG_PATH, "a", encoding="utf-8") as f:
                f.write(log_line)
        except Exception as e:
            print(f"⚠️ Failed writing to log {LOG_PATH}: {e}", flush=True)

        time.sleep(INTERVAL)

except KeyboardInterrupt:
    print("\n🛑 Simulator stopped by user.", flush=True)
finally:
    client.loop_stop()
    client.disconnect()
    print("Disconnected from AWS IoT Core.", flush=True)

