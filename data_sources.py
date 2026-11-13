"""
データ取得モジュール (data_sources.py)
- 複数ニュースソース (Yahoo!, Google, NHK, ITmedia)
- 為替 (USD/JPY) & 日経平均株価
- 気象庁 アメダス実況 (指定観測所対応)
- 雨雲レーダー画像のリアルタイム合成 (国土地理院タイル + 気象庁ナウキャスト + 現在地ピン)
- 気象庁 防災・天気 (指定オフィスコード対応)
- 鉄道運行情報 (地域別フィード & 動的路線対応)
"""

import os
import io
import math
import re
import json
import requests
import feedparser
import datetime
from PIL import Image, ImageDraw
from typing import List, Dict, Any, Optional, Tuple

# --- 1. 豊富＆カテゴリ別ニュースソース ＆ カスタムRSS ---
NEWS_PRESETS = {
    # Yahoo!ニュース (主要ジャンル網羅)
    "yahoo_top": {"name": "Yahoo! 主要ニュース", "category": "Yahoo!", "url": "https://news.yahoo.co.jp/rss/topics/top-picks.xml"},
    "yahoo_biz": {"name": "Yahoo! 経済・ビジネス", "category": "Yahoo!", "url": "https://news.yahoo.co.jp/rss/topics/business.xml"},
    "yahoo_it": {"name": "Yahoo! IT・テクノロジー", "category": "Yahoo!", "url": "https://news.yahoo.co.jp/rss/topics/it.xml"},
    "yahoo_dom": {"name": "Yahoo! 国内ニュース", "category": "Yahoo!", "url": "https://news.yahoo.co.jp/rss/topics/domestic.xml"},
    "yahoo_world": {"name": "Yahoo! 国際ニュース", "category": "Yahoo!", "url": "https://news.yahoo.co.jp/rss/topics/world.xml"},
    "yahoo_ent": {"name": "Yahoo! エンタメ・芸能", "category": "Yahoo!", "url": "https://news.yahoo.co.jp/rss/topics/entertainment.xml"},
    "yahoo_sports": {"name": "Yahoo! スポーツ", "category": "Yahoo!", "url": "https://news.yahoo.co.jp/rss/topics/sports.xml"},
    "yahoo_sci": {"name": "Yahoo! 科学", "category": "Yahoo!", "url": "https://news.yahoo.co.jp/rss/topics/science.xml"},
    "yahoo_life": {"name": "Yahoo! ライフ・暮らし", "category": "Yahoo!", "url": "https://news.yahoo.co.jp/rss/topics/life.xml"},
    "yahoo_local": {"name": "Yahoo! 地域ニュース", "category": "Yahoo!", "url": "https://news.yahoo.co.jp/rss/topics/local.xml"},

    # 総合・報道・海外
    "nhk_top": {"name": "NHK 総合ニュース", "category": "報道・総合", "url": "https://www.nhk.or.jp/rss/news/cat0.xml"},
    "google_top": {"name": "Google 総合ニュース", "category": "報道・総合", "url": "https://news.google.com/rss?hl=ja&gl=JP&ceid=JP:ja"},
    "bbc_jp": {"name": "BBC News Japan", "category": "報道・総合", "url": "https://feeds.bbci.co.uk/japanese/rss.xml"},

    # 経済・ビジネス専門
    "toyo_biz": {"name": "東洋経済オンライン", "category": "ビジネス・経済", "url": "https://toyokeizai.net/list/feed/rss"},
    "bi_jp": {"name": "Business Insider Japan", "category": "ビジネス・経済", "url": "https://www.businessinsider.jp/feed/index.xml"},
    "google_biz": {"name": "Google ビジネス", "category": "ビジネス・経済", "url": "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=ja&gl=JP&ceid=JP:ja"},

    # IT・テクノロジー・ガジェット
    "itmedia": {"name": "ITmedia 総合", "category": "IT・テクノロジー", "url": "https://rss.itmedia.co.jp/rss/2.0/itmedia_all.xml"},
    "pc_watch": {"name": "PC Watch (Impress)", "category": "IT・テクノロジー", "url": "https://pc.watch.impress.co.jp/data/rss/1.0/pcw/feed.rdf"},
    "gigazine": {"name": "GIGAZINE", "category": "IT・テクノロジー", "url": "https://gigazine.net/news/rss_2.0/"},
    "gizmodo_jp": {"name": "ギズモード・ジャパン", "category": "IT・テクノロジー", "url": "https://www.gizmodo.jp/index.xml"},
    "netlab": {"name": "ねとらぼ", "category": "IT・テクノロジー", "url": "https://rss.itmedia.co.jp/rss/2.0/netlab.xml"},
    "google_tech": {"name": "Google テクノロジー", "category": "IT・テクノロジー", "url": "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=ja&gl=JP&ceid=JP:ja"},

    # エンタメ・スポーツ
    "google_ent": {"name": "Google エンタメ", "category": "エンタメ・スポーツ", "url": "https://news.google.com/rss/headlines/section/topic/ENTERTAINMENT?hl=ja&gl=JP&ceid=JP:ja"},
    "google_sports": {"name": "Google スポーツ", "category": "エンタメ・スポーツ", "url": "https://news.google.com/rss/headlines/section/topic/SPORTS?hl=ja&gl=JP&ceid=JP:ja"},
}

NEWS_SOURCES = NEWS_PRESETS

def get_all_news_sources(custom_sources: Optional[List[Dict[str, str]]] = None) -> Dict[str, Dict[str, str]]:
    """プリセットとユーザー登録のカスタムRSSを統合した辞書を返す"""
    sources = dict(NEWS_PRESETS)
    if custom_sources:
        for idx, item in enumerate(custom_sources):
            cid = item.get("id", f"custom_{idx}")
            sources[cid] = {
                "name": item.get("name", f"カスタム {idx+1}"),
                "category": "カスタムRSS",
                "url": item.get("url", "")
            }
    return sources

def get_latest_news(source_key: str = "yahoo_top", custom_sources: Optional[List[Dict[str, str]]] = None) -> List[Dict[str, str]]:
    sources = get_all_news_sources(custom_sources)
    source_info = sources.get(source_key)
    if not source_info:
        # direct URL fallback
        if source_key.startswith("http://") or source_key.startswith("https://"):
            url = source_key
        else:
            url = NEWS_PRESETS["yahoo_top"]["url"]
    else:
        url = source_info["url"]

    try:
        feed = feedparser.parse(url)
        articles = []
        for entry in feed.entries[:15]:
            title = entry.get("title", "").strip()
            link = entry.get("link", "")
            pub_date = entry.get("published", "")
            articles.append({"title": title, "link": link, "pub_date": pub_date})
        return articles
    except Exception as e:
        print(f"Error fetching news from {url}: {e}")
        return []

# --- 2. 為替 (USD/JPY) & 日経平均株価 ---
def get_market_tickers() -> Dict[str, str]:
    res = {"usdjpy": "--.--", "nikkei": "--,---", "nikkei_diff": ""}
    try:
        r = requests.get("https://open.er-api.com/v6/latest/USD", timeout=5)
        if r.status_code == 200:
            rate = r.json().get("rates", {}).get("JPY")
            if rate:
                res["usdjpy"] = f"{rate:.2f}"
    except Exception as e:
        print(f"Error fetching USD/JPY: {e}")

    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/%5EN225?interval=1d", headers=headers, timeout=5)
        if r.status_code == 200:
            meta = r.json()["chart"]["result"][0]["meta"]
            price = meta.get("regularMarketPrice")
            prev = meta.get("chartPreviousClose")
            if price:
                res["nikkei"] = f"{price:,.0f}"
                if prev:
                    diff = price - prev
                    sign = "+" if diff >= 0 else ""
                    res["nikkei_diff"] = f"({sign}{diff:,.0f})"
    except Exception as e:
        print(f"Error fetching Nikkei: {e}")

    return res

# --- 3. アメダス実況データ (指定観測所対応) ---
def get_amedas_info(station_code: str = "44071", station_name: str = "練馬") -> Dict[str, Any]:
    result = {
        "station_name": station_name,
        "station_code": station_code,
        "temp": "--",
        "humidity": "--",
        "precipitation1h": "0.0",
        "wind_speed": "--",
        "obs_time": "",
        "radar_url": "https://www.jma.go.jp/bosai/nowc/"
    }
    try:
        t_resp = requests.get("https://www.jma.go.jp/bosai/amedas/data/latest_time.txt", timeout=5)
        if t_resp.status_code == 200:
            latest_time = t_resp.text.strip()
            if "T" in latest_time:
                result["obs_time"] = latest_time.split("T")[1][:5]

            dt_str = latest_time.replace("-", "").replace(":", "").replace("T", "")[:14]
            amedas_url = f"https://www.jma.go.jp/bosai/amedas/data/map/{dt_str}.json"
            r = requests.get(amedas_url, timeout=5)
            if r.status_code == 200:
                data = r.json()
                st_data = data.get(station_code, {})
                if not st_data and station_code != "44132":
                    st_data = data.get("44132", {})  # fallback

                temp_val = st_data.get("temp")
                if temp_val and len(temp_val) > 0 and temp_val[0] is not None:
                    result["temp"] = f"{temp_val[0]:.1f}"

                hum_val = st_data.get("humidity")
                if hum_val and len(hum_val) > 0 and hum_val[0] is not None:
                    result["humidity"] = f"{hum_val[0]}"

                prec_val = st_data.get("precipitation1h")
                if prec_val and len(prec_val) > 0 and prec_val[0] is not None:
                    result["precipitation1h"] = f"{prec_val[0]:.1f}"

                wind_val = st_data.get("wind")
                if wind_val and len(wind_val) > 0 and wind_val[0] is not None:
                    result["wind_speed"] = f"{wind_val[0]:.1f}"
    except Exception as e:
        print(f"Error fetching AMeDAS: {e}")

    return result

# --- 4. リアルタイム雨雲レーダー画像生成 (合成＆現在地中央配置＆精密オーバーレイ) ---
def get_radar_image_bytes(lat: float, lon: float, location_name: str = "", zoom: int = 12, width: int = 380, height: int = 220) -> Optional[bytes]:
    """指定した緯度経度を中心とする雨雲レーダー画像を合成してPNGバイト列を返す (zoom: 11〜13)
    気象庁の高解像度降水ナウキャスト(最大Zoom 10)を地理的バウンディングボックスに合わせてリサンプリングし、
    国土地理院の最新詳細地図(Zoom 11〜13)の上に正確に重ね合わせます。
    """
    try:
        # zoom値のクランプ (11: 近隣区市, 12: 生活圏・駅周辺, 13: ピンポイント近隣)
        zoom = max(10, min(14, zoom))

        # 1. ターゲット表示領域の地理座標計算 (Zoom: zoom)
        scale = 256 * (1 << zoom)
        gx = (lon + 180.0) / 360.0 * scale
        lat_rad = math.radians(lat)
        gy = (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * scale

        min_gx = gx - width / 2.0
        min_gy = gy - height / 2.0
        max_gx = min_gx + width
        max_gy = min_gy + height

        # 国土地理院 ベースマップタイルの範囲
        gsi_tx_start = int(min_gx // 256)
        gsi_tx_end = int((max_gx - 1) // 256)
        gsi_ty_start = int(min_gy // 256)
        gsi_ty_end = int((max_gy - 1) // 256)

        canvas_w = (gsi_tx_end - gsi_tx_start + 1) * 256
        canvas_h = (gsi_ty_end - gsi_ty_start + 1) * 256
        canvas_base = Image.new("RGBA", (canvas_w, canvas_h), (245, 245, 245, 255))

        for tx in range(gsi_tx_start, gsi_tx_end + 1):
            for ty in range(gsi_ty_start, gsi_ty_end + 1):
                px = (tx - gsi_tx_start) * 256
                py = (ty - gsi_ty_start) * 256
                try:
                    gsi_url = f"https://cyberjapandata.gsi.go.jp/xyz/std/{zoom}/{tx}/{ty}.png"
                    r_g = requests.get(gsi_url, timeout=3)
                    if r_g.status_code == 200:
                        canvas_base.paste(Image.open(io.BytesIO(r_g.content)).convert("RGBA"), (px, py))
                except Exception:
                    pass

        # 国土地理院マップの切り出し (現在地が完全中央)
        crop_base_x1 = int(min_gx - gsi_tx_start * 256)
        crop_base_y1 = int(min_gy - gsi_ty_start * 256)
        cropped_base = canvas_base.crop((crop_base_x1, crop_base_y1, crop_base_x1 + width, crop_base_y1 + height))

        # 2. 気象庁 降水ナウキャスト雨雲タイル取得 (Zoom 10 から地理的リサンプリング)
        rain_patch = None
        try:
            r_t = requests.get("https://www.jma.go.jp/bosai/jmatile/data/nowc/targetTimes_N1.json", timeout=4).json()
            if r_t:
                b_time, v_time = r_t[0]["basetime"], r_t[0]["validtime"]

                # Zoom 10 への座標変換比率
                ratio = 2.0 ** (10 - zoom)
                jma_min_x = min_gx * ratio
                jma_min_y = min_gy * ratio
                jma_max_x = max_gx * ratio
                jma_max_y = max_gy * ratio

                jma_tx_start = int(jma_min_x // 256)
                jma_tx_end = int((jma_max_x - 1) // 256)
                jma_ty_start = int(jma_min_y // 256)
                jma_ty_end = int((jma_max_y - 1) // 256)

                jma_w = (jma_tx_end - jma_tx_start + 1) * 256
                jma_h = (jma_ty_end - jma_ty_start + 1) * 256
                jma_canvas = Image.new("RGBA", (jma_w, jma_h), (0, 0, 0, 0))

                for tx in range(jma_tx_start, jma_tx_end + 1):
                    for ty in range(jma_ty_start, jma_ty_end + 1):
                        px = (tx - jma_tx_start) * 256
                        py = (ty - jma_ty_start) * 256
                        try:
                            jma_url = f"https://www.jma.go.jp/bosai/jmatile/data/nowc/{b_time}/none/{v_time}/surf/hrpns/10/{tx}/{ty}.png"
                            r_j = requests.get(jma_url, timeout=3)
                            if r_j.status_code == 200:
                                j_img = Image.open(io.BytesIO(r_j.content)).convert("RGBA")
                                jma_canvas.paste(j_img, (px, py))
                        except Exception:
                            pass

                # 雨雲領域を切り出して配色補正＆(width, height)に拡大リサンプリング
                crop_jma_x1 = jma_min_x - jma_tx_start * 256
                crop_jma_y1 = jma_min_y - jma_ty_start * 256
                crop_jma_x2 = jma_max_x - jma_tx_start * 256
                crop_jma_y2 = jma_max_y - jma_ty_start * 256
                cropped_jma = jma_canvas.crop((crop_jma_x1, crop_jma_y1, crop_jma_x2, crop_jma_y2))
                
                # 配色補正: 地図を覆い隠す白エコー(#F2F2FF)を透過し、雨雲を天気レーダーらしい鮮明なブルーに変換
                enhanced_jma = cropped_jma.convert("RGBA")
                raw_pixels = enhanced_jma.getdata()
                new_pixels = []
                for r, g, b, a in raw_pixels:
                    if a == 0:
                        new_pixels.append((0, 0, 0, 0))
                        continue
                    # 気象庁の最弱雨雲エコー (#F2F2FF / 0〜1mm/h未満):
                    # 気象庁WEBでは白〜淡灰色で表示される雨雲。半透明の鮮やかなスカイブルーに変換して地図上に反映
                    if r >= 235 and g >= 235 and b >= 245:
                        new_pixels.append((56, 189, 248, 175))
                    # 青系・水色系の降水（弱雨〜中雨）: 鮮明なロイヤルブルー〜濃いブルーへ補正
                    elif b >= 210 and (b > r + 12):
                        if r >= 170:
                            new_pixels.append((37, 99, 235, 195))  # 鮮明なロイヤルブルー
                        else:
                            new_pixels.append((29, 78, 216, 215))  # 濃いブルー
                    elif r <= 60 and g >= 100 and b >= 200:
                        new_pixels.append((29, 78, 216, 220))
                    elif r <= 40 and g <= 90 and b >= 180:
                        new_pixels.append((30, 58, 138, 230))
                    else:
                        new_pixels.append((r, g, b, min(235, max(180, a))))
                enhanced_jma.putdata(new_pixels)

                rain_patch = enhanced_jma.resize((width, height), Image.Resampling.BILINEAR)
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"Error fetching JMA rain tiles: {e}")

        # 3. 合成 (ベースマップ + 雨雲レイヤー)
        if rain_patch:
            composite = Image.alpha_composite(cropped_base, rain_patch)
        else:
            composite = cropped_base

        # 4. 現在地ターゲットマークの描画 (中心 cx, cy)
        draw = ImageDraw.Draw(composite)
        cx = width // 2
        cy = height // 2

        # 半透明のターゲットサークル (距離目安リング)
        draw.ellipse([cx - 24, cy - 24, cx + 24, cy + 24], outline=(225, 29, 72, 180), width=2)
        # 十字線
        draw.line([(cx - 8, cy), (cx + 8, cy)], fill=(225, 29, 72, 230), width=2)
        draw.line([(cx, cy - 8), (cx, cy + 8)], fill=(225, 29, 72, 230), width=2)
        # 中心ドット
        draw.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=(225, 29, 72, 255), outline=(255, 255, 255, 255), width=2)

        # 地域名バッジ (● 地域名)
        loc_label = location_name if location_name else "現在地"
        tag_text = f"● {loc_label}"

        font = None
        for font_path in ["C:/Windows/Fonts/meiryo.ttc", "C:/Windows/Fonts/msgothic.ttc", "C:/Windows/Fonts/YuGothM.ttc"]:
            try:
                from PIL import ImageFont
                font = ImageFont.truetype(font_path, 11)
                break
            except Exception:
                pass

        if font:
            bbox = draw.textbbox((0, 0), tag_text, font=font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            bx1 = cx - tw // 2 - 7
            by1 = cy - 26 - th
            bx2 = cx + tw // 2 + 7
            by2 = cy - 14
            # 視認性の高いダーク背景ピル + ブルー枠線
            draw.rounded_rectangle([bx1, by1, bx2, by2], radius=4, fill=(15, 23, 42, 230), outline=(56, 189, 248, 220), width=1)
            draw.text((bx1 + 7, by1 + 1), tag_text, font=font, fill=(241, 245, 249, 255))

        out_io = io.BytesIO()
        composite.save(out_io, format="PNG")
        return out_io.getvalue()
    except Exception as e:
        print(f"Error generating radar image: {e}")
        return None

# --- 5. 防災・天気 (指定オフィスコード対応) ---
WARNING_CODE_MAP = {
    "00": "解除",
    "02": "暴風雪警報", "03": "大雨警報", "04": "洪水警報", "05": "暴風警報", "06": "大雪警報", "07": "波浪警報", "08": "高潮警報",
    "10": "大雨注意報", "12": "大雪注意報", "13": "風雪注意報", "14": "雷注意報", "15": "強風注意報", "16": "波浪注意報",
    "17": "融雪注意報", "18": "洪水注意報", "19": "高潮注意報", "20": "濃霧注意報", "21": "乾燥注意報", "22": "なだれ注意報",
    "23": "低温注意報", "24": "霜注意報", "25": "着氷注意報", "26": "着雪注意報", "33": "大雨特別警報", "35": "暴風特別警報"
}

def get_disaster_info(office_code: str = "130000", area_name: str = "東京") -> Dict[str, Any]:
    result = {
        "weather": "取得中...",
        "temp_high": "",
        "temp_low": "",
        "pop": "",
        "warnings": [],
        "advisories": [],
        "quake": None,
        "updated_at": datetime.datetime.now().strftime("%H:%M")
    }

    # 天気予報
    try:
        url_fc = f"https://www.jma.go.jp/bosai/forecast/data/forecast/{office_code}.json"
        r = requests.get(url_fc, timeout=6)
        if r.status_code == 200:
            data = r.json()
            if data and len(data) > 0:
                time_series = data[0].get("timeSeries", [])
                if time_series:
                    areas = time_series[0].get("areas", [])
                    if areas:
                        weathers = areas[0].get("weathers", [])
                        if weathers:
                            result["weather"] = " ".join(weathers[0].split())
                    if len(time_series) > 1:
                        pops = time_series[1].get("areas", [{}])[0].get("pops", [])
                        if pops:
                            result["pop"] = f"{pops[0]}%"
                if len(data) > 1:
                    ts_temp = data[1].get("timeSeries", [])
                    if len(ts_temp) > 1:
                        temps = ts_temp[1].get("areas", [{}])[0].get("temps", [])
                        if len(temps) >= 2:
                            result["temp_low"] = f"{temps[0]}℃"
                            result["temp_high"] = f"{temps[1]}℃"
    except Exception as e:
        print(f"Error fetching forecast: {e}")

    # 警報・注意報
    try:
        url_wn = f"https://www.jma.go.jp/bosai/warning/data/warning/{office_code}.json"
        r_warn = requests.get(url_wn, timeout=6)
        if r_warn.status_code == 200:
            warn_data = r_warn.json()
            for at in warn_data.get("areaTypes", []):
                for area in at.get("areas", []):
                    # 市町村コードまたはエリア名マッチング
                    w_list = area.get("warnings", [])
                    for w in w_list:
                        status = w.get("status", "")
                        code = w.get("code", "")
                        if status in ("解除", "警報・注意報はなし") or code == "00":
                            continue
                        name = WARNING_CODE_MAP.get(code, status)
                        if "解除" in name or "なし" in name:
                            continue
                        if "警報" in name or "特別警報" in name:
                            if name not in result["warnings"]:
                                result["warnings"].append(name)
                        elif "注意報" in name:
                            if name not in result["advisories"]:
                                result["advisories"].append(name)
    except Exception as e:
        print(f"Error fetching warnings: {e}")

    # 地震速報
    try:
        r_quake = requests.get("https://www.jma.go.jp/bosai/quake/data/list.json", timeout=6)
        if r_quake.status_code == 200:
            quakes = r_quake.json()
            if quakes:
                q = quakes[0]
                at_raw = q.get("at", "")
                anm = q.get("anm", "不明")
                maxi = q.get("maxi", "-")
                mag = q.get("mag", "-")
                time_str = at_raw[11:16] if len(at_raw) >= 16 else at_raw
                intensity_map = {"1": "1", "2": "2", "3": "3", "4": "4", "5-": "5弱", "5+": "5強", "6-": "6弱", "6+": "6強", "7": "7"}
                maxi_display = intensity_map.get(str(maxi), str(maxi))
                result["quake"] = {
                    "time": time_str,
                    "epicenter": anm,
                    "max_intensity": maxi_display,
                    "magnitude": mag
                }
    except Exception as e:
        print(f"Error fetching quake: {e}")

    return result

# --- 6. 鉄道運行情報 (地域別HTML解析 & 動的路線対応) ---
def get_transit_info(target_lines: Optional[List[Dict[str, Any]]] = None, feed_url: str = "https://transit.yahoo.co.jp/diainfo/area/4") -> List[Dict[str, Any]]:
    has_target_lines = bool(target_lines)
    line_status = {}
    if has_target_lines:
        for line in target_lines:
            line_status[line["name"]] = {
                "name": line["name"],
                "status": "平常運転",
                "detail": "現在、大きな遅れや見合わせの情報はありません。",
                "is_trouble": False,
                "link": "https://transit.yahoo.co.jp/diainfo"
            }

    # 1. HTML形式 (https://transit.yahoo.co.jp/diainfo/area/{id}) の取得
    if "diainfo" in feed_url:
        try:
            import re
            headers = {"User-Agent": "Mozilla/5.0"}
            r = requests.get(feed_url, headers=headers, timeout=5)
            r.encoding = "utf-8"
            if r.status_code == 200:
                trs = re.findall(r'<tr.*?>(.*?)</tr>', r.text, re.DOTALL)
                dynamic_count = 0
                for tr in trs:
                    tds = re.findall(r'<td.*?>(.*?)</td>', tr, re.DOTALL)
                    if len(tds) >= 2:
                        raw_name = re.sub(r'<.*?>', '', tds[0]).strip()
                        raw_status = re.sub(r'<.*?>', '', tds[1]).strip()
                        link_match = re.search(r'href=[\"\'](.*?)[\"\']', tds[0])
                        link = ('https://transit.yahoo.co.jp' + link_match.group(1)) if link_match else 'https://transit.yahoo.co.jp/diainfo'
                        detail = re.sub(r'<.*?>', '', tds[2]).strip() if len(tds) >= 3 else ""

                        is_trouble = raw_status not in ("平常運転", "情報なし", "運転再開", "")

                        if has_target_lines:
                            for line in target_lines:
                                matched = any(kw in raw_name for kw in line.get("keywords", [line["name"]]))
                                if matched:
                                    line_status[line["name"]] = {
                                        "name": line["name"],
                                        "status": raw_status if raw_status else "平常運転",
                                        "detail": detail if detail else f"{raw_name}: {raw_status}",
                                        "is_trouble": is_trouble,
                                        "link": link
                                    }
                        else:
                            # ターゲット路線が指定されていない場合はテーブルから直接抽出
                            line_status[raw_name] = {
                                "name": raw_name,
                                "status": raw_status if raw_status else "平常運転",
                                "detail": detail if detail else f"{raw_name}: {raw_status}",
                                "is_trouble": is_trouble,
                                "link": link
                            }
                            dynamic_count += 1
                            if not is_trouble and dynamic_count >= 12:
                                break
        except Exception as e:
            print(f"Error fetching transit HTML from {feed_url}: {e}")

    # 2. RSSフィード形式フォールバック
    else:
        try:
            feed = feedparser.parse(feed_url)
            for entry in feed.entries:
                title = entry.get("title", "")
                description = entry.get("description", "")
                link = entry.get("link", "")

                for line in target_lines:
                    matched = any(kw in title for kw in line.get("keywords", [line["name"]]))
                    if matched:
                        status_text = "遅延・乱れ"
                        if "運転見合わせ" in title or "見合わせ" in description:
                            status_text = "運転見合わせ"
                        elif "遅延" in title or "遅れ" in description:
                            status_text = "列車遅延"
                        elif "運転再開" in title:
                            status_text = "運転再開"

                        line_status[line["name"]] = {
                            "name": line["name"],
                            "status": status_text,
                            "detail": description,
                            "is_trouble": True,
                            "link": link
                        }
        except Exception as e:
            print(f"Error fetching transit RSS: {e}")

    sorted_lines = sorted(line_status.values(), key=lambda x: not x["is_trouble"])
    return sorted_lines


# ==============================================================================
# 7. カレンダー・予定 (Google / iCal / Chronos Firestore) 連携
# ==============================================================================

def decode_firestore_value(field_obj: Any) -> Any:
    """Firestore REST API の型付き値オブジェクトを通常の Python オブジェクトに再帰デコード"""
    if not isinstance(field_obj, dict):
        return field_obj
    if "stringValue" in field_obj:
        return field_obj["stringValue"]
    if "integerValue" in field_obj:
        return int(field_obj["integerValue"])
    if "doubleValue" in field_obj:
        return float(field_obj["doubleValue"])
    if "booleanValue" in field_obj:
        return bool(field_obj["booleanValue"])
    if "arrayValue" in field_obj:
        vals = field_obj["arrayValue"].get("values", [])
        return [decode_firestore_value(v) for v in vals]
    if "mapValue" in field_obj:
        fields = field_obj["mapValue"].get("fields", {})
        return {k: decode_firestore_value(v) for k, v in fields.items()}
    if "nullValue" in field_obj:
        return None
    if "timestampValue" in field_obj:
        return field_obj["timestampValue"]
    return field_obj


def decode_firestore_document(doc_json: dict) -> dict:
    """Firestore ドキュメントの fields オブジェクトを展開"""
    fields = doc_json.get("fields", {})
    return {k: decode_firestore_value(v) for k, v in fields.items()}


def parse_ical_date(dt_str: str) -> Tuple[datetime.datetime, bool]:
    """iCal の日時文字列 (DTSTART/DTEND) をパースして (datetime, is_all_day) を返す"""
    if ":" in dt_str:
        dt_str = dt_str.split(":")[-1]
    dt_str = dt_str.strip()

    # 終日予定 (YYYYMMDD)
    if len(dt_str) == 8 and dt_str.isdigit():
        d = datetime.date(int(dt_str[:4]), int(dt_str[4:6]), int(dt_str[6:8]))
        return datetime.datetime.combine(d, datetime.time.min), True

    # 日時指定 (YYYYMMDDTHHMMSS または YYYYMMDDTHHMMSSZ)
    if "T" in dt_str:
        is_utc = dt_str.endswith("Z")
        clean_str = dt_str[:-1] if is_utc else dt_str
        parts = clean_str.split("T")
        date_part, time_part = parts[0], parts[1]
        dt = datetime.datetime(
            int(date_part[:4]), int(date_part[4:6]), int(date_part[6:8]),
            int(time_part[:2]), int(time_part[2:4]),
            int(time_part[4:6]) if len(time_part) >= 6 else 0
        )
        if is_utc:
            # UTC から JST (+9時間) に変換
            dt = dt + datetime.timedelta(hours=9)
        return dt, False

    return datetime.datetime.now(), False


def parse_ical_data(content: str) -> List[Dict[str, Any]]:
    """iCalendar (.ics) テキストを行解析してイベントリストを抽出"""
    # 複数行の折り返し展開 (スペースまたはタブで始まる継続行の結合)
    content = re.sub(r'\r?\n[ \t]', '', content)

    events = []
    current_event = None

    for line in content.splitlines():
        line = line.strip()
        if not line:
            continue
        if line == "BEGIN:VEVENT":
            current_event = {}
            continue
        elif line == "END:VEVENT":
            if current_event and "title" in current_event and "start" in current_event:
                events.append(current_event)
            current_event = None
            continue

        if current_event is None:
            continue

        if line.startswith("SUMMARY"):
            val = line.split(":", 1)[-1]
            val = val.replace(r"\,", ",").replace(r"\;", ";").replace(r"\n", "\n")
            current_event["title"] = val
        elif line.startswith("DTSTART"):
            dt, is_all_day = parse_ical_date(line)
            current_event["start"] = dt
            current_event["is_all_day"] = is_all_day
        elif line.startswith("DTEND"):
            dt, _ = parse_ical_date(line)
            current_event["end"] = dt
        elif line.startswith("DESCRIPTION"):
            val = line.split(":", 1)[-1]
            val = val.replace(r"\,", ",").replace(r"\;", ";").replace(r"\n", "\n")
            current_event["desc"] = val
        elif line.startswith("LOCATION"):
            val = line.split(":", 1)[-1]
            current_event["location"] = val

    # 終了時刻が未設定の場合は開始+1時間 (終日は翌日)
    for ev in events:
        if "end" not in ev:
            if ev.get("is_all_day"):
                ev["end"] = ev["start"] + datetime.timedelta(days=1)
            else:
                ev["end"] = ev["start"] + datetime.timedelta(hours=1)
        ev["source"] = "ical"

    return sorted(events, key=lambda x: x["start"])


def fetch_ical_events(url: str, timeout: int = 10) -> List[Dict[str, Any]]:
    """Googleカレンダー等の iCal / webcal URL から予定を取得"""
    if not url:
        return []
    target_url = url.strip()
    if target_url.startswith("webcal://"):
        target_url = "https://" + target_url[9:]

    try:
        resp = requests.get(
            target_url,
            timeout=timeout,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) DesktopWidgetNews/1.5"}
        )
        if resp.status_code == 200:
            return parse_ical_data(resp.text)
        else:
            print(f"iCal fetch error: HTTP {resp.status_code}")
    except Exception as e:
        print(f"Error fetching iCal from {target_url}: {e}")
    return []


def fetch_chronos_data(user_uid: str = "", local_path: str = "") -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Chronos (Firebase Firestore REST または ローカルJSON) から予定と付箋を取得
    戻り値: (events, stickies)
    """
    raw_data = None

    # 1. Firestore REST API から取得を試行 (UID指定時)
    if user_uid and user_uid.strip():
        uid = user_uid.strip()
        url = f"https://firestore.googleapis.com/v1/projects/chronos-app-d149d/databases/(default)/documents/users/{uid}/appData/chronosData"
        try:
            resp = requests.get(url, timeout=8)
            if resp.status_code == 200:
                doc_json = resp.json()
                raw_data = decode_firestore_document(doc_json)
            else:
                print(f"Chronos Firestore status: {resp.status_code}")
        except Exception as e:
            print(f"Chronos Firestore fetch error: {e}")

    # 2. ローカルファイルフォールバック (指定パス または 開発環境パス)
    if not raw_data:
        paths_to_check = []
        if local_path and local_path.strip():
            paths_to_check.append(local_path.strip())
        # 同一スクラッチ環境内のChronosデータ（相対パスフォールバック）
        parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        alt_path = os.path.join(parent_dir, "calendar-scheduler", "chronos-data.json")
        paths_to_check.append(alt_path)

        for p in paths_to_check:
            try:
                if os.path.exists(p):
                    with open(p, "r", encoding="utf-8") as f:
                        raw_data = json.load(f)
                    break
            except Exception as e:
                print(f"Error reading local Chronos file {p}: {e}")

    if not raw_data:
        return [], []

    # イベントの正規化
    events = []
    for ev in raw_data.get("events", []):
        date_str = ev.get("date")
        if not date_str:
            continue
        start_time = ev.get("startTime", "")
        end_time = ev.get("endTime", "")
        title = ev.get("title", "予定")
        desc = ev.get("desc", "")
        color = ev.get("color", "#3b82f6")

        try:
            if start_time and ":" in start_time:
                sh, sm = map(int, start_time.split(":")[:2])
                s_dt = datetime.datetime.strptime(date_str, "%Y-%m-%d").replace(hour=sh, minute=sm)
                is_all_day = False
            else:
                s_dt = datetime.datetime.strptime(date_str, "%Y-%m-%d")
                is_all_day = True

            if end_time and ":" in end_time:
                eh, em = map(int, end_time.split(":")[:2])
                e_dt = datetime.datetime.strptime(date_str, "%Y-%m-%d").replace(hour=eh, minute=em)
            else:
                e_dt = s_dt + (datetime.timedelta(days=1) if is_all_day else datetime.timedelta(hours=1))

            events.append({
                "title": title,
                "start": s_dt,
                "end": e_dt,
                "is_all_day": is_all_day,
                "desc": desc,
                "color": color,
                "source": "chronos"
            })
        except Exception as e:
            continue

    events = sorted(events, key=lambda x: x["start"])

    # 付箋 (Stickies) の抽出
    stickies = []
    for st in raw_data.get("stickies", []):
        stickies.append({
            "id": st.get("id"),
            "content": st.get("content", ""),
            "color": st.get("color", "#fde68a"),
            "pinned": st.get("pinned", False),
            "archived": st.get("archived", False),
            "attachedDate": st.get("attachedDate")
        })

    # ピン留め最優先、未アーカイブ優先でソート
    stickies = sorted(stickies, key=lambda x: (x.get("archived", False), not x.get("pinned", False)))

    return events, stickies


def get_next_event_summary(events: List[Dict[str, Any]], manual_event: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """
    直近の予定または進行中の予定を評価して表示用サマリーを返す
    """
    now = datetime.datetime.now()

    # 1. 手動予定モード
    if manual_event and manual_event.get("title"):
        title = manual_event["title"].strip()
        time_str = manual_event.get("time", "").strip()
        if time_str and ":" in time_str:
            try:
                hh, mm = map(int, time_str.split(":")[:2])
                target_dt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
                diff_sec = (target_dt - now).total_seconds()
                if -1800 <= diff_sec <= 0:
                    return {
                        "status": "ongoing",
                        "title": title,
                        "time_str": time_str,
                        "countdown_str": "進行中",
                        "is_urgent": True,
                        "source": "manual"
                    }
                elif diff_sec > 0:
                    diff_min = int(diff_sec // 60)
                    cd = f"あと {diff_min}分" if diff_min < 60 else f"あと {diff_min // 60}時間{diff_min % 60}分"
                    return {
                        "status": "upcoming",
                        "title": title,
                        "time_str": f"{time_str}〜",
                        "countdown_str": cd,
                        "is_urgent": diff_min <= 15,
                        "source": "manual"
                    }
            except Exception:
                pass
        return {
            "status": "upcoming",
            "title": title,
            "time_str": time_str,
            "countdown_str": "本日予定",
            "is_urgent": False,
            "source": "manual"
        }

    if not events:
        return {
            "status": "none",
            "title": "直近の予定はありません",
            "time_str": "",
            "countdown_str": "",
            "is_urgent": False,
            "source": ""
        }

    # 2. 進行中 (Ongoing) の予定を判定
    for ev in events:
        start_dt = ev.get("start")
        end_dt = ev.get("end")
        if not start_dt:
            continue
        if not end_dt:
            end_dt = start_dt + datetime.timedelta(hours=1)

        if start_dt <= now < end_dt:
            diff_rem = int((end_dt - now).total_seconds() // 60)
            if ev.get("is_all_day"):
                time_disp = "終日"
                rem_str = "進行中"
            else:
                time_disp = f"{start_dt.strftime('%H:%M')}〜{end_dt.strftime('%H:%M')}"
                rem_str = f"残り {diff_rem}分" if diff_rem < 60 else f"残り {diff_rem // 60}h{diff_rem % 60}m"

            return {
                "status": "ongoing",
                "title": ev.get("title", "予定"),
                "time_str": time_disp,
                "countdown_str": rem_str,
                "is_urgent": True,
                "source": ev.get("source", "calendar"),
                "desc": ev.get("desc", ""),
                "location": ev.get("location", "")
            }

    # 3. 直近の未来の予定 (Upcoming)
    future_events = [ev for ev in events if ev.get("start") and ev["start"] > now]
    if future_events:
        next_ev = future_events[0]
        start_dt = next_ev["start"]
        diff_sec = (start_dt - now).total_seconds()
        diff_min = int(diff_sec // 60)

        if start_dt.date() == now.date():
            if next_ev.get("is_all_day"):
                cd_str = "本日 (終日)"
                time_disp = "終日"
            elif diff_min < 60:
                cd_str = f"あと {diff_min}分"
                time_disp = f"{start_dt.strftime('%H:%M')}〜"
            else:
                cd_str = f"あと {diff_min // 60}時間{diff_min % 60}分"
                time_disp = f"{start_dt.strftime('%H:%M')}〜"
            urgent = (diff_min <= 15) and not next_ev.get("is_all_day")
        elif start_dt.date() == (now + datetime.timedelta(days=1)).date():
            cd_str = f"明日 {start_dt.strftime('%H:%M')}" if not next_ev.get("is_all_day") else "明日 (終日)"
            time_disp = f"明日 {start_dt.strftime('%H:%M')}〜"
            urgent = False
        else:
            cd_str = start_dt.strftime("%m/%d %H:%M")
            time_disp = start_dt.strftime("%m/%d %H:%M〜")
            urgent = False

        return {
            "status": "upcoming",
            "title": next_ev.get("title", "予定"),
            "time_str": time_disp,
            "countdown_str": cd_str,
            "is_urgent": urgent,
            "source": next_ev.get("source", "calendar"),
            "desc": next_ev.get("desc", ""),
            "location": next_ev.get("location", "")
        }

    return {
        "status": "none",
        "title": "直近の予定はありません",
        "time_str": "",
        "countdown_str": "完了",
        "is_urgent": False,
        "source": ""
    }
