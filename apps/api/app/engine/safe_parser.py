from __future__ import annotations

import ast
import math
from typing import Any, Callable, Dict, Set


class UnsafeFormulaError(ValueError):
    """Raised when a formula contains disallowed syntax, functions, or exceeds safety limits."""


_MAX_FORMULA_LEN = 500
_MAX_AST_NODES = 80
_MAX_EXPONENT = 20.0

_SAFE_BINOPS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b if b != 0 else float("nan"),
    ast.Mod: lambda a, b: a % b if b != 0 else float("nan"),
}

_SAFE_UNARYOPS = {
    ast.UAdd: lambda a: +a,
    ast.USub: lambda a: -a,
    ast.Not: lambda a: 0.0 if a else 1.0,
}

_SAFE_CMPOPS = {
    ast.Eq: lambda a, b: 1.0 if a == b else 0.0,
    ast.NotEq: lambda a, b: 1.0 if a != b else 0.0,
    ast.Lt: lambda a, b: 1.0 if a < b else 0.0,
    ast.LtE: lambda a, b: 1.0 if a <= b else 0.0,
    ast.Gt: lambda a, b: 1.0 if a > b else 0.0,
    ast.GtE: lambda a, b: 1.0 if a >= b else 0.0,
}


def _safe_clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _safe_if_else(cond: float, when_true: float, when_false: float) -> float:
    return when_true if cond != 0 else when_false


def _safe_log(x: float) -> float:
    return math.log(x) if x > 0 else float("nan")


def _safe_sqrt(x: float) -> float:
    return math.sqrt(x) if x >= 0 else float("nan")


def _safe_exp(x: float) -> float:
    if x > 50:
        return math.exp(50)
    if x < -50:
        return 0.0
    return math.exp(x)


def _safe_div(a: float, b: float, default: float = 0.0) -> float:
    return a / b if abs(b) > 1e-12 else default


_SAFE_FUNCS: Dict[str, Callable[..., float]] = {
    "min": min,
    "max": max,
    "abs": abs,
    "round": lambda x, n=0: round(x, int(n)),
    "sqrt": _safe_sqrt,
    "exp": _safe_exp,
    "log": _safe_log,
    "clip": _safe_clip,
    "if_else": _safe_if_else,
    "safe_div": _safe_div,
}


def parse_formula(expression: str) -> ast.Expression:
    if not expression or not expression.strip():
        raise UnsafeFormulaError("Formula cannot be empty.")
    if len(expression) > _MAX_FORMULA_LEN:
        raise UnsafeFormulaError(f"Formula exceeds maximum length of {_MAX_FORMULA_LEN} characters.")

    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError as exc:
        raise UnsafeFormulaError(f"Invalid formula syntax: {exc.msg}") from exc

    node_count = 0
    for node in ast.walk(tree):
        node_count += 1
        if node_count > _MAX_AST_NODES:
            raise UnsafeFormulaError(f"Formula exceeds maximum complexity ({_MAX_AST_NODES} AST nodes).")

        if isinstance(
            node,
            (
                ast.Expression,
                ast.BinOp,
                ast.UnaryOp,
                ast.Compare,
                ast.IfExp,
                ast.Call,
                ast.Name,
                ast.Load,
                ast.Constant,
                ast.Add,
                ast.Sub,
                ast.Mult,
                ast.Div,
                ast.Mod,
                ast.Pow,
                ast.UAdd,
                ast.USub,
                ast.Not,
                ast.Eq,
                ast.NotEq,
                ast.Lt,
                ast.LtE,
                ast.Gt,
                ast.GtE,
            ),
        ):
            if isinstance(node, ast.Constant):
                if not isinstance(node.value, (int, float)) or isinstance(node.value, bool):
                    raise UnsafeFormulaError(f"Disallowed literal type in formula: {type(node.value).__name__}")
                if math.isnan(float(node.value)) or math.isinf(float(node.value)):
                    raise UnsafeFormulaError("NaN and Infinity literals are not allowed.")
            elif isinstance(node, ast.Call):
                if not isinstance(node.func, ast.Name) or node.func.id not in _SAFE_FUNCS:
                    fn_name = getattr(node.func, "id", "<expr>")
                    raise UnsafeFormulaError(f"Disallowed function call: '{fn_name}'. Allowed: {sorted(_SAFE_FUNCS)}")
                if node.keywords:
                    raise UnsafeFormulaError("Keyword arguments are not supported in formulas.")
            elif isinstance(node, ast.Name):
                if node.id.startswith("__") or node.id.startswith("_"):
                    raise UnsafeFormulaError(f"Disallowed identifier: '{node.id}'.")
        else:
            raise UnsafeFormulaError(f"Disallowed syntax element in formula: {type(node).__name__}")

    return tree


def extract_formula_variables(expression: str) -> Set[str]:
    tree = parse_formula(expression)
    refs: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id not in _SAFE_FUNCS:
            refs.add(node.id)
    return refs


def evaluate_formula(expression: str, context: Dict[str, Any]) -> float:
    """Safely evaluate a validated mathematical formula against a numeric variable dict."""
    tree = parse_formula(expression)

    def _eval(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id not in context:
                raise UnsafeFormulaError(f"Unknown variable reference: '{node.id}'")
            val = float(context[node.id])
            return val
        if isinstance(node, ast.UnaryOp):
            op = _SAFE_UNARYOPS.get(type(node.op))
            if op is None:
                raise UnsafeFormulaError(f"Unsupported unary operator: {type(node.op).__name__}")
            return float(op(_eval(node.operand)))
        if isinstance(node, ast.BinOp):
            if isinstance(node.op, ast.Pow):
                base = _eval(node.left)
                exp = _eval(node.right)
                if abs(exp) > _MAX_EXPONENT:
                    raise UnsafeFormulaError(f"Exponent {exp} exceeds safe limit ±{_MAX_EXPONENT}.")
                if base < 0 and not float(exp).is_integer():
                    return float("nan")
                return float(base**exp)
            op = _SAFE_BINOPS.get(type(node.op))
            if op is None:
                raise UnsafeFormulaError(f"Unsupported binary operator: {type(node.op).__name__}")
            return float(op(_eval(node.left), _eval(node.right)))
        if isinstance(node, ast.Compare):
            if len(node.ops) != 1 or len(node.comparators) != 1:
                raise UnsafeFormulaError("Chained comparisons are not supported.")
            cmp_fn = _SAFE_CMPOPS.get(type(node.ops[0]))
            if cmp_fn is None:
                raise UnsafeFormulaError(f"Unsupported comparison operator: {type(node.ops[0]).__name__}")
            return float(cmp_fn(_eval(node.left), _eval(node.comparators[0])))
        if isinstance(node, ast.IfExp):
            cond = _eval(node.test)
            return _eval(node.body) if cond != 0 else _eval(node.orelse)
        if isinstance(node, ast.Call):
            fn = _SAFE_FUNCS[node.func.id]  # validated in parse_formula
            args = [_eval(a) for a in node.args]
            return float(fn(*args))
        raise UnsafeFormulaError(f"Cannot evaluate AST node: {type(node).__name__}")

    result = _eval(tree)
    if math.isnan(result) or math.isinf(result):
        raise UnsafeFormulaError(f"Formula '{expression}' produced non-finite value ({result}).")
    return result
