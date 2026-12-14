"""Read Gemini's YAML model files exactly as written, with line numbers.

What this loader does, and nothing else:
- every mapping is a ``YMap`` (a dict that also knows its own line, and the
  line of every key and value); every sequence is a ``YSeq`` (a list that knows
  the line of every item);
- a key written twice in one mapping is a problem naming both lines (the
  first value is kept so later checks can still run; the file stays in error);
- scalars follow the YAML 1.2 core schema: ``1e-3`` is a number, ``012`` is
  twelve, ``yes / no / on / off`` are text, ``true / false`` are booleans,
  dates are text, ``<<`` is an ordinary key (no merging);
- comments are never read; tags the core schema does not know are a problem;
- the libyaml C parser is used when it is installed, the pure-Python parser
  otherwise; both give byte-identical results (tests/v8 checks this).  When the
  C parser cannot read a file, the file is parsed again with the pure-Python
  parser so the reported words are the same on every machine.

Nothing is normalised, defaulted or dropped.  All problems of a file are
collected; the caller prints them together.
"""
from __future__ import annotations

import json
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from yaml.composer import Composer
from yaml.constructor import BaseConstructor, ConstructorError, SafeConstructor
from yaml.parser import Parser
from yaml.reader import Reader, ReaderError
from yaml.resolver import BaseResolver
from yaml.scanner import Scanner

from .problems import Problem

YAML_SUFFIXES = (".yaml", ".yml")

TAG_NULL = "tag:yaml.org,2002:null"
TAG_BOOL = "tag:yaml.org,2002:bool"
TAG_INT = "tag:yaml.org,2002:int"
TAG_FLOAT = "tag:yaml.org,2002:float"
TAG_STR = "tag:yaml.org,2002:str"
TAG_SEQ = "tag:yaml.org,2002:seq"
TAG_MAP = "tag:yaml.org,2002:map"


class YMap(dict):
    """A YAML mapping in document order, with 1-based line numbers."""

    def __init__(self, line: int):
        super().__init__()
        self.line = line
        self.key_lines: dict[Any, int] = {}
        self.value_lines: dict[Any, int] = {}


class YSeq(list):
    """A YAML sequence, with 1-based line numbers of itself and of each item."""

    def __init__(self, line: int):
        super().__init__()
        self.line = line
        self.item_lines: list[int] = []


# ---------------------------------------------------------------- resolver ---

class _Resolver(BaseResolver):
    """YAML 1.2 core schema for plain scalars (BaseResolver starts with none)."""


_Resolver.add_implicit_resolver(
    TAG_NULL, re.compile(r"^(?:~|null|Null|NULL|)$"), ["~", "n", "N", ""])
_Resolver.add_implicit_resolver(
    TAG_BOOL, re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"), list("tTfF"))
_Resolver.add_implicit_resolver(
    TAG_INT, re.compile(r"^(?:[-+]?[0-9]+|0o[0-7]+|0x[0-9a-fA-F]+)$"), list("-+0123456789"))
_Resolver.add_implicit_resolver(
    TAG_FLOAT,
    re.compile(r"^(?:[-+]?(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)(?:[eE][-+]?[0-9]+)?"
               r"|[-+]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN))$"),
    list("-+.0123456789"))


# ------------------------------------------------------------- constructor ---

class _Constructor(BaseConstructor):
    """Builds YMap / YSeq / plain scalars; records duplicate keys as problems."""

    def _v8_problem(self, line: int, message: str) -> None:
        self.v8_problems.append((line, message))

    def construct_v8_bool(self, node):
        text = self.construct_scalar(node)
        if text in ("true", "True", "TRUE"):
            return True
        if text in ("false", "False", "FALSE"):
            return False
        raise ConstructorError(None, None, f"{text!r} is not a YAML 1.2 boolean", node.start_mark)

    def construct_v8_int(self, node):
        text = self.construct_scalar(node)
        sign = -1 if text.startswith("-") else 1
        body = text.lstrip("+-")
        if body.startswith("0o"):
            return sign * int(body[2:], 8)
        if body.startswith("0x"):
            return sign * int(body[2:], 16)
        return sign * int(body, 10)

    def construct_v8_float(self, node):
        text = self.construct_scalar(node)
        low = text.lower()
        if low in (".inf", "+.inf"):
            return math.inf
        if low == "-.inf":
            return -math.inf
        if low == ".nan":
            return math.nan
        return float(text)

    def construct_v8_seq(self, node):
        data = YSeq(node.start_mark.line + 1)
        yield data
        for child in node.value:
            data.append(self.construct_object(child, deep=False))
            data.item_lines.append(child.start_mark.line + 1)

    def construct_v8_map(self, node):
        if not isinstance(node, yaml.MappingNode):
            raise ConstructorError(None, None, f"expected a mapping node, but found {node.id}",
                                   node.start_mark)
        data = YMap(node.start_mark.line + 1)
        yield data
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=False)
            key_line = key_node.start_mark.line + 1
            if isinstance(key, (dict, list)):
                self._v8_problem(key_line, "键是一个映射或列表，程序认不了这种键")
                continue
            if key in data:
                self._v8_problem(key_line, f"键 {key!r} 重复（第一次在第 {data.key_lines[key]} 行）")
                continue
            data[key] = self.construct_object(value_node, deep=False)
            data.key_lines[key] = key_line
            data.value_lines[key] = value_node.start_mark.line + 1


_Constructor.add_constructor(TAG_NULL, SafeConstructor.construct_yaml_null)
_Constructor.add_constructor(TAG_BOOL, _Constructor.construct_v8_bool)
_Constructor.add_constructor(TAG_INT, _Constructor.construct_v8_int)
_Constructor.add_constructor(TAG_FLOAT, _Constructor.construct_v8_float)
_Constructor.add_constructor(TAG_STR, SafeConstructor.construct_yaml_str)
_Constructor.add_constructor(TAG_SEQ, _Constructor.construct_v8_seq)
_Constructor.add_constructor(TAG_MAP, _Constructor.construct_v8_map)
_Constructor.add_constructor(None, SafeConstructor.construct_undefined)


class _PyLoader(Reader, Scanner, Parser, Composer, _Constructor, _Resolver):
    def __init__(self, stream):
        Reader.__init__(self, stream)
        Scanner.__init__(self)
        Parser.__init__(self)
        Composer.__init__(self)
        _Constructor.__init__(self)
        _Resolver.__init__(self)
        self.v8_problems = []


try:
    from yaml.cyaml import CParser as _CParser
except ImportError:  # pragma: no cover - PyYAML built without libyaml
    _CParser = None

if _CParser is not None:
    class _CLoader(_CParser, _Constructor, _Resolver):
        def __init__(self, stream):
            _CParser.__init__(self, stream)
            _Constructor.__init__(self)
            _Resolver.__init__(self)
            self.v8_problems = []
else:  # pragma: no cover - depends on how PyYAML was installed
    _CLoader = None


def c_parser_available() -> bool:
    return _CLoader is not None


# ----------------------------------------------------------------- parsing ---

class _Unreadable(Exception):
    def __init__(self, line: int | None, message: str):
        super().__init__(message)
        self.line = line
        self.message = message


def _line_of_reader_error(data: bytes, exc: ReaderError) -> int:
    if isinstance(exc.character, int):  # undecodable byte: position counts bytes
        return data[: exc.position].count(b"\n") + 1
    text = data.decode("utf-8", errors="replace")  # unacceptable character: counts characters
    return text[: exc.position].count("\n") + 1


def _parse_once(loader_cls, data: bytes):
    """(document, duplicate-key problems); raises _Unreadable with the parser's own words."""
    loader = None
    try:
        loader = loader_cls(data)  # the pure-Python reader already decodes here
        node = loader.get_single_node()
        if node is None:
            raise _Unreadable(None, "文件里没有内容（空文件或只有注释）")
        doc = loader.construct_document(node)
        return doc, list(loader.v8_problems)
    except ReaderError as exc:
        raise _Unreadable(_line_of_reader_error(data, exc),
                          f"读不了（YAML 解析器原话：{exc.reason}）") from None
    except yaml.MarkedYAMLError as exc:
        mark = exc.problem_mark or exc.context_mark
        words = "; ".join(w for w in (exc.context, exc.problem) if w)
        line = None if mark is None else mark.line + 1
        column = "" if mark is None else f"，第 {mark.column + 1} 列"
        raise _Unreadable(line, f"读不了（YAML 解析器原话：{words}{column}）") from None
    except yaml.YAMLError as exc:
        raise _Unreadable(None, f"读不了（YAML 解析器原话：{exc}）") from None
    except RecursionError:
        raise _Unreadable(None, "读不了：嵌套层数超过了本机 Python 的递归深度") from None
    finally:
        if loader is not None:
            loader.dispose()


def parse_bytes(data: bytes, display: str, parser: str = "auto"):
    """Parse one file's bytes.  Returns (document or None, list of Problem).

    ``parser`` is ``"auto"`` (C when installed), ``"c"`` or ``"python"``.
    """
    if parser == "auto":
        parser = "c" if c_parser_available() else "python"
    if parser == "c" and not c_parser_available():
        raise RuntimeError("libyaml C parser is not installed")
    loader_cls = _CLoader if parser == "c" else _PyLoader
    try:
        doc, dups = _parse_once(loader_cls, data)
    except _Unreadable as first:
        if loader_cls is _PyLoader:
            return None, [Problem(display, first.line, "", first.message)]
        try:  # same words on every machine: take them from the pure-Python parser
            _parse_once(_PyLoader, data)
        except _Unreadable as again:
            return None, [Problem(display, again.line, "", again.message)]
        return None, [Problem(display, first.line, "",
                              first.message + "；纯 Python 解析器却读得了，两个解析器对这个文件看法不一")]
    return doc, [Problem(display, line, "", message) for line, message in dups]


def where_join(base: str, key: Any) -> str:
    """Location text such as ``variables[18].population.sd``."""
    if isinstance(key, int) and not isinstance(key, bool):
        return f"{base}[{key}]"
    return f"{base}.{key}" if base else str(key)


# ------------------------------------------------------------------- trees ---

@dataclass
class Tree:
    """Every file under one model directory, read once."""

    root_display: str
    docs: dict[str, Any] = field(default_factory=dict)  # display path -> document (None if unreadable)
    problems: list[Problem] = field(default_factory=list)


def list_files(root: Path) -> list[Path]:
    """All files under ``root`` in a fixed order (relative POSIX path, code-point order)."""
    files = [p for p in root.rglob("*") if p.is_file()]
    return sorted(files, key=lambda p: p.relative_to(root).as_posix())


def load_tree(root: Path, parser: str = "auto", root_display: str | None = None) -> Tree:
    """Read every YAML file under ``root``; files that are not YAML are reported, not skipped."""
    root = Path(root)
    tree = Tree(root.name if root_display is None else root_display)
    for path in list_files(root):
        display = f"{tree.root_display}/{path.relative_to(root).as_posix()}"
        if path.suffix not in YAML_SUFFIXES:
            tree.problems.append(Problem(display, None, "", "不是 .yaml 文件，程序没有读它"))
            continue
        doc, problems = parse_bytes(path.read_bytes(), display, parser)
        tree.docs[display] = doc
        tree.problems.extend(problems)
    return tree


# --------------------------------------------------------------- canonical ---

def _encode(obj: Any) -> Any:
    if isinstance(obj, YMap):
        return {"map": obj.line, "items": [[_encode(k), obj.key_lines[k], obj.value_lines[k], _encode(v)]
                                           for k, v in obj.items()]}
    if isinstance(obj, YSeq):
        return {"seq": obj.line, "items": [[line, _encode(v)] for line, v in zip(obj.item_lines, obj)]}
    if obj is None:
        return {"null": None}
    if isinstance(obj, bool):
        return {"bool": obj}
    if isinstance(obj, int):
        return {"int": str(obj)}
    if isinstance(obj, float):
        return {"float": repr(obj)}
    if isinstance(obj, str):
        return {"str": obj}
    raise TypeError(f"unexpected value type from the loader: {type(obj).__name__}")


def canonical_bytes(doc: Any) -> bytes:
    """Exact, order-preserving serialisation of a loaded document, lines included."""
    return json.dumps(_encode(doc), ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def main(argv: list[str]) -> int:
    """``python -m v8.yaml_load <model dir>``: read everything, print every problem."""
    tree = load_tree(Path(argv[0]))
    from .problems import render
    sys.stdout.write(render(tree.problems))
    print(f"{len(tree.docs)} 个 YAML 文件，{len(tree.problems)} 条问题")
    return 1 if tree.problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
