from __future__ import annotations

from typing import Dict, List, Set


ROLE_DEFINITIONS: List[Dict] = [
    {
        "name": "owner",
        "label": "Owner",
        "description": "Billing, organization deletion, and all admin privileges.",
        "permissions": [
            "org:read", "org:write", "org:delete", "billing:read", "billing:write",
            "member:read", "member:write", "member:invite",
            "project:read", "project:write", "project:delete",
            "dataset:read", "dataset:write", "dataset:confirm",
            "model:read", "model:write", "model:publish",
            "scenario:read", "scenario:write",
            "run:read", "run:create", "run:cancel",
            "report:read", "report:export", "report:share",
            "comment:write", "approval:decide",
            "audit:read", "audit:export",
            "integration:read", "integration:write",
            "copilot:use",
        ],
    },
    {
        "name": "admin",
        "label": "Admin",
        "description": "Manage members, integrations, policies, and projects.",
        "permissions": [
            "org:read", "org:write", "billing:read",
            "member:read", "member:write", "member:invite",
            "project:read", "project:write", "project:delete",
            "dataset:read", "dataset:write", "dataset:confirm",
            "model:read", "model:write", "model:publish",
            "scenario:read", "scenario:write",
            "run:read", "run:create", "run:cancel",
            "report:read", "report:export", "report:share",
            "comment:write", "approval:decide",
            "audit:read", "audit:export",
            "integration:read", "integration:write",
            "copilot:use",
        ],
    },
    {
        "name": "model_builder",
        "label": "Model Builder",
        "description": "Create and edit models, datasets, and scenarios.",
        "permissions": [
            "org:read", "member:read",
            "project:read", "project:write",
            "dataset:read", "dataset:write", "dataset:confirm",
            "model:read", "model:write", "model:publish",
            "scenario:read", "scenario:write",
            "run:read", "run:create", "run:cancel",
            "report:read", "report:export",
            "comment:write",
            "copilot:use",
        ],
    },
    {
        "name": "analyst",
        "label": "Analyst",
        "description": "Run simulations and view authorized results.",
        "permissions": [
            "org:read", "member:read",
            "project:read",
            "dataset:read",
            "model:read",
            "scenario:read", "scenario:write",
            "run:read", "run:create", "run:cancel",
            "report:read", "report:export",
            "comment:write",
            "copilot:use",
        ],
    },
    {
        "name": "viewer",
        "label": "Viewer",
        "description": "Read-only access to granted projects and approved reports.",
        "permissions": [
            "org:read",
            "project:read",
            "dataset:read",
            "model:read",
            "scenario:read",
            "run:read",
            "report:read",
        ],
    },
    {
        "name": "auditor",
        "label": "Auditor",
        "description": "Read-only access to audit events and approved artifacts.",
        "permissions": [
            "org:read",
            "member:read",
            "project:read",
            "run:read",
            "report:read",
            "audit:read", "audit:export",
        ],
    },
]

ROLE_PERMISSIONS: Dict[str, Set[str]] = {
    r["name"]: set(r["permissions"]) for r in ROLE_DEFINITIONS
}

ALL_PERMISSIONS: Set[str] = set().union(*ROLE_PERMISSIONS.values())


def has_permission(role_name: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role_name, set())


PLAN_LIMITS: Dict[str, Dict] = {
    "starter": {
        "label": "Starter",
        "monthly_price_usd": 0,
        "max_seats": 5,
        "max_projects": 5,
        "max_runs_per_month": 200,
        "max_dataset_mb": 15,
        "max_mc_iterations": 5000,
        "max_ai_calls_per_month": 100,
        "features": ["deterministic", "monte_carlo", "csv_export", "pdf_export"],
    },
    "professional": {
        "label": "Professional",
        "monthly_price_usd": 79,
        "max_seats": 15,
        "max_projects": 25,
        "max_runs_per_month": 1500,
        "max_dataset_mb": 50,
        "max_mc_iterations": 25000,
        "max_ai_calls_per_month": 1000,
        "features": ["deterministic", "monte_carlo", "sensitivity", "sweep", "csv_export", "pdf_export"],
    },
    "team": {
        "label": "Team",
        "monthly_price_usd": 249,
        "max_seats": 50,
        "max_projects": 100,
        "max_runs_per_month": 10000,
        "max_dataset_mb": 100,
        "max_mc_iterations": 25000,
        "max_ai_calls_per_month": 5000,
        "features": ["deterministic", "monte_carlo", "sensitivity", "sweep", "approvals", "share_links", "webhooks"],
    },
    "enterprise": {
        "label": "Enterprise",
        "monthly_price_usd": 999,
        "max_seats": 500,
        "max_projects": 1000,
        "max_runs_per_month": 100000,
        "max_dataset_mb": 250,
        "max_mc_iterations": 25000,
        "max_ai_calls_per_month": 50000,
        "features": ["all", "sso_ready", "audit_export", "custom_retention", "dedicated_worker"],
    },
}
