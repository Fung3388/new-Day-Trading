import json
import math
from datetime import datetime
import requests

# 過濾門檻：排除過低流動性標的（單位：張）
MIN_VOLUME_LOTS = 2000
TOP_N = 5

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; TWStockScreener/1.0)"
}


def to_float(val, default=0.0):
    """安全轉成浮點數，去除逗號與非數字字元"""
    if val is None:
        return default
    s = str(val).replace(",", "").replace("+", "").replace(" ", "").strip()
    if s in ("", "--", "---", "X", "除息", "除權"):
        return default
    try:
        return float(s)
    except ValueError:
        return default


def to_int(val, default=0):
    return int(round(to_float(val, default)))


def calc_limit_up(price):
    """依台股升降單位（tick）計算隔日漲停價（+10% 無條件捨去至 tick）"""
    if price <= 0:
        return 0.0
    raw = price * 1.10
    if raw < 10:
        tick = 0.01
    elif raw < 50:
        tick = 0.05
    elif raw < 100:
        tick = 0.1
    elif raw < 500:
        tick = 0.5
    elif raw < 1000:
        tick = 1.0
    else:
        tick = 5.0
    return round(math.floor(raw / tick + 1e-9) * tick, 2)


def is_common_stock(code):
    """僅保留台股一般上市櫃普通股（4 碼數字、排除 00 開頭 ETF）"""
    code = str(code).strip()
    return len(code) == 4 and code.isdigit() and not code.startswith("00")


def fetch_twse():
    """抓取證交所 OpenAPI 每日個股收盤行情 (STOCK_DAY_ALL)"""
    url = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    rows = resp.json()

    results = []
    data_date = ""
    for r in rows:
        code = str(r.get("Code", "")).strip()
        if not is_common_stock(code):
            continue

        if not data_date and r.get("Date"):
            data_date = str(r.get("Date")).strip()

        close_p = to_float(r.get("ClosingPrice"))
        change_val = to_float(r.get("Change"))
        open_p = to_float(r.get("OpeningPrice"), close_p)
        high_p = to_float(r.get("HighestPrice"), close_p)
        low_p = to_float(r.get("LowestPrice"), close_p)
        vol_shares = to_int(r.get("TradeVolume"))
        vol_lots = vol_shares // 1000

        if close_p <= 0 or vol_lots < MIN_VOLUME_LOTS:
            continue

        prev_close = close_p - change_val
        if prev_close <= 0:
            continue
        change_pct = (change_val / prev_close) * 100

        # 篩選條件：收紅上漲且量能充沛
        if change_pct > 0:
            results.append({
                "code": code,
                "name": str(r.get("Name", "")).strip(),
                "market": "TWSE",
                "close": round(close_p, 2),
                "change_pct": round(change_pct, 2),
                "volume_lots": vol_lots,
                "high": high_p,
                "low": low_p,
                "prev_close": round(prev_close, 2),
            })

    # 排序邏輯：優先挑選漲幅強勢且成交量大的標的
    results.sort(key=lambda x: (x["change_pct"] >= 9.0, x["volume_lots"], x["change_pct"]), reverse=True)
    return results[:TOP_N], data_date


def fetch_tpex():
    """抓取櫃買中心 OpenAPI 每日個股收盤行情 (tpex_mainboard_daily_close_quotes)"""
    url = "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes"
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    rows = resp.json()

    results = []
    data_date = ""
    for r in rows:
        code = str(r.get("SecuritiesCompanyCode", "")).strip()
        if not is_common_stock(code):
            continue

        if not data_date and r.get("Date"):
            data_date = str(r.get("Date")).strip()

        close_p = to_float(r.get("Close"))
        change_val = to_float(r.get("Change"))
        open_p = to_float(r.get("Open"), close_p)
        high_p = to_float(r.get("High"), close_p)
        low_p = to_float(r.get("Low"), close_p)
        vol_shares = to_int(r.get("TradingShares"))
        vol_lots = vol_shares // 1000

        if close_p <= 0 or vol_lots < MIN_VOLUME_LOTS:
            continue

        prev_close = close_p - change_val
        if prev_close <= 0:
            continue
        change_pct = (change_val / prev_close) * 100

        if change_pct > 0:
            results.append({
                "code": code,
                "name": str(r.get("CompanyName", "")).strip(),
                "market": "TPEx",
                "close": round(close_p, 2),
                "change_pct": round(change_pct, 2),
                "volume_lots": vol_lots,
                "high": high_p,
                "low": low_p,
                "prev_close": round(prev_close, 2),
            })

    results.sort(key=lambda x: (x["change_pct"] >= 9.0, x["volume_lots"], x["change_pct"]), reverse=True)
    return results[:TOP_N], data_date


def format_for_dashboard(item):
    """轉成 index.html 所需的標準 JSON 欄位"""
    close_p = item["close"]
    high_p = item["high"]
    low_p = item["low"]
    prev_close = item["prev_close"]

    mid = round((high_p + low_p) / 2, 2)
    # 壓力價：若前日高點高於收盤則取前日高點，否則取收盤價上緣約 +3%
    resistance = round(high_p if high_p > close_p else close_p * 1.03, 2)
    # 支撐價：優先取前日低點，若低點高於中值則退回前日平盤
    support = round(low_p if low_p < mid else prev_close, 2)
    limit_up = calc_limit_up(close_p)

    note = f"量能 {item['volume_lots']:,} 張｜前日漲幅 +{item['change_pct']:.2f}%"
    if item["change_pct"] >= 9.5:
        note = "強勢漲停指標｜" + note

    return {
        "code": item["code"],
        "name": item["name"],
        "market": item["market"],
        "close": close_p,
        "change_pct": item["change_pct"],
        "volume_lots": item["volume_lots"],
        "limit_up": limit_up,
        "resistance": resistance,
        "mid": mid,
        "support": support,
        "note": note,
    }


def main():
    print("開始抓取 TWSE 與 TPEx 盤後資料...")
    twse_top5, twse_date = fetch_twse()
    tpex_top5, tpex_date = fetch_tpex()

    all_stocks = [format_for_dashboard(x) for x in twse_top5 + tpex_top5]
    raw_date = twse_date or tpex_date or datetime.now().strftime("%Y-%m-%d")

    payload = {
        "data_date": raw_date,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "stocks": all_stocks,
    }

    with open("dashboard_data.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"完成！已篩選上市 {len(twse_top5)} 檔 + 上櫃 {len(tpex_top5)} 檔，並寫入 dashboard_data.json")


if __name__ == "__main__":
    main()
