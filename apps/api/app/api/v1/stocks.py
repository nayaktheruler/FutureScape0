from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AuthContext, get_auth_context, record_audit
from app.core.errors import api_error
from app.core.rate_limit import rate_limiter
from app.engine.technicals import compute_technical_indicators
from app.models.intelligence_entities import StockAlert, StockWatchlist
from app.services.market_providers import (
    fetch_historical_bars,
    fetch_quote,
    provider_status,
    search_instruments,
)


router = APIRouter(prefix="/stocks", tags=["stock-intelligence"])


@router.get("/provider-status")
def get_provider_status(ctx: AuthContext = Depends(get_auth_context)):
    return provider_status()


@router.get("/search")
def search_stocks(q: str = "", ctx: AuthContext = Depends(get_auth_context)):
    rate_limiter.check(f"stock_search:{ctx.org_id}", max_requests=120, window_seconds=60)
    return {
        "results": search_instruments(q),
        "provider": provider_status(),
    }


@router.get("/overview")
def market_overview(ctx: AuthContext = Depends(get_auth_context)):
    status = provider_status()
    indices_targets = [("NIFTY 50", "NSE"), ("BANKNIFTY", "NSE"), ("SENSEX", "BSE")]
    if not status["active_provider"]:
        return {
            "status": "provider_not_configured",
            "provider": status,
            "freshness": "unavailable",
            "indices": [],
            "message": status["licensing_note"],
        }
    indices = [fetch_quote(sym, ex) for sym, ex in indices_targets]
    return {"status": "ok", "provider": status, "indices": indices}


@router.get("/quote/{symbol}")
def get_stock_quote(symbol: str, exchange: str = "NSE", ctx: AuthContext = Depends(get_auth_context)):
    rate_limiter.check(f"stock_quote:{ctx.org_id}", max_requests=60, window_seconds=60)
    return fetch_quote(symbol, exchange)


@router.get("/technicals/{symbol}")
def get_stock_technicals(symbol: str, exchange: str = "NSE", outputsize: int = 90, ctx: AuthContext = Depends(get_auth_context)):
    rate_limiter.check(f"stock_tech:{ctx.org_id}", max_requests=40, window_seconds=60)
    hist = fetch_historical_bars(symbol, exchange, outputsize=outputsize)
    if hist.get("status") != "ok":
        return {
            "status": hist.get("status"),
            "provider": hist.get("provider"),
            "freshness": "unavailable",
            "message": hist.get("message"),
            "technicals": None,
        }
    ind = compute_technical_indicators(hist["bars"])
    return {
        "status": "ok",
        "symbol": symbol.upper(),
        "exchange": exchange.upper(),
        "provider": hist["provider"],
        "freshness": hist["freshness"],
        "technicals": ind,
    }


class StockAssistantRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    exchange: str = "NSE"
    question: str = Field(min_length=2, max_length=1000)


@router.post("/assistant")
def stock_research_assistant(payload: StockAssistantRequest, ctx: AuthContext = Depends(get_auth_context)):
    """Grounded research assistant — NEVER fabricates prices or gives buy/sell instructions."""
    rate_limiter.check(f"stock_asst:{ctx.org_id}", max_requests=30, window_seconds=60)
    q_res = fetch_quote(payload.symbol, payload.exchange)
    if q_res.get("status") != "ok":
        return {
            "status": q_res.get("status"),
            "answer": (
                f"Live market data for **{payload.symbol.upper()} ({payload.exchange.upper()})** is currently unavailable "
                f"(`{q_res.get('status')}`). {q_res.get('message', '')} "
                "I will not guess or invent stock prices, ratios, or forecasts."
            ),
            "evidence": q_res,
            "educational_disclaimer": "Research & educational intelligence only — not personalized investment advice.",
        }

    q = q_res["quote"]
    hist = fetch_historical_bars(payload.symbol, payload.exchange, outputsize=90)
    tech = compute_technical_indicators(hist["bars"]) if hist.get("status") == "ok" else None
    t_ind = tech["indicators"] if tech else {}

    answer = (
        f"**Research Snapshot — {payload.symbol.upper()} ({payload.exchange.upper()})** "
        f"[Provider: `{q_res['provider']}`, Freshness: `{q_res['freshness']}`]\n\n"
        f"- **Available Price:** {q.get('currency', 'INR')} {q.get('price')} (Daily change: {q.get('change_pct')}%)\n"
        f"- **Session Range:** Open {q.get('open')} | High {q.get('high')} | Low {q.get('low')} | Prev Close {q.get('previous_close')}\n"
    )
    if t_ind:
        answer += (
            f"- **Technicals (computed from real bars):** SMA20 `{t_ind.get('sma_20')}` | SMA50 `{t_ind.get('sma_50')}` | "
            f"RSI(14) `{t_ind.get('rsi_14')}` | Ann. Volatility `{t_ind.get('annualized_volatility_pct')}%` | "
            f"Signal `{t_ind.get('crossover_signal')}`\n"
        )
    answer += "\n_Educational research only — not a buy/sell recommendation or guaranteed price prediction._"
    return {
        "status": "ok",
        "answer": answer,
        "evidence": {"quote": q_res, "technicals": t_ind},
        "educational_disclaimer": "Research & educational intelligence only — not personalized investment advice.",
    }


# ---------------------------------------------------------------------------
# Watchlists & Alerts (tenant & user scoped)
# ---------------------------------------------------------------------------
class WatchlistAddRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    exchange: str = "NSE"
    name: str = ""
    notes: str = ""


@router.get("/watchlist")
def list_watchlist(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    rows = (
        db.query(StockWatchlist)
        .filter(StockWatchlist.organization_id == ctx.org_id, StockWatchlist.user_id == ctx.user.id)
        .order_by(StockWatchlist.created_at.desc())
        .all()
    )
    return {
        "items": [
            {"id": w.id, "symbol": w.symbol, "exchange": w.exchange, "name": w.name, "notes": w.notes, "created_at": w.created_at.isoformat()}
            for w in rows
        ]
    }


@router.post("/watchlist", status_code=201)
def add_watchlist(payload: WatchlistAddRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    sym = payload.symbol.upper().strip()
    ex = payload.exchange.upper().strip() or "NSE"
    existing = (
        db.query(StockWatchlist)
        .filter(StockWatchlist.organization_id == ctx.org_id, StockWatchlist.user_id == ctx.user.id, StockWatchlist.symbol == sym, StockWatchlist.exchange == ex)
        .first()
    )
    if existing:
        return {"id": existing.id, "symbol": existing.symbol, "already_exists": True}
    w = StockWatchlist(organization_id=ctx.org_id, user_id=ctx.user.id, symbol=sym, exchange=ex, name=payload.name.strip() or sym, notes=payload.notes)
    db.add(w)
    db.commit()
    return {"id": w.id, "symbol": w.symbol, "exchange": w.exchange}


@router.delete("/watchlist/{item_id}")
def delete_watchlist(item_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    w = db.query(StockWatchlist).filter(StockWatchlist.id == item_id, StockWatchlist.organization_id == ctx.org_id, StockWatchlist.user_id == ctx.user.id).first()
    if not w:
        raise api_error(404, "WATCHLIST_ITEM_NOT_FOUND", "Watchlist item not found.")
    db.delete(w)
    db.commit()
    return {"deleted": True}


class StockAlertRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    exchange: str = "NSE"
    alert_type: str = Field(pattern="^(price_above|price_below|pct_move|volume|announcement|news)$")
    threshold_value: Optional[float] = None
    note: str = ""


@router.get("/alerts")
def list_alerts(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    rows = (
        db.query(StockAlert)
        .filter(StockAlert.organization_id == ctx.org_id, StockAlert.user_id == ctx.user.id)
        .order_by(StockAlert.created_at.desc())
        .all()
    )
    return {
        "alerts": [
            {
                "id": a.id,
                "symbol": a.symbol,
                "exchange": a.exchange,
                "alert_type": a.alert_type,
                "threshold_value": a.threshold_value,
                "note": a.note,
                "is_active": a.is_active,
                "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ]
    }


@router.post("/alerts", status_code=201)
def create_alert(payload: StockAlertRequest, request: Request, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    a = StockAlert(
        organization_id=ctx.org_id,
        user_id=ctx.user.id,
        symbol=payload.symbol.upper().strip(),
        exchange=payload.exchange.upper().strip() or "NSE",
        alert_type=payload.alert_type,
        threshold_value=payload.threshold_value,
        note=payload.note,
    )
    db.add(a)
    record_audit(db, organization_id=ctx.org_id, action="stock_alert.created", entity_type="stock_alert", entity_id=a.id, actor=ctx.user, request=request)
    db.commit()
    return {"id": a.id, "symbol": a.symbol, "alert_type": a.alert_type}


@router.delete("/alerts/{alert_id}")
def delete_alert(alert_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    a = db.query(StockAlert).filter(StockAlert.id == alert_id, StockAlert.organization_id == ctx.org_id, StockAlert.user_id == ctx.user.id).first()
    if not a:
        raise api_error(404, "ALERT_NOT_FOUND", "Stock alert not found.")
    db.delete(a)
    db.commit()
    return {"deleted": True}
