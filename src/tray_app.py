#!/usr/bin/env python3
"""Ubuntu/GNOME Top Bar AppIndicator with modern GTK3 rounded-card popup."""

import argparse
from datetime import datetime
import os
import signal
import threading
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("AppIndicator3", "0.1")
from gi.repository import AppIndicator3, Gdk, GLib, Gtk

from ai_quota_core import (
    CC_SWITCH_DB_DEFAULT,
    CONFIG_PATH,
    TZ_CN,
    ensure_config_exists,
    get_antigravity,
    get_codex,
    get_deepseek_structured,
    load_config,
    save_config,
)

APP_ID = "ai-quota-monitor"
AUTOSTART_DIR = os.path.expanduser("~/.config/autostart")
AUTOSTART_FILE = os.path.join(AUTOSTART_DIR, f"{APP_ID}.desktop")
ARGOS_FILE = os.path.expanduser("~/.config/argos/ai_quota.5m.py")

CARD_CSS = b"""
window.quota-popup {
    background-color: transparent;
}
box.quota-card {
    background-color: #FFFFFF;
    border-radius: 12px;
    border: 1px solid #E5E7EB;
    padding: 16px 20px;
    margin: 6px;
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.12);
}
label.card-title {
    font-size: 15px;
    font-weight: 700;
    color: #111827;
}
button.icon-refresh {
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 15px;
    color: #4B5563;
    min-width: 0;
    min-height: 0;
}
button.icon-refresh:hover {
    background-color: #F3F4F6;
    color: #111827;
}
separator.card-sep {
    background-color: #E5E7EB;
    min-height: 1px;
    margin-top: 12px;
    margin-bottom: 12px;
}
label.section-title {
    font-size: 13px;
    font-weight: 600;
    color: #4B5563;
}
label.detail-line {
    font-size: 13px;
    font-weight: 400;
    color: #1F2937;
    font-feature-settings: "tnum";
}
label.dot-peak {
    font-size: 12px;
    color: #EF4444;
}
label.dot-offpeak {
    font-size: 12px;
    color: #10B981;
}
button.footer-btn {
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 13px;
    font-weight: 500;
    min-height: 0;
}
button.footer-btn:hover {
    background-color: #F3F4F6;
}
button.footer-refresh {
    color: #2563EB;
}
button.footer-settings {
    color: #374151;
}
button.footer-quit {
    color: #EF4444;
}
"""


def install_css():
    provider = Gtk.CssProvider()
    provider.load_from_data(CARD_CSS)
    screen = Gdk.Screen.get_default()
    if screen is not None:
        Gtk.StyleContext.add_provider_for_screen(
            screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )


def get_launch_command():
    appimage = os.environ.get("APPIMAGE")
    if appimage and os.path.exists(appimage):
        return f'"{appimage}"'
    return f'python3 "{os.path.abspath(__file__)}"'


def is_autostart_enabled():
    return os.path.exists(AUTOSTART_FILE)


def set_autostart(enabled):
    if enabled:
        os.makedirs(AUTOSTART_DIR, exist_ok=True)
        content = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=AI Quota Monitor\n"
            "Comment=Antigravity / Codex / DeepSeek Top Bar Monitor\n"
            f"Exec={get_launch_command()}\n"
            "Icon=ai-quota-monitor\n"
            "Terminal=false\n"
            "X-GNOME-Autostart-enabled=true\n"
        )
        with open(AUTOSTART_FILE, "w", encoding="utf-8") as f:
            f.write(content)
    elif os.path.exists(AUTOSTART_FILE):
        os.remove(AUTOSTART_FILE)


def sync_argos_if_present():
    """Silently keep ~/.config/argos/ai_quota.5m.py synced if it exists."""
    if not os.path.exists(ARGOS_FILE):
        return
    cli_dir = os.path.dirname(os.path.abspath(__file__))
    content = (
        "#!/usr/bin/env python3\n"
        "import sys\n"
        f"sys.path.insert(0, {cli_dir!r})\n"
        "from argos_cli import main\n\n"
        "if __name__ == '__main__':\n"
        "    main()\n"
    )
    with open(ARGOS_FILE, "w", encoding="utf-8") as f:
        f.write(content)
    os.chmod(ARGOS_FILE, 0o755)


class SettingsDialog(Gtk.Dialog):
    def __init__(self, parent=None, on_saved=None):
        super().__init__(title="AI 配额监控 - 配置与自启动", transient_for=parent, flags=0)
        self.on_saved = on_saved
        self.set_default_size(480, 290)
        self.set_border_width(12)

        ensure_config_exists()
        cfg = load_config()

        box = self.get_content_area()
        box.set_spacing(8)
        grid = Gtk.Grid(column_spacing=10, row_spacing=8)
        box.add(grid)

        grid.attach(Gtk.Label(label="DeepSeek API Key:", xalign=0), 0, 0, 1, 1)
        self.entry_key = Gtk.Entry()
        self.entry_key.set_hexpand(True)
        self.entry_key.set_visibility(False)
        self.entry_key.set_text(cfg.get("deepseek_api_key", ""))
        chk_show = Gtk.CheckButton(label="显示")
        chk_show.connect("toggled", lambda w: self.entry_key.set_visibility(w.get_active()))
        grid.attach(self.entry_key, 1, 0, 1, 1)
        grid.attach(chk_show, 2, 0, 1, 1)

        self.chk_cc_switch = Gtk.CheckButton(label="从 cc-switch 读取 Codex 官方凭证 (切换中转时仍可查询)")
        self.chk_cc_switch.set_active(bool(cfg.get("use_cc_switch", True)))
        grid.attach(self.chk_cc_switch, 0, 1, 3, 1)

        grid.attach(Gtk.Label(label="cc-switch 数据库:", xalign=0), 0, 2, 1, 1)
        self.entry_db = Gtk.Entry()
        self.entry_db.set_hexpand(True)
        self.entry_db.set_text(cfg.get("cc_switch_db", CC_SWITCH_DB_DEFAULT))
        grid.attach(self.entry_db, 1, 2, 2, 1)

        grid.attach(Gtk.Label(label="定时后台刷新 (秒, 0=关闭):", xalign=0), 0, 3, 1, 1)
        adj_auto = Gtk.Adjustment(
            value=float(cfg.get("auto_refresh_seconds", 60)),
            lower=0,
            upper=3600,
            step_increment=10,
        )
        self.spin_auto_refresh = Gtk.SpinButton(adjustment=adj_auto)
        grid.attach(self.spin_auto_refresh, 1, 3, 1, 1)

        grid.attach(Gtk.Label(label="点击防抖间隔 (秒):", xalign=0), 0, 4, 1, 1)
        adj = Gtk.Adjustment(value=float(cfg.get("cooldown_seconds", 2)), lower=1, upper=60, step_increment=1)
        self.spin_cooldown = Gtk.SpinButton(adjustment=adj)
        grid.attach(self.spin_cooldown, 1, 4, 1, 1)

        self.chk_autostart = Gtk.CheckButton(label="开机自动启动 (写入 ~/.config/autostart/)")
        self.chk_autostart.set_active(is_autostart_enabled())
        grid.attach(self.chk_autostart, 0, 5, 3, 1)

        lbl_info = Gtk.Label(
            label=f"配置文件: {CONFIG_PATH} (权限 600)\n启动命令: {get_launch_command()}",
            xalign=0,
        )
        lbl_info.set_line_wrap(True)
        grid.attach(lbl_info, 0, 6, 3, 1)

        self.add_button("取消", Gtk.ResponseType.CANCEL)
        self.add_button("保存并应用", Gtk.ResponseType.OK)
        self.connect("response", self._on_response)
        self.show_all()

    def _on_response(self, _dialog, response_id):
        if response_id == Gtk.ResponseType.OK:
            key = self.entry_key.get_text().strip() or "REPLACE_WITH_YOUR_DEEPSEEK_API_KEY"
            db_path = self.entry_db.get_text().strip() or CC_SWITCH_DB_DEFAULT
            auto_sec = int(self.spin_auto_refresh.get_value())
            cooldown = int(self.spin_cooldown.get_value())
            save_config(
                {
                    "deepseek_api_key": key,
                    "use_cc_switch": self.chk_cc_switch.get_active(),
                    "cc_switch_db": db_path,
                    "auto_refresh_seconds": auto_sec,
                    "cooldown_seconds": cooldown,
                }
            )
            set_autostart(self.chk_autostart.get_active())
            sync_argos_if_present()
            if self.on_saved:
                self.on_saved(auto_sec, cooldown)
        self.destroy()


class QuotaCardWindow(Gtk.Window):
    """Borderless, rounded-card popup window matching the refined design spec."""

    def __init__(self, on_refresh, on_settings, on_quit):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.on_refresh = on_refresh
        self.on_settings = on_settings
        self.on_quit = on_quit
        self._suppress_focus_hide = False

        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_resizable(False)
        self.set_default_size(350, -1)
        self.get_style_context().add_class("quota-popup")

        screen = self.get_screen()
        visual = screen.get_rgba_visual() if screen else None
        if visual is not None:
            self.set_visual(visual)
            self.set_app_paintable(True)

        self.connect("focus-out-event", self._on_focus_out)
        self.connect("key-press-event", self._on_key_press)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        card.get_style_context().add_class("quota-card")
        self.add(card)

        # 1. Top Header (HBox: title left, icon refresh right)
        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.lbl_title = Gtk.Label(label="AI 配额 · 待更新", xalign=0)
        self.lbl_title.get_style_context().add_class("card-title")
        header_box.pack_start(self.lbl_title, True, True, 0)

        btn_top_refresh = Gtk.Button(label="↻")
        btn_top_refresh.set_relief(Gtk.ReliefStyle.NONE)
        btn_top_refresh.get_style_context().add_class("icon-refresh")
        btn_top_refresh.set_tooltip_text("立即刷新")
        btn_top_refresh.connect("clicked", lambda _: self.on_refresh())
        header_box.pack_end(btn_top_refresh, False, False, 0)
        card.pack_start(header_box, False, False, 0)

        card.pack_start(self._make_sep(), False, False, 0)

        # 2. Antigravity Section
        self.lbl_ag_title = self._make_section_title("🚀 Antigravity")
        card.pack_start(self.lbl_ag_title, False, False, 0)
        ag_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        ag_box.set_margin_start(18)
        ag_box.set_margin_top(6)
        self.lbl_ag_1 = self._make_detail_label("Gemini 4: 待查询")
        self.lbl_ag_2 = self._make_detail_label("Claude/GPT: 待查询")
        ag_box.pack_start(self.lbl_ag_1, False, False, 0)
        ag_box.pack_start(self.lbl_ag_2, False, False, 0)
        card.pack_start(ag_box, False, False, 0)

        card.pack_start(self._make_sep(), False, False, 0)

        # 3. Codex Section
        self.lbl_cx_title = self._make_section_title(">_ Codex")
        card.pack_start(self.lbl_cx_title, False, False, 0)
        cx_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        cx_box.set_margin_start(18)
        cx_box.set_margin_top(6)
        self.lbl_cx_1 = self._make_detail_label("待查询")
        cx_box.pack_start(self.lbl_cx_1, False, False, 0)
        card.pack_start(cx_box, False, False, 0)

        card.pack_start(self._make_sep(), False, False, 0)

        # 4. DeepSeek Section
        self.lbl_ds_title = self._make_section_title("🐋 DeepSeek")
        card.pack_start(self.lbl_ds_title, False, False, 0)
        ds_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ds_row.set_margin_start(18)
        ds_row.set_margin_top(6)
        self.lbl_ds_dot = Gtk.Label(label="●")
        self.lbl_ds_dot.get_style_context().add_class("dot-offpeak")
        self.lbl_ds_text = self._make_detail_label("待查询")
        ds_row.pack_start(self.lbl_ds_dot, False, False, 0)
        ds_row.pack_start(self.lbl_ds_text, False, False, 0)
        card.pack_start(ds_row, False, False, 0)

        card.pack_start(self._make_sep(), False, False, 0)

        # 5. Bottom 3-button HBox
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_refresh = self._make_footer_btn("↻ 刷新", "footer-refresh", lambda _: self.on_refresh())
        btn_settings = self._make_footer_btn("⚙ 配置与自启", "footer-settings", lambda _: self.on_settings())
        btn_quit = self._make_footer_btn("✕ 退出", "footer-quit", lambda _: self.on_quit())

        footer.pack_start(btn_refresh, False, False, 0)
        footer.set_center_widget(btn_settings)
        footer.pack_end(btn_quit, False, False, 0)
        card.pack_start(footer, False, False, 0)

    def _make_sep(self):
        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        sep.get_style_context().add_class("card-sep")
        return sep

    def _make_section_title(self, text):
        lbl = Gtk.Label(label=text, xalign=0)
        lbl.get_style_context().add_class("section-title")
        return lbl

    def _make_detail_label(self, text):
        lbl = Gtk.Label(label=text, xalign=0)
        lbl.get_style_context().add_class("detail-line")
        return lbl

    def _make_footer_btn(self, label, cls, callback):
        btn = Gtk.Button(label=label)
        btn.set_relief(Gtk.ReliefStyle.NONE)
        ctx = btn.get_style_context()
        ctx.add_class("footer-btn")
        ctx.add_class(cls)
        btn.connect("clicked", callback)
        return btn

    def _on_focus_out(self, _widget, _event):
        if not self._suppress_focus_hide:
            self.hide()
        return False

    def _on_key_press(self, _widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.hide()
            return True
        return False

    def popup_under_icon(self):
        """Show the card popup directly below the clicked tray icon."""
        self.show_all()
        display = Gdk.Display.get_default()
        if display is not None:
            seat = display.get_default_seat()
            pointer = seat.get_pointer() if seat else None
            px = py = None
            monitor = None
            if pointer is not None:
                _, px, py = pointer.get_position()
                monitor = display.get_monitor_at_point(px, py)
            if monitor is None:
                monitor = display.get_primary_monitor() or display.get_monitor(0)
            workarea = monitor.get_workarea() if monitor else None
            if workarea is not None:
                alloc = self.get_allocation()
                w = max(alloc.width, 350)
                if px is not None:
                    x = min(
                        max(workarea.x + 8, px - w // 2),
                        workarea.x + workarea.width - w - 8,
                    )
                else:
                    x = workarea.x + workarea.width - w - 16
                y = workarea.y + 8
                self.move(x, y)
        self.present()


class QuotaTrayApp:
    def __init__(self):
        ensure_config_exists()
        install_css()
        cfg = load_config()
        self.auto_refresh_seconds = max(0, int(cfg.get("auto_refresh_seconds", 60)))
        self.cooldown_seconds = max(1, int(cfg.get("cooldown_seconds", 2)))
        self._last_trigger = 0.0
        self._last_updated_str = None
        self._in_flight = {"ag": False, "cx": False, "ds": False}
        self._has_data = {"ag": False, "cx": False, "ds": False}
        self._lock = threading.Lock()
        self._timer_id = None
        self.settings_win = None

        icon_path = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "assets", "ai-quota-monitor.svg")
        )
        icon_name = icon_path if os.path.exists(icon_path) else "utilities-system-monitor"
        self.indicator = AppIndicator3.Indicator.new(
            APP_ID,
            icon_name,
            AppIndicator3.IndicatorCategory.APPLICATION_STATUS,
        )
        self.indicator.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
        self.indicator.set_label("", "")

        self.card = QuotaCardWindow(
            on_refresh=lambda: self.trigger_queries(force=True),
            on_settings=self.open_settings,
            on_quit=self._quit_app,
        )

        # AppIndicator3 (DBusMenu) is rendered by GNOME Shell on left-click;
        # support middle-click direct open via secondary_activate_target,
        # and clean menu items for left-click.
        self.menu = Gtk.Menu()
        item_open = Gtk.MenuItem(label="📊 查看 AI 配额")
        item_open.connect("activate", lambda _: self._open_card())
        self.menu.append(item_open)

        item_cfg = Gtk.MenuItem(label="⚙ 配置与开机自启")
        item_cfg.connect("activate", lambda _: self.open_settings())
        self.menu.append(item_cfg)

        item_quit = Gtk.MenuItem(label="✕ 退出")
        item_quit.connect("activate", lambda _: self._quit_app())
        self.menu.append(item_quit)

        self.menu.show_all()
        self.indicator.set_menu(self.menu)
        self.indicator.set_secondary_activate_target(item_open)

        # Warm up cache immediately on startup and start periodic background timer
        GLib.idle_add(self._initial_warmup)
        self._reset_auto_timer()

    def _quit_app(self):
        if self._timer_id is not None:
            GLib.source_remove(self._timer_id)
            self._timer_id = None
        Gtk.main_quit()

    def _initial_warmup(self):
        self.trigger_queries(force=True)
        return False

    def _reset_auto_timer(self):
        if self._timer_id is not None:
            GLib.source_remove(self._timer_id)
            self._timer_id = None
        if self.auto_refresh_seconds > 0:
            self._timer_id = GLib.timeout_add_seconds(
                self.auto_refresh_seconds, self._on_auto_refresh
            )

    def _on_auto_refresh(self):
        self.trigger_queries(force=True)
        return True

    def _open_card(self):
        self.card.popup_under_icon()
        # Show cached results immediately; only trigger background refresh if
        # auto-refresh is disabled or cache hasn't been populated yet.
        if self.auto_refresh_seconds == 0 or not all(self._has_data.values()):
            self.trigger_queries(force=False)
        return False

    def trigger_queries(self, force=False):
        now = time.monotonic()
        with self._lock:
            if not force and (now - self._last_trigger) < self.cooldown_seconds:
                return
            self._last_trigger = now

            tasks = [
                ("ag", self._run_ag),
                ("cx", self._run_cx),
                ("ds", self._run_ds),
            ]
            started_any = False
            for key, fn in tasks:
                if self._in_flight[key]:
                    continue
                self._in_flight[key] = True
                started_any = True
                if not self._has_data[key]:
                    self._set_initial_loading(key)
                threading.Thread(target=fn, daemon=True).start()
            if started_any and self._last_updated_str:
                self.card.lbl_title.set_text(
                    f"AI 配额 · {self._last_updated_str} 更新 (刷新中...)"
                )

    def _set_initial_loading(self, key):
        if key == "ag":
            self.card.lbl_ag_1.set_text("Gemini 4: 查询中...")
            self.card.lbl_ag_2.set_text("Claude/GPT: 查询中...")
        elif key == "cx":
            self.card.lbl_cx_1.set_text("查询中...")
        elif key == "ds":
            self.card.lbl_ds_text.set_text("查询中...")

    def _stamp_header(self):
        now_str = datetime.now(TZ_CN).strftime("%H:%M")
        self._last_updated_str = now_str
        with self._lock:
            busy = any(self._in_flight.values())
        suffix = " (刷新中...)" if busy else ""
        self.card.lbl_title.set_text(f"AI 配额 · {now_str} 更新{suffix}")

    def _run_ag(self):
        try:
            _, lines = get_antigravity()
        except Exception:
            lines = ["查询异常"]
        finally:
            with self._lock:
                self._in_flight["ag"] = False
        GLib.idle_add(self._apply_ag, lines)

    def _run_cx(self):
        try:
            tag, lines = get_codex()
        except Exception:
            tag, lines = "CX:异常", ["查询异常"]
        finally:
            with self._lock:
                self._in_flight["cx"] = False
        GLib.idle_add(self._apply_cx, tag, lines)

    def _run_ds(self):
        try:
            ds = get_deepseek_structured()
        except Exception:
            ds = {"is_peak": False, "text": "查询异常"}
        finally:
            with self._lock:
                self._in_flight["ds"] = False
        GLib.idle_add(self._apply_ds, ds)

    def _apply_ag(self, lines):
        self._has_data["ag"] = True
        self.card.lbl_ag_1.set_text(lines[0] if len(lines) > 0 else "")
        self.card.lbl_ag_2.set_text(lines[1] if len(lines) > 1 else "")
        self._stamp_header()
        return False

    def _apply_cx(self, tag, lines):
        self._has_data["cx"] = True
        if tag and not tag.startswith("CX:"):
            self.card.lbl_cx_title.set_text(f">_ Codex · {tag}")
        else:
            self.card.lbl_cx_title.set_text(">_ Codex")
        self.card.lbl_cx_1.set_text(lines[0] if lines else "")
        self._stamp_header()
        return False

    def _apply_ds(self, ds):
        self._has_data["ds"] = True
        ctx = self.card.lbl_ds_dot.get_style_context()
        ctx.remove_class("dot-peak")
        ctx.remove_class("dot-offpeak")
        ctx.add_class("dot-peak" if ds["is_peak"] else "dot-offpeak")
        self.card.lbl_ds_text.set_text(ds["text"])
        self._stamp_header()
        return False

    def open_settings(self):
        self.card.hide()
        if self.settings_win is not None:
            self.settings_win.present()
            return

        def on_saved(new_auto_sec, new_cooldown):
            self.auto_refresh_seconds = max(0, new_auto_sec)
            self.cooldown_seconds = max(1, new_cooldown)
            self._reset_auto_timer()
            self.card.popup_under_icon()
            self.trigger_queries(force=True)

        dlg = SettingsDialog(on_saved=on_saved)
        dlg.connect("destroy", lambda _: setattr(self, "settings_win", None))
        self.settings_win = dlg

    def run(self):
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        Gtk.main()


def main():
    parser = argparse.ArgumentParser(description="AI Quota Monitor")
    parser.add_argument("--config", action="store_true", help="打开配置与自启动窗口")
    parser.add_argument("--once", action="store_true", help="输出一次 Argos 格式配额并退出")
    args = parser.parse_args()

    if args.once:
        from argos_cli import main as cli_main
        cli_main()
        return

    if args.config:
        ensure_config_exists()
        dlg = SettingsDialog()
        dlg.connect("destroy", lambda _: Gtk.main_quit())
        Gtk.main()
        return

    QuotaTrayApp().run()


if __name__ == "__main__":
    main()
