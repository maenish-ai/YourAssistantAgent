"""Evaluate bounded arithmetic locally without evaluating Python code."""
import ast
from decimal import Decimal, DecimalException, localcontext
import operator
import re

_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_SYMBOLS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫×÷−', '01234567890123456789.*/-')


def calculate(expression: str) -> str:
    expression = expression.translate(_SYMBOLS).strip()
    if not 1 <= len(expression) <= 160 or not re.fullmatch(r'[0-9.()+*/ \t-]+', expression):
        raise ValueError('Unsupported arithmetic expression')

    def evaluate(node):
        if type(node) is ast.Constant and type(node.value) in (int, float):
            return Decimal(ast.get_source_segment(expression, node))
        if type(node) is ast.UnaryOp and type(node.op) in (ast.UAdd, ast.USub):
            value = evaluate(node.operand)
            return value if type(node.op) is ast.UAdd else -value
        if type(node) is ast.BinOp and type(node.op) in _OPERATORS:
            return _OPERATORS[type(node.op)](evaluate(node.left), evaluate(node.right))
        raise ValueError('Unsupported arithmetic operator')

    try:
        tree = ast.parse(expression, mode='eval')
        with localcontext() as context:
            context.prec = 34
            result = evaluate(tree.body)
            if not result:
                return '0'
            return format(result.normalize(), 'f')
    except (SyntaxError, DecimalException, RecursionError) as exc:
        raise ValueError('Invalid arithmetic expression') from exc
