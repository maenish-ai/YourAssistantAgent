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
_SYMBOLS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫×÷−٪', '01234567890123456789.*/-%')

_EXPRESSION = re.compile(r'[0-9.()+*/ \t-]+')
_DECIMAL = r'[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)'
_PERCENT_OF = re.compile(rf'({_DECIMAL})\s*%\s*(?:من|of)\s+({_DECIMAL})', re.IGNORECASE)
_SPOKEN_REQUEST = re.compile(
    r'(?:احسب(?:\s+لي)?|أحسب(?:\s+لي)?|كم\s+يساوي|قديش\s+بيطلع|calculate)'
    r'\s+(.+?)[؟?]?',
    flags=re.IGNORECASE,
)


def requested_expression(text: str) -> str | None:
    """Recognize explicit calculation commands and simple spoken requests."""
    parts = text.split(maxsplit=1)
    if parts and parts[0].casefold() in {'/calc', '/احسب'}:
        return parts[1] if len(parts) == 2 else ''
    match = _SPOKEN_REQUEST.fullmatch(text)
    if match:
        expression = match[1].strip()
        normalized = expression.translate(_SYMBOLS)
        if _PERCENT_OF.fullmatch(normalized) or (
            _EXPRESSION.fullmatch(normalized) and re.search(r'[0-9].*[+*/-].*[0-9]', normalized)
        ):
            return expression
    return None


def calculate(expression: str) -> str:
    expression = expression.translate(_SYMBOLS).strip()
    if not 1 <= len(expression) <= 160:
        raise ValueError('Unsupported arithmetic expression')
    percent = _PERCENT_OF.fullmatch(expression)
    if percent:
        expression = f'({percent[1]}/100)*({percent[2]})'
    elif not _EXPRESSION.fullmatch(expression):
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
