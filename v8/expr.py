"""The formula language of ``derived.expr`` (写法约定 定稿 §4), parsed by hand: no eval, no exec.

What a formula may hold (§4, word for word): numbers, names, ``+ - * / ^``,
parentheses, ``exp``, ``ln``, ``log10``, ``sqrt``, ``abs`` and every curve of
§2.3 written as a function, e.g. ``hill(x, K, n)``.  Nothing else is read.

How it is read (where §4 does not spell it out, the most literal reading; each
one is listed in the handback):
- precedence: ``^`` binds tightest and is right-associative (``a^b^c`` is
  ``a^(b^c)``); then a leading minus or plus (``-x^2`` is ``-(x^2)``,
  ``2^-1`` is ``2^(-1)``); then ``* /``; then ``+ -``; equal levels left to right;
- a curve's arguments after the first are its parameters in the order of the
  §2.3 table (``sigmoid(x, midpoint, slope, floor, ceil)``, ``softplus(x,
  threshold, slope)``, ``power(x, exponent, ref)`` ...); trailing optional ones
  may be left out and take the table's defaults; parameters must not read a
  name (they are numbers in §2.3); ``exp(x)``, ``ln(x)``, ``tanh(x)`` are the
  curves with their defaults, which are the plain functions;
- a name is ``letters, digits, _`` segments joined by dots, starting with a
  letter or ``_``.

A formula compiles to a *tape*: a list of steps, each writing one register.
``evaluate`` runs it forward; ``gradient`` runs it backward and gives the
partial derivative of the result by every name it reads.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from . import curves

MATH = ("abs", "log10", "sqrt")                 # §4 functions that are not §2.3 curves
# Where a §4 built-in is defined (the plain functions; ``abs`` everywhere).  Outside it the walk stops by name;
# nothing is clipped.  ``exp`` and ``ln`` are the §2.3 curves and use their table entries.
MATH_DOMAIN_WORDS = {"log10": "log10 要求 x > 0", "sqrt": "sqrt 要求 x ≥ 0"}
FUNCTIONS = tuple(sorted(set(MATH) | set(curves.CURVES)))

_TOKEN = re.compile(r"""
    (?P<space>\s+)
  | (?P<num>(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)
  | (?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)*)
  | (?P<op>[-+*/^(),])
""", re.X)


class ExprError(Exception):
    """A formula that cannot be read; ``pos`` is the 0-based character where reading stopped."""

    def __init__(self, pos: int, message: str):
        super().__init__(message)
        self.pos, self.message = pos, message


@dataclass(frozen=True)
class Tok:
    kind: str      # "num" / "name" / "op" / "end"
    text: str
    pos: int


def tokens(text: str) -> list[Tok]:
    out, pos = [], 0
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if m is None:
            raise ExprError(pos, f"第 {pos + 1} 个字符起认不出：{text[pos:pos + 12]!r}")
        if m.lastgroup != "space":
            out.append(Tok(m.lastgroup, m.group(), pos))
        pos = m.end()
    out.append(Tok("end", "", len(text)))
    return out


# ------------------------------------------------------------------ tape ---
# Steps: ("const", v) ("load", name) ("neg", a) ("add"|"sub"|"mul"|"div"|"pow", a, b)
#        ("math", fname, a) ("curve", cname, a, params-row).  a, b are register numbers.

@dataclass(frozen=True)
class Tape:
    text: str
    steps: tuple[tuple, ...]
    const: tuple[bool, ...]        # register holds a number that reads no name
    names: tuple[str, ...]         # names read, sorted

    def loads(self) -> list[tuple[int, str]]:
        return [(r, s[1]) for r, s in enumerate(self.steps) if s[0] == "load"]


class _Parser:
    def __init__(self, text: str):
        self.text = text
        self.toks = tokens(text)
        self.i = 0
        self.steps: list[tuple] = []
        self.const: list[bool] = []

    # --------------------------------------------------------- helpers ---
    def peek(self) -> Tok:
        return self.toks[self.i]

    def take(self) -> Tok:
        tok = self.toks[self.i]
        self.i += 1
        return tok

    def expect(self, op: str) -> Tok:
        tok = self.peek()
        if tok.kind == "op" and tok.text == op:
            return self.take()
        raise ExprError(tok.pos, f"第 {tok.pos + 1} 个字符处要 {op!r}，读到的是{_show(tok)}")

    def emit(self, step: tuple, const: bool) -> int:
        self.steps.append(step)
        self.const.append(const)
        return len(self.steps) - 1

    # --------------------------------------------------------- grammar ---
    def parse(self) -> Tape:
        self.expression()
        tok = self.peek()
        if tok.kind != "end":
            raise ExprError(tok.pos, f"第 {tok.pos + 1} 个字符处多出来：{_show(tok)}（前面已是一个完整的式子，缺运算符？）")
        names = tuple(sorted({s[1] for s in self.steps if s[0] == "load"}))
        return Tape(self.text, tuple(self.steps), tuple(self.const), names)

    def expression(self) -> int:
        a = self.term()
        while self.peek().kind == "op" and self.peek().text in "+-":
            op = self.take().text
            b = self.term()
            a = self.emit(("add" if op == "+" else "sub", a, b), self.const[a] and self.const[b])
        return a

    def term(self) -> int:
        a = self.unary()
        while self.peek().kind == "op" and self.peek().text in "*/":
            tok = self.take()
            if tok.text == "*" and self.peek().kind == "op" and self.peek().text == "*":
                raise ExprError(self.peek().pos, f"第 {tok.pos + 1} 个字符处写了 **；约定 4 的乘方写 ^")
            b = self.unary()
            a = self.emit(("mul" if tok.text == "*" else "div", a, b), self.const[a] and self.const[b])
        return a

    def unary(self) -> int:
        tok = self.peek()
        if tok.kind == "op" and tok.text in "+-":
            self.take()
            a = self.unary()
            return a if tok.text == "+" else self.emit(("neg", a), self.const[a])
        return self.power()

    def power(self) -> int:
        a = self.atom()
        if self.peek().kind == "op" and self.peek().text == "^":
            self.take()
            b = self.unary()          # right-associative; the exponent may carry its own sign
            a = self.emit(("pow", a, b), self.const[a] and self.const[b])
        return a

    def atom(self) -> int:
        tok = self.take()
        if tok.kind == "num":
            return self.emit(("const", float(tok.text)), True)
        if tok.kind == "op" and tok.text == "(":
            a = self.expression()
            self.expect(")")
            return a
        if tok.kind == "name":
            if self.peek().kind == "op" and self.peek().text == "(":
                return self.call(tok)
            return self.emit(("load", tok.text), False)
        raise ExprError(tok.pos, f"第 {tok.pos + 1} 个字符处要一个数、名字、函数或左括号，读到的是{_show(tok)}")

    def call(self, fn: Tok) -> int:
        if fn.text not in FUNCTIONS:
            from .names import closest
            hint = closest(fn.text, list(FUNCTIONS))
            raise ExprError(fn.pos, f"函数 {fn.text} 不在约定 4 的名单里（四则、^、exp、ln、log10、sqrt、abs 和 2.3 的曲线）"
                                    + (f"（最像：{hint}）" if hint else ""))
        self.expect("(")
        args = [self.expression()]
        while self.peek().kind == "op" and self.peek().text == ",":
            self.take()
            args.append(self.expression())
        self.expect(")")
        if fn.text in MATH:
            if len(args) != 1:
                raise ExprError(fn.pos, f"{fn.text} 只收一个参数，写了 {len(args)} 个")
            return self.emit(("math", fn.text, args[0]), self.const[args[0]])
        return self.curve(fn, args)

    def curve(self, fn: Tok, args: list[int]) -> int:
        spec = curves.CURVES[fn.text]
        names = [p for p, _ in spec.params]
        given = args[1:]
        missing = [p for k, (p, d) in enumerate(spec.params) if d is None and k >= len(given)]
        usage = f"{fn.text}(x{''.join(', ' + p for p in names)})"
        if len(given) > len(names):
            raise ExprError(fn.pos, f"{usage} 最多 {len(names) + 1} 个参数，写了 {len(args)} 个")
        if missing:
            raise ExprError(fn.pos, f"{usage} 要写 {'、'.join(missing)}（约定 2.3 没给默认值）")
        row = []
        for k, (p, default) in enumerate(spec.params):
            if k >= len(given):
                row.append(float(default))
                continue
            reg = given[k]
            if not self.const[reg]:
                raise ExprError(fn.pos, f"{fn.text} 的参数 {p} 读了名字；2.3 的曲线参数是数")
            value = float(fold(self.steps, reg))
            if not np.isfinite(value):
                raise ExprError(fn.pos, f"{fn.text} 的参数 {p} 算出来是 {value!r}，不是有限数")
            if p in spec.positive and not value > 0:
                raise ExprError(fn.pos, f"{fn.text} 的 {p} 要 > 0（约定 2.3），写的是 {value!r}")
            row.append(value)
        row += [0.0] * (curves.WIDTH - len(row))
        return self.emit(("curve", fn.text, args[0], tuple(row)), self.const[args[0]])


def _show(tok: Tok) -> str:
    return "式子的末尾" if tok.kind == "end" else f" {tok.text!r}"


def parse(text: str) -> Tape:
    """The tape of one formula; ``ExprError`` when it cannot be read."""
    if not text.strip():
        raise ExprError(0, "式子是空的")
    return _Parser(text).parse()


# ------------------------------------------------------------ evaluation ---

def _one(fn, x, row=None):
    with np.errstate(all="ignore"):
        if row is None:
            return fn(np.float64(x))
        return float(curves.apply(fn, np.array([x], dtype=float), np.array([row]))[0])


def _math(fname: str, x: float) -> float:
    return _one({"abs": np.abs, "log10": np.log10, "sqrt": np.sqrt}[fname], x)


def math_domain_bad(fname: str, x: float) -> bool:
    """True where a §4 built-in is outside its domain (log10: x > 0, sqrt: x >= 0)."""
    if fname == "log10":
        return not x > 0
    if fname == "sqrt":
        return not x >= 0
    return False


def math_inputs(tape: Tape, values: list) -> list[tuple[str, float]]:
    """(function, input) of every built-in step, for the domain checks of §4."""
    return [(s[1], float(values[s[2]])) for s in tape.steps if s[0] == "math"]


def _forward(steps, reg_values: list, read) -> None:
    for step in steps:
        op = step[0]
        with np.errstate(all="ignore"):
            if op == "const":
                v = np.float64(step[1])
            elif op == "load":
                v = np.float64(read(step[1]))
            elif op == "neg":
                v = -reg_values[step[1]]
            elif op == "math":
                v = np.float64(_math(step[1], reg_values[step[2]]))
            elif op == "curve":
                v = np.float64(_one(step[1], reg_values[step[2]], step[3]))
            else:
                a, b = reg_values[step[1]], reg_values[step[2]]
                v = {"add": np.add, "sub": np.subtract, "mul": np.multiply,
                     "div": np.divide, "pow": np.power}[op](a, b)
        reg_values.append(v)


def fold(steps, reg: int) -> float:
    """Value of a register that reads no name (the steps up to it hold only numbers)."""
    values: list = []
    _forward(steps[:reg + 1], values, lambda name: np.nan)
    return float(values[reg])


def evaluate(tape: Tape, read) -> tuple[float, list]:
    """(value, every register's value); ``read(name)`` gives the value of a name."""
    values: list = []
    _forward(tape.steps, values, read)
    return float(values[-1]), values


def curve_inputs(tape: Tape, values: list) -> list[tuple[str, float, tuple]]:
    """(curve name, input, params) of every curve step, for the domain checks of §2.3."""
    return [(s[1], float(values[s[2]]), s[3]) for s in tape.steps if s[0] == "curve"]


def gradient(tape: Tape, values: list, dcurve) -> dict[str, float]:
    """Partial derivative of the result by every name read (reverse sweep over the tape).

    ``dcurve(name, x, row)`` is the derivative of a §2.3 curve in its input.
    """
    adj = [0.0] * len(tape.steps)
    adj[-1] = 1.0
    out: dict[str, float] = {}
    with np.errstate(all="ignore"):
        for r in range(len(tape.steps) - 1, -1, -1):
            g, step = adj[r], tape.steps[r]
            if g == 0.0 or tape.const[r]:
                continue
            op = step[0]
            if op == "load":
                out[step[1]] = out.get(step[1], 0.0) + g
            elif op == "neg":
                adj[step[1]] -= g
            elif op == "add":
                adj[step[1]] += g
                adj[step[2]] += g
            elif op == "sub":
                adj[step[1]] += g
                adj[step[2]] -= g
            elif op == "mul":
                adj[step[1]] += g * values[step[2]]
                adj[step[2]] += g * values[step[1]]
            elif op == "div":
                a, b = values[step[1]], values[step[2]]
                adj[step[1]] += g / b
                adj[step[2]] -= g * a / (b * b)
            elif op == "pow":
                a, b = values[step[1]], values[step[2]]
                if not tape.const[step[1]]:
                    adj[step[1]] += g * b * a ** (b - 1.0)
                if not tape.const[step[2]]:
                    adj[step[2]] += g * values[r] * np.log(a)
            elif op == "math":
                x = values[step[2]]
                d = {"abs": np.sign(x), "log10": 1.0 / (x * np.log(10.0)), "sqrt": 0.5 / np.sqrt(x)}[step[1]]
                adj[step[2]] += g * d
            elif op == "curve":
                adj[step[2]] += g * dcurve(step[1], float(values[step[2]]), step[3])
    return {name: float(v) for name, v in sorted(out.items())}
