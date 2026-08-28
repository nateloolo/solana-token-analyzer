#!/usr/bin/env python3
"""
Core analysis logic for the Solana Token Analyzer.

This module is transport-agnostic: it fetches token data from public APIs
(DexScreener, RugCheck, Birdeye) and returns plain dictionaries. Both the
terminal CLI (`solana_chart.py`) and the FastAPI web service (`app/main.py`)
build their output from `analyze_many()`.
"""

from __future__ import annotations

import time

import requests

# ── defaults ─────────────────────────────────────────────────────────────────
DEFAULT_TOKEN_ADDRESSES = [
    "So11111111111111111111111111111111111111112",   # Wrapped SOL
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
    "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",  # BONK
    "7vfCXTUXx5WJV5JADk17DUJ4ksgau7utNKj4b963voxs",  # ETH (Wormhole)
    "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So",   # mSOL
]

DEXSCREENER_BASE = "https://api.dexscreener.com/latest/dex/tokens"
RUGCHECK_BASE = "https://api.rugcheck.xyz/v1/tokens"
BIRDEYE_BASE = "https://public-api.birdeye.so/defi"

SPARKLINE_WIDTH = 24
SPARKLINE_CHARS = "▁▂▃▄▅▆▇█"

_HTTP_TIMEOUT = 10


# ── formatting helpers ───────────────────────────────────────────────────────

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
        return f"${v / 1_000_000_000:.2f}B"
    if v >= 1_000_000:
        return f"${v / 1_000_000:.2f}M"
    if v >= 1_000:
        return f"${v / 1_000:.2f}K"
    return f"${v:.{decimals}f}"


def fmt_pct(v: float | None) -> str:
    if v is None:
        return "N/A"
    sign = "+" if v > 0 else ""
    return f"{sign}{v:.2f}%"


def trend_label(h1: float | None, h6: float | None, h24: float | None) -> tuple[str, str]:
    """Return (label, css_class) summarising the price-trend direction."""
    vals = [v for v in [h1, h6, h24] if v is not None]
    if not vals:
        return "Unknown", "neutral"
    avg = sum(vals) / len(vals)
    positives = sum(1 for v in vals if v > 0)
    if avg > 10 and positives == len(vals):
        return "🚀 Strong bull", "up-strong"
    if avg > 0 and positives >= len(vals) // 2 + 1:
        return "📈 Bullish", "up"
    if avg < -10 and positives == 0:
        return "🔻 Strong bear", "down-strong"
    if avg < 0:
        return "📉 Bearish", "down"
    return "↔ Sideways", "neutral"


# ── data fetchers ────────────────────────────────────────────────────────────

def fetch_dexscreener(address: str) -> dict:
    try:
        r = requests.get(f"{DEXSCREENER_BASE}/{address}", timeout=_HTTP_TIMEOUT)
        r.raise_for_status()
        pairs = r.json().get("pairs") or []
        # Keep only pairs where the queried token is the base token — otherwise a
        # token that is popular as a quote currency (e.g. USDC) picks up whatever
        # base token it is paired with instead of itself.
        sol_pairs = [
            p for p in pairs
            if p.get("chainId") == "solana"
            and p.get("baseToken", {}).get("address", "").lower() == address.lower()
        ]
        if not sol_pairs:
            return {}
        sol_pairs.sort(key=lambda p: (p.get("liquidity") or {}).get("usd", 0), reverse=True)
        return sol_pairs[0]
    except Exception as e:  # noqa: BLE001 - surface as data, not a crash
        return {"_error": str(e)}


def fetch_rugcheck(address: str) -> dict:
    try:
        r = requests.get(f"{RUGCHECK_BASE}/{address}/report/summary", timeout=_HTTP_TIMEOUT)
        r.raise_for_status()
        return r.json()
    except Exception as e:  # noqa: BLE001
        return {"_error": str(e)}


def fetch_birdeye_ohlcv(address: str, api_key: str) -> list[float]:
    """Return closing prices for the last 24 1h candles (for the sparkline)."""
    try:
        now = int(time.time())
        params = {"address": address, "type": "1H", "time_from": now - 86400, "time_to": now}
        headers = {"X-API-KEY": api_key, "x-chain": "solana"}
        r = requests.get(f"{BIRDEYE_BASE}/ohlcv", params=params, headers=headers, timeout=_HTTP_TIMEOUT)
        r.raise_for_status()
        items = r.json().get("data", {}).get("items", [])
        return [item["c"] for item in items if "c" in item]
    except Exception:  # noqa: BLE001
        return []


# ── risk scoring ─────────────────────────────────────────────────────────────

def assess_risk(rug: dict, dex: dict) -> tuple[str, str, list[str]]:
    """Return (risk_label, css_class, [warning strings])."""
    warnings: list[str] = []
    score = 0  # higher = riskier

    for risk in rug.get("risks", []) or []:
        level = (risk.get("level") or "").lower()
        if level in ("danger", "critical"):
            warnings.append(f"⚠ {risk.get('name', 'Unknown risk')}")
            score += 30
        elif level == "warn":
            warnings.append(f"⚡ {risk.get('name', 'Warning')}")
            score += 10

    rc_score = rug.get("score")
    if rc_score is not None:
        score += min(rc_score // 100, 40)

    liq = (dex.get("liquidity") or {}).get("usd", 0) or 0
    if liq < 5_000:
        warnings.append("⚠ Very low liquidity (<$5K)")
        score += 25
    elif liq < 50_000:
        warnings.append("⚡ Low liquidity (<$50K)")
        score += 10

    txns = dex.get("txns", {}).get("h24", {})
    buys, sells = txns.get("buys", 0), txns.get("sells", 0)
    if buys + sells > 0 and sells / (buys + sells) > 0.8:
        warnings.append("⚠ Heavy sell pressure (>80% sells)")
        score += 20

    if score >= 60:
        return "🚨 HIGH RISK", "risk-high", warnings
    if score >= 30:
        return "⚠ MEDIUM RISK", "risk-medium", warnings
    if warnings:
        return "🟡 LOW-MED RISK", "risk-lowmed", warnings
    return "✅ LOW RISK", "risk-low", warnings


# ── public API ───────────────────────────────────────────────────────────────

def _f(v) -> float | None:
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def analyze_token(address: str, birdeye_key: str = "") -> dict:
    """Fetch and normalise a single token into a flat dict for rendering."""
    dex = fetch_dexscreener(address)
    rug = fetch_rugcheck(address)
    closes = fetch_birdeye_ohlcv(address, birdeye_key) if birdeye_key else []

    if not dex or dex.get("_error"):
        return {
            "address": address,
            "ok": False,
            "error": dex.get("_error", "no data") if isinstance(dex, dict) else "no data",
        }

    base = dex.get("baseToken", {})
    pc = dex.get("priceChange", {})
    h1, h6, h24 = _f(pc.get("h1")), _f(pc.get("h6")), _f(pc.get("h24"))
    t_label, t_class = trend_label(h1, h6, h24)
    r_label, r_class, warnings = assess_risk(rug or {}, dex)
    txns = dex.get("txns", {}).get("h24", {})
    price = _f(dex.get("priceUsd"))
    liquidity = _f((dex.get("liquidity") or {}).get("usd"))
    liquidity_bar_pct = round(min((liquidity or 0) / 10_000_000 * 100, 100.0), 1)

    return {
        "address": address,
        "ok": True,
        "name": base.get("name", "Unknown"),
        "symbol": base.get("symbol", "???"),
        "price": price,
        "price_display": fmt_usd(price, 6),
        "market_cap": _f(dex.get("marketCap") or dex.get("fdv")),
        "market_cap_display": fmt_usd(_f(dex.get("marketCap") or dex.get("fdv"))),
        "liquidity": liquidity,
        "liquidity_display": fmt_usd(liquidity),
        "liquidity_bar_pct": liquidity_bar_pct,
        "volume_24h_display": fmt_usd(_f((dex.get("volume") or {}).get("h24"))),
        "change_1h": h1, "change_1h_display": fmt_pct(h1),
        "change_6h": h6, "change_6h_display": fmt_pct(h6),
        "change_24h": h24, "change_24h_display": fmt_pct(h24),
        "trend_label": t_label, "trend_class": t_class,
        "risk_label": r_label, "risk_class": r_class,
        "warnings": warnings,
        "buys_24h": txns.get("buys", 0),
        "sells_24h": txns.get("sells", 0),
        "sparkline": sparkline(closes) if closes else "",
        "closes": closes,
    }


def analyze_many(addresses: list[str], birdeye_key: str = "", polite_delay: float = 0.0) -> list[dict]:
    """Analyse a list of tokens, sorted by market cap descending."""
    results = []
    for addr in addresses:
        results.append(analyze_token(addr, birdeye_key))
        if polite_delay:
            time.sleep(polite_delay)
    results.sort(key=lambda r: (r.get("market_cap") or 0), reverse=True)
    return results
