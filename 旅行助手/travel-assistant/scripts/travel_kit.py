#!/usr/bin/env python3
"""Helper toolkit for travel-assistant: Amap links, flight booking URLs, real photo search, geocoding, and offline SVG landmark/route maps."""
import argparse
from datetime import datetime, timezone
import hashlib
import html
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

# 常见国内与热门国际城市 / 机场三字码映射（持续兼容直接传入 3 位 IATA 代码）
AIRPORT_CODES = {
    "北京": "BJS", "首都": "PEK", "北京首都": "PEK", "大兴": "PKX", "北京大兴": "PKX",
    "上海": "SHA", "虹桥": "SHA", "上海虹桥": "SHA", "浦东": "PVG", "上海浦东": "PVG",
    "广州": "CAN", "白云": "CAN", "广州白云": "CAN",
    "深圳": "SZX", "宝安": "SZX", "深圳宝安": "SZX",
    "成都": "CTU", "双流": "CTU", "成都双流": "CTU", "天府": "TFU", "成都天府": "TFU",
    "杭州": "HGH", "萧山": "HGH", "杭州萧山": "HGH",
    "揭阳": "SWA", "潮汕": "SWA", "潮州": "SWA", "汕头": "SWA", "揭阳潮汕": "SWA",
    "重庆": "CKG", "江北": "CKG", "西安": "XIY", "咸阳": "XIY",
    "南京": "NKG", "禄口": "NKG", "武汉": "WUH", "天河": "WUH",
    "长沙": "CSX", "黄花": "CSX", "合肥": "HFE", "新桥": "HFE",
    "厦门": "XMN", "高崎": "XMN", "福州": "FOC", "长乐": "FOC",
    "泉州": "JJN", "晋江": "JJN", "昆明": "KMG", "长水": "KMG",
    "丽江": "LJG", "大理": "DLU", "西双版纳": "JHG", "版纳": "JHG",
    "贵阳": "KWE", "南宁": "NNG", "桂林": "KWL", "北海": "BHY",
    "三亚": "SYX", "凤凰": "SYX", "海口": "HAK", "美兰": "HAK",
    "青岛": "TAO", "胶东": "TAO", "济南": "TNA", "烟台": "YNT", "威海": "WEH",
    "大连": "DLC", "沈阳": "SHE", "哈尔滨": "HRB", "长春": "CGQ",
    "天津": "TSN", "太原": "TYN", "郑州": "CGO", "新郑": "CGO",
    "南昌": "KHN", "宁波": "NGB", "温州": "WNZ", "无锡": "WUX", "常州": "CZX", "南通": "NTG", "扬州": "YTY",
    "珠海": "ZUH", "湛江": "ZHA", "兰州": "LHW", "西宁": "XNN", "银川": "INC",
    "呼和浩特": "HET", "拉萨": "LXA", "乌鲁木齐": "URC", "喀什": "KHG", "阿勒泰": "AAT", "伊宁": "YIN",
    "张家界": "DYG", "黄山": "TXN", "九寨沟": "JZH", "延吉": "YNJ",
    "香港": "HKG", "澳门": "MFM", "台北": "TPE", "松山": "TSA",
    "东京": "TYO", "成田": "NRT", "羽田": "HND", "大阪": "OSA", "关西": "KIX",
    "首尔": "SEL", "仁川": "ICN", "釜山": "PUS", "济州": "CJU",
    "曼谷": "BKK", "素万那普": "BKK", "清迈": "CNX", "普吉": "HKT", "普吉岛": "HKT",
    "新加坡": "SIN", "吉隆坡": "KUL", "亚庇": "BKI", "巴厘岛": "DPS",
    "伦敦": "LON", "巴黎": "PAR", "悉尼": "SYD", "墨尔本": "MEL", "奥克兰": "AKL",
}

AIRLINES = {
    "CA": ("国航", "中国国航", "https://www.airchina.com.cn/"),
    "MU": ("东航", "中国东方航空", "https://www.ceair.com/"),
    "CZ": ("南航", "中国南方航空", "https://www.csair.com/"),
    "MF": ("厦航", "厦门航空", "https://www.xiamenair.com/"),
    "HU": ("海航", "海南航空", "https://www.hnair.com/"),
    "3U": ("川航", "四川航空", "https://www.sichuanair.com/"),
    "ZH": ("深航", "深圳航空", "https://www.shenzhenair.com/"),
    "HO": ("吉祥", "吉祥航空", "https://www.juneyaoair.com/"),
    "9C": ("春秋", "春秋航空", "https://www.ch.com/"),
    "GJ": ("长龙", "长龙航空", "https://www.loongair.cn/"),
    "SC": ("山航", "山东航空", "https://www.sda.cn/"),
    "FM": ("上航", "上海航空", "https://www.ceair.com/"),
    "KN": ("联航", "中国联合航空", "https://www.flycua.com/"),
    "JD": ("首都航", "首都航空", "https://www.jdair.net/"),
    "GS": ("天津航", "天津航空", "https://www.tianjin-air.com/"),
    "8L": ("祥鹏", "祥鹏航空", "https://www.luckyair.net/"),
    "PN": ("西部航", "西部航空", "https://www.westair.cn/"),
    "TV": ("西藏航", "西藏航空", "https://www.tibetairlines.com.cn/"),
    "CX": ("国泰", "国泰航空", "https://www.cathaypacific.com/"),
    "HX": ("港航", "香港航空", "https://www.hongkongairlines.com/"),
}

AIRLINE_ALIASES = {
    "国航": "CA", "中国国航": "CA", "中国国际航空": "CA",
    "东航": "MU", "东方航空": "MU", "中国东方航空": "MU",
    "南航": "CZ", "南方航空": "CZ", "中国南方航空": "CZ",
    "厦航": "MF", "厦门航空": "MF",
    "海航": "HU", "海南航空": "HU",
    "川航": "3U", "四川航空": "3U",
    "深航": "ZH", "深圳航空": "ZH",
    "吉祥": "HO", "吉祥航空": "HO",
    "春秋": "9C", "春秋航空": "9C",
    "长龙": "GJ", "长龙航空": "GJ", "浙江长龙": "GJ",
    "山航": "SC", "山东航空": "SC",
    "上航": "FM", "上海航空": "FM",
    "联航": "KN", "中联航": "KN", "中国联合航空": "KN",
    "首都航": "JD", "首都航空": "JD",
    "天津航": "GS", "天津航空": "GS",
    "祥鹏": "8L", "祥鹏航空": "8L",
    "西部航": "PN", "西部航空": "PN",
    "西藏航": "TV", "西藏航空": "TV",
    "国泰": "CX", "国泰航空": "CX",
    "港航": "HX", "香港航空": "HX",
}

MODE_LABELS = {
    "walk": "步行",
    "car": "打车/驾车",
    "bus": "公交/地铁",
    "ride": "骑行",
}

CATEGORY_META = {
    "scenic": ("景点人文", "#166451"),
    "nature": ("自然风光", "#1a7558"),
    "hotel": ("住宿酒店", "#155b70"),
    "food": ("地道正餐", "#9e4d23"),
    "snack": ("街头小吃", "#b46918"),
    "shop": ("伴手礼点", "#6b4f8c"),
    "transit": ("机场车站", "#2d4c5c"),
}


def _out_of_china(lon, lat):
    return lon < 72.004 or lon > 137.8347 or lat < 0.8293 or lat > 55.8271


def _transform_lat(x, y):
    ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (160.0 * math.sin(y / 12.0 * math.pi) + 320 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    return ret


def _transform_lon(x, y):
    ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    return ret


def wgs84_to_gcj02(lon, lat):
    """Convert WGS-84 coordinates inside mainland China to GCJ-02 (Amap)."""
    if _out_of_china(lon, lat):
        return lon, lat
    a = 6378245.0
    ee = 0.00669342162296594323
    dlat = _transform_lat(lon - 105.0, lat - 35.0)
    dlon = _transform_lon(lon - 105.0, lat - 35.0)
    radlat = lat / 180.0 * math.pi
    magic = math.sin(radlat)
    magic = 1 - ee * magic * magic
    sqrtmagic = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((a * (1 - ee)) / (magic * sqrtmagic) * math.pi)
    dlon = (dlon * 180.0) / (a / sqrtmagic * math.cos(radlat) * math.pi)
    return lon + dlon, lat + dlat


def parse_coord(text, coord_type="gcj02"):
    parts = [p.strip() for p in text.split(",")]
    if len(parts) != 2:
        raise ValueError(f"坐标格式应为 lon,lat（经度,纬度）：{text}")
    lon, lat = float(parts[0]), float(parts[1])
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError(f"坐标越界：{text}")
    if coord_type == "wgs84":
        lon, lat = wgs84_to_gcj02(lon, lat)
    return lon, lat


def haversine_km(lon1, lat1, lon2, lat2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def bearing_direction(lon1, lat1, lon2, lat2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    deg = (math.degrees(math.atan2(y, x)) + 360) % 360
    dirs = [
        (22.5, "向正北"),
        (67.5, "向东北"),
        (112.5, "向正东"),
        (157.5, "向东南"),
        (202.5, "向正南"),
        (247.5, "向西南"),
        (292.5, "向正西"),
        (337.5, "向西北"),
        (360.1, "向正北"),
    ]
    for limit, label in dirs:
        if deg < limit:
            return label, round(deg, 1)
    return "向正北", round(deg, 1)


def sanitize_amap_name(name):
    return name.replace(",", "，").replace("|", " ").strip()


def cmd_amap_url(args):
    if args.kind == "point":
        name = sanitize_amap_name(args.name or args.keyword or "目的地")
        if args.coord:
            lon, lat = parse_coord(args.coord, args.coord_type)
            enc_name = urllib.parse.quote(name, safe="")
            url = (
                f"https://uri.amap.com/marker?position={lon:.6f},{lat:.6f}"
                f"&name={enc_name}&coordinate=gaode&callnative=1&src=travel-assistant"
            )
            return {
                "kind": "marker",
                "lon": round(lon, 6),
                "lat": round(lat, 6),
                "name": name,
                "url": url,
            }
        kw = args.keyword or name
        enc_kw = urllib.parse.quote(kw.strip(), safe="")
        city_part = f"&city={urllib.parse.quote(args.city.strip(), safe='')}" if args.city else ""
        url = f"https://uri.amap.com/search?keyword={enc_kw}{city_part}&view=map&callnative=1&src=travel-assistant"
        return {"kind": "search", "keyword": kw, "city": args.city or "", "url": url}

    if not (args.from_coord and args.to_coord):
        raise ValueError("nav 模式必须同时提供 --from-coord 与 --to-coord（格式 lon,lat）。")
    flon, flat = parse_coord(args.from_coord, args.coord_type)
    tlon, tlat = parse_coord(args.to_coord, args.coord_type)
    from_name = sanitize_amap_name(args.from_name or "起点")
    to_name = sanitize_amap_name(args.to_name or "终点")
    enc_from = urllib.parse.quote(from_name, safe="")
    enc_to = urllib.parse.quote(to_name, safe="")
    url = (
        f"https://uri.amap.com/navigation?from={flon:.6f},{flat:.6f},{enc_from}"
        f"&to={tlon:.6f},{tlat:.6f},{enc_to}"
        f"&mode={args.mode}&policy={args.policy}&coordinate=gaode&callnative=1&src=travel-assistant"
    )
    direction, deg = bearing_direction(flon, flat, tlon, tlat)
    straight_km = haversine_km(flon, flat, tlon, tlat)
    return {
        "kind": "navigation",
        "mode": args.mode,
        "mode_label": MODE_LABELS[args.mode],
        "from": {"lon": round(flon, 6), "lat": round(flat, 6), "name": from_name},
        "to": {"lon": round(tlon, 6), "lat": round(tlat, 6), "name": to_name},
        "direction": direction,
        "bearing_deg": deg,
        "straight_line_km": round(straight_km, 2),
        "url": url,
    }


def resolve_airport(val):
    raw = val.strip()
    if re.fullmatch(r"[A-Za-z]{3}", raw):
        return raw.upper()
    if raw in AIRPORT_CODES:
        return AIRPORT_CODES[raw]
    for key, code in sorted(AIRPORT_CODES.items(), key=lambda kv: len(kv[0]), reverse=True):
        if key in raw:
            return code
    raise ValueError(f"无法识别机场或城市三字码：{val}；请直接传入三位 IATA 代码（如 HGH、SWA）。")


def resolve_airlines(spec):
    if not spec:
        codes = ["CZ", "CA", "MU"]
    else:
        codes = []
        for token in re.split(r"[,，/、\s]+", spec.strip()):
            if not token:
                continue
            up = token.upper()
            if up in AIRLINES:
                codes.append(up)
            elif token in AIRLINE_ALIASES:
                codes.append(AIRLINE_ALIASES[token])
            else:
                matched = None
                for alias, c in AIRLINE_ALIASES.items():
                    if alias in token:
                        matched = c
                        break
                if matched:
                    codes.append(matched)
    seen = []
    for c in codes:
        if c not in seen:
            seen.append(c)
    if not seen:
        seen = ["CZ", "CA", "MU"]
    return [
        {"code": c, "short_name": AIRLINES[c][0], "name": AIRLINES[c][1], "url": AIRLINES[c][2], "label": f"{AIRLINES[c][0]}官网购票 ↗"}
        for c in seen
    ]


def cmd_flight_links(args):
    dep = resolve_airport(args.from_loc)
    arr = resolve_airport(args.to_loc)
    base = (
        f"https://flights.ctrip.com/international/search/oneway-{dep.lower()}-{arr.lower()}"
        if args.intl
        else f"https://flights.ctrip.com/online/list/oneway-{dep.lower()}-{arr.lower()}"
    )
    date_val = (args.date or "").strip()
    has_date = bool(date_val and date_val.lower() not in {"undecided", "none", "未定"})
    if has_date:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_val):
            raise ValueError(f"日期格式应为 YYYY-MM-DD：{date_val}")
        mmdd = date_val[5:]
        ctrip_url = f"{base}?depdate={date_val}&cabin=y_s_c_f&adult={args.adults}&child={args.children}&infant={args.infants}"
        ctrip_label = f"携程查票 · {mmdd} 直达 ↗"
    else:
        ctrip_url = f"{base}?cabin=y_s_c_f&adult={args.adults}&child={args.children}&infant={args.infants}"
        ctrip_label = "携程直达 · 预填航线 ↗"

    airlines = resolve_airlines(args.airline)
    return {
        "from_code": dep,
        "to_code": arr,
        "date": date_val if has_date else "未定",
        "date_status": "dated" if has_date else "undecided",
        "passengers": {"adult": args.adults, "child": args.children, "infant": args.infants},
        "ctrip": {"url": ctrip_url, "label": ctrip_label},
        "airlines": airlines,
    }


def _char_units(ch):
    return 0.55 if ord(ch) < 128 else 1.0


def wrap_lines(text, max_units, max_lines=2):
    lines = []
    cur = []
    units = 0.0
    for ch in text.strip():
        u = _char_units(ch)
        if units + u > max_units and cur:
            lines.append("".join(cur))
            cur = [ch]
            units = u
            if len(lines) == max_lines:
                break
        else:
            cur.append(ch)
            units += u
    else:
        if cur:
            lines.append("".join(cur))
    if len(lines) == max_lines and sum(len(x) for x in lines) < len(text.strip()):
        lines[-1] = lines[-1][:-1] + "…"
    return lines


def _category_icon(category, color):
    if category == "hotel":
        return (
            f'<rect x="34" y="42" width="52" height="44" rx="5" fill="none" stroke="{color}" stroke-width="3"/>'
            f'<path d="M44 56h12v10H44zM64 56h12v10H64zM52 86V72h16v14M28 86h64" fill="none" stroke="{color}" stroke-width="3" stroke-linecap="round"/>'
        )
    if category in {"food", "snack"}:
        return (
            f'<circle cx="60" cy="64" r="24" fill="none" stroke="{color}" stroke-width="3"/>'
            f'<circle cx="60" cy="64" r="14" fill="none" stroke="{color}" stroke-width="2" stroke-dasharray="3 3"/>'
            f'<path d="M26 42v42M21 42v14c0 4 5 6 5 6s5-2 5-6V42M94 42v42M94 42c-5 4-6 13-6 20h6" fill="none" stroke="{color}" stroke-width="2.6" stroke-linecap="round"/>'
        )
    if category == "shop":
        return (
            f'<path d="M36 54h48l-4 32H40z" fill="none" stroke="{color}" stroke-width="3" stroke-linejoin="round"/>'
            f'<path d="M48 54v-6a12 12 0 0 1 24 0v6" fill="none" stroke="{color}" stroke-width="3" stroke-linecap="round"/>'
            f'<path d="M52 68h16" stroke="{color}" stroke-width="2.8" stroke-linecap="round"/>'
        )
    if category == "transit":
        return (
            f'<path d="M60 34l8 22 22 6v8l-22-4v14l7 5v5l-15-4-15 4v-5l7-5V66l-22 4v-8l22-6z" '
            f'fill="none" stroke="{color}" stroke-width="2.8" stroke-linejoin="round"/>'
        )
    if category == "nature":
        return (
            f'<path d="M24 84l22-32 14 18 12-14 24 28z" fill="none" stroke="{color}" stroke-width="3" stroke-linejoin="round"/>'
            f'<circle cx="76" cy="44" r="7" fill="none" stroke="{color}" stroke-width="2.6"/>'
        )
    return (
        f'<path d="M60 36c-12 0-21 9-21 21 0 15 21 31 21 31s21-16 21-31c0-12-9-21-21-21z" fill="none" stroke="{color}" stroke-width="3"/>'
        f'<circle cx="60" cy="57" r="7" fill="{color}"/>'
    )


def build_landmark_svg(category, name, address, city="", note="专属地标卡 · 实景待补"):
    cat_label, accent = CATEGORY_META.get(category, CATEGORY_META["scenic"])
    title_lines = wrap_lines(name, 11.5, max_lines=2)
    addr_lines = wrap_lines(address, 18.0, max_lines=2)
    icon_svg = _category_icon(category, accent)

    title_y = 224 if len(title_lines) == 1 else 206
    title_svg = "\n  ".join(
        f'<text x="56" y="{title_y + i * 54}" font-size="42" font-weight="700" fill="#1e312b">{html.escape(line)}</text>'
        for i, line in enumerate(title_lines)
    )
    addr_start = title_y + len(title_lines) * 54 + 26
    addr_svg = "\n  ".join(
        f'<text x="90" y="{addr_start + i * 36}" font-size="25" font-weight="500" fill="#4f6359">{html.escape(line)}</text>'
        for i, line in enumerate(addr_lines)
    )
    city_txt = f"{city} · " if city else ""
    footer_lines = wrap_lines(f"{city_txt}{note}", 17.5, max_lines=1)
    footer_left = html.escape(footer_lines[0] if footer_lines else f"{city_txt}{note}")

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="800" height="500" viewBox="0 0 800 500" role="img" aria-label="{html.escape(name)} 地标卡">
  <defs>
    <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
      <path d="M 40 0 L 0 0 0 40" fill="none" stroke="#dce6df" stroke-width="1"/>
    </pattern>
  </defs>
  <rect width="800" height="500" rx="20" fill="#faf8f2"/>
  <rect width="800" height="500" rx="20" fill="url(#grid)" opacity="0.55"/>
  <path d="M 520 500 C 570 390, 670 340, 800 320 L 800 500 Z" fill="#eef5f1"/>
  <circle cx="690" cy="110" r="115" fill="none" stroke="#d5e2da" stroke-width="2" stroke-dasharray="8 7"/>
  <circle cx="690" cy="110" r="76" fill="none" stroke="#c3d7cb" stroke-width="1.5"/>
  <rect x="20" y="20" width="760" height="460" rx="16" fill="none" stroke="#d1ded6" stroke-width="2"/>
  <g transform="translate(612, 46) scale(1.25)">
    <circle cx="60" cy="60" r="46" fill="#ffffff" stroke="#d1ded6" stroke-width="2"/>
    {icon_svg}
  </g>
  <rect x="56" y="54" width="168" height="44" rx="22" fill="{accent}"/>
  <text x="140" y="83" text-anchor="middle" font-size="21" font-weight="700" fill="#ffffff">{html.escape(cat_label)}</text>
  {title_svg}
  <path d="M70 {addr_start - 20}c-7 0-12 5-12 12 0 9 12 19 12 19s12-10 12-19c0-7-5-12-12-12z" fill="none" stroke="{accent}" stroke-width="2.5"/>
  <circle cx="70" cy="{addr_start - 8}" r="3.6" fill="{accent}"/>
  {addr_svg}
  <line x1="56" y1="420" x2="744" y2="420" stroke="#d8e3dc" stroke-width="1.5"/>
  <text x="56" y="454" font-size="19" font-weight="600" fill="#64786e">{footer_left}</text>
  <text x="744" y="454" text-anchor="end" font-size="16" font-weight="700" fill="{accent}">TRAVEL ASSISTANT · OFFLINE CARD</text>
</svg>
'''


def _clip_label(text, max_units):
    lines = wrap_lines(text, max_units, max_lines=1)
    return lines[0] if lines else text


def build_route_svg(from_name, to_name, mode, distance, duration, hint, direction="沿路线前往"):
    mode_label = MODE_LABELS.get(mode, mode)
    from_short = html.escape(_clip_label(from_name, 11.5))
    to_short = html.escape(_clip_label(to_name, 11.5))
    hint_short = html.escape(_clip_label(hint, 31.0))
    mid_text = html.escape(f"{mode_label} · {distance} · {duration}")
    dir_badge = html.escape(f"方位：{direction}")
    uid = hashlib.md5(f"{from_name}->{to_name}:{mode}".encode("utf-8")).hexdigest()[:6]

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 680 134" role="img" aria-label="{from_short} 到 {to_short} 分段路线">
  <defs>
    <pattern id="seggrid-{uid}" width="34" height="34" patternUnits="userSpaceOnUse">
      <path d="M 34 0 L 0 0 0 34" fill="none" stroke="#dbe7e0" stroke-width="1"/>
    </pattern>
    <marker id="segarrow-{uid}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#166451"/>
    </marker>
  </defs>
  <rect width="680" height="134" rx="10" fill="#eef5f1"/>
  <rect width="680" height="134" rx="10" fill="url(#seggrid-{uid})"/>
  <!-- 指北针与方位胶囊 -->
  <g transform="translate(512, 8)">
    <rect width="156" height="25" rx="12.5" fill="#ffffff" stroke="#c7dad1"/>
    <text x="78" y="17" text-anchor="middle" font-size="12" font-weight="700" fill="#166451">N↑ · {dir_badge}</text>
  </g>
  <!-- 路径曲线 -->
  <path d="M 96 52 Q 340 24 574 52" fill="none" stroke="#166451" stroke-width="3" stroke-dasharray="7 5" marker-end="url(#segarrow-{uid})"/>
  <!-- 中段交通/距离/耗时胶囊 -->
  <rect x="170" y="23" width="340" height="28" rx="14" fill="#ffffff" stroke="#9fc4b5" stroke-width="1.4"/>
  <text x="340" y="42" text-anchor="middle" font-size="13.5" font-weight="700" fill="#0f4639">{mid_text}</text>
  <!-- 起点标注 -->
  <circle cx="88" cy="52" r="13" fill="#166451"/>
  <text x="88" y="57" text-anchor="middle" font-size="12" font-weight="700" fill="#ffffff">起</text>
  <text x="88" y="84" text-anchor="middle" font-size="14" font-weight="700" fill="#1e312b">{from_short}</text>
  <!-- 终点标注 -->
  <circle cx="592" cy="52" r="13" fill="#b46918"/>
  <text x="592" y="57" text-anchor="middle" font-size="12" font-weight="700" fill="#ffffff">终</text>
  <text x="592" y="84" text-anchor="middle" font-size="14" font-weight="700" fill="#1e312b">{to_short}</text>
  <!-- 道路与上下车提示 -->
  <rect x="16" y="96" width="648" height="28" rx="6" fill="#ffffff" fill-opacity="0.88" stroke="#d6e1da"/>
  <text x="28" y="115" font-size="12.5" font-weight="600" fill="#4f6359">路线提示：{hint_short}</text>
</svg>'''


def cmd_landmark_svg(args):
    svg = build_landmark_svg(args.category, args.name, args.address, args.city or "", args.note)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg, encoding="utf-8")
    return {"generated": True, "output": str(out_path), "category": args.category, "name": args.name}


def cmd_route_svg(args):
    direction = args.direction
    if not direction and args.from_coord and args.to_coord:
        flon, flat = parse_coord(args.from_coord, args.coord_type)
        tlon, tlat = parse_coord(args.to_coord, args.coord_type)
        direction, _ = bearing_direction(flon, flat, tlon, tlat)
    svg = build_route_svg(
        args.from_name,
        args.to_name,
        args.mode,
        args.distance,
        args.duration,
        args.hint,
        direction or "沿路线前往",
    )
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(svg, encoding="utf-8")
        return {"generated": True, "output": str(out_path), "direction": direction or "沿路线前往"}
    return svg


HTTP_USER_AGENT = "TravelAssistantSkill/2.3 (macOS; local travel guide generator)"
BAD_PHOTO_TITLE_RE = re.compile(
    r"(logo|icon|map_of|location_map|locator|flag_of|coat_of_arms|signature|diagram|chart|"
    r"stamp|symbol|blank|wordmark|badge|seal|emblem|floorplan|schematic|collage|qr_code|"
    r"toilet|restroom|lavatory|urinal|washroom|parking_lot|ticket_machine|receipt|"
    r"inkstone|ink_stone|concourse|platform_screen_door|"
    r"\.svg$|\.pdf$|\.djvu$|\.tif$|\.tiff$)",
    re.I,
)
SAFE_LICENSE_RE = re.compile(r"(cc[- ]?by(?:[- ]?sa)?|cc0|cc[- ]?zero|public\s*domain|\bpd(?:-[\w-]+)?\b|gfdl)", re.I)
DISALLOWED_LICENSE_RE = re.compile(
    r"(\bnc\b|-nc\b|\bnd\b|-nd\b|non[- ]?commercial|no[- ]?derivatives|fair\s*use|copyrighted|all\s*rights\s*reserved)",
    re.I,
)


def _strip_html(raw):
    if not raw:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", html.unescape(str(raw)))
    return re.sub(r"\s+", " ", cleaned).strip()


def _http_get(url, timeout=15, expect_json=True):
    last_err = None
    for attempt in range(4):
        req = urllib.request.Request(url, headers={"User-Agent": HTTP_USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                if expect_json:
                    return json.loads(raw.decode("utf-8"))
                return raw, resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code in (429, 502, 503, 504) and attempt < 3:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                try:
                    delay = min(float(retry_after), 8.0) if retry_after else 2.0 * (attempt + 1)
                except ValueError:
                    delay = 2.0 * (attempt + 1)
                time.sleep(delay)
                continue
            raise OSError(f"HTTP {exc.code} 访问失败：{url}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            last_err = exc
            if attempt < 3:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise OSError(f"网络请求失败：{exc}") from exc
    raise OSError(f"网络请求重试失败：{last_err}")


def _is_valid_bitmap_bytes(data):
    if not data or len(data) < 5000:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def _is_safe_license(license_text):
    text = (license_text or "").strip()
    if not text:
        return False
    if DISALLOWED_LICENSE_RE.search(text):
        return False
    return bool(SAFE_LICENSE_RE.search(text))


def _split_queries(raw_queries):
    out = []
    items = raw_queries if isinstance(raw_queries, list) else [raw_queries]
    for item in items:
        for part in re.split(r"[,，|;；]+", str(item)):
            part = part.strip()
            if part and part not in out:
                out.append(part)
    return out


def _score_commons_page(page, min_width, query=""):
    title = page.get("title", "")
    norm_title = title.replace(" ", "_")
    if not title or BAD_PHOTO_TITLE_RE.search(norm_title):
        return None
    infos = page.get("imageinfo") or []
    if not infos:
        return None
    info = infos[0]
    mime = (info.get("mime") or "").lower()
    if mime not in {"image/jpeg", "image/png", "image/webp"}:
        return None
    width = int(info.get("width") or 0)
    height = int(info.get("height") or 0)
    if width < min_width or height < 280:
        return None
    ratio = width / max(height, 1)
    if ratio < 0.65 or ratio > 3.5:
        return None
    meta = info.get("extmetadata") or {}
    lic = _strip_html((meta.get("LicenseShortName") or {}).get("value") or (meta.get("License") or {}).get("value"))
    if not _is_safe_license(lic):
        return None
    dl_url = info.get("thumburl") or info.get("url")
    if not dl_url:
        return None
    author = _strip_html((meta.get("Artist") or {}).get("value")) or "Wikimedia Commons 贡献者"
    date_taken = _strip_html((meta.get("DateTimeOriginal") or {}).get("value") or (meta.get("DateTime") or {}).get("value"))
    score = 0
    if mime == "image/jpeg":
        score += 20
    if width >= height:
        score += 30
    else:
        score -= 25
    if width >= 1000:
        score += 15
    if "cc0" in lic.lower() or "public domain" in lic.lower():
        score += 10
    low_title = title.lower()
    low_q = (query or "").lower()
    if re.search(r"\b(metro|subway|sta)\b", low_title) and not re.search(r"(地铁|metro|subway|station)", low_q):
        score -= 40
    if re.search(r"(platform|station_hall)", low_title) and not re.search(r"(站|station|metro)", low_q):
        score -= 35
    for tok in re.findall(r"[a-z0-9]{3,}|[\u4e00-\u9fff]{2,}", low_q):
        if tok in low_title:
            score += 12
    return {
        "score": score,
        "title": title,
        "download_url": dl_url,
        "source_url": info.get("descriptionurl") or dl_url,
        "width": info.get("thumbwidth") or width,
        "height": info.get("thumbheight") or height,
        "mime": mime,
        "license": lic,
        "author": author[:120],
        "date": date_taken[:32],
    }


def _search_commons_candidates(query, thumb_width, min_width):
    params = urllib.parse.urlencode(
        {
            "action": "query",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrlimit": "12",
            "gsrsearch": query,
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": str(thumb_width),
            "format": "json",
        }
    )
    data = _http_get(f"https://commons.wikimedia.org/w/api.php?{params}")
    pages = ((data.get("query") or {}).get("pages") or {}).values()
    ranked = []
    for page in pages:
        cand = _score_commons_page(page, min_width, query)
        if cand:
            ranked.append(cand)
    ranked.sort(key=lambda item: item["score"], reverse=True)
    return ranked


def _fetch_commons_imageinfo(titles, query, thumb_width, min_width, bonus=0):
    if not titles:
        return []
    info_params = urllib.parse.urlencode(
        {
            "action": "query",
            "titles": "|".join(titles[:5]),
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": str(thumb_width),
            "format": "json",
        }
    )
    info_data = _http_get(f"https://commons.wikimedia.org/w/api.php?{info_params}")
    c_pages = ((info_data.get("query") or {}).get("pages") or {}).values()
    ranked = []
    for page in c_pages:
        cand = _score_commons_page(page, min_width, query)
        if cand:
            cand["score"] += bonus
            ranked.append(cand)
    ranked.sort(key=lambda item: item["score"], reverse=True)
    return ranked


def _search_wiki_exact_pageimage(query, thumb_width, min_width):
    host = "zh.wikipedia.org" if re.search(r"[\u4e00-\u9fff]", query) else "en.wikipedia.org"
    params = urllib.parse.urlencode(
        {
            "action": "query",
            "titles": query,
            "redirects": "1",
            "prop": "pageimages",
            "piprop": "name",
            "format": "json",
        }
    )
    data = _http_get(f"https://{host}/w/api.php?{params}")
    pages = ((data.get("query") or {}).get("pages") or {}).values()
    titles = []
    for page in pages:
        pi = page.get("pageimage")
        if pi and not BAD_PHOTO_TITLE_RE.search(pi.replace(" ", "_")):
            titles.append(f"File:{pi}")
    return _fetch_commons_imageinfo(titles, query, thumb_width, min_width, bonus=50)


def _search_zhwiki_pageimage_candidates(query, thumb_width, min_width):
    params = urllib.parse.urlencode(
        {
            "action": "query",
            "generator": "search",
            "gsrsearch": query,
            "gsrlimit": "5",
            "prop": "pageimages",
            "piprop": "name",
            "format": "json",
        }
    )
    data = _http_get(f"https://zh.wikipedia.org/w/api.php?{params}")
    pages = ((data.get("query") or {}).get("pages") or {}).values()
    titles = []
    for page in sorted(pages, key=lambda p: p.get("index", 999)):
        page_title = page.get("title") or ""
        pi = page.get("pageimage")
        if pi and _title_matches_query(page_title, query, "") and not BAD_PHOTO_TITLE_RE.search(pi.replace(" ", "_")):
            titles.append(f"File:{pi}")
    return _fetch_commons_imageinfo(titles, query, thumb_width, min_width, bonus=20)


def _write_bitmap_to_path(raw_bytes, fmt, out_path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ext = out_path.suffix.lower()
    if ext in {".jpg", ".jpeg"} and fmt != "jpeg" and shutil.which("sips"):
        with tempfile.NamedTemporaryFile(suffix=f".{fmt}", delete=False) as tmp:
            tmp.write(raw_bytes)
            tmp_path = Path(tmp.name)
        try:
            proc = subprocess.run(
                ["sips", "-s", "format", "jpeg", str(tmp_path), "--out", str(out_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode == 0 and out_path.exists() and out_path.stat().st_size >= 5000:
                return "jpeg"
        finally:
            tmp_path.unlink(missing_ok=True)
    out_path.write_bytes(raw_bytes)
    return fmt


def _append_credit_record(credits_path, record):
    p = Path(credits_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    items = []
    if p.exists():
        try:
            existing = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(existing, dict) and isinstance(existing.get("items"), list):
                items = existing["items"]
            elif isinstance(existing, list):
                items = existing
        except json.JSONDecodeError:
            items = []
    items = [it for it in items if it.get("file") != record["file"]]
    items.append(record)
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "count": len(items),
        "items": items,
    }
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def cmd_fetch_photo(args):
    queries = _split_queries(args.queries)
    if not queries:
        raise ValueError("必须提供至少一个图片搜索关键词（--queries）。")
    out_path = Path(args.output)
    for idx, query in enumerate(queries):
        if idx > 0:
            time.sleep(0.35)
        search_tiers = [_search_wiki_exact_pageimage]
        if re.search(r"[\u4e00-\u9fff]", query):
            search_tiers.append(_search_zhwiki_pageimage_candidates)
        search_tiers.append(_search_commons_candidates)

        seen_titles = set()
        for tier_fn in search_tiers:
            try:
                candidates = tier_fn(query, args.width, args.min_width)
            except OSError:
                time.sleep(1.2)
                candidates = []
            for cand in candidates[:5]:
                if cand["title"] in seen_titles:
                    continue
                seen_titles.add(cand["title"])
                try:
                    raw_bytes, _ctype = _http_get(cand["download_url"], timeout=20, expect_json=False)
                except OSError:
                    continue
                fmt = _is_valid_bitmap_bytes(raw_bytes)
                if not fmt:
                    continue
                final_fmt = _write_bitmap_to_path(raw_bytes, fmt, out_path)
                record = {
                    "downloaded": True,
                    "file": str(out_path),
                    "filename": out_path.name,
                    "format": final_fmt,
                    "bytes": out_path.stat().st_size,
                    "width": cand["width"],
                    "height": cand["height"],
                    "title": cand["title"],
                    "license": cand["license"],
                    "author": cand["author"],
                    "date": cand["date"],
                    "source_url": cand["source_url"],
                    "download_url": cand["download_url"],
                    "query": query,
                    "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                }
                if args.credits_file:
                    _append_credit_record(args.credits_file, record)
                return record
    return {
        "downloaded": False,
        "file": str(out_path),
        "queries": queries,
        "reason": "未检出符合免授权实景标准的位图，可改换关键词或改用 landmark-svg 兜底。",
    }


def _title_matches_query(title, raw_query, city):
    t = re.sub(r"[\s·•\-—()（）]+", "", title).lower()
    q = re.sub(r"[\s·•\-—()（）]+", "", raw_query).lower()
    if city:
        c = re.sub(r"[\s·•\-—()（）]+", "", city).lower()
        q_core = q.replace(c, "") or q
    else:
        q_core = q
    if q_core in t or t in q:
        return True
    q_stripped = re.sub(r"(公园|景区|风景区|博物馆|纪念馆|酒店|宾馆|饭店|国际机场|机场|火车站|地铁站)$", "", q_core) or q_core
    if len(q_stripped) >= 2 and q_stripped in t:
        return True
    if len(q_stripped) >= 2:
        bigrams = {q_stripped[i:i + 2] for i in range(len(q_stripped) - 1)}
        hits = sum(1 for bg in bigrams if bg in t)
        if bigrams and hits / len(bigrams) >= 0.5:
            return True
    return False


def _geocode_zhwiki(search_terms, raw_query, city):
    fallback = None
    for term in search_terms:
        params = urllib.parse.urlencode(
            {
                "action": "query",
                "generator": "search",
                "gsrsearch": term,
                "gsrlimit": "6",
                "prop": "coordinates",
                "format": "json",
            }
        )
        try:
            data = _http_get(f"https://zh.wikipedia.org/w/api.php?{params}")
        except OSError:
            break
        pages = ((data.get("query") or {}).get("pages") or {}).values()
        for page in sorted(pages, key=lambda p: p.get("index", 999)):
            coords = page.get("coordinates") or []
            if not coords:
                continue
            c = coords[0]
            title = page.get("title") or term
            cand = {
                "matched_name": title,
                "source": "zh.wikipedia",
                "wgs84_lon": float(c["lon"]),
                "wgs84_lat": float(c["lat"]),
            }
            if _title_matches_query(title, raw_query, city):
                return cand, None
            if fallback is None:
                cand_fb = dict(cand)
                cand_fb["source"] = "zh.wikipedia-fallback"
                fallback = cand_fb
    return None, fallback


def _geocode_nominatim(search_terms, intl):
    for term in search_terms:
        query_dict = {
            "q": term,
            "format": "jsonv2",
            "limit": "5",
            "accept-language": "zh-CN",
        }
        if not intl and re.search(r"[\u4e00-\u9fff]", term):
            query_dict["countrycodes"] = "cn"
        params = urllib.parse.urlencode(query_dict)
        rows = _http_get(f"https://nominatim.openstreetmap.org/search?{params}")
        if isinstance(rows, list) and rows:
            first = rows[0]
            return {
                "matched_name": first.get("display_name") or term,
                "source": "nominatim",
                "wgs84_lon": float(first["lon"]),
                "wgs84_lat": float(first["lat"]),
            }
    return None


def cmd_geocode(args):
    raw_query = args.query.strip()
    city = (args.city or "").strip()
    terms = []
    if city and city not in raw_query:
        terms.append(f"{city} {raw_query}")
    terms.append(raw_query)

    hit, zhwiki_fallback = _geocode_zhwiki(terms, raw_query, city)
    if not hit:
        hit = _geocode_nominatim(terms, args.intl) or zhwiki_fallback
    if not hit:
        return {"found": False, "query": raw_query, "city": city}

    w_lon, w_lat = hit["wgs84_lon"], hit["wgs84_lat"]
    if args.intl:
        out_lon, out_lat = w_lon, w_lat
        coord_type = "wgs84"
    else:
        out_lon, out_lat = wgs84_to_gcj02(w_lon, w_lat)
        coord_type = "gcj02"

    label = sanitize_amap_name(args.name or raw_query)
    coord_str = f"{out_lon:.6f},{out_lat:.6f}"
    amap_coord_flag = "wgs84" if args.intl else "gaode"
    q_label = urllib.parse.quote(label)
    amap_url = (
        f"https://uri.amap.com/marker?position={coord_str}"
        f"&name={q_label}&coordinate={amap_coord_flag}&callnative=1&src=travel-assistant"
    )
    return {
        "found": True,
        "query": raw_query,
        "city": city,
        "matched_name": hit["matched_name"],
        "source": hit["source"],
        "wgs84": {"lon": round(w_lon, 6), "lat": round(w_lat, 6)},
        "gcj02": None if args.intl else {"lon": round(out_lon, 6), "lat": round(out_lat, 6)},
        "coord": coord_str,
        "coord_type": coord_type,
        "amap_url": amap_url,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    amap = sub.add_parser("amap-url", help="Generate Amap URI links for marker/search or navigation")
    amap.add_argument("--kind", choices=["point", "nav"], required=True)
    amap.add_argument("--coord", help="lon,lat for point mode")
    amap.add_argument("--name", help="Place name")
    amap.add_argument("--keyword", help="Search keyword fallback")
    amap.add_argument("--city", help="City name or adcode")
    amap.add_argument("--from-coord", help="Origin lon,lat")
    amap.add_argument("--to-coord", help="Destination lon,lat")
    amap.add_argument("--from-name", help="Origin name")
    amap.add_argument("--to-name", help="Destination name")
    amap.add_argument("--mode", choices=["walk", "car", "bus", "ride"], default="car")
    amap.add_argument("--policy", type=int, default=0)
    amap.add_argument("--coord-type", choices=["gcj02", "wgs84"], default="gcj02")

    flight = sub.add_parser("flight-links", help="Generate Ctrip direct & airline official booking links")
    flight.add_argument("--from", dest="from_loc", required=True, help="Departure city or 3-letter IATA code")
    flight.add_argument("--to", dest="to_loc", required=True, help="Arrival city or 3-letter IATA code")
    flight.add_argument("--date", default="", help="YYYY-MM-DD or omit/undecided when date is not fixed")
    flight.add_argument("--airline", default="", help="Airline code or name, comma-separated")
    flight.add_argument("--adults", type=int, default=1)
    flight.add_argument("--children", type=int, default=0)
    flight.add_argument("--infants", type=int, default=0)
    flight.add_argument("--intl", action="store_true")

    lm = sub.add_parser("landmark-svg", help="Generate offline fallback SVG landmark card")
    lm.add_argument("--output", required=True)
    lm.add_argument("--category", choices=list(CATEGORY_META.keys()), default="scenic")
    lm.add_argument("--name", required=True)
    lm.add_argument("--address", required=True)
    lm.add_argument("--city", default="")
    lm.add_argument("--note", default="专属地标卡 · 实景待补")

    rt = sub.add_parser("route-svg", help="Generate inline or file offline SVG segment route map")
    rt.add_argument("--from-name", required=True)
    rt.add_argument("--to-name", required=True)
    rt.add_argument("--mode", choices=["walk", "car", "bus", "ride"], default="car")
    rt.add_argument("--distance", required=True)
    rt.add_argument("--duration", required=True)
    rt.add_argument("--hint", required=True)
    rt.add_argument("--direction", default="")
    rt.add_argument("--from-coord", default="")
    rt.add_argument("--to-coord", default="")
    rt.add_argument("--coord-type", choices=["gcj02", "wgs84"], default="gcj02")
    rt.add_argument("--output", default="")

    fp = sub.add_parser("fetch-photo", help="Search Wikimedia Commons / zhwiki and download free-license real photo")
    fp.add_argument("--queries", nargs="+", required=True, help="Search keywords (comma or space separated)")
    fp.add_argument("--output", required=True, help="Target image path (e.g. images/panda-base.jpg)")
    fp.add_argument("--credits-file", default="", help="Optional JSON file to record photo license & attribution")
    fp.add_argument("--width", type=int, default=1280, help="Requested thumbnail width")
    fp.add_argument("--min-width", type=int, default=500, help="Minimum acceptable image width")

    geo = sub.add_parser("geocode", help="Geocode place via zhwiki / Nominatim and convert WGS84->GCJ-02 for Amap")
    geo.add_argument("--query", required=True, help="Place name or address")
    geo.add_argument("--city", default="", help="City name to improve accuracy")
    geo.add_argument("--name", default="", help="Optional clean label for Amap link")
    geo.add_argument("--intl", action="store_true", help="Skip GCJ-02 conversion for outside mainland China")

    args = parser.parse_args()
    try:
        if args.command == "amap-url":
            res = cmd_amap_url(args)
        elif args.command == "flight-links":
            res = cmd_flight_links(args)
        elif args.command == "landmark-svg":
            res = cmd_landmark_svg(args)
        elif args.command == "fetch-photo":
            res = cmd_fetch_photo(args)
        elif args.command == "geocode":
            res = cmd_geocode(args)
        else:
            res = cmd_route_svg(args)
            if isinstance(res, str):
                print(res)
                return 0
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
