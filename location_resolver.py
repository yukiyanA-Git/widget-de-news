"""
地域解決モジュール (location_resolver.py)
- 日本全国の地域名（市区町村など）から緯度経度を取得 (国土地理院API)
- 最寄りの気象庁アメダス観測所を自動特定
- 気象庁の警報・注意報エリアコード（都道府県・市町村）を自動解決
- その地域を通る主要鉄道路線を自動検出
"""

import requests
import json
import math
import re
from typing import Dict, Any, List, Optional

# 代表的なアメダス主要観測所マスターキャッシュ (全国約1300観測所から主要所 + 動的取得)
_AMEDAS_TABLE_CACHE = None

def get_amedas_table() -> Dict[str, Any]:
    global _AMEDAS_TABLE_CACHE
    if _AMEDAS_TABLE_CACHE is not None:
        return _AMEDAS_TABLE_CACHE
    try:
        r = requests.get("https://www.jma.go.jp/bosai/amedas/const/amedastable.json", timeout=6)
        if r.status_code == 200:
            _AMEDAS_TABLE_CACHE = r.json()
            return _AMEDAS_TABLE_CACHE
    except Exception as e:
        print(f"Error fetching amedastable: {e}")
    return {}

def find_nearest_amedas(lat: float, lon: float) -> Dict[str, str]:
    """緯度経度から最寄りのアメダス観測所を検索"""
    table = get_amedas_table()
    if not table:
        return {"code": "44071", "name": "練馬"}  # デフォルト

    nearest_code = "44071"
    nearest_name = "練馬"
    min_dist_sq = float("inf")

    for code, info in table.items():
        # 気温(temp)の観測要素がある観測所を優先
        elems = info.get("elems", "")
        if len(elems) > 0 and elems[0] != "1":
            continue  # 気温観測がない所はスキップ

        st_lat_arr = info.get("lat", [])
        st_lon_arr = info.get("lon", [])
        if len(st_lat_arr) == 2 and len(st_lon_arr) == 2:
            st_lat = st_lat_arr[0] + st_lat_arr[1] / 60.0
            st_lon = st_lon_arr[0] + st_lon_arr[1] / 60.0
            dist_sq = (lat - st_lat) ** 2 + (lon - st_lon) ** 2
            if dist_sq < min_dist_sq:
                min_dist_sq = dist_sq
                nearest_code = code
                nearest_name = info.get("kjName", code)

    return {"code": nearest_code, "name": nearest_name}

# 地域別の鉄道路線プリセット辞書（キーワードマッチングによる自動検出用）
REGIONAL_TRANSIT_PRESETS = [
    # 東京23区・多摩
    {
        "keywords": ["中野", "高円寺", "荻窪", "阿佐ヶ谷"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/4",
        "lines": [
            {"name": "中央線(快速)", "keywords": ["中央線", "中央快速線"], "default": True},
            {"name": "中央・総武各駅停車", "keywords": ["総武線", "中央・総武各駅停車"], "default": True},
            {"name": "東京メトロ東西線", "keywords": ["東西線", "東京メトロ東西線"], "default": True},
            {"name": "西武新宿線", "keywords": ["西武新宿線"], "default": True},
            {"name": "東京メトロ丸ノ内線", "keywords": ["丸ノ内線", "東京メトロ丸ノ内線"], "default": True},
            {"name": "都営大江戸線", "keywords": ["大江戸線", "都営大江戸線"], "default": True},
            {"name": "山手線", "keywords": ["山手線"], "default": False}
        ]
    },
    {
        "keywords": ["新宿", "渋谷", "千代田", "港区", "中央区", "豊島", "池袋", "文京", "台東", "墨田", "江東", "品川", "目黒", "大田", "世田谷", "杉並", "北区", "荒川", "板橋", "練馬", "足立", "葛飾", "江戸川", "東京"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/4",
        "lines": [
            {"name": "山手線", "keywords": ["山手線"], "default": True},
            {"name": "中央線(快速)", "keywords": ["中央線", "中央快速線"], "default": True},
            {"name": "中央・総武各駅停車", "keywords": ["総武線", "中央・総武各駅停車"], "default": True},
            {"name": "京浜東北線", "keywords": ["京浜東北線"], "default": True},
            {"name": "埼京線", "keywords": ["埼京線"], "default": True},
            {"name": "東京メトロ丸ノ内線", "keywords": ["丸ノ内線", "東京メトロ丸ノ内線"], "default": True},
            {"name": "東京メトロ銀座線", "keywords": ["銀座線", "東京メトロ銀座線"], "default": True},
            {"name": "都営大江戸線", "keywords": ["大江戸線", "都営大江戸線"], "default": True},
            {"name": "東急東横線", "keywords": ["東横線", "東急東横線"], "default": False},
            {"name": "小田急線", "keywords": ["小田急小田原線", "小田急線"], "default": False},
            {"name": "京王線", "keywords": ["京王線"], "default": False},
            {"name": "西武池袋線", "keywords": ["西武池袋線"], "default": False}
        ]
    },
    # 神奈川（横浜・川崎など）
    {
        "keywords": ["横浜", "川崎", "神奈川", "相模原", "藤沢", "鎌倉"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/4",
        "lines": [
            {"name": "東海道本線[東京～熱海]", "keywords": ["東海道本線", "東海道線"], "default": True},
            {"name": "京浜東北根岸線", "keywords": ["京浜東北線", "根岸線"], "default": True},
            {"name": "横須賀線", "keywords": ["横須賀線"], "default": True},
            {"name": "湘南新宿ライン", "keywords": ["湘南新宿ライン"], "default": True},
            {"name": "東急東横線", "keywords": ["東急東横線", "東横線"], "default": True},
            {"name": "相鉄本線", "keywords": ["相鉄本線", "相鉄線"], "default": True},
            {"name": "横浜市営地下鉄ブルーライン", "keywords": ["ブルーライン"], "default": False},
            {"name": "京急本線", "keywords": ["京急本線", "京急線"], "default": False}
        ]
    },
    # 大阪
    {
        "keywords": ["大阪", "堺", "豊中", "吹田", "高槻", "東大阪"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/6",
        "lines": [
            {"name": "大阪環状線", "keywords": ["大阪環状線"], "default": True},
            {"name": "JR京都線", "keywords": ["JR京都線"], "default": True},
            {"name": "JR神戸線", "keywords": ["JR神戸線"], "default": True},
            {"name": "Osaka Metro御堂筋線", "keywords": ["御堂筋線"], "default": True},
            {"name": "Osaka Metro谷町線", "keywords": ["谷町線"], "default": True},
            {"name": "阪急神戸本線", "keywords": ["阪急神戸線", "阪急神戸本線"], "default": False},
            {"name": "阪急京都本線", "keywords": ["阪急京都線", "阪急京都本線"], "default": False},
            {"name": "阪神本線", "keywords": ["阪神本線"], "default": False},
            {"name": "京阪本線", "keywords": ["京阪本線"], "default": False},
            {"name": "南海本線", "keywords": ["南海本線"], "default": False}
        ]
    },
    # 愛知・名古屋
    {
        "keywords": ["名古屋", "愛知", "一宮", "春日井", "岡崎", "豊田"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/5",
        "lines": [
            {"name": "東海道本線[豊橋～米原]", "keywords": ["東海道本線"], "default": True},
            {"name": "中央本線[名古屋～塩尻]", "keywords": ["中央本線"], "default": True},
            {"name": "名古屋市営東山線", "keywords": ["東山線"], "default": True},
            {"name": "名古屋市営名城線", "keywords": ["名城線"], "default": True},
            {"name": "名鉄名古屋本線", "keywords": ["名鉄名古屋本線"], "default": True},
            {"name": "近鉄名古屋線", "keywords": ["近鉄名古屋線"], "default": False}
        ]
    },
    # 北海道・札幌
    {
        "keywords": ["札幌", "北海道", "小樽", "江別", "千歳", "旭川", "函館"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/2",
        "lines": [
            {"name": "函館本線[小樽～岩見沢]", "keywords": ["函館本線"], "default": True},
            {"name": "千歳線", "keywords": ["千歳線"], "default": True},
            {"name": "札幌市営南北線", "keywords": ["南北線"], "default": True},
            {"name": "札幌市営東西線", "keywords": ["東西線"], "default": True},
            {"name": "札幌市営東豊線", "keywords": ["東豊線"], "default": False}
        ]
    },
    # 埼玉（大宮・浦和・川口・所沢など）
    {
        "keywords": ["埼玉", "大宮", "浦和", "川口", "所沢", "川越", "越谷", "草加", "春日部"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/4",
        "lines": [
            {"name": "京浜東北線", "keywords": ["京浜東北線"], "default": True},
            {"name": "宇都宮線[上野～宇都宮]", "keywords": ["宇都宮線"], "default": True},
            {"name": "高崎線", "keywords": ["高崎線"], "default": True},
            {"name": "埼京線", "keywords": ["埼京線"], "default": True},
            {"name": "武蔵野線", "keywords": ["武蔵野線"], "default": True},
            {"name": "西武池袋線", "keywords": ["西武池袋線"], "default": False},
            {"name": "東武東上線", "keywords": ["東武東上線"], "default": False}
        ]
    },
    # 千葉（船橋・柏・市川・松戸・千葉市など）
    {
        "keywords": ["千葉", "船橋", "柏", "市川", "松戸", "浦安", "習志野"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/4",
        "lines": [
            {"name": "総武快速線", "keywords": ["総武快速線", "総武線"], "default": True},
            {"name": "中央・総武各駅停車", "keywords": ["総武線", "中央・総武各駅停車"], "default": True},
            {"name": "京葉線", "keywords": ["京葉線"], "default": True},
            {"name": "常磐線[上野～水戸]", "keywords": ["常磐線"], "default": True},
            {"name": "東京メトロ東西線", "keywords": ["東西線"], "default": True},
            {"name": "武蔵野線", "keywords": ["武蔵野線"], "default": False}
        ]
    },
    # 兵庫・神戸
    {
        "keywords": ["神戸", "兵庫", "三宮", "西宮", "尼崎", "明石", "姫路"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/6",
        "lines": [
            {"name": "JR神戸線", "keywords": ["JR神戸線", "神戸線"], "default": True},
            {"name": "阪急神戸本線", "keywords": ["阪急神戸本線", "阪急神戸線"], "default": True},
            {"name": "阪神本線", "keywords": ["阪神本線"], "default": True},
            {"name": "山陽電鉄本線", "keywords": ["山陽電鉄"], "default": False},
            {"name": "神戸市営西神・山手線", "keywords": ["西神・山手線"], "default": False}
        ]
    },
    # 京都
    {
        "keywords": ["京都", "宇治", "長岡京", "亀岡"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/6",
        "lines": [
            {"name": "JR京都線", "keywords": ["JR京都線", "京都線"], "default": True},
            {"name": "阪急京都本線", "keywords": ["阪急京都本線", "阪急京都線"], "default": True},
            {"name": "京阪本線", "keywords": ["京阪本線"], "default": True},
            {"name": "近鉄京都線", "keywords": ["近鉄京都線"], "default": True},
            {"name": "京都市営烏丸線", "keywords": ["烏丸線"], "default": False}
        ]
    },
    # 宮城・仙台
    {
        "keywords": ["宮城", "仙台", "石巻", "名取"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/3",
        "lines": [
            {"name": "東北本線[白石～一ノ関]", "keywords": ["東北本線"], "default": True},
            {"name": "仙石線", "keywords": ["仙石線"], "default": True},
            {"name": "仙山線", "keywords": ["仙山線"], "default": True},
            {"name": "仙台市営南北線", "keywords": ["南北線"], "default": True},
            {"name": "仙台市営東西線", "keywords": ["東西線"], "default": False}
        ]
    },
    # 福岡
    {
        "keywords": ["福岡", "博多", "北九州", "久留米"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/7",
        "lines": [
            {"name": "鹿児島本線[門司港～大牟田]", "keywords": ["鹿児島本線"], "default": True},
            {"name": "福岡市営空港線", "keywords": ["空港線"], "default": True},
            {"name": "福岡市営七隈線", "keywords": ["七隈線"], "default": True},
            {"name": "西鉄天神大牟田線", "keywords": ["西鉄天神大牟田線", "天神大牟田線"], "default": True}
        ]
    },
    # 岩手（盛岡・一関・花巻・北上など）
    {
        "keywords": ["岩手", "盛岡", "一関", "花巻", "北上", "奥州", "宮古", "大船渡", "釜石", "久慈"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/3",
        "lines": [
            {"name": "東北本線[一ノ関～盛岡]", "keywords": ["東北本線", "一ノ関～盛岡"], "default": True},
            {"name": "田沢湖線", "keywords": ["田沢湖線"], "default": True},
            {"name": "いわて銀河鉄道線", "keywords": ["いわて銀河鉄道", "IGR"], "default": True},
            {"name": "山田線", "keywords": ["山田線"], "default": True},
            {"name": "釜石線", "keywords": ["釜石線"], "default": True},
            {"name": "北上線", "keywords": ["北上線"], "default": False},
            {"name": "花輪線", "keywords": ["花輪線"], "default": False},
            {"name": "大船渡線", "keywords": ["大船渡線"], "default": False},
            {"name": "三陸鉄道リアス線", "keywords": ["三陸鉄道", "リアス線"], "default": False},
            {"name": "東北新幹線", "keywords": ["東北新幹線"], "default": False}
        ]
    },
    # 青森
    {
        "keywords": ["青森", "八戸", "弘前", "十和田"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/3",
        "lines": [
            {"name": "奥羽本線[秋田～青森]", "keywords": ["奥羽本線"], "default": True},
            {"name": "青い森鉄道線", "keywords": ["青い森鉄道"], "default": True},
            {"name": "津軽線", "keywords": ["津軽線"], "default": True},
            {"name": "八戸線", "keywords": ["八戸線"], "default": True},
            {"name": "五能線", "keywords": ["五能線"], "default": False}
        ]
    },
    # 福島
    {
        "keywords": ["福島", "郡山", "いわき", "会津若松"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/3",
        "lines": [
            {"name": "東北本線[黒磯～福島]", "keywords": ["東北本線"], "default": True},
            {"name": "常磐線[いわき～仙台]", "keywords": ["常磐線"], "default": True},
            {"name": "磐越西線", "keywords": ["磐越西線"], "default": True},
            {"name": "阿武隈急行線", "keywords": ["阿武隈急行"], "default": False}
        ]
    },
    # 新潟
    {
        "keywords": ["新潟", "長岡", "上越"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/5",
        "lines": [
            {"name": "信越本線", "keywords": ["信越本線"], "default": True},
            {"name": "白新線", "keywords": ["白新線"], "default": True},
            {"name": "越後線", "keywords": ["越後線"], "default": True},
            {"name": "上越線", "keywords": ["上越線"], "default": True}
        ]
    },
    # 静岡
    {
        "keywords": ["静岡", "浜松", "沼津", "熱海", "富士"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/5",
        "lines": [
            {"name": "東海道本線[熱海～豊橋]", "keywords": ["東海道本線", "東海道線"], "default": True},
            {"name": "身延線", "keywords": ["身延線"], "default": True},
            {"name": "伊豆急行線", "keywords": ["伊豆急行"], "default": False},
            {"name": "遠州鉄道線", "keywords": ["遠州鉄道"], "default": False}
        ]
    },
    # 広島・中国
    {
        "keywords": ["広島", "福山", "呉", "尾道", "岡山", "倉敷"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/8",
        "lines": [
            {"name": "山陽本線[姫路～三原]", "keywords": ["山陽本線"], "default": True},
            {"name": "山陽本線[三原～岩国]", "keywords": ["山陽本線"], "default": True},
            {"name": "呉線", "keywords": ["呉線"], "default": True},
            {"name": "可部線", "keywords": ["可部線"], "default": True},
            {"name": "芸備線", "keywords": ["芸備線"], "default": False},
            {"name": "アストラムライン", "keywords": ["アストラムライン"], "default": False}
        ]
    },
    # 四国
    {
        "keywords": ["高松", "徳島", "松山", "高知", "香川", "愛媛"],
        "feed_url": "https://transit.yahoo.co.jp/diainfo/area/9",
        "lines": [
            {"name": "予讃線[高松～伊予西条]", "keywords": ["予讃線"], "default": True},
            {"name": "土讃線", "keywords": ["土讃線"], "default": True},
            {"name": "高徳線", "keywords": ["高徳線"], "default": True},
            {"name": "瀬戸大橋線", "keywords": ["瀬戸大橋線"], "default": True}
        ]
    }
]

# 都道府県ごとの Yahoo! 路線情報エリアID (2:北海道, 3:東北, 4:関東, 5:中部, 6:近畿, 7:九州, 8:中国, 9:四国)
PREF_TRANSIT_AREA_MAP = {
    "北海道": 2,
    "青森": 3, "岩手": 3, "宮城": 3, "秋田": 3, "山形": 3, "福島": 3,
    "茨城": 4, "栃木": 4, "群馬": 4, "埼玉": 4, "千葉": 4, "東京": 4, "神奈川": 4,
    "新潟": 5, "富山": 5, "石川": 5, "福井": 5, "山梨": 5, "長野": 5, "岐阜": 5, "静岡": 5, "愛知": 5, "三重": 5,
    "滋賀": 6, "京都": 6, "大阪": 6, "兵庫": 6, "奈良": 6, "和歌山": 6,
    "鳥取": 8, "島根": 8, "岡山": 8, "広島": 8, "山口": 8,
    "徳島": 9, "香川": 9, "愛媛": 9, "高知": 9,
    "福岡": 7, "佐賀": 7, "長崎": 7, "熊本": 7, "大分": 7, "宮崎": 7, "鹿児島": 7, "沖縄": 7
}

# 都道府県ごとの気象庁オフィスコード
PREF_OFFICE_MAP = {
    "北海道": "016000", "青森": "020000", "岩手": "030000", "宮城": "040000", "秋田": "050000",
    "山形": "060000", "福島": "070000", "茨城": "080000", "栃木": "090000", "群馬": "100000",
    "埼玉": "110000", "千葉": "120000", "東京": "130000", "神奈川": "140000", "新潟": "150000",
    "富山": "160000", "石川": "170000", "福井": "180000", "山梨": "190000", "長野": "200000",
    "岐阜": "210000", "静岡": "220000", "愛知": "230000", "三重": "240000", "滋賀": "250000",
    "京都": "260000", "大阪": "270000", "兵庫": "280000", "奈良": "290000", "和歌山": "300000",
    "鳥取": "310000", "島根": "320000", "岡山": "330000", "広島": "340000", "山口": "350000",
    "徳島": "360000", "香川": "370000", "愛媛": "380000", "高知": "390000", "福岡": "400000",
    "佐賀": "410000", "長崎": "420000", "熊本": "430000", "大分": "440000", "宮崎": "450000",
    "鹿児島": "460100", "沖縄": "471000"
}

def resolve_postal_code(zip_str: str) -> Optional[str]:
    """郵便番号(7桁)から住所文字列を解決 (例: 270-1516 -> 千葉県印旛郡栄町安食)"""
    digits = re.sub(r"[^0-9]", "", zip_str)
    if len(digits) == 7:
        try:
            r = requests.get(f"https://zipcloud.ibsnet.co.jp/api/search?zipcode={digits}", timeout=4)
            if r.status_code == 200:
                results = r.json().get("results")
                if results:
                    addr = results[0]
                    return f"{addr.get('address1', '')}{addr.get('address2', '')}{addr.get('address3', '')}"
        except Exception as e:
            print(f"Error resolving postal code {digits}: {e}")
    return None

def resolve_station_by_name(name: str) -> Optional[Dict[str, Any]]:
    """駅名から座標・所属路線を直接解決 (HeartRails API)"""
    clean = re.sub(r"駅$", "", name.strip())
    if not clean:
        return None
    try:
        r = requests.get(f"http://express.heartrails.com/api/json?method=getStations&name={clean}", timeout=4)
        r.encoding = "utf-8"
        if r.status_code == 200:
            stations = r.json().get("response", {}).get("station", [])
            if stations:
                st = stations[0]
                lines = []
                for s in stations:
                    raw = s.get("line", "")
                    m = re.search(r"([^\s]+?(?:線|ライン|モノレール))", raw)
                    core = m.group(1) if m else raw
                    line_name = re.sub(r"^JR", "", core)
                    if not any(l["name"] == line_name for l in lines):
                        lines.append({
                            "name": line_name,
                            "keywords": [line_name, core, raw],
                            "default": True
                        })
                return {
                    "station_name": f"{st.get('name')}駅",
                    "prefecture": st.get("prefecture", ""),
                    "lat": float(st.get("y")),
                    "lon": float(st.get("x")),
                    "lines": lines
                }
    except Exception as e:
        print(f"Error resolving station {clean}: {e}")
    return None

def find_nearest_stations(lat: float, lon: float, max_km: float = 15.0) -> List[Dict[str, Any]]:
    """緯度経度から最寄り駅・路線リストを検索 (HeartRails API)"""
    try:
        r = requests.get(f"http://express.heartrails.com/api/json?method=getStations&x={lon}&y={lat}", timeout=4)
        r.encoding = "utf-8"
        if r.status_code == 200:
            stations = r.json().get("response", {}).get("station", [])
            lines = []
            for s in stations:
                dist_str = s.get("distance", "0m")
                dist_m = float(re.sub(r"[^0-9.]", "", dist_str)) if "m" in dist_str else 0.0
                if dist_m > max_km * 1000:
                    continue

                raw = s.get("line", "")
                m = re.search(r"([^\s]+?(?:線|ライン|モノレール))", raw)
                core = m.group(1) if m else raw
                line_name = re.sub(r"^JR", "", core)
                if not any(l["name"] == line_name for l in lines):
                    lines.append({
                        "name": line_name,
                        "keywords": [line_name, core, raw],
                        "station": s.get("name", ""),
                        "distance": dist_str,
                        "default": True
                    })
            return lines
    except Exception as e:
        print(f"Error finding nearest stations for ({lat}, {lon}): {e}")
    return []

def resolve_location(query: str) -> Dict[str, Any]:
    """
    郵便番号（7桁）、住所（県＋市区町村）、または駅名から
    緯度経度、最寄りアメダス、気象庁コード、最寄り駅＆鉄道路線をすべて自動解決
    """
    cleaned_query = query.strip()
    if not cleaned_query:
        cleaned_query = "東京都新宿区"

    lat, lon = 35.69384, 139.70355  # デフォルト新宿
    display_name = cleaned_query
    pref_name = "東京都"
    nearest_station_name = ""

    # 1. 郵便番号判定 (7桁: 160-0022 または 1600022 など)
    postal_addr = resolve_postal_code(cleaned_query)
    search_target = postal_addr if postal_addr else cleaned_query

    # 2. 駅名の直接入力判定 (末尾が「駅」または駅検索)
    station_match = None
    if not postal_addr:
        if cleaned_query.endswith("駅") or (len(cleaned_query) <= 6 and not any(p in cleaned_query for p in ["都", "道", "府", "県", "市", "区", "町", "村"])):
            station_match = resolve_station_by_name(cleaned_query)

    if station_match:
        lat, lon = station_match["lat"], station_match["lon"]
        pref_name = station_match["prefecture"]
        display_name = f"{pref_name}{station_match['station_name']}"
        nearest_station_name = station_match["station_name"]
    else:
        # 国土地理院住所検索APIで座標・正式名称を取得
        try:
            url = f"https://msearch.gsi.go.jp/address-search/AddressSearch?q={search_target}"
            r = requests.get(url, timeout=5)
            if r.status_code == 200 and r.json():
                first = r.json()[0]
                coords = first.get("geometry", {}).get("coordinates", [])
                if len(coords) == 2:
                    lon, lat = coords[0], coords[1]
                title = first.get("properties", {}).get("title", "")
                if title:
                    display_name = title
                    for p in PREF_OFFICE_MAP.keys():
                        if p in title:
                            pref_name = p
                            break
        except Exception as e:
            print(f"Error in GSI geocoder for {search_target}: {e}")

    # 3. 最寄りのアメダス観測所を特定
    amedas = find_nearest_amedas(lat, lon)

    # 4. 気象庁オフィスコード (警報・注意報・天気用)
    office_code = "130000"
    for p, code in PREF_OFFICE_MAP.items():
        if p in pref_name or p in display_name or p in cleaned_query:
            office_code = code
            break

    # 5. Yahoo路線情報エリアIDの特定
    area_id = 4  # デフォルト関東
    for p, a_id in PREF_TRANSIT_AREA_MAP.items():
        if p in pref_name or p in display_name or p in cleaned_query:
            area_id = a_id
            break
    feed_url = f"https://transit.yahoo.co.jp/diainfo/area/{area_id}"

    # 6. 鉄道路線の動的検出・統合
    available_lines = []

    # 6-a. 直接駅検索でヒットした路線
    if station_match and station_match.get("lines"):
        available_lines = station_match["lines"]

    # 6-b. 周辺駅検索による最寄り路線の動的特定 (半径15km以内)
    if not available_lines:
        nearby_lines = find_nearest_stations(lat, lon, max_km=15.0)
        if nearby_lines:
            available_lines = nearby_lines
            st_first = nearby_lines[0]
            nearest_station_name = f"{st_first.get('station')}駅 ({st_first.get('distance')})"

    # 6-c. 主要都市プリセットとのマージまたは補完
    for preset in REGIONAL_TRANSIT_PRESETS:
        if any(kw in display_name or kw in cleaned_query or kw in pref_name for kw in preset["keywords"]):
            existing_names = {l["name"] for l in available_lines}
            for pl in preset["lines"]:
                if pl["name"] not in existing_names:
                    is_def = pl.get("default", True) if not available_lines else False
                    available_lines.append({
                        "name": pl["name"],
                        "keywords": pl.get("keywords", [pl["name"]]),
                        "default": is_def
                    })
            if not nearest_station_name and preset["keywords"]:
                nearest_station_name = f"{preset['keywords'][0]}周辺"
            break

    return {
        "query": cleaned_query,
        "display_name": display_name,
        "lat": lat,
        "lon": lon,
        "office_code": office_code,
        "amedas_code": amedas["code"],
        "amedas_name": amedas["name"],
        "nearest_station": nearest_station_name,
        "transit_feed_url": feed_url,
        "available_lines": available_lines
    }
