"""
ニュース速報＆市場ティッカーカード (cards/news_card.py)
- Yahoo!ニュース (10ジャンル)、NHK、BBC、ITmedia等のプリセット＆カスタムRSS切替
- 為替 (USD/JPY) & 日経平均株価リアルタイム表示
- 記事クリックでブラウザオープン
- カード個別ソース選択対応
"""

import webbrowser
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QScrollArea, QFrame
)

from widget_window import WidgetWindow
import data_sources


class NewsFetchWorker(QThread):
    finished = Signal(list, dict)

    def __init__(self, source_key: str, custom_sources: list):
        super().__init__()
        self.source_key = source_key
        self.custom_sources = custom_sources

    def run(self):
        articles = data_sources.get_latest_news(self.source_key, self.custom_sources)
        tickers = data_sources.get_market_tickers()
        self.finished.emit(articles, tickers)


class NewsCard(WidgetWindow):
    def __init__(self, card_id: str = "news_1"):
        super().__init__(card_id=card_id, title="ニュース速報", icon_text="📰")

        self.custom_sources = []
        self._current_source = "yahoo_top"
        self.worker = None
        self.article_labels = []

        self.init_card_ui()
        self.request_refresh()

    @property
    def current_source(self) -> str:
        return self._current_source

    def init_card_ui(self):
        self.layout = QVBoxLayout(self.content_widget)
        self.layout.setContentsMargins(0, 4, 0, 0)
        self.layout.setSpacing(6)

        # 1. ヘッダーサブバー (ソース選択コンボボックス)
        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(0, 0, 0, 0)

        self.combo_source = QComboBox()
        self.combo_source.setStyleSheet("""
            QComboBox {
                background: rgba(30, 41, 59, 0.8);
                color: #f1f5f9;
                border: 1px solid rgba(148, 163, 184, 0.3);
                border-radius: 6px;
                padding: 3px 8px;
                font-size: 11px;
            }
            QComboBox::drop-down {
                border: none;
                width: 18px;
            }
            QComboBox QAbstractItemView {
                background: #0f172a;
                color: #f1f5f9;
                selection-background-color: #3b82f6;
                border: 1px solid rgba(148, 163, 184, 0.3);
            }
        """)
        self.populate_sources()
        self.combo_source.currentIndexChanged.connect(self.on_source_changed)
        top_bar.addWidget(self.combo_source)
        self.layout.addLayout(top_bar)

        # 2. 為替＆日経平均ティッカー
        self.ticker_frame = QFrame()
        self.ticker_frame.setStyleSheet("""
            QFrame {
                background: rgba(30, 41, 59, 0.5);
                border: 1px solid rgba(148, 163, 184, 0.15);
                border-radius: 6px;
            }
        """)
        t_layout = QHBoxLayout(self.ticker_frame)
        t_layout.setContentsMargins(8, 4, 8, 4)

        self.lbl_usd = QLabel("USD/JPY: --.--")
        self.lbl_usd.setStyleSheet("font-size: 10px; font-weight: bold; color: #38bdf8;")

        self.lbl_nikkei = QLabel("日経平均: --,---")
        self.lbl_nikkei.setStyleSheet("font-size: 10px; font-weight: bold; color: #34d399;")
        self.lbl_nikkei.setAlignment(Qt.AlignmentFlag.AlignRight)

        t_layout.addWidget(self.lbl_usd)
        t_layout.addStretch()
        t_layout.addWidget(self.lbl_nikkei)
        self.layout.addWidget(self.ticker_frame)

        # 3. ニュース記事スクロールエリア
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

    def populate_sources(self):
        self.combo_source.blockSignals(True)
        self.combo_source.clear()

        all_sources = data_sources.get_all_news_sources(self.custom_sources)
        for key, info in all_sources.items():
            self.combo_source.addItem(f"{info.get('name', key)}", key)

        # 現在のソースを選択
        idx = self.combo_source.findData(self._current_source)
        if idx >= 0:
            self.combo_source.setCurrentIndex(idx)

        self.combo_source.blockSignals(False)

    def set_custom_sources(self, custom_sources: list):
        self.custom_sources = custom_sources
        self.populate_sources()

    def set_selected_source(self, source_key: str):
        self._current_source = source_key
        idx = self.combo_source.findData(source_key)
        if idx >= 0:
            self.combo_source.blockSignals(True)
            self.combo_source.setCurrentIndex(idx)
            self.combo_source.blockSignals(False)
        self.request_refresh()

    def on_source_changed(self, index: int):
        data = self.combo_source.itemData(index)
        if data:
            self._current_source = data
            self.request_refresh()

    def request_refresh(self):
        if self.worker and self.worker.isRunning():
            return
        self.worker = NewsFetchWorker(self._current_source, self.custom_sources)
        self.worker.finished.connect(self.on_data_loaded)
        self.worker.start()

    def on_font_size_changed(self, size: int):
        sub_size = max(9, size - 2)
        self.lbl_usd.setStyleSheet(f"font-size: {sub_size}px; font-weight: bold; color: #38bdf8;")
        self.lbl_nikkei.setStyleSheet(f"font-size: {sub_size}px; font-weight: bold; color: #34d399;")
        for lbl in self.article_labels:
            try:
                lbl.setStyleSheet(f"font-size: {size}px; color: #f1f5f9; font-weight: normal;")
            except Exception:
                pass

    def on_data_loaded(self, articles: list, tickers: dict):
        # 1. ティッカー更新
        usdjpy = tickers.get("usdjpy", "--.--")
        nikkei = tickers.get("nikkei", "--,---")
        nikkei_diff = tickers.get("nikkei_diff", "")
        sub_size = max(9, self.font_size - 2)
        self.lbl_usd.setStyleSheet(f"font-size: {sub_size}px; font-weight: bold; color: #38bdf8;")
        self.lbl_nikkei.setStyleSheet(f"font-size: {sub_size}px; font-weight: bold; color: #34d399;")
        self.lbl_usd.setText(f"💵 USD/JPY: {usdjpy}")
        self.lbl_nikkei.setText(f"📈 日経: {nikkei} {nikkei_diff}")

        # 2. 記事一覧更新
        while self.scroll_layout.count():
            item = self.scroll_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self.article_labels.clear()

        if not articles:
            lbl = QLabel("記事を取得できませんでした")
            lbl.setStyleSheet(f"color: #94a3b8; font-size: {self.font_size}px;")
            self.scroll_layout.addWidget(lbl)
            self.set_updated_time()
            return

        for art in articles:
            title = art.get("title", "")
            link = art.get("link", "")
            pub_date = art.get("pub_date", "")

            item_frame = QFrame()
            item_frame.setStyleSheet("""
                QFrame {
                    background: rgba(30, 41, 59, 0.45);
                    border: 1px solid rgba(148, 163, 184, 0.12);
                    border-radius: 6px;
                    padding: 2px;
                }
                QFrame:hover {
                    background: rgba(51, 65, 85, 0.6);
                    border: 1px solid rgba(56, 189, 248, 0.4);
                }
            """)
            i_layout = QVBoxLayout(item_frame)
            i_layout.setContentsMargins(6, 5, 6, 5)
            i_layout.setSpacing(2)

            lbl_title = QLabel(f"• {title}")
            lbl_title.setStyleSheet(f"font-size: {self.font_size}px; color: #f1f5f9; font-weight: normal;")
            lbl_title.setWordWrap(True)
            self.article_labels.append(lbl_title)

            i_layout.addWidget(lbl_title)

            if link:
                def make_opener(url):
                    return lambda event: webbrowser.open(url)
                item_frame.mousePressEvent = make_opener(link)
                item_frame.setCursor(Qt.CursorShape.PointingHandCursor)
                item_frame.setToolTip(f"{title}\n(クリックで記事を読む)")

            self.scroll_layout.addWidget(item_frame)

        self.scroll_layout.addStretch()
        self.set_updated_time()
