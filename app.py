import os
import json
import time
import uuid
import base64
from datetime import datetime, timezone
import requests
import streamlit as st

st.set_page_config(page_title="PulseKeep | Git-Backed Uptime Manager", layout="wide")

st.markdown("""
<style>
.stApp { background-color: #0E1116; color: #E6EDF3; }
.metric-box {
    background: #161B22;
    border: 1px solid #30363D;
    border-top: 3px solid #10B981;
    border-radius: 10px;
    padding: 16px;
}
.metric-title { color: #8B949E; font-size: 0.78rem; font-weight: 700; text-transform: uppercase; }
.metric-val { color: #10B981; font-size: 1.7rem; font-weight: 800; margin-top: 4px; }
.pill-on  { background: #122E22; color: #3FB950; padding: 3px 10px; border-radius: 999px; font-size: 0.75rem; font-weight: 700; }
.pill-off { background: #2D1619; color: #F85149; padding: 3px 10px; border-radius: 999px; font-size: 0.75rem; font-weight: 700; }
</style>
""", unsafe_allow_html=True)

GITHUB_TOKEN = st.secrets.get("GITHUB_TOKEN", os.getenv("GITHUB_TOKEN", ""))
GITHUB_REPO = st.secrets.get("GITHUB_REPO", os.getenv("GITHUB_REPO", "Sumitwod09/pulse-keepalive-manager"))
FILE_PATH = "monitors.json"

if not GITHUB_TOKEN:
    st.error("Add GITHUB_TOKEN and GITHUB_REPO in Streamlit Secrets.")
    st.stop()

API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{FILE_PATH}"
HEADERS = {
    "Authorization": f"Bearer {GITHUB_TOKEN}",
    "Accept": "application/vnd.github+json"
}


def load_monitors():
    resp = requests.get(API_URL, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    payload = resp.json()
    content = base64.b64decode(payload["content"]).decode("utf-8")
    return json.loads(content), payload["sha"]


def save_monitors(monitors_list, sha, commit_msg):
    encoded = base64.b64encode(json.dumps(monitors_list, indent=2).encode("utf-8")).decode("utf-8")
    body = {
        "message": commit_msg,
        "content": encoded,
        "sha": sha
    }
    resp = requests.put(API_URL, headers=HEADERS, json=body, timeout=15)
    resp.raise_for_status()


st.title("PulseKeep: App Keep-Alive & Uptime Manager")
st.caption("Zero-database uptime monitor backed directly by GitHub JSON + Playwright scheduled checks.")

monitors, file_sha = load_monitors()

# --- Add New URL Form ---
with st.expander("Add New URL Monitor", expanded=True):
    with st.form("add_url_form", clear_on_submit=True):
        c1, c2, c3, c4 = st.columns([1.4, 2.2, 1.2, 0.8])
        name_in = c1.text_input("Project Name", placeholder="Portfolio Site")
        url_in = c2.text_input("App URL", placeholder="https://varcheck.in")
        type_in = c3.selectbox(
            "Ping Mode",
            ["streamlit", "http"],
            format_func=lambda x: "Streamlit (Headless Browser)" if x == "streamlit" else "Standard Web / API (HTTP GET)"
        )
        submitted = c4.form_submit_button("Add URL", use_container_width=True)

        if submitted:
            clean_url = url_in.strip()
            if not name_in.strip() or not clean_url.startswith(("http://", "https://")):
                st.warning("Enter a valid project name and full https:// URL.")
            else:
                monitors.append({
                    "id": str(uuid.uuid4())[:8],
                    "name": name_in.strip(),
                    "url": clean_url,
                    "app_type": type_in,
                    "is_active": True,
                    "last_status": None,
                    "last_state": "PENDING",
                    "latency_ms": None,
                    "last_checked_at": None
                })
                save_monitors(monitors, file_sha, f"Add monitor: {name_in.strip()}")
                st.success(f"Added {name_in.strip()}!")
                st.rerun()

# --- KPI Row ---
total_cnt = len(monitors)
active_cnt = sum(1 for m in monitors if m["is_active"])
online_cnt = sum(1 for m in monitors if m.get("last_state") == "ONLINE")
lat_vals = [m["latency_ms"] for m in monitors if m.get("latency_ms")]
avg_lat = f"{round(sum(lat_vals)/len(lat_vals))} ms" if lat_vals else "N/A"

k1, k2, k3, k4 = st.columns(4)
for col, title, val in [
    (k1, "Total URLs", str(total_cnt)),
    (k2, "Active Monitors", str(active_cnt)),
    (k3, "Healthy / Online", f"{online_cnt}/{total_cnt}"),
    (k4, "Avg Response Time", avg_lat),
]:
    col.markdown(f'<div class="metric-box"><div class="metric-title">{title}</div><div class="metric-val">{val}</div></div>', unsafe_allow_html=True)

st.divider()

# --- Monitor Cards ---
for idx, item in enumerate(monitors):
    with st.container(border=True):
        col_info, col_stat, col_actions = st.columns([2.5, 1.4, 1.6])
        with col_info:
            badge = "Streamlit Browser" if item["app_type"] == "streamlit" else "HTTP GET"
            st.markdown(f"**{item['name']}** &nbsp; `{badge}`")
            st.caption(item["url"])

        with col_stat:
            state = item.get("last_state") or "PENDING"
            pill_cls = "pill-on" if state == "ONLINE" else "pill-off"
            lat_txt = f"{item['latency_ms']} ms" if item.get("latency_ms") else "Not pinged yet"
            checked = item.get("last_checked_at") or "Never"
            st.markdown(f'<span class="{pill_cls}">{state}</span> &nbsp; **{lat_txt}**', unsafe_allow_html=True)
            st.caption(f"Last check: {checked}")

        with col_actions:
            b1, b2, b3 = st.columns(3)
            if b1.button("Ping Now", key=f"ping_{item['id']}", use_container_width=True):
                t0 = time.time()
                try:
                    r = requests.get(item["url"], timeout=20)
                    ms = round((time.time() - t0) * 1000)
                    new_state = "ONLINE" if r.status_code < 400 else "ERROR"
                    code = r.status_code
                except Exception:
                    ms, new_state, code = 0, "DOWN", 0

                monitors[idx]["last_status"] = code
                monitors[idx]["last_state"] = new_state
                monitors[idx]["latency_ms"] = ms
                monitors[idx]["last_checked_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
                save_monitors(monitors, file_sha, f"Manual ping: {item['name']}")
                st.rerun()

            lbl = "Pause" if item["is_active"] else "Resume"
            if b2.button(lbl, key=f"tog_{item['id']}", use_container_width=True):
                monitors[idx]["is_active"] = not item["is_active"]
                save_monitors(monitors, file_sha, f"Toggle {item['name']}")
                st.rerun()

            if b3.button("Delete", key=f"del_{item['id']}", use_container_width=True):
                removed = monitors.pop(idx)
                save_monitors(monitors, file_sha, f"Remove {removed['name']}")
                st.rerun()
