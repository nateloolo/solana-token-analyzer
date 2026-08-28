#!/usr/bin/env python3
"""
FastAPI web service for the Solana Token Analyzer.

Endpoints
---------
GET /            HTML dashboard for the configured token list
GET /api/tokens  JSON version of the same data
GET /healthz     liveness probe for the load balancer

Configuration (environment variables)
-------------------------------------
TOKEN_ADDRESSES   comma-separated Solana mint addresses (falls back to defaults)
BIRDEYE_API_KEY   optional; enables the 24h price sparkline
CACHE_TTL_SECONDS optional; in-memory response cache, default 60
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.analyzer import DEFAULT_TOKEN_ADDRESSES, analyze_many

app = FastAPI(title="Solana Token Analyzer", version="1.0.0")

_TEMPLATE_DIR = Path(__file__).parent / "templates"
_jinja = Environment(
    loader=FileSystemLoader(str(_TEMPLATE_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)

_BIRDEYE_KEY = os.getenv("BIRDEYE_API_KEY", "").strip()
_CACHE_TTL = int(os.getenv("CACHE_TTL_SECONDS", "60"))

# Very small in-process cache so repeated page loads don't hammer the upstream
# APIs. Fine for a single-task deployment; swap for Redis if scaled out.
_cache: dict[str, object] = {"at": 0.0, "data": None}


def _token_addresses() -> list[str]:
    raw = os.getenv("TOKEN_ADDRESSES", "").strip()
    if not raw:
        return DEFAULT_TOKEN_ADDRESSES
    return [a.strip() for a in raw.split(",") if a.strip()]


def _get_analysis() -> list[dict]:
    now = time.time()
    if _cache["data"] is not None and now - float(_cache["at"]) < _CACHE_TTL:
        return _cache["data"]  # type: ignore[return-value]
    data = analyze_many(_token_addresses(), _BIRDEYE_KEY)
    _cache["data"] = data
    _cache["at"] = now
    return data


@app.get("/healthz")
def healthz() -> JSONResponse:
    return JSONResponse({"status": "ok"})


@app.get("/api/tokens")
def api_tokens() -> JSONResponse:
    return JSONResponse(
        {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "birdeye_enabled": bool(_BIRDEYE_KEY),
            "tokens": _get_analysis(),
        }
    )


@app.get("/", response_class=HTMLResponse)
def dashboard() -> HTMLResponse:
    html = _jinja.get_template("dashboard.html").render(
        tokens=_get_analysis(),
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        birdeye_enabled=bool(_BIRDEYE_KEY),
    )
    return HTMLResponse(html)
