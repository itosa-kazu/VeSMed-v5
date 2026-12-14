"""The formula language of §4 against hand calculation: every operation, precedence, parentheses, nesting."""
from __future__ import annotations

import math
import unittest

from v8 import expr


def val(text: str, **names) -> float:
    env = {k.replace("__", "."): v for k, v in names.items()}
    return expr.evaluate(expr.parse(text), lambda n: env[n])[0]


def sig(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


class Operations(unittest.TestCase):
    def test_each_operation(self):
        self.assertEqual(val("2 + 3"), 5.0)
        self.assertEqual(val("7 - 4"), 3.0)
        self.assertEqual(val("6 * 7"), 42.0)
        self.assertEqual(val("1 / 4"), 0.25)
        self.assertEqual(val("2 ^ 10"), 1024.0)
        self.assertEqual(val("-3"), -3.0)
        self.assertEqual(val("+3"), 3.0)

    def test_numbers_as_yaml_1_2_writes_them(self):
        self.assertEqual(val("1e-3"), 1e-3)
        self.assertEqual(val("1.0e-3 + 2E2"), 200.001)
        self.assertEqual(val(".5 + 5."), 5.5)

    def test_precedence_and_association(self):
        self.assertEqual(val("1 + 2 * 3"), 7.0)
        self.assertEqual(val("2 * 3 ^ 2"), 18.0)
        self.assertEqual(val("-2 ^ 2"), -4.0)          # minus binds looser than ^
        self.assertEqual(val("2 ^ 3 ^ 2"), 512.0)      # ^ is right-associative
        self.assertEqual(val("2 ^ -1"), 0.5)           # the exponent may carry a sign
        self.assertEqual(val("8 / 2 / 2"), 2.0)        # left to right
        self.assertEqual(val("10 - 4 - 3"), 3.0)
        self.assertEqual(val("2 * -3"), -6.0)
        self.assertEqual(val("1 - -1"), 2.0)

    def test_parentheses(self):
        self.assertEqual(val("(1 + 2) * 3"), 9.0)
        self.assertEqual(val("-(2 + 3)"), -5.0)
        self.assertEqual(val("((2))^(1 + 1)"), 4.0)
        self.assertEqual(val("(-2) ^ 2"), 4.0)

    def test_math_functions(self):
        self.assertAlmostEqual(val("exp(1)"), math.e, places=15)
        self.assertAlmostEqual(val("ln(10)"), math.log(10.0), places=15)
        self.assertAlmostEqual(val("log10(1000)"), 3.0, places=15)
        self.assertEqual(val("sqrt(2.25)"), 1.5)
        self.assertEqual(val("abs(-4.5)"), 4.5)
        self.assertAlmostEqual(val("tanh(0.5)"), math.tanh(0.5), places=15)

    def test_curves_with_their_parameters_in_table_order(self):
        x = 2.0
        self.assertAlmostEqual(val("hill(2, 1, 2)"), 4.0 / 5.0, places=15)
        self.assertAlmostEqual(val("inv_hill(2, 1, 2)"), 1.0 / 5.0, places=15)
        self.assertAlmostEqual(val("hill(2, 1, 2, 0.1, 0.6)"), 0.1 + 0.5 * 0.8, places=15)
        self.assertAlmostEqual(val("softplus(2, 1.5, 0.5)"), math.log1p(math.exp(0.25)) / 0.5, places=14)
        self.assertAlmostEqual(val("softplus(2)"), math.log1p(math.exp(2.0)), places=14)
        self.assertAlmostEqual(val("sigmoid(2, 1, 3)"), sig(3.0), places=15)
        self.assertAlmostEqual(val("sigmoid(2, 1, 3, 0.2, 0.4)"), 0.2 + 0.2 * sig(3.0), places=15)
        self.assertAlmostEqual(val("ratio_to_ref(2, 8)"), 0.25, places=15)
        self.assertAlmostEqual(val("inv_ratio_to_ref(2, 8)"), 4.0, places=15)
        self.assertAlmostEqual(val("inv_ratio_to_ref(2, 8, 2)"), 2.0, places=15)
        self.assertAlmostEqual(val("exp(2, 0.5, 1)"), math.exp(0.5), places=15)
        self.assertAlmostEqual(val("exp_log_cap(2, -1)"), math.exp(-2.0), places=15)
        self.assertAlmostEqual(val("ln(2, 4, 6)"), math.log(2.0), places=15)
        self.assertAlmostEqual(val("power(2, 3)"), 8.0, places=15)
        self.assertAlmostEqual(val("power(2, 3, 4)"), 0.125, places=15)
        self.assertAlmostEqual(val("tanh(2, 1, 0.5, 0, 1)"), 0.5 + 0.5 * math.tanh(0.5), places=15)
        self.assertAlmostEqual(val("linear(2, 1, 3, 0.5)"), 3.5, places=15)
        self.assertEqual(val("one_minus(0.25)"), 0.75)
        self.assertAlmostEqual(val("hill(x, 1, 2)", x=x), 0.8, places=15)

    def test_parameters_may_be_constant_formulas(self):
        self.assertAlmostEqual(val("sigmoid(0, -1, 2 * 0.5)"), sig(1.0), places=15)

    def test_nested_functions_and_names(self):
        self.assertEqual(val("sqrt(abs(-16)) + exp(ln(3))"), 7.0)
        got = val("a.x * exp(b.y) / (1 + hill(a.x, 2, 1))", a__x=2.0, b__y=math.log(3.0))
        self.assertAlmostEqual(got, 2.0 * 3.0 / 1.5, places=14)
        tape = expr.parse("a.x + a.x * b.y_z2")
        self.assertEqual(tape.names, ("a.x", "b.y_z2"))

    def test_out_of_domain_gives_nan_or_inf_not_an_exception(self):
        self.assertTrue(math.isnan(val("ln(-1)")))
        self.assertTrue(math.isinf(val("1 / 0")))
        self.assertTrue(math.isnan(val("sqrt(-1)")))


class Errors(unittest.TestCase):
    def check(self, text: str, words: str):
        with self.assertRaises(expr.ExprError) as ctx:
            expr.parse(text)
        self.assertIn(words, ctx.exception.message)

    def test_unreadable_formulas_say_where_and_why(self):
        self.check("", "式子是空的")
        self.check("2 ** 3", "约定 4 的乘方写 ^")
        self.check("2 +", "读到的是式子的末尾")
        self.check("(1 + 2", "要 ')'")
        self.check("1 2", "第 3 个字符处多出来")
        self.check("a $ b", "第 3 个字符起认不出：'$ b'")
        self.check("max(1, 2)", "函数 max 不在约定 4 的名单里")
        self.check("hil(1, 2, 3)", "（最像：hill）")
        self.check("hill(x, 1)", "要写 n（约定 2.3 没给默认值）")
        self.check("hill(x, a.b, 2)", "参数 K 读了名字")
        self.check("hill(x, -1, 2)", "hill 的 K 要 > 0")
        self.check("sqrt(1, 2)", "sqrt 只收一个参数")
        self.check("one_minus(x, 1)", "最多 1 个参数")
        self.check("ln(x, 1 / 0)", "不是有限数")


if __name__ == "__main__":
    unittest.main()
