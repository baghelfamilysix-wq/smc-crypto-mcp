import os
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

APP_NAME = "SMC Crypto MCP"
BINANCE_BASE = "https://api.binance.com"
PORT = int(os.getenv("PORT", "8000"))

mcp = FastMCP(
    APP_NAME,
    host="0.0.0.0",
    port=PORT,
    stateless_http=True,
)

WATCHLIST = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "BNBUSDT"]
ALLOWED_INTERVALS = {"5m", "15m", "1h", "4h", "1d"}


async def _get_json(path: str, params: dict[str, Any]) -> Any:
    async with httpx.AsyncClient(base_url=BINANCE_BASE, timeout=20.0) as client:
        response = await client.get(path, params=params)
        response.raise_for_status()
        return response.json()


async def _klines(symbol: str, interval: str, limit: int) -> list[list[Any]]:
    symbol = symbol.upper().strip()
    if not symbol.endswith("USDT") or not symbol[:-4].isalnum():
        raise ValueError("Use a Binance USDT spot symbol, for example BTCUSDT.")
    if interval not in ALLOWED_INTERVALS:
        raise ValueError(f"Interval must be one of: {', '.join(sorted(ALLOWED_INTERVALS))}.")
    limit = max(50, min(int(limit), 500))
    return await _get_json("/api/v3/klines", {"symbol": symbol, "interval": interval, "limit": limit})


def _analyze(rows: list[list[Any]], symbol: str, interval: str) -> dict[str, Any]:
    candles = []
    for r in rows:
        candles.append({
            "time": int(r[0]),
            "open": float(r[1]),
            "high": float(r[2]),
            "low": float(r[3]),
            "close": float(r[4]),
            "volume": float(r[5]),
        })

    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]
    closes = [c["close"] for c in candles]
    last = candles[-1]
    swing_highs, swing_lows = [], []

    # Simple 5-candle fractal pivots (two candles on either side).
    for i in range(2, len(candles) - 2):
        if highs[i] > max(highs[i-2:i] + highs[i+1:i+3]):
            swing_highs.append((i, highs[i]))
        if lows[i] < min(lows[i-2:i] + lows[i+1:i+3]):
            swing_lows.append((i, lows[i]))

    latest_sh = swing_highs[-1][1] if swing_highs else None
    latest_sl = swing_lows[-1][1] if swing_lows else None

    bos = "No confirmed close beyond latest detected swing"
    if latest_sh is not None and last["close"] > latest_sh:
        bos = "Bullish BOS candidate: latest close above detected swing high"
    elif latest_sl is not None and last["close"] < latest_sl:
        bos = "Bearish BOS candidate: latest close below detected swing low"

    # Equal highs/lows candidates: nearby pivots within 0.15%.
    eq_highs, eq_lows = [], []
    for pivots, target in ((swing_highs, eq_highs), (swing_lows, eq_lows)):
        for j in range(1, len(pivots)):
            p1, p2 = pivots[j-1][1], pivots[j][1]
            if abs(p1 - p2) / max(abs(p1), abs(p2), 1e-12) <= 0.0015:
                target.append(round((p1 + p2) / 2, 8))

    # Three-candle fair value gap candidates.
    fvgs = []
    for i in range(2, len(candles)):
        a, c = candles[i-2], candles[i]
        if c["low"] > a["high"]:
            fvgs.append({"type": "bullish", "low": a["high"], "high": c["low"], "candle": i})
        elif c["high"] < a["low"]:
            fvgs.append({"type": "bearish", "low": c["high"], "high": a["low"], "candle": i})

    # Potential order blocks: candle before a large body candle, not institutional confirmation.
    obs = []
    for i in range(1, len(candles)):
        cur, prev = candles[i], candles[i-1]
        body = abs(cur["close"] - cur["open"])
        recent_bodies = [abs(x["close"] - x["open"]) for x in candles[max(0, i-10):i]]
        avg_body = sum(recent_bodies) / len(recent_bodies) if recent_bodies else 0
        if avg_body and body >= 1.8 * avg_body:
            if cur["close"] > cur["open"] and prev["close"] < prev["open"]:
                obs.append({"type": "potential bullish OB", "low": prev["low"], "high": prev["high"]})
            elif cur["close"] < cur["open"] and prev["close"] > prev["open"]:
                obs.append({"type": "potential bearish OB", "low": prev["low"], "high": prev["high"]})

    lookback_high, lookback_low = max(highs[-50:]), min(lows[-50:])
    midpoint = (lookback_high + lookback_low) / 2
    zone = "discount" if last["close"] < midpoint else "premium" if last["close"] > midpoint else "equilibrium"

    # Heuristic CHoCH: close breaks the most recent opposite-side pivot.
    choch = "No clear CHoCH candidate"
    if latest_sh is not None and latest_sl is not None:
        if closes[-2] < latest_sl and last["close"] > latest_sl:
            choch = "Bullish CHoCH candidate"
        elif closes[-2] > latest_sh and last["close"] < latest_sh:
            choch = "Bearish CHoCH candidate"

    return {
        "symbol": symbol,
        "interval": interval,
        "last_price": last["close"],
        "bias_context": zone,
        "bos": bos,
        "choch": choch,
        "latest_swing_high": latest_sh,
        "latest_swing_low": latest_sl,
        "equal_high_liquidity_candidates": eq_highs[-5:],
        "equal_low_liquidity_candidates": eq_lows[-5:],
        "recent_fvg_candidates": fvgs[-5:],
        "recent_potential_order_blocks": obs[-5:],
        "range_50_candle_high": lookback_high,
        "range_50_candle_low": lookback_low,
        "range_midpoint": midpoint,
        "signal_note": "Analytical candidates only; not a validated trading signal. Confirm structure, risk, and execution independently.",
    }


@mcp.tool()
async def analyze_smc(symbol: str = "BTCUSDT", interval: str = "15m", limit: int = 200) -> dict[str, Any]:
    """Analyze Binance spot candles for heuristic SMC structure, liquidity, FVG and potential OB candidates."""
    rows = await _klines(symbol, interval, limit)
    return _analyze(rows, symbol.upper().strip(), interval)


@mcp.tool()
async def scan_watchlist(interval: str = "15m") -> list[dict[str, Any]]:
    """Scan BTC, ETH, SOL, XRP, DOGE and BNB USDT spot pairs for basic SMC context."""
    results = []
    for symbol in WATCHLIST:
        try:
            rows = await _klines(symbol, interval, 120)
            a = _analyze(rows, symbol, interval)
            results.append({
                "symbol": symbol,
                "last_price": a["last_price"],
                "bias_context": a["bias_context"],
                "bos": a["bos"],
                "choch": a["choch"],
            })
        except Exception as exc:
            results.append({"symbol": symbol, "error": str(exc)})
    return results


@mcp.tool()
async def get_market_price(symbol: str = "BTCUSDT") -> dict[str, Any]:
    """Get the latest Binance spot price for a USDT trading pair."""
    symbol = symbol.upper().strip()
    if not symbol.endswith("USDT") or not symbol[:-4].isalnum():
        raise ValueError("Use a Binance USDT spot symbol, for example BTCUSDT.")
    data = await _get_json("/api/v3/ticker/price", {"symbol": symbol})
    return {"symbol": data["symbol"], "price": float(data["price"]), "source": "Binance Spot public API"}


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
