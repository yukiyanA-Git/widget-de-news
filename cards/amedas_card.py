"""
アメダス実況＆雨雲レーダーカード (cards/amedas_card.py)
- 最寄りアメダス観測所の実況データ (気温、湿度、降水量、風速)
- 国土地理院地図 + 気象庁降水ナウキャスト合成雨雲レーダー
- 実況数値 / 雨雲レーダーの表示切替
- 非同期データ取得 (QThread) によるUI応答性の維持
"""

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QPixmap, QImage
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QSizePolicy, QPushButton
)

from widget_window import WidgetWindow
import data_sources


class AmedasFetchWorker(QThread):
    finished = Signal(dict, bytes)

    def __init__(self, station_code: str, station_name: str, lat: float, lon: float, location_name: str, radar_w: int, radar_h: int, zoom: int = 12):
        super().__init__()
        self.station_code = station_code
        self.station_name = station_name
        self.lat = lat
        self.lon = lon
        self.location_name = location_name
        self.radar_w = max(200, radar_w)
        self.radar_h = max(140, radar_h)
        self.zoom = zoom

    def run(self):
        # 1. アメダス実況取得
        info = data_sources.get_amedas_info(self.station_code, self.station_name)
        # 2. 雨雲レーダー画像合成
        radar_bytes = data_sources.get_radar_image_bytes(
            self.lat, self.lon, self.location_name, zoom=self.zoom, width=self.radar_w, height=self.radar_h
        )
        self.finished.emit(info, radar_bytes if radar_bytes else b"")


class AmedasCard(WidgetWindow):
    def __init__(self, card_id: str = "amedas_1"):
        super().__init__(card_id=card_id, title="雨雲レーダー＆アメダス", icon_text="🌧️")

        self.station_code = "44071"
        self.station_name = "練馬"
        self.lat = 35.708893
        self.lon = 139.662872
        self.location_name = "中野区"

        self.show_metrics = True
        self.show_radar = True
        self.worker = None

        self.init_card_ui()
        self.request_refresh()

    def init_card_ui(self):
        self.layout = QVBoxLayout(self.content_widget)
        self.layout.setContentsMargins(0, 4, 0, 0)
        self.layout.setSpacing(6)

        # --- 1. アメダス実況メトリクスパネル ---
        self.metrics_frame = QFrame()
        self.metrics_frame.setStyleSheet("""
            QFrame {
                background: rgba(30, 41, 59, 0.6);
                border: 1px solid rgba(148, 163, 184, 0.2);
                border-radius: 8px;
            }
        """)
        m_layout = QHBoxLayout(self.metrics_frame)
        m_layout.setContentsMargins(8, 6, 8, 6)
        m_layout.setSpacing(6)

        # 気温
        self.lbl_temp = QLabel("-- ℃")
        self.lbl_temp.setStyleSheet("font-size: 20px; font-weight: bold; color: #f8fafc;")
        self.lbl_temp.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # 観測所 & 降水量・湿度・風速
        info_col = QVBoxLayout()
        info_col.setSpacing(2)

        self.lbl_station = QLabel("観測所: --")
        self.lbl_station.setStyleSheet("font-size: 10px; color: #94a3b8;")

        self.lbl_sub_metrics = QLabel("雨量: 0.0mm | 湿度: --% | 風速: --m/s")
        self.lbl_sub_metrics.setStyleSheet("font-size: 11px; color: #cbd5e1;")

        info_col.addWidget(self.lbl_station)
        info_col.addWidget(self.lbl_sub_metrics)

        m_layout.addWidget(self.lbl_temp)
        m_layout.addLayout(info_col)

        self.layout.addWidget(self.metrics_frame)

        # --- 2. 雨雲レーダー操作バー (ズーム切替: 市区 / 周辺 / 詳細) ---
        self.radar_bar = QWidget()
        rb_layout = QHBoxLayout(self.radar_bar)
        rb_layout.setContentsMargins(2, 0, 2, 0)
        rb_layout.setSpacing(4)

        lbl_r_title = QLabel("🌧️ 雨雲レーダー")
        lbl_r_title.setStyleSheet("font-size: 11px; font-weight: bold; color: #94a3b8;")
        rb_layout.addWidget(lbl_r_title)
        rb_layout.addStretch()

        self.zoom_buttons = {}
        self.current_zoom = 12
        for z_val, z_label in [(11, "市区"), (12, "周辺"), (13, "詳細")]:
            btn_z = QPushButton(z_label)
            btn_z.setFixedHeight(20)
            btn_z.setFixedWidth(40)
            btn_z.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_z.clicked.connect(lambda checked, z=z_val: self.set_zoom(z))
            self.zoom_buttons[z_val] = btn_z
            rb_layout.addWidget(btn_z)

        self.update_zoom_button_styles()
        self.layout.addWidget(self.radar_bar)

        # --- 3. 雨雲レーダー画像表示ラベル ---
        self.lbl_radar = QLabel("雨雲レーダー取得中...")
        self.lbl_radar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_radar.setStyleSheet("""
            QLabel {
                background: rgba(15, 23, 42, 0.7);
                border: 1px solid rgba(56, 189, 248, 0.3);
                border-radius: 8px;
                color: #94a3b8;
                font-size: 11px;
            }
        """)
        self.lbl_radar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.lbl_radar.setMinimumHeight(130)
        self.lbl_radar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lbl_radar.setToolTip("クリックで気象庁の雨雲レーダー（高解像度降水ナウキャスト）を開く")
        def on_radar_click(event):
            if event.button() == Qt.MouseButton.LeftButton:
                import webbrowser
                webbrowser.open("https://www.jma.go.jp/bosai/nowc/")
        self.lbl_radar.mousePressEvent = on_radar_click

        self.layout.addWidget(self.lbl_radar)

    def set_zoom(self, zoom: int):
        if self.current_zoom != zoom:
            self.current_zoom = zoom
            self.update_zoom_button_styles()
            self.request_refresh()

    def update_zoom_button_styles(self):
        for z_val, btn in self.zoom_buttons.items():
            if z_val == self.current_zoom:
                btn.setStyleSheet("""
                    QPushButton {
                        background: #0284c7;
                        color: #ffffff;
                        font-weight: bold;
                        border: 1px solid #38bdf8;
                        border-radius: 4px;
                        font-size: 10px;
                        padding: 1px 4px;
                    }
                """)
            else:
                btn.setStyleSheet("""
                    QPushButton {
                        background: rgba(30, 41, 59, 0.8);
                        color: #94a3b8;
                        border: 1px solid rgba(148, 163, 184, 0.25);
                        border-radius: 4px;
                        font-size: 10px;
                        padding: 1px 4px;
                    }
                    QPushButton:hover {
                        background: rgba(51, 65, 85, 0.9);
                        color: #f1f5f9;
                    }
                """)

    def set_location(self, amedas_code: str, amedas_name: str, lat: float, lon: float, location_name: str = ""):
        self.station_code = amedas_code
        self.station_name = amedas_name
        self.lat = lat
        self.lon = lon
        if location_name:
            self.location_name = location_name
            self.set_card_title(f"雨雲レーダー ({location_name})")
        self.request_refresh()

    def apply_display_options(self, show_metrics: bool, show_radar: bool):
        self.show_metrics = show_metrics
        self.show_radar = show_radar

        if self.metrics_frame:
            self.metrics_frame.setVisible(show_metrics)
        if self.radar_bar:
            self.radar_bar.setVisible(show_radar)
        if self.lbl_radar:
            self.lbl_radar.setVisible(show_radar)

    def request_refresh(self):
        if self.worker and self.worker.isRunning():
            return

        w = max(240, self.lbl_radar.width() if self.lbl_radar.width() > 100 else 310)
        h = max(140, self.lbl_radar.height() if self.lbl_radar.height() > 100 else 180)

        self.worker = AmedasFetchWorker(
            self.station_code, self.station_name, self.lat, self.lon, self.location_name, w, h, zoom=self.current_zoom
        )
        self.worker.finished.connect(self.on_data_loaded)
        self.worker.start()

    def on_data_loaded(self, info: dict, radar_bytes: bytes):
        # 1. アメダス数値反映
        temp = info.get("temp", "--")
        precip = info.get("precipitation1h", "0.0")
        hum = info.get("humidity", "--")
        wind = info.get("wind_speed", "--")
        st_name = info.get("station_name", self.station_name)
        obs_time = info.get("obs_time", "")

        self.lbl_temp.setText(f"{temp} ℃")
        time_text = f" ({obs_time}観測)" if obs_time else ""
        self.lbl_station.setText(f"📍 {st_name}観測所{time_text}")
        self.lbl_sub_metrics.setText(f"雨量: {precip}mm/h | 湿度: {hum}% | 風速: {wind}m/s")

        # 2. レーダー画像反映
        if radar_bytes:
            qimg = QImage.fromData(radar_bytes)
            if not qimg.isNull():
                pix = QPixmap.fromImage(qimg)
                # ラベルサイズに合わせてスケーリング
                self.lbl_radar.setPixmap(pix.scaled(
                    self.lbl_radar.size(),
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation
                ))
            else:
                self.lbl_radar.setText("レーダー画像の読み込みに失敗しました")
        else:
            self.lbl_radar.setText("雨雲レーダー取得待機中")

        self.set_updated_time(obs_time if obs_time else "")

    def on_font_size_changed(self, size: int):
        sub_size = max(9, size - 2)
        self.lbl_temp.setStyleSheet(f"font-size: {size + 10}px; font-weight: bold; color: #38bdf8;")
        self.lbl_station.setStyleSheet(f"font-size: {sub_size}px; color: #94a3b8;")
        self.lbl_sub_metrics.setStyleSheet(f"font-size: {sub_size}px; color: #cbd5e1;")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # リサイズ時に既存のピックスマップがあれば再スケーリング
        pix = self.lbl_radar.pixmap()
        if pix and not pix.isNull():
            self.lbl_radar.setPixmap(pix.scaled(
                self.lbl_radar.size(),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation
            ))
