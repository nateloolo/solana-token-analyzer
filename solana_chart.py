#!/usr/bin/env python3
"""
Solana Token Analyzer — terminal dashboard.

Fetches liquidity, market cap, price trend, transaction flow, and rug-pull
risk data for a list of Solana token addresses and renders it in the terminal
using Rich.

The data-fetching and risk-scoring logic lives in ``app/analyzer.py`` and is
shared with the FastAPI web service (``app/main.py``).
"""

import os
import sys
from datetime import datetime

# ── dependency check ─────────────────────────────────────────────────────────
MISSING = []
try:
    import requests  # noqa: F401  (used transitively by app.analyzer)
except ImportError:
    MISSING.append("requests")
try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.text import Text
    from rich import box
    from rich.progress import Progress, SpinnerColumn, TextColumn
    from rich.rule import Rule
except ImportError:
    MISSING.append("rich")

if MISSING:
    print(f"Missing packages: {', '.join(MISSING)}")
    print(f"Run: pip install {' '.join(MISSING)}")
    sys.exit(1)

from app.analyzer import DEFAULT_TOKEN_ADDRESSES, analyze_token  # noqa: E402

console = Console()

# Override the token list here, or set TOKEN_ADDRESSES=addr1,addr2,... in the env.
_env = os.getenv("TOKEN_ADDRESSES", "").strip()
TOKEN_ADDRESSES = [a.strip() for a in _env.split(",") if a.strip()] or DEFAULT_TOKEN_ADDRESSES

_TREND_STYLE = {
    "up-strong": "bold green", "up": "green",
    "down-strong": "bold red", "down": "red", "neutral": "yellow",
}
_RISK_STYLE = {
    "risk-low": "bold green", "risk-lowmed": "yellow",
    "risk-medium": "bold yellow", "risk-high": "bold red",
}


def _bar(value: float, max_val: float, width: int = 20, fill: str = "█", empty: str = "░") -> str:
    if not max_val:
        return empty * width
    filled = round(min(value / max_val, 1.0) * width)
    return fill * filled + empty * (width - filled)


def render_token(t: dict) -> None:
    header = Text()
    header.append(f"  {t['name']} ", style="bold white")
    header.append(f"({t['symbol']})", style="dim")
    header.append(f"   {t['price_display']:>14}", style="bold cyan")
    header.append(f"   {t['address'][:8]}…{t['address'][-4:]}", style="dim")
    console.print(Panel(header, box=box.ROUNDED, style="bright_blue"))

    if t["sparkline"]:
        spark_color = "green" if (t["change_24h"] or 0) >= 0 else "red"
        console.print(f"  24h price trend  [bold]{t['sparkline']}[/bold]", style=spark_color)
        console.print()

    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    table.add_column("Metric", style="dim", width=20)
    table.add_column("Value", width=18)
    table.add_column("Bar", width=24)
    table.add_column("Extra", width=24)

    table.add_row("Liquidity", t["liquidity_display"],
                  f"[cyan]{_bar(t['liquidity'] or 0, 10_000_000)}[/cyan]",
                  f"Vol 24h: {t['volume_24h_display']}")
    table.add_row("Market cap", t["market_cap_display"],
                  f"[magenta]{_bar(t['market_cap'] or 0, 1_000_000_000)}[/magenta]", "")
    table.add_row("Change 1h", Text(t["change_1h_display"],
                  style=_TREND_STYLE["up"] if (t["change_1h"] or 0) >= 0 else _TREND_STYLE["down"]),
                  "", Text(f"6h: {t['change_6h_display']}",
                  style=_TREND_STYLE["up"] if (t["change_6h"] or 0) >= 0 else _TREND_STYLE["down"]))
    table.add_row("Change 24h", Text(t["change_24h_display"],
                  style=_TREND_STYLE["up"] if (t["change_24h"] or 0) >= 0 else _TREND_STYLE["down"]),
                  "", "")
    table.add_row("Trend", Text(t["trend_label"], style=_TREND_STYLE.get(t["trend_class"], "white")), "", "")
    table.add_row("Risk level", Text(t["risk_label"], style=_RISK_STYLE.get(t["risk_class"], "white")), "", "")
    console.print(table)

    if t["warnings"]:
        console.print("  [bold yellow]Risk flags:[/bold yellow]")
        for w in t["warnings"]:
            console.print(f"    {w}", style="yellow")
        console.print()

    total = (t["buys_24h"] + t["sells_24h"]) or 1
    console.print(
        f"  Txns 24h  [green]Buys  {_bar(t['buys_24h'], total, 16, '▓', '░')} {t['buys_24h']}[/green]  "
        f"[red]Sells {_bar(t['sells_24h'], total, 16, '▓', '░')} {t['sells_24h']}[/red]"
    )
    console.print()


def main() -> None:
    console.print(Rule("[bold cyan]Solana Token Analyzer[/bold cyan]"))
    console.print()
    birdeye_key = input("Enter your Birdeye API key (or press Enter to skip): ").strip()
    console.print()
    console.print(f"Analyzing [bold]{len(TOKEN_ADDRESSES)}[/bold] tokens…")
    console.print()

    results = []
    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"),
                  console=console, transient=True) as progress:
        task = progress.add_task("Fetching data…", total=len(TOKEN_ADDRESSES))
        for addr in TOKEN_ADDRESSES:
            progress.update(task, description=f"Fetching {addr[:8]}…")
            results.append(analyze_token(addr, birdeye_key))
            progress.advance(task)

    results.sort(key=lambda r: (r.get("market_cap") or 0), reverse=True)

    console.print(Rule("[bold cyan]Results[/bold cyan]"))
    console.print()
    for t in results:
        if not t.get("ok"):
            console.print(f"[red]Could not fetch data for {t['address']}[/red]\n")
            continue
        render_token(t)
        console.print(Rule(style="dim"))
        console.print()

    console.print("[dim]Data sources: DexScreener · RugCheck · Birdeye[/dim]")
    console.print(f"[dim]Run at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}[/dim]")


if __name__ == "__main__":
    main()
