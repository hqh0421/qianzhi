"""calculator 节点安全求值器测试(2026-08-27 安全修复回归)。

覆盖 security-tests/v1/poc1_calculator_eval_escape.py 中的逃逸载荷,
确保 dunder 链/属性访问/名称查找全部被白名单拒绝。
"""

import pytest

from app.core.nodes.handlers._calculator import UnsafeExpressionError, safe_eval_expression


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("1+2*3", 7),
        ("(1+2)*3", 9),
        ("2**10", 1024),
        ("10 % 3", 1),
        ("7 // 2", 3),
        ("-5 + 2", -3),
        ("sqrt(16)", 4.0),
        ("max(1, 2, 3)", 3),
        ("min(4, 5)", 4),
        ("abs(-2)", 2),
        ("gcd(12, 8)", 4),
        ("round(3.14159, 2)", 3.14),
        ("pi", pytest.approx(3.141592653589793)),
        ("2 * e", pytest.approx(5.43656365691809)),
        ("log(e)", pytest.approx(1.0)),
    ],
)
def test_allowed_expressions(expression, expected):
    assert safe_eval_expression(expression) == expected


@pytest.mark.parametrize(
    "payload",
    [
        # PoC-1 的逃逸载荷(逐字)
        "().__class__.__bases__[0].__subclasses__()",
        "().__class__.__bases__[0].__subclasses__()[204].__init__.__globals__['os'].popen('id').read()",
        # 属性访问 / 下标 / 名称查找
        "pi.__class__",
        "abs.__globals__",
        "os",
        "__import__('os')",
        "getattr(abs, '__globals__')",
        "open('/etc/passwd')",
        "[x for x in (1,)]",
        "(lambda: 1)()",
        "'a' + 'b'",
        "b'x'",
        "True + 1",
        # 关键字参数调用
        "round(3.5, ndigits=1)",
        # 语法结构
        "1 if True else 0",
        "x := 1",
    ],
)
def test_malicious_or_disallowed_payloads_rejected(payload):
    with pytest.raises(UnsafeExpressionError):
        safe_eval_expression(payload)


def test_pow_exponent_bounded():
    with pytest.raises(UnsafeExpressionError):
        safe_eval_expression("10 ** 99999999")
    # 边界内允许
    assert safe_eval_expression("2 ** 100") == 2**100


def test_overlong_expression_rejected():
    with pytest.raises(UnsafeExpressionError):
        safe_eval_expression("1+" * 5000)


def test_division_by_zero_surfaces_as_zero_division():
    with pytest.raises(ZeroDivisionError):
        safe_eval_expression("1/0")
