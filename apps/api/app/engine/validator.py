from __future__ import annotations

from collections import defaultdict, deque
from typing import Any, Dict, List

from app.engine.safe_parser import UnsafeFormulaError, evaluate_formula, extract_formula_variables


def validate_model_spec(
    variables: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    horizon_months: int = 12,
) -> Dict[str, Any]:
    """Validate a model graph for safety, missing references, cycles, ranges, and divisibility."""
    errors: List[Dict[str, str]] = []
    warnings: List[Dict[str, str]] = []

    if horizon_months < 1 or horizon_months > 120:
        errors.append({"code": "INVALID_HORIZON", "message": "Planning horizon must be between 1 and 120 months."})

    var_map: Dict[str, Dict[str, Any]] = {}
    for v in variables:
        key = v.get("variable_key", "").strip()
        if not key:
            errors.append({"code": "MISSING_KEY", "message": "Every variable must have a stable variable_key."})
            continue
        if key in var_map:
            errors.append({"code": "DUPLICATE_KEY", "message": f"Duplicate variable key '{key}'."})
            continue
        var_map[key] = v

    # Range & default checks
    defaults: Dict[str, float] = {}
    for key, v in var_map.items():
        min_v = v.get("min_value")
        max_v = v.get("max_value")
        default_v = v.get("default_value")
        if min_v is not None and max_v is not None and min_v > max_v:
            errors.append({"code": "INVALID_RANGE", "message": f"Variable '{key}': min_value ({min_v}) > max_value ({max_v})."})
        if default_v is not None:
            defaults[key] = float(default_v)
            if min_v is not None and default_v < min_v:
                errors.append({"code": "OUT_OF_RANGE", "message": f"Variable '{key}': default ({default_v}) < min ({min_v})."})
            if max_v is not None and default_v > max_v:
                errors.append({"code": "OUT_OF_RANGE", "message": f"Variable '{key}': default ({default_v}) > max ({max_v})."})
        if not v.get("unit"):
            warnings.append({"code": "MISSING_UNIT", "message": f"Variable '{key}' has no unit specified."})
        if v.get("source") == "illustrative_default" and v.get("confidence") == "low":
            warnings.append({"code": "LOW_CONFIDENCE_ASSUMPTION", "message": f"Variable '{key}' uses a low-confidence illustrative default."})

    # Formula safety & dependency checks
    adj: Dict[str, List[str]] = defaultdict(list)
    indegree: Dict[str, int] = {k: 0 for k in var_map}
    formula_vars: List[str] = []

    for key, v in var_map.items():
        formula = v.get("formula")
        if formula:
            formula_vars.append(key)
            try:
                refs = extract_formula_variables(formula)
            except UnsafeFormulaError as exc:
                errors.append({"code": "UNSAFE_FORMULA", "message": f"Variable '{key}': {exc}"})
                continue
            for ref in refs:
                if ref not in var_map:
                    errors.append({"code": "MISSING_REFERENCE", "message": f"Variable '{key}' references unknown variable '{ref}'."})
                elif ref == key:
                    errors.append({"code": "SELF_CYCLE", "message": f"Variable '{key}' references itself."})
                else:
                    adj[ref].append(key)
                    indegree[key] += 1

    # Edge reference check
    for e in edges:
        src = e.get("source_key", "")
        tgt = e.get("target_key", "")
        if src not in var_map or tgt not in var_map:
            warnings.append({"code": "DANGLING_EDGE", "message": f"Edge '{src}' -> '{tgt}' references missing variable."})

    # Cycle detection (Kahn's topological sort)
    q = deque([k for k, deg in indegree.items() if deg == 0])
    topo: List[str] = []
    while q:
        node = q.popleft()
        topo.append(node)
        for nxt in adj[node]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                q.append(nxt)

    if len(topo) != len(var_map):
        cycle_nodes = sorted([k for k, deg in indegree.items() if deg > 0])
        errors.append({"code": "DEPENDENCY_CYCLE", "message": f"Circular dependency detected among: {cycle_nodes}."})
    else:
        # Test-evaluate formulas in topological order using default values
        eval_ctx = dict(defaults)
        for key in topo:
            formula = var_map[key].get("formula")
            if formula:
                try:
                    eval_ctx[key] = evaluate_formula(formula, eval_ctx)
                except UnsafeFormulaError as exc:
                    errors.append({"code": "FORMULA_EVAL_ERROR", "message": f"Variable '{key}': {exc}"})

    # Domain-specific sanity check for unit economics
    if "cac_base" in defaults and defaults["cac_base"] <= 0:
        errors.append({"code": "DIV_BY_ZERO", "message": "cac_base must be strictly positive to avoid division by zero."})
    if "reference_price" in defaults and defaults["reference_price"] <= 0:
        errors.append({"code": "DIV_BY_ZERO", "message": "reference_price must be strictly positive."})
    if "price" in defaults and "variable_cost_per_unit" in defaults:
        if defaults["price"] <= defaults["variable_cost_per_unit"]:
            warnings.append({"code": "NEGATIVE_UNIT_MARGIN", "message": "Selling price is less than or equal to variable cost per unit (negative/zero contribution margin)."})

    return {
        "valid": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "topological_order": topo if len(topo) == len(var_map) else [],
        "variable_count": len(var_map),
        "formula_count": len(formula_vars),
    }
