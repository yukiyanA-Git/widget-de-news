"""
フレームレス・半透明カード型ウィジェット基底クラス (widget_window.py)
- 半透明ダークカードUI (ガラスモーフィズム風)
- ウィンドウのドラッグ移動
- 右下のリサイズグリップによる自由なリサイズ
- ピン留め (常に最前面 / 通常)
- 最小化 / 折りたたみ
- 閉じる / 設定呼び出し
- 状態 (位置、サイズ、ピン留め等) の保存・復元
"""

from PySide6.QtCore import Qt, QPoint, QSize, Signal
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QCursor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QGraphicsDropShadowEffect, QFrame, QSizePolicy
)


class ResizeGrip(QWidget):
    """カード右下隅のリサイズグリップ (3本斜線)"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(16, 16)
        self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        self.is_resizing = False
        self.drag_start_pos = QPoint()
        self.orig_size = QSize()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(148, 163, 184, 160), 1.5)
        painter.setPen(pen)

        w, h = self.width(), self.height()
        # 3本の斜線を描画
        for offset in [4, 8, 12]:
            painter.drawLine(w - offset, h - 2, w - 2, h - offset)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_resizing = True
            self.drag_start_pos = event.globalPosition().toPoint()
            p = self.window()
            self.orig_size = p.size()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.is_resizing:
            delta = event.globalPosition().toPoint() - self.drag_start_pos
            p = self.window()
            new_w = max(p.minimumWidth(), self.orig_size.width() + delta.x())
            new_h = max(p.minimumHeight(), self.orig_size.height() + delta.y())
            p.resize(new_w, new_h)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_resizing = False
            event.accept()


class WidgetWindow(QWidget):
    closed = Signal(str)               # card_id
    settings_requested = Signal()      # 設定ダイアログ要求

    def __init__(self, card_id: str, title: str = "Widget", icon_text: str = "📦", parent=None):
        super().__init__(parent)
        self.card_id = card_id
        self.card_title = title
        self.icon_text = icon_text

        self.is_pinned = True
        self.is_collapsed = False
        self.card_opacity = 0.94
        self.font_size = 12
        self.saved_height = 260
        self.drag_pos = QPoint()
        self.is_dragging = False

        self.init_window_flags()
        self.resize(330, 260)
        self.init_ui()

    def init_window_flags(self):
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.SubWindow
        if self.is_pinned:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(240, 100)

    def init_ui(self):
        # ルートレイアウト（外周にシャドウ用のマージンを確保）
        self.root_layout = QVBoxLayout(self)
        self.root_layout.setContentsMargins(8, 8, 8, 8)
        self.root_layout.setSpacing(0)

        # メインコンテナフレーム
        self.container = QFrame(self)
        self.container.setObjectName("CardContainer")
        self.apply_container_style()

        # ドロップシャドウ
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(16)
        shadow.setColor(QColor(0, 0, 0, 140))
        shadow.setOffset(0, 4)
        self.container.setGraphicsEffect(shadow)

        self.container_layout = QVBoxLayout(self.container)
        self.container_layout.setContentsMargins(10, 8, 10, 8)
        self.container_layout.setSpacing(6)

        # --- ヘッダーバー ---
        self.header_widget = QWidget()
        self.header_layout = QHBoxLayout(self.header_widget)
        self.header_layout.setContentsMargins(0, 0, 0, 0)
        self.header_layout.setSpacing(4)

        # アイコン + タイトル
        self.lbl_icon = QLabel(self.icon_text)
        self.lbl_icon.setStyleSheet("font-size: 14px; background: transparent;")
        self.lbl_title = QLabel(self.card_title)
        self.lbl_title.setStyleSheet("font-size: 12px; font-weight: bold; color: #f8fafc; background: transparent;")

        self.header_layout.addWidget(self.lbl_icon)
        self.header_layout.addWidget(self.lbl_title)
        self.header_layout.addStretch()

        # ボタン群
        btn_style = """
            QPushButton {
                background: transparent;
                color: #94a3b8;
                border: none;
                border-radius: 4px;
                font-size: 11px;
                padding: 2px 4px;
                min-width: 18px;
                max-height: 18px;
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 0.12);
                color: #f1f5f9;
            }
            QPushButton:pressed {
                background: rgba(255, 255, 255, 0.2);
            }
        """

        # 文字サイズ変更ボタン (A- / A+)
        self.btn_font_minus = QPushButton("A-")
        self.btn_font_minus.setToolTip("文字サイズを小さく")
        self.btn_font_minus.setStyleSheet(btn_style)
        self.btn_font_minus.clicked.connect(lambda: self.change_font_size(-1))

        self.btn_font_plus = QPushButton("A+")
        self.btn_font_plus.setToolTip("文字サイズを大きく")
        self.btn_font_plus.setStyleSheet(btn_style)
        self.btn_font_plus.clicked.connect(lambda: self.change_font_size(1))

        self.btn_pin = QPushButton("📌")
        self.btn_pin.setToolTip("最前面に固定 / 解除")
        self.btn_pin.setStyleSheet(btn_style)
        self.btn_pin.clicked.connect(self.toggle_pin)

        self.btn_refresh = QPushButton("🔄")
        self.btn_refresh.setToolTip("更新")
        self.btn_refresh.setStyleSheet(btn_style)
        self.btn_refresh.clicked.connect(self.request_refresh)

        self.btn_settings = QPushButton("⚙")
        self.btn_settings.setToolTip("設定を開く (ウィジェット選択・地域・ニュース / タスクトレイからも開けます)")
        self.btn_settings.setStyleSheet("""
            QPushButton {
                background: rgba(56, 189, 248, 0.14);
                color: #bae6fd;
                border: 1px solid rgba(56, 189, 248, 0.25);
                border-radius: 4px;
                font-size: 11px;
                padding: 2px 5px;
                min-width: 18px;
                max-height: 18px;
            }
            QPushButton:hover {
                background: rgba(56, 189, 248, 0.35);
                color: #ffffff;
            }
        """)
        self.btn_settings.clicked.connect(self.settings_requested.emit)

        self.btn_collapse = QPushButton("▲")
        self.btn_collapse.setToolTip("折りたたみ")
        self.btn_collapse.setStyleSheet(btn_style)
        self.btn_collapse.clicked.connect(self.toggle_collapse)

        self.btn_close = QPushButton("✕")
        self.btn_close.setToolTip("非表示")
        self.btn_close.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #94a3b8;
                border: none;
                border-radius: 4px;
                font-size: 11px;
                padding: 2px 4px;
                min-width: 18px;
                max-height: 18px;
            }
            QPushButton:hover {
                background: rgba(239, 68, 68, 0.7);
                color: #ffffff;
            }
        """)
        self.btn_close.clicked.connect(self.close_card)

        self.header_layout.addWidget(self.btn_font_minus)
        self.header_layout.addWidget(self.btn_font_plus)
        self.header_layout.addWidget(self.btn_refresh)
        self.header_layout.addWidget(self.btn_pin)
        self.header_layout.addWidget(self.btn_settings)
        self.header_layout.addWidget(self.btn_collapse)
        self.header_layout.addWidget(self.btn_close)

        self.container_layout.addWidget(self.header_widget)

        # 区切り線
        self.divider = QFrame()
        self.divider.setFrameShape(QFrame.Shape.HLine)
        self.divider.setStyleSheet("background-color: rgba(148, 163, 184, 0.2); max-height: 1px; border: none;")
        self.container_layout.addWidget(self.divider)

        # コンテンツエリア (各派生クラスが利用)
        self.content_widget = QWidget()
        self.content_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.container_layout.addWidget(self.content_widget)

        # フッターバー (更新日時 & リサイズグリップ配置用)
        self.footer_widget = QWidget()
        self.footer_layout = QHBoxLayout(self.footer_widget)
        self.footer_layout.setContentsMargins(4, 0, 0, 0)
        self.footer_layout.setSpacing(4)

        self.lbl_updated = QLabel("")
        self.lbl_updated.setStyleSheet("color: #64748b; font-size: 10px; background: transparent;")
        self.footer_layout.addWidget(self.lbl_updated)
        self.footer_layout.addStretch()

        self.resize_grip = ResizeGrip(self)
        self.footer_layout.addWidget(self.resize_grip)
        self.container_layout.addWidget(self.footer_widget)

        self.root_layout.addWidget(self.container)

    def apply_container_style(self):
        alpha = int(self.card_opacity * 255)
        # ダークグラスモーフィズムデザイン
        self.container.setStyleSheet(f"""
            QFrame#CardContainer {{
                background-color: rgba(15, 23, 42, {alpha});
                border: 1px solid rgba(148, 163, 184, 0.25);
                border-radius: 12px;
            }}
        """)

    def set_card_opacity(self, opacity: float):
        self.card_opacity = max(0.2, min(1.0, opacity))
        self.apply_container_style()

    def set_card_title(self, title: str):
        self.card_title = title
        self.lbl_title.setText(title)

    def toggle_pin(self):
        self.is_pinned = not self.is_pinned
        self.btn_pin.setText("📌" if self.is_pinned else "📍")
        self.btn_pin.setStyleSheet(
            "QPushButton { background: rgba(59, 130, 246, 0.35); color: #60a5fa; border: none; border-radius: 4px; font-size: 11px; padding: 2px 4px; min-width: 18px; }"
            if self.is_pinned else
            "QPushButton { background: transparent; color: #94a3b8; border: none; border-radius: 4px; font-size: 11px; padding: 2px 4px; min-width: 18px; }"
        )
        pos = self.pos()
        sz = self.size()
        self.init_window_flags()
        self.resize(sz)
        self.move(pos)
        self.show()

    def toggle_collapse(self):
        self.is_collapsed = not self.is_collapsed
        if self.is_collapsed:
            self.saved_height = self.height()
            self.content_widget.hide()
            self.footer_widget.hide()
            self.divider.hide()
            self.btn_collapse.setText("▼")
            self.setFixedHeight(50)
        else:
            self.content_widget.show()
            self.footer_widget.show()
            self.divider.show()
            self.btn_collapse.setText("▲")
            self.setMinimumHeight(100)
            self.setMaximumHeight(16777215)
            self.resize(self.width(), self.saved_height)

    def close_card(self):
        self.hide()
        self.closed.emit(self.card_id)

    def set_updated_time(self, time_str: str = ""):
        """カード下部に最終更新時刻を表示"""
        if not time_str:
            import datetime
            time_str = datetime.datetime.now().strftime("%H:%M")
        self.lbl_updated.setText(f"🕒 {time_str}更新")

    def change_font_size(self, delta: int):
        """フォントサイズを相対変更"""
        new_size = max(9, min(22, self.font_size + delta))
        self.set_font_size(new_size)

    def set_font_size(self, size: int):
        """フォントサイズを設定してUIへ反映"""
        self.font_size = max(9, min(22, size))
        self.on_font_size_changed(self.font_size)

    def on_font_size_changed(self, size: int):
        """派生クラスでオーバーライドして各UI要素のフォントサイズを動的に変更"""
        pass

    def request_refresh(self):
        """派生クラスでオーバーライドしてデータ再読み込みを行う"""
        pass

    # --- ウィンドウのドラッグ移動 ---
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            # ヘッダー付近をクリックした場合にドラッグ開始
            if event.position().y() <= 45:
                self.is_dragging = True
                self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                event.accept()

    def mouseMoveEvent(self, event):
        if self.is_dragging and event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self.is_dragging = False

    # --- 状態の保存と復元 ---
    def get_state(self) -> dict:
        return {
            "x": self.x(),
            "y": self.y(),
            "width": self.width(),
            "height": self.saved_height if self.is_collapsed else self.height(),
            "font_size": self.font_size,
            "is_pinned": self.is_pinned,
            "is_collapsed": self.is_collapsed
        }

    def apply_state(self, state: dict):
        if not state:
            return
        x = state.get("x", self.x())
        y = state.get("y", self.y())
        w = state.get("width", self.width())
        h = state.get("height", self.height())
        self.move(x, y)
        self.resize(w, h)
        self.saved_height = h

        if state.get("font_size"):
            self.set_font_size(state.get("font_size", 12))

        if state.get("is_pinned") is not None:
            self.is_pinned = state.get("is_pinned", True)
            self.btn_pin.setText("📌" if self.is_pinned else "📍")

        if state.get("is_collapsed", False):
            self.toggle_collapse()
