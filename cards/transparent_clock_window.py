"""
透過クリック可能なデスクトップ時計ウィンドウ (cards/transparent_clock_window.py)
- OSレベルの完全クリック透過 (WS_EX_TRANSPARENT)
- 独立丸スイッチからの指示で「移動モード」のON/OFF切り替え
- 4つの表示モード: デジタル / アナログ / ストップウォッチ / タイマー
- スライダーによる大きさ可変（アナログ直径、デジタル文字サイズ、SW/タイマーサイズ連動）
"""

import sys
import datetime
from PySide6.QtCore import Qt, QTimer, QPoint, QPointF, QRectF, Signal
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QPolygonF, QLinearGradient
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QStackedWidget
)

from overlay_utils import set_window_click_through


class AnalogDialWidget(QWidget):
    """ミニマル・ダークなベクターアナログ時計文字盤 (スタイルテーマ＆スケール対応)"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.base_diameter = 160
        self.scale_factor = 1.0
        self.setFixedSize(160, 160)
        self.show_seconds = True
        self.clock_style = "neon"  # neon, white, green, amber

    def set_clock_style(self, style_name: str):
        self.clock_style = style_name
        self.update()

    def set_scale(self, scale: float):
        self.scale_factor = scale
        d = int(self.base_diameter * scale)
        self.setFixedSize(d, d)
        self.update()

    def paintEvent(self, event):
        now = datetime.datetime.now()
        hr = now.hour % 12
        mi = now.minute
        sc = now.second
        ms = now.microsecond / 1000.0

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        cx = w / 2.0
        cy = h / 2.0
        radius = (min(w, h) / 2.0) - 8.0 * self.scale_factor
        if radius < 15:
            return

        # スタイル別カラー定義
        if self.clock_style == "white":
            grad_c1, grad_c2 = QColor(24, 24, 27, 230), QColor(9, 9, 11, 245)
            border_c = QColor(255, 255, 255, 60)
            major_tick_c = QColor(255, 255, 255, 240)
            minor_tick_c = QColor(161, 161, 170, 90)
            h_hand_c = QColor(255, 255, 255, 245)
            m_hand_c = QColor(228, 228, 231, 230)
            s_hand_c = QColor(244, 63, 94, 230)
        elif self.clock_style == "green":
            grad_c1, grad_c2 = QColor(6, 44, 30, 230), QColor(4, 20, 14, 245)
            border_c = QColor(16, 185, 129, 90)
            major_tick_c = QColor(52, 211, 153, 240)
            minor_tick_c = QColor(16, 185, 129, 90)
            h_hand_c = QColor(240, 253, 244, 240)
            m_hand_c = QColor(52, 211, 153, 240)
            s_hand_c = QColor(251, 191, 36, 230)
        elif self.clock_style == "amber":
            grad_c1, grad_c2 = QColor(45, 26, 6, 230), QColor(24, 14, 3, 245)
            border_c = QColor(245, 158, 11, 90)
            major_tick_c = QColor(251, 191, 36, 240)
            minor_tick_c = QColor(217, 119, 6, 90)
            h_hand_c = QColor(254, 243, 199, 240)
            m_hand_c = QColor(245, 158, 11, 240)
            s_hand_c = QColor(239, 68, 68, 230)
        else:  # neon (デフォルト)
            grad_c1, grad_c2 = QColor(15, 23, 42, 220), QColor(30, 41, 59, 235)
            border_c = QColor(56, 189, 248, 80)
            major_tick_c = QColor(255, 255, 255, 200)
            minor_tick_c = QColor(148, 163, 184, 80)
            h_hand_c = QColor(248, 250, 252, 240)
            m_hand_c = QColor(56, 189, 248, 240)
            s_hand_c = QColor(244, 63, 94, 230)

        # 背景円盤 (ダークグラス)
        grad = QLinearGradient(cx - radius, cy - radius, cx + radius, cy + radius)
        grad.setColorAt(0.0, grad_c1)
        grad.setColorAt(1.0, grad_c2)
        painter.setBrush(QBrush(grad))
        painter.setPen(QPen(border_c, max(1.0, 1.5 * self.scale_factor)))
        painter.drawEllipse(QRectF(cx - radius, cy - radius, radius * 2, radius * 2))

        # 目盛り (12, 3, 6, 9時)
        painter.save()
        painter.translate(cx, cy)
        for i in range(12):
            is_major = (i % 3 == 0)
            pen_color = major_tick_c if is_major else minor_tick_c
            pen_w = (2.5 if is_major else 1.0) * self.scale_factor
            tick_l = (8.0 if is_major else 4.0) * self.scale_factor
            pen = QPen(pen_color)
            pen.setWidthF(pen_w)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(0, int(-radius + 4 * self.scale_factor), 0, int(-radius + 4 * self.scale_factor + tick_l))
            painter.rotate(30.0)

        # 時針
        painter.save()
        h_deg = (hr + mi / 60.0 + sc / 3600.0) * 30.0
        painter.rotate(h_deg)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(h_hand_c))
        hw = 2.5 * self.scale_factor
        hl = 42.0 * self.scale_factor
        painter.drawPolygon(QPolygonF([
            QPointF(-hw, 4 * self.scale_factor),
            QPointF(hw, 4 * self.scale_factor),
            QPointF(hw * 0.6, -hl),
            QPointF(-hw * 0.6, -hl)
        ]))
        painter.restore()

        # 分針
        painter.save()
        m_deg = (mi + sc / 60.0) * 6.0
        painter.rotate(m_deg)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(m_hand_c))
        mw = 2.0 * self.scale_factor
        ml = 58.0 * self.scale_factor
        painter.drawPolygon(QPolygonF([
            QPointF(-mw, 5 * self.scale_factor),
            QPointF(mw, 5 * self.scale_factor),
            QPointF(mw * 0.5, -ml),
            QPointF(-mw * 0.5, -ml)
        ]))
        painter.restore()

        # 秒針
        if self.show_seconds:
            painter.save()
            s_deg = (sc + ms / 1000.0) * 6.0
            painter.rotate(s_deg)
            sec_pen = QPen(s_hand_c)
            sec_pen.setWidthF(max(1.0, 1.5 * self.scale_factor))
            sec_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(sec_pen)
            sl = 64.0 * self.scale_factor
            painter.drawLine(0, int(8 * self.scale_factor), 0, int(-sl))
            painter.setBrush(QBrush(s_hand_c))
            dot_r = 2.5 * self.scale_factor
            painter.drawEllipse(QRectF(-dot_r, -dot_r, dot_r * 2, dot_r * 2))
            painter.restore()

        # 中心ピン
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(248, 250, 252)))
        pin_r = 3.5 * self.scale_factor
        painter.drawEllipse(QRectF(-pin_r, -pin_r, pin_r * 2, pin_r * 2))

        painter.restore()


class TransparentClockWindow(QWidget):
    position_changed = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.move_mode = False
        self.is_dragging = False
        self.drag_start = QPoint()

        self.current_mode = "digital"  # digital, analog, stopwatch, timer
        self.clock_style = "neon"      # neon, white, green, amber
        self.show_seconds = True
        self.scale_factor = 1.0        # 0.6 ～ 1.8

        # ストップウォッチ状態
        self.sw_running = False
        self.sw_elapsed_ms = 0
        self.sw_start_ts = 0

        # タイマー状態
        self.timer_running = False
        self.timer_seconds_left = 25 * 60
        self.timer_initial_seconds = 25 * 60

        self.init_window_flags()
        self.init_ui()

        # 描画ループタイマー (高精度 PreciseTimer で約30fps: 33ms更新)
        # メモリ消費は一切増えず、アナログ秒針のスムーズ運針およびデジタルの正確な1秒切り替わりを実現
        self.clock_timer = QTimer(self)
        self.clock_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.clock_timer.timeout.connect(self.on_clock_tick)
        self.clock_timer.start(33)

        self.update_display()

    def init_window_flags(self):
        flags = (
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(140, 70)
        self.resize(240, 120)

    def init_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(6, 6, 6, 6)
        self.main_layout.setSpacing(4)
        self.main_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # 1. 移動モード用ドラッグバナー
        self.drag_banner = QLabel("✥ 時計を移動")
        self.drag_banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drag_banner.setStyleSheet("""
            background: rgba(14, 165, 233, 0.9);
            color: #ffffff;
            font-size: 10px;
            font-weight: bold;
            padding: 3px 10px;
            border-radius: 6px;
        """)
        self.drag_banner.setCursor(Qt.CursorShape.SizeAllCursor)
        self.drag_banner.setVisible(False)
        self.main_layout.addWidget(self.drag_banner)

        # 2. メインスタック表示部
        self.stack = QStackedWidget()

        # (A) デジタル (完全フレームレス・ミニマル)
        self.view_digital = QWidget()
        self.view_digital.setStyleSheet("background: transparent; border: none;")
        vd_layout = QVBoxLayout(self.view_digital)
        vd_layout.setContentsMargins(0, 0, 0, 0)
        vd_layout.setSpacing(1)
        vd_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_d_date = QLabel("2026.10.08 THU")
        self.lbl_d_date.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_d_time = QLabel("00:00:00")
        self.lbl_d_time.setAlignment(Qt.AlignmentFlag.AlignCenter)

        vd_layout.addWidget(self.lbl_d_date)
        vd_layout.addWidget(self.lbl_d_time)
        self.stack.addWidget(self.view_digital)

        # (B) アナログ
        self.view_analog = QWidget()
        va_layout = QVBoxLayout(self.view_analog)
        va_layout.setContentsMargins(0, 0, 0, 0)
        va_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.dial_widget = AnalogDialWidget()
        va_layout.addWidget(self.dial_widget)
        self.stack.addWidget(self.view_analog)

        # (C) ストップウォッチ
        self.view_sw = QFrame()
        self.view_sw.setStyleSheet("""
            QFrame {
                background: rgba(15, 23, 42, 0.7);
                border: 1px solid rgba(56, 189, 248, 0.35);
                border-radius: 12px;
                padding: 6px 12px;
            }
        """)
        vsw_layout = QVBoxLayout(self.view_sw)
        vsw_layout.setContentsMargins(4, 2, 4, 2)
        vsw_layout.setSpacing(1)
        vsw_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_sw_badge = QLabel("STOPWATCH")
        self.lbl_sw_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_sw_digits = QLabel("00:00.00")
        self.lbl_sw_digits.setAlignment(Qt.AlignmentFlag.AlignCenter)

        vsw_layout.addWidget(self.lbl_sw_badge)
        vsw_layout.addWidget(self.lbl_sw_digits)
        self.stack.addWidget(self.view_sw)

        # (D) タイマー
        self.view_timer = QFrame()
        self.view_timer.setStyleSheet("""
            QFrame {
                background: rgba(15, 23, 42, 0.7);
                border: 1px solid rgba(245, 158, 11, 0.35);
                border-radius: 12px;
                padding: 6px 12px;
            }
        """)
        vt_layout = QVBoxLayout(self.view_timer)
        vt_layout.setContentsMargins(4, 2, 4, 2)
        vt_layout.setSpacing(1)
        vt_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_tm_badge = QLabel("TIMER")
        self.lbl_tm_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_tm_digits = QLabel("25:00")
        self.lbl_tm_digits.setAlignment(Qt.AlignmentFlag.AlignCenter)

        vt_layout.addWidget(self.lbl_tm_badge)
        vt_layout.addWidget(self.lbl_tm_digits)
        self.stack.addWidget(self.view_timer)

        self.main_layout.addWidget(self.stack)

        self.apply_clock_scale(self.scale_factor)
        self.set_clock_style(self.clock_style)

    def apply_clock_scale(self, scale: float):
        self.scale_factor = max(0.5, min(2.0, scale))

        # アナログ
        self.dial_widget.set_scale(self.scale_factor)

        # デジタル
        date_pt = int(11 * self.scale_factor)
        time_pt = int(40 * self.scale_factor)
        self.lbl_d_date.setStyleSheet(f"font-size: {date_pt}px; font-weight: bold; color: #94a3b8; letter-spacing: 2px; background: transparent;")

        color_map = {
            "white": "#f8fafc",
            "green": "#34d399",
            "amber": "#fbbf24",
            "neon": "#38bdf8"
        }
        digi_c = color_map.get(self.clock_style, "#f8fafc")
        self.lbl_d_time.setStyleSheet(f"""
            font-size: {time_pt}px;
            font-weight: 800;
            color: {digi_c};
            font-family: 'Consolas', 'Segoe UI', monospace;
            background: transparent;
        """)

        # SW
        sw_badge_pt = int(9 * self.scale_factor)
        sw_digits_pt = int(34 * self.scale_factor)
        self.lbl_sw_badge.setStyleSheet(f"font-size: {sw_badge_pt}px; font-weight: 800; color: #38bdf8; letter-spacing: 2px; background: transparent;")
        self.lbl_sw_digits.setStyleSheet(f"font-size: {sw_digits_pt}px; font-weight: 800; color: #f8fafc; font-family: 'Consolas', monospace; background: transparent;")

        # タイマー
        tm_badge_pt = int(9 * self.scale_factor)
        tm_digits_pt = int(34 * self.scale_factor)
        self.lbl_tm_badge.setStyleSheet(f"font-size: {tm_badge_pt}px; font-weight: 800; color: #f59e0b; letter-spacing: 2px; background: transparent;")
        self.lbl_tm_digits.setStyleSheet(f"font-size: {tm_digits_pt}px; font-weight: 800; color: #f59e0b; font-family: 'Consolas', monospace; background: transparent;")

        self.adjustSize()

    def showEvent(self, event):
        super().showEvent(event)
        if not self.move_mode:
            set_window_click_through(int(self.winId()), True)

    def set_move_mode(self, enabled: bool):
        self.move_mode = enabled
        self.drag_banner.setVisible(enabled)
        if enabled:
            set_window_click_through(int(self.winId()), False)
            self.setStyleSheet("QWidget { background: rgba(14, 165, 233, 0.1); border: 1px dashed rgba(56, 189, 248, 0.6); border-radius: 14px; }")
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

    def set_mode(self, mode: str):
        self.current_mode = mode
        if mode == "digital":
            self.stack.setCurrentIndex(0)
        elif mode == "analog":
            self.stack.setCurrentIndex(1)
        elif mode == "stopwatch":
            self.stack.setCurrentIndex(2)
        elif mode == "timer":
            self.stack.setCurrentIndex(3)
        self.update_display()
        self.adjustSize()

    def handle_sw_action(self, action: str):
        if action == "start":
            if not self.sw_running:
                self.sw_running = True
                self.sw_start_ts = int(datetime.datetime.now().timestamp() * 1000)
        elif action == "pause":
            if self.sw_running:
                now_ts = int(datetime.datetime.now().timestamp() * 1000)
                self.sw_elapsed_ms += (now_ts - self.sw_start_ts)
                self.sw_running = False
        elif action == "reset":
            self.sw_running = False
            self.sw_elapsed_ms = 0
            self.lbl_sw_digits.setText("00:00.00")

    def handle_timer_action(self, action: str):
        if action == "start":
            self.timer_running = True
        elif action == "pause":
            self.timer_running = False
        elif action == "reset":
            self.timer_running = False
            self.timer_seconds_left = self.timer_initial_seconds
            m = self.timer_seconds_left // 60
            s = self.timer_seconds_left % 60
            self.lbl_tm_digits.setText(f"{m:02d}:{s:02d}")

    def on_clock_tick(self):
        now = datetime.datetime.now()

        days = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"]
        dow = days[(now.weekday() + 1) % 7]
        self.lbl_d_date.setText(f"{now.year}.{now.month:02d}.{now.day:02d} {dow}")

        if self.show_seconds:
            t_str = f"{now.hour:02d}:{now.minute:02d}:{now.second:02d}"
        else:
            t_str = f"{now.hour:02d}:{now.minute:02d}"
        self.lbl_d_time.setText(t_str)

        if self.current_mode == "analog":
            self.dial_widget.update()

        if self.sw_running:
            now_ts = int(now.timestamp() * 1000)
            total = self.sw_elapsed_ms + (now_ts - self.sw_start_ts)
            mins = (total // 60000) % 60
            secs = (total // 1000) % 60
            cents = (total % 1000) // 10
            self.lbl_sw_digits.setText(f"{mins:02d}:{secs:02d}.{cents:02d}")

        if self.timer_running:
            if not hasattr(self, '_last_sec'):
                self._last_sec = now.second
            if now.second != self._last_sec:
                self._last_sec = now.second
                if self.timer_seconds_left > 0:
                    self.timer_seconds_left -= 1
                    m = self.timer_seconds_left // 60
                    s = self.timer_seconds_left % 60
                    self.lbl_tm_digits.setText(f"{m:02d}:{s:02d}")
                    if self.timer_seconds_left == 0:
                        self.timer_running = False
                        self.lbl_tm_digits.setText("00:00 (終了!)")

    def update_display(self):
        self.on_clock_tick()

    def set_clock_style(self, style_name: str):
        self.clock_style = style_name
        self.dial_widget.set_clock_style(style_name)

        color_map = {
            "white": "#f8fafc",
            "green": "#34d399",
            "amber": "#fbbf24",
            "neon": "#38bdf8"
        }
        digi_c = color_map.get(style_name, "#f8fafc")
        time_pt = int(40 * self.scale_factor)
        self.lbl_d_time.setStyleSheet(f"""
            font-size: {time_pt}px;
            font-weight: 800;
            color: {digi_c};
            font-family: 'Consolas', 'Segoe UI', monospace;
            background: transparent;
        """)

    def apply_settings(self, cfg: dict):
        if not cfg:
            return
        self.set_mode(cfg.get("clock_mode", self.current_mode))
        self.set_clock_style(cfg.get("clock_style", "neon"))
        self.show_seconds = cfg.get("show_seconds", True)
        self.dial_widget.show_seconds = self.show_seconds
        if "clock_scale" in cfg:
            self.apply_clock_scale(cfg["clock_scale"])
