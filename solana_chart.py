#!/usr/bin/env python3
"""
Solana Token Chart Analyzer
Pulls liquidity, market cap, price change, trend, and rug/honeypot data
for a fixed list of Solana token addresses and renders charts in the terminal.
"""

import sys
import os
import time
import math
import getpass
import json
from datetime import datetime

# ── dependency check ──────────────────────────────────────────────────────────
MISSING = []
try:
    import requests
except ImportError:
    MISSING.append("requests")

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.text import Text
    from rich.columns import Columns
    from rich import box
    from rich.progress import Progress, SpinnerColumn, TextColumn
    from rich.rule import Rule
    from rich.style import Style
except ImportError:
    MISSING.append("rich")

if MISSING:
    print(f"Missing packages: {', '.join(MISSING)}")
    print(f"Run: pip install {' '.join(MISSING)}")
    sys.exit(1)

console = Console()

# ── CONFIG — add your Solana token addresses here ─────────────────────────────
TOKEN_ADDRESSES = [
    "So11111111111111111111111111111111111111112",   # Wrapped SOL
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", # USDC
    "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263", # BONK
    "7vfCXTUXx5WJV5JADk17DUJ4ksgau7utNKj4b963voxs", # ETH (Wormhole)
    "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So",  # mSOL
]

DEXSCREENER_BASE = "https://api.dexscreener.com/latest/dex/tokens"
RUGCHECK_BASE    = "https://api.rugcheck.xyz/v1/tokens"
BIRDEYE_BASE     = "https://public-api.birdeye.so/defi"

SPARKLINE_WIDTH  = 24   # characters wide
SPARKLINE_CHARS  = "▁▂▃▄▅▆▇█"

# ── helpers ───────────────────────────────────────────────────────────────────

def sparkline(values: list[float]) -> str:
    """Render a list of floats as a unicode sparkline string."""
    if not values or len(values) < 2:
        return "─" * SPARKLINE_WIDTH
    mn, mx = min(values), max(values)
    rng = mx - mn or 1
    n = len(SPARKLINE_CHARS) - 1
    chars = [SPARKLINE_CHARS[round((v - mn) / rng * n)] for v in values]
    return "".join(chars[-SPARKLINE_WIDTH:])

def fmt_usd(v: float | None, decimals: int = 2) -> str:
    if v is None:
        return "N/A"
    if v >= 1_000_000_000:
        return f"${v/1_000_000_000:.2f}B"
    if v >= 1_000_000:
        return f"${v/1_000_000:.2f}M"
    if v >= 1_000:
        return f"${v/1_000:.2f}K"
    return f"${v:.{decimals}f}"

def fmt_pct(v: float | None) -> str:
    if v is None:
        return "N/A"
    sign = "+" if v > 0 else ""
    return f"{sign}{v:.2f}%"

def pct_style(v: float | None) -> str:
    if v is None:
        return "dim"
    if v > 5:
        return "bold green"
    if v > 0:
        return "green"
    if v < -5:
        return "bold red"
    return "red"

def trend_label(h1: float | None, h6: float | None, h24: float | None) -> tuple[str, str]:
    """Return (label, style) summarising the price trend direction."""
    vals = [v for v in [h1, h6, h24] if v is not None]
    if not vals:
        return "Unknown", "dim"
    avg = sum(vals) / len(vals)
    positives = sum(1 for v in vals if v > 0)
    if avg > 10 and positives == len(vals):
        return "🚀 Strong bull", "bold green"
    if avg > 0 and positives >= len(vals) // 2 + 1:
        return "📈 Bullish", "green"
    if avg < -10 and positives == 0:
        return "🔻 Strong bear", "bold red"
    if avg < 0:
        return "📉 Bearish", "red"
    return "↔  Sideways", "yellow"

def bar_chart(value: float, max_val: float, width: int = 20, fill: str = "█", empty: str = "░") -> str:
    if max_val == 0:
        return empty * width
    filled = round(min(value / max_val, 1.0) * width)
    return fill * filled + empty * (width - filled)

# ── data fetchers ─────────────────────────────────────────────────────────────

def fetch_dexscreener(address: str) -> dict:
    try:
        r = requests.get(f"{DEXSCREENER_BASE}/{address}", timeout=10)
        r.raise_for_status()
        data = r.json()
        pairs = data.get("pairs") or []
        # keep only pairs where the queried token is the base — otherwise a
        # token that's popular as a quote currency (e.g. USDC) picks up
        # whatever base token it's paired with instead of itself
        sol_pairs = [
            p for p in pairs
            if p.get("chainId") == "solana"
            and p.get("baseToken", {}).get("address", "").lower() == address.lower()
        ]
        if not sol_pairs:
            return {}
        # pick the highest-liquidity Solana pair
        sol_pairs.sort(key=lambda p: (p.get("liquidity") or {}).get("usd", 0), reverse=True)
        return sol_pairs[0]
    except Exception as e:
        return {"_error": str(e)}

def fetch_rugcheck(address: str) -> dict:
    try:
        r = requests.get(f"{RUGCHECK_BASE}/{address}/report/summary", timeout=10)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"_error": str(e)}

def fetch_birdeye_ohlcv(address: str, api_key: str) -> list[float]:
    """Return a list of closing prices for sparkline (last 24 1h candles)."""
    try:
        now  = int(time.time())
        ago  = now - 86400
        url  = f"{BIRDEYE_BASE}/ohlcv"
        params = {
            "address":    address,
            "type":       "1H",
            "time_from":  ago,
            "time_to":    now,
        }
        headers = {"X-API-KEY": api_key, "x-chain": "solana"}
        r = requests.get(url, params=params, headers=headers, timeout=10)
        r.raise_for_status()
        items = r.json().get("data", {}).get("items", [])
        return [item["c"] for item in items if "c" in item]
    except Exception:
        return []

def fetch_birdeye_token(address: str, api_key: str) -> dict:
    try:
        url = f"{BIRDEYE_BASE}/token_overview"
        headers = {"X-API-KEY": api_key, "x-chain": "solana"}
        r = requests.get(url, params={"address": address}, headers=headers, timeout=10)
        r.raise_for_status()
        return r.json().get("data", {})
    except Exception as e:
        return {"_error": str(e)}

# ── risk scoring ──────────────────────────────────────────────────────────────

def assess_risk(rug: dict, dex: dict) -> tuple[str, str, list[str]]:
    """
    Returns (risk_label, style, [warning strings]).
    Uses RugCheck score and basic heuristics from DexScreener.
    """
    warnings = []
    score = 0  # higher = riskier

    # RugCheck
    rc_score = rug.get("score", None)  # 0=safe, higher=risky
    risks = rug.get("risks", [])
    for risk in risks:
        name = risk.get("name", "").lower()
        level = risk.get("level", "").lower()
        if level in ("danger", "critical"):
            warnings.append(f"⚠  {risk.get('name', 'Unknown risk')}")
            score += 30
        elif level == "warn":
            warnings.append(f"⚡ {risk.get('name', 'Warning')}")
            score += 10

    if rc_score is not None:
        score += min(rc_score // 100, 40)

    # DexScreener heuristics
    liq = (dex.get("liquidity") or {}).get("usd", 0) or 0
    if liq < 5_000:
        warnings.append("⚠  Very low liquidity (<$5K)")
        score += 25
    elif liq < 50_000:
        warnings.append("⚡ Low liquidity (<$50K)")
        score += 10

    txns = dex.get("txns", {}).get("h24", {})
    buys  = txns.get("buys", 0)
    sells = txns.get("sells", 0)
    if buys + sells > 0:
        sell_ratio = sells / (buys + sells)
        if sell_ratio > 0.8:
            warnings.append("⚠  Heavy sell pressure (>80% sells)")
            score += 20

    # classify
    if score >= 60:
        return "🚨 HIGH RISK", "bold red", warnings
    if score >= 30:
        return "⚠  MEDIUM RISK", "bold yellow", warnings
    if warnings:
        return "🟡 LOW-MED RISK", "yellow", warnings
    return "✅ LOW RISK", "bold green", warnings

# ── rendering ─────────────────────────────────────────────────────────────────

def render_token(address: str, dex: dict, rug: dict, closes: list[float], be: dict):
    name   = dex.get("baseToken", {}).get("name", "Unknown")
    symbol = dex.get("baseToken", {}).get("symbol", "???")
    price  = dex.get("priceUsd")
    price  = float(price) if price else None

    mc     = dex.get("marketCap") or dex.get("fdv")
    liq    = (dex.get("liquidity") or {}).get("usd")
    vol24  = (dex.get("volume") or {}).get("h24")

    pc = dex.get("priceChange", {})
    h1,  h6,  h24 = pc.get("h1"), pc.get("h6"), pc.get("h24")
    if h1  is not None: h1  = float(h1)
    if h6  is not None: h6  = float(h6)
    if h24 is not None: h24 = float(h24)

    trend_lbl, trend_sty = trend_label(h1, h6, h24)
    risk_lbl, risk_sty, warnings = assess_risk(rug or {}, dex or {})

    spark = sparkline(closes) if closes else sparkline([price or 0] * SPARKLINE_WIDTH)

    # ── header panel ──
    header = Text()
    header.append(f"  {name} ", style="bold white")
    header.append(f"({symbol})", style="dim")
    header.append(f"   {price and fmt_usd(price, 6) or 'N/A':>14}", style="bold cyan")
    header.append(f"   {address[:8]}…{address[-4:]}", style="dim")
    console.print(Panel(header, box=box.ROUNDED, style="bright_blue"))

    # ── sparkline ──
    spark_color = "green" if (h24 or 0) >= 0 else "red"
    console.print(f"  24h price trend  [bold]{spark}[/bold]", style=spark_color)
    console.print()

    # ── metrics table ──
    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    table.add_column("Metric", style="dim", width=20)
    table.add_column("Value",  width=18)
    table.add_column("Bar",    width=24)
    table.add_column("Extra",  width=22)

    liq_max = 10_000_000
    mc_max  = 1_000_000_000
    vol_max = 5_000_000

    table.add_row(
        "Liquidity",
        fmt_usd(liq),
        f"[cyan]{bar_chart(liq or 0, liq_max)}[/cyan]",
        f"Vol 24h: {fmt_usd(vol24)}"
    )
    table.add_row(
        "Market cap",
        fmt_usd(mc),
        f"[magenta]{bar_chart(mc or 0, mc_max)}[/magenta]",
        ""
    )
    table.add_row(
        "Change 1h",
        Text(fmt_pct(h1), style=pct_style(h1)),
        "",
        Text(f"6h: {fmt_pct(h6)}", style=pct_style(h6))
    )
    table.add_row(
        "Change 24h",
        Text(fmt_pct(h24), style=pct_style(h24)),
        "",
        ""
    )
    table.add_row(
        "Trend",
        Text(trend_lbl, style=trend_sty),
        "",
        ""
    )
    table.add_row(
        "Risk level",
        Text(risk_lbl, style=risk_sty),
        "",
        ""
    )

    console.print(table)

    # ── warnings ──
    if warnings:
        console.print("  [bold yellow]Risk flags:[/bold yellow]")
        for w in warnings:
            console.print(f"    {w}", style="yellow")
        console.print()

    # ── DexScreener txn summary ──
    txns = dex.get("txns", {})
    h24t = txns.get("h24", {})
    buys, sells = h24t.get("buys", 0), h24t.get("sells", 0)
    total = buys + sells or 1
    buy_bar  = bar_chart(buys,  total, 16, "▓", "░")
    sell_bar = bar_chart(sells, total, 16, "▓", "░")
    console.print(f"  Txns 24h  [green]Buys  {buy_bar} {buys}[/green]  [red]Sells {sell_bar} {sells}[/red]")
    console.print()

# ── main ──────────────────────────────────────────────────────────────────────

def main():
    console.print(Rule("[bold cyan]Solana Token Analyzer[/bold cyan]"))
    console.print()

    birdeye_key = input("Enter your Birdeye API key (or press Enter to skip): ").strip()

    console.print()
    console.print(f"Analyzing [bold]{len(TOKEN_ADDRESSES)}[/bold] tokens…")
    console.print()

    results = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=True,
    ) as progress:
        task = progress.add_task("Fetching data…", total=len(TOKEN_ADDRESSES))

        for addr in TOKEN_ADDRESSES:
            progress.update(task, description=f"Fetching {addr[:8]}…")

            dex    = fetch_dexscreener(addr)
            rug    = fetch_rugcheck(addr)
            closes = fetch_birdeye_ohlcv(addr, birdeye_key) if birdeye_key else []
            be     = fetch_birdeye_token(addr, birdeye_key) if birdeye_key else {}

            results.append((addr, dex, rug, closes, be))
            progress.advance(task)
            time.sleep(0.3)  # be polite to APIs

    # ── sort by market cap descending ──
    def sort_key(r):
        dex = r[1]
        return dex.get("marketCap") or dex.get("fdv") or 0

    results.sort(key=sort_key, reverse=True)

    console.print(Rule("[bold cyan]Results[/bold cyan]"))
    console.print()

    for addr, dex, rug, closes, be in results:
        if dex.get("_error") or not dex:
            console.print(f"[red]Could not fetch data for {addr}[/red]")
            console.print()
            continue
        render_token(addr, dex, rug, closes, be)
        console.print(Rule(style="dim"))
        console.print()

    console.print("[dim]Data sources: DexScreener · RugCheck · Birdeye[/dim]")
    console.print(f"[dim]Run at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}[/dim]")


if __name__ == "__main__":
    main()