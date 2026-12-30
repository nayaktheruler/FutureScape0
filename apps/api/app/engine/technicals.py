"""Pure NumPy/pandas Technical Indicators Engine computed solely from real OHLCV bars."""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd


def compute_technical_indicators(bars: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Calculate SMA, EMA, RSI(14), MACD(12/26/9), Bollinger Bands(20, 2), volatility & pivot S/R."""
    if not bars or len(bars) < 5:
        return {"status": "insufficient_data", "bar_count": len(bars), "indicators": {}, "series": []}

    df = pd.DataFrame(bars).sort_values("bar_date").reset_index(drop=True)
    close = df["close"].astype(float)
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    vol = pd.to_numeric(df.get("volume", pd.Series([np.nan] * len(df))), errors="coerce")

    df["sma_20"] = close.rolling(20).mean()
    df["sma_50"] = close.rolling(50).mean()
    df["ema_12"] = close.ewm(span=12, adjust=False).mean()
    df["ema_26"] = close.ewm(span=26, adjust=False).mean()
    df["macd"] = df["ema_12"] - df["ema_26"]
    df["macd_signal"] = df["macd"].ewm(span=9, adjust=False).mean()

    # RSI 14 (Wilder-style EMA smoothing)
    delta = close.diff()
    gain = delta.clip(lower=0.0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0.0)).ewm(alpha=1 / 14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    df["rsi_14"] = 100.0 - (100.0 / (1.0 + rs))

    # Bollinger Bands (20, 2 sigma)
    std20 = close.rolling(20).std()
    df["bb_upper"] = df["sma_20"] + 2.0 * std20
    df["bb_lower"] = df["sma_20"] - 2.0 * std20

    # Annualized log-return volatility
    log_ret = np.log(close / close.shift(1)).dropna()
    ann_vol = float(log_ret.std() * math.sqrt(252) * 100.0) if len(log_ret) >= 5 else None

    # Pivot-based support / resistance from latest bar
    last = df.iloc[-1]
    pivot = (float(last["high"]) + float(last["low"]) + float(last["close"])) / 3.0
    r1 = 2 * pivot - float(last["low"])
    s1 = 2 * pivot - float(last["high"])

    def _clean(val) -> Optional[float]:
        if val is None or (isinstance(val, float) and (math.isnan(val) or math.isinf(val))):
            return None
        return round(float(val), 2)

    crossover = "neutral"
    if _clean(last["sma_20"]) and _clean(last["sma_50"]):
        crossover = "bullish_sma20_above_50" if last["sma_20"] > last["sma_50"] else "bearish_sma20_below_50"

    avg_vol_20 = _clean(vol.rolling(20).mean().iloc[-1]) if vol.notna().sum() >= 5 else None
    cur_vol = _clean(vol.iloc[-1]) if pd.notna(vol.iloc[-1]) else None

    series_out = []
    for _, row in df.tail(120).iterrows():
        series_out.append(
            {
                "date": str(row["bar_date"]),
                "close": _clean(row["close"]),
                "open": _clean(row["open"]),
                "high": _clean(row["high"]),
                "low": _clean(row["low"]),
                "volume": _clean(row.get("volume")),
                "sma_20": _clean(row["sma_20"]),
                "sma_50": _clean(row["sma_50"]),
                "bb_upper": _clean(row["bb_upper"]),
                "bb_lower": _clean(row["bb_lower"]),
                "rsi_14": _clean(row["rsi_14"]),
                "macd": _clean(row["macd"]),
                "macd_signal": _clean(row["macd_signal"]),
            }
        )

    return {
        "status": "ok",
        "bar_count": len(df),
        "indicators": {
            "latest_close": _clean(last["close"]),
            "sma_20": _clean(last["sma_20"]),
            "sma_50": _clean(last["sma_50"]),
            "ema_12": _clean(last["ema_12"]),
            "ema_26": _clean(last["ema_26"]),
            "rsi_14": _clean(last["rsi_14"]),
            "macd": _clean(last["macd"]),
            "macd_signal": _clean(last["macd_signal"]),
            "bb_upper": _clean(last["bb_upper"]),
            "bb_lower": _clean(last["bb_lower"]),
            "annualized_volatility_pct": round(ann_vol, 2) if ann_vol is not None else None,
            "avg_volume_20": avg_vol_20,
            "volume_ratio": round(cur_vol / avg_vol_20, 2) if (cur_vol and avg_vol_20) else None,
            "crossover_signal": crossover,
            "pivot_point": round(pivot, 2),
            "support_s1": round(s1, 2),
            "resistance_r1": round(r1, 2),
        },
        "methodology": "Standard SMA/EMA, Wilder RSI(14), MACD(12/26/9), Bollinger(20, 2σ), annualized log-return volatility (252 trading days), and classic floor-trader pivot S1/R1.",
        "series": series_out,
    }
