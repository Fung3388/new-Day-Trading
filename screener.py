import json
from datetime import datetime

def calc_limit_up(price):
    """依台股升降單位計算隔日漲停價（+10% 無條件捨去至 tick）"""
    raw = price * 1.10
    if raw < 10: tick = 0.01
    elif raw < 50: tick = 0.05
    elif raw < 100: tick = 0.1
    elif raw < 500: tick = 0.5
    elif raw < 1000: tick = 1.0
    else: tick = 5.0
    return round((int(raw / tick)) * tick, 2)

def format_stock_for_dashboard(row, market_type):
    # 假設你的 row 包含以下欄位，請依你 screener.py 的實際欄位名稱微調
    close = float(row["close"])
    high = float(row["high"])
    low = float(row["low"])
    open_p = float(row["open"])
    prev_close = float(row.get("prev_close", open_p))
    vol_lots = int(row["volume_lots"])  # 成交張數

    mid = round((high + low) / 2, 2)
    return {
        "code": str(row["code"]),
        "name": str(row["name"]),
        "market": market_type,  # "TWSE" 或 "TPEx"
        "close": close,
        "change_pct": round(float(row.get("change_pct", 0)), 2),
        "volume_lots": vol_lots,
        "limit_up": calc_limit_up(close),
        "resistance": high if high > close else round(close * 1.03, 2),
        "mid": mid,           # 強弱分界（高低點中值）
        "support": low if low < mid else prev_close,
        "note": row.get("note", "量增價漲突破")
    }

# 在 screener.py 最後整理出上市 top 5 與上櫃 top 5
dashboard_payload = {
    "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    "data_date": latest_trade_date,  # 你抓到的盤後資料日期，例如 "2026-12-21"
    "stocks": (
        [format_stock_for_dashboard(r, "TWSE") for r in twse_top5] +
        [format_stock_for_dashboard(r, "TPEx") for r in tpex_top5]
    )
}

with open("dashboard_data.json", "w", encoding="utf-8") as f:
    json.dump(dashboard_payload, f, ensure_ascii=False, indent=2)

print("已成功輸出 dashboard_data.json")
