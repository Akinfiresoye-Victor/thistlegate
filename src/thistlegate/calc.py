"""Safe arithmetic over values taken from files. No eval, no typed-in numbers."""
import ast
from decimal import Decimal


class UnsafeExpression(Exception):
    pass


def safe_calc(expr, inputs):
    """inputs: name -> (Decimal, unit). Returns (Decimal, unit)."""
    if not isinstance(expr, str) or not expr.strip() or len(expr) > 200:
        raise UnsafeExpression("empty or too long")
    try:
        tree = ast.parse(expr, mode="eval").body
    except SyntaxError as e:
        raise UnsafeExpression("syntax error") from e

    def ev(n):
        if isinstance(n, ast.Name) and n.id in inputs:
            return inputs[n.id]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            v, u = ev(n.operand)
            return -v, u
        if isinstance(n, ast.BinOp):
            (a, ua), (b, ub) = ev(n.left), ev(n.right)
            if isinstance(n.op, (ast.Add, ast.Sub)) and ua == ub:
                return (a + b if isinstance(n.op, ast.Add) else a - b), ua
            if isinstance(n.op, ast.Mult) and (ua is None or ub is None) and "%" not in (ua, ub):
                return a * b, ua or ub
            if isinstance(n.op, ast.Div) and b != 0 and (ua == ub or ub is None):
                return a / b, None if ua == ub else ua
        raise UnsafeExpression("not allowed (typed number, unknown name or mixed units)")

    return ev(tree)
