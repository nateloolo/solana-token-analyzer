# Solana Token Analyzer

A terminal-based dashboard for Solana tokens. Pulls liquidity, market cap, price trend, transaction flow, and rug-pull risk data for a configurable list of token addresses and renders it as a live-styled report in the terminal using [Rich](https://github.com/Textualize/rich).

## Features

- **Market data** via [DexScreener](https://dexscreener.com) — liquidity, market cap, 24h volume, price change (1h/6h/24h)
- **Rug-pull risk scoring** via [RugCheck](https://rugcheck.xyz) — flags low liquidity, heavy sell pressure, mutable metadata, unlocked LP vaults, and more, rolled into a LOW/MEDIUM/HIGH risk label
- **Optional price history** via [Birdeye](https://birdeye.so) (requires a free API key) — renders a 24h sparkline
- Sorted by market cap, with buy/sell transaction bars and trend labels (🚀 bull / 📉 bear / ↔ sideways)

## Usage

```bash
pip install -r requirements.txt
python solana_chart.py
```

You'll be prompted for an optional Birdeye API key (press Enter to skip — DexScreener and RugCheck data work without one).

Edit the `TOKEN_ADDRESSES` list at the top of the script to track different tokens.

## Disclaimer

Educational purposes only. Not financial advice. Token data is pulled from public third-party APIs and is not guaranteed to be accurate or complete — always do your own research.
