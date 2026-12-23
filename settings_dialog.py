"""
設定ダイアログ (settings_dialog.py)
- ウィジェット選択 (ON/OFF一括選択)
- 全国地域解決＆監視路線選択
- 複数ニュースカード管理＆カスタムRSS登録
- 透明度プレビュー・自動更新・通知・スタートアップ設定
- 自社クロスプロモーション広告＆サポート窓口
"""

import os
import sys
import copy
from PySide6.QtCore import Qt, Signal, QTimer, QUrl, QEvent
from PySide6.QtGui import QPixmap, QDesktopServices
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTabWidget, QWidget, QCheckBox, QSlider, QSpinBox, QLineEdit,
    QListWidget, QListWidgetItem, QGroupBox, QScrollArea, QFrame,
    QMessageBox, QComboBox, QFormLayout
)

import location_resolver
import data_sources


class SettingsDialog(QDialog):
    opacity_preview = Signal(float)
    settings_changed = Signal(dict)

    def __init__(self, current_settings: dict, parent=None):
        super().__init__(parent)
        self.settings = copy.deepcopy(current_settings)
        self.original_opacity = self.settings.get("opacity", 0.94)

        self.setWindowTitle("設定 - widgetでnews")
        self.setMinimumSize(580, 570)
        self.setStyleSheet("""
            QDialog {
                background-color: #0f172a;
                color: #f1f5f9;
                font-family: 'Segoe UI', 'Meiryo', sans-serif;
            }
            QTabWidget::pane {
                border: 1px solid rgba(148, 163, 184, 0.2);
                border-radius: 8px;
                background: #1e293b;
                padding: 10px;
            }
            QTabBar::tab {
                background: #0f172a;
                color: #94a3b8;
                border: 1px solid rgba(148, 163, 184, 0.2);
                border-bottom: none;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                padding: 8px 14px;
                margin-right: 4px;
                font-weight: bold;
            }
            QTabBar::tab:selected {
                background: #1e293b;
                color: #38bdf8;
                border-color: rgba(56, 189, 248, 0.4);
            }
            QGroupBox {
                border: 1px solid rgba(148, 163, 184, 0.2);
                border-radius: 8px;
                margin-top: 12px;
                padding-top: 14px;
                font-weight: bold;
                color: #cbd5e1;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 0 6px;
                color: #38bdf8;
            }
            QCheckBox {
                color: #f1f5f9;
                spacing: 8px;
                font-size: 12px;
            }
            QCheckBox::indicator {
                width: 16px;
                height: 16px;
                border-radius: 4px;
                border: 1px solid rgba(148, 163, 184, 0.4);
                background: rgba(15, 23, 42, 0.6);
            }
            QCheckBox::indicator:checked {
                background: #3b82f6;
                border-color: #60a5fa;
                image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'><path fill='none' stroke='white' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round' d='M3.5 8.5l3 3 6-6'/></svg>");
            }
            QLineEdit, QComboBox, QSpinBox {
                background: #0f172a;
                border: 1px solid rgba(148, 163, 184, 0.3);
                border-radius: 6px;
                padding: 6px 10px;
                color: #f1f5f9;
                font-size: 12px;
            }
            QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
                border: 1px solid #38bdf8;
            }
            QPushButton {
                background: #3b82f6;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 7px 16px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background: #2563eb;
            }
            QPushButton:pressed {
                background: #1d4ed8;
            }
            QPushButton#btnCancel {
                background: rgba(148, 163, 184, 0.2);
                color: #cbd5e1;
            }
            QPushButton#btnCancel:hover {
                background: rgba(148, 163, 184, 0.3);
            }
        """)

        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        # タイトルヘッダー
        title_box = QHBoxLayout()
        lbl_title = QLabel("⚙️ 設定")
        lbl_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #f8fafc;")
        lbl_sub = QLabel("ウィジェットの表示選択と各種設定")
        lbl_sub.setStyleSheet("font-size: 12px; color: #94a3b8; margin-top: 4px;")
        title_box.addWidget(lbl_title)
        title_box.addWidget(lbl_sub)
        title_box.addStretch()
        main_layout.addLayout(title_box)

        # タブウィジェット
        self.tabs = QTabWidget()
        self.tab_launcher = QWidget()
        self.tab_clock_calendar = QWidget()
        self.tab_location = QWidget()
        self.tab_news = QWidget()
        self.tab_general = QWidget()

        self.tabs.addTab(self.tab_launcher, "🧩 ウィジェット選択")
        self.tabs.addTab(self.tab_clock_calendar, "🕒 時計・予定")
        self.tabs.addTab(self.tab_location, "📍 地域・路線")
        self.tabs.addTab(self.tab_news, "📰 ニュース＆RSS")
        self.tabs.addTab(self.tab_general, "⚙️ 全般・表示")

        self.setup_launcher_tab()
        self.setup_clock_calendar_tab()
        self.setup_location_tab()
        self.setup_news_tab()
        self.setup_general_tab()

        main_layout.addWidget(self.tabs)


        # 下部ボタンバー
        btn_box = QHBoxLayout()
        self.chk_startup_launcher = QCheckBox("起動時に「設定」画面を開く")
        self.chk_startup_launcher.setChecked(self.settings.get("show_launcher_on_startup", True))
        btn_box.addWidget(self.chk_startup_launcher)
        btn_box.addStretch()

        btn_cancel = QPushButton("キャンセル")
        btn_cancel.setObjectName("btnCancel")
        btn_cancel.clicked.connect(self.reject)

        btn_apply = QPushButton("設定を保存して適用")
        btn_apply.clicked.connect(self.save_and_apply)

        btn_box.addWidget(btn_cancel)
        btn_box.addWidget(btn_apply)
        main_layout.addLayout(btn_box)

        # ✨【自社ブランド ＆ LoginManager仕様スライド広告 ＆ サポート窓口】
        self.setup_promo_banner(main_layout)

    # --- 1. ランチャータブ ---
    def setup_launcher_tab(self):
        layout = QVBoxLayout(self.tab_launcher)
        layout.setSpacing(12)

        grp = QGroupBox("📌 配置するウィジェットの選択 (ON / OFF)")
        g_layout = QVBoxLayout(grp)
        g_layout.setSpacing(10)

        enabled_types = set(self.settings.get("enabled_cards", []))

        self.chk_disaster = QCheckBox("⚠️ 防災・地震速報 (今日の天気・警報注意報・最新地震)")
        self.chk_disaster.setChecked("disaster" in enabled_types)

        self.chk_amedas = QCheckBox("🌧️ 雨雲レーダー＆アメダス実況 (高解像度ナウキャスト＋地図合成)")
        self.chk_amedas.setChecked("amedas" in enabled_types)

        self.chk_transit = QCheckBox("🚆 鉄道運行情報 (路線の遅延・見合わせ自動検出)")
        self.chk_transit.setChecked("transit" in enabled_types)

        self.chk_pc_monitor = QCheckBox("💻 PCシステムモニター (CPU/RAM/SSD/リアルタイム通信速度/最大負荷アプリ)")
        self.chk_pc_monitor.setChecked("pc_monitor" in enabled_types)

        self.chk_news = QCheckBox("📰 ニュース速報 (速報記事一覧・為替USD/JPY・日経平均株価)")
        self.chk_news.setChecked("news" in enabled_types)

        self.chk_clock_calendar = QCheckBox("🕒 時計＆予定 (デジタル/アナログ/タイマー/Chronos/Google連携)")
        self.chk_clock_calendar.setChecked("clock_calendar" in enabled_types)

        g_layout.addWidget(self.chk_disaster)
        g_layout.addWidget(self.chk_amedas)
        g_layout.addWidget(self.chk_transit)
        g_layout.addWidget(self.chk_pc_monitor)
        g_layout.addWidget(self.chk_news)
        g_layout.addWidget(self.chk_clock_calendar)


        layout.addWidget(grp)

        # クイック操作ガイド（空白解消＆分かりやすい導線案内）
        grp_guide = QGroupBox("💡 基本操作・設定の開き方ガイド")
        guide_layout = QVBoxLayout(grp_guide)
        guide_layout.setSpacing(6)
        guide_items = [
            "• <b>設定の再表示</b>: 各カード右上の <b>「⚙」ボタン</b>、またはタスクバー右下の<b>トレイアイコンをクリック</b>していつでも開けます。（アプリを再起動しても既存の設定画面が前面に出ます）",
            "• <b>移動とサイズ調整</b>: カード上部のタイトルバーをドラッグして配置、右下の<b>斜線グリップ</b>で自由にリサイズできます。",
            "• <b>最前面固定</b>: 各カードの <b>「📌」ボタン</b>で、他ウィンドウの手前に常時表示するか切り替えられます。",
            "• <b>時計＆予定</b>: デスクトップ上の小さな丸い <b>「○」ボタン</b> をドラッグして移動、クリックで時計モード・サイズ・文字色のリモコンが開きます。"
        ]
        for text in guide_items:
            lbl = QLabel(text)
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: #cbd5e1; font-size: 11px; line-height: 1.4;")
            guide_layout.addWidget(lbl)
        layout.addWidget(grp_guide)
        layout.addStretch()

    # --- 1.5 時計・カレンダータブ ---
    def setup_clock_calendar_tab(self):
        layout = QVBoxLayout(self.tab_clock_calendar)
        layout.setSpacing(12)

        cal_cfg = self.settings.get("calendar_settings", {})

        # 1. 時計表示設定
        grp_clock = QGroupBox("🕒 時計表示設定")
        c_layout = QVBoxLayout(grp_clock)
        c_layout.setSpacing(8)

        row_mode = QHBoxLayout()
        row_mode.addWidget(QLabel("初期表示モード:"))
        self.combo_clock_mode = QComboBox()
        self.combo_clock_mode.addItems(["デジタル時計", "アナログ時計", "タイマー (ポモドーロ)", "ストップウォッチ"])
        mode_idx_map = {"digital": 0, "analog": 1, "timer": 2, "stopwatch": 3}
        curr_mode = cal_cfg.get("clock_mode", "digital")
        self.combo_clock_mode.setCurrentIndex(mode_idx_map.get(curr_mode, 0))
        row_mode.addWidget(self.combo_clock_mode)
        row_mode.addStretch()
        c_layout.addLayout(row_mode)

        row_style = QHBoxLayout()
        row_style.addWidget(QLabel("時計カラーテーマ:"))
        self.combo_clock_style = QComboBox()
        self.combo_clock_style.addItem("ネオンシアン (Neon)", "neon")
        self.combo_clock_style.addItem("ピュアホワイト (White)", "white")
        self.combo_clock_style.addItem("サイバーグリーン (Green)", "green")
        self.combo_clock_style.addItem("アンバーゴールド (Amber)", "amber")
        curr_style = cal_cfg.get("clock_style", "neon")
        for i in range(self.combo_clock_style.count()):
            if self.combo_clock_style.itemData(i) == curr_style:
                self.combo_clock_style.setCurrentIndex(i)
                break
        row_style.addWidget(self.combo_clock_style)
        row_style.addStretch()
        c_layout.addLayout(row_style)

        self.chk_clock_seconds = QCheckBox("秒針・秒数表示を有効にする")
        self.chk_clock_seconds.setChecked(cal_cfg.get("show_seconds", True))
        c_layout.addWidget(self.chk_clock_seconds)

        self.chk_show_schedule = QCheckBox("直近の予定・カウントダウンを時計下に表示する")
        self.chk_show_schedule.setChecked(cal_cfg.get("show_schedule", True))
        c_layout.addWidget(self.chk_show_schedule)

        layout.addWidget(grp_clock)

        # 2. カレンダー・予定カウントダウン連携
        grp_cal = QGroupBox("📅 カレンダー＆予定カウントダウン設定")
        cal_layout = QVBoxLayout(grp_cal)
        cal_layout.setSpacing(10)

        row_sync = QHBoxLayout()
        row_sync.addWidget(QLabel("カレンダー同期方式:"))
        self.combo_sync_mode = QComboBox()
        self.combo_sync_mode.addItems([
            "Chronos連携 (Firebase / ローカル)",
            "Googleカレンダー等 (iCal非公開URL)",
            "手動予定入力",
            "同期なし"
        ])
        sync_idx_map = {"chronos": 0, "ical": 1, "manual": 2, "none": 3}
        curr_sync = cal_cfg.get("sync_mode", "chronos")
        self.combo_sync_mode.setCurrentIndex(sync_idx_map.get(curr_sync, 0))
        self.combo_sync_mode.currentIndexChanged.connect(self.on_sync_mode_changed)
        row_sync.addWidget(self.combo_sync_mode)
        row_sync.addStretch()
        cal_layout.addLayout(row_sync)

        # --- A. Chronos 連携フレーム ---
        self.frame_chronos = QFrame()
        self.frame_chronos.setObjectName("frameChronos")
        self.frame_chronos.setStyleSheet("QFrame#frameChronos { background: rgba(15, 23, 42, 0.4); border-radius: 6px; }")
        fc_layout = QVBoxLayout(self.frame_chronos)
        fc_layout.setContentsMargins(10, 8, 10, 8)
        fc_layout.setSpacing(6)

        desc_ch = QLabel("🌟 Webアプリ『Chronos (クロノス)』と当日の直近予定をリアルタイム同期します。\nクラウド(Firestore)またはローカル保存データを直接参照できます。")
        desc_ch.setWordWrap(True)
        desc_ch.setStyleSheet("color: #38bdf8; font-size: 11px;")
        fc_layout.addWidget(desc_ch)

        f_uid = QHBoxLayout()
        f_uid.addWidget(QLabel("Chronos ユーザーUID (任意):"))
        self.txt_chronos_uid = QLineEdit(cal_cfg.get("chronos_uid", ""))
        self.txt_chronos_uid.setPlaceholderText("Firebase AuthのUID (空白時はローカルを自動検索)")
        f_uid.addWidget(self.txt_chronos_uid)
        fc_layout.addLayout(f_uid)

        f_lpath = QHBoxLayout()
        f_lpath.addWidget(QLabel("ローカルデータパス (任意):"))
        self.txt_chronos_path = QLineEdit(cal_cfg.get("chronos_local_path", ""))
        self.txt_chronos_path.setPlaceholderText("chronos-data.json のパス (空白で自動検索)")
        f_lpath.addWidget(self.txt_chronos_path)
        fc_layout.addLayout(f_lpath)

        ch_btn_box = QHBoxLayout()
        btn_test_chronos = QPushButton("⚡ Chronos 接続テスト")
        btn_test_chronos.clicked.connect(self.on_test_chronos)
        btn_open_chronos = QPushButton("🌐 Chronos Webを開く")
        btn_open_chronos.setStyleSheet("background: #0ea5e9; color: #ffffff;")
        btn_open_chronos.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://chronos-app-d149d.web.app/")))
        ch_btn_box.addWidget(btn_test_chronos)
        ch_btn_box.addWidget(btn_open_chronos)
        ch_btn_box.addStretch()
        fc_layout.addLayout(ch_btn_box)

        self.lbl_chronos_status = QLabel("")
        self.lbl_chronos_status.setStyleSheet("font-size: 11px; color: #10b981;")
        fc_layout.addWidget(self.lbl_chronos_status)

        cal_layout.addWidget(self.frame_chronos)

        # --- B. iCal 連携フレーム ---
        self.frame_ical = QFrame()
        self.frame_ical.setObjectName("frameIcal")
        self.frame_ical.setStyleSheet("QFrame#frameIcal { background: rgba(15, 23, 42, 0.4); border-radius: 6px; }")
        fi_layout = QVBoxLayout(self.frame_ical)
        fi_layout.setContentsMargins(10, 8, 10, 8)
        fi_layout.setSpacing(6)

        desc_ical = QLabel("📅 Googleカレンダー設定の「iCal形式の非公開URL」または「webcal://」URLを入力してください。")
        desc_ical.setWordWrap(True)
        desc_ical.setStyleSheet("color: #94a3b8; font-size: 11px;")
        fi_layout.addWidget(desc_ical)

        f_url = QHBoxLayout()
        f_url.addWidget(QLabel("iCal / webcal URL:"))
        self.txt_ical_url = QLineEdit(cal_cfg.get("ical_url", ""))
        self.txt_ical_url.setPlaceholderText("https://calendar.google.com/calendar/ical/.../basic.ics")
        f_url.addWidget(self.txt_ical_url)
        fi_layout.addLayout(f_url)

        ical_btn_box = QHBoxLayout()
        btn_test_ical = QPushButton("⚡ iCal 接続テスト")
        btn_test_ical.clicked.connect(self.on_test_ical)
        ical_btn_box.addWidget(btn_test_ical)
        ical_btn_box.addStretch()
        fi_layout.addLayout(ical_btn_box)

        self.lbl_ical_status = QLabel("")
        self.lbl_ical_status.setStyleSheet("font-size: 11px; color: #10b981;")
        fi_layout.addWidget(self.lbl_ical_status)

        cal_layout.addWidget(self.frame_ical)

        # --- C. 手動予定フレーム ---
        self.frame_manual = QFrame()
        self.frame_manual.setObjectName("frameManual")
        self.frame_manual.setStyleSheet("QFrame#frameManual { background: rgba(15, 23, 42, 0.4); border-radius: 6px; }")
        fm_layout = QVBoxLayout(self.frame_manual)
        fm_layout.setContentsMargins(10, 8, 10, 8)
        fm_layout.setSpacing(6)

        fm_title = QHBoxLayout()
        fm_title.addWidget(QLabel("予定名:"))
        self.txt_manual_title = QLineEdit(cal_cfg.get("manual_title", ""))
        self.txt_manual_title.setPlaceholderText("例: 定例ミーティング、クライアント面談")
        fm_title.addWidget(self.txt_manual_title)
        fm_layout.addLayout(fm_title)

        fm_time = QHBoxLayout()
        fm_time.addWidget(QLabel("開始時刻:"))
        self.txt_manual_time = QLineEdit(cal_cfg.get("manual_time", ""))
        self.txt_manual_time.setPlaceholderText("例: 15:00, 18:30")
        fm_time.addWidget(self.txt_manual_time)
        fm_layout.addLayout(fm_time)

        cal_layout.addWidget(self.frame_manual)

        layout.addWidget(grp_cal)
        layout.addStretch()

        self.on_sync_mode_changed(self.combo_sync_mode.currentIndex())

    def on_sync_mode_changed(self, idx: int):
        self.frame_chronos.setVisible(idx == 0)
        self.frame_ical.setVisible(idx == 1)
        self.frame_manual.setVisible(idx == 2)

    def on_test_chronos(self):
        uid = self.txt_chronos_uid.text().strip()
        lpath = self.txt_chronos_path.text().strip()
        self.lbl_chronos_status.setText("⏳ 取得中...")
        QTimer.singleShot(100, lambda: self._do_test_chronos(uid, lpath))

    def _do_test_chronos(self, uid: str, lpath: str):
        evs, st = data_sources.fetch_chronos_data(uid, lpath)
        if evs or st:
            self.lbl_chronos_status.setText(f"✅ 取得成功: カレンダー予定 {len(evs)}件、付箋 {len(st)}件")
            self.lbl_chronos_status.setStyleSheet("font-size: 11px; color: #10b981;")
        else:
            self.lbl_chronos_status.setText("⚠️ データが見つかりませんでした (UIDまたはファイルパスを確認してください)")
            self.lbl_chronos_status.setStyleSheet("font-size: 11px; color: #ef4444;")

    def on_test_ical(self):
        url = self.txt_ical_url.text().strip()
        if not url:
            self.lbl_ical_status.setText("⚠️ iCal URL を入力してください")
            self.lbl_ical_status.setStyleSheet("font-size: 11px; color: #ef4444;")
            return
        self.lbl_ical_status.setText("⏳ 取得中...")
        QTimer.singleShot(100, lambda: self._do_test_ical(url))

    def _do_test_ical(self, url: str):
        evs = data_sources.fetch_ical_events(url)
        if evs:
            self.lbl_ical_status.setText(f"✅ 取得成功: 予定 {len(evs)}件 を抽出しました")
            self.lbl_ical_status.setStyleSheet("font-size: 11px; color: #10b981;")
        else:
            self.lbl_ical_status.setText("⚠️ 予定を取得できませんでした (URLと公開設定を確認してください)")
            self.lbl_ical_status.setStyleSheet("font-size: 11px; color: #ef4444;")

    # --- 2. 地域・路線タブ ---

    def setup_location_tab(self):
        layout = QVBoxLayout(self.tab_location)
        layout.setSpacing(10)

        # 地域クエリ
        loc_box = QHBoxLayout()
        self.txt_location = QLineEdit(self.settings.get("location_query", "東京都新宿区"))
        self.txt_location.setPlaceholderText("例: 160-0022、東京都新宿区、安食駅...")
        btn_resolve = QPushButton("🔍 地域・駅を自動特定")
        btn_resolve.clicked.connect(self.on_resolve_location)
        loc_box.addWidget(self.txt_location)
        loc_box.addWidget(btn_resolve)
        layout.addLayout(loc_box)

        desc_loc = QLabel("💡 郵便番号（7桁）または県名＋市区町村名、駅名を入力すると、雨雲レーダーの地点と最寄りの鉄道路線が自動特定されます。")
        desc_loc.setStyleSheet("color: #94a3b8; font-size: 11px;")
        layout.addWidget(desc_loc)

        # 解決情報
        loc_data = self.settings.get("location_data", {})
        st_text = f" / 最寄り駅: {loc_data.get('nearest_station')}" if loc_data.get('nearest_station') else ""
        self.lbl_loc_resolved = QLabel(f"📍 現在の特定地域: {loc_data.get('display_name', '東京都新宿区')} (アメダス: {loc_data.get('amedas_name', '練馬')}{st_text})")
        self.lbl_loc_resolved.setStyleSheet("color: #38bdf8; font-size: 12px; font-weight: bold;")
        layout.addWidget(self.lbl_loc_resolved)

        # 路線監視グループ
        grp_lines = QGroupBox("🚆 監視する鉄道路線 (最寄り・主要路線を優先表示)")
        self.lines_layout = QVBoxLayout(grp_lines)
        self.lines_layout.setSpacing(6)

        lbl_line_criteria = QLabel("※ 最寄り駅（徒歩圏内の検出路線）または地域の主要路線が自動でONになります。")
        lbl_line_criteria.setStyleSheet("color: #94a3b8; font-size: 11px;")
        lbl_line_criteria.setWordWrap(True)
        self.lines_layout.addWidget(lbl_line_criteria)

        self.line_checkboxes = []

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("background: transparent; border: none;")
        scroll_content = QWidget()
        self.lines_container = QVBoxLayout(scroll_content)
        self.lines_container.setSpacing(6)
        scroll.setWidget(scroll_content)
        self.lines_layout.addWidget(scroll)

        self.populate_transit_lines(loc_data)

        layout.addWidget(grp_lines)

    def populate_transit_lines(self, loc_data: dict):
        # 既存クリア
        while self.lines_container.count():
            item = self.lines_container.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self.line_checkboxes.clear()

        available = loc_data.get("available_lines", [])
        selected = set(self.settings.get("selected_transit_lines") or [l["name"] for l in available if l.get("default")])

        if not available:
            lbl_empty = QLabel("周辺に鉄道路線が見つかりませんでした")
            lbl_empty.setStyleSheet("color: #94a3b8; font-size: 11px; font-style: italic;")
            self.lines_container.addWidget(lbl_empty)
        else:
            # 優先路線（最寄り駅情報あり、またはdefault=True）とその他（周辺・広域路線）に整理
            primary_lines = [l for l in available if l.get("station") or l.get("default")]
            other_lines = [l for l in available if not (l.get("station") or l.get("default"))]

            if primary_lines:
                lbl_pri = QLabel("📍 検出地域の優先・最寄り路線（自動ON対象）")
                lbl_pri.setStyleSheet("color: #38bdf8; font-size: 11px; font-weight: bold; margin-top: 2px;")
                self.lines_container.addWidget(lbl_pri)
                for line in primary_lines:
                    name = line["name"]
                    st_info = ""
                    if line.get("station"):
                        dist = f" {line['distance']}" if line.get("distance") else ""
                        st_info = f" ({line['station']}駅{dist})"
                    auto_tag = " [自動ON]" if line.get("default", False) else ""
                    chk = QCheckBox(f"{name}{st_info}{auto_tag}")
                    chk.setProperty("line_name", name)
                    chk.setChecked(name in selected)
                    self.line_checkboxes.append(chk)
                    self.lines_container.addWidget(chk)

            if other_lines:
                has_selected_other = any(l["name"] in selected for l in other_lines)
                other_box = QWidget()
                other_layout = QVBoxLayout(other_box)
                other_layout.setContentsMargins(12, 2, 0, 2)
                other_layout.setSpacing(5)
                other_box.setVisible(has_selected_other)

                btn_toggle_other = QPushButton(
                    f"{'▼' if has_selected_other else '▶'} その他の周辺・広域路線 ({len(other_lines)}件)"
                )
                btn_toggle_other.setStyleSheet("""
                    QPushButton {
                        background: rgba(30, 41, 59, 0.7);
                        color: #cbd5e1;
                        border: 1px solid rgba(148, 163, 184, 0.25);
                        border-radius: 5px;
                        padding: 4px 10px;
                        font-size: 11px;
                        text-align: left;
                    }
                    QPushButton:hover { background: rgba(56, 189, 248, 0.15); color: #ffffff; }
                """)

                def toggle_others():
                    vis = not other_box.isVisible()
                    other_box.setVisible(vis)
                    btn_toggle_other.setText(
                        f"{'▼' if vis else '▶'} その他の周辺・広域路線 ({len(other_lines)}件)"
                    )

                btn_toggle_other.clicked.connect(toggle_others)
                self.lines_container.addWidget(btn_toggle_other)

                for line in other_lines:
                    name = line["name"]
                    chk = QCheckBox(name)
                    chk.setProperty("line_name", name)
                    chk.setChecked(name in selected)
                    self.line_checkboxes.append(chk)
                    other_layout.addWidget(chk)

                self.lines_container.addWidget(other_box)

        self.lines_container.addStretch()

    def on_resolve_location(self):
        query = self.txt_location.text().strip()
        if not query:
            return
        loc_data = location_resolver.resolve_location(query)
        self.settings["location_query"] = query
        self.settings["location_data"] = loc_data
        self.settings["selected_transit_lines"] = [l["name"] for l in loc_data.get("available_lines", []) if l.get("default", True)]

        st_info = f" / 最寄り駅: {loc_data.get('nearest_station')}" if loc_data.get('nearest_station') else ""
        self.lbl_loc_resolved.setText(f"📍 現在の特定地域: {loc_data.get('display_name')} (アメダス: {loc_data.get('amedas_name')}{st_info})")
        self.populate_transit_lines(loc_data)
        QMessageBox.information(
            self,
            "地域特定完了",
            f"地域を特定しました！\n\n・所在地: {loc_data.get('display_name')}\n・アメダス観測所: {loc_data.get('amedas_name')}{st_info}\n・検出路線数: {len(loc_data.get('available_lines', []))} 路線"
        )

    # --- 3. ニュース＆RSSタブ ---
    def setup_news_tab(self):
        layout = QVBoxLayout(self.tab_news)
        layout.setSpacing(10)

        # 複数ニュースカード管理
        grp_cards = QGroupBox("📰 ニュースカード設定 (プルダウンでメディア選択・複数枚立ち上げ)")
        c_layout = QVBoxLayout(grp_cards)
        c_layout.setSpacing(8)

        desc_news = QLabel("💡 ニュースカードごとに表示するメディアをプルダウンで指定できます。\n「＋ ニュースカードを追加」で何枚でも同時にデスクトップへ並べられます。")
        desc_news.setStyleSheet("color: #94a3b8; font-size: 11px;")
        c_layout.addWidget(desc_news)

        # スクロールエリア (各ニュースカードの行を収納)
        self.news_scroll = QScrollArea()
        self.news_scroll.setWidgetResizable(True)
        self.news_scroll.setStyleSheet("""
            QScrollArea {
                background: #0f172a;
                border: 1px solid rgba(148, 163, 184, 0.25);
                border-radius: 6px;
            }
        """)
        self.news_container = QWidget()
        self.news_rows_layout = QVBoxLayout(self.news_container)
        self.news_rows_layout.setContentsMargins(6, 6, 6, 6)
        self.news_rows_layout.setSpacing(6)
        self.news_scroll.setWidget(self.news_container)
        self.news_scroll.setMinimumHeight(170)
        c_layout.addWidget(self.news_scroll)

        btn_c_box = QHBoxLayout()
        btn_add_card = QPushButton("➕ ニュースカードを追加")
        btn_add_card.setStyleSheet("background: #0284c7; color: #ffffff; font-weight: bold; padding: 6px 14px;")
        btn_add_card.clicked.connect(self.add_news_card)
        btn_c_box.addWidget(btn_add_card)
        btn_c_box.addStretch()
        c_layout.addLayout(btn_c_box)

        layout.addWidget(grp_cards)

        # カスタムRSS登録
        grp_rss = QGroupBox("🔗 カスタムRSS登録 (任意のニュースサイト・ブログ)")
        r_layout = QVBoxLayout(grp_rss)

        form = QFormLayout()
        self.txt_rss_name = QLineEdit()
        self.txt_rss_name.setPlaceholderText("例: 自作ブログ / GIZMODO")
        self.txt_rss_url = QLineEdit()
        self.txt_rss_url.setPlaceholderText("https://example.com/rss.xml")
        form.addRow("表示名:", self.txt_rss_name)
        form.addRow("RSS URL:", self.txt_rss_url)
        r_layout.addLayout(form)

        btn_add_rss = QPushButton("➕ カスタムRSSを追加")
        btn_add_rss.clicked.connect(self.add_custom_rss)
        r_layout.addWidget(btn_add_rss)

        self.list_custom_rss = QListWidget()
        self.list_custom_rss.setStyleSheet("""
            QListWidget {
                background: #0f172a;
                color: #f8fafc;
                font-size: 12px;
                border: 1px solid rgba(148, 163, 184, 0.25);
                border-radius: 6px;
                max-height: 80px;
            }
            QListWidget::item {
                color: #f8fafc;
                padding: 4px;
            }
            QListWidget::item:selected {
                background: #0284c7;
                color: #ffffff;
            }
        """)
        self.populate_custom_rss_list()
        r_layout.addWidget(self.list_custom_rss)

        btn_del_rss = QPushButton("🗑️ 選択したカスタムRSSを削除")
        btn_del_rss.setObjectName("btnCancel")
        btn_del_rss.clicked.connect(self.remove_custom_rss)
        r_layout.addWidget(btn_del_rss)

        layout.addWidget(grp_rss)

        # 初回カード行生成
        self.populate_news_card_list()

    def populate_news_card_list(self):
        # 既存の行を全削除
        while self.news_rows_layout.count():
            item = self.news_rows_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        news_cards = self.settings.get("news_cards", [])
        if not news_cards:
            news_cards = [{"id": "news_1", "source": "yahoo_top", "enabled": True}]
            self.settings["news_cards"] = news_cards

        all_sources = data_sources.get_all_news_sources(self.settings.get("custom_news_sources", []))

        for idx, nc in enumerate(news_cards):
            cid = nc.get("id", f"news_{idx+1}")
            curr_src = nc.get("source", "yahoo_top")
            is_enabled = nc.get("enabled", True)

            row_frame = QFrame()
            row_frame.setStyleSheet("""
                QFrame {
                    background: rgba(30, 41, 59, 0.85);
                    border: 1px solid rgba(148, 163, 184, 0.3);
                    border-radius: 6px;
                }
                QFrame:hover {
                    border: 1px solid rgba(56, 189, 248, 0.5);
                }
            """)
            r_box = QHBoxLayout(row_frame)
            r_box.setContentsMargins(8, 6, 8, 6)
            r_box.setSpacing(10)

            # 1. 表示チェックボックス
            chk_en = QCheckBox("表示")
            chk_en.setChecked(is_enabled)
            chk_en.setStyleSheet("color: #f8fafc; font-size: 12px; font-weight: bold;")
            def make_enable_handler(target_nc):
                return lambda state: target_nc.__setitem__("enabled", state == Qt.CheckState.Checked.value or state == True)
            chk_en.stateChanged.connect(make_enable_handler(nc))
            r_box.addWidget(chk_en)

            # 2. カードIDラベル
            lbl_card = QLabel(f"カード {idx+1}")
            lbl_card.setStyleSheet("color: #38bdf8; font-size: 12px; font-weight: bold; min-width: 55px;")
            r_box.addWidget(lbl_card)

            # 3. メディア選択プルダウン
            lbl_m = QLabel("メディア:")
            lbl_m.setStyleSheet("color: #cbd5e1; font-size: 11px;")
            r_box.addWidget(lbl_m)

            combo = QComboBox()
            combo.setStyleSheet("""
                QComboBox {
                    background: #0f172a;
                    color: #f8fafc;
                    border: 1px solid rgba(56, 189, 248, 0.4);
                    border-radius: 4px;
                    padding: 4px 8px;
                    font-size: 12px;
                    min-width: 190px;
                }
                QComboBox:focus {
                    border: 1px solid #38bdf8;
                }
                QComboBox::drop-down {
                    border: none;
                    width: 20px;
                }
                QComboBox QAbstractItemView {
                    background: #0f172a;
                    color: #f8fafc;
                    selection-background-color: #0284c7;
                    selection-color: #ffffff;
                    border: 1px solid rgba(148, 163, 184, 0.4);
                }
            """)

            for k, info in all_sources.items():
                combo.addItem(f"{info.get('category', '')} - {info.get('name', k)}", k)

            # 現在のソースを選択
            found_idx = combo.findData(curr_src)
            if found_idx >= 0:
                combo.setCurrentIndex(found_idx)

            def make_combo_handler(target_nc, c_box):
                return lambda i: target_nc.__setitem__("source", c_box.itemData(i))
            combo.currentIndexChanged.connect(make_combo_handler(nc, combo))
            r_box.addWidget(combo)

            r_box.addStretch()

            # 4. 削除ボタン (複数ある場合のみ)
            if len(news_cards) > 1:
                btn_del = QPushButton("🗑️")
                btn_del.setToolTip("このニュースカードを削除")
                btn_del.setFixedSize(26, 24)
                btn_del.setStyleSheet("""
                    QPushButton {
                        background: rgba(239, 68, 68, 0.2);
                        color: #fca5a5;
                        border: 1px solid rgba(239, 68, 68, 0.4);
                        border-radius: 4px;
                        font-size: 11px;
                    }
                    QPushButton:hover {
                        background: rgba(239, 68, 68, 0.6);
                        color: #ffffff;
                    }
                """)
                def make_del_handler(card_idx):
                    return lambda: self.remove_news_card_at(card_idx)
                btn_del.clicked.connect(make_del_handler(idx))
                r_box.addWidget(btn_del)

            self.news_rows_layout.addWidget(row_frame)

        self.news_rows_layout.addStretch()

    def add_news_card(self):
        news_cards = self.settings.setdefault("news_cards", [])
        next_id = f"news_{len(news_cards) + 1}"
        news_cards.append({"id": next_id, "source": "yahoo_top", "enabled": True})
        self.populate_news_card_list()

    def remove_news_card_at(self, index: int):
        news_cards = self.settings.get("news_cards", [])
        if len(news_cards) > 1 and 0 <= index < len(news_cards):
            del news_cards[index]
            self.populate_news_card_list()

    def populate_custom_rss_list(self):
        self.list_custom_rss.clear()
        sources = self.settings.get("custom_news_sources", [])
        for s in sources:
            self.list_custom_rss.addItem(f"{s.get('name')} : {s.get('url')}")

    def add_custom_rss(self):
        name = self.txt_rss_name.text().strip()
        url = self.txt_rss_url.text().strip()
        if not name or not url:
            QMessageBox.warning(self, "入力エラー", "表示名とURLの両方を入力してください。")
            return
        sources = self.settings.setdefault("custom_news_sources", [])
        cid = f"custom_{len(sources)+1}"
        sources.append({"id": cid, "name": name, "url": url})
        self.txt_rss_name.clear()
        self.txt_rss_url.clear()
        self.populate_custom_rss_list()
        self.populate_news_card_list()

    def remove_custom_rss(self):
        row = self.list_custom_rss.currentRow()
        if row < 0:
            QMessageBox.information(self, "削除", "削除するカスタムRSSを一覧から選択してください。")
            return
        sources = self.settings.get("custom_news_sources", [])
        if row < len(sources):
            target_name = sources[row].get("name", "選択されたRSS")
            res = QMessageBox.question(
                self,
                "カスタムRSSの削除確認",
                f"カスタムRSS「{target_name}」を削除してもよろしいですか？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if res != QMessageBox.StandardButton.Yes:
                return
            del sources[row]
            self.populate_custom_rss_list()
            self.populate_news_card_list()

    # --- 4. 全般・表示タブ ---
    def setup_general_tab(self):
        layout = QVBoxLayout(self.tab_general)
        layout.setSpacing(12)

        # 透明度
        grp_appearance = QGroupBox("🎨 ウィジェットの外観 (リアルタイムプレビュー)")
        app_layout = QVBoxLayout(grp_appearance)

        h_op = QHBoxLayout()
        h_op.addWidget(QLabel("カードの不透明度:"))
        self.slider_opacity = QSlider(Qt.Orientation.Horizontal)
        self.slider_opacity.setRange(30, 100)
        curr_op = int(self.settings.get("opacity", 0.94) * 100)
        self.slider_opacity.setValue(curr_op)
        self.lbl_opacity_val = QLabel(f"{curr_op}%")
        self.slider_opacity.valueChanged.connect(self.on_opacity_slider_changed)
        h_op.addWidget(self.slider_opacity)
        h_op.addWidget(self.lbl_opacity_val)
        app_layout.addLayout(h_op)

        layout.addWidget(grp_appearance)

        # アメダス表示オプション
        grp_amedas = QGroupBox("🌧️ アメダスカード表示項目")
        a_layout = QVBoxLayout(grp_amedas)
        self.chk_amedas_metrics = QCheckBox("実況数値パネルを表示 (気温・湿度・風速・降水量)")
        self.chk_amedas_metrics.setChecked(self.settings.get("amedas_show_metrics", True))
        self.chk_amedas_radar = QCheckBox("雨雲レーダーマップを表示 (国土地理院地図＋ナウキャスト合成)")
        self.chk_amedas_radar.setChecked(self.settings.get("amedas_show_radar", True))
        a_layout.addWidget(self.chk_amedas_metrics)
        a_layout.addWidget(self.chk_amedas_radar)
        layout.addWidget(grp_amedas)

        # 動作設定
        grp_behavior = QGroupBox("⚡ 動作＆通知")
        b_layout = QVBoxLayout(grp_behavior)

        h_up = QHBoxLayout()
        h_up.addWidget(QLabel("自動更新間隔 (分):"))
        self.spin_interval = QSpinBox()
        self.spin_interval.setRange(1, 120)
        self.spin_interval.setValue(self.settings.get("update_interval_minutes", 10))
        h_up.addWidget(self.spin_interval)
        h_up.addStretch()
        b_layout.addLayout(h_up)

        self.chk_notify = QCheckBox("異変時のスマート通知 (警報発表や鉄道遅延時にトースト通知)")
        self.chk_notify.setChecked(self.settings.get("smart_notify", True))
        b_layout.addWidget(self.chk_notify)

        self.chk_startup = QCheckBox("Windows起動時に自動起動")
        self.chk_startup.setChecked(self.settings.get("auto_startup", False))
        b_layout.addWidget(self.chk_startup)

        layout.addWidget(grp_behavior)
        layout.addStretch()

    def on_opacity_slider_changed(self, val: int):
        self.lbl_opacity_val.setText(f"{val}%")
        op = val / 100.0
        self.settings["opacity"] = op
        self.opacity_preview.emit(op)

    def reject(self):
        # キャンセル時は元の不透明度に戻す
        self.opacity_preview.emit(self.original_opacity)
        super().reject()

    def save_and_apply(self):
        # 0. 地域入力欄が未適用の場合は自動特定を実行
        curr_txt = self.txt_location.text().strip()
        if curr_txt and curr_txt != self.settings.get("location_query"):
            self.on_resolve_location()

        # 1. ランチャー (enabled_cards)
        enabled = []
        if self.chk_disaster.isChecked():
            enabled.append("disaster")
        if self.chk_amedas.isChecked():
            enabled.append("amedas")
        if self.chk_transit.isChecked():
            enabled.append("transit")
        if self.chk_pc_monitor.isChecked():
            enabled.append("pc_monitor")
        if self.chk_news.isChecked():
            enabled.append("news")
            # ニュース全体のチェックが入っている場合、news_cardsのenabledが全てFalseなら第1カードを有効化
            news_cards = self.settings.get("news_cards", [])
            if news_cards and not any(nc.get("enabled") for nc in news_cards):
                news_cards[0]["enabled"] = True
        if self.chk_clock_calendar.isChecked():
            enabled.append("clock_calendar")
        self.settings["enabled_cards"] = enabled

        # 2. 監視路線
        selected_lines = [
            (chk.property("line_name") or chk.text())
            for chk in self.line_checkboxes if chk.isChecked()
        ]
        if not selected_lines:
            # チェックが1つもない場合はデフォルト路線をセット
            available = self.settings.get("location_data", {}).get("available_lines", [])
            selected_lines = [l["name"] for l in available if l.get("default", True)]
        self.settings["selected_transit_lines"] = selected_lines

        # 3. アメダス設定
        self.settings["amedas_show_metrics"] = self.chk_amedas_metrics.isChecked()
        self.settings["amedas_show_radar"] = self.chk_amedas_radar.isChecked()

        # 3.5 時計＆カレンダー設定
        mode_map = {0: "digital", 1: "analog", 2: "timer", 3: "stopwatch"}
        sync_map = {0: "chronos", 1: "ical", 2: "manual", 3: "none"}
        old_cal = self.settings.get("calendar_settings", {})
        self.settings["calendar_settings"] = {
            "clock_mode": mode_map.get(self.combo_clock_mode.currentIndex(), "digital"),
            "clock_style": self.combo_clock_style.currentData() or "neon",
            "show_seconds": self.chk_clock_seconds.isChecked(),
            "show_schedule": self.chk_show_schedule.isChecked(),
            "sync_mode": sync_map.get(self.combo_sync_mode.currentIndex(), "chronos"),
            "ical_url": self.txt_ical_url.text().strip(),
            "chronos_uid": self.txt_chronos_uid.text().strip(),
            "chronos_local_path": self.txt_chronos_path.text().strip(),
            "manual_title": self.txt_manual_title.text().strip(),
            "manual_time": self.txt_manual_time.text().strip(),
            "clock_scale": old_cal.get("clock_scale", 1.0),
            "sched_scale": old_cal.get("sched_scale", 1.0),
            "sched_color": old_cal.get("sched_color", "cyan"),
            "show_stickies": False
        }

        # 4. 全般設定
        self.settings["update_interval_minutes"] = self.spin_interval.value()
        self.settings["smart_notify"] = self.chk_notify.isChecked()
        self.settings["auto_startup"] = self.chk_startup.isChecked()
        self.settings["show_launcher_on_startup"] = self.chk_startup_launcher.isChecked()

        # シグナル送信
        self.settings_changed.emit(self.settings)
        self.accept()


    # --- 5. 自社クロスプロモーション広告＆サポート窓口 (LoginManager仕様) ---
    def setup_promo_banner(self, parent_layout):
        ad_frame = QFrame()
        ad_frame.setObjectName("yukiyanArtBanner")
        ad_frame.setToolTip("マウスを乗せている間は自動切り替えを一時停止します")
        self.ad_frame = ad_frame
        ad_frame.installEventFilter(self)
        ad_frame.setStyleSheet("""
            QFrame#yukiyanArtBanner {
                background-color: rgba(17, 24, 39, 0.95);
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 8px;
                padding: 3px 8px;
            }
        """)
        ad_layout = QHBoxLayout(ad_frame)
        ad_layout.setContentsMargins(6, 4, 6, 4)
        ad_layout.setSpacing(8)

        # 1. 自社ブランドロゴ
        logo_path = self.get_promo_icon_path("yukiyanart_logo.jpg")
        if logo_path and os.path.exists(logo_path):
            logo_pixmap = QPixmap(logo_path)
            if not logo_pixmap.isNull():
                scaled_logo = logo_pixmap.scaled(22, 22, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                logo_label = QLabel()
                logo_label.setPixmap(scaled_logo)
                logo_label.setFixedSize(22, 22)
                ad_layout.addWidget(logo_label)

        brand_label = QLabel("<b>yukiyanArt</b>")
        brand_label.setStyleSheet("color: #F9FAFB; font-size: 11px; font-weight: bold; font-family: 'Segoe UI', sans-serif;")
        ad_layout.addWidget(brand_label)

        div1 = QLabel("｜")
        div1.setStyleSheet("color: #4B5563; font-size: 11px;")
        ad_layout.addWidget(div1)

        # 2. LoginManager仕様 自社アプリ紹介プロモカード
        self.PROMO_APPS = [
            {
                "id": "login_manager",
                "name": "LoginManager",
                "sub": "ログイン＆パスワード管理",
                "cat": "セキュリティ",
                "desc": "Windows Hello 生体認証＆高セキュリティのパスワード管理ツール",
                "icon": "pass_manager.png",
                "url": "https://yukiyanart-feedback-hub.web.app/?app_id=login_manager"
            },
            {
                "id": "chronos",
                "name": "Chronos",
                "sub": "カレンダー＆付箋メモ",
                "cat": "生産性",
                "desc": "カレンダーと付箋メモを統合した yukiyanArt の旗艦生産性アプリ",
                "icon": "chronos.png",
                "url": "https://chronos-app-d149d.web.app"
            },
            {
                "id": "desk_chat",
                "name": "Desk Chat",
                "sub": "デスクチャット",
                "cat": "コミュニケーション",
                "desc": "デスク上で快適に使えるクイックコミュニケーションツール",
                "icon": "desk_chat.png",
                "url": "https://micro-office-chat-app.web.app"
            },
            {
                "id": "strategy_note",
                "name": "STRATEGYNOTE",
                "sub": "戦略思考・アイディアメモ",
                "cat": "思考整理",
                "desc": "戦略的な思考整理と3D見開きWebデジタルノート",
                "icon": "strategy_note.jpg",
                "url": "https://strategy-notebook-app.web.app"
            },
            {
                "id": "aura_gallery",
                "name": "AURAGALLERY",
                "sub": "デジタルアート美術室",
                "cat": "アート鑑賞",
                "desc": "デジタルアート作品をバーチャル展示・鑑賞できるオンライン美術室",
                "icon": "aura_gallery.jpg",
                "url": "https://aura-gallery-app.web.app"
            },
            {
                "id": "sliding_sudoku",
                "name": "スライド数独",
                "sub": "スライドナンプレ",
                "cat": "脳トレパズル",
                "desc": "タイルをスライドさせて解く新感覚の数独パズルゲーム",
                "icon": "yukiyanart_chic_badge.jpg",
                "url": "https://numpre-shift.web.app"
            }
        ]
        self.current_promo_idx = 0

        # プロモ アイコン
        self.promo_icon_label = QLabel()
        self.promo_icon_label.setFixedSize(24, 24)
        self.promo_icon_label.setStyleSheet("border-radius: 4px; background: rgba(255,255,255,0.05);")
        ad_layout.addWidget(self.promo_icon_label)

        # プロモ テキストレイアウト
        promo_text_layout = QVBoxLayout()
        promo_text_layout.setContentsMargins(0, 0, 0, 0)
        promo_text_layout.setSpacing(1)

        self.promo_title_label = QLabel()
        self.promo_title_label.setStyleSheet("font-family: 'Segoe UI', sans-serif;")
        self.promo_desc_label = QLabel()
        self.promo_desc_label.setStyleSheet("color: #9CA3AF; font-size: 10px; font-family: 'Segoe UI', sans-serif;")

        promo_text_layout.addWidget(self.promo_title_label)
        promo_text_layout.addWidget(self.promo_desc_label)
        ad_layout.addLayout(promo_text_layout, 1)

        # 前後ナビボタン
        btn_nav_style = """
            QPushButton {
                background-color: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.18);
                color: #E5E7EB;
                font-weight: bold;
                font-size: 11px;
                border-radius: 3px;
                min-width: 20px;
                max-width: 20px;
                min-height: 20px;
                max-height: 20px;
                padding: 0px;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 0.22);
                color: #FFFFFF;
            }
        """
        self.btn_promo_prev = QPushButton("‹")
        self.btn_promo_prev.setStyleSheet(btn_nav_style)
        self.btn_promo_prev.setToolTip("前の自社アプリ")
        self.btn_promo_prev.clicked.connect(lambda: self.rotate_promo(-1))
        ad_layout.addWidget(self.btn_promo_prev)

        self.btn_promo_next = QPushButton("›")
        self.btn_promo_next.setStyleSheet(btn_nav_style)
        self.btn_promo_next.setToolTip("次の自社アプリ")
        self.btn_promo_next.clicked.connect(lambda: self.rotate_promo(1))
        ad_layout.addWidget(self.btn_promo_next)

        # 詳細を見るボタン
        self.btn_promo_cta = QPushButton("詳細を見る ↗")
        self.btn_promo_cta.setStyleSheet("""
            QPushButton {
                background-color: rgba(59, 130, 246, 0.25);
                border: 1px solid rgba(96, 165, 250, 0.5);
                color: #93C5FD;
                font-weight: bold;
                font-size: 10px;
                padding: 3px 8px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: rgba(59, 130, 246, 0.45);
                color: #FFFFFF;
            }
        """)
        self.btn_promo_cta.clicked.connect(self.open_current_promo_url)
        ad_layout.addWidget(self.btn_promo_cta)

        # 区切り
        div2 = QLabel("｜")
        div2.setStyleSheet("color: #4B5563; font-size: 11px;")
        ad_layout.addWidget(div2)

        # 3. 問合せボタン
        btn_feedback = QPushButton("💬 サポート・問合せ")
        btn_feedback.setStyleSheet("""
            QPushButton {
                background-color: rgba(16, 185, 129, 0.18);
                border: 1px solid rgba(52, 211, 153, 0.45);
                border-radius: 4px;
                color: #6EE7B7;
                font-weight: bold;
                font-size: 10.5px;
                padding: 3px 9px;
            }
            QPushButton:hover {
                background-color: rgba(16, 185, 129, 0.35);
                color: #FFFFFF;
            }
        """)
        btn_feedback.setToolTip("yukiyanArt サポート・ご意見要望窓口を開く")
        btn_feedback.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://yukiyanart-feedback-hub.web.app/?app_id=widget_de_news")))
        ad_layout.addWidget(btn_feedback)

        parent_layout.addWidget(ad_frame)

        # 初期表示 ＆ 12秒ごとの自動ローテーションタイマー開始（ホバー中は一時停止）
        self.update_promo_card()
        self.promo_timer = QTimer(self)
        self.promo_timer.timeout.connect(lambda: self.rotate_promo(1))
        self.promo_timer.start(12000)

    def eventFilter(self, obj, event):
        if obj is getattr(self, "ad_frame", None) and hasattr(self, "promo_timer"):
            if event.type() == QEvent.Type.Enter:
                self.promo_timer.stop()
            elif event.type() == QEvent.Type.Leave:
                self.promo_timer.start(12000)
        return super().eventFilter(obj, event)

    def get_promo_icon_path(self, icon_name: str) -> str:
        meipass = getattr(sys, '_MEIPASS', None)
        base_dirs = []
        if meipass:
            base_dirs.extend([
                os.path.join(meipass, "assets", "icons"),
                os.path.join(meipass, "assets"),
                meipass
            ])
        parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        base_dirs.extend([
            os.path.join(os.path.dirname(__file__), "assets", "icons"),
            os.path.join(os.path.dirname(__file__), "assets"),
            os.path.dirname(__file__),
            os.path.join(parent_dir, "password-manager-app", "assets", "icons"),
            os.path.join(parent_dir, "sliding-sudoku", "assets", "icons")
        ])
        for d in base_dirs:
            p = os.path.join(d, icon_name)
            if os.path.exists(p):
                return p
        return ""

    def update_promo_card(self):
        if not hasattr(self, "PROMO_APPS") or not self.PROMO_APPS:
            return
        app = self.PROMO_APPS[self.current_promo_idx]
        icon_path = self.get_promo_icon_path(app.get("icon", ""))
        if icon_path and os.path.exists(icon_path):
            pix = QPixmap(icon_path)
            if not pix.isNull():
                scaled = pix.scaled(24, 24, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                self.promo_icon_label.setPixmap(scaled)
            else:
                self.promo_icon_label.clear()
        else:
            self.promo_icon_label.clear()

        cat_colors = {
            "生産性": "rgba(99, 102, 241, 0.35); color: #C7D2FE",
            "コミュニケーション": "rgba(14, 165, 233, 0.35); color: #7DD3FC",
            "セキュリティ": "rgba(245, 158, 11, 0.35); color: #FDE68A",
            "思考整理": "rgba(168, 85, 247, 0.35); color: #E9D5FF",
            "アート鑑賞": "rgba(234, 179, 8, 0.35); color: #FEF08A",
            "脳トレパズル": "rgba(16, 185, 129, 0.35); color: #6EE7B7"
        }
        badge_style = cat_colors.get(app.get("cat"), "rgba(255, 255, 255, 0.15); color: #E5E7EB")

        self.promo_title_label.setText(
            f'<b style="color:#F9FAFB; font-size:11px;">{app["name"]}</b> '
            f'<span style="color:#9CA3AF; font-size:9.5px;">({app["sub"]})</span> '
            f'<span style="background-color:{badge_style}; font-size:9px; font-weight:bold; border-radius:3px; padding:1px 5px;">{app["cat"]}</span>'
        )
        self.promo_desc_label.setText(app.get("desc", ""))
        self.btn_promo_cta.setToolTip(f'{app["name"]} をブラウザで開く')

    def rotate_promo(self, step=1):
        if not hasattr(self, "PROMO_APPS") or not self.PROMO_APPS:
            return
        self.current_promo_idx = (self.current_promo_idx + step) % len(self.PROMO_APPS)
        self.update_promo_card()

    def open_current_promo_url(self):
        if not hasattr(self, "PROMO_APPS") or not self.PROMO_APPS:
            return
        app = self.PROMO_APPS[self.current_promo_idx]
        url = app.get("url")
        if url:
            QDesktopServices.openUrl(QUrl(url))
