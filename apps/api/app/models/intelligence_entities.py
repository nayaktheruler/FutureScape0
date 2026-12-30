from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class BusinessAnalysis(Base):
    __tablename__ = "business_analyses"
    __table_args__ = (Index("ix_biz_analyses_org_created", "organization_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    industry: Mapped[str] = mapped_column(String(120), default="Unknown", nullable=False)
    business_model: Mapped[str] = mapped_column(String(120), default="Unknown", nullable=False)
    geography: Mapped[str] = mapped_column(String(120), default="Unknown", nullable=False)
    customer_segment: Mapped[str] = mapped_column(String(180), default="Unknown", nullable=False)
    stage: Mapped[str] = mapped_column(String(80), default="Unknown", nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    inputs_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    metrics_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    scenarios_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    extracted_doc_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    document_storage_key: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    document_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    injection_flags_json: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    viability_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    assessment_label: Mapped[str] = mapped_column(String(40), default="INSUFFICIENT EVIDENCE", nullable=False)
    confidence_level: Mapped[str] = mapped_column(String(24), default="low", nullable=False)
    strengths_json: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    weaknesses_json: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    risks_json: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    missing_info_json: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    next_steps_json: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    ml_model_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    ml_prediction_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class BusinessResearchSource(Base):
    __tablename__ = "business_research_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    analysis_id: Mapped[str] = mapped_column(String(36), ForeignKey("business_analyses.id", ondelete="CASCADE"), nullable=False, index=True)
    source_name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    publication_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    retrieved_date: Mapped[str] = mapped_column(String(32), nullable=False)
    finding: Mapped[str] = mapped_column(Text, nullable=False)
    relevance: Mapped[str] = mapped_column(Text, default="", nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(32), default="user_provided", nullable=False)  # verified, user_provided, model_estimate, assumption
    confidence: Mapped[str] = mapped_column(String(24), default="medium", nullable=False)
    limitations: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class MLModelRecord(Base):
    __tablename__ = "ml_model_records"
    __table_args__ = (Index("ix_ml_models_org_created", "organization_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    task_type: Mapped[str] = mapped_column(String(40), nullable=False)  # classification, regression
    algorithm: Mapped[str] = mapped_column(String(80), nullable=False)
    target_column: Mapped[str] = mapped_column(String(100), nullable=False)
    feature_columns_json: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    dataset_name: Mapped[str] = mapped_column(String(200), nullable=False)
    dataset_source: Mapped[str] = mapped_column(String(255), default="user_uploaded", nullable=False)
    dataset_license: Mapped[str] = mapped_column(String(120), default="customer_owned", nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    split_strategy: Mapped[str] = mapped_column(String(64), default="stratified_holdout", nullable=False)
    random_seed: Mapped[int] = mapped_column(Integer, default=42, nullable=False)
    class_balance_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    metrics_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    baseline_metrics_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    feature_importance_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    warnings_json: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    limitations: Mapped[str] = mapped_column(Text, default="", nullable=False)
    artifact_key: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    version_tag: Mapped[str] = mapped_column(String(40), default="v1", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="trained", nullable=False)  # trained, insufficient_data, failed
    training_consent_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class StockInstrument(Base):
    __tablename__ = "stock_instruments"
    __table_args__ = (UniqueConstraint("symbol", "exchange", name="uq_stock_symbol_exchange"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    symbol: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    exchange: Mapped[str] = mapped_column(String(20), nullable=False, default="NSE")
    name: Mapped[str] = mapped_column(String(220), nullable=False)
    sector: Mapped[str] = mapped_column(String(120), default="Unknown", nullable=False)
    industry: Mapped[str] = mapped_column(String(120), default="Unknown", nullable=False)
    asset_class: Mapped[str] = mapped_column(String(32), default="equity", nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class MarketDataSnapshot(Base):
    __tablename__ = "market_data_snapshots"
    __table_args__ = (Index("ix_mkt_snap_sym_ret", "symbol", "exchange", "retrieved_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    symbol: Mapped[str] = mapped_column(String(40), nullable=False)
    exchange: Mapped[str] = mapped_column(String(20), nullable=False, default="NSE")
    data_kind: Mapped[str] = mapped_column(String(32), nullable=False, default="quote")  # quote, fundamentals, index, news
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    freshness: Mapped[str] = mapped_column(String(32), default="delayed", nullable=False)  # real_time, delayed, end_of_day
    payload_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class StockPriceBar(Base):
    __tablename__ = "stock_price_bars"
    __table_args__ = (
        UniqueConstraint("symbol", "exchange", "bar_date", "provider", name="uq_bar_sym_ex_date_prov"),
        Index("ix_bars_sym_date", "symbol", "exchange", "bar_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    symbol: Mapped[str] = mapped_column(String(40), nullable=False)
    exchange: Mapped[str] = mapped_column(String(20), nullable=False, default="NSE")
    bar_date: Mapped[str] = mapped_column(String(32), nullable=False)
    open: Mapped[float] = mapped_column(Float, nullable=False)
    high: Mapped[float] = mapped_column(Float, nullable=False)
    low: Mapped[float] = mapped_column(Float, nullable=False)
    close: Mapped[float] = mapped_column(Float, nullable=False)
    volume: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)


class StockWatchlist(Base):
    __tablename__ = "stock_watchlists"
    __table_args__ = (UniqueConstraint("organization_id", "user_id", "symbol", "exchange", name="uq_watch_user_sym"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(40), nullable=False)
    exchange: Mapped[str] = mapped_column(String(20), nullable=False, default="NSE")
    name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    notes: Mapped[str] = mapped_column(String(400), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class StockAlert(Base):
    __tablename__ = "stock_alerts"
    __table_args__ = (Index("ix_stock_alerts_org_user", "organization_id", "user_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(40), nullable=False)
    exchange: Mapped[str] = mapped_column(String(20), nullable=False, default="NSE")
    alert_type: Mapped[str] = mapped_column(String(40), nullable=False)  # price_above, price_below, pct_move, volume, announcement, news
    threshold_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    note: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    triggered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
