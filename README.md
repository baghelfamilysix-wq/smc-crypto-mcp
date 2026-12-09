# SMC Crypto MCP Server (Cloud / Claude)

A read-only MCP server using Binance public Spot market data. It exposes:
- `analyze_smc(symbol, interval, limit)`
- `scan_watchlist(interval)`
- `get_market_price(symbol)`

## Deploy on Render

1. Push these files to your GitHub repository root.
2. In Render, create **New → Web Service** and connect the GitHub repository.
3. Runtime: Python. Build command: `pip install .`. Start command: `python server.py`.
4. Deploy. The MCP endpoint is `https://YOUR-SERVICE.onrender.com/mcp`.
5. Connect that endpoint using a Claude environment/client that supports remote MCP servers over Streamable HTTP. Availability and setup depend on the Claude product and account.

This project listens on `0.0.0.0` and the `PORT` environment variable supplied by the host.

## Local run

```bash
pip install .
python server.py
```

The server uses Streamable HTTP at `http://localhost:8000/mcp`.

## Important limitations

- Public Binance Spot data only; no API keys, account access, or order placement.
- SMC labels are heuristic candidates based on simple fractal pivots, closes, equal highs/lows, three-candle FVGs and displacement candles.
- BOS/CHoCH/OB/FVG are not guaranteed institutional levels or validated trade signals.
- No automatic entry, stop-loss or take-profit recommendations are generated.
- Hosting free tiers may sleep, have usage limits, or change their terms.
