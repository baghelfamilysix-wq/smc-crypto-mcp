# SMC Crypto MCP Server for Claude

Read-only Python MCP server. It fetches public Binance Spot candles and exposes:
- `analyze_smc(symbol, interval, limit)`
- `scan_watchlist(interval)`
- `get_market_price(symbol)`

SMC concepts are approximated with transparent rules (fractal swing highs/lows, break-of-structure checks, equal-high/low liquidity candidates, 3-candle FVGs, displacement-based potential OBs, and 50% premium/discount). This is an analytical aid, not a validated trading system. No order placement or exchange credentials are included.

## Requirements
- Python 3.10+
- `uv` package manager
- Claude Desktop on macOS/Windows/Linux, or Claude Code

## Run locally
From this folder:

```bash
uv sync
uv run server.py
```

The MCP server uses stdio; close it with Ctrl+C when testing in a terminal.

## Connect to Claude Desktop
The official MCP Python SDK can install the server into Claude Desktop:

```bash
uv run mcp install server.py
```

Then fully quit and reopen Claude Desktop. The SDK writes the correct absolute paths into Claude's config. If that command is unavailable, use the manual config below.

Claude Desktop config locations:
- Windows: `%APPDATA%\Claude\claude_desktop_config.json`
- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
- Linux: `~/.config/Claude/claude_desktop_config.json`

Example manual entry (replace paths with the absolute path to `uv` and `server.py`):

```json
{
  "mcpServers": {
    "smc-crypto": {
      "command": "/ABSOLUTE/PATH/TO/uv",
      "args": ["run", "--directory", "/ABSOLUTE/PATH/TO/smc_crypto_mcp", "server.py"]
    }
  }
}
```

Keep any existing `mcpServers` entries; merge this entry rather than overwriting your other servers.

## Claude Code
```bash
claude mcp add smc-crypto -- uv run --directory /ABSOLUTE/PATH/TO/smc_crypto_mcp server.py
```
Inside Claude Code, run `/mcp` to check the connection.

## Example prompts in Claude
- "Scan my watchlist on 15m and summarize the SMC structure."
- "Analyze BTCUSDT on 5m and 1h. Identify liquidity, BOS/CHoCH context, OBs and FVGs."
- "Compare ETHUSDT and SOLUSDT on 15m. Give conditional bullish and bearish scenarios."

## Notes and limitations
- Public Binance Spot API only; no API key required.
- Symbols must be Binance USDT spot pairs, such as BTCUSDT.
- Supported intervals: 5m, 15m, 1h, 4h, 1d.
- CHoCH is not asserted from a single close alone; ask Claude to inspect the swing sequence and explain whether a reversal is confirmed.
- OB/FVG/liquidity labels are heuristic candidates. Always validate on a chart and account for fees, slippage, volatility, and news.
- No trade execution, leverage, portfolio access, or financial advice.
