"""
鉄道運行情報カード (cards/transit_card.py)
- 地域設定に応じた監視対象路線のリアルタイム運行情報
- 遅延・運転見合わせ・平常運転のステータス表示＆カラーバッジ
- 異変検知通知シグナル (data_loaded)
- 各路線の詳細リンク対応
"""

import webbrowser
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QScrollArea, QPushButton
)

from widget_window import WidgetWindow
import data_sources


class TransitFetchWorker(QThread):
    finished = Signal(list)

    def __init__(self, target_lines: list, feed_url: str):
        super().__init__()
        self.target_lines = target_lines
        self.feed_url = feed_url

    def run(self):
        lines = data_sources.get_transit_info(self.target_lines, self.feed_url)
        self.finished.emit(lines)


class TransitCard(WidgetWindow):
    data_loaded = Signal(list)

    def __init__(self, card_id: str = "transit_1"):
        super().__init__(card_id=card_id, title="鉄道運行情報", icon_text="🚆")

        self.feed_url = "https://transit.yahoo.co.jp/rss/traffic/kanto"
        self.available_lines = []
        self.selected_lines = None
        self.worker = None

        self.init_card_ui()
        self.request_refresh()

    def init_card_ui(self):
        self.layout = QVBoxLayout(self.content_widget)
        self.layout.setContentsMargins(0, 4, 0, 0)
        self.layout.setSpacing(4)

        # スクロールエリア
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("""
            QScrollArea {
                background: transparent;
                border: none;
            }
            QScrollBar:vertical {
                background: rgba(15, 23, 42, 0.4);
                width: 6px;
                border-radius: 3px;
            }
            QScrollBar::handle:vertical {
                background: rgba(148, 163, 184, 0.4);
                border-radius: 3px;
            }
        """)

        self.scroll_content = QWidget()
        self.scroll_layout = QVBoxLayout(self.scroll_content)
        self.scroll_layout.setContentsMargins(0, 0, 0, 0)
        self.scroll_layout.setSpacing(4)
        self.scroll.setWidget(self.scroll_content)

        self.layout.addWidget(self.scroll)

    def set_regional_transit(self, feed_url: str, available_lines: list, selected_lines: list = None, location_name: str = ""):
        self.feed_url = feed_url
        self.available_lines = available_lines
        self.selected_lines = selected_lines
        if location_name:
            self.set_card_title(f"鉄道運行 ({location_name})")
        self.request_refresh()

    def _get_target_line_objects(self) -> list:
        if not self.available_lines:
            return []
        if self.selected_lines is None:
            return [l for l in self.available_lines if l.get("default", True)]
        matched = [l for l in self.available_lines if l["name"] in self.selected_lines]
        if not matched:
            # 選択路線が新地域の路線と1つも一致しない場合はデフォルト路線を返す
            return [l for l in self.available_lines if l.get("default", True)]
        return matched

    def request_refresh(self):
        if self.worker and self.worker.isRunning():
            return
        targets = self._get_target_line_objects()
        self.worker = TransitFetchWorker(targets, self.feed_url)
        self.worker.finished.connect(self.on_data_loaded)
        self.worker.start()

        self.line_labels = []

    def on_font_size_changed(self, size: int):
        for lbl_name, lbl_status, status_color in self.line_labels:
            try:
                lbl_name.setStyleSheet(f"font-size: {size}px; font-weight: bold; color: #f8fafc;")
                lbl_status.setStyleSheet(f"font-size: {size}px; font-weight: bold; color: {status_color};")
            except Exception:
                pass

    def on_data_loaded(self, lines: list):
        # 既存アイテムをクリア
        while self.scroll_layout.count():
            item = self.scroll_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self.line_labels.clear()

        if not lines:
            lbl = QLabel("対象路線の情報がありません")
            lbl.setStyleSheet(f"color: #94a3b8; font-size: {self.font_size}px;")
            self.scroll_layout.addWidget(lbl)
            self.set_updated_time()
            self.data_loaded.emit([])
            return

        for line in lines:
            name = line.get("name", "")
            status = line.get("status", "平常運転")
            detail = line.get("detail", "")
            is_trouble = line.get("is_trouble", False)
            link = line.get("link", "https://transit.yahoo.co.jp/diainfo")

            row = QFrame()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(8, 5, 8, 5)

            # ステータスごとの配色
            if is_trouble:
                if "見合わせ" in status:
                    status_color = "#ef4444"  # 赤
                    bg_color = "rgba(239, 68, 68, 0.15)"
                else:
                    status_color = "#f59e0b"  # 黄
                    bg_color = "rgba(245, 158, 11, 0.15)"
            else:
                status_color = "#10b981"      # 緑
                bg_color = "rgba(30, 41, 59, 0.5)"

            row.setStyleSheet(f"""
                QFrame {{
                    background: {bg_color};
                    border: 1px solid rgba(148, 163, 184, 0.15);
                    border-radius: 6px;
                }}
                QFrame:hover {{
                    border: 1px solid rgba(148, 163, 184, 0.4);
                }}
            """)

            lbl_name = QLabel(name)
            lbl_name.setStyleSheet(f"font-size: {self.font_size}px; font-weight: bold; color: #f8fafc;")

            lbl_status = QLabel(status)
            lbl_status.setStyleSheet(f"font-size: {self.font_size}px; font-weight: bold; color: {status_color};")
            lbl_status.setAlignment(Qt.AlignmentFlag.AlignRight)

            self.line_labels.append((lbl_name, lbl_status, status_color))

            if detail:
                row.setToolTip(f"{name}: {status}\n{detail}\n(クリックで路線情報を表示)")
            else:
                row.setToolTip(f"{name}: {status}")

            # クリックイベント
            def make_click_handler(url):
                return lambda event: webbrowser.open(url)
            row.mousePressEvent = make_click_handler(link)
            row.setCursor(Qt.CursorShape.PointingHandCursor)

            row_layout.addWidget(lbl_name)
            row_layout.addStretch()
            row_layout.addWidget(lbl_status)

            self.scroll_layout.addWidget(row)

        self.scroll_layout.addStretch()
        self.set_updated_time()
        self.data_loaded.emit(lines)
