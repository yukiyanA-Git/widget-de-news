"""
防災・天気・地震速報カード (cards/disaster_card.py)
- 今日の天気予報・気温・降水確率
- 気象庁の発表警報・注意報リアルタイム表示
- 最新地震速報 (震源地、最大震度、マグニチュード)
- 警報発表検知シグナル (data_loaded)
"""

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QScrollArea
)

from widget_window import WidgetWindow
import data_sources


class DisasterFetchWorker(QThread):
    finished = Signal(dict)

    def __init__(self, office_code: str, area_name: str):
        super().__init__()
        self.office_code = office_code
        self.area_name = area_name

    def run(self):
        info = data_sources.get_disaster_info(self.office_code, self.area_name)
        self.finished.emit(info)


class DisasterCard(WidgetWindow):
    data_loaded = Signal(dict)

    def __init__(self, card_id: str = "disaster_1"):
        super().__init__(card_id=card_id, title="防災・天気速報", icon_text="⚠️")

        self.office_code = "130000"
        self.area_name = "中野区"
        self.worker = None

        self.init_card_ui()
        self.request_refresh()

    def init_card_ui(self):
        self.layout = QVBoxLayout(self.content_widget)
        self.layout.setContentsMargins(0, 4, 0, 0)
        self.layout.setSpacing(6)

        # 1. 今日の天気・気温・降水確率
        self.weather_frame = QFrame()
        self.weather_frame.setStyleSheet("""
            QFrame {
                background: rgba(30, 41, 59, 0.6);
                border: 1px solid rgba(148, 163, 184, 0.2);
                border-radius: 8px;
            }
        """)
        w_layout = QHBoxLayout(self.weather_frame)
        w_layout.setContentsMargins(8, 6, 8, 6)

        self.lbl_weather = QLabel("天気: 取得中...")
        self.lbl_weather.setStyleSheet("font-size: 12px; font-weight: bold; color: #f8fafc;")

        self.lbl_temps = QLabel("最高: -- / 最低: --")
        self.lbl_temps.setStyleSheet("font-size: 11px; color: #cbd5e1;")
        self.lbl_temps.setAlignment(Qt.AlignmentFlag.AlignRight)

        w_layout.addWidget(self.lbl_weather)
        w_layout.addWidget(self.lbl_temps)
        self.layout.addWidget(self.weather_frame)

        # 2. 警報・注意報エリア
        self.warn_frame = QFrame()
        self.warn_frame.setStyleSheet("""
            QFrame {
                background: rgba(15, 23, 42, 0.6);
                border: 1px solid rgba(148, 163, 184, 0.2);
                border-radius: 8px;
            }
        """)
        warn_layout = QVBoxLayout(self.warn_frame)
        warn_layout.setContentsMargins(8, 6, 8, 6)
        warn_layout.setSpacing(4)

        self.lbl_warn_title = QLabel("📢 気象警報・注意報")
        self.lbl_warn_title.setStyleSheet("font-size: 11px; font-weight: bold; color: #94a3b8;")
        self.lbl_warn_content = QLabel("発令中の警報・注意報はありません (平常)")
        self.lbl_warn_content.setStyleSheet("font-size: 11px; color: #10b981;")
        self.lbl_warn_content.setWordWrap(True)

        warn_layout.addWidget(self.lbl_warn_title)
        warn_layout.addWidget(self.lbl_warn_content)
        self.layout.addWidget(self.warn_frame)

        # 3. 最新地震速報エリア
        self.quake_frame = QFrame()
        self.quake_frame.setStyleSheet("""
            QFrame {
                background: rgba(30, 41, 59, 0.6);
                border: 1px solid rgba(148, 163, 184, 0.2);
                border-radius: 8px;
            }
        """)
        q_layout = QVBoxLayout(self.quake_frame)
        q_layout.setContentsMargins(8, 6, 8, 6)
        q_layout.setSpacing(2)

        self.lbl_quake_title = QLabel("🌏 最新地震情報")
        self.lbl_quake_title.setStyleSheet("font-size: 11px; font-weight: bold; color: #94a3b8;")
        self.lbl_quake_detail = QLabel("震源: 取得中... | 最大震度: -")
        self.lbl_quake_detail.setStyleSheet("font-size: 11px; color: #f8fafc;")

        q_layout.addWidget(self.lbl_quake_title)
        q_layout.addWidget(self.lbl_quake_detail)
        self.layout.addWidget(self.quake_frame)

    def set_location(self, office_code: str, area_name: str):
        self.office_code = office_code
        self.area_name = area_name
        self.set_card_title(f"防災・天気 ({area_name})")
        self.request_refresh()

    def request_refresh(self):
        if self.worker and self.worker.isRunning():
            return
        self.worker = DisasterFetchWorker(self.office_code, self.area_name)
        self.worker.finished.connect(self.on_data_loaded)
        self.worker.start()

    def on_data_loaded(self, data: dict):
        # 1. 天気
        weather = data.get("weather", "情報なし")
        pop = data.get("pop", "")
        pop_str = f" (降水{pop})" if pop else ""
        self.lbl_weather.setText(f"☀️ {weather}{pop_str}")

        t_high = data.get("temp_high", "--")
        t_low = data.get("temp_low", "--")
        self.lbl_temps.setText(f"高 {t_high} / 低 {t_low}")

        # 2. 警報・注意報
        warnings = data.get("warnings", [])
        advisories = data.get("advisories", [])

        if warnings:
            warn_str = "【警報】 " + "・".join(warnings)
            if advisories:
                warn_str += "\n【注意報】 " + "・".join(advisories)
            self.lbl_warn_content.setText(warn_str)
            self.lbl_warn_content.setStyleSheet("font-size: 11px; font-weight: bold; color: #ef4444;")
        elif advisories:
            self.lbl_warn_content.setText("【注意報】 " + "・".join(advisories))
            self.lbl_warn_content.setStyleSheet("font-size: 11px; color: #f59e0b;")
        else:
            self.lbl_warn_content.setText("発令中の警報・注意報はありません (平常)")
            self.lbl_warn_content.setStyleSheet("font-size: 11px; color: #10b981;")

        # 3. 地震情報
        quake = data.get("quake")
        if quake:
            q_time = quake.get("time", "")
            q_epi = quake.get("epicenter", "不明")
            q_max = quake.get("max_intensity", "-")
            q_mag = quake.get("magnitude", "-")
            self.lbl_quake_detail.setText(f"{q_time}頃 {q_epi} (M{q_mag}) 最大震度: {q_max}")
        else:
            self.lbl_quake_detail.setText("最近の地震情報はありません")

        # 通知検知用にシグナル送出
        self.set_updated_time(data.get("updated_at", ""))
        self.data_loaded.emit(data)

    def on_font_size_changed(self, size: int):
        self.lbl_weather.setStyleSheet(f"font-size: {size + 1}px; font-weight: bold; color: #f8fafc;")
        self.lbl_temps.setStyleSheet(f"font-size: {size}px; font-weight: bold; color: #f59e0b;")
        self.lbl_quake_detail.setStyleSheet(f"font-size: {size}px; color: #cbd5e1;")
