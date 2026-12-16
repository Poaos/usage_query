#!/bin/bash
set -e

HERE="$(cd "$(dirname "$0")" && pwd)"
TARGET_DIR="$HOME/.local/opt/ai-quota-monitor"
DESKTOP_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"

echo "正在检查 Python3 与 GTK3 / AppIndicator3 依赖..."
python3 -c "import gi; gi.require_version('Gtk', '3.0'); gi.require_version('AppIndicator3', '0.1')" 2>/dev/null || {
    echo "缺少 PyGObject / AppIndicator3 系统依赖，请先执行："
    echo "  sudo apt update && sudo apt install -y python3-gi gir1.2-gtk-3.0 gir1.2-appindicator3-0.1"
    exit 1
}

mkdir -p "$TARGET_DIR" "$DESKTOP_DIR" "$ICON_DIR"

if [ -d "$HERE/AppDir/usr/share/ai-quota-monitor" ]; then
    cp -r "$HERE/AppDir/usr/share/ai-quota-monitor/src" "$TARGET_DIR/"
    cp -r "$HERE/AppDir/usr/share/ai-quota-monitor/assets" "$TARGET_DIR/"
else
    cp -r "$HERE/src" "$TARGET_DIR/"
    cp -r "$HERE/assets" "$TARGET_DIR/"
fi

chmod +x "$TARGET_DIR/src/"*.py
cp "$TARGET_DIR/assets/ai-quota-monitor.svg" "$ICON_DIR/ai-quota-monitor.svg"

cat > "$DESKTOP_DIR/ai-quota-monitor.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=AI Quota Monitor
Comment=Antigravity / Codex / DeepSeek Top Bar Monitor
Exec=python3 "$TARGET_DIR/src/tray_app.py"
Icon=ai-quota-monitor
Categories=Utility;System;
Terminal=false
EOF

echo "安装完成！"
echo "  - 安装目录: $TARGET_DIR"
echo "  - 桌面快捷方式: $DESKTOP_DIR/ai-quota-monitor.desktop"
echo "  - 配置文件(如不存在将自动创建): ~/.config/ai_quota.json"
echo ""
echo "启动托盘: python3 \"$TARGET_DIR/src/tray_app.py\" &"
echo "打开配置: python3 \"$TARGET_DIR/src/tray_app.py\" --config"
