#!/usr/bin/env python3
# Reads live data from ~/simulation.log (lines: "📡 Data sent: {...}")

import os
import ast
import re
import time
from decimal import Decimal

import pandas as pd
import streamlit as st

# ========== Settings ==========
LOG_PATH = "/home/ec2-user/simulation.log"
REFRESH_RATE = 5  # seconds between auto-refreshes
PAGE_TITLE = "🌾 Smart Farm Dashboard"
PAGE_ICON = "🌱"

st.set_page_config(page_title=PAGE_TITLE, page_icon=PAGE_ICON, layout="wide")

# ========== Helpers ==========
def _to_float(x, default=None):
    try:
        if x is None or x == "":
            return default
        if isinstance(x, Decimal):
            return float(x)
        return float(x)
    except Exception:
        return default

def _to_int(x, default=None):
    try:
        if x is None or x == "":
            return default
        if isinstance(x, Decimal):
            return int(x)
        return int(float(x))
    except Exception:
        return default

def _normalize_row(r: dict):
    """Normalize a single payload dict to consistent keys."""
    temp  = r.get("ambient_temperature", r.get("temperature", r.get("Ambient_Temperature")))
    hum   = r.get("humidity", r.get("Humidity"))
    sm    = r.get("soil_moisture", r.get("soilMoisture", r.get("Soil_Moisture")))
    light = r.get("light_intensity", r.get("lightIntensity", r.get("Light_Intensity")))
    rain  = r.get("rainfall", r.get("Rainfall"))
    co2   = r.get("annual_co2_ppm", r.get("annual_co2", r.get("Annual CO₂ emissions (tonnes )")))
    ts    = r.get("timestamp", r.get("ts_epoch", r.get("time")))
    mlp   = r.get("ml_prediction")

    ts_int = _to_int(ts)
    ts_fmt = pd.to_datetime(ts_int, unit="s") if ts_int else pd.NaT

    return {
        "time": ts_fmt,
        "device_id": r.get("device_id", r.get("Device_ID")),
        "temperature": _to_float(temp),
        "humidity": _to_float(hum),
        "soil_moisture": _to_float(sm),
        "light_intensity": _to_float(light),
        "rainfall": _to_int(rain),
        "annual_co2_ppm": _to_float(co2),
        "ml_prediction": mlp,
    }

def fetch_data_full_scan(limit_lines=500):
    """Read last N lines from LOG_PATH and parse payload dicts."""
    if not os.path.exists(LOG_PATH):
        return []
    items = []
    try:
        with open(LOG_PATH, "r") as f:
            lines = f.readlines()[-limit_lines:]

        for line in lines:
            if "Data sent:" not in line:
                continue
            i = line.find("{")
            if i < 0:
                continue
            text = line[i:].strip()
            try:
                payload = ast.literal_eval(text)
                if isinstance(payload, dict):
                    items.append(payload)
                    continue
            except Exception:
                pass
            m = re.search(r"\{.*\}", line)
            if m:
                try:
                    payload = ast.literal_eval(m.group(0))
                    if isinstance(payload, dict):
                        items.append(payload)
                except Exception:
                    pass
    except Exception:
        pass
    return items

def _pred_to_status(x):
    if x is None or (isinstance(x, str) and x.strip().lower() in {"none", "", "—", "nan"}):
        return "—"
    try:
        v = int(float(str(x)))
        return "🚨 Irrigation Needed" if v == 1 else "✅ No Irrigation"
    except Exception:
        return "—"

# ========== App ==========
st.title(PAGE_TITLE)

raw = fetch_data_full_scan()
if not raw:
    st.info("No data yet. Waiting for simulator output in simulation.log…")
    time.sleep(REFRESH_RATE)
    st.rerun()

rows = [_normalize_row(r) for r in raw]
df = pd.DataFrame(rows)

if "time" in df.columns:
    view = df.dropna(subset=["time"]).sort_values("time").copy()
else:
    view = df.copy()
    view["time"] = pd.NaT

if view.empty:
    st.info("No valid rows to display yet.")
    time.sleep(REFRESH_RATE)
    st.rerun()

# KPIs
latest = view.iloc[-1]
c1, c2, c3, c4 = st.columns(4)
if pd.notna(latest.get("temperature")):
    c1.metric("🌡️ Temp (°C)", f"{latest['temperature']:.1f}")
if pd.notna(latest.get("humidity")):
    c2.metric("💧 Humidity (%)", f"{latest['humidity']:.1f}")
if pd.notna(latest.get("soil_moisture")):
    c3.metric("🪴 Soil Moisture (%)", f"{latest['soil_moisture']:.1f}")
if pd.notna(latest.get("light_intensity")):
    c4.metric("☀️ Light", f"{latest['light_intensity']:.0f}")

# Charts
st.markdown("### 📈 Trends")
ch1, ch2 = st.columns(2)
series1_cols = [c for c in ["temperature", "humidity"] if c in view.columns]
series2_cols = [c for c in ["soil_moisture", "light_intensity"] if c in view.columns]

if series1_cols:
    ch1.line_chart(view.set_index("time")[series1_cols].dropna())
if series2_cols:
    ch2.line_chart(view.set_index("time")[series2_cols].dropna())

# Recent table with status
st.markdown("### 📜 Recent records")
show = view.copy()
if "ml_prediction" not in show.columns:
    show["ml_prediction"] = None
show["ml_prediction_raw"] = show["ml_prediction"]
show["Status"] = show["ml_prediction_raw"].apply(_pred_to_status)
show["ml_prediction"] = pd.to_numeric(show["ml_prediction"], errors="coerce")
show["ml_prediction"] = show["ml_prediction"].where(show["ml_prediction"].notna(), "—")

cols = [
    "time", "device_id", "temperature", "humidity",
    "soil_moisture", "light_intensity", "rainfall",
    "annual_co2_ppm", "ml_prediction", "Status"
]
existing = [c for c in cols if c in show.columns]

st.dataframe(
    show[existing].sort_values("time", ascending=False).head(50),
    use_container_width=True
)

# Auto-refresh
time.sleep(REFRESH_RATE)
st.rerun()

