#!/usr/bin/env python3
"""Core quota querying and configuration helpers for AI Quota Monitor."""

from datetime import datetime, timedelta, timezone
import json
import os
import shutil
import sqlite3
import subprocess
import urllib.error
import urllib.request

TZ_CN = timezone(timedelta(hours=8))
CONFIG_PATH = os.path.expanduser("~/.config/ai_quota.json")
CC_SWITCH_DB_DEFAULT = os.path.expanduser("~/.cc-switch/cc-switch.db")
DEFAULT_TEMPLATE = {"deepseek_api_key": "REPLACE_WITH_YOUR_DEEPSEEK_API_KEY"}


def ensure_config_exists(path=CONFIG_PATH):
    """Create config template with 600 permissions only if missing."""
    if os.path.exists(path):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(DEFAULT_TEMPLATE, f, ensure_ascii=False, indent=2)
        f.write("\n")


def load_config(path=CONFIG_PATH):
    """Load configuration dict without overwriting existing user data."""
    if not os.path.exists(path):
        return dict(DEFAULT_TEMPLATE)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else dict(DEFAULT_TEMPLATE)
    except Exception:
        return dict(DEFAULT_TEMPLATE)


def save_config(updates, path=CONFIG_PATH):
    """Merge updates into existing config and save with 600 permissions."""
    current = load_config(path)
    current.update(updates)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(current, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.chmod(path, 0o600)


def fmt_utc_to_cn(iso_str, short=False):
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00")).astimezone(TZ_CN)
        return dt.strftime("%m-%d") if short else dt.strftime("%H:%M")
    except Exception:
        return ""


def fmt_countdown(reset_ts):
    if not reset_ts:
        return ""
    try:
        now_ts = datetime.now(timezone.utc).timestamp()
        diff = int(reset_ts - now_ts)
        if diff <= 0:
            return "即将重置"
        h, m = diff // 3600, (diff % 3600) // 60
        return f"{h}h{m}m" if h > 0 else f"{m}m"
    except Exception:
        return ""


def _fmt_duration_hm(minutes_total):
    if minutes_total <= 0:
        return "0m"
    h, m = minutes_total // 60, minutes_total % 60
    return f"{h}h{m}m" if h > 0 else f"{m}m"


def _http_get_json(url, headers, timeout=8):
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def _extract_codex_token_from_cc_switch(db_path):
    """Read official Codex OAuth access_token from cc-switch SQLite DB (read-only)."""
    if not db_path or not os.path.exists(db_path):
        return None, None
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=2)
        try:
            rows = conn.execute(
                "SELECT id, name, settings_config FROM providers "
                "WHERE app_type='codex' "
                "ORDER BY (id = 'codex-official') DESC, is_current DESC"
            ).fetchall()
        finally:
            conn.close()
        for pid, pname, raw_cfg in rows:
            try:
                auth = json.loads(raw_cfg or "{}").get("auth", {})
                token = (auth.get("tokens") or {}).get("access_token") or auth.get("access_token")
                if token and not str(token).startswith("sk-"):
                    return token, pname or pid
            except Exception:
                continue
    except Exception:
        return None, None
    return None, None


def get_antigravity(timeout=25):
    agy_bin = os.path.expanduser("~/.local/bin/agy")
    if not os.path.exists(agy_bin):
        agy_bin = shutil.which("agy") or "agy"
    try:
        res = subprocess.run([agy_bin, "usage", "--json"], capture_output=True, text=True, timeout=timeout)
        if res.returncode != 0:
            return "AG:异常", ["读取失败 (请检查 agy 登录状态)"]
        data = json.loads(res.stdout)
        groups = data.get("command", {}).get("data", {}).get("groups", [])
        info = {}
        for g in groups:
            for b in g.get("buckets", []):
                info[b["id"]] = b

        g_w = int(round(info.get("gemini-weekly", {}).get("remaining_fraction", 0) * 100))
        g_5 = int(round(info.get("gemini-5h", {}).get("remaining_fraction", 0) * 100))
        g_5_t = fmt_utc_to_cn(info.get("gemini-5h", {}).get("reset_time", ""))
        g_w_t = fmt_utc_to_cn(info.get("gemini-weekly", {}).get("reset_time", ""), short=True)

        c_w = int(round(info.get("3p-weekly", {}).get("remaining_fraction", 0) * 100))
        c_5 = int(round(info.get("3p-5h", {}).get("remaining_fraction", 0) * 100))
        c_5_t = fmt_utc_to_cn(info.get("3p-5h", {}).get("reset_time", ""))
        c_w_t = fmt_utc_to_cn(info.get("3p-weekly", {}).get("reset_time", ""), short=True)

        g_5_part = f"5h {g_5}% ({g_5_t})" if g_5_t else f"5h {g_5}%"
        g_w_part = f"周 {g_w}% ({g_w_t})" if g_w_t else f"周 {g_w}%"
        c_5_part = f"5h {c_5}% ({c_5_t})" if c_5_t else f"5h {c_5}%"
        c_w_part = f"周 {c_w}% ({c_w_t})" if c_w_t else f"周 {c_w}%"

        return (
            f"AG:{g_w}%",
            [
                f"Gemini 4: {g_5_part} | {g_w_part}",
                f"Claude/GPT: {c_5_part} | {c_w_part}",
            ],
        )
    except subprocess.TimeoutExpired:
        return "AG:超时", [f"查询超时 (>{timeout}s)"]
    except FileNotFoundError:
        return "AG:未安装", ["未找到 agy 命令"]
    except Exception:
        return "AG:异常", ["读取失败 (请检查 agy 登录状态)"]


def get_codex(timeout=8):
    token = None
    provider_label = ""
    auth_path = os.path.expanduser("~/.codex/auth.json")
    try:
        if os.path.exists(auth_path):
            with open(auth_path, "r", encoding="utf-8") as f:
                auth = json.load(f)
            t = (auth.get("tokens") or {}).get("access_token") or auth.get("access_token")
            if t and not str(t).startswith("sk-"):
                token = t
    except Exception:
        pass

    if not token:
        cfg = load_config()
        if cfg.get("use_cc_switch", True):
            db_path = os.path.expanduser(cfg.get("cc_switch_db", CC_SWITCH_DB_DEFAULT))
            token, pname = _extract_codex_token_from_cc_switch(db_path)
            if token and pname:
                provider_label = pname

    if not token:
        return "CX:未登录", ["未检测到 Codex 官方登录凭证 (auth.json / cc-switch)"]

    try:
        _, payload = _http_get_json(
            "https://chatgpt.com/backend-api/wham/usage",
            headers={"Authorization": f"Bearer {token}", "User-Agent": "codex-cli"},
            timeout=timeout,
        )
        rl = payload.get("rate_limit", {})
        p = rl.get("primary_window") or {}
        s = rl.get("secondary_window") or {}
        rem_5h = max(0, 100 - int(round(p.get("used_percent", 0))))
        rem_wk = max(0, 100 - int(round(s.get("used_percent", 0))))
        t_5h = fmt_countdown(p.get("reset_at"))
        t_wk = fmt_countdown(s.get("reset_at"))
        p_str = f"5h {rem_5h}% ({t_5h})" if t_5h else f"5h {rem_5h}%"
        s_str = f"周 {rem_wk}% ({t_wk})" if t_wk else f"周 {rem_wk}%"
        return (
            provider_label or f"CX:{rem_5h}%",
            [f"{p_str} | {s_str}"],
        )
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return provider_label or "CX:过期", ["官方凭证已过期，请在 cc-switch 或 codex 重新登录"]
        return provider_label or "CX:异常", [f"接口返回 HTTP {e.code}"]
    except Exception:
        return provider_label or "CX:离线", ["Codex 接口连接超时"]


def get_deepseek_structured(timeout=8):
    now_utc = datetime.now(timezone.utc)
    wd = now_utc.weekday()
    hf = now_utc.hour + now_utc.minute / 60.0

    if wd >= 5:
        is_peak = False
        rate_text = "5折 · 周末全天"
    elif 1.0 <= hf < 4.0:
        is_peak = True
        m = int((4.0 - hf) * 60)
        rate_text = f"全价 · {_fmt_duration_hm(m)}后半价"
    elif 6.0 <= hf < 10.0:
        is_peak = True
        m = int((10.0 - hf) * 60)
        rate_text = f"全价 · {_fmt_duration_hm(m)}后半价"
    else:
        is_peak = False
        if hf < 1.0:
            m = int((1.0 - hf) * 60)
        elif hf < 6.0:
            m = int((6.0 - hf) * 60)
        else:
            m = -1 if wd == 4 else int((25.0 - hf) * 60)
        rate_text = "5折 · 进入周末半价" if m < 0 else f"5折 · {_fmt_duration_hm(m)}后高峰"

    bal_str = "未填Key"
    try:
        key = load_config().get("deepseek_api_key", "")
        if key and key != "REPLACE_WITH_YOUR_DEEPSEEK_API_KEY":
            _, payload = _http_get_json(
                "https://api.deepseek.com/user/balance",
                headers={"Authorization": f"Bearer {key}"},
                timeout=timeout,
            )
            infos = payload.get("balance_infos", [])
            if infos:
                bal_str = f"¥{float(infos[0].get('total_balance', 0)):.2f}"
    except Exception:
        bal_str = "查询超时"

    return {
        "is_peak": is_peak,
        "text": f"{rate_text} | 余额 {bal_str}",
        "short": f"{'🔴' if is_peak else '🟢'}DS:{'全价' if is_peak else '5折'} {bal_str}",
    }


def get_deepseek(timeout=8):
    ds = get_deepseek_structured(timeout=timeout)
    dot = "🔴" if ds["is_peak"] else "🟢"
    return ds["short"], [f"{dot} {ds['text']}"]


def collect_quota_snapshot():
    """Collect unified quota snapshot for CLI/Argos."""
    ag_top, ag_lines = get_antigravity()
    cx_top, cx_lines = get_codex()
    ds_top, ds_lines = get_deepseek()
    now_str = datetime.now(TZ_CN).strftime("%H:%M")
    return {
        "top_bar": f"⚡ {ag_top} | {cx_top} | {ds_top}",
        "updated_at": now_str,
        "sections": [
            ("Antigravity (Google AI Pro)", ag_lines),
            ("Codex (ChatGPT Plus)", cx_lines),
            ("DeepSeek", ds_lines),
        ],
    }
