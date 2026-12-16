# AI Quota Monitor

一个轻量级 Ubuntu / Linux GNOME 桌面顶栏 AI 配额监控工具，聚合展示 **Antigravity**、**Codex (ChatGPT Plus)** 与 **DeepSeek** 的实时配额、重置倒计时、峰谷费率及账户余额。

## 界面预览

![AI Quota Monitor Demo](assets/demo-preview.svg)

## 核心特性

- **零第三方 pip 依赖**：核心逻辑仅使用 Python 3 标准库 + 系统原生 `GTK 3` / `AppIndicator3`。
- **现代卡片式弹窗**：圆角卡片界面，支持图标下方弹出、失焦/ESC 自动隐藏，秒开展示缓存结果。
- **独立并发与定时后台刷新**：三路独立线程查询互不阻塞；支持可配置的后台定时刷新（默认 `60s`）与点击防抖。
- **兼容 `cc-switch`**：当使用 `cc-switch` 将 Codex 切换到中转站时，仍可只读解析本地 `~/.cc-switch/cc-switch.db` 中的官方 OAuth 凭证查询官方配额。
- **开箱即用的配置与自启动**：内置图形化设置窗口，自动管理 `~/.config/ai_quota.json`（权限 `600`）与 `~/.config/autostart/ai-quota-monitor.desktop`。

## 系统依赖

Ubuntu / Debian 系列桌面环境通常已预装以下组件，如缺少可执行：

```bash
sudo apt update
sudo apt install -y python3-gi gir1.2-gtk-3.0 gir1.2-appindicator3-0.1
```

## 快速安装与使用

### 方式一：一键安装（推荐）

```bash
chmod +x install.sh
./install.sh
```

安装完成后，可通过应用菜单启动 **AI Quota Monitor**，或命令行运行：

```bash
python3 ~/.local/opt/ai-quota-monitor/src/tray_app.py &
```

### 方式二：直接从源码运行

```bash
# 启动顶栏托盘（左键菜单打开 / 中键直接弹出卡片）
python3 src/tray_app.py &

# 仅打开配置与自启动设置窗口
python3 src/tray_app.py --config

# 单次命令行输出（兼容 Argos 扩展格式）
python3 src/tray_app.py --once
```

## 配置文件说明

首次运行会自动创建 `~/.config/ai_quota.json`（文件权限 `600`，仅当前用户可读写，切勿上传到公开仓库）：

```json
{
  "deepseek_api_key": "REPLACE_WITH_YOUR_DEEPSEEK_API_KEY",
  "use_cc_switch": true,
  "cc_switch_db": "~/.cc-switch/cc-switch.db",
  "auto_refresh_seconds": 60,
  "cooldown_seconds": 2
}
```

- **Antigravity**：通过本地 `agy usage --json` 查询。
- **Codex**：优先读取 `~/.codex/auth.json` 中的官方 OAuth 凭证；若已切换为中转 Key 且开启 `use_cc_switch`，则以只读方式读取 `cc-switch.db` 中的官方凭证。
- **DeepSeek**：按 UTC 时间判断 Peak（全价）/ Off-Peak（5 折）时段，并使用 `deepseek_api_key` 查询余额。

## 打包发布

运行打包脚本可在 `dist/` 目录生成源码包、安装包（以及可选的 AppImage）：

```bash
chmod +x build_appimage.sh
./build_appimage.sh
```

## License

[MIT](LICENSE)
