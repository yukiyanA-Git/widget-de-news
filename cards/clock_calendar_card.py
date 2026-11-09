"""
時計 ＆ カレンダー予定（Chronos / Google連携）カード (cards/clock_calendar_card.py)
- 表示モード切替: デジタル時計 / アナログ時計 / タイマー(ポモドーロ) / ストップウォッチ
- カレンダー予定カウントダウン:
  * Googleカレンダー等 (iCal非公開URL)
  * Chronos連携 (Firebase Firestore / ローカルJSON)
  * 手動予定入力
- Chronos 付箋 (ToDo) ティッカー表示
- ダークグラスモーフィズムデザイン
"""

import os
import sys
import datetime
from PySide6.QtCore import Qt, QTimer, QTime, QPoint, QPointF, QRectF, Signal, QThread, QUrl
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QPolygonF, QDesktopServices, QLinearGradient
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QSizePolicy, QStackedWidget
)

from widget_window import WidgetWindow
import data_sources


class AnalogClockDial(QWidget):
    """ベクター描画のアナログ時計文字盤"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(80, 80)
        self.show_seconds = True

    def set_show_seconds(self, show: bool):
        self.show_seconds = show
        self.update()

    def paintEvent(self, event):
        now = datetime.datetime.now()
        hour = now.hour % 12
        minute = now.minute
        second = now.second
        ms = now.microsecond // 1000

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        side = min(self.width(), self.height())
        cx = self.width() / 2.0
        cy = self.height() / 2.0
        radius = (side / 2.0) - 6.0
        if radius < 20:
            return

        # 文字盤の背景 (グラデーション)
        gradient = QLinearGradient(cx - radius, cy - radius, cx + radius, cy + radius)
        gradient.setColorAt(0.0, QColor(30, 41, 59, 220))
        gradient.setColorAt(1.0, QColor(15, 23, 42, 240))
        painter.setBrush(QBrush(gradient))
        painter.setPen(QPen(QColor(148, 163, 184, 80), 1.5))
        painter.drawEllipse(QRectF(cx - radius, cy - radius, radius * 2, radius * 2))

        # 目盛り描画
        painter.save()
        painter.translate(cx, cy)

        for i in range(12):
            is_major = (i % 3 == 0)
            pen_color = QColor(241, 245, 249, 220) if is_major else QColor(148, 163, 184, 120)
            pen_width = 2.0 if is_major else 1.0
            tick_len = radius * 0.14 if is_major else radius * 0.08
            pen = QPen(pen_color)
            pen.setWidthF(pen_width)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(0, int(-radius + 4), 0, int(-radius + 4 + tick_len))
            painter.rotate(30.0)

        # 時針
        painter.save()
        hour_angle = (hour + minute / 60.0 + second / 3600.0) * 30.0
        painter.rotate(hour_angle)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(248, 250, 252, 230)))
        # 幅広の丸みある針
        h_len = radius * 0.52
        hour_poly = QPolygonF([
            QPointF(-3, 6),
            QPointF(3, 6),
            QPointF(2, -h_len),
            QPointF(-2, -h_len)
        ])
        painter.drawPolygon(hour_poly)
        painter.restore()

        # 分針
        painter.save()
        min_angle = (minute + second / 60.0) * 6.0
        painter.rotate(min_angle)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(56, 189, 248, 240)))
        m_len = radius * 0.74
        min_poly = QPolygonF([
            QPointF(-2.5, 8),
            QPointF(2.5, 8),
            QPointF(1.5, -m_len),
            QPointF(-1.5, -m_len)
        ])
        painter.drawPolygon(min_poly)
        painter.restore()

        # 秒針
        if self.show_seconds:
            painter.save()
            sec_angle = (second + ms / 1000.0) * 6.0
            painter.rotate(sec_angle)
            sec_pen = QPen(QColor(16, 185, 129, 240))
            sec_pen.setWidthF(1.5)
            sec_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(sec_pen)
            s_len = radius * 0.82
            painter.drawLine(0, 10, 0, int(-s_len))
            # 秒針のしっぽの飾り円
            painter.setBrush(QBrush(QColor(16, 185, 129)))
            painter.drawEllipse(QRectF(-2.5, -2.5, 5, 5))
            painter.restore()

        # 中心の軸ピン
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(241, 245, 249)))
        painter.drawEllipse(QRectF(-3.5, -3.5, 7, 7))

        painter.restore()


class CalendarFetchWorker(QThread):
    """カレンダー・Chronos予定の非同期取得スレッド"""
    data_loaded = Signal(list, list)  # (events, stickies)

    def __init__(self, sync_mode: str, ical_url: str, user_uid: str, local_path: str):
        super().__init__()
        self.sync_mode = sync_mode
        self.ical_url = ical_url
        self.user_uid = user_uid
        self.local_path = local_path

    def run(self):
        events = []
        stickies = []
        try:
            if self.sync_mode == "ical":
                events = data_sources.fetch_ical_events(self.ical_url)
            elif self.sync_mode == "chronos":
                events, stickies = data_sources.fetch_chronos_data(self.user_uid, self.local_path)
        except Exception as e:
            print(f"CalendarFetchWorker error: {e}")
        self.data_loaded.emit(events, stickies)


class ClockCalendarCard(WidgetWindow):
    def __init__(self, card_id: str = "clock_calendar_1"):
        super().__init__(card_id=card_id, title="時計・予定", icon_text="🕒")

        self.current_mode = "digital"  # "digital", "analog", "timer", "stopwatch"
        self.show_seconds = True

        # カレンダー同期設定
        self.sync_mode = "chronos"  # "chronos", "ical", "manual", "none"
        self.ical_url = ""
        self.chronos_uid = ""
        self.chronos_local_path = ""
        self.manual_title = ""
        self.manual_time = ""
        self.show_stickies = True

        # データキャッシュ
        self.calendar_events = []
        self.chronos_stickies = []
        self.current_sticky_idx = 0

        # タイマー機能用
        self.timer_seconds_left = 25 * 60  # デフォルト25分
        self.timer_initial_seconds = 25 * 60
        self.timer_is_running = False

        # ストップウォッチ用
        self.sw_elapsed_ms = 0
        self.sw_is_running = False

        self.worker = None

        self.init_card_ui()

        # 描画更新用タイマー (高精度 PreciseTimer)
        self.tick_timer = QTimer(self)
        self.tick_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.tick_timer.timeout.connect(self.on_tick)
        self.tick_timer.start(100)

        # カレンダーデータ定期取得タイマー (5分ごと)
        self.data_refresh_timer = QTimer(self)
        self.data_refresh_timer.timeout.connect(self.request_calendar_fetch)
        self.data_refresh_timer.start(5 * 60 * 1000)

        # 付箋ティッカー切り替えタイマー (8秒ごと)
        self.ticker_timer = QTimer(self)
        self.ticker_timer.timeout.connect(self.rotate_sticky_ticker)
        self.ticker_timer.start(8000)

        # 初回データ取得
        self.request_calendar_fetch()
        self.update_clock_display()

    def init_card_ui(self):
        self.layout = QVBoxLayout(self.content_widget)
        self.layout.setContentsMargins(0, 2, 0, 0)
        self.layout.setSpacing(6)

        # --- 1. モード切替ピルボタンバー ---
        mode_bar = QHBoxLayout()
        mode_bar.setSpacing(4)

        btn_pill_style = """
            QPushButton {
                background: rgba(30, 41, 59, 0.6);
                color: #94a3b8;
                border: 1px solid rgba(148, 163, 184, 0.2);
                border-radius: 10px;
                padding: 2px 8px;
                font-size: 10px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(56, 189, 248, 0.15);
                color: #f1f5f9;
                border-color: rgba(56, 189, 248, 0.4);
            }
        """

        self.btn_mode_digital = QPushButton("🕒 デジタル")
        self.btn_mode_digital.setStyleSheet(btn_pill_style)
        self.btn_mode_digital.clicked.connect(lambda: self.switch_mode("digital"))

        self.btn_mode_analog = QPushButton("⏱ アナログ")
        self.btn_mode_analog.setStyleSheet(btn_pill_style)
        self.btn_mode_analog.clicked.connect(lambda: self.switch_mode("analog"))

        self.btn_mode_timer = QPushButton("⏳ タイマー")
        self.btn_mode_timer.setStyleSheet(btn_pill_style)
        self.btn_mode_timer.clicked.connect(lambda: self.switch_mode("timer"))

        self.btn_mode_sw = QPushButton("⏱️ SW")
        self.btn_mode_sw.setStyleSheet(btn_pill_style)
        self.btn_mode_sw.clicked.connect(lambda: self.switch_mode("stopwatch"))

        mode_bar.addWidget(self.btn_mode_digital)
        mode_bar.addWidget(self.btn_mode_analog)
        mode_bar.addWidget(self.btn_mode_timer)
        mode_bar.addWidget(self.btn_mode_sw)
        mode_bar.addStretch()

        self.layout.addLayout(mode_bar)

        # --- 2. スタックウィジェット (時計メイン表示部) ---
        self.stack = QStackedWidget()

        # (A) デジタル時計
        self.view_digital = QWidget()
        vd_layout = QVBoxLayout(self.view_digital)
        vd_layout.setContentsMargins(0, 4, 0, 4)
        vd_layout.setSpacing(1)

        self.lbl_digital_time = QLabel("00:00:00")
        self.lbl_digital_time.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_digital_time.setStyleSheet("""
            font-size: 32px;
            font-weight: bold;
            color: #38bdf8;
            font-family: 'Consolas', 'Segoe UI', monospace;
            background: transparent;
        """)

        self.lbl_digital_date = QLabel("2026年10月8日 (木)")
        self.lbl_digital_date.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_digital_date.setStyleSheet("font-size: 11px; color: #94a3b8; background: transparent;")

        vd_layout.addWidget(self.lbl_digital_time)
        vd_layout.addWidget(self.lbl_digital_date)
        self.stack.addWidget(self.view_digital)

        # (B) アナログ時計
        self.view_analog = QWidget()
        va_layout = QVBoxLayout(self.view_analog)
        va_layout.setContentsMargins(0, 2, 0, 2)
        va_layout.setSpacing(2)

        self.dial_analog = AnalogClockDial()
        self.dial_analog.setFixedHeight(95)
        va_layout.addWidget(self.dial_analog)

        self.lbl_analog_sub = QLabel("2026/10/08 (木) 00:00")
        self.lbl_analog_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_analog_sub.setStyleSheet("font-size: 11px; color: #94a3b8; background: transparent;")
        va_layout.addWidget(self.lbl_analog_sub)

        self.stack.addWidget(self.view_analog)

        # (C) タイマー (ポモドーロ)
        self.view_timer = QWidget()
        vt_layout = QVBoxLayout(self.view_timer)
        vt_layout.setContentsMargins(0, 2, 0, 2)
        vt_layout.setSpacing(4)

        self.lbl_timer_val = QLabel("25:00")
        self.lbl_timer_val.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_timer_val.setStyleSheet("""
            font-size: 30px;
            font-weight: bold;
            color: #f59e0b;
            font-family: 'Consolas', 'Segoe UI', monospace;
            background: transparent;
        """)
        vt_layout.addWidget(self.lbl_timer_val)

        # プリセット & 操作バー
        preset_box = QHBoxLayout()
        preset_box.setSpacing(4)

        small_btn_style = """
            QPushButton {
                background: rgba(30, 41, 59, 0.8);
                color: #cbd5e1;
                border: 1px solid rgba(148, 163, 184, 0.2);
                border-radius: 4px;
                padding: 2px 6px;
                font-size: 10px;
            }
            QPushButton:hover {
                background: rgba(56, 189, 248, 0.2);
                color: #f8fafc;
            }
        """

        btn_p25 = QPushButton("25分")
        btn_p25.setStyleSheet(small_btn_style)
        btn_p25.clicked.connect(lambda: self.set_timer_preset(25 * 60))

        btn_p5 = QPushButton("5分(休)")
        btn_p5.setStyleSheet(small_btn_style)
        btn_p5.clicked.connect(lambda: self.set_timer_preset(5 * 60))

        btn_p10 = QPushButton("+5分")
        btn_p10.setStyleSheet(small_btn_style)
        btn_p10.clicked.connect(lambda: self.add_timer_seconds(5 * 60))

        self.btn_timer_toggle = QPushButton("▶ スタート")
        self.btn_timer_toggle.setStyleSheet("""
            QPushButton {
                background: #10b981;
                color: #ffffff;
                border: none;
                border-radius: 4px;
                padding: 2px 8px;
                font-size: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #059669; }
        """)
        self.btn_timer_toggle.clicked.connect(self.toggle_timer)

        btn_timer_reset = QPushButton("↺")
        btn_timer_reset.setToolTip("リセット")
        btn_timer_reset.setStyleSheet(small_btn_style)
        btn_timer_reset.clicked.connect(self.reset_timer)

        preset_box.addWidget(btn_p25)
        preset_box.addWidget(btn_p5)
        preset_box.addWidget(btn_p10)
        preset_box.addStretch()
        preset_box.addWidget(self.btn_timer_toggle)
        preset_box.addWidget(btn_timer_reset)
        vt_layout.addLayout(preset_box)

        self.stack.addWidget(self.view_timer)

        # (D) ストップウォッチ
        self.view_sw = QWidget()
        vsw_layout = QVBoxLayout(self.view_sw)
        vsw_layout.setContentsMargins(0, 2, 0, 2)
        vsw_layout.setSpacing(4)

        self.lbl_sw_val = QLabel("00:00.0")
        self.lbl_sw_val.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_sw_val.setStyleSheet("""
            font-size: 30px;
            font-weight: bold;
            color: #a78bfa;
            font-family: 'Consolas', 'Segoe UI', monospace;
            background: transparent;
        """)
        vsw_layout.addWidget(self.lbl_sw_val)

        sw_btn_box = QHBoxLayout()
        sw_btn_box.setSpacing(6)

        self.btn_sw_toggle = QPushButton("▶ スタート")
        self.btn_sw_toggle.setStyleSheet("""
            QPushButton {
                background: #8b5cf6;
                color: #ffffff;
                border: none;
                border-radius: 4px;
                padding: 3px 12px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover { background: #7c3aed; }
        """)
        self.btn_sw_toggle.clicked.connect(self.toggle_stopwatch)

        self.btn_sw_reset = QPushButton("↺ リセット")
        self.btn_sw_reset.setStyleSheet(small_btn_style)
        self.btn_sw_reset.clicked.connect(self.reset_stopwatch)

        sw_btn_box.addStretch()
        sw_btn_box.addWidget(self.btn_sw_toggle)
        sw_btn_box.addWidget(self.btn_sw_reset)
        sw_btn_box.addStretch()
        vsw_layout.addLayout(sw_btn_box)

        self.stack.addWidget(self.view_sw)

        self.layout.addWidget(self.stack)

        # --- 3. カレンダー次の予定 ＆ Chronos ToDo パネル ---
        self.sched_frame = QFrame()
        self.sched_frame.setStyleSheet("""
            QFrame {
                background: rgba(30, 41, 59, 0.65);
                border: 1px solid rgba(148, 163, 184, 0.18);
                border-radius: 8px;
            }
        """)
        sf_layout = QVBoxLayout(self.sched_frame)
        sf_layout.setContentsMargins(8, 6, 8, 6)
        sf_layout.setSpacing(3)

        # ヘッダー行 (バッジ + カウントダウン)
        h_row = QHBoxLayout()
        h_row.setSpacing(4)

        self.lbl_sched_badge = QLabel("📅 次の予定")
        self.lbl_sched_badge.setStyleSheet("""
            background: rgba(56, 189, 248, 0.2);
            color: #38bdf8;
            font-size: 10px;
            font-weight: bold;
            padding: 1px 6px;
            border-radius: 4px;
        """)

        self.lbl_sched_time = QLabel("")
        self.lbl_sched_time.setStyleSheet("font-size: 10px; color: #94a3b8;")

        self.lbl_sched_countdown = QLabel("取得中...")
        self.lbl_sched_countdown.setStyleSheet("font-size: 11px; font-weight: bold; color: #10b981;")
        self.lbl_sched_countdown.setAlignment(Qt.AlignmentFlag.AlignRight)

        h_row.addWidget(self.lbl_sched_badge)
        h_row.addWidget(self.lbl_sched_time)
        h_row.addStretch()
        h_row.addWidget(self.lbl_sched_countdown)
        sf_layout.addLayout(h_row)

        # 予定タイトル
        self.lbl_sched_title = QLabel("予定を読み込み中...")
        self.lbl_sched_title.setStyleSheet("font-size: 12px; font-weight: bold; color: #f8fafc;")
        self.lbl_sched_title.setWordWrap(True)
        sf_layout.addWidget(self.lbl_sched_title)

        # Chronos 付箋 / ToDo ティッカー行
        self.sticky_row = QWidget()
        s_layout = QHBoxLayout(self.sticky_row)
        s_layout.setContentsMargins(0, 2, 0, 0)
        s_layout.setSpacing(4)

        lbl_sticky_icon = QLabel("📌")
        lbl_sticky_icon.setStyleSheet("font-size: 10px;")

        self.lbl_sticky_text = QLabel("Chronos ToDo を同期中")
        self.lbl_sticky_text.setStyleSheet("font-size: 10px; color: #cbd5e1; font-style: italic;")
        self.lbl_sticky_text.setWordWrap(False)

        s_layout.addWidget(lbl_sticky_icon)
        s_layout.addWidget(self.lbl_sticky_text, 1)

        sf_layout.addWidget(self.sticky_row)

        # クリックでカレンダー / Chronos をブラウザで開く
        self.sched_frame.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sched_frame.mousePressEvent = self.on_schedule_clicked

        self.layout.addWidget(self.sched_frame)

        self.update_active_mode_buttons()

    # --- モード切替 ---
    def switch_mode(self, mode: str):
        self.current_mode = mode
        if mode == "digital":
            self.stack.setCurrentIndex(0)
        elif mode == "analog":
            self.stack.setCurrentIndex(1)
        elif mode == "timer":
            self.stack.setCurrentIndex(2)
        elif mode == "stopwatch":
            self.stack.setCurrentIndex(3)

        # タイマー間隔調整 (ストップウォッチ動作中は100ms)
        if mode == "stopwatch" and self.sw_is_running:
            self.tick_timer.setInterval(100)
        else:
            self.tick_timer.setInterval(1000)

        self.update_active_mode_buttons()
        self.update_clock_display()

    def update_active_mode_buttons(self):
        active_style = """
            QPushButton {
                background: #38bdf8;
                color: #0f172a;
                border: 1px solid #38bdf8;
                border-radius: 10px;
                padding: 2px 8px;
                font-size: 10px;
                font-weight: bold;
            }
        """
        inactive_style = """
            QPushButton {
                background: rgba(30, 41, 59, 0.6);
                color: #94a3b8;
                border: 1px solid rgba(148, 163, 184, 0.2);
                border-radius: 10px;
                padding: 2px 8px;
                font-size: 10px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(56, 189, 248, 0.15);
                color: #f1f5f9;
                border-color: rgba(56, 189, 248, 0.4);
            }
        """
        self.btn_mode_digital.setStyleSheet(active_style if self.current_mode == "digital" else inactive_style)
        self.btn_mode_analog.setStyleSheet(active_style if self.current_mode == "analog" else inactive_style)
        self.btn_mode_timer.setStyleSheet(active_style if self.current_mode == "timer" else inactive_style)
        self.btn_mode_sw.setStyleSheet(active_style if self.current_mode == "stopwatch" else inactive_style)

    # --- タイマー操作 ---
    def set_timer_preset(self, seconds: int):
        self.timer_is_running = False
        self.btn_timer_toggle.setText("▶ スタート")
        self.btn_timer_toggle.setStyleSheet("""
            QPushButton { background: #10b981; color: #ffffff; border: none; border-radius: 4px; padding: 2px 8px; font-size: 10px; font-weight: bold; }
            QPushButton:hover { background: #059669; }
        """)
        self.timer_seconds_left = seconds
        self.timer_initial_seconds = seconds
        self.update_timer_display()

    def add_timer_seconds(self, seconds: int):
        self.timer_seconds_left += seconds
        self.update_timer_display()

    def toggle_timer(self):
        self.timer_is_running = not self.timer_is_running
        if self.timer_is_running:
            self.btn_timer_toggle.setText("⏸ 一時停止")
            self.btn_timer_toggle.setStyleSheet("""
                QPushButton { background: #f59e0b; color: #ffffff; border: none; border-radius: 4px; padding: 2px 8px; font-size: 10px; font-weight: bold; }
                QPushButton:hover { background: #d97706; }
            """)
        else:
            self.btn_timer_toggle.setText("▶ 再開")
            self.btn_timer_toggle.setStyleSheet("""
                QPushButton { background: #10b981; color: #ffffff; border: none; border-radius: 4px; padding: 2px 8px; font-size: 10px; font-weight: bold; }
                QPushButton:hover { background: #059669; }
            """)

    def reset_timer(self):
        self.timer_is_running = False
        self.timer_seconds_left = self.timer_initial_seconds
        self.btn_timer_toggle.setText("▶ スタート")
        self.btn_timer_toggle.setStyleSheet("""
            QPushButton { background: #10b981; color: #ffffff; border: none; border-radius: 4px; padding: 2px 8px; font-size: 10px; font-weight: bold; }
            QPushButton:hover { background: #059669; }
        """)
        self.lbl_timer_val.setStyleSheet("""
            font-size: 30px; font-weight: bold; color: #f59e0b; font-family: 'Consolas', 'Segoe UI', monospace; background: transparent;
        """)
        self.update_timer_display()

    def update_timer_display(self):
        m = self.timer_seconds_left // 60
        s = self.timer_seconds_left % 60
        self.lbl_timer_val.setText(f"{m:02d}:{s:02d}")

    # --- ストップウォッチ操作 ---
    def toggle_stopwatch(self):
        self.sw_is_running = not self.sw_is_running
        if self.sw_is_running:
            self.btn_sw_toggle.setText("⏸ 停止")
            self.btn_sw_toggle.setStyleSheet("""
                QPushButton { background: #ef4444; color: #ffffff; border: none; border-radius: 4px; padding: 3px 12px; font-size: 11px; font-weight: bold; }
                QPushButton:hover { background: #dc2626; }
            """)
            self.tick_timer.setInterval(100)
        else:
            self.btn_sw_toggle.setText("▶ 再開")
            self.btn_sw_toggle.setStyleSheet("""
                QPushButton { background: #8b5cf6; color: #ffffff; border: none; border-radius: 4px; padding: 3px 12px; font-size: 11px; font-weight: bold; }
                QPushButton:hover { background: #7c3aed; }
            """)
            if self.current_mode != "stopwatch":
                self.tick_timer.setInterval(1000)

    def reset_stopwatch(self):
        self.sw_is_running = False
        self.sw_elapsed_ms = 0
        self.btn_sw_toggle.setText("▶ スタート")
        self.btn_sw_toggle.setStyleSheet("""
            QPushButton { background: #8b5cf6; color: #ffffff; border: none; border-radius: 4px; padding: 3px 12px; font-size: 11px; font-weight: bold; }
            QPushButton:hover { background: #7c3aed; }
        """)
        self.lbl_sw_val.setText("00:00.0")

    def update_sw_display(self):
        total_sec = self.sw_elapsed_ms // 1000
        m = total_sec // 60
        s = total_sec % 60
        tenth = (self.sw_elapsed_ms % 1000) // 100
        self.lbl_sw_val.setText(f"{m:02d}:{s:02d}.{tenth}")

    # --- 毎秒・定期タイマー処理 ---
    def on_tick(self):
        now = datetime.datetime.now()

        # デジタル時計の更新
        if self.show_seconds:
            t_str = now.strftime("%H:%M:%S")
        else:
            t_str = now.strftime("%H:%M")
        self.lbl_digital_time.setText(t_str)

        # 曜日日本語表記
        weekdays = ["月", "火", "水", "木", "金", "土", "日"]
        w_str = weekdays[now.weekday()]
        self.lbl_digital_date.setText(f"{now.year}年{now.month}月{now.day}日 ({w_str})")

        # アナログ時計の再描画
        if self.current_mode == "analog":
            self.dial_analog.update()
            self.lbl_analog_sub.setText(f"{now.strftime('%Y/%m/%d')} ({w_str}) {now.strftime('%H:%M')}")

        # タイマー進行
        if self.timer_is_running:
            if self.timer_seconds_left > 0:
                self.timer_seconds_left -= 1
                self.update_timer_display()
                if self.timer_seconds_left == 0:
                    self.timer_is_running = False
                    self.btn_timer_toggle.setText("▶ スタート")
                    self.lbl_timer_val.setText("00:00 (終了!)")
                    self.lbl_timer_val.setStyleSheet("""
                        font-size: 28px; font-weight: bold; color: #ef4444; font-family: 'Consolas', 'Segoe UI', monospace; background: transparent;
                    """)

        # ストップウォッチ進行
        if self.sw_is_running:
            self.sw_elapsed_ms += self.tick_timer.interval()
            self.update_sw_display()

        # 予定カウントダウンの毎分更新
        self.update_schedule_display()

    def update_clock_display(self):
        self.on_tick()

    # --- カレンダーデータ取得＆反映 ---
    def request_refresh(self):
        """ヘッダーの🔄ボタン押下時"""
        self.request_calendar_fetch()

    def request_calendar_fetch(self):
        if self.worker and self.worker.isRunning():
            return
        self.worker = CalendarFetchWorker(
            sync_mode=self.sync_mode,
            ical_url=self.ical_url,
            user_uid=self.chronos_uid,
            local_path=self.chronos_local_path
        )
        self.worker.data_loaded.connect(self.on_calendar_data_loaded)
        self.worker.start()

    def on_calendar_data_loaded(self, events: list, stickies: list):
        self.calendar_events = events
        self.chronos_stickies = stickies
        self.set_updated_time()
        self.update_schedule_display()
        self.update_stickies_display()

    def update_schedule_display(self):
        manual_ev = None
        if self.sync_mode == "manual":
            manual_ev = {"title": self.manual_title, "time": self.manual_time}

        summary = data_sources.get_next_event_summary(self.calendar_events, manual_event=manual_ev)

        status = summary.get("status", "none")
        title = summary.get("title", "直近の予定はありません")
        time_str = summary.get("time_str", "")
        countdown_str = summary.get("countdown_str", "")
        is_urgent = summary.get("is_urgent", False)

        if status == "ongoing":
            self.lbl_sched_badge.setText("🟢 進行中")
            self.lbl_sched_badge.setStyleSheet("""
                background: rgba(16, 185, 129, 0.25);
                color: #10b981;
                font-size: 10px;
                font-weight: bold;
                padding: 1px 6px;
                border-radius: 4px;
            """)
            self.lbl_sched_countdown.setStyleSheet("font-size: 11px; font-weight: bold; color: #10b981;")
        elif is_urgent:
            self.lbl_sched_badge.setText("⚡ 直前予定")
            self.lbl_sched_badge.setStyleSheet("""
                background: rgba(239, 68, 68, 0.25);
                color: #ef4444;
                font-size: 10px;
                font-weight: bold;
                padding: 1px 6px;
                border-radius: 4px;
            """)
            self.lbl_sched_countdown.setStyleSheet("font-size: 11px; font-weight: bold; color: #ef4444;")
        elif status == "upcoming":
            self.lbl_sched_badge.setText("📅 次の予定")
            self.lbl_sched_badge.setStyleSheet("""
                background: rgba(56, 189, 248, 0.2);
                color: #38bdf8;
                font-size: 10px;
                font-weight: bold;
                padding: 1px 6px;
                border-radius: 4px;
            """)
            self.lbl_sched_countdown.setStyleSheet("font-size: 11px; font-weight: bold; color: #38bdf8;")
        else:
            self.lbl_sched_badge.setText("📅 予定")
            self.lbl_sched_badge.setStyleSheet("""
                background: rgba(148, 163, 184, 0.2);
                color: #94a3b8;
                font-size: 10px;
                font-weight: bold;
                padding: 1px 6px;
                border-radius: 4px;
            """)
            self.lbl_sched_countdown.setStyleSheet("font-size: 11px; color: #94a3b8;")

        self.lbl_sched_time.setText(time_str)
        self.lbl_sched_countdown.setText(countdown_str)
        self.lbl_sched_title.setText(title)

    def update_stickies_display(self):
        if not self.show_stickies or not self.chronos_stickies:
            self.sticky_row.setVisible(False)
            return

        self.sticky_row.setVisible(True)
        idx = self.current_sticky_idx % len(self.chronos_stickies)
        item = self.chronos_stickies[idx]
        txt = item.get("content", "").replace("\n", " ").strip()
        if len(txt) > 36:
            txt = txt[:34] + "..."
        pin = "📌 " if item.get("pinned") else "📝 "
        self.lbl_sticky_text.setText(f"{pin}{txt}")

    def rotate_sticky_ticker(self):
        if self.chronos_stickies:
            self.current_sticky_idx += 1
            self.update_stickies_display()

    def on_schedule_clicked(self, event):
        """カレンダー予定パネルクリック時に Chronos または カレンダーWebを開く"""
        if self.sync_mode == "chronos":
            QDesktopServices.openUrl(QUrl("https://chronos-app-d149d.web.app/"))
        elif self.sync_mode == "ical" and self.ical_url:
            if "google.com" in self.ical_url:
                QDesktopServices.openUrl(QUrl("https://calendar.google.com/"))
            else:
                QDesktopServices.openUrl(QUrl(self.ical_url))
        else:
            QDesktopServices.openUrl(QUrl("https://chronos-app-d149d.web.app/"))

    # --- 設定適用 ---
    def apply_calendar_settings(self, cfg: dict):
        if not cfg:
            return
        mode = cfg.get("clock_mode", self.current_mode)
        self.switch_mode(mode)

        self.show_seconds = cfg.get("show_seconds", True)
        self.dial_analog.set_show_seconds(self.show_seconds)

        self.sync_mode = cfg.get("sync_mode", "chronos")
        self.ical_url = cfg.get("ical_url", "")
        self.chronos_uid = cfg.get("chronos_uid", "")
        self.chronos_local_path = cfg.get("chronos_local_path", "")
        self.manual_title = cfg.get("manual_title", "")
        self.manual_time = cfg.get("manual_time", "")
        self.show_stickies = cfg.get("show_stickies", True)

        self.request_calendar_fetch()
        self.update_clock_display()
