"""
デスクトップ・カード型ウィジェット アプリケーション メイン
- カードの一括管理・配置
- 設定ファイル (config.json) の読み書き
- 全国地域対応 (最寄りアメダス、警報エリア、雨雲レーダー、鉄道路線自動検出)
- アメダスカードの表示切替 (数値パネル / 雨雲レーダー)
- ⚙ 設定ダイアログ連携
- 異変時スマートトースト通知
- Windowsスタートアップ自動起動
- タスクトレイ常駐
"""

import sys
import os
import json
import winreg
import gc
import time
import tempfile
import ctypes
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont, QAction, QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QSystemTrayIcon, QMenu, QMessageBox
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from cards import (
    CARD_CLASSES, NewsCard, DisasterCard, TransitCard, AmedasCard, PcMonitorCard,
    ClockCalendarCard, TransparentClockWindow, TransparentScheduleWindow, ClockOrbSwitch
)
from settings_dialog import SettingsDialog

import location_resolver
import data_sources

def get_app_dir() -> str:
    """実行環境（通常Python実行 または PyInstaller onefile）に応じたベースディレクトリ"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

def get_resource_path(relative_path: str) -> str:
    """PyInstaller の一時展開先 (_MEIPASS) または実行ディレクトリからリソースを取得"""
    meipass = getattr(sys, '_MEIPASS', None)
    if meipass:
        p = os.path.join(meipass, relative_path)
        if os.path.exists(p):
            return p
    return os.path.join(get_app_dir(), relative_path)

def get_config_file_path() -> str:
    """設定ファイルを安定したユーザーディレクトリ(AppData/Roaming)に保存する"""
    appdata = os.environ.get("APPDATA")
    if appdata:
        cfg_dir = os.path.join(appdata, "widget_de_news")
        try:
            os.makedirs(cfg_dir, exist_ok=True)
            return os.path.join(cfg_dir, "config.json")
        except Exception:
            pass
    return os.path.join(get_app_dir(), "config.json")

def is_running_from_temp() -> bool:
    """ZIP内直接起動など、一時フォルダ(Temp)配下からの実行かどうかを判定"""
    if not getattr(sys, 'frozen', False):
        return False
    exe_path = os.path.abspath(sys.executable).lower()
    temp_dir = os.path.abspath(tempfile.gettempdir()).lower()
    return exe_path.startswith(temp_dir) or "\\appdata\\local\\temp\\" in exe_path

SINGLE_INSTANCE_KEY = "widget_de_news_single_instance_v1"
CONFIG_FILE = get_config_file_path()
APP_REG_NAME = "widgetでnews"
ICON_PATH = get_resource_path(os.path.join("assets", "app_icon.png"))

def get_app_icon() -> QIcon:
    """アプリアイコンを取得 (なければ動的生成)"""
    if os.path.exists(ICON_PATH):
        return QIcon(ICON_PATH)

    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(59, 130, 246))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(4, 4, 56, 56, 16, 16)
    painter.setPen(QColor(255, 255, 255))
    font = QFont("Segoe UI", 26, QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "W")
    painter.end()
    return QIcon(pixmap)


class WidgetApp:
    def __init__(self):
        self.app = QApplication.instance() or QApplication(sys.argv)
        self.app.setQuitOnLastWindowClosed(False)

        self.app.setApplicationName("widgetでnews")
        self.app.setWindowIcon(get_app_icon())

        self.cards = {}
        self.card_types = {}
        self._saved_card_states = {}
        self._active_settings_dlg = None

        # 二重起動防止用ローカルサーバーを開始
        QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
        self.instance_server = QLocalServer(self.app)
        self.instance_server.newConnection.connect(self._on_new_instance_connection)
        self.instance_server.listen(SINGLE_INSTANCE_KEY)

        # 初期地域解決 (サンプル・デフォルト: 東京都新宿区)
        default_loc = location_resolver.resolve_location("東京都新宿区")

        self.settings = {
            "location_query": "東京都新宿区",
            "location_data": default_loc,
            "amedas_show_metrics": True,
            "amedas_show_radar": True,
            "update_interval_minutes": 10,
            "opacity": 0.94,
            "smart_notify": True,
            "auto_startup": False,
            "show_launcher_on_startup": True,
            "custom_news_sources": [],
            "news_cards": [
                {"id": "news_1", "source": "yahoo_top", "enabled": True}
            ],
            "enabled_cards": ["disaster", "amedas", "transit", "pc_monitor", "news", "clock_calendar"],
            "calendar_settings": {
                "clock_mode": "digital",
                "show_seconds": True,
                "sync_mode": "chronos",
                "ical_url": "",
                "chronos_uid": "",
                "chronos_local_path": "",
                "manual_title": "",
                "manual_time": "",
                "show_stickies": True
            },
            "selected_transit_lines": [l["name"] for l in default_loc["available_lines"] if l.get("default", True)]
        }


        self._prev_trouble_lines = set()
        self._prev_warnings = set()

        # 透過時計ウィンドウ ＆ 独立透過予定ウィンドウ ＆ 独立○スイッチ
        self.clock_window = TransparentClockWindow()
        self.schedule_window = TransparentScheduleWindow()
        self.orb_switch = ClockOrbSwitch()

        # 統合移動モード (時計と予定の両方を同時に移動モード切替)
        self.orb_switch.move_mode_toggled.connect(self.clock_window.set_move_mode)
        self.orb_switch.move_mode_toggled.connect(self.schedule_window.set_move_mode)

        # 時計操作
        self.orb_switch.mode_changed.connect(self.clock_window.set_mode)
        self.orb_switch.style_changed.connect(self.on_orb_style_changed)
        self.orb_switch.clock_scale_changed.connect(self.on_clock_scale_changed)
        self.orb_switch.sw_action.connect(self.clock_window.handle_sw_action)
        self.orb_switch.timer_action.connect(self.clock_window.handle_timer_action)

        # 予定操作
        self.orb_switch.schedule_toggled.connect(self.on_orb_schedule_toggled)
        self.orb_switch.sched_scale_changed.connect(self.on_sched_scale_changed)
        self.orb_switch.sched_color_changed.connect(self.on_sched_color_changed)

        # ウィジェット非表示・終了ボタン
        self.orb_switch.close_requested.connect(self.on_clock_widget_closed)

        # リンク・設定ダイアログ
        self.orb_switch.settings_requested.connect(self.open_settings_dialog)
        self.orb_switch.chronos_requested.connect(lambda: QDesktopServices.openUrl(QUrl("https://chronos-app-d149d.web.app/")))

        # 位置記憶
        self.clock_window.position_changed.connect(self.on_clock_pos_changed)
        self.schedule_window.position_changed.connect(self.on_schedule_pos_changed)
        self.orb_switch.position_changed.connect(self.on_orb_pos_changed)

        self.init_tray()
        self.load_config()

        self.auto_refresh_timer = QTimer()
        self.auto_refresh_timer.timeout.connect(self.refresh_all_cards)
        self.apply_update_interval(self.settings.get("update_interval_minutes", 10))


        # 起動時の表示 (設定がON、または表示中カードが1つもない場合は必ずコントロールセンターを開く)
        any_visible = any(c.isVisible() for c in self.cards.values())
        if self.settings.get("show_launcher_on_startup", True) or not any_visible:
            QTimer.singleShot(150, self.open_settings_dialog)

        # 一時フォルダ(ZIP内直接起動等)からの起動を検知した場合は案内を表示
        if is_running_from_temp():
            QTimer.singleShot(400, self._warn_temp_launch)

    def _warn_temp_launch(self):
        msg = QMessageBox()
        msg.setWindowFlags(msg.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        msg.setIcon(QMessageBox.Icon.Warning)
        msg.setWindowTitle("展開してから起動してください - widgetでnews")
        msg.setText(
            "ZIPファイルの中から直接起動されたか、一時フォルダから実行されています。\n\n"
            "設定自体は AppData フォルダに自動保存されますが、次回起動や安定した動作のため、\n"
            "ZIPファイルを任意のフォルダ（デスクトップやドキュメント等）へ\n"
            "すべて展開（解凍）してから「widgetでnews.exe」を起動してください。"
        )
        msg.exec()

    def _on_new_instance_connection(self):
        socket = self.instance_server.nextPendingConnection()
        if socket:
            socket.waitForReadyRead(200)
            data = bytes(socket.readAll()).decode("utf-8", errors="ignore")
            socket.close()
            socket.deleteLater()
            if "SHOW_SETTINGS" in data or not data:
                self.open_settings_dialog()

    def init_tray(self):
        self.tray = QSystemTrayIcon(get_app_icon(), self.app)
        self.tray.setToolTip("widgetでnews（クリックで設定を開く / 右クリックでメニュー）")
        self.tray.activated.connect(self.on_tray_activated)

        menu = QMenu()

        act_settings = QAction("⚙️ 設定を開く (ウィジェット管理・地域)", menu)
        act_settings.triggered.connect(self.open_settings_dialog)
        menu.addAction(act_settings)

        add_menu = menu.addMenu("➕ カードを追加")
        for key, info in CARD_CLASSES.items():
            act = QAction(f"{info['icon']} {info['name']}", menu)
            act.triggered.connect(lambda checked, k=key: self.create_card(k, auto_show=True))
            add_menu.addAction(act)

        menu.addSeparator()

        act_refresh = QAction("🔄 すべて更新", menu)
        act_refresh.triggered.connect(self.refresh_all_cards)
        menu.addAction(act_refresh)

        self.act_toggle_visible = QAction("👀 すべて非表示", menu)
        self.act_toggle_visible.triggered.connect(self.toggle_all_visibility)
        menu.addAction(self.act_toggle_visible)

        menu.addSeparator()

        act_exit = QAction("✕ 終了", menu)
        act_exit.triggered.connect(self.exit_app)
        menu.addAction(act_exit)

        self.tray.setContextMenu(menu)
        self.tray.show()

    def on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.open_settings_dialog()

    def _position_new_card(self, card):
        screen = self.app.primaryScreen()
        screen_geo = screen.availableGeometry() if screen else self.app.screens()[0].availableGeometry()
        card_w = card.width() if card.width() > 100 else 330
        card_h = card.height() if card.height() > 100 else 260

        offset = (len(self.cards) % 6) * 35
        x = max(screen_geo.left() + 40, screen_geo.right() - card_w - 60 - offset)
        y = min(screen_geo.bottom() - card_h - 60, screen_geo.top() + 60 + offset)
        card.move(x, y)

    def create_card(self, card_type: str, card_id: str = None, state: dict = None, auto_show: bool = True):
        if card_id is None:
            count = sum(1 for t in self.card_types.values() if t == card_type) + 1
            card_id = f"{card_type}_{count}"

        card_info = CARD_CLASSES.get(card_type)
        if not card_info:
            return None

        cls = card_info["class"]
        card = cls(card_id=card_id)
        card.setWindowIcon(get_app_icon())
        card.closed.connect(self.on_card_closed)
        card.settings_requested.connect(self.open_settings_dialog)

        # 全体設定の透明度を適用
        card.set_card_opacity(self.settings.get("opacity", 0.94))

        loc = self.settings.get("location_data", {})

        # アメダスカード
        if isinstance(card, AmedasCard):
            card.set_location(
                loc.get("amedas_code", "44071"),
                loc.get("amedas_name", "練馬"),
                loc.get("lat", 35.69384),
                loc.get("lon", 139.70355),
                location_name=loc.get("display_name", "東京都新宿区")
            )
            card.apply_display_options(
                self.settings.get("amedas_show_metrics", True),
                self.settings.get("amedas_show_radar", True)
            )

        # 防災カード
        if isinstance(card, DisasterCard):
            card.set_location(
                loc.get("office_code", "130000"),
                loc.get("display_name", "東京都新宿区")
            )
            card.data_loaded.connect(self.check_disaster_warnings)

        # 路線カード
        if isinstance(card, TransitCard):
            feed_url = loc.get("transit_feed_url", "https://transit.yahoo.co.jp/diainfo/area/4")
            available = loc.get("available_lines", [])
            selected = self.settings.get("selected_transit_lines")
            card.set_regional_transit(feed_url, available, selected, location_name=loc.get("display_name", "東京都新宿区"))
            card.data_loaded.connect(self.check_transit_troubles)

        # ニュースカード
        if isinstance(card, NewsCard):
            custom_sources = self.settings.get("custom_news_sources", [])
            card.set_custom_sources(custom_sources)
            all_srcs = data_sources.get_all_news_sources(custom_sources)
            for nc in self.settings.get("news_cards", []):
                if nc.get("id") == card_id and nc.get("source"):
                    card.set_selected_source(nc["source"])
                    s_name = all_srcs.get(nc["source"], {}).get("name", nc["source"])
                    card.set_card_title(f"ニュース ({s_name})")
                    break

        # 時計＆カレンダー予定カード
        if isinstance(card, ClockCalendarCard):
            card.apply_calendar_settings(self.settings.get("calendar_settings", {}))

        if state:

            card.apply_state(state)
        else:
            self._position_new_card(card)

        self.cards[card_id] = card
        self.card_types[card_id] = card_type
        if auto_show:
            card.show()
        else:
            card.hide()
        return card

    def on_card_closed(self, card_id: str):
        if card_id in self.cards:
            ctype = self.card_types.get(card_id)
            if ctype == "news":
                for nc in self.settings.get("news_cards", []):
                    if nc.get("id") == card_id:
                        nc["enabled"] = False
            elif ctype and "enabled_cards" in self.settings:
                remaining_same_type = [cid for cid, t in self.card_types.items() if t == ctype and cid != card_id]
                if not remaining_same_type and ctype in self.settings["enabled_cards"]:
                    self.settings["enabled_cards"].remove(ctype)

            del self.cards[card_id]
            del self.card_types[card_id]
            self.save_config()

    def on_clock_pos_changed(self, x: int, y: int):
        self.settings["clock_pos"] = {"x": x, "y": y}
        self.save_config()

    def on_schedule_pos_changed(self, x: int, y: int):
        self.settings["schedule_pos"] = {"x": x, "y": y}
        self.save_config()

    def on_orb_pos_changed(self, x: int, y: int):
        self.settings["orb_pos"] = {"x": x, "y": y}
        self.save_config()

    def on_orb_style_changed(self, style_name: str):
        if "calendar_settings" not in self.settings:
            self.settings["calendar_settings"] = {}
        self.settings["calendar_settings"]["clock_style"] = style_name
        if hasattr(self, 'clock_window'):
            self.clock_window.set_clock_style(style_name)
        self.save_config()

    def on_clock_scale_changed(self, scale: float):
        if "calendar_settings" not in self.settings:
            self.settings["calendar_settings"] = {}
        self.settings["calendar_settings"]["clock_scale"] = scale
        if hasattr(self, 'clock_window'):
            self.clock_window.apply_clock_scale(scale)
        self.save_config()

    def on_sched_scale_changed(self, scale: float):
        if "calendar_settings" not in self.settings:
            self.settings["calendar_settings"] = {}
        self.settings["calendar_settings"]["sched_scale"] = scale
        if hasattr(self, 'schedule_window'):
            self.schedule_window.set_scale(scale)
        self.save_config()

    def on_sched_color_changed(self, color_key: str):
        if "calendar_settings" not in self.settings:
            self.settings["calendar_settings"] = {}
        self.settings["calendar_settings"]["sched_color"] = color_key
        if hasattr(self, 'schedule_window'):
            self.schedule_window.set_color_theme(color_key)
        self.save_config()

    def on_orb_schedule_toggled(self, visible: bool):
        if "calendar_settings" not in self.settings:
            self.settings["calendar_settings"] = {}
        self.settings["calendar_settings"]["show_schedule"] = visible
        if hasattr(self, 'schedule_window'):
            if visible and "clock_calendar" in self.settings.get("enabled_cards", []):
                self.schedule_window.show()
            else:
                self.schedule_window.hide()
        self.save_config()

    def on_clock_widget_closed(self):
        """リモコンパネルの✕ボタン押下時: 時計・予定・○スイッチを非表示にし、enabled_cardsから除外"""
        if hasattr(self, 'clock_window'):
            self.clock_window.hide()
        if hasattr(self, 'schedule_window'):
            self.schedule_window.hide()
        if hasattr(self, 'orb_switch'):
            self.orb_switch.hide()

        if "enabled_cards" in self.settings and "clock_calendar" in self.settings["enabled_cards"]:
            self.settings["enabled_cards"].remove("clock_calendar")
        self.save_config()

    def refresh_all_cards(self):
        for card in self.cards.values():
            card.request_refresh()
        if hasattr(self, 'schedule_window'):
            self.schedule_window.request_calendar_fetch()
        import gc
        gc.collect()

    def toggle_all_visibility(self):
        clock_visible = hasattr(self, 'clock_window') and self.clock_window.isVisible()
        any_visible = any(c.isVisible() for c in self.cards.values()) or clock_visible
        if any_visible:
            for c in self.cards.values():
                c.hide()
            if hasattr(self, 'clock_window'):
                self.clock_window.hide()
            if hasattr(self, 'schedule_window'):
                self.schedule_window.hide()
            if hasattr(self, 'orb_switch'):
                self.orb_switch.hide()
            self.act_toggle_visible.setText("👀 すべて表示")
        else:
            for c in self.cards.values():
                c.show()
            if "clock_calendar" in self.settings.get("enabled_cards", []):
                if hasattr(self, 'clock_window'):
                    self.clock_window.show()
                if hasattr(self, 'schedule_window') and self.settings.get("calendar_settings", {}).get("show_schedule", True):
                    self.schedule_window.show()
                if hasattr(self, 'orb_switch'):
                    self.orb_switch.show()
            self.act_toggle_visible.setText("👀 すべて非表示")


    def _bring_dialog_to_front(self, widget):
        """カード等の最前面ウィンドウより確実に手前に表示する"""
        widget.show()
        widget.raise_()
        widget.activateWindow()
        try:
            hwnd = int(widget.winId())
            # HWND_TOPMOST = -1, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW = 0x0043
            ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)
        except Exception:
            pass

    def open_settings_dialog(self):
        if self._active_settings_dlg is not None:
            self._bring_dialog_to_front(self._active_settings_dlg)
            return

        dlg = SettingsDialog(self.settings)
        dlg.setWindowFlags(dlg.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self._active_settings_dlg = dlg
        dlg.opacity_preview.connect(self.preview_opacity)
        dlg.settings_changed.connect(self.apply_new_settings)
        QTimer.singleShot(50, lambda: self._active_settings_dlg and self._bring_dialog_to_front(self._active_settings_dlg))
        dlg.exec()
        self._active_settings_dlg = None
        dlg.deleteLater()
        gc.collect()

    def preview_opacity(self, opacity: float):
        for card in self.cards.values():
            card.set_card_opacity(opacity)

    def apply_new_settings(self, new_settings: dict):
        self.settings.update(new_settings)

        # 1. 透明度
        op = self.settings.get("opacity", 0.94)
        for card in self.cards.values():
            card.set_card_opacity(op)

        # 2. 自動更新間隔
        self.apply_update_interval(self.settings.get("update_interval_minutes", 10))

        # 3. 地域設定の伝搬
        loc = self.settings.get("location_data", {})
        st_code = loc.get("amedas_code", "44071")
        st_name = loc.get("amedas_name", "練馬")
        lat = loc.get("lat", 35.708893)
        lon = loc.get("lon", 139.662872)
        office_code = loc.get("office_code", "130000")
        area_name = loc.get("display_name", "東京都新宿区")
        feed_url = loc.get("transit_feed_url", "https://transit.yahoo.co.jp/diainfo/area/4")
        available = loc.get("available_lines", [])
        selected_lines = self.settings.get("selected_transit_lines")

        show_metrics = self.settings.get("amedas_show_metrics", True)
        show_radar = self.settings.get("amedas_show_radar", True)

        for card in self.cards.values():
            if isinstance(card, AmedasCard):
                card.set_location(st_code, st_name, lat, lon, location_name=area_name)
                card.apply_display_options(show_metrics, show_radar)
            elif isinstance(card, DisasterCard):
                card.set_location(office_code, area_name)
            elif isinstance(card, TransitCard):
                card.set_regional_transit(feed_url, available, selected_lines, location_name=area_name)

        # 4. カスタムニュースソースの伝搬
        custom_sources = self.settings.get("custom_news_sources", [])
        all_srcs = data_sources.get_all_news_sources(custom_sources)
        for card in self.cards.values():
            if isinstance(card, NewsCard):
                card.set_custom_sources(custom_sources)

        # 4.5 透過時計 ＆ 独立透過予定 ＆ 独立○スイッチ設定の伝搬・表示制御
        cal_cfg = self.settings.get("calendar_settings", {})
        if hasattr(self, 'clock_window'):
            self.clock_window.apply_settings(cal_cfg)
        if hasattr(self, 'schedule_window'):
            self.schedule_window.apply_settings(cal_cfg)

        if hasattr(self, 'orb_switch'):
            self.orb_switch.panel.set_schedule_visible(cal_cfg.get("show_schedule", True))
            if "clock_style" in cal_cfg:
                self.orb_switch.panel.on_style_clicked(cal_cfg["clock_style"])
            if "clock_scale" in cal_cfg:
                self.orb_switch.panel.slider_clock.setValue(int(cal_cfg["clock_scale"] * 100))
            if "sched_scale" in cal_cfg:
                self.orb_switch.panel.slider_sched.setValue(int(cal_cfg["sched_scale"] * 100))
            if "sched_color" in cal_cfg:
                self.orb_switch.panel.on_sched_color_clicked(cal_cfg["sched_color"])

        if "clock_calendar" in self.settings.get("enabled_cards", []):
            if hasattr(self, 'clock_window'):
                self.clock_window.show()
            if hasattr(self, 'schedule_window'):
                if cal_cfg.get("show_schedule", True):
                    self.schedule_window.show()
                else:
                    self.schedule_window.hide()
            if hasattr(self, 'orb_switch'):
                self.orb_switch.show()
        else:
            if hasattr(self, 'clock_window'):
                self.clock_window.hide()
            if hasattr(self, 'schedule_window'):
                self.schedule_window.hide()
            if hasattr(self, 'orb_switch'):
                self.orb_switch.hide()

        for card in self.cards.values():
            if isinstance(card, ClockCalendarCard):
                card.apply_calendar_settings(cal_cfg)

        # 5. 固定カードの反映 (disaster, amedas, transit, pc_monitor)
        enabled_types = set(self.settings.get("enabled_cards", []))
        for ctype in ["disaster", "amedas", "transit", "pc_monitor"]:
            card_instances = [c for cid, c in self.cards.items() if self.card_types.get(cid) == ctype]
            if ctype in enabled_types:
                if card_instances:
                    for c in card_instances:
                        c.show()
                else:
                    cid = f"{ctype}_1"
                    self.create_card(ctype, card_id=cid, state=self._saved_card_states.get(cid), auto_show=True)
            else:
                for c in card_instances:
                    c.hide()



        # 6. 複数ニュースカードの同期 (追加 / メディア変更 / 削除 / 表示)
        news_configs = self.settings.get("news_cards", [])
        configured_news_ids = {nc["id"] for nc in news_configs}

        # 削除されたニュースカードの破棄
        for cid in list(self.cards.keys()):
            if self.card_types.get(cid) == "news" and cid not in configured_news_ids:
                c = self.cards.pop(cid)
                del self.card_types[cid]
                c.close()
                c.deleteLater()

        # 設定された各ニュースカードの同期
        for nc in news_configs:
            cid = nc.get("id")
            src = nc.get("source", "yahoo_top")
            is_enabled = nc.get("enabled", True) and ("news" in enabled_types)

            if cid in self.cards:
                card = self.cards[cid]
                if isinstance(card, NewsCard):
                    card.set_selected_source(src)
                    s_name = all_srcs.get(src, {}).get("name", src)
                    card.set_card_title(f"ニュース ({s_name})")
                if is_enabled:
                    card.show()
                else:
                    card.hide()
            else:
                if is_enabled:
                    card = self.create_card("news", card_id=cid, auto_show=True)
                    if card and isinstance(card, NewsCard):
                        card.set_selected_source(src)
                        s_name = all_srcs.get(src, {}).get("name", src)
                        card.set_card_title(f"ニュース ({s_name})")

        # 7. スタートアップ登録
        self.apply_startup_setting(self.settings.get("auto_startup", False))

        self.save_config()

    def apply_update_interval(self, minutes: int):
        self.auto_refresh_timer.stop()
        if minutes > 0:
            self.auto_refresh_timer.start(minutes * 60 * 1000)

    def apply_startup_setting(self, enable: bool):
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_ALL_ACCESS) as key:
                if enable:
                    if getattr(sys, 'frozen', False):
                        cmd = f'"{sys.executable}"'
                    else:
                        script_path = os.path.abspath(__file__)
                        cmd = f'pyw "{script_path}"'
                    winreg.SetValueEx(key, APP_REG_NAME, 0, winreg.REG_SZ, cmd)
                else:
                    try:
                        winreg.DeleteValue(key, APP_REG_NAME)
                    except FileNotFoundError:
                        pass
        except Exception as e:
            print(f"Error managing startup registry: {e}")

    def check_transit_troubles(self, lines: list):
        if not self.settings.get("smart_notify", True):
            return

        current_troubles = {l["name"]: l["status"] for l in lines if l.get("is_trouble")}
        current_names = set(current_troubles.keys())

        new_troubles = current_names - self._prev_trouble_lines
        if new_troubles:
            msg_lines = [f"• {name}: {current_troubles[name]}" for name in new_troubles]
            self.tray.showMessage(
                "🚆 鉄道運行情報 (異変検知)",
                "\n".join(msg_lines),
                QSystemTrayIcon.MessageIcon.Warning,
                6000
            )

        self._prev_trouble_lines = current_names

    def check_disaster_warnings(self, data: dict):
        if not self.settings.get("smart_notify", True):
            return

        current_warnings = set(data.get("warnings", []))
        new_warnings = current_warnings - self._prev_warnings
        if new_warnings:
            area_name = self.settings.get("location_data", {}).get("display_name", "設定地域")
            self.tray.showMessage(
                f"⚠️ 気象警報発表 ({area_name})",
                f"{area_name}に以下の警報が発表されました:\n" + "・".join(new_warnings),
                QSystemTrayIcon.MessageIcon.Critical,
                7000
            )

        self._prev_warnings = current_warnings

    def load_config(self):
        show_launcher = self.settings.get("show_launcher_on_startup", True)
        saved_states = {}
        target_config = CONFIG_FILE
        if not os.path.exists(target_config):
            legacy_cfg = os.path.join(get_app_dir(), "config.json")
            if os.path.exists(legacy_cfg):
                target_config = legacy_cfg
            else:
                bundled_cfg = get_resource_path("config.json")
                if os.path.exists(bundled_cfg):
                    target_config = bundled_cfg
                else:
                    sample_cfg = os.path.join(get_app_dir(), "config.sample.json")
                    if os.path.exists(sample_cfg):
                        target_config = sample_cfg
                    else:
                        bundled_sample = get_resource_path("config.sample.json")
                        if os.path.exists(bundled_sample):
                            target_config = bundled_sample

        if os.path.exists(target_config):
            try:
                with open(target_config, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if "settings" in data:
                        self.settings.update(data["settings"])
                    show_launcher = self.settings.get("show_launcher_on_startup", True)

                    for item in data.get("cards", []):
                        if "id" in item and "state" in item:
                            saved_states[item["id"]] = item["state"]
            except Exception as e:
                print(f"Error loading config: {e}")

        self._saved_card_states = dict(saved_states)

        # 固定カード（disaster, amedas, transit, pc_monitor）の生成・状態復元（メモリ削減のためONのみ生成）
        enabled_types = set(self.settings.get("enabled_cards", ["disaster", "amedas", "transit", "pc_monitor", "news", "clock_calendar"]))
        for ctype in ["disaster", "amedas", "transit", "pc_monitor"]:
            cid = f"{ctype}_1"
            if ctype in enabled_types:
                st = saved_states.get(cid)
                self.create_card(ctype, card_id=cid, state=st, auto_show=True)

        # 透過時計ウィンドウ ＆ 独立透過予定ウィンドウ ＆ 独立○スイッチの復元
        screen = self.app.primaryScreen()
        geo = screen.availableGeometry() if screen else self.app.screens()[0].availableGeometry()

        clock_pos = self.settings.get("clock_pos", {})
        if clock_pos.get("x") is not None and clock_pos.get("y") is not None:
            self.clock_window.move(clock_pos["x"], clock_pos["y"])
        else:
            self.clock_window.move(max(50, geo.right() - 280), max(50, geo.top() + 60))

        sched_pos = self.settings.get("schedule_pos", {})
        if sched_pos.get("x") is not None and sched_pos.get("y") is not None:
            self.schedule_window.move(sched_pos["x"], sched_pos["y"])
        else:
            # デフォルトは時計の少し下
            self.schedule_window.move(max(50, geo.right() - 290), max(50, geo.top() + 190))

        orb_pos = self.settings.get("orb_pos", {})
        if orb_pos.get("x") is not None and orb_pos.get("y") is not None:
            self.orb_switch.move(orb_pos["x"], orb_pos["y"])
        else:
            self.orb_switch.move(max(50, geo.right() - 70), max(50, geo.bottom() - 100))

        cal_cfg = self.settings.get("calendar_settings", {})
        self.clock_window.apply_settings(cal_cfg)
        self.schedule_window.apply_settings(cal_cfg)

        self.orb_switch.panel.set_schedule_visible(cal_cfg.get("show_schedule", True))
        if "clock_style" in cal_cfg:
            self.orb_switch.panel.on_style_clicked(cal_cfg["clock_style"])
        if "clock_scale" in cal_cfg:
            self.orb_switch.panel.slider_clock.setValue(int(cal_cfg["clock_scale"] * 100))
        if "sched_scale" in cal_cfg:
            self.orb_switch.panel.slider_sched.setValue(int(cal_cfg["sched_scale"] * 100))
        if "sched_color" in cal_cfg:
            self.orb_switch.panel.on_sched_color_clicked(cal_cfg["sched_color"])

        if "clock_calendar" in enabled_types:
            self.clock_window.show()
            if cal_cfg.get("show_schedule", True):
                self.schedule_window.show()
            else:
                self.schedule_window.hide()
            self.orb_switch.show()
        else:
            self.clock_window.hide()
            self.schedule_window.hide()
            self.orb_switch.hide()



        # 複数ニュースカードの生成・状態復元
        news_configs = self.settings.get("news_cards", [])
        if not news_configs:
            news_configs = [{"id": "news_1", "source": "yahoo_top", "enabled": True}]
            self.settings["news_cards"] = news_configs

        custom_sources = self.settings.get("custom_news_sources", [])
        all_srcs = data_sources.get_all_news_sources(custom_sources)

        for nc in news_configs:
            cid = nc.get("id", "news_1")
            st = saved_states.get(cid)
            is_enabled = nc.get("enabled", True) and ("news" in enabled_types)
            card = self.create_card("news", card_id=cid, state=st, auto_show=is_enabled)
            if card and isinstance(card, NewsCard):
                src = nc.get("source", "yahoo_top")
                card.set_selected_source(src)
                s_name = all_srcs.get(src, {}).get("name", src)
                card.set_card_title(f"ニュース ({s_name})")

    def init_default_layout(self, auto_show: bool = False):
        screen = self.app.primaryScreen()
        screen_geo = screen.availableGeometry() if screen else self.app.screens()[0].availableGeometry()

        card_width = 330
        margin_right = 20
        margin_top = 30
        gap = 12

        start_x = screen_geo.right() - card_width - margin_right
        cur_y = screen_geo.top() + margin_top

        card_configs = [
            ("disaster", 220),
            ("amedas", 290),
            ("transit", 230),
            ("pc_monitor", 210),
            ("news", 280),
            ("clock_calendar", 240),
        ]


        for ctype, h in card_configs:
            if cur_y + h > screen_geo.bottom() - 20:
                start_x -= (card_width + gap)
                cur_y = screen_geo.top() + margin_top

            self.create_card(ctype, f"{ctype}_1", {
                "x": start_x, "y": cur_y, "width": card_width, "height": h, "font_size": 12, "is_pinned": True
            }, auto_show=auto_show)
            cur_y += h + gap

        self.save_config()

    def save_config(self):
        if "news_cards" in self.settings:
            for nc in self.settings["news_cards"]:
                cid = nc.get("id")
                if cid in self.cards and isinstance(self.cards[cid], NewsCard):
                    nc["source"] = self.cards[cid].current_source

        data = {
            "settings": self.settings,
            "cards": []
        }
        for card_id, card in self.cards.items():
            c_type = self.card_types.get(card_id)
            if c_type:
                st = card.get_state()
                self._saved_card_states[card_id] = st
                data["cards"].append({
                    "id": card_id,
                    "type": c_type,
                    "state": st
                })
        # 遅延生成で未インスタンス化のカード状態も保持
        for card_id, st in self._saved_card_states.items():
            if card_id not in self.cards:
                c_type = card_id.rsplit("_", 1)[0] if "_" in card_id else card_id
                if c_type in ("disaster", "amedas", "transit", "pc_monitor"):
                    data["cards"].append({
                        "id": card_id,
                        "type": c_type,
                        "state": st
                    })
        try:
            os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Error saving config: {e}")

    def exit_app(self):
        self.save_config()
        if hasattr(self, "tray") and self.tray:
            self.tray.hide()
        for card_id, card in list(self.cards.items()):
            try:
                card.closed.disconnect()
            except Exception:
                pass
            try:
                card.close()
            except Exception:
                pass
        self.cards.clear()
        self.app.quit()

    def run(self):
        self.app.aboutToQuit.connect(self.save_config)
        return self.app.exec()


_instance_mutex = None

def acquire_single_instance_mutex() -> bool:
    """Windows Named Mutex による高速・確実な二重起動防止"""
    global _instance_mutex
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _instance_mutex = kernel32.CreateMutexW(None, False, "Local\\widget_de_news_single_instance_mutex_v1")
        last_err = ctypes.get_last_error()
        if last_err == 183:  # ERROR_ALREADY_EXISTS
            return False
    except Exception:
        pass
    return True


if __name__ == "__main__":
    qt_app = QApplication.instance() or QApplication(sys.argv)
    if not acquire_single_instance_mutex():
        for _ in range(15):
            probe_socket = QLocalSocket()
            probe_socket.connectToServer(SINGLE_INSTANCE_KEY)
            if probe_socket.waitForConnected(200):
                probe_socket.write(b"SHOW_SETTINGS")
                probe_socket.waitForBytesWritten(300)
                probe_socket.disconnectFromServer()
                break
            time.sleep(0.2)
        sys.exit(0)

    app = WidgetApp()
    sys.exit(app.run())
