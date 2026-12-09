from __future__ import annotations

import json
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

BINANCE_BASE = "https://api.binance.com"
DEFAULT_SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "BNBUSDT"]
ALLOWED_INTERVALS = {"5m", "15m", "1h", "4h", "1d"}

mcp = FastMCP("SMC Crypto Analyst")

async def fetch_klines(symbol: str, interval: str, limit: int = 200) -> list[list[Any]]:
    symbol = symbol.upper()
    if interval not in ALLOWED_INTERVALS:
        raise ValueError(f"interval must be one of {sorted(ALLOWED_INTERVALS)}")
    if not symbol.endswith("USDT") or not symbol[:-4].isalnum():
        raise ValueError("Use a Binance USDT spot symbol, e.g. BTCUSDT")
    limit = max(50, min(int(limit), 500))
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(
            f"{BINANCE_BASE}/api/v3/klines",
            params={"symbol": symbol, "interval": interval, "limit": limit},
        )
        r.raise_for_status()
        data = r.json()
    if not isinstance(data, list) or not data:
        raise ValueError(f"No candles returned for {symbol}")
    return data

def candles_frame(raw: list[list[Any]]) -> list[dict[str, float]]:
    return [{
        "open_time": int(x[0]),
        "open": float(x[1]), "high": float(x[2]), "low": float(x[3]),
        "close": float(x[4]), "volume": float(x[5]),
    } for x in raw]

def analyze(c: list[dict[str, float]]) -> dict[str, Any]:
    # Simple, transparent fractal SMC heuristics; not a discretionary ICT model.
    n = len(c)
    highs, lows = [], []
    for i in range(2, n - 2):
        if all(c[i]["high"] > c[j]["high"] for j in (i-2, i-1, i+1, i+2)):
            highs.append((i, c[i]["high"]))
        if all(c[i]["low"] < c[j]["low"] for j in (i-2, i-1, i+1, i+2)):
            lows.append((i, c[i]["low"]))

    last = c[-1]
    prev_close = c[-2]["close"]
    recent_highs = [p for p in highs if p[0] >= n - 60]
    recent_lows = [p for p in lows if p[0] >= n - 60]
    sh = recent_highs[-1] if recent_highs else (None, None)
    sl = recent_lows[-1] if recent_lows else (None, None)

    structure = "range / unclear"
    if sh[1] is not None and last["close"] > sh[1]:
        structure = "bullish BOS (close above latest confirmed swing high)"
    elif sl[1] is not None and last["close"] < sl[1]:
        structure = "bearish BOS (close below latest confirmed swing low)"
    elif len(recent_highs) >= 2 and len(recent_lows) >= 2:
        if recent_highs[-1][1] > recent_highs[-2][1] and recent_lows[-1][1] > recent_lows[-2][1]:
            structure = "higher-high / higher-low structure"
        elif recent_highs[-1][1] < recent_highs[-2][1] and recent_lows[-1][1] < recent_lows[-2][1]:
            structure = "lower-high / lower-low structure"

    # Three-candle fair value gaps in the latest 30 candles.
    fvgs = []
    for i in range(max(2, n - 30), n):
        a, b = c[i-2], c[i]
        if b["low"] > a["high"]:
            fvgs.append({"type": "bullish FVG", "low": round(a["high"], 8), "high": round(b["low"], 8), "formed_at_index": i})
        if b["high"] < a["low"]:
            fvgs.append({"type": "bearish FVG", "low": round(b["high"], 8), "high": round(a["low"], 8), "formed_at_index": i})

    # Approximate order block: last opposite candle before a >1.5x average-body displacement.
    obs = []
    bodies = [abs(x["close"] - x["open"]) for x in c]
    avg_body = sum(bodies[-30:]) / max(1, len(bodies[-30:]))
    for i in range(max(1, n - 25), n - 1):
        nxt = c[i+1]
        body = abs(nxt["close"] - nxt["open"])
        if avg_body and body >= 1.5 * avg_body:
            if nxt["close"] > nxt["open"] and c[i]["close"] < c[i]["open"]:
                obs.append({"type": "potential bullish OB", "low": c[i]["low"], "high": c[i]["high"]})
            elif nxt["close"] < nxt["open"] and c[i]["close"] > c[i]["open"]:
                obs.append({"type": "potential bearish OB", "low": c[i]["low"], "high": c[i]["high"]})

    # Approximate equal-high/equal-low liquidity clusters.
    tol = last["close"] * 0.0015
    eq_highs, eq_lows = [], []
    for i, p in recent_highs:
        peers = [q for j, q in recent_highs if j != i and abs(q-p) <= tol]
        if peers:
            eq_highs.append(round(p, 8))
    for i, p in recent_lows:
        peers = [q for j, q in recent_lows if j != i and abs(q-p) <= tol]
        if peers:
            eq_lows.append(round(p, 8))

    # Premium/discount from recent confirmed swing range.
    range_hi = max([p for _, p in recent_highs], default=last["high"])
    range_lo = min([p for _, p in recent_lows], default=last["low"])
    midpoint = (range_hi + range_lo) / 2
    zone = "premium" if last["close"] > midpoint else "discount"

    return {
        "last_price": last["close"],
        "previous_close": prev_close,
        "structure": structure,
        "latest_confirmed_swing_high": sh[1],
        "latest_confirmed_swing_low": sl[1],
        "liquidity": {"equal_highs_BSL_candidates": sorted(set(eq_highs))[-5:],
                      "equal_lows_SSL_candidates": sorted(set(eq_lows))[-5:]},
        "fair_value_gaps": fvgs[-8:],
        "potential_order_blocks": obs[-8:],
        "premium_discount": {"recent_range_high": range_hi, "recent_range_low": range_lo,
                             "equilibrium_50_percent": midpoint, "current_zone": zone},
        "candle_time_utc_ms": last["open_time"],
        "method_note": "Rule-based approximations using confirmed 5-bar fractal swings, 3-candle gaps and displacement candles. Validate visually; these are not guaranteed institutional levels."
    }

@mcp.tool()
async def analyze_smc(symbol: str = "BTCUSDT", interval: str = "15m", limit: int = 200) -> str:
    """Analyze a Binance USDT spot market for SMC structure, liquidity, OB, FVG and premium/discount."""
    raw = await fetch_klines(symbol, interval, limit)
    candles = candles_frame(raw)
    result = analyze(candles)
    result.update({"symbol": symbol.upper(), "interval": interval, "source": "Binance public spot klines"})
    return json.dumps(result, indent=2)

@mcp.tool()
async def scan_watchlist(interval: str = "15m") -> str:
    """Scan BTC, ETH, SOL, XRP, DOGE and BNB USDT spot pairs for SMC structure."""
    results = []
    for symbol in DEFAULT_SYMBOLS:
        try:
            raw = await fetch_klines(symbol, interval, 200)
            a = analyze(candles_frame(raw))
            results.append({"symbol": symbol, "last_price": a["last_price"], "structure": a["structure"],
                            "zone": a["premium_discount"]["current_zone"],
                            "latest_fvgs": a["fair_value_gaps"][-2:]})
        except Exception as e:
            results.append({"symbol": symbol, "error": str(e)})
    return json.dumps({"interval": interval, "source": "Binance public spot klines", "markets": results}, indent=2)

@mcp.tool()
async def get_market_price(symbol: str = "BTCUSDT") -> str:
    """Get latest Binance USDT spot ticker price for one symbol."""
    symbol = symbol.upper()
    if not symbol.endswith("USDT") or not symbol[:-4].isalnum():
        raise ValueError("Use a Binance USDT spot symbol, e.g. BTCUSDT")
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(f"{BINANCE_BASE}/api/v3/ticker/price", params={"symbol": symbol})
        r.raise_for_status()
        return json.dumps({"source": "Binance public spot ticker", **r.json()}, indent=2)

if __name__ == "__main__":
    mcp.run()
