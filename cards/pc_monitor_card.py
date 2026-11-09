"""
PCシステムモニターカード (cards/pc_monitor_card.py)
- CPU使用率 (高負荷時カラー変化: 緑 -> 黄 -> 赤)
- メモリ (RAM) 使用率＆空き容量警告
- C: ドライブ空き容量＆残量バー
- リアルタイムネットワーク通信速度 (↓下り, ↑上り)
- 最大負荷アプリ自動特定 (現在最もCPUを消費しているアプリ)
"""

import time
import psutil
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QProgressBar, QFrame
)

from widget_window import WidgetWindow


class PcMonitorCard(WidgetWindow):
    def __init__(self, card_id: str = "pc_monitor_1"):
        super().__init__(card_id=card_id, title="PCシステムモニター", icon_text="💻")

        self.last_net_time = time.time()
        net = psutil.net_io_counters()
        self.last_bytes_recv = net.bytes_recv
        self.last_bytes_sent = net.bytes_sent

        self.init_card_ui()

        # 2.5秒ごとに定期更新 (負荷低減)
        self.monitor_timer = QTimer(self)
        self.monitor_timer.timeout.connect(self.update_metrics)
        self.monitor_timer.start(2500)

        # 初回更新
        self.update_metrics()

    def init_card_ui(self):
        self.layout = QVBoxLayout(self.content_widget)
        self.layout.setContentsMargins(0, 4, 0, 0)
        self.layout.setSpacing(5)

        # 共通バー用スタイルヘルパー
        def make_row(label_text: str):
            f = QFrame()
            f.setStyleSheet("""
                QFrame {
                    background: rgba(30, 41, 59, 0.5);
                    border: 1px solid rgba(148, 163, 184, 0.12);
                    border-radius: 6px;
                }
            """)
            fl = QVBoxLayout(f)
            fl.setContentsMargins(8, 4, 8, 4)
            fl.setSpacing(2)

            header = QHBoxLayout()
            lbl = QLabel(label_text)
            lbl.setStyleSheet("font-size: 11px; font-weight: bold; color: #cbd5e1;")
            val = QLabel("--%")
            val.setStyleSheet("font-size: 11px; font-weight: bold; color: #f8fafc;")
            val.setAlignment(Qt.AlignmentFlag.AlignRight)
            header.addWidget(lbl)
            header.addWidget(val)

            bar = QProgressBar()
            bar.setFixedHeight(6)
            bar.setTextVisible(False)
            bar.setRange(0, 100)
            bar.setStyleSheet("""
                QProgressBar {
                    background: rgba(15, 23, 42, 0.8);
                    border-radius: 3px;
                }
                QProgressBar::chunk {
                    background: #10b981;
                    border-radius: 3px;
                }
            """)

            fl.addLayout(header)
            fl.addWidget(bar)
            return f, val, bar

        # 1. CPU使用率
        self.cpu_frame, self.lbl_cpu_val, self.bar_cpu = make_row("CPU")
        self.layout.addWidget(self.cpu_frame)

        # 2. メモリ (RAM) 使用率
        self.ram_frame, self.lbl_ram_val, self.bar_ram = make_row("RAM")
        self.layout.addWidget(self.ram_frame)

        # 3. C: ドライブ空き容量
        self.disk_frame, self.lbl_disk_val, self.bar_disk = make_row("SSD (C:)")
        self.layout.addWidget(self.disk_frame)

        # 4. ネットワーク通信速度＆最大負荷アプリ
        self.bottom_frame = QFrame()
        self.bottom_frame.setStyleSheet("""
            QFrame {
                background: rgba(15, 23, 42, 0.6);
                border: 1px solid rgba(148, 163, 184, 0.15);
                border-radius: 6px;
            }
        """)
        b_layout = QVBoxLayout(self.bottom_frame)
        b_layout.setContentsMargins(8, 5, 8, 5)
        b_layout.setSpacing(2)

        # 通信速度
        self.lbl_net = QLabel("↓ 0 KB/s  ↑ 0 KB/s")
        self.lbl_net.setStyleSheet("font-size: 11px; font-weight: bold; color: #38bdf8;")

        # 最大負荷アプリ
        self.lbl_top_app = QLabel("高負荷: 取得中...")
        self.lbl_top_app.setStyleSheet("font-size: 10px; color: #94a3b8;")

        b_layout.addWidget(self.lbl_net)
        b_layout.addWidget(self.lbl_top_app)
        self.layout.addWidget(self.bottom_frame)

    def request_refresh(self):
        self.update_metrics()

    def update_metrics(self):
        try:
            # 1. CPU
            cpu_percent = psutil.cpu_percent(interval=None)
            self.lbl_cpu_val.setText(f"{cpu_percent:.1f}%")
            self.bar_cpu.setValue(int(cpu_percent))

            # CPUカラー変化 (70%以上で黄、85%以上で赤)
            if cpu_percent >= 85:
                cpu_color = "#ef4444"
            elif cpu_percent >= 70:
                cpu_color = "#f59e0b"
            else:
                cpu_color = "#10b981"
            self.bar_cpu.setStyleSheet(f"""
                QProgressBar {{ background: rgba(15, 23, 42, 0.8); border-radius: 3px; }}
                QProgressBar::chunk {{ background: {cpu_color}; border-radius: 3px; }}
            """)

            # 2. RAM
            ram = psutil.virtual_memory()
            used_gb = ram.used / (1024 ** 3)
            total_gb = ram.total / (1024 ** 3)
            self.lbl_ram_val.setText(f"{ram.percent:.0f}% ({used_gb:.1f}/{total_gb:.1f} GB)")
            self.bar_ram.setValue(int(ram.percent))

            # RAMカラー変化 (75%で黄、90%で赤)
            if ram.percent >= 90:
                ram_color = "#ef4444"
            elif ram.percent >= 75:
                ram_color = "#f59e0b"
            else:
                ram_color = "#38bdf8"
            self.bar_ram.setStyleSheet(f"""
                QProgressBar {{ background: rgba(15, 23, 42, 0.8); border-radius: 3px; }}
                QProgressBar::chunk {{ background: {ram_color}; border-radius: 3px; }}
            """)

            # 3. C: ドライブ
            disk = psutil.disk_usage("C:\\")
            free_gb = disk.free / (1024 ** 3)
            self.lbl_disk_val.setText(f"{disk.percent:.0f}% (空き {free_gb:.0f} GB)")
            self.bar_disk.setValue(int(disk.percent))
            disk_color = "#ef4444" if disk.percent >= 90 else "#6366f1"
            self.bar_disk.setStyleSheet(f"""
                QProgressBar {{ background: rgba(15, 23, 42, 0.8); border-radius: 3px; }}
                QProgressBar::chunk {{ background: {disk_color}; border-radius: 3px; }}
            """)

            # 4. ネットワーク通信速度 (B/s -> KB/MB/s)
            now = time.time()
            elapsed = max(0.1, now - self.last_net_time)
            net = psutil.net_io_counters()

            down_bytes = (net.bytes_recv - self.last_bytes_recv) / elapsed
            up_bytes = (net.bytes_sent - self.last_bytes_sent) / elapsed

            self.last_net_time = now
            self.last_bytes_recv = net.bytes_recv
            self.last_bytes_sent = net.bytes_sent

            def fmt_speed(b):
                if b >= 1024 * 1024:
                    return f"{b / (1024 * 1024):.1f} MB/s"
                else:
                    return f"{b / 1024:.0f} KB/s"

            self.lbl_net.setText(f"↓ {fmt_speed(down_bytes)}   ↑ {fmt_speed(up_bytes)}")

            # 5. 最大負荷アプリの特定
            top_proc = self.get_top_cpu_process()
            if top_proc:
                self.lbl_top_app.setText(f"🔥 最大負荷: {top_proc}")
            else:
                self.lbl_top_app.setText("🔥 最大負荷: 平常")

            self.set_updated_time()
        except Exception as e:
            pass

    def get_top_cpu_process(self) -> str:
        try:
            # CPU上位プロセスを探索
            processes = []
            for p in psutil.process_iter(['name', 'cpu_percent']):
                try:
                    name = p.info['name']
                    # アイドル・システム・自身等のスキップ
                    if not name or name.lower() in ("system idle process", "system", "registry"):
                        continue
                    cpu = p.info['cpu_percent'] or 0.0
                    if cpu > 1.0:
                        processes.append((cpu, name))
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass

            if processes:
                processes.sort(key=lambda x: x[0], reverse=True)
                top = processes[0]
                return f"{top[1]} ({top[0]:.0f}%)"
        except Exception:
            pass
        return ""
