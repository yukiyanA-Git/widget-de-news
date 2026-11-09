"""
独立して自由に動かせる小さな丸い○スイッチ＆リモコンパネル (cards/clock_orb_switch.py)
- デスクトップ上をドラッグで自由に移動できる円形HUDボタン (直径44px)
- クリックでリモコン操作パネル（ダークグラス調）を開閉
- 時計＆予定の統合移動モード切替 (時計も予定も同時に動かせる)
- 時計サイズ可変スライダー (50% ～ 180%)
- 予定サイズ可変スライダー (70% ～ 160%)
- 予定文字色セレクター (シアン / ホワイト / アンバー 3種類)
- ウィジェット非表示・終了ボタン (✕ ボタン)
- モード切替 (デジタル / アナログ / SW / タイマー)、時計カラーテーマ、Chronos連携
"""

import os
from PySide6.QtCore import Qt, QPoint, Signal, QRectF
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QLinearGradient, QCursor
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QGridLayout, QSlider
)


class ClockRemotePanel(QWidget):
    """○ボタンクリックで展開される設定・リモコンパネル"""
    toggle_move_requested = Signal(bool)
    mode_selected = Signal(str)
    style_selected = Signal(str)
    schedule_toggled = Signal(bool)
    clock_scale_changed = Signal(float)
    sched_scale_changed = Signal(float)
    sched_color_selected = Signal(str)
    sw_action = Signal(str)
    timer_action = Signal(str)
    settings_requested = Signal()
    chronos_requested = Signal()
    close_widget_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.is_move_mode = False
        self.current_mode = "digital"
        self.current_style = "neon"
        self.show_schedule = True
        self.current_sched_color = "cyan"

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(300)

        self.init_ui()

    def init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(6, 6, 6, 6)

        # パネル外枠フレーム
        self.frame = QFrame()
        self.frame.setStyleSheet("""
            QFrame {
                background: rgba(15, 23, 42, 0.96);
                border: 1px solid rgba(255, 255, 255, 0.18);
                border-radius: 14px;
            }
        """)
        fl = QVBoxLayout(self.frame)
        fl.setContentsMargins(14, 12, 14, 14)
        fl.setSpacing(9)

        # 1. ヘッダー
        h_box = QHBoxLayout()
        title = QLabel("⚙ 時計・予定コントローラー")
        title.setStyleSheet("font-size: 13px; font-weight: bold; color: #38bdf8;")
        btn_close = QPushButton("✕")
        btn_close.setFixedSize(22, 22)
        btn_close.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #94a3b8;
                border: none;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton:hover { color: #f8fafc; }
        """)
        btn_close.clicked.connect(self.hide)

        h_box.addWidget(title)
        h_box.addStretch()
        h_box.addWidget(btn_close)
        fl.addLayout(h_box)

        # 2. 統合移動モード切替ボタン (時計・予定の両方を移動可能)
        self.btn_toggle_move = QPushButton("✥ 移動モードをON (時計・予定を配置)")
        self.btn_toggle_move.setStyleSheet("""
            QPushButton {
                background: rgba(30, 41, 59, 0.85);
                color: #f1f5f9;
                border: 1px solid rgba(148, 163, 184, 0.3);
                border-radius: 8px;
                padding: 7px 12px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(56, 189, 248, 0.2);
                border-color: #38bdf8;
            }
        """)
        self.btn_toggle_move.clicked.connect(self.on_toggle_move_clicked)
        fl.addWidget(self.btn_toggle_move)

        # 3. 時計の大きさ可変スライダー
        lbl_clock_scale = QLabel("時計の大きさ (サイズ調整)")
        lbl_clock_scale.setStyleSheet("font-size: 11px; font-weight: bold; color: #94a3b8;")
        fl.addWidget(lbl_clock_scale)

        slider_box = QHBoxLayout()
        self.slider_clock = QSlider(Qt.Orientation.Horizontal)
        self.slider_clock.setRange(50, 180)  # 50% ～ 180%
        self.slider_clock.setValue(100)
        self.slider_clock.setStyleSheet("""
            QSlider::groove:horizontal {
                height: 5px;
                background: #334155;
                border-radius: 2px;
            }
            QSlider::sub-page:horizontal {
                background: #38bdf8;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #f8fafc;
                border: 1px solid #38bdf8;
                width: 14px;
                margin-top: -5px;
                margin-bottom: -5px;
                border-radius: 7px;
            }
        """)
        self.lbl_clock_val = QLabel("100%")
        self.lbl_clock_val.setFixedWidth(38)
        self.lbl_clock_val.setStyleSheet("color: #38bdf8; font-size: 11px; font-weight: bold;")

        self.slider_clock.valueChanged.connect(self.on_clock_slider_changed)
        slider_box.addWidget(self.slider_clock)
        slider_box.addWidget(self.lbl_clock_val)
        fl.addLayout(slider_box)

        # 4. 表示モード選択 (デジタル / アナログ / SW / タイマー)
        grid_mode = QGridLayout()
        grid_mode.setSpacing(5)

        self.btn_digital = QPushButton("デジタル")
        self.btn_analog = QPushButton("アナログ")
        self.btn_sw = QPushButton("SW")
        self.btn_timer = QPushButton("タイマー")

        self.mode_buttons = {
            "digital": self.btn_digital,
            "analog": self.btn_analog,
            "stopwatch": self.btn_sw,
            "timer": self.btn_timer,
        }

        for m, btn in self.mode_buttons.items():
            btn.setStyleSheet(self._get_mode_btn_style(m == self.current_mode))
            def make_handler(mode_key):
                return lambda: self.on_mode_clicked(mode_key)
            btn.clicked.connect(make_handler(m))

        grid_mode.addWidget(self.btn_digital, 0, 0)
        grid_mode.addWidget(self.btn_analog, 0, 1)
        grid_mode.addWidget(self.btn_sw, 1, 0)
        grid_mode.addWidget(self.btn_timer, 1, 1)
        fl.addLayout(grid_mode)

        # 5. 時計デザインスタイル選択
        style_box = QHBoxLayout()
        style_box.setSpacing(4)
        self.btn_style_neon = QPushButton("ネオン")
        self.btn_style_white = QPushButton("ホワイト")
        self.btn_style_green = QPushButton("グリーン")
        self.btn_style_amber = QPushButton("アンバー")
        self.style_buttons = {
            "neon": self.btn_style_neon,
            "white": self.btn_style_white,
            "green": self.btn_style_green,
            "amber": self.btn_style_amber
        }
        for sk, sbtn in self.style_buttons.items():
            sbtn.setStyleSheet(self._get_style_btn_style(sk == self.current_style))
            def make_style_handler(key):
                return lambda: self.on_style_clicked(key)
            sbtn.clicked.connect(make_style_handler(sk))
            style_box.addWidget(sbtn)
        fl.addLayout(style_box)

        # 6. 次の予定セクション (表示トグル・サイズスライダー・文字色選択)
        sched_frame = QFrame()
        sched_frame.setStyleSheet("QFrame { background: rgba(30, 41, 59, 0.4); border-radius: 8px; padding: 4px; }")
        scfl = QVBoxLayout(sched_frame)
        scfl.setContentsMargins(8, 6, 8, 6)
        scfl.setSpacing(6)

        # 予定表示トグル
        self.btn_toggle_sched = QPushButton("📅 次の予定カウントダウン: ON")
        self.btn_toggle_sched.setStyleSheet(self._get_sched_btn_style(self.show_schedule))
        self.btn_toggle_sched.clicked.connect(self.on_toggle_schedule_clicked)
        scfl.addWidget(self.btn_toggle_sched)

        # 予定文字サイズスライダー
        lbl_sched_size = QLabel("予定の文字サイズ")
        lbl_sched_size.setStyleSheet("font-size: 10px; font-weight: bold; color: #94a3b8;")
        scfl.addWidget(lbl_sched_size)

        sslider_box = QHBoxLayout()
        self.slider_sched = QSlider(Qt.Orientation.Horizontal)
        self.slider_sched.setRange(70, 160)
        self.slider_sched.setValue(100)
        self.slider_sched.setStyleSheet("""
            QSlider::groove:horizontal { height: 4px; background: #334155; border-radius: 2px; }
            QSlider::sub-page:horizontal { background: #38bdf8; border-radius: 2px; }
            QSlider::handle:horizontal { background: #f8fafc; border: 1px solid #38bdf8; width: 12px; margin-top: -4px; margin-bottom: -4px; border-radius: 6px; }
        """)
        self.lbl_sched_val = QLabel("100%")
        self.lbl_sched_val.setFixedWidth(36)
        self.lbl_sched_val.setStyleSheet("color: #38bdf8; font-size: 10px; font-weight: bold;")
        self.slider_sched.valueChanged.connect(self.on_sched_slider_changed)
        sslider_box.addWidget(self.slider_sched)
        sslider_box.addWidget(self.lbl_sched_val)
        scfl.addLayout(sslider_box)

        # 予定の文字色 (3種類: シアン / ホワイト / アンバー)
        lbl_sched_color = QLabel("予定の文字色")
        lbl_sched_color.setStyleSheet("font-size: 10px; font-weight: bold; color: #94a3b8;")
        scfl.addWidget(lbl_sched_color)

        color_box = QHBoxLayout()
        color_box.setSpacing(5)
        self.btn_sc_cyan = QPushButton("シアン")
        self.btn_sc_white = QPushButton("ホワイト")
        self.btn_sc_amber = QPushButton("アンバー")
        self.color_buttons = {
            "cyan": self.btn_sc_cyan,
            "white": self.btn_sc_white,
            "amber": self.btn_sc_amber
        }
        for ck, cbtn in self.color_buttons.items():
            cbtn.setStyleSheet(self._get_color_btn_style(ck == self.current_sched_color))
            def make_color_handler(k):
                return lambda: self.on_sched_color_clicked(k)
            cbtn.clicked.connect(make_color_handler(ck))
            color_box.addWidget(cbtn)
        scfl.addLayout(color_box)

        fl.addWidget(sched_frame)

        # 7. タイマー / SW 操作ボタン群
        self.ctrl_frame = QFrame()
        self.ctrl_frame.setStyleSheet("QFrame { background: rgba(30, 41, 59, 0.5); border-radius: 8px; padding: 4px; }")
        cfl = QVBoxLayout(self.ctrl_frame)
        cfl.setContentsMargins(8, 6, 8, 6)
        cfl.setSpacing(6)

        self.lbl_ctrl_title = QLabel("タイマー / SW 操作")
        self.lbl_ctrl_title.setStyleSheet("font-size: 10px; font-weight: bold; color: #cbd5e1;")
        cfl.addWidget(self.lbl_ctrl_title)

        ctrl_box = QHBoxLayout()
        ctrl_box.setSpacing(6)

        btn_start = QPushButton("開始")
        btn_start.setStyleSheet("QPushButton { background: #10b981; color: white; border: none; border-radius: 6px; padding: 5px; font-weight: bold; font-size: 11px; } QPushButton:hover { background: #059669; }")
        btn_start.clicked.connect(self.on_start_clicked)

        btn_pause = QPushButton("一時停止")
        btn_pause.setStyleSheet("QPushButton { background: #f59e0b; color: white; border: none; border-radius: 6px; padding: 5px; font-weight: bold; font-size: 11px; } QPushButton:hover { background: #d97706; }")
        btn_pause.clicked.connect(self.on_pause_clicked)

        btn_reset = QPushButton("リセット")
        btn_reset.setStyleSheet("QPushButton { background: rgba(148, 163, 184, 0.2); color: #f1f5f9; border: 1px solid rgba(148, 163, 184, 0.3); border-radius: 6px; padding: 5px; font-size: 11px; } QPushButton:hover { background: rgba(148, 163, 184, 0.35); }")
        btn_reset.clicked.connect(self.on_reset_clicked)

        ctrl_box.addWidget(btn_start)
        ctrl_box.addWidget(btn_pause)
        ctrl_box.addWidget(btn_reset)
        cfl.addLayout(ctrl_box)

        fl.addWidget(self.ctrl_frame)
        self.ctrl_frame.setVisible(False)

        # 8. アクションリンクボタン
        btn_box = QHBoxLayout()
        btn_box.setSpacing(6)

        btn_chronos = QPushButton("🌐 Chronos Web")
        btn_chronos.setStyleSheet("QPushButton { background: #0ea5e9; color: white; border: none; border-radius: 6px; padding: 6px; font-size: 10px; font-weight: bold; } QPushButton:hover { background: #0284c7; }")
        btn_chronos.clicked.connect(self.chronos_requested.emit)

        btn_settings = QPushButton("⚙ 全体設定")
        btn_settings.setStyleSheet("QPushButton { background: rgba(148, 163, 184, 0.2); color: #cbd5e1; border: 1px solid rgba(148, 163, 184, 0.25); border-radius: 6px; padding: 6px; font-size: 10px; font-weight: bold; } QPushButton:hover { background: rgba(148, 163, 184, 0.3); color: white; }")
        btn_settings.clicked.connect(self.settings_requested.emit)

        btn_box.addWidget(btn_chronos)
        btn_box.addWidget(btn_settings)
        fl.addLayout(btn_box)

        # 9. ウィジェットを落とす / 非表示ボタン (✕ ボタン)
        btn_dismiss = QPushButton("✕ このウィジェットを非表示にする")
        btn_dismiss.setStyleSheet("""
            QPushButton {
                background: rgba(239, 68, 68, 0.18);
                color: #fca5a5;
                border: 1px solid rgba(239, 68, 68, 0.4);
                border-radius: 6px;
                padding: 6px;
                font-size: 10.5px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(239, 68, 68, 0.4);
                color: #ffffff;
            }
        """)
        btn_dismiss.clicked.connect(self.on_close_widget_clicked)
        fl.addWidget(btn_dismiss)

        root_layout.addWidget(self.frame)

    def _get_mode_btn_style(self, active: bool) -> str:
        if active:
            return """
                QPushButton {
                    background: #38bdf8;
                    color: #0f172a;
                    border: none;
                    border-radius: 6px;
                    padding: 5px;
                    font-size: 10.5px;
                    font-weight: bold;
                }
            """
        else:
            return """
                QPushButton {
                    background: rgba(30, 41, 59, 0.7);
                    color: #94a3b8;
                    border: 1px solid rgba(148, 163, 184, 0.18);
                    border-radius: 6px;
                    padding: 5px;
                    font-size: 10.5px;
                }
                QPushButton:hover {
                    background: rgba(56, 189, 248, 0.15);
                    color: #f1f5f9;
                }
            """

    def _get_style_btn_style(self, active: bool) -> str:
        if active:
            return """
                QPushButton {
                    background: #0284c7;
                    color: #ffffff;
                    border: 1px solid #38bdf8;
                    border-radius: 5px;
                    padding: 4px;
                    font-size: 10px;
                    font-weight: bold;
                }
            """
        else:
            return """
                QPushButton {
                    background: rgba(30, 41, 59, 0.7);
                    color: #94a3b8;
                    border: 1px solid rgba(148, 163, 184, 0.18);
                    border-radius: 5px;
                    padding: 4px;
                    font-size: 10px;
                }
                QPushButton:hover {
                    background: rgba(56, 189, 248, 0.15);
                    color: #f1f5f9;
                }
            """

    def _get_sched_btn_style(self, active: bool) -> str:
        if active:
            return """
                QPushButton {
                    background: rgba(14, 165, 233, 0.22);
                    color: #38bdf8;
                    border: 1px solid rgba(56, 189, 248, 0.45);
                    border-radius: 6px;
                    padding: 5px;
                    font-size: 10.5px;
                    font-weight: bold;
                }
                QPushButton:hover { background: rgba(14, 165, 233, 0.35); }
            """
        else:
            return """
                QPushButton {
                    background: rgba(30, 41, 59, 0.7);
                    color: #94a3b8;
                    border: 1px solid rgba(148, 163, 184, 0.2);
                    border-radius: 6px;
                    padding: 5px;
                    font-size: 10.5px;
                }
                QPushButton:hover { background: rgba(148, 163, 184, 0.25); color: #f1f5f9; }
            """

    def _get_color_btn_style(self, active: bool) -> str:
        if active:
            return """
                QPushButton {
                    background: #334155;
                    color: #38bdf8;
                    border: 1.5px solid #38bdf8;
                    border-radius: 5px;
                    padding: 3px;
                    font-size: 10px;
                    font-weight: bold;
                }
            """
        else:
            return """
                QPushButton {
                    background: rgba(15, 23, 42, 0.6);
                    color: #94a3b8;
                    border: 1px solid rgba(148, 163, 184, 0.2);
                    border-radius: 5px;
                    padding: 3px;
                    font-size: 10px;
                }
                QPushButton:hover {
                    color: #f1f5f9;
                    background: rgba(30, 41, 59, 0.8);
                }
            """

    def on_clock_slider_changed(self, val: int):
        self.lbl_clock_val.setText(f"{val}%")
        scale = val / 100.0
        self.clock_scale_changed.emit(scale)

    def on_sched_slider_changed(self, val: int):
        self.lbl_sched_val.setText(f"{val}%")
        scale = val / 100.0
        self.sched_scale_changed.emit(scale)

    def on_sched_color_clicked(self, color_key: str):
        self.current_sched_color = color_key
        for ck, btn in self.color_buttons.items():
            btn.setStyleSheet(self._get_color_btn_style(ck == color_key))
        self.sched_color_selected.emit(color_key)

    def on_style_clicked(self, style_key: str):
        self.current_style = style_key
        for sk, btn in self.style_buttons.items():
            btn.setStyleSheet(self._get_style_btn_style(sk == style_key))
        self.style_selected.emit(style_key)

    def on_toggle_schedule_clicked(self):
        self.show_schedule = not self.show_schedule
        self.update_schedule_btn_text()
        self.schedule_toggled.emit(self.show_schedule)

    def set_schedule_visible(self, visible: bool):
        self.show_schedule = visible
        self.update_schedule_btn_text()

    def update_schedule_btn_text(self):
        if self.show_schedule:
            self.btn_toggle_sched.setText("📅 次の予定カウントダウン: ON")
            self.btn_toggle_sched.setStyleSheet(self._get_sched_btn_style(True))
        else:
            self.btn_toggle_sched.setText("📅 次の予定カウントダウン: OFF")
            self.btn_toggle_sched.setStyleSheet(self._get_sched_btn_style(False))

    def on_toggle_move_clicked(self):
        self.is_move_mode = not self.is_move_mode
        if self.is_move_mode:
            self.btn_toggle_move.setText("✔ 移動を完了してロックする")
            self.btn_toggle_move.setStyleSheet("""
                QPushButton {
                    background: #0ea5e9;
                    color: #ffffff;
                    border: 1px solid #38bdf8;
                    border-radius: 8px;
                    padding: 7px 12px;
                    font-size: 11px;
                    font-weight: bold;
                }
                QPushButton:hover { background: #0284c7; }
            """)
        else:
            self.btn_toggle_move.setText("✥ 移動モードをON (時計・予定を配置)")
            self.btn_toggle_move.setStyleSheet("""
                QPushButton {
                    background: rgba(30, 41, 59, 0.85);
                    color: #f1f5f9;
                    border: 1px solid rgba(148, 163, 184, 0.3);
                    border-radius: 8px;
                    padding: 7px 12px;
                    font-size: 11px;
                    font-weight: bold;
                }
                QPushButton:hover { background: rgba(56, 189, 248, 0.2); border-color: #38bdf8; }
            """)
        self.toggle_move_requested.emit(self.is_move_mode)

    def on_mode_clicked(self, mode: str):
        self.current_mode = mode
        for m, btn in self.mode_buttons.items():
            btn.setStyleSheet(self._get_mode_btn_style(m == mode))
        self.ctrl_frame.setVisible(mode in ["stopwatch", "timer"])
        self.mode_selected.emit(mode)

    def on_start_clicked(self):
        if self.current_mode == "stopwatch":
            self.sw_action.emit("start")
        elif self.current_mode == "timer":
            self.timer_action.emit("start")

    def on_pause_clicked(self):
        if self.current_mode == "stopwatch":
            self.sw_action.emit("pause")
        elif self.current_mode == "timer":
            self.timer_action.emit("pause")

    def on_reset_clicked(self):
        if self.current_mode == "stopwatch":
            self.sw_action.emit("reset")
        elif self.current_mode == "timer":
            self.timer_action.emit("reset")

    def on_close_widget_clicked(self):
        self.hide()
        self.close_widget_requested.emit()


class ClockOrbSwitch(QWidget):
    """独立して自由に動かせる小さな丸い○スイッチボタン"""
    position_changed = Signal(int, int)
    move_mode_toggled = Signal(bool)
    mode_changed = Signal(str)
    style_changed = Signal(str)
    schedule_toggled = Signal(bool)
    clock_scale_changed = Signal(float)
    sched_scale_changed = Signal(float)
    sched_color_changed = Signal(str)
    sw_action = Signal(str)
    timer_action = Signal(str)
    settings_requested = Signal()
    chronos_requested = Signal()
    close_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.is_dragging = False
        self.has_dragged = False
        self.drag_start = QPoint()

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(44, 44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("🕒 時計リモコン (ドラッグで移動 / クリックで操作パネル展開)")

        self.panel = ClockRemotePanel()
        self.panel.toggle_move_requested.connect(self.move_mode_toggled)
        self.panel.mode_selected.connect(self.mode_changed)
        self.panel.style_selected.connect(self.style_changed)
        self.panel.schedule_toggled.connect(self.schedule_toggled)
        self.panel.clock_scale_changed.connect(self.clock_scale_changed)
        self.panel.sched_scale_changed.connect(self.sched_scale_changed)
        self.panel.sched_color_selected.connect(self.sched_color_changed)
        self.panel.sw_action.connect(self.sw_action)
        self.panel.timer_action.connect(self.timer_action)
        self.panel.settings_requested.connect(self.settings_requested)
        self.panel.chronos_requested.connect(self.chronos_requested)
        self.panel.close_widget_requested.connect(self.close_requested)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        cx, cy = w / 2.0, h / 2.0
        r = 18.0

        # 外側のグロー円
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(56, 189, 248, 30)))
        painter.drawEllipse(QRectF(cx - r - 3, cy - r - 3, (r + 3) * 2, (r + 3) * 2))

        # 円形ベース (ダークガラス)
        grad = QLinearGradient(cx - r, cy - r, cx + r, cy + r)
        grad.setColorAt(0.0, QColor(15, 23, 42, 230))
        grad.setColorAt(1.0, QColor(30, 41, 59, 245))
        painter.setBrush(QBrush(grad))
        painter.setPen(QPen(QColor(56, 189, 248, 230), 2.0))
        painter.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))

        # 中心のシアン・コア dot + アナログ針
        core_r = 7.5
        core_grad = QLinearGradient(cx - core_r, cy - core_r, cx + core_r, cy + core_r)
        core_grad.setColorAt(0.0, QColor(56, 189, 248, 255))
        core_grad.setColorAt(1.0, QColor(2, 132, 199, 255))
        painter.setBrush(QBrush(core_grad))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QRectF(cx - core_r, cy - core_r, core_r * 2, core_r * 2))

        # コア内部の小さなアナログ時計の針（ホワイト）
        painter.save()
        painter.translate(cx, cy)
        needle_pen = QPen(QColor(255, 255, 255, 240))
        needle_pen.setWidthF(1.4)
        needle_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(needle_pen)
        painter.drawLine(0, 0, 0, -4)  # 12時方向（分針）
        painter.drawLine(0, 0, 3, 0)   # 3時方向（時針）
        painter.restore()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_dragging = True
            self.has_dragged = False
            self.drag_start = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()

    def mouseMoveEvent(self, event):
        if self.is_dragging:
            cur_pos = event.globalPosition().toPoint()
            delta = cur_pos - self.drag_start - self.pos()
            if abs(delta.x()) > 2 or abs(delta.y()) > 2:
                self.has_dragged = True
            self.move(cur_pos - self.drag_start)
            if self.panel.isVisible():
                self.position_panel()
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            if self.is_dragging:
                self.is_dragging = False
                if self.has_dragged:
                    self.position_changed.emit(self.x(), self.y())
                else:
                    self.toggle_panel()
            event.accept()

    def toggle_panel(self):
        if self.panel.isVisible():
            self.panel.hide()
        else:
            self.position_panel()
            self.panel.show()

    def position_panel(self):
        p_w = self.panel.width()
        p_h = self.panel.height()

        target_x = self.x() - p_w + 40
        target_y = self.y() - p_h - 10
        if target_y < 40:
            target_y = self.y() + self.height() + 10

        self.panel.move(max(10, target_x), max(10, target_y))

    def hide(self):
        self.panel.hide()
        super().hide()
