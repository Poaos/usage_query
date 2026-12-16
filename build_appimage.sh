#!/bin/bash
set -e

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_DIR="$ROOT_DIR/AppDir"
SHARE_DIR="$APP_DIR/usr/share/ai-quota-monitor"
DIST_DIR="$ROOT_DIR/dist"

rm -rf "$SHARE_DIR/src" "$SHARE_DIR/assets"
mkdir -p "$SHARE_DIR" "$DIST_DIR"

cp -r "$ROOT_DIR/src" "$SHARE_DIR/"
cp -r "$ROOT_DIR/assets" "$SHARE_DIR/"
cp "$ROOT_DIR/assets/ai-quota-monitor.svg" "$APP_DIR/ai-quota-monitor.svg"

# Clean __pycache__ before packaging
find "$ROOT_DIR" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true

chmod +x "$APP_DIR/AppRun" "$SHARE_DIR/src/"*.py "$ROOT_DIR/src/"*.py "$ROOT_DIR/install.sh"

# 1. Source archive (for backup/development)
tar -czf "$DIST_DIR/ai-quota-monitor-src.tar.gz" -C "$ROOT_DIR" \
    src assets install.sh build_appimage.sh README.md

# 2. Ready-to-use install bundle (for cloud sync / other PCs)
tar -czf "$DIST_DIR/ai-quota-monitor-install.tar.gz" -C "$ROOT_DIR" \
    AppDir install.sh README.md

echo "已生成源码包: $DIST_DIR/ai-quota-monitor-src.tar.gz"
echo "已生成安装包: $DIST_DIR/ai-quota-monitor-install.tar.gz"

# 3. Optional AppImage build if appimagetool is available
APPIMAGETOOL=""
if command -v appimagetool >/dev/null 2>&1; then
    APPIMAGETOOL="appimagetool"
elif [ -x "$ROOT_DIR/tools/appimagetool-x86_64.AppImage" ]; then
    APPIMAGETOOL="$ROOT_DIR/tools/appimagetool-x86_64.AppImage"
fi

if [ -n "$APPIMAGETOOL" ]; then
    ARCH=x86_64 "$APPIMAGETOOL" "$APP_DIR" "$DIST_DIR/AI-Quota-Monitor-x86_64.AppImage"
    chmod +x "$DIST_DIR/AI-Quota-Monitor-x86_64.AppImage"
    echo "已生成 AppImage: $DIST_DIR/AI-Quota-Monitor-x86_64.AppImage"
fi
