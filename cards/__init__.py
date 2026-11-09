"""
ウィジェットカードパッケージ (cards/__init__.py)
"""

from .disaster_card import DisasterCard
from .amedas_card import AmedasCard
from .transit_card import TransitCard
from .news_card import NewsCard
from .pc_monitor_card import PcMonitorCard
from .clock_calendar_card import ClockCalendarCard
from .transparent_clock_window import TransparentClockWindow
from .transparent_schedule_window import TransparentScheduleWindow
from .clock_orb_switch import ClockOrbSwitch

CARD_CLASSES = {
    "disaster": {
        "name": "防災・地震",
        "icon": "⚠️",
        "class": DisasterCard
    },
    "amedas": {
        "name": "アメダス・雨雲",
        "icon": "🌧️",
        "class": AmedasCard
    },
    "transit": {
        "name": "鉄道運行",
        "icon": "🚆",
        "class": TransitCard
    },
    "pc_monitor": {
        "name": "PCモニター",
        "icon": "💻",
        "class": PcMonitorCard
    },
    "news": {
        "name": "ニュース速報",
        "icon": "📰",
        "class": NewsCard
    },
    "clock_calendar": {
        "name": "時計・予定",
        "icon": "🕒",
        "class": ClockCalendarCard
    }
}

__all__ = [
    "CARD_CLASSES",
    "DisasterCard",
    "AmedasCard",
    "TransitCard",
    "NewsCard",
    "PcMonitorCard",
    "ClockCalendarCard",
    "TransparentClockWindow",
    "TransparentScheduleWindow",
    "ClockOrbSwitch"
]
