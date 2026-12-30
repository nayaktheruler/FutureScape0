"""Provider Adapter Architecture for Stock Market Intelligence.

Important licensing & honesty rules:
- Explicitly does NOT use NSE MCP (not licensed for commercial products).
- Never scrapes restricted exchange endpoints.
- Never fabricates stock prices, gainers/losers, or fundamentals when no provider is configured.
- All API keys stay strictly backend-side in `.env`.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.config import get_settings


class _TTLCache:
    def __init__(self):
        self._data: Dict[str, Tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            item = self._data.get(key)
            if not item:
                return None
            exp, val = item
            if time.monotonic() > exp:
                del self._data[key]
                return None
            return val

    def set(self, key: str, val: Any, ttl_s: int) -> None:
        with self._lock:
            self._data[key] = (time.monotonic() + ttl_s, val)


_cache = _TTLCache()


# Static reference catalog of major Indian NSE/BSE tickers & indices (names/symbols only — ZERO prices!)
INDIAN_INSTRUMENT_DIRECTORY: List[Dict[str, str]] = [
    {"symbol": "RELIANCE", "exchange": "NSE", "name": "Reliance Industries Ltd", "sector": "Energy & Telecom", "asset_class": "equity"},
    {"symbol": "TCS", "exchange": "NSE", "name": "Tata Consultancy Services Ltd", "sector": "IT Services", "asset_class": "equity"},
    {"symbol": "HDFCBANK", "exchange": "NSE", "name": "HDFC Bank Ltd", "sector": "Banking", "asset_class": "equity"},
    {"symbol": "INFY", "exchange": "NSE", "name": "Infosys Ltd", "sector": "IT Services", "asset_class": "equity"},
    {"symbol": "ICICIBANK", "exchange": "NSE", "name": "ICICI Bank Ltd", "sector": "Banking", "asset_class": "equity"},
    {"symbol": "SBIN", "exchange": "NSE", "name": "State Bank of India", "sector": "Banking", "asset_class": "equity"},
    {"symbol": "BHARTIARTL", "exchange": "NSE", "name": "Bharti Airtel Ltd", "sector": "Telecom", "asset_class": "equity"},
    {"symbol": "ITC", "exchange": "NSE", "name": "ITC Ltd", "sector": "FMCG", "asset_class": "equity"},
    {"symbol": "LT", "exchange": "NSE", "name": "Larsen & Toubro Ltd", "sector": "Infrastructure", "asset_class": "equity"},
    {"symbol": "TATAMOTORS", "exchange": "NSE", "name": "Tata Motors Ltd", "sector": "Automotive", "asset_class": "equity"},
    {"symbol": "WIPRO", "exchange": "NSE", "name": "Wipro Ltd", "sector": "IT Services", "asset_class": "equity"},
    {"symbol": "NIFTY 50", "exchange": "NSE", "name": "NIFTY 50 Benchmark Index", "sector": "Index", "asset_class": "index"},
    {"symbol": "BANKNIFTY", "exchange": "NSE", "name": "NIFTY Bank Index", "sector": "Index", "asset_class": "index"},
    {"symbol": "SENSEX", "exchange": "BSE", "name": "BSE SENSEX Index", "sector": "Index", "asset_class": "index"},
]


def get_active_provider() -> Optional[str]:
    s = get_settings()
    pref = (s.MARKET_DATA_PROVIDER or "auto").lower().strip()
    if pref == "twelvedata" and s.TWELVEDATA_API_KEY.strip():
        return "twelvedata"
    if pref == "alphavantage" and s.ALPHAVANTAGE_API_KEY.strip():
        return "alphavantage"
    if pref == "truedata" and s.TRUEDATA_API_KEY.strip():
        return "truedata"
    if s.TWELVEDATA_API_KEY.strip():
        return "twelvedata"
    if s.ALPHAVANTAGE_API_KEY.strip():
        return "alphavantage"
    if s.TRUEDATA_API_KEY.strip():
        return "truedata"
    return None


def provider_status() -> Dict[str, Any]:
    s = get_settings()
    active = get_active_provider()
    return {
        "active_provider": active,
        "status": "Connected" if active else "Disconnected",
        "configured": {
            "twelvedata": bool(s.TWELVEDATA_API_KEY.strip()),
            "alphavantage": bool(s.ALPHAVANTAGE_API_KEY.strip()),
            "truedata": bool(s.TRUEDATA_API_KEY.strip()),
        },
        "cache_ttl_seconds": s.MARKET_CACHE_TTL_SECONDS,
        "licensing_note": (
            "Add TWELVEDATA_API_KEY, ALPHAVANTAGE_API_KEY, or TRUEDATA_API_KEY in .env for live market data. "
            "NSE MCP is intentionally excluded because it is not licensed for commercial products."
        ),
    }


def search_instruments(query: str) -> List[Dict[str, str]]:
    q = (query or "").strip().lower()
    if not q:
        return INDIAN_INSTRUMENT_DIRECTORY
    return [
        it for it in INDIAN_INSTRUMENT_DIRECTORY
        if q in it["symbol"].lower() or q in it["name"].lower() or q in it["sector"].lower()
    ]


def _format_symbol_for_provider(symbol: str, exchange: str, provider: str) -> str:
    sym = symbol.upper().strip()
    ex = exchange.upper().strip() or "NSE"
    if provider == "twelvedata":
        return f"{sym}:{ex}" if ex in ("NSE", "BSE") and " " not in sym else sym
    if provider == "alphavantage":
        return f"{sym}.BSE" if ex == "BSE" else f"{sym}.NS"
    return sym


def fetch_quote(symbol: str, exchange: str = "NSE") -> Dict[str, Any]:
    active = get_active_provider()
    now_iso = datetime.now(timezone.utc).isoformat()
    if not active:
        return {
            "status": "provider_not_configured",
            "symbol": symbol.upper(),
            "exchange": exchange.upper(),
            "provider": None,
            "freshness": "unavailable",
            "retrieved_at": now_iso,
            "message": "No stock market data provider API key is configured. Set TWELVEDATA_API_KEY, ALPHAVANTAGE_API_KEY, or TRUEDATA_API_KEY in backend .env.",
            "quote": None,
        }

    s = get_settings()
    cache_key = f"quote:{active}:{symbol.upper()}:{exchange.upper()}"
    cached = _cache.get(cache_key)
    if cached:
        return {**cached, "cached": True}

    psym = _format_symbol_for_provider(symbol, exchange, active)
    try:
        with httpx.Client(timeout=8.0) as client:
            if active == "twelvedata":
                r = client.get("https://api.twelvedata.com/quote", params={"symbol": psym, "apikey": s.TWELVEDATA_API_KEY.strip()})
                data = r.json()
                if r.status_code != 200 or data.get("status") == "error":
                    return {"status": "provider_error", "provider": active, "freshness": "unavailable", "message": str(data.get("message", f"HTTP {r.status_code}")), "quote": None}
                out = {
                    "status": "ok",
                    "symbol": symbol.upper(),
                    "exchange": exchange.upper(),
                    "provider": "twelvedata",
                    "freshness": "delayed",
                    "retrieved_at": now_iso,
                    "quote": {
                        "price": float(data["close"]) if data.get("close") else None,
                        "open": float(data["open"]) if data.get("open") else None,
                        "high": float(data["high"]) if data.get("high") else None,
                        "low": float(data["low"]) if data.get("low") else None,
                        "previous_close": float(data["previous_close"]) if data.get("previous_close") else None,
                        "volume": float(data["volume"]) if data.get("volume") else None,
                        "change_pct": float(data["percent_change"]) if data.get("percent_change") else None,
                        "currency": data.get("currency", "INR"),
                        "week_52_high": float(data["fifty_two_week"]["high"]) if data.get("fifty_two_week", {}).get("high") else None,
                        "week_52_low": float(data["fifty_two_week"]["low"]) if data.get("fifty_two_week", {}).get("low") else None,
                    },
                }
            elif active == "alphavantage":
                r = client.get("https://www.alphavantage.co/query", params={"function": "GLOBAL_QUOTE", "symbol": psym, "apikey": s.ALPHAVANTAGE_API_KEY.strip()})
                gq = r.json().get("Global Quote") or {}
                if not gq:
                    return {"status": "provider_error", "provider": active, "freshness": "unavailable", "message": "No quote returned (symbol unsupported or rate-limited).", "quote": None}
                out = {
                    "status": "ok",
                    "symbol": symbol.upper(),
                    "exchange": exchange.upper(),
                    "provider": "alphavantage",
                    "freshness": "end_of_day",
                    "retrieved_at": now_iso,
                    "quote": {
                        "price": float(gq.get("05. price")) if gq.get("05. price") else None,
                        "open": float(gq.get("02. open")) if gq.get("02. open") else None,
                        "high": float(gq.get("03. high")) if gq.get("03. high") else None,
                        "low": float(gq.get("04. low")) if gq.get("04. low") else None,
                        "previous_close": float(gq.get("08. previous close")) if gq.get("08. previous close") else None,
                        "volume": float(gq.get("06. volume")) if gq.get("06. volume") else None,
                        "change_pct": float(gq.get("10. change percent", "0").replace("%", "")) if gq.get("10. change percent") else None,
                        "currency": "INR",
                    },
                }
            else:
                return {"status": "provider_not_implemented", "provider": active, "freshness": "unavailable", "message": "TrueData adapter requires licensed account endpoint configuration.", "quote": None}
        _cache.set(cache_key, out, s.MARKET_CACHE_TTL_SECONDS)
        return out
    except httpx.TimeoutException:
        return {"status": "provider_error", "provider": active, "freshness": "unavailable", "message": "Provider request timed out.", "quote": None}
    except Exception as exc:
        return {"status": "provider_error", "provider": active, "freshness": "unavailable", "message": f"Provider error: {exc.__class__.__name__}", "quote": None}


def fetch_historical_bars(symbol: str, exchange: str = "NSE", outputsize: int = 90) -> Dict[str, Any]:
    active = get_active_provider()
    if not active:
        return {"status": "provider_not_configured", "provider": None, "freshness": "unavailable", "bars": [], "message": "Configure a market data provider API key in backend .env to load real historical OHLCV bars."}

    s = get_settings()
    psym = _format_symbol_for_provider(symbol, exchange, active)
    cache_key = f"hist:{active}:{symbol.upper()}:{exchange.upper()}:{outputsize}"
    cached = _cache.get(cache_key)
    if cached:
        return cached

    try:
        with httpx.Client(timeout=10.0) as client:
            if active == "twelvedata":
                r = client.get("https://api.twelvedata.com/time_series", params={"symbol": psym, "interval": "1day", "outputsize": min(250, outputsize), "apikey": s.TWELVEDATA_API_KEY.strip()})
                data = r.json()
                vals = data.get("values") or []
                if not vals:
                    return {"status": "provider_error", "provider": active, "freshness": "unavailable", "bars": [], "message": str(data.get("message", "No historical data returned."))}
                bars = [
                    {"bar_date": v["datetime"], "open": float(v["open"]), "high": float(v["high"]), "low": float(v["low"]), "close": float(v["close"]), "volume": float(v["volume"]) if v.get("volume") else None}
                    for v in reversed(vals)
                ]
                out = {"status": "ok", "provider": active, "freshness": "end_of_day", "bars": bars}
            elif active == "alphavantage":
                r = client.get("https://www.alphavantage.co/query", params={"function": "TIME_SERIES_DAILY", "symbol": psym, "apikey": s.ALPHAVANTAGE_API_KEY.strip()})
                ts = r.json().get("Time Series (Daily)") or {}
                if not ts:
                    return {"status": "provider_error", "provider": active, "freshness": "unavailable", "bars": [], "message": "No historical series returned."}
                bars = [
                    {"bar_date": dt, "open": float(v["1. open"]), "high": float(v["2. high"]), "low": float(v["3. low"]), "close": float(v["4. close"]), "volume": float(v["5. volume"]) if v.get("5. volume") else None}
                    for dt, v in sorted(ts.items())[-outputsize:]
                ]
                out = {"status": "ok", "provider": active, "freshness": "end_of_day", "bars": bars}
            else:
                return {"status": "provider_not_implemented", "provider": active, "freshness": "unavailable", "bars": [], "message": "TrueData historical adapter awaits account endpoint."}
        _cache.set(cache_key, out, s.MARKET_CACHE_TTL_SECONDS * 2)
        return out
    except Exception as exc:
        return {"status": "provider_error", "provider": active, "freshness": "unavailable", "bars": [], "message": f"Historical fetch failed: {exc.__class__.__name__}"}
