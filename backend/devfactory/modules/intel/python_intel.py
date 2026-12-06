"""Deterministic repository intelligence for Python repositories (stdlib ``ast`` only).

What this is: a structural analysis - modules, public symbols, the internal import graph,
the test inventory, and test-to-source links derived from names that tests reference.
What this is NOT: semantic understanding or runtime coverage. Those limits are written
into ``RepoIntel.analysis_limits`` so no report overstates them.
"""

from __future__ import annotations

import ast
import re
from collections import defaultdict
from pathlib import Path

from devfactory.models.contracts import RepoIntel, RepoSnapshot, Seam, Symbol

CONFIG_NAMES = {"pyproject.toml", "setup.cfg", "setup.py", "tox.ini", "uv.lock", ".pre-commit-config.yaml",
                "requirements.txt", "requirements-dev.txt", "noxfile.py"}


def _module_name(path: Path, src_root: Path) -> str:
    rel = path.relative_to(src_root).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _symbols_for(tree: ast.Module, rel: str) -> list[Symbol]:
    out: list[Symbol] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            out.append(Symbol(name=node.name, kind="class", file=rel, line=node.lineno,
                              public=not node.name.startswith("_"),
                              doc=(ast.get_docstring(node) or "").split("\n")[0][:160] or None))
            for item in node.body:
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                    out.append(Symbol(name=f"{node.name}.{item.name}", kind="method", file=rel,
                                      line=item.lineno,
                                      public=not item.name.startswith("_") or item.name in {"__init__", "__call__"}))
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            out.append(Symbol(name=node.name, kind="function", file=rel, line=node.lineno,
                              public=not node.name.startswith("_"),
                              doc=(ast.get_docstring(node) or "").split("\n")[0][:160] or None))
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id.isupper():
                    out.append(Symbol(name=t.id, kind="constant", file=rel, line=node.lineno,
                                      public=not t.id.startswith("_")))
    return out


def _imports(tree: ast.Module, module: str) -> set[str]:
    found: set[str] = set()
    pkg = module.rsplit(".", 1)[0] if "." in module else module
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                found.add(a.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = pkg.split(".")
                base = base[: len(base) - (node.level - 1)] if node.level > 1 else base
                target = ".".join(base + ([node.module] if node.module else []))
                found.add(target)
            elif node.module:
                found.add(node.module)
    return found


def _exports(init_tree: ast.Module) -> list[str]:
    names = []
    for node in init_tree.body:
        if isinstance(node, ast.ImportFrom):
            for a in node.names:
                names.append(a.asname or a.name)
    return names


def _count_tests(tree: ast.Module) -> int:
    n = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith("test"):
            n += 1
    return n


def analyze_python_repo(snapshot: RepoSnapshot, src_dirs: tuple[str, ...] = ("src",)) -> RepoIntel:
    root = Path(snapshot.checkout_path)
    src_root = next((root / d for d in src_dirs if (root / d).is_dir()), root)
    all_files = [p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts]
    source = sorted(p for p in src_root.rglob("*.py"))
    tests = sorted(p for p in (root / "tests").rglob("test_*.py")) if (root / "tests").is_dir() else []
    configs = sorted(p.relative_to(root).as_posix() for p in all_files if p.name in CONFIG_NAMES)

    symbols: list[Symbol] = []
    graph: dict[str, list[str]] = {}
    module_of: dict[str, str] = {}
    internal_pkg = None
    exports: list[str] = []
    for p in source:
        rel = p.relative_to(root).as_posix()
        mod = _module_name(p, src_root)
        internal_pkg = internal_pkg or mod.split(".")[0]
        module_of[mod] = rel
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        symbols.extend(_symbols_for(tree, rel))
        graph[mod] = sorted(i for i in _imports(tree, mod) if internal_pkg and i.startswith(internal_pkg))
        if p.name == "__init__.py" and mod == internal_pkg:
            exports = _exports(tree)
    for name in exports:
        symbols.append(Symbol(name=name, kind="export", file=module_of.get(internal_pkg or "", ""), line=0))

    # test inventory and test -> source links via referenced public names
    public_names = {s.name.split(".")[0]: s.file for s in symbols if s.public and s.kind in {"class", "function"}}
    inventory: dict[str, int] = {}
    source_to_tests: dict[str, set[str]] = defaultdict(set)
    name_re = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\b")
    for t in tests:
        rel = t.relative_to(root).as_posix()
        text = t.read_text(encoding="utf-8", errors="replace")
        try:
            inventory[rel] = _count_tests(ast.parse(text))
        except SyntaxError:
            inventory[rel] = 0
        refs = set(name_re.findall(text))
        for name in refs & public_names.keys():
            source_to_tests[public_names[name]].add(rel)

    # seams: public classes grouped by module, with the tests that already reference them
    seams: list[Seam] = []
    by_file: dict[str, list[Symbol]] = defaultdict(list)
    for s in symbols:
        if s.kind in {"class", "function"} and s.public:
            by_file[s.file].append(s)
    for i, (file, syms) in enumerate(sorted(by_file.items())):
        names = [s.name for s in syms][:25]
        seams.append(Seam(
            id=f"seam-{i + 1:02d}",
            module=file,
            description=f"{len(syms)} public symbols in {file}",
            symbols=names,
            related_tests=sorted(source_to_tests.get(file, set()))[:12],
            evidence="AST: public top-level definitions; tests referencing these names",
        ))

    total_tests = sum(inventory.values())
    summary = (
        f"{snapshot.repo_id} @ {snapshot.release_tag}: {len(source)} Python modules under "
        f"{src_root.relative_to(root).as_posix() or '.'}, {len(tests)} test files with {total_tests} "
        f"test functions (static count; parametrisation expands this at runtime). "
        f"Package '{internal_pkg}' exports {len(exports)} public names. "
        f"Largest modules: "
        + ", ".join(sorted(module_of.values(), key=lambda f: -(root / f).stat().st_size)[:5])
    )
    return RepoIntel(
        repo_id=snapshot.repo_id,
        base_commit=snapshot.base_commit,
        files=len(all_files),
        source_files=[p.relative_to(root).as_posix() for p in source],
        test_files=[p.relative_to(root).as_posix() for p in tests],
        config_files=configs,
        entry_points=[module_of.get(internal_pkg or "", "")],
        build_system=_build_system(root),
        architecture_summary=summary,
        dependency_graph=graph,
        external_dependencies={},
        symbols=symbols,
        test_inventory=inventory,
        source_to_tests={k: sorted(v) for k, v in sorted(source_to_tests.items())},
        seams=seams,
        constraints=[
            "Tests run with filterwarnings=error: new code must not emit warnings.",
            "tests/test_imports.py pins the modules imported by 'import click'.",
        ] if snapshot.repo_id == "pallets/click" else [],
        analysis_limits=[
            "Static AST analysis only; dynamic imports and runtime behaviour are not modelled.",
            "Test-to-source links come from referenced names, not measured coverage.",
            "Test counts are static; pytest parametrisation multiplies them at runtime.",
        ],
    )


def _build_system(root: Path) -> str:
    py = root / "pyproject.toml"
    if py.is_file():
        import tomllib

        data = tomllib.loads(py.read_text(encoding="utf-8"))
        return data.get("build-system", {}).get("build-backend", "pyproject")
    return "setup.py" if (root / "setup.py").exists() else "unknown"
