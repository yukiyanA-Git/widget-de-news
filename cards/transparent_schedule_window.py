"""
独立して自由に動かせる透過予定カウントダウンウィンドウ (cards/transparent_schedule_window.py)
- OSレベルの完全クリック透過 (WS_EX_TRANSPARENT)
- 外枠・境界線を完全排除した極限のミニマル表示
- フォーマット:
    [予定タイトル]
    あと⦿時間⦿分⦿秒  (または 進行中: 残り⦿分⦿秒 / 直近の予定はありません)
- リアルタイム1秒更新 (秒単位カウントダウン)
- カラーバリエーション (Cyan / White / Amber)
- スケール(文字サイズ)可変
- 時計と連動した統合移動モード (move_mode)
"""

import datetime
from PySide6.QtCore import Qt, QTimer, QPoint, Signal, QThread
from PySide6.QtGui import QPainter, QColor, QFont
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel

from overlay_utils import set_window_click_through
import data_sources


class TransparentScheduleWorker(QThread):
    data_loaded = Signal(list)

    def __init__(self, sync_mode: str, ical_url: str, user_uid: str, local_path: str):
        super().__init__()
        self.sync_mode = sync_mode
        self.ical_url = ical_url
        self.user_uid = user_uid
        self.local_path = local_path

    def run(self):
        events = []
        try:
            if self.sync_mode == "ical":
                events = data_sources.fetch_ical_events(self.ical_url)
            elif self.sync_mode == "chronos":
                events, _ = data_sources.fetch_chronos_data(self.user_uid, self.local_path)
        except Exception as e:
            print(f"TransparentScheduleWorker error: {e}")
        self.data_loaded.emit(events)


class TransparentScheduleWindow(QWidget):
    position_changed = Signal(int, int)

    # カラープリセット
    COLOR_PRESETS = {
        "cyan": {
            "title": "#e0f2fe",
            "time": "#38bdf8",
            "urgent": "#f43f5e"
        },
        "white": {
            "title": "#f8fafc",
            "time": "#ffffff",
            "urgent": "#fb7185"
        },
        "amber": {
            "title": "#fef3c7",
            "time": "#f59e0b",
            "urgent": "#ef4444"
        }
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.move_mode = False
        self.is_dragging = False
        self.drag_start = QPoint()

        self.color_theme = "cyan"
        self.scale_factor = 1.0  # 0.7 ～ 1.6

        self.sync_mode = "chronos"
        self.ical_url = ""
        self.chronos_uid = ""
        self.chronos_local_path = ""
        self.manual_title = "定例ミーティング"
        self.manual_time = "15:00"

        self.calendar_events = []
        self.worker = None

        self.init_window_flags()
        self.init_ui()

        # 1秒ごとにカウントダウン文字を高精度再描画
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.update_countdown_display)
        self.timer.start(500)

        # カレンダー定期取得 (5分ごと)
        self.fetch_timer = QTimer(self)
        self.fetch_timer.timeout.connect(self.request_calendar_fetch)
        self.fetch_timer.start(5 * 60 * 1000)

        self.request_calendar_fetch()
        self.update_countdown_display()

    def init_window_flags(self):
        flags = (
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(180, 50)
        self.resize(260, 68)

    def init_ui(self):
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(6, 4, 6, 4)
        self.layout.setSpacing(2)
        self.layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # ドラッグ用バナー（移動モード時のみ）
        self.drag_banner = QLabel("✥ 予定を移動")
        self.drag_banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drag_banner.setStyleSheet("""
            background: rgba(14, 165, 233, 0.9);
            color: #ffffff;
            font-size: 10px;
            font-weight: bold;
            padding: 3px 8px;
            border-radius: 6px;
        """)
        self.drag_banner.setCursor(Qt.CursorShape.SizeAllCursor)
        self.drag_banner.setVisible(False)
        self.layout.addWidget(self.drag_banner)

        # 予定タイトル表示（外枠なし・テキスト直書き風）
        self.lbl_title = QLabel("予定を読み込み中...")
        self.lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_title.setWordWrap(True)

        # カウントダウン表示（あとX時間Y分Z秒）
        self.lbl_countdown = QLabel("あと --")
        self.lbl_countdown.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.layout.addWidget(self.lbl_title)
        self.layout.addWidget(self.lbl_countdown)

        self.apply_styles()

    def apply_styles(self):
        preset = self.COLOR_PRESETS.get(self.color_theme, self.COLOR_PRESETS["cyan"])
        title_size = int(12 * self.scale_factor)
        time_size = int(14 * self.scale_factor)

        self.lbl_title.setStyleSheet(f"""
            QLabel {{
                font-size: {title_size}px;
                font-weight: 700;
                color: {preset['title']};
                background: transparent;
                border: none;
                font-family: 'Segoe UI', 'Meiryo', sans-serif;
            }}
        """)

        self.lbl_countdown.setStyleSheet(f"""
            QLabel {{
                font-size: {time_size}px;
                font-weight: 800;
                color: {preset['time']};
                background: transparent;
                border: none;
                font-family: 'Consolas', 'Segoe UI', 'Meiryo', monospace;
                letter-spacing: 1px;
            }}
        """)
        # 高さを自動調整
        self.adjustSize()

    def set_color_theme(self, theme_key: str):
        if theme_key in self.COLOR_PRESETS:
            self.color_theme = theme_key
            self.apply_styles()

    def set_scale(self, scale: float):
        self.scale_factor = max(0.6, min(2.0, scale))
        self.apply_styles()

    def showEvent(self, event):
        super().showEvent(event)
        if not self.move_mode:
            set_window_click_through(int(self.winId()), True)

    def set_move_mode(self, enabled: bool):
        self.move_mode = enabled
        self.drag_banner.setVisible(enabled)
        if enabled:
            set_window_click_through(int(self.winId()), False)
            self.setStyleSheet("QWidget { background: rgba(56, 189, 248, 0.12); border: 1px dashed rgba(56, 189, 248, 0.7); border-radius: 10px; }")
        else:
            self.setStyleSheet("")
            set_window_click_through(int(self.winId()), True)
            self.position_changed.emit(self.x(), self.y())
        self.adjustSize()

    def mousePressEvent(self, event):
        if self.move_mode and event.button() == Qt.MouseButton.LeftButton:
            self.is_dragging = True
            self.drag_start = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.is_dragging and self.move_mode:
            self.move(event.globalPosition().toPoint() - self.drag_start)
            event.accept()

    def mouseReleaseEvent(self, event):
        if self.is_dragging:
            self.is_dragging = False
            self.position_changed.emit(self.x(), self.y())
            event.accept()

    def update_countdown_display(self):
        now = datetime.datetime.now()

        # 1. 手動モード
        if self.sync_mode == "manual":
            if not self.manual_title:
                self.lbl_title.setText("直近の予定はありません")
                self.lbl_countdown.setText("予定なし")
                return

            self.lbl_title.setText(self.manual_title)
            if self.manual_time and ":" in self.manual_time:
                try:
                    hh, mm = map(int, self.manual_time.split(":")[:2])
                    target_dt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
                    diff_sec = (target_dt - now).total_seconds()
                    if diff_sec > 0:
                        self.lbl_countdown.setText(self._format_seconds(int(diff_sec)))
                    elif -1800 <= diff_sec <= 0:
                        rem_sec = 1800 + int(diff_sec)
                        self.lbl_countdown.setText(f"進行中 (残り{self._format_seconds(rem_sec, prefix='')})")
                    else:
                        self.lbl_countdown.setText("本日終了")
                except Exception:
                    self.lbl_countdown.setText("時刻形式エラー")
            else:
                self.lbl_countdown.setText("時刻未設定")
            return

        if self.sync_mode == "none":
            self.lbl_title.setText("直近の予定はありません")
            self.lbl_countdown.setText("同期OFF")
            return

        if not self.calendar_events:
            self.lbl_title.setText("直近の予定はありません")
            self.lbl_countdown.setText("予定なし")
            return

        # 2. 進行中チェック
        for ev in self.calendar_events:
            s_dt = ev.get("start")
            e_dt = ev.get("end")
            if not s_dt:
                continue
            if not e_dt:
                e_dt = s_dt + datetime.timedelta(hours=1)

            if s_dt <= now < e_dt:
                title = ev.get("title", "予定")
                self.lbl_title.setText(title)
                if ev.get("is_all_day"):
                    self.lbl_countdown.setText("終日予定 (進行中)")
                else:
                    rem_sec = int((e_dt - now).total_seconds())
                    self.lbl_countdown.setText(f"進行中 (残り{self._format_seconds(rem_sec, prefix='')})")
                return

        # 3. 直近の未来予定 (Upcoming)
        future_evs = [e for e in self.calendar_events if e.get("start") and e["start"] > now]
        if future_evs:
            next_ev = future_evs[0]
            s_dt = next_ev["start"]
            diff_sec = int((s_dt - now).total_seconds())
            title = next_ev.get("title", "予定")
            self.lbl_title.setText(title)

            if next_ev.get("is_all_day"):
                if s_dt.date() == now.date():
                    self.lbl_countdown.setText("本日 (終日)")
                elif s_dt.date() == (now + datetime.timedelta(days=1)).date():
                    self.lbl_countdown.setText("明日 (終日)")
                else:
                    self.lbl_countdown.setText(s_dt.strftime("%m/%d (終日)"))
            else:
                if s_dt.date() == now.date():
                    # 当日の予定: あとX時間Y分Z秒
                    self.lbl_countdown.setText(self._format_seconds(diff_sec))
                elif s_dt.date() == (now + datetime.timedelta(days=1)).date():
                    # 明日の予定
                    self.lbl_countdown.setText(f"明日 {s_dt.strftime('%H:%M')} ({self._format_seconds(diff_sec)})")
                else:
                    self.lbl_countdown.setText(f"{s_dt.strftime('%m/%d %H:%M')} ({self._format_seconds(diff_sec)})")
            return

        self.lbl_title.setText("直近の予定はありません")
        self.lbl_countdown.setText("すべての予定が完了")

    def _format_seconds(self, sec: int, prefix: str = "あと") -> str:
        if sec < 0:
            sec = 0
        h = sec // 3600
        m = (sec % 3600) // 60
        s = sec % 60

        parts = []
        if h > 0:
            parts.append(f"{h}時間")
        if m > 0 or h > 0:
            parts.append(f"{m}分")
        parts.append(f"{s}秒")

        core = "".join(parts)
        return f"{prefix}{core}" if prefix else core

    def request_calendar_fetch(self):
        if hasattr(self, 'worker') and self.worker and self.worker.isRunning():
            return
        self.worker = TransparentScheduleWorker(
            sync_mode=self.sync_mode,
            ical_url=self.ical_url,
            user_uid=self.chronos_uid,
            local_path=self.chronos_local_path
        )
        self.worker.data_loaded.connect(self.on_calendar_data_loaded)
        self.worker.start()

    def on_calendar_data_loaded(self, events: list):
        self.calendar_events = events
        self.update_countdown_display()

    def apply_settings(self, cfg: dict):
        if not cfg:
            return
        self.sync_mode = cfg.get("sync_mode", "chronos")
        self.ical_url = cfg.get("ical_url", "")
        self.chronos_uid = cfg.get("chronos_uid", "")
        self.chronos_local_path = cfg.get("chronos_local_path", "")
        self.manual_title = cfg.get("manual_title", "定例ミーティング")
        self.manual_time = cfg.get("manual_time", "15:00")
        if "sched_scale" in cfg:
            self.set_scale(cfg["sched_scale"])
        if "sched_color" in cfg:
            self.set_color_theme(cfg["sched_color"])
        self.request_calendar_fetch()
