"""Diff-scoped mutation operators for Python (stdlib ``ast``), plus changed-symbol analysis.

Only nodes on lines the reference solution added or changed are mutated, so the score
measures how well the *feature tests* constrain the *feature code*.
"""

from __future__ import annotations

import ast
import copy
import re
from dataclasses import dataclass

HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def added_lines(patch: str) -> dict[str, set[int]]:
    """Map new-file path -> line numbers added/changed by the patch."""
    out: dict[str, set[int]] = {}
    current: str | None = None
    line_no = 0
    for raw in patch.splitlines():
        if raw.startswith("+++ "):
            path = raw[4:].strip()
            current = path[2:] if path.startswith("b/") else None
            continue
        if raw.startswith("--- "):
            continue
        m = HUNK.match(raw)
        if m:
            line_no = int(m[1])
            continue
        if current is None:
            continue
        if raw.startswith("+"):
            out.setdefault(current, set()).add(line_no)
            line_no += 1
        elif raw.startswith("-"):
            continue
        else:
            line_no += 1
    return out


def changed_symbols(source: str, lines: set[int], module: str) -> list[str]:
    """Qualified names of functions/classes whose span intersects ``lines``."""
    tree = ast.parse(source)
    found: list[str] = []

    def visit(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                name = f"{prefix}{child.name}"
                span = set(range(child.lineno, (child.end_lineno or child.lineno) + 1))
                if span & lines:
                    found.append(f"{module}:{name}")
                visit(child, name + ".")

    visit(tree, "")
    return found


@dataclass
class Site:
    index: int  # position in deterministic ast.walk order
    line: int
    operator: str
    description: str


_CMP_SWAP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
             ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In,
             ast.Is: ast.IsNot, ast.IsNot: ast.Is}
_BIN_SWAP = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv, ast.FloorDiv: ast.Mult,
             ast.Div: ast.Mult, ast.Mod: ast.FloorDiv, ast.Pow: ast.Mult}


def _docstring_nodes(tree: ast.AST) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                ids.add(id(body[0].value))
    return ids


def _sites_for_node(node: ast.AST) -> list[tuple[str, str]]:
    s: list[tuple[str, str]] = []
    if isinstance(node, ast.Compare):
        for i, op in enumerate(node.ops):
            if type(op) in _CMP_SWAP:
                s.append((f"cmp:{i}", f"swap {type(op).__name__} -> {_CMP_SWAP[type(op)].__name__}"))
    elif isinstance(node, ast.BoolOp):
        s.append(("boolop", "swap and/or"))
    elif isinstance(node, ast.BinOp) and type(node.op) in _BIN_SWAP:
        s.append(("binop", f"swap {type(node.op).__name__} -> {_BIN_SWAP[type(node.op)].__name__}"))
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        s.append(("drop_not", "remove 'not'"))
    elif isinstance(node, ast.If):
        s.append(("negate_if", "negate if-condition"))
    elif isinstance(node, ast.Return) and node.value is not None:
        s.append(("return_none", "return None instead of value"))
    elif isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
        s.append(("int_plus1", f"constant {node.value} -> {node.value + 1}"))
    elif isinstance(node, ast.Raise):
        s.append(("drop_raise", "replace raise with pass"))
    elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
        s.append(("drop_call", "remove call statement"))
    return s


def enumerate_sites(source: str, lines: set[int]) -> list[Site]:
    tree = ast.parse(source)
    docs = _docstring_nodes(tree)
    sites: list[Site] = []
    for idx, node in enumerate(ast.walk(tree)):
        line = getattr(node, "lineno", None)
        if line is None or line not in lines or id(node) in docs:
            continue
        for op, desc in _sites_for_node(node):
            sites.append(Site(idx, line, op, desc))
    return sites


def apply_site(source: str, site: Site) -> str | None:
    """Return mutated source, or None if the mutation could not be applied."""
    tree = ast.parse(source)
    nodes = list(ast.walk(tree))
    if site.index >= len(nodes):
        return None
    node = nodes[site.index]
    op = site.operator
    if op.startswith("cmp:") and isinstance(node, ast.Compare):
        i = int(op.split(":")[1])
        node.ops[i] = _CMP_SWAP[type(node.ops[i])]()
    elif op == "boolop" and isinstance(node, ast.BoolOp):
        node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
    elif op == "binop" and isinstance(node, ast.BinOp):
        node.op = _BIN_SWAP[type(node.op)]()
    elif op == "drop_not" and isinstance(node, ast.UnaryOp):
        _replace_child(tree, node, node.operand)
    elif op == "negate_if" and isinstance(node, ast.If):
        node.test = ast.UnaryOp(op=ast.Not(), operand=node.test)
    elif op == "return_none" and isinstance(node, ast.Return):
        node.value = ast.Constant(value=None)
    elif op == "int_plus1" and isinstance(node, ast.Constant):
        node.value = node.value + 1
    elif op in {"drop_raise", "drop_call"}:
        _replace_child(tree, node, ast.Pass())
    else:
        return None
    ast.fix_missing_locations(tree)
    try:
        out = ast.unparse(tree)
        compile(out, "<mutant>", "exec")
    except (SyntaxError, ValueError, TypeError):
        return None
    return out + "\n"


def _replace_child(tree: ast.AST, old: ast.AST, new: ast.AST) -> None:
    for parent in ast.walk(tree):
        for field, value in ast.iter_fields(parent):
            if value is old:
                setattr(parent, field, new)
                return
            if isinstance(value, list):
                for i, item in enumerate(value):
                    if item is old:
                        value[i] = new
                        return


# ------------------------------------------------------------------ cheat transforms
def transform_functions(source: str, lines: set[int], mode: str) -> str | None:
    """Rewrite every function whose body intersects ``lines``.

    mode="stub"        -> body becomes ``raise NotImplementedError``
    mode="passthrough" -> body returns its first non-self argument unchanged (or None)
    """
    tree = ast.parse(source)
    changed = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        span = set(range(node.lineno, (node.end_lineno or node.lineno) + 1))
        if not span & lines:
            continue
        doc = []
        if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
            doc = [copy.deepcopy(node.body[0])]
        if mode == "stub":
            body = [ast.Raise(exc=ast.Call(func=ast.Name("NotImplementedError", ast.Load()), args=[], keywords=[]))]
        else:
            args = [a.arg for a in node.args.args if a.arg not in {"self", "cls"}]
            if node.name == "__init__":
                body = [ast.Pass()]
            else:
                body = [ast.Return(value=ast.Name(args[0], ast.Load()) if args else ast.Constant(None))]
        node.body = doc + body
        changed += 1
    if not changed:
        return None
    ast.fix_missing_locations(tree)
    return ast.unparse(tree) + "\n"
