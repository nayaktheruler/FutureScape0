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
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class BusinessProfile(Base):
    __tablename__ = "business_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    industry_pack: Mapped[str] = mapped_column(String(40), default="startup", nullable=False)
    available_capital: Mapped[float] = mapped_column(Float, default=250000.0, nullable=False)
    monthly_revenue: Mapped[float] = mapped_column(Float, default=42000.0, nullable=False)
    monthly_expenses: Mapped[float] = mapped_column(Float, default=56000.0, nullable=False)
    monthly_growth_rate: Mapped[float] = mapped_column(Float, default=0.06, nullable=False)
    monthly_churn_rate: Mapped[float] = mapped_column(Float, default=0.04, nullable=False)
    customer_count: Mapped[int] = mapped_column(Integer, default=180, nullable=False)
    marketing_spend_monthly: Mapped[float] = mapped_column(Float, default=9000.0, nullable=False)
    employee_count: Mapped[int] = mapped_column(Integer, default=6, nullable=False)
    salaries_monthly: Mapped[float] = mapped_column(Float, default=32000.0, nullable=False)
    operating_costs_monthly: Mapped[float] = mapped_column(Float, default=15000.0, nullable=False)
    inventory_value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    other_obligations_monthly: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    updated_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    data_source_note: Mapped[str] = mapped_column(String(200), default="User-entered baseline", nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class DigitalTwinSnapshot(Base):
    __tablename__ = "digital_twin_snapshots"
    __table_args__ = (Index("ix_twin_org_created", "organization_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    state_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    completeness_score: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
    missing_fields_json: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class RiskAlert(Base):
    __tablename__ = "risk_alerts"
    __table_args__ = (Index("ix_alerts_org_status", "organization_id", "status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False)  # runway, burn, churn, revenue, expense, inventory
    severity: Mapped[str] = mapped_column(String(20), nullable=False)  # low, medium, high, critical
    metric_name: Mapped[str] = mapped_column(String(100), nullable=False)
    current_value: Mapped[float] = mapped_column(Float, nullable=False)
    threshold_value: Mapped[float] = mapped_column(Float, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_data_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open", nullable=False)  # open, acknowledged, resolved
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class DecisionMemory(Base):
    __tablename__ = "decision_memories"
    __table_args__ = (Index("ix_decisions_org_created", "organization_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    objective: Mapped[str] = mapped_column(Text, default="", nullable=False)
    chosen_option: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    expected_profit: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    expected_runway_months: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    actual_profit: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    actual_runway_months: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    assumptions_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    alternatives_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    lessons_learned: Mapped[str] = mapped_column(Text, default="", nullable=False)
    regret_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)  # active, reviewed, archived
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class CompetitorRecord(Base):
    __tablename__ = "competitor_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    website: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    pricing_summary: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    product_comparison: Mapped[str] = mapped_column(Text, default="", nullable=False)
    recent_announcement: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_url: Mapped[str] = mapped_column(String(400), default="", nullable=False)
    collected_date: Mapped[str] = mapped_column(String(32), nullable=False)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class MarketEstimate(Base):
    __tablename__ = "market_estimates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    segment_name: Mapped[str] = mapped_column(String(180), nullable=False)
    total_accounts: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    serviceable_pct: Mapped[float] = mapped_column(Float, default=20.0, nullable=False)
    obtainable_share_pct: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    annual_arpu: Mapped[float] = mapped_column(Float, default=1200.0, nullable=False)
    tam_value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    sam_value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    som_value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    data_source: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    estimate_type: Mapped[str] = mapped_column(String(32), default="estimate", nullable=False)  # verified, estimate
    assumptions_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class ActionPlanTask(Base):
    __tablename__ = "action_plan_tasks"
    __table_args__ = (Index("ix_actions_org_status", "organization_id", "completion_status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    priority: Mapped[str] = mapped_column(String(24), default="medium", nullable=False)  # low, medium, high, critical
    owner_name: Mapped[str] = mapped_column(String(120), default="Founder", nullable=False)
    deadline: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    expected_outcome: Mapped[str] = mapped_column(Text, default="", nullable=False)
    related_run_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    approval_status: Mapped[str] = mapped_column(String(32), default="pending_approval", nullable=False)  # pending_approval, approved, rejected
    completion_status: Mapped[str] = mapped_column(String(32), default="todo", nullable=False)  # todo, in_progress, done
    approved_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)
